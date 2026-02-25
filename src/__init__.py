"""SoC Chip Data Cleaning Tool

A tool for processing SoC (System on Chip) documentation and extracting
structured knowledge for vector and graph databases.
"""

__version__ = "1.0.0"
__author__ = "SoC Data Team"

from src.models.entities import (
    Entity,
    Relation,
    Chunk,
    Document,
    ProcessingResult,
    EntityType,
    RelationType,
    ChunkType,
)

from src.parsers import ParserFactory, parse_document
from src.processors.cleaner import TextCleaner
from src.processors.chunker import SmartChunker
from src.processors.entity_extractor import EntityExtractor
from src.storage import StorageManager, PGVectorStore, Neo4jGraphStore

__all__ = [
    # Version
    "__version__",
    # Models
    "Entity",
    "Relation",
    "Chunk",
    "Document",
    "ProcessingResult",
    "EntityType",
    "RelationType",
    "ChunkType",
    # Parsers
    "ParserFactory",
    "parse_document",
    # Processors
    "TextCleaner",
    "SmartChunker",
    "EntityExtractor",
    # Storage
    "StorageManager",
    "PGVectorStore",
    "Neo4jGraphStore",
]
