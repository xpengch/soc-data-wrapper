"""Storage Package

Provides database storage backends:
- PostgreSQL + pgvector for vector embeddings
- Neo4j for knowledge graph
"""

from typing import Optional, Dict, Any, List
import psycopg2
from neo4j.exceptions import ServiceUnavailable

from src.storage.vector_store import PGVectorStore
from src.storage.graph_store import Neo4jGraphStore


class StorageManager:
    """
    Manages both vector store and graph store.
    Provides unified interface for data storage operations.
    """

    def __init__(self, config: dict):
        """
        Initialize storage manager.

        Args:
            config: Full configuration dictionary
        """
        self.config = config

        # Initialize vector store
        pg_config = config.get('database', {}).get('postgres', {})
        self.vector_store = PGVectorStore(pg_config)

        # Initialize graph store
        neo4j_config = config.get('database', {}).get('neo4j', {})
        self.graph_store = Neo4jGraphStore(neo4j_config)

    def close(self):
        """Close all database connections"""
        if self.vector_store:
            self.vector_store.close()
        if self.graph_store:
            self.graph_store.close()

    def test_connections(self) -> Dict[str, bool]:
        """Test all database connections"""
        results = {
            'postgres': False,
            'neo4j': False,
        }

        try:
            self.vector_store.get_stats()
            results['postgres'] = True
        except Exception:
            pass

        try:
            self.graph_store.get_stats()
            results['neo4j'] = True
        except Exception:
            pass

        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get combined statistics from both stores"""
        stats = {
            'postgres': self.vector_store.get_stats(),
            'neo4j': self.graph_store.get_stats(),
        }
        return stats

    def truncate_all(self) -> Dict[str, int]:
        """
        Truncate all data (use with caution!).

        Returns:
            Dictionary with deletion counts
        """
        results = {
            'postgres_chunks': self.vector_store.truncate_all(),
            'neo4j_nodes': self.graph_store.truncate_all().get('deleted', 0),
        }
        return results


__all__ = [
    'PGVectorStore',
    'Neo4jGraphStore',
    'StorageManager',
]
