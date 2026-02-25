"""Standalone unit tests.

These tests can run without external dependencies.
"""

import pytest
import sys
import os
from pathlib import Path

# Add src directory to path
src_dir = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_dir))


class TestPatternMatching:
    """Test SoC pattern matching"""

    def test_ip_core_patterns(self):
        """Test IP core pattern matching"""
        from models.patterns import SoCPatterns, EntityType

        text = "The CPU0, NPU_CORE, and DMA_CTRL are connected"
        matches = SoCPatterns.match_entity(text, EntityType.IP_CORE)

        assert "CPU0" in matches
        assert "NPU_CORE" in matches
        assert "DMA_CTRL" in matches

    def test_register_patterns(self):
        """Test register pattern matching"""
        from models.patterns import SoCPatterns, EntityType

        text = "CTRL_REG, STATUS_SR, and CONFIG_CR"
        matches = SoCPatterns.match_entity(text, EntityType.REGISTER)

        assert "CTRL_REG" in matches
        assert "STATUS_SR" in matches or "STATUS_REG" in matches
        assert "CONFIG_CR" in matches

    def test_bus_patterns(self):
        """Test bus interface extraction"""
        from models.patterns import SoCPatterns, EntityType

        text = "The module uses AXI4 and APB buses."
        matches = SoCPatterns.match_entity(text, EntityType.BUS)

        assert "AXI" in matches or "AXI4" in matches
        assert "APB" in matches

    def test_interrupt_patterns(self):
        """Test interrupt extraction"""
        from models.patterns import SoCPatterns, EntityType

        text = "IRQ_NPU_DONE indicates completion."
        matches = SoCPatterns.match_entity(text, EntityType.INTERRUPT)

        assert "IRQ_NPU_DONE" in matches

    def test_clock_patterns(self):
        """Test clock domain extraction"""
        from models.patterns import SoCPatterns, EntityType

        text = "CLK_NPU runs at 1.2GHz."
        matches = SoCPatterns.match_entity(text, EntityType.CLOCK)

        assert "CLK_NPU" in matches

    def test_address_extraction(self):
        """Test address extraction"""
        from models.patterns import SoCPatterns, EntityType

        text = "Register at 0x1000 and 0x2000H"
        matches = SoCPatterns.match_entity(text, EntityType.ADDRESS)

        assert "0x1000" in matches
        assert any("2000" in m for m in list(matches))

    def test_attribute_extraction(self):
        """Test attribute extraction"""
        from models.patterns import SoCPatterns

        text = "CTRL_REG address 0x1000 width 32bit access R/W"
        attrs = SoCPatterns.extract_all_attributes(text)

        assert 'address' in attrs
        assert 'width' in attrs
        assert 'access' in attrs
        assert attrs['address'] == '0x1000'

    def test_text_cleaning(self):
        """Test text cleaning"""
        from models.patterns import SoCPatterns

        # Test basic whitespace cleaning (not triggering noise removal)
        text = "Test   text   with   spaces\n\n\n  and newlines"
        cleaned = SoCPatterns.clean_text(text)

        assert "Test text with spaces" in cleaned
        assert "\n\n\n" not in cleaned
        assert "and newlines" in cleaned

    def test_chunk_classification(self):
        """Test chunk type classification"""
        from models.patterns import SoCPatterns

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
        from models.entities import Entity, EntityType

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
        from models.entities import Entity, EntityType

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
        from models.entities import Chunk, ChunkType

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
        from models.entities import Relation, RelationType, EntityType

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
        from models.image_block import ImageBlock, ImageType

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
        from models.image_block import ImageBlock, ImageType

        image_block = ImageBlock(
            source="test.docx",
            page_number=1,
            position=0,
            image_type=ImageType.ARCHITECTURE,
            description="CPU connected to NPU via AXI",
            preceding_text="Architecture shown below",
            following_text="Data flow through AXI"
        )

        chunk_content = image_block.to_chunk_content()

        assert "Architecture shown below" in chunk_content
        assert "CPU connected to NPU via AXI" in chunk_content
        assert "Data flow through AXI" in chunk_content


class TestVLMClient:
    """Test VLM client configuration"""

    def test_vlm_provider_enum(self):
        """Test VLM provider enum"""
        from processors.vlm_client import VLMProvider

        assert VLMProvider.QWEN_VL.value == "qwen_vl"
        assert VLMProvider.GPT4V.value == "gpt4v"
        assert VLMProvider.CLAUDE_VISION.value == "claude"

    def test_image_type_enum(self):
        """Test image type enum"""
        from processors.vlm_client import ImageType

        assert ImageType.ARCHITECTURE.value == "architecture"
        assert ImageType.FLOW_CHART.value == "flow_chart"
        assert ImageType.TABLE.value == "table"
        assert ImageType.UNKNOWN.value == "unknown"

    def test_vlm_result_creation(self):
        """Test VLM result creation"""
        from processors.vlm_client import VLMResult, ImageType

        result = VLMResult(
            text="CPU connected to NPU",
            entities=["CPU", "NPU"],
            image_type=ImageType.ARCHITECTURE,
            raw_response={}
        )

        assert result.text == "CPU connected to NPU"
        assert "CPU" in result.entities
        assert result.image_type == ImageType.ARCHITECTURE


class TestConfigUtils:
    """Test configuration utilities"""

    def test_load_yaml_config(self):
        """Test YAML config loading"""
        import yaml

        # Create a temp config file
        import tempfile
        config_data = {
            'test': {
                'value': 123,
                'name': 'test'
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(config_data, f)
            temp_path = f.name

        try:
            from utils import load_yaml_config
            loaded = load_yaml_config(temp_path)

            assert loaded == config_data

        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_format_size(self):
        """Test size formatting"""
        from utils import format_size

        assert format_size(1024) == "1.0 KB"
        assert format_size(1024 * 1024) == "1.0 MB"
        assert format_size(1024 * 1024 * 1024) == "1.0 GB"

    def test_format_time(self):
        """Test time formatting"""
        from utils import format_time

        assert format_time(45) == "45.0s"
        assert format_time(90) == "1m 30s"
        assert format_time(3661) == "1h 1m"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
