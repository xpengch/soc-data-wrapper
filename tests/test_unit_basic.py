"""Basic unit tests for SoC Data Cleaning Tool.

These tests don't require external dependencies like python-docx.
"""

import pytest
import sys
import os

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestPatternMatching:
    """Test pattern matching for SoC entities"""

    def test_ip_core_extraction(self):
        """Test IP core entity extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

        text = "The CPU0 and NPU_CORE are connected via DMA_CTRL."
        matches = SoCPatterns.match_entity(text, EntityType.IP_CORE)

        assert "CPU0" in matches
        assert "NPU_CORE" in matches
        assert "DMA_CTRL" in matches

    def test_register_extraction(self):
        """Test register entity extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

        text = "CTRL_REG at address 0x1000 controls the operation."
        matches = SoCPatterns.match_entity(text, EntityType.REGISTER)

        assert "CTRL_REG" in matches

    def test_bus_extraction(self):
        """Test bus interface extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

        text = "The module uses AXI4 and APB buses."
        matches = SoCPatterns.match_entity(text, EntityType.BUS)

        assert "AXI" in matches or "AXI4" in matches
        assert "APB" in matches

    def test_interrupt_extraction(self):
        """Test interrupt extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

        text = "IRQ_NPU_DONE indicates completion."
        matches = SoCPatterns.match_entity(text, EntityType.INTERRUPT)

        assert "IRQ_NPU_DONE" in matches

    def test_clock_extraction(self):
        """Test clock domain extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

        text = "CLK_NPU runs at 1.2GHz."
        matches = SoCPatterns.match_entity(text, EntityType.CLOCK)

        assert "CLK_NPU" in matches

    def test_address_extraction(self):
        """Test address extraction"""
        from src.models.patterns import SoCPatterns
        from src.models.entities import EntityType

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

    def test_text_cleaning(self):
        """Test text cleaning"""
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


class TestEntityModels:
    """Test entity data models"""

    def test_entity_creation(self):
        """Test Entity creation"""
        from src.models.entities import Entity, EntityType

        entity = Entity(
            name="NPU_CORE",
            entity_type=EntityType.IP_CORE,
            description="Neural Processing Unit",
            source="test.docx"
        )

        assert entity.name == "NPU_CORE"
        assert entity.entity_type == EntityType.IP_CORE
        assert entity.description == "Neural Processing Unit"

    def test_entity_to_dict(self):
        """Test Entity serialization"""
        from src.models.entities import Entity, EntityType

        entity = Entity(
            name="CTRL_REG",
            entity_type=EntityType.REGISTER,
            attributes={"address": "0x1000", "width": 32}
        )

        entity_dict = entity.to_dict()

        assert entity_dict['name'] == "CTRL_REG"
        assert entity_dict['type'] == "register"
        assert entity_dict['attributes']['address'] == "0x1000"

    def test_chunk_creation(self):
        """Test Chunk creation"""
        from src.models.entities import Chunk, ChunkType

        chunk = Chunk(
            content="Test content",
            chunk_type=ChunkType.TEXT,
            source="test.md"
        )

        assert chunk.id
        assert chunk.content == "Test content"
        assert chunk.chunk_type == ChunkType.TEXT

    def test_relation_creation(self):
        """Test Relation creation"""
        from src.models.entities import Relation, RelationType, EntityType

        relation = Relation(
            source="NPU_CORE",
            target="CTRL_REG",
            relation_type=RelationType.HAS_REG,
            source_type=EntityType.IP_CORE,
            target_type=EntityType.REGISTER
        )

        assert relation.source == "NPU_CORE"
        assert relation.target == "CTRL_REG"
        assert relation.relation_type == RelationType.HAS_REG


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
            description="CPU connected to NPU",
            entities=["CPU", "NPU"]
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
            description="CPU connected to NPU via AXI",
            preceding_text="Architecture shown below",
            following_text="Connection enables data transfer"
        )

        chunk_content = image_block.to_chunk_content()

        assert "Architecture shown below" in chunk_content
        assert "CPU connected to NPU" in chunk_content
        assert "AXI" in chunk_content
        assert "Connection enables data transfer" in chunk_content


class TestUtils:
    """Test utility functions"""

    def test_format_size(self):
        """Test size formatting"""
        from src.utils import format_size

        assert format_size(1024) == "1.0 KB"
        assert format_size(1024 * 1024) == "1.0 MB"
        assert format_size(1024 * 1024 * 1024) == "1.0 GB"

    def test_format_time(self):
        """Test time formatting"""
        from src.utils import format_time

        assert format_time(45) == "45.0s"
        assert format_time(90) == "1m 30s"
        assert format_time(3661) == "1h 1m"

    def test_ensure_dir(self):
        """Test directory creation"""
        from src.utils import ensure_dir
        import tempfile
        import shutil

        temp_dir = tempfile.mkdtemp()
        try:
            test_path = os.path.join(temp_dir, "test_subdir", "nested")
            result = ensure_dir(test_path)

            assert result.exists()
            assert result.is_dir()

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_batch_iterable(self):
        """Test batch splitting"""
        from src.utils import batch_iterable

        items = list(range(10))
        batches = list(batch_iterable(items, batch_size=3))

        assert len(batches) == 4
        assert batches[0] == [0, 1, 2]
        assert batches[1] == [3, 4, 5]
        assert batches[2] == [6, 7, 8]
        assert batches[3] == [9]


class TestConfigValidation:
    """Test configuration validation"""

    def test_validate_config_with_valid_config(self):
        """Test validation with valid configuration"""
        from src.utils import validate_config

        config = {
            'database': {
                'postgres': {
                    'host': 'localhost',
                    'port': 5432,
                    'database': 'test_db',
                    'user': 'test_user'
                }
            },
            'etl': {
                'dry_run': True
            },
            'embedding': {
                'model_name': 'test-model'
            }
        }

        is_valid, errors = validate_config(config)

        assert is_valid
        assert len(errors) == 0

    def test_validate_config_with_missing_sections(self):
        """Test validation with missing required sections"""
        from src.utils import validate_config

        config = {
            'etl': {
                'dry_run': True
            }
        }

        is_valid, errors = validate_config(config)

        assert not is_valid
        assert len(errors) > 0
        assert any('database' in error for error in errors)

    def test_validate_config_with_invalid_postgres_config(self):
        """Test validation with incomplete PostgreSQL config"""
        from src.utils import validate_config

        config = {
            'database': {
                'postgres': {
                    'host': 'localhost'
                    # Missing port, database, user
                },
                'neo4j': {
                    'uri': 'bolt://localhost:7687',
                    'user': 'neo4j'
                }
            },
            'etl': {'dry_run': True},
            'embedding': {'model_name': 'test'}
        }

        is_valid, errors = validate_config(config)

        # Should have errors about missing fields
        assert not is_valid
        assert len(errors) > 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
