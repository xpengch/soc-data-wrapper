"""Unit tests for SoC patterns and entity extraction."""

import pytest
from src.models.patterns import SoCPatterns, EntityMatcher
from src.models.entities import EntityType


class TestSoCPatterns:
    """Test SoC entity pattern matching"""

    def test_ip_core_extraction(self):
        """Test IP core entity extraction"""
        text = "The CPU0 and NPU_CORE are connected via DMA_CTRL."
        matches = SoCPatterns.match_entity(text, EntityType.IP_CORE)

        assert "CPU0" in matches
        assert "NPU_CORE" in matches
        assert "DMA_CTRL" in matches

    def test_register_extraction(self):
        """Test register entity extraction"""
        text = "CTRL_REG at address 0x1000 controls the operation."
        matches = SoCPatterns.match_entity(text, EntityType.REGISTER)

        assert "CTRL_REG" in matches

    def test_bus_extraction(self):
        """Test bus interface extraction"""
        text = "The module uses AXI4 and APB buses."
        matches = SoCPatterns.match_entity(text, EntityType.BUS)

        assert "AXI" in matches or "AXI4" in matches
        assert "APB" in matches

    def test_interrupt_extraction(self):
        """Test interrupt extraction"""
        text = "IRQ_NPU_DONE indicates completion."
        matches = SoCPatterns.match_entity(text, EntityType.INTERRUPT)

        assert "IRQ_NPU_DONE" in matches

    def test_clock_extraction(self):
        """Test clock domain extraction"""
        text = "CLK_NPU runs at 1.2GHz."
        matches = SoCPatterns.match_entity(text, EntityType.CLOCK)

        assert "CLK_NPU" in matches

    def test_address_extraction(self):
        """Test address extraction"""
        text = "Register at 0x1000 and 0x2000H"
        matches = SoCPatterns.match_entity(text, EntityType.ADDRESS)

        assert "0x1000" in matches
        assert "0x2000H" in matches or "2000H" in matches

    def test_attribute_extraction(self):
        """Test attribute extraction"""
        text = "CTRL_REG address 0x1000 width 32bit access R/W"
        attrs = SoCPatterns.extract_all_attributes(text)

        assert 'address' in attrs
        assert attrs['address'] == '0x1000'
        assert 'width' in attrs
        assert attrs['width'] == '32'

    def test_text_cleaning(self):
        """Test text cleaning"""
        text = "注意：这是测试文本  \n\n\n  多余空格"
        cleaned = SoCPatterns.clean_text(text)

        assert "注意：这是测试文本" in cleaned
        assert "\n\n\n" not in cleaned

    def test_chunk_classification(self):
        """Test chunk type classification"""
        register_text = "CTRL_REG at address 0x1000"
        chunk_type = SoCPatterns.classify_chunk_type(register_text)

        assert chunk_type.value == "register"

        table_text = "| Header | Header |\n|--------|--------|"
        chunk_type = SoCPatterns.classify_chunk_type(table_text)

        assert chunk_type.value == "table"


class TestEntityMatcher:
    """Test entity matcher with context"""

    def test_extract_entities_with_context(self):
        """Test entity extraction with surrounding context"""
        text = "NPU_CORE's CLK_NPU operates at 1.2GHz and triggers IRQ_NPU_DONE"
        matcher = EntityMatcher()

        entities = matcher.extract_entities_with_context(text, window_size=20)

        assert len(entities) > 0
        entity_names = [e[0] for e in entities]
        assert "NPU_CORE" in entity_names or "CLK_NPU" in entity_names
        assert "IRQ_NPU_DONE" in entity_names


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
