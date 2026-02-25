"""Vector Store (PostgreSQL + pgvector)

Handles vector embeddings and document chunk storage.
Supports read-write separation for integration with query systems.
"""

import os
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid

import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor, execute_values
import numpy as np

from src.models.entities import Chunk


class PGVectorStore:
    """
    PostgreSQL + pgvector storage for document chunks.

    This class handles:
    - Vector embeddings storage
    - Document chunks storage
    - Timestamp tracking for incremental sync
    - Transaction support
    """

    def __init__(self, config: dict):
        """
        Initialize PostgreSQL vector store.

        Args:
            config: Configuration dict with connection parameters
        """
        self.config = config
        self.enabled = config.get('enabled', True)

        if not self.enabled:
            return

        # Connection parameters
        self.host = config.get('host', 'localhost')
        self.port = config.get('port', 5432)
        self.database = config.get('database', 'soc_knowledge')
        self.user = config.get('user', 'soc_writer')
        self.password = config.get('password', '')
        self.pool_size = config.get('pool_size', 10)

        # Table names
        self.chunks_table = config.get('tables', {}).get('chunks', 'document_chunks')

        # Connection pool
        self.pool = None
        self._connect()

    def _connect(self):
        """Establish connection pool"""
        try:
            self.pool = psycopg2.pool.ThreadedConnectionPool(
                1,
                self.pool_size,
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
            )
            # Test connection
            conn = self.pool.getconn()
            conn.close()
        except Exception as e:
            raise ConnectionError(f"Failed to connect to PostgreSQL: {e}")

    def _get_connection(self):
        """Get connection from pool"""
        if self.pool:
            return self.pool.getconn()
        raise RuntimeError("Connection pool not initialized")

    def _return_connection(self, conn):
        """Return connection to pool"""
        if self.pool:
            self.pool.putconn(conn)

    def insert_chunks(
        self,
        chunks: List[Chunk],
        embeddings: Optional[np.ndarray] = None
    ) -> int:
        """
        Insert document chunks with embeddings into the database.

        Args:
            chunks: List of chunks to insert
            embeddings: Optional pre-computed embeddings array (n_chunks, dim)

        Returns:
            Number of chunks inserted
        """
        if not self.enabled:
            return 0

        if not chunks:
            return 0

        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                # Prepare data for insertion
                values = []
                for i, chunk in enumerate(chunks):
                    embedding = embeddings[i].tolist() if embeddings is not None else None

                    values.append((
                        chunk.id,
                        chunk.content,
                        embedding,
                        chunk.source,
                        chunk.source_type,
                        chunk.page_number,
                        chunk.section_name,
                        chunk.chunk_type.value,
                        chunk.entity_ids,
                        chunk.metadata,
                    ))

                # Insert using execute_values for better performance
                query = f"""
                    INSERT INTO {self.chunks_table} (
                        chunk_id, content, embedding, source, source_type,
                        page_number, section_name, chunk_type, entity_ids, metadata
                    ) VALUES %s
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding,
                        entity_ids = EXCLUDED.entity_ids,
                        metadata = EXCLUDED.metadata,
                        updated_at = NOW(),
                        version = {self.chunks_table}.version + 1
                """

                execute_values(cur, query, values)
                affected = cur.rowcount

            conn.commit()
            return affected

        except Exception as e:
            conn.rollback()
            raise RuntimeError(f"Failed to insert chunks: {e}")
        finally:
            self._return_connection(conn)

    def update_chunk_embeddings(
        self,
        chunk_ids: List[str],
        embeddings: np.ndarray
    ) -> int:
        """
        Update embeddings for existing chunks.

        Args:
            chunk_ids: List of chunk IDs to update
            embeddings: Embeddings array (n_chunks, dim)

        Returns:
            Number of chunks updated
        """
        if not self.enabled or not chunk_ids:
            return 0

        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                values = [
                    (chunk_id, embedding.tolist())
                    for chunk_id, embedding in zip(chunk_ids, embeddings)
                ]

                query = f"""
                    UPDATE {self.chunks_table}
                    SET embedding = data.embedding, updated_at = NOW()
                    FROM (VALUES %s) AS data(chunk_id, embedding)
                    WHERE {self.chunks_table}.chunk_id = data.chunk_id
                """

                execute_values(cur, query, values)
                affected = cur.rowcount

            conn.commit()
            return affected

        except Exception as e:
            conn.rollback()
            raise RuntimeError(f"Failed to update embeddings: {e}")
        finally:
            self._return_connection(conn)

    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        if not self.enabled:
            return {}

        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(f"""
                    SELECT
                        COUNT(*) as total_chunks,
                        COUNT(DISTINCT source) as total_sources,
                        COUNT(CASE WHEN chunk_type = 'register' THEN 1 END) as register_chunks,
                        COUNT(CASE WHEN chunk_type = 'table' THEN 1 END) as table_chunks,
                        COUNT(CASE WHEN chunk_type = 'code' THEN 1 END) as code_chunks,
                        COUNT(CASE WHEN chunk_type = 'text' THEN 1 END) as text_chunks,
                        MAX(updated_at) as last_updated
                    FROM {self.chunks_table}
                    WHERE is_active = TRUE
                """)

                stats = dict(cur.fetchone())

                # Get chunks with entities
                cur.execute(f"""
                    SELECT COUNT(*) as chunks_with_entities
                    FROM {self.chunks_table}
                    WHERE is_active = TRUE AND array_length(entity_ids, 1) > 0
                """)
                stats['chunks_with_entities'] = cur.fetchone()['chunks_with_entities']

                return stats

        finally:
            self._return_connection(conn)

    def get_chunks_since(self, timestamp: datetime) -> List[Dict[str, Any]]:
        """
        Get chunks updated after a timestamp (for incremental sync).

        Args:
            timestamp: Only return chunks updated after this time

        Returns:
            List of chunk dictionaries
        """
        if not self.enabled:
            return []

        conn = self._get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(f"""
                    SELECT *
                    FROM {self.chunks_table}
                    WHERE is_active = TRUE AND updated_at > %s
                    ORDER BY updated_at DESC
                """, (timestamp,))

                return [dict(row) for row in cur.fetchall()]

        finally:
            self._return_connection(conn)

    def delete_chunks(self, chunk_ids: List[str]) -> int:
        """
        Soft delete chunks (mark as inactive).

        Args:
            chunk_ids: List of chunk IDs to delete

        Returns:
            Number of chunks deleted
        """
        if not self.enabled or not chunk_ids:
            return 0

        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(f"""
                    UPDATE {self.chunks_table}
                    SET is_active = FALSE, updated_at = NOW()
                    WHERE chunk_id = ANY(%s)
                """, (chunk_ids,))

                affected = cur.rowcount

            conn.commit()
            return affected

        except Exception as e:
            conn.rollback()
            raise RuntimeError(f"Failed to delete chunks: {e}")
        finally:
            self._return_connection(conn)

    def truncate_all(self) -> int:
        """
        Truncate all chunks (use with caution!).

        Returns:
            Number of chunks truncated
        """
        if not self.enabled:
            return 0

        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(f"DELETE FROM {self.chunks_table}")
                affected = cur.rowcount

            conn.commit()
            return affected

        except Exception as e:
            conn.rollback()
            raise RuntimeError(f"Failed to truncate chunks: {e}")
        finally:
            self._return_connection(conn)

    def close(self):
        """Close connection pool"""
        if self.pool:
            self.pool.closeall()
            self.pool = None


# Convenience function for testing
def test_connection(config: dict) -> bool:
    """
    Test database connection.

    Args:
        config: Configuration dict

    Returns:
        True if connection successful
    """
    try:
        store = PGVectorStore(config)
        stats = store.get_stats()
        store.close()
        return True
    except Exception as e:
        print(f"Connection test failed: {e}")
        return False
