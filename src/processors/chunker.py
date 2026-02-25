"""Text Chunker

Splits documents into chunks for embedding and storage.
Uses hybrid strategy: structured + semantic chunking.
"""

import re
from typing import List, Optional
from dataclasses import dataclass

from src.models.entities import Document, Section, Chunk, ChunkType
from src.models.patterns import SoCPatterns


class SmartChunker:
    """
    Hybrid chunker that uses different strategies based on content type.

    Strategy:
    1. Structured content (registers, tables, code): Keep together
    2. Descriptive text: Semantic chunking
    3. Mixed: Hybrid approach
    """

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.patterns = SoCPatterns()

        # Chunk size settings
        self.max_size = self.config.get('max_size', 1000)
        self.min_size = self.config.get('min_size', 100)
        self.overlap = self.config.get('overlap', 100)
        self.strategy = self.config.get('strategy', 'hybrid')  # structured, semantic, hybrid

    def chunk(self, document: Document) -> List[Chunk]:
        """
        Chunk a document into smaller pieces.

        Args:
            document: Document to chunk

        Returns:
            List of chunks
        """
        chunks = []

        for section in document.sections:
            section_chunks = self._chunk_section(section, document.source)
            chunks.extend(section_chunks)

        # Ensure minimum size
        chunks = self._merge_small_chunks(chunks)

        return chunks

    def _chunk_section(self, section: Section, source: str) -> List[Chunk]:
        """Chunk a single section"""
        content_type = self._classify_content(section)

        if content_type == "register":
            return self._chunk_register(section, source)
        elif content_type == "table":
            return self._chunk_table(section, source)
        elif content_type == "code":
            return self._chunk_code(section, source)
        elif self.strategy == "semantic" or content_type == "discussion":
            return self._semantic_chunk(section, source)
        else:
            return self._hybrid_chunk(section, source)

    def _classify_content(self, section: Section) -> str:
        """Classify content type of a section"""
        # Check explicit flags
        if section.is_register_block or section.is_table or section.is_code_block:
            if section.is_register_block:
                return "register"
            elif section.is_table:
                return "table"
            else:
                return "code"

        # Use patterns to detect
        if self.patterns.PROTECTION_PATTERNS['register_definition'].search(section.content):
            return "register"

        if self.patterns.PROTECTION_PATTERNS['table'].search(section.content):
            return "table"

        # Check for code blocks
        for pattern in self.patterns.STRUCTURE_PATTERNS['code_blocks']:
            if pattern.search(section.content):
                return "code"

        # Check for discussion markers
        discussion_markers = ['会议', '讨论', '问题', '分析', 'issue', 'discussion', 'problem', 'record']
        content_lower = section.content.lower()
        if any(marker in content_lower for marker in discussion_markers):
            return "discussion"

        # Default
        return "text"

    def _chunk_register(self, section: Section, source: str) -> List[Chunk]:
        """
        Chunk register definitions.
        Each complete register definition is kept together.
        """
        chunks = []

        # Split by register patterns
        register_pattern = re.compile(r'(?=\b[A-Z_]+_(?:REG|REGISTER|CR|SR|DR)\b)')

        parts = register_pattern.split(section.content)
        parts = [p for p in parts if p.strip()]

        for i, part in enumerate(parts):
            if len(part) >= self.min_size:
                chunk = Chunk(
                    content=part.strip(),
                    chunk_type=ChunkType.REGISTER,
                    source=source,
                    section_name=section.title,
                    metadata={
                        'level': section.level,
                        'strategy': 'structured',
                    }
                )
                chunks.append(chunk)

        return chunks

    def _chunk_table(self, section: Section, source: str) -> List[Chunk]:
        """
        Chunk table content.
        Keep each complete table together.
        """
        chunk = Chunk(
            content=section.content.strip(),
            chunk_type=ChunkType.TABLE,
            source=source,
            section_name=section.title,
            metadata={
                'level': section.level,
                'strategy': 'structured',
                'rows': section.metadata.get('rows'),
                'columns': section.metadata.get('columns'),
            }
        )

        return [chunk]

    def _chunk_code(self, section: Section, source: str) -> List[Chunk]:
        """
        Chunk code blocks.
        Keep each complete code block together.
        """
        chunk = Chunk(
            content=section.content.strip(),
            chunk_type=ChunkType.CODE,
            source=source,
            section_name=section.title,
            metadata={
                'level': section.level,
                'strategy': 'structured',
            }
        )

        return [chunk]

    def _semantic_chunk(self, section: Section, source: str) -> List[Chunk]:
        """
        Chunk using semantic boundaries.
        Split by sentences and paragraphs.
        """
        chunks = []

        # Split by sentences
        sentences = re.split(r'(?<=[。！？.!?])\s+', section.content)
        sentences = [s.strip() for s in sentences if s.strip()]

        current_chunk = ""
        current_size = 0

        for sentence in sentences:
            sentence_size = len(sentence)

            if current_size + sentence_size > self.max_size and current_size >= self.min_size:
                # Create chunk
                if current_chunk:
                    chunk = Chunk(
                        content=current_chunk.strip(),
                        chunk_type=ChunkType.TEXT,
                        source=source,
                        section_name=section.title,
                        metadata={
                            'level': section.level,
                            'strategy': 'semantic',
                        }
                    )
                    chunks.append(chunk)

                # Start new chunk with overlap
                if self.overlap > 0:
                    # Keep last sentences for overlap
                    overlap_text = self._get_overlap_text(current_chunk)
                    current_chunk = overlap_text + " " + sentence
                    current_size = len(current_chunk)
                else:
                    current_chunk = sentence
                    current_size = sentence_size
            else:
                # Add to current chunk
                if current_chunk:
                    current_chunk += " "
                current_chunk += sentence
                current_size += sentence_size + 1

        # Don't forget the last chunk
        if current_chunk and len(current_chunk) >= self.min_size:
            chunk = Chunk(
                content=current_chunk.strip(),
                chunk_type=ChunkType.TEXT,
                source=source,
                section_name=section.title,
                metadata={
                    'level': section.level,
                    'strategy': 'semantic',
                }
            )
            chunks.append(chunk)

        return chunks

    def _hybrid_chunk(self, section: Section, source: str) -> List[Chunk]:
        """
        Hybrid chunking: try to keep semantic units together.
        """
        chunks = []

        # First try paragraph-based chunking
        paragraphs = section.content.split('\n\n')
        paragraphs = [p.strip() for p in paragraphs if p.strip()]

        current_chunk = ""
        current_size = 0

        for para in paragraphs:
            para_size = len(para)

            if current_size + para_size > self.max_size and current_size >= self.min_size:
                if current_chunk:
                    chunk = Chunk(
                        content=current_chunk.strip(),
                        chunk_type=self.patterns.classify_chunk_type(current_chunk),
                        source=source,
                        section_name=section.title,
                        metadata={
                            'level': section.level,
                            'strategy': 'hybrid',
                        }
                    )
                    chunks.append(chunk)

                # Start new chunk
                if self.overlap > 0:
                    overlap_text = self._get_overlap_text(current_chunk)
                    current_chunk = overlap_text + "\n\n" + para
                    current_size = len(current_chunk)
                else:
                    current_chunk = para
                    current_size = para_size
            else:
                if current_chunk:
                    current_chunk += "\n\n"
                current_chunk += para
                current_size += para_size + 2

        # Last chunk
        if current_chunk and len(current_chunk) >= self.min_size:
            chunk = Chunk(
                content=current_chunk.strip(),
                chunk_type=self.patterns.classify_chunk_type(current_chunk),
                source=source,
                section_name=section.title,
                metadata={
                    'level': section.level,
                    'strategy': 'hybrid',
                }
            )
            chunks.append(chunk)

        return chunks

    def _get_overlap_text(self, text: str) -> str:
        """Get overlap text from current chunk"""
        if self.overlap <= 0:
            return ""

        # Get last N characters
        if len(text) > self.overlap:
            return text[-self.overlap:]
        return text

    def _merge_small_chunks(self, chunks: List[Chunk]) -> List[Chunk]:
        """Merge chunks that are too small"""
        if not chunks:
            return chunks

        merged = []
        current = None

        for chunk in chunks:
            if current is None:
                current = chunk
            elif len(current.content) + len(chunk.content) <= self.max_size:
                # Merge
                current.content += "\n\n" + chunk.content
                current.chunk_type = ChunkType.MIXED
            else:
                if len(current.content) >= self.min_size:
                    merged.append(current)
                current = chunk

        if current and len(current.content) >= self.min_size:
            merged.append(current)

        return merged

    def protect_entities(self, chunks: List[Chunk]) -> List[Chunk]:
        """
        Ensure entities are not split across chunks.
        Adjust chunk boundaries if needed.
        """
        protected = []

        for chunk in chunks:
            # Check if chunk boundary cuts an entity
            if self._is_cutting_entity(chunk):
                # Extend chunk boundary
                chunk = self._extend_chunk(chunk)
            protected.append(chunk)

        return protected

    def _is_cutting_entity(self, chunk: Chunk) -> bool:
        """Check if chunk cuts an entity"""
        # Look for incomplete patterns at the end
        incomplete_patterns = [
            r'[A-Z_]+_$',  # Ends with underscore
            r'\b[A-Z_]+$',  # Ends with uppercase letters
        ]

        for pattern in incomplete_patterns:
            if re.search(pattern, chunk.content[-20:]):
                return True

        return False

    def _extend_chunk(self, chunk: Chunk) -> Chunk:
        """Extend chunk to complete entity (placeholder)"""
        # In a real implementation, we would look ahead to complete the entity
        # For now, just return the chunk as-is
        return chunk


def chunk_document(document: Document, config: Optional[dict] = None) -> List[Chunk]:
    """
    Convenience function to chunk a document.

    Args:
        document: Document to chunk
        config: Optional configuration

    Returns:
        List of chunks
    """
    chunker = SmartChunker(config)
    return chunker.chunk(document)
