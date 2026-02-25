"""Entity Extractor

Extracts SoC entities and relationships from text chunks.
Uses rule-based extraction with optional LLM assistance.
"""

import re
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from src.models.entities import Entity, Relation, EntityType, RelationType, Chunk
from src.models.patterns import SoCPatterns, EntityMatcher


class EntityExtractor:
    """
    Extracts SoC entities and relationships using rule-based patterns.
    Can be extended with LLM assistance for complex cases.
    """

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.patterns = SoCPatterns()
        self.matcher = EntityMatcher()

        # Configuration
        self.enable_rules = self.config.get('enable_rules', True)
        self.enable_llm = self.config.get('enable_llm', False)
        self.llm_config = self.config.get('llm_config', {})

        # Confidence threshold
        self.min_confidence = self.config.get('min_confidence', 0.7)

    def extract(self, chunks: List[Chunk]) -> Tuple[List[Entity], List[Relation]]:
        """
        Extract entities and relationships from chunks.

        Args:
            chunks: List of text chunks

        Returns:
            Tuple of (entities, relations)
        """
        all_entities = []
        all_relations = []
        entity_index: Dict[str, Entity] = {}  # name -> Entity

        for chunk in chunks:
            chunk_entities = self._extract_entities_from_chunk(chunk)
            chunk_relations = self._extract_relations_from_chunk(chunk, chunk_entities)

            # Index entities by name for deduplication
            for entity in chunk_entities:
                if entity.name not in entity_index:
                    entity_index[entity.name] = entity
                    all_entities.append(entity)
                else:
                    # Merge with existing entity
                    existing = entity_index[entity.name]
                    if entity.description and not existing.description:
                        existing.description = entity.description
                    existing.attributes.update(entity.attributes)
                    existing.aliases.update(entity.aliases)

            all_relations.extend(chunk_relations)

        return all_entities, all_relations

    def _extract_entities_from_chunk(self, chunk: Chunk) -> List[Entity]:
        """Extract entities from a single chunk"""
        entities = []

        if self.enable_rules:
            entities.extend(self._rule_based_extraction(chunk))

        if self.enable_llm:
            entities.extend(self._llm_based_extraction(chunk))

        return entities

    def _rule_based_extraction(self, chunk: Chunk) -> List[Entity]:
        """Extract entities using rule-based patterns"""
        entities = []
        text = chunk.content

        # Find all entity types
        for entity_type, matches in self.patterns.match_all_entities(text).items():
            for entity_name in matches:
                # Extract attributes for this entity
                attributes = self._extract_entity_attributes(text, entity_name, entity_type)

                # Get context
                context = self._get_entity_context(text, entity_name)

                entity = Entity(
                    name=entity_name,
                    entity_type=entity_type,
                    description=context.get('description'),
                    source=chunk.source,
                    chunk_id=chunk.id,
                    attributes=attributes,
                    confidence=context.get('confidence', 1.0),
                )

                entities.append(entity)

        return entities

    def _llm_based_extraction(self, chunk: Chunk) -> List[Entity]:
        """Extract entities using LLM assistance (optional)"""
        # This is a placeholder for LLM-based extraction
        # In a full implementation, this would call an LLM API
        # For now, return empty list

        entities = []

        if self.enable_llm:
            # Example LLM prompt:
            # prompt = f"""
            # Extract SoC entities from the following text.
            # Return as JSON with entity types: ip_core, register, bus, interrupt, clock, power.
            # Text: {chunk.content}
            # """

            # Call LLM and parse response
            pass

        return entities

    def _extract_entity_attributes(
        self,
        text: str,
        entity_name: str,
        entity_type: EntityType
    ) -> Dict[str, any]:
        """Extract attributes for an entity"""
        attributes = {}

        # Look for entity-specific context
        entity_context_pattern = re.compile(
            rf'{re.escape(entity_name)}[^。，.\n]*[。，.\n]?',
            re.MULTILINE
        )

        for match in entity_context_pattern.finditer(text):
            context = match.group(0)

            # Extract known attributes
            extracted = self.patterns.extract_all_attributes(context)
            attributes.update(extracted)

        # Type-specific extraction
        if entity_type == EntityType.REGISTER:
            attributes.update(self._extract_register_attributes(text, entity_name))
        elif entity_type == EntityType.CLOCK:
            attributes.update(self._extract_clock_attributes(text, entity_name))
        elif entity_type == EntityType.INTERRUPT:
            attributes.update(self._extract_interrupt_attributes(text, entity_name))

        return attributes

    def _extract_register_attributes(self, text: str, register_name: str) -> Dict[str, any]:
        """Extract register-specific attributes"""
        attributes = {}

        # Find register description
        pattern = re.compile(
            rf'{re.escape(register_name)}[^。，.\n]*?(?:描述|description|说明)[:：]?[^。，.\n]+',
            re.IGNORECASE
        )

        for match in pattern.finditer(text):
            desc = match.group(0)
            # Clean up
            desc = re.sub(rf'^{re.escape(register_name)}\s*', '', desc)
            desc = re.sub(r'^(?:描述|description|说明)[:：]?\s*', '', desc, flags=re.IGNORECASE)
            attributes['description'] = desc.strip()

        return attributes

    def _extract_clock_attributes(self, text: str, clock_name: str) -> Dict[str, any]:
        """Extract clock-specific attributes"""
        attributes = {}

        # Find frequency
        pattern = re.compile(
            rf'{re.escape(clock_name)}[^。，.\n]*?(?:频率|frequency)[:：]?\s*[\d.]+\s*(?:GHz|MHz|KHz|Hz)',
            re.IGNORECASE
        )

        for match in pattern.finditer(text):
            freq_match = re.search(r'[\d.]+\s*(?:GHz|MHz|KHz|Hz)', match.group(0))
            if freq_match:
                attributes['frequency'] = freq_match.group(0)

        return attributes

    def _extract_interrupt_attributes(self, text: str, interrupt_name: str) -> Dict[str, any]:
        """Extract interrupt-specific attributes"""
        attributes = {}

        # Find interrupt number
        pattern = re.compile(
            rf'{re.escape(interrupt_name)}[^。，.\n]*?(?:中断号|IRQ|number)[:：]?\s*\d+',
            re.IGNORECASE
        )

        for match in pattern.finditer(text):
            num_match = re.search(r'\d+', match.group(0))
            if num_match:
                attributes['number'] = int(num_match.group(0))

        return attributes

    def _get_entity_context(self, text: str, entity_name: str) -> Dict[str, any]:
        """Get context around an entity mention"""
        # Find first occurrence
        pattern = re.compile(re.escape(entity_name))
        match = pattern.search(text)

        if not match:
            return {}

        # Get surrounding context
        start = max(0, match.start() - 50)
        end = min(len(text), match.end() + 50)
        context = text[start:end]

        return {
            'description': context.strip(),
            'confidence': 1.0,  # Rule-based has high confidence
        }

    def _extract_relations_from_chunk(
        self,
        chunk: Chunk,
        entities: List[Entity]
    ) -> List[Relation]:
        """Extract relationships between entities"""
        relations = []

        if not entities:
            return relations

        # Create entity name -> type mapping
        entity_types = {e.name: e.entity_type for e in entities}

        # Use relationship patterns
        for rel_type, patterns in self.patterns.RELATIONSHIP_PATTERNS.items():
            for pattern in patterns:
                for match in pattern.finditer(chunk.content):
                    groups = match.groups()
                    if len(groups) >= 2:
                        source = groups[0].strip()
                        target = groups[1].strip()

                        # Validate entities exist
                        if source in entity_types and target in entity_types:
                            relation = Relation(
                                source=source,
                                target=target,
                                relation_type=rel_type,
                                source_type=entity_types[source],
                                target_type=entity_types[target],
                                source_doc=chunk.source,
                                confidence=1.0,
                                properties={
                                    'match_text': match.group(0),
                                }
                            )
                            relations.append(relation)

        # Infer implicit relationships
        relations.extend(self._infer_implicit_relations(entities, chunk))

        return relations

    def _infer_implicit_relations(
        self,
        entities: List[Entity],
        chunk: Chunk
    ) -> List[Relation]:
        """Infer implicit relationships from context"""
        relations = []

        # Group entities by type
        by_type: Dict[EntityType, List[Entity]] = {}
        for entity in entities:
            if entity.entity_type not in by_type:
                by_type[entity.entity_type] = []
            by_type[entity.entity_type].append(entity)

        # Infer IP Core -> Register relationships
        if EntityType.IP_CORE in by_type and EntityType.REGISTER in by_type:
            ip_cores = by_type[EntityType.IP_CORE]
            registers = by_type[EntityType.REGISTER]

            for ip in ip_cores:
                for reg in registers:
                    # Check if register name contains IP name
                    if ip.name.lower() in reg.name.lower():
                        relation = Relation(
                            source=ip.name,
                            target=reg.name,
                            relation_type=RelationType.HAS_REG,
                            source_type=EntityType.IP_CORE,
                            target_type=EntityType.REGISTER,
                            source_doc=chunk.source,
                            confidence=0.8,
                            properties={
                                'inferred': True,
                                'reason': 'naming_convention',
                            }
                        )
                        relations.append(relation)

        return relations


def extract_entities(chunks: List[Chunk], config: Optional[dict] = None) -> Tuple[List[Entity], List[Relation]]:
    """
    Convenience function to extract entities and relationships.

    Args:
        chunks: List of text chunks
        config: Optional configuration

    Returns:
        Tuple of (entities, relations)
    """
    extractor = EntityExtractor(config)
    return extractor.extract(chunks)
