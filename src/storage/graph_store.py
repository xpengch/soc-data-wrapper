"""Graph Store (Neo4j)

Handles entity and relationship storage in Neo4j.
Supports read-write separation for integration with query systems.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime

from neo4j import GraphDatabase, Driver
from neo4j.exceptions import ServiceUnavailable

from src.models.entities import Entity, Relation, EntityType, RelationType


class Neo4jGraphStore:
    """
    Neo4j graph database storage for SoC entities and relationships.

    This class handles:
    - Entity node creation and updates
    - Relationship creation and updates
    - Automatic timestamp management
    - Transaction support
    """

    def __init__(self, config: dict):
        """
        Initialize Neo4j graph store.

        Args:
            config: Configuration dict with connection parameters
        """
        self.config = config
        self.enabled = config.get('enabled', True)

        if not self.enabled:
            return

        # Connection parameters
        self.uri = config.get('uri', 'bolt://localhost:7687')
        self.user = config.get('user', 'neo4j')
        self.password = config.get('password', '')
        self.database = config.get('database', 'neo4j')

        # Initialize driver
        self.driver = None
        self._connect()

    def _connect(self):
        """Establish Neo4j connection"""
        try:
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password)
            )
            # Verify connectivity
            self.driver.verify_connectivity()
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Neo4j: {e}")

    def close(self):
        """Close Neo4j driver"""
        if self.driver:
            self.driver.close()
            self.driver = None

    def _get_session(self):
        """Get Neo4j session"""
        if not self.driver:
            raise RuntimeError("Neo4j driver not initialized")
        return self.driver.session(database=self.database)

    def insert_entities(self, entities: List[Entity]) -> int:
        """
        Insert or update entity nodes.

        Args:
            entities: List of entities to insert

        Returns:
            Number of entities inserted/updated
        """
        if not self.enabled or not entities:
            return 0

        count = 0
        with self._get_session() as session:
            for entity in entities:
                try:
                    label = entity.neo4j_label
                    props = entity.to_neo4j_dict()

                    result = session.run(
                        f"""
                        MERGE (e:{label} {{name: $name}})
                        SET
                            e.description = COALESCE($description, e.description),
                            e.source = COALESCE($source, e.source),
                            e += $attributes,
                            e.updated_at = datetime(),
                            e.created_at = COALESCE(e.created_at, datetime())
                        RETURN e.name as name
                        """,
                        name=entity.name,
                        description=entity.description,
                        source=entity.source,
                        attributes=entity.attributes
                    )

                    if result.single():
                        count += 1

                except Exception as e:
                    print(f"Failed to insert entity {entity.name}: {e}")

        return count

    def insert_relations(self, relations: List[Relation]) -> int:
        """
        Insert or update relationships.

        Args:
            relations: List of relations to insert

        Returns:
            Number of relations inserted/updated
        """
        if not self.enabled or not relations:
            return 0

        count = 0
        with self._get_session() as session:
            for rel in relations:
                try:
                    source_label = rel.source_type.neo4j_label if hasattr(rel.source_type, 'neo4j_label') else 'Entity'
                    target_label = rel.target_type.neo4j_label if hasattr(rel.target_type, 'neo4j_label') else 'Entity'
                    rel_type = rel.neo4j_rel_type

                    result = session.run(
                        f"""
                        MATCH (s:{source_label} {{name: $source}})
                        MATCH (t:{target_label} {{name: $target}})
                        MERGE (s)-[r:{rel_type}]->(t)
                        SET
                            r.source_doc = COALESCE($source_doc, r.source_doc),
                            r.confidence = COALESCE($confidence, r.confidence),
                            r += $properties,
                            r.updated_at = datetime()
                        RETURN type(r) as rel_type
                        """,
                        source=rel.source,
                        target=rel.target,
                        source_doc=rel.source_doc,
                        confidence=rel.confidence,
                        properties=rel.properties
                    )

                    if result.single():
                        count += 1

                except Exception as e:
                    print(f"Failed to insert relation {rel.source}->{rel.target}: {e}")

        return count

    def link_chunks_to_entities(
        self,
        chunk_ids: List[str],
        entity_names: List[str],
        source: str
    ) -> int:
        """
        Create links between chunks and entities.

        Args:
            chunk_ids: List of chunk IDs
            entity_names: List of entity names
            source: Source document

        Returns:
            Number of links created
        """
        if not self.enabled or not chunk_ids or not entity_names:
            return 0

        count = 0
        with self._get_session() as session:
            for chunk_id in chunk_ids:
                for entity_name in entity_names:
                    try:
                        result = session.run(
                            """
                            MERGE (c:Chunk {chunk_id: $chunk_id})
                            ON CREATE SET
                                c.created_at = datetime(),
                                c.source = $source
                            MERGE (e:Entity {name: $entity_name})
                            MERGE (c)-[r:CONTAINS_ENTITY]->(e)
                            SET
                                r.source = $source,
                                r.updated_at = datetime()
                            RETURN r
                            """,
                            chunk_id=chunk_id,
                            entity_name=entity_name,
                            source=source
                        )

                        if result.single():
                            count += 1

                    except Exception as e:
                        print(f"Failed to link chunk {chunk_id} to entity {entity_name}: {e}")

        return count

    def get_entity(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get entity by name.

        Args:
            name: Entity name

        Returns:
            Entity dictionary or None
        """
        if not self.enabled:
            return None

        with self._get_session() as session:
            result = session.run(
                """
                MATCH (e:Entity {name: $name})
                RETURN e
                """,
                name=name
            )

            record = result.single()
            if record:
                return dict(record["e"])
            return None

    def get_entity_relations(
        self,
        entity_name: str,
        rel_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get relationships for an entity.

        Args:
            entity_name: Name of the entity
            rel_type: Optional relationship type filter

        Returns:
            List of relationship dictionaries
        """
        if not self.enabled:
            return []

        with self._get_session() as session:
            if rel_type:
                query = f"""
                MATCH (e:Entity {{name: $entity_name}})-[r:{rel_type}]-(other:Entity)
                RETURN e.name as source, type(r) as rel_type, other.name as target, properties(r) as props
                """
            else:
                query = """
                MATCH (e:Entity {name: $entity_name})-[r]-(other:Entity)
                RETURN e.name as source, type(r) as rel_type, other.name as target, properties(r) as props
                """

            result = session.run(query, entity_name=entity_name)

            relations = []
            for record in result:
                relations.append({
                    'source': record['source'],
                    'relation_type': record['rel_type'],
                    'target': record['target'],
                    'properties': dict(record['props']) if record['props'] else {}
                })

            return relations

    def get_entities_by_type(self, entity_type: EntityType) -> List[Dict[str, Any]]:
        """
        Get all entities of a specific type.

        Args:
            entity_type: Type of entities to retrieve

        Returns:
            List of entity dictionaries
        """
        if not self.enabled:
            return []

        with self._get_session() as session:
            # Get Neo4j label for entity type
            label_map = {
                EntityType.IP_CORE: "IPCore",
                EntityType.REGISTER: "Register",
                EntityType.BUS: "Bus",
                EntityType.INTERRUPT: "Interrupt",
                EntityType.CLOCK: "ClockDomain",
                EntityType.POWER: "PowerDomain",
                EntityType.BITFIELD: "BitField",
            }

            label = label_map.get(entity_type, "Entity")

            result = session.run(
                f"""
                MATCH (e:{label})
                RETURN e
                ORDER BY e.name
                """
            )

            entities = []
            for record in result:
                entities.append(dict(record["e"]))

            return entities

    def get_stats(self) -> Dict[str, Any]:
        """
        Get graph statistics.

        Returns:
            Dictionary with statistics
        """
        if not self.enabled:
            return {}

        with self._get_session() as session:
            stats = {}

            # Count entities by type
            entity_types = ["IPCore", "Register", "Bus", "Interrupt", "ClockDomain", "PowerDomain", "BitField", "Chunk"]
            for entity_type in entity_types:
                result = session.run(f"MATCH (e:{entity_type}) RETURN count(e) as count")
                record = result.single()
                stats[f"{entity_type.lower()}_count"] = record["count"] if record else 0

            # Count relationships by type
            rel_types = ["HAS_REG", "CONNECTED_TO", "HAS_INTERRUPT", "CLOCKED_BY", "POWERED_BY", "CONTAINS_ENTITY"]
            for rel_type in rel_types:
                result = session.run(f"MATCH ()-[r:{rel_type}]->() RETURN count(r) as count")
                record = result.single()
                stats[f"{rel_type.lower()}_count"] = record["count"] if record else 0

            return stats

    def get_entities_updated_since(self, timestamp: datetime) -> List[Dict[str, Any]]:
        """
        Get entities updated after a timestamp (for incremental sync).

        Args:
            timestamp: Only return entities updated after this time

        Returns:
            List of entity dictionaries
        """
        if not self.enabled:
            return []

        with self._get_session() as session:
            result = session.run(
                """
                MATCH (e:Entity)
                WHERE e.updated_at > datetime($timestamp)
                RETURN e
                ORDER BY e.updated_at DESC
                """,
                timestamp=timestamp.isoformat()
            )

            entities = []
            for record in result:
                entities.append(dict(record["e"]))

            return entities

    def create_constraints(self):
        """Create uniqueness constraints for entity names"""
        if not self.enabled:
            return

        constraints = [
            "CREATE CONSTRAINT entity_name_unique IF NOT EXISTS FOR (e:Entity) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT ipcore_name_unique IF NOT EXISTS FOR (e:IPCore) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT register_name_unique IF NOT EXISTS FOR (e:Register) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT bus_name_unique IF NOT EXISTS FOR (e:Bus) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT interrupt_name_unique IF NOT EXISTS FOR (e:Interrupt) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT clock_name_unique IF NOT EXISTS FOR (e:ClockDomain) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT power_name_unique IF NOT EXISTS FOR (e:PowerDomain) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT bitfield_name_unique IF NOT EXISTS FOR (e:BitField) REQUIRE e.name IS UNIQUE",
            "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
        ]

        with self._get_session() as session:
            for constraint in constraints:
                try:
                    session.run(constraint)
                except Exception as e:
                    print(f"Failed to create constraint: {e}")

    def truncate_all(self) -> Dict[str, int]:
        """
        Delete all nodes and relationships (use with caution!).

        Returns:
            Dictionary with counts of deleted items
        """
        if not self.enabled:
            return {}

        with self._get_session() as session:
            result = session.run("""
                MATCH (n)
                DETACH DELETE n
                RETURN count(*) as count
            """)
            record = result.single()
            return {"deleted": record["count"] if record else 0}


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
        store = Neo4jGraphStore(config)
        stats = store.get_stats()
        store.close()
        return True
    except Exception as e:
        print(f"Connection test failed: {e}")
        return False
