"""Main Processing Pipeline

Coordinates the full ETL pipeline:
1. Parse documents
2. Clean text
3. Chunk content
4. Extract entities
5. Store to databases
"""

import os
import time
from typing import List, Optional, Dict, Any
from pathlib import Path

from src.parsers import ParserFactory
from src.processors.cleaner import TextCleaner
from src.processors.chunker import SmartChunker
from src.processors.entity_extractor import EntityExtractor
from src.storage import StorageManager
from src.models.entities import Document, ProcessingResult, Chunk, Entity, Relation
from src.models.patterns import SoCPatterns


class EmbeddingModel:
    """Wrapper for BGE-M3 embedding model"""

    def __init__(self, config: dict):
        self.config = config
        self.model_name = config.get('model_name', 'BAAI/bge-m3')
        self.device = config.get('device', 'cpu')
        self.batch_size = config.get('batch_size', 32)
        self.dimension = config.get('dimension', 1024)
        self.cache_dir = config.get('cache_dir', './cache/models')

        self.model = None
        self._load_model()

    def _load_model(self):
        """Load BGE-M3 model"""
        try:
            from FlagEmbedding import BGEM3FlagModel
            self.model = BGEM3FlagModel(
                model_name_or_path=self.model_name,
                device=self.device,
                normalize_embeddings=True,
            )
        except ImportError:
            print("FlagEmbedding not installed. Install with: pip install FlagEmbedding")
            self.model = None
        except Exception as e:
            print(f"Failed to load embedding model: {e}")
            self.model = None

    def encode(self, texts: List[str]) -> Any:
        """
        Generate embeddings for texts.

        Args:
            texts: List of text strings

        Returns:
            Embedding array
        """
        if self.model is None:
            raise RuntimeError("Embedding model not loaded")

        return self.model.encode(
            texts,
            batch_size=self.batch_size,
            return_dense=True,
        )

    def encode_single(self, text: str) -> List[float]:
        """
        Generate embedding for a single text.

        Args:
            text: Text string

        Returns:
            Embedding vector as list
        """
        if self.model is None:
            raise RuntimeError("Embedding model not loaded")

        result = self.model.encode(text, return_dense=True)
        return result['dense_vecs'].tolist()


class ProcessingPipeline:
    """
    Main ETL pipeline for processing SoC documents.

    Coordinates:
    - Document parsing
    - Text cleaning
    - Content chunking
    - Entity extraction
    - Vector generation
    - Database storage
    """

    def __init__(self, config: dict):
        """
        Initialize processing pipeline.

        Args:
            config: Configuration dictionary
        """
        self.config = config
        self.dry_run = config.get('etl', {}).get('dry_run', True)

        # Initialize components
        self.parser_factory = ParserFactory(config=config.get('parsing', {}))
        self.cleaner = TextCleaner(config.get('processing', {}).get('cleaning', {}))
        self.chunker = SmartChunker(config.get('processing', {}).get('chunking', {}))
        self.entity_extractor = EntityExtractor(config.get('entity_extraction', {}))
        self.storage = StorageManager(config)

        # Initialize embedding model
        embedding_config = config.get('embedding', {})
        self.embedding_model = EmbeddingModel(embedding_config)

    def process_document(self, file_path: str) -> ProcessingResult:
        """
        Process a single document through the full pipeline.

        Args:
            file_path: Path to document file

        Returns:
            ProcessingResult with statistics and any errors
        """
        start_time = time.time()
        result = ProcessingResult(source=file_path, success=False)

        try:
            print(f"Processing: {file_path}")

            # Step 1: Parse document
            print("  [1/6] Parsing document...")
            document = self.parser_factory.parse(file_path)
            print(f"       Found {len(document.sections)} sections")

            # Step 2: Clean text
            print("  [2/6] Cleaning text...")
            document = self.cleaner.clean(document)

            # Step 3: Chunk content
            print("  [3/6] Chunking content...")
            chunks = self.chunker.chunk(document)
            result.chunks_count = len(chunks)
            print(f"       Created {len(chunks)} chunks")

            # Step 4: Extract entities
            print("  [4/6] Extracting entities...")
            entities, relations = self.entity_extractor.extract(chunks)
            result.entities_count = len(entities)
            result.relations_count = len(relations)
            print(f"       Extracted {len(entities)} entities, {len(relations)} relations")

            # Link entities to chunks
            self._link_entities_to_chunks(chunks, entities)

            if self.dry_run:
                print("  [5/6] DRY RUN: Skipping database writes...")
                print("  [6/6] DRY RUN: Skipping vector generation...")
            else:
                # Step 5: Store to databases
                print("  [5/6] Storing to databases...")

                # Store entities and relations in Neo4j
                entity_count = self.storage.graph_store.insert_entities(entities)
                relation_count = self.storage.graph_store.insert_relations(relations)
                print(f"       Stored {entity_count} entities, {relation_count} relations")

                # Link chunks to entities
                chunk_entity_count = self.storage.graph_store.link_chunks_to_entities(
                    [c.id for c in chunks],
                    [e.name for e in entities],
                    file_path
                )
                print(f"       Created {chunk_entity_count} chunk-entity links")

                # Step 6: Generate and store embeddings
                print("  [6/6] Generating embeddings...")
                embeddings = self._generate_embeddings(chunks)
                chunk_count = self.storage.vector_store.insert_chunks(chunks, embeddings)
                print(f"       Stored {chunk_count} chunks with embeddings")

            result.success = True
            result.chunks = chunks
            result.entities = entities
            result.relations = relations

        except Exception as e:
            result.errors.append(str(e))
            print(f"  ERROR: {e}")

        result.processing_time = time.time() - start_time
        return result

    def _link_entities_to_chunks(self, chunks: List[Chunk], entities: List[Entity]):
        """Link entities to their source chunks"""
        # Create entity name -> list of chunks mapping
        for entity in entities:
            if entity.chunk_id:
                # Find the chunk and add entity reference
                for chunk in chunks:
                    if chunk.id == entity.chunk_id:
                        if entity.name not in chunk.entity_ids:
                            chunk.entity_ids.append(entity.name)
                        break

    def _generate_embeddings(self, chunks: List[Chunk]) -> Any:
        """Generate embeddings for chunks"""
        if not chunks:
            return None

        texts = [chunk.content for chunk in chunks]
        return self.embedding_model.encode(texts)

    def process_directory(
        self,
        dir_path: str,
        pattern: str = "**/*.{docx,pptx,md,txt}",
        recursive: bool = True
    ) -> Dict[str, Any]:
        """
        Process all documents in a directory.

        Args:
            dir_path: Path to directory
            pattern: Glob pattern for files
            recursive: Whether to search recursively

        Returns:
            Summary dictionary
        """
        dir_path = Path(dir_path)
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {dir_path}")

        # Find matching files
        if recursive:
            files = list(dir_path.rglob(pattern.replace("**/", "")))
        else:
            files = list(dir_path.glob(pattern))

        # Filter out directories
        files = [f for f in files if f.is_file()]

        print(f"\nFound {len(files)} files to process")

        results = []
        for file_path in files:
            result = self.process_document(str(file_path))
            results.append(result)
            print(f"  Completed in {result.processing_time:.2f}s\n")

        # Generate summary
        summary = self._generate_summary(results)
        return summary

    def _generate_summary(self, results: List[ProcessingResult]) -> Dict[str, Any]:
        """Generate summary from processing results"""
        return {
            'total_files': len(results),
            'success_count': sum(1 for r in results if r.success),
            'failed_count': sum(1 for r in results if not r.success),
            'total_chunks': sum(r.chunks_count for r in results),
            'total_entities': sum(r.entities_count for r in results),
            'total_relations': sum(r.relations_count for r in results),
            'total_time': sum(r.processing_time for r in results),
            'errors': [{'source': r.source, 'errors': r.errors} for r in results if r.errors],
        }

    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        return self.storage.get_stats()

    def close(self):
        """Close all connections"""
        self.storage.close()


def process_files(
    paths: List[str],
    config: dict
) -> List[ProcessingResult]:
    """
    Convenience function to process multiple files/paths.

    Args:
        paths: List of file or directory paths
        config: Configuration dictionary

    Returns:
        List of processing results
    """
    pipeline = ProcessingPipeline(config)
    results = []

    try:
        for path in paths:
            path_obj = Path(path)

            if path_obj.is_file():
                result = pipeline.process_document(path)
                results.append(result)
            elif path_obj.is_dir():
                summary = pipeline.process_directory(path)
                print(f"\nDirectory processing summary:")
                print(f"  Total files: {summary['total_files']}")
                print(f"  Success: {summary['success_count']}")
                print(f"  Failed: {summary['failed_count']}")
                print(f"  Total chunks: {summary['total_chunks']}")
                print(f"  Total entities: {summary['total_entities']}")
                print(f"  Total relations: {summary['total_relations']}")
                print(f"  Total time: {summary['total_time']:.2f}s")
            else:
                print(f"Path not found: {path}")

    finally:
        pipeline.close()

    return results
