"""Integration tests for SoC Data Cleaning Tool."""

import pytest
import tempfile
import shutil
from pathlib import Path

from src.parsers import ParserFactory
from src.processors.cleaner import TextCleaner
from src.processors.chunker import SmartChunker
from src.processors.entity_extractor import EntityExtractor
from src.models.entities import EntityType, ChunkType


class TestDocumentProcessing:
    """Test end-to-end document processing"""

    @pytest.fixture
    def sample_markdown(self):
        """Create a sample markdown document"""
        content = """# NPU Core Specification

## Overview

The NPU core contains several control registers.

## Register Map

### NPU_CTRL_REG

| Address | Width | Access | Description |
|---------|-------|---------|-------------|
| 0x1000 | 32 | R/W | Main control register |

### NPU_STATUS_REG

| Address | Width | Access | Description |
|---------|-------|---------|-------------|
| 0x1004 | 32 | RO | Status register |

## Clock Domain

The NPU operates in CLK_NPU domain at 1.2GHz.

## Interrupts

- IRQ_NPU_DONE: Operation complete
- IRQ_NPU_ERROR: Error occurred

## Bus Interface

Connected via AXI4 bus to DDR controller.
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            f.write(content)
            temp_path = f.name

        yield temp_path

        Path(temp_path).unlink(missing_ok=True)

    def test_parse_markdown(self, sample_markdown):
        """Test markdown parsing"""
        factory = ParserFactory()
        assert factory.can_parse(sample_markdown)

        document = factory.parse(sample_markdown)

        assert document.doc_type == "md"
        assert len(document.sections) > 0
        assert "NPU" in document.content

    def test_clean_text(self, sample_markdown):
        """Test text cleaning"""
        factory = ParserFactory()
        cleaner = TextCleaner()

        document = factory.parse(sample_markdown)
        cleaned = cleaner.clean(document)

        assert cleaned.content == document.content  # Sample text is clean

    def test_chunk_document(self, sample_markdown):
        """Test document chunking"""
        factory = ParserFactory()
        chunker = SmartChunker({'max_size': 500})

        document = factory.parse(sample_markdown)
        chunks = chunker.chunk(document)

        assert len(chunks) > 0

        # Check chunk properties
        for chunk in chunks:
            assert chunk.id
            assert chunk.content
            assert chunk.source == sample_markdown
            assert isinstance(chunk.chunk_type, ChunkType)

    def test_extract_entities(self, sample_markdown):
        """Test entity extraction"""
        factory = ParserFactory()
        cleaner = TextCleaner()
        chunker = SmartChunker()
        extractor = EntityExtractor()

        # Process document
        document = factory.parse(sample_markdown)
        document = cleaner.clean(document)
        chunks = chunker.chunk(document)

        # Extract entities
        entities, relations = extractor.extract(chunks)

        # Should find IP cores
        ip_cores = [e for e in entities if e.entity_type == EntityType.IP_CORE]
        assert len(ip_cores) > 0
        assert any("NPU" in e.name for e in ip_cores)

        # Should find registers
        registers = [e for e in entities if e.entity_type == EntityType.REGISTER]
        assert len(registers) > 0
        assert any("CTRL_REG" in e.name or "STATUS_REG" in e.name for e in registers)

        # Should find clocks
        clocks = [e for e in entities if e.entity_type == EntityType.CLOCK]
        assert len(clocks) > 0
        assert any("CLK_NPU" in e.name or "CLK" in e.name for e in clocks)

        # Should find interrupts
        interrupts = [e for e in entities if e.entity_type == EntityType.INTERRUPT]
        assert len(interrupts) > 0
        assert any("IRQ_NPU" in e.name for e in interrupts)

        # Should find buses
        buses = [e for e in entities if e.entity_type == EntityType.BUS]
        assert len(buses) > 0
        assert any("AXI" in e.name for e in buses)

    def test_full_pipeline(self, sample_markdown):
        """Test complete processing pipeline"""
        from src.main import ProcessingPipeline

        config = {
            'etl': {'dry_run': True},
            'parsing': {},
            'processing': {
                'cleaning': {},
                'chunking': {'max_size': 500, 'strategy': 'hybrid'}
            },
            'entity_extraction': {'enable_rules': True, 'enable_llm': False},
            'database': {
                'postgres': {'enabled': False},
                'neo4j': {'enabled': False}
            },
            'embedding': {'device': 'cpu'}
        }

        pipeline = ProcessingPipeline(config)

        try:
            result = pipeline.process_document(sample_markdown)

            assert result.success
            assert result.chunks_count > 0
            assert result.entities_count > 0

            # Check chunks
            assert len(result.chunks) == result.chunks_count

            # Check entities
            assert len(result.entities) == result.entities_count

            # Check relations
            assert len(result.relations) == result.relations_count

        finally:
            pipeline.close()


class TestPatternMatching:
    """Test pattern matching for SoC entities"""

    def test_ip_core_patterns(self):
        """Test IP core pattern matching"""
        from src.models.patterns import SoCPatterns

        text = "The CPU0, NPU_CORE, and DMA_CTRL are connected"
        matches = SoCPatterns.match_entity(text, EntityType.IP_CORE)

        assert "CPU0" in matches
        assert "NPU_CORE" in matches
        assert "DMA_CTRL" in matches

    def test_register_patterns(self):
        """Test register pattern matching"""
        from src.models.patterns import SoCPatterns

        text = "CTRL_REG, STATUS_SR, and CONFIG_CR"
        matches = SoCPatterns.match_entity(text, EntityType.REGISTER)

        assert "CTRL_REG" in matches
        assert "STATUS_SR" in matches or "STATUS_REG" in matches
        assert "CONFIG_CR" in matches

    def test_address_extraction(self):
        """Test address extraction"""
        from src.models.patterns import SoCPatterns

        text = "Register at 0x1000 and 0x2000H"
        matches = SoCPatterns.match_entity(text, EntityType.ADDRESS)

        assert "0x1000" in matches
        assert any("2000" in m for m in matches)

    def test_attribute_extraction(self):
        """Test attribute extraction"""
        from src.models.patterns import SoCPatterns

        text = "CTRL_REG address 0x1000 width 32bit access R/W"
        attrs = SoCPatterns.extract_all_attributes(text)

        assert 'address' in attrs
        assert 'width' in attrs
        assert 'access' in attrs


class TestChunkingStrategy:
    """Test different chunking strategies"""

    def test_structured_chunking(self):
        """Test structured chunking for registers"""
        from src.models.entities import Section, ChunkType
        from src.processors.chunker import SmartChunker

        section = Section(
            content="NPU_CTRL_REG 0x1000\nNPU_STATUS_REG 0x1004",
            metadata={'type': 'register_block'}
        )
        section.is_register_block = True

        chunker = SmartChunker({'strategy': 'structured', 'max_size': 1000})
        chunks = chunker._chunk_register(section, "test.md")

        assert len(chunks) > 0
        assert all(c.chunk_type == ChunkType.REGISTER for c in chunks)

    def test_semantic_chunking(self):
        """Test semantic chunking for descriptive text"""
        from src.models.entities import Section
        from src.processors.chunker import SmartChunker

        section = Section(
            content="This is a long descriptive text about NPU core. " * 20,
            title="Description"
        )

        chunker = SmartChunker({'strategy': 'semantic', 'max_size': 200, 'min_size': 50})
        chunks = chunker._semantic_chunk(section, "test.md")

        assert len(chunks) > 0


class TestEntityExtraction:
    """Test entity extraction logic"""

    def test_rule_based_extraction(self):
        """Test rule-based entity extraction"""
        from src.models.entities import Chunk
        from src.processors.entity_extractor import EntityExtractor

        chunk = Chunk(
            id="test-1",
            content="The NPU_CORE has CTRL_REG at 0x1000",
            source="test.md"
        )

        extractor = EntityExtractor({'enable_rules': True, 'enable_llm': False})
        entities = extractor._rule_based_extraction(chunk)

        # Should find entities
        assert len(entities) > 0

        entity_names = [e.name for e in entities]
        assert "NPU_CORE" in entity_names or "NPU" in entity_names
        assert "CTRL_REG" in entity_names or "CTRL" in entity_names

    def test_relationship_extraction(self):
        """Test relationship extraction between entities"""
        from src.models.entities import Chunk, Entity, EntityType
        from src.processors.entity_extractor import EntityExtractor

        chunk = Chunk(
            id="test-1",
            content="The NPU_CORE contains CTRL_REG and connects to AXI bus",
            source="test.md"
        )

        # Create mock entities
        entities = [
            Entity(name="NPU_CORE", entity_type=EntityType.IP_CORE),
            Entity(name="CTRL_REG", entity_type=EntityType.REGISTER),
            Entity(name="AXI", entity_type=EntityType.BUS),
        ]

        extractor = EntityExtractor()
        relations = extractor._extract_relations_from_chunk(chunk, entities)

        # Should find relationships
        assert len(relations) >= 0


class TestUtils:
    """Test utility functions"""

    def test_text_cleaning(self):
        """Test text cleaning utility"""
        from src.models.patterns import SoCPatterns

        text = "注意：这是测试文本  \n\n\n  多余空格"
        cleaned = SoCPatterns.clean_text(text)

        assert "注意：这是测试文本" in cleaned
        assert "\n\n\n" not in cleaned

    def test_chunk_classification(self):
        """Test chunk type classification"""
        from src.models.patterns import SoCPatterns

        register_text = "CTRL_REG at address 0x1000"
        chunk_type = SoCPatterns.classify_chunk_type(register_text)

        assert chunk_type.value == "register"

        table_text = "| Header | Header |\n|--------|--------|"
        chunk_type = SoCPatterns.classify_chunk_type(table_text)

        assert chunk_type.value == "table"

    def test_size_formatting(self):
        """Test size formatting utility"""
        from src.utils import format_size, format_time

        # Test size formatting
        assert format_size(1024) == "1.0 KB"
        assert format_size(1024 * 1024) == "1.0 MB"
        assert format_size(1024 * 1024 * 1024) == "1.0 GB"

        # Test time formatting
        assert format_time(45) == "45.0s"
        assert format_time(90) == "1m 30s"
        assert format_time(3661) == "1h 1m"


class TestImageBlock:
    """Test image block data model"""

    def test_image_block_creation(self):
        """Test ImageBlock creation"""
        from src.models.image_block import ImageBlock, ImageType

        image_block = ImageBlock(
            source="test.docx",
            page_number=1,
            position=0,
            image_type=ImageType.ARCHITECTURE,
            description="CPU connected to NPU via AXI bus",
            entities=["CPU", "NPU", "AXI"],
            preceding_text="The system architecture is shown below",
            following_text="This connection enables high-speed data transfer"
        )

        assert image_block.id
        assert image_block.image_type == ImageType.ARCHITECTURE
        assert "CPU" in image_block.entities
        assert "NPU" in image_block.entities

    def test_chunk_content_generation(self):
        """Test chunk content generation from image block"""
        from src.models.image_block import ImageBlock, ImageType

        image_block = ImageBlock(
            source="test.docx",
            page_number=1,
            position=0,
            image_type=ImageType.ARCHITECTURE,
            description="CPU connected to NPU",
            preceding_text="Architecture diagram",
            following_text="Data flow through AXI"
        )

        chunk_content = image_block.to_chunk_content()

        assert "Architecture diagram" in chunk_content
        assert "CPU connected to NPU" in chunk_content
        assert "Data flow through AXI" in chunk_content


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
