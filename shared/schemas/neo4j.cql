// Neo4j Schema for SoC Knowledge Base
// This schema is shared between the ETL system (writer) and query system (reader)
// Version: 1.0.0

// ============================================================================
// Constraints (for data integrity and performance)
// ============================================================================

// Unique constraints on entity names
CREATE CONSTRAINT entity_name_unique IF NOT EXISTS FOR (e:Entity) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT ipcore_name_unique IF NOT EXISTS FOR (e:IPCore) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT register_name_unique IF NOT EXISTS FOR (e:Register) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT bus_name_unique IF NOT EXISTS FOR (e:Bus) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT interrupt_name_unique IF NOT EXISTS FOR (e:Interrupt) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT clock_name_unique IF NOT EXISTS FOR (e:ClockDomain) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT power_name_unique IF NOT EXISTS FOR (e:PowerDomain) REQUIRE e.name IS UNIQUE;
CREATE CONSTRAINT bitfield_name_unique IF NOT EXISTS FOR (e:BitField) REQUIRE e.name IS UNIQUE;

// Unique constraint for chunks
CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE;

// ============================================================================
// Node Definitions
// ============================================================================

// Base Entity node (abstract)
// @property name (string) - Unique entity name
// @property type (string) - Entity type
// @property description (string) - Optional description
// @property source (string) - Source document
// @property created_at (datetime) - Creation timestamp
// @property updated_at (datetime) - Last update timestamp

// IP Core Module
// (:IPCore {
//   name: string (unique),
//   description: string,
//   base_address: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Register
// (:Register {
//   name: string (unique),
//   address: string,
//   width: int,
//   access: string (R/W, RO, WO),
//   reset_value: string,
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Bus Interface
// (:Bus {
//   name: string (unique),
//   type: string (AXI, APB, AHB, etc.),
//   width: int,
//   frequency: string,
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Interrupt
// (:Interrupt {
//   name: string (unique),
//   number: int,
//   priority: int,
//   trigger: string,
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Clock Domain
// (:ClockDomain {
//   name: string (unique),
//   frequency: string,
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Power Domain
// (:PowerDomain {
//   name: string (unique),
//   voltage: string,
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Bit Field (within registers)
// (:BitField {
//   name: string (unique),
//   bits: string (e.g., "31:0"),
//   description: string,
//   source: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// Document Chunk (links to vector store)
// (:Chunk {
//   chunk_id: string (unique),
//   content: string,
//   source: string,
//   chunk_type: string,
//   created_at: datetime,
//   updated_at: datetime
// })

// ============================================================================
// Relationship Definitions
// ============================================================================

// IP Core Relationships
// (:IPCore)-[:HAS_REG {source: string}]->(:Register)
// (:IPCore)-[:CONNECTED_TO {interface: string, source: string}]->(:Bus)
// (:IPCore)-[:HAS_INTERRUPT {source: string}]->(:Interrupt)
// (:IPCore)-[:CLOCKED_BY {source: string}]->(:ClockDomain)
// (:IPCore)-[:POWERED_BY {source: string}]->(:PowerDomain)

// Register Relationships
// (:Register)-[:BELONGS_TO {source: string}]->(:IPCore)
// (:Register)-[:CLOCKED_BY {source: string}]->(:ClockDomain)
// (:Register)-[:IN_POWER_DOMAIN {source: string}]->(:PowerDomain)
// (:Register)-[:HAS_BITFIELD {bit_range: string, source: string}]->(:BitField)

// Bus Relationships
// (:Bus)-[:CONNECTS {source: string}]->(:IPCore)

// Clock Relationships
// (:ClockDomain)-[:CLOCKS {source: string}]->(:IPCore)
// (:ClockDomain)-[:CLOCKS {source: string}]->(:Register)

// Power Relationships
// (:PowerDomain)-[:POWERS {source: string}]->(:IPCore)
// (:PowerDomain)-[:POWERS {source: string}]->(:Register)

// Chunk-Entity Relationships (links to vector store)
// (:Chunk)-[:CONTAINS_ENTITY {confidence: float, source: string}]->(:Entity)

// ============================================================================
// Indexes for Performance
// ============================================================================

// Full-text search on descriptions
CREATE FULLTEXT INDEX entity_description_fulltext IF NOT EXISTS FOR (e:Entity) ON EACH [e.description];

// Index on timestamps for incremental sync
CREATE INDEX entity_created_at IF NOT EXISTS FOR (e:Entity) ON (e.created_at);
CREATE INDEX entity_updated_at IF NOT EXISTS FOR (e:Entity) ON (e.updated_at);
CREATE INDEX chunk_updated_at IF NOT EXISTS FOR (c:Chunk) ON (c.updated_at);

// ============================================================================
// Helper Procedures
// ============================================================================

// Get all entities updated after a timestamp (for incremental sync)
CREATE PROCEDURE get_entities_updated_since(incoming_since DATETIME)
IF NOT EXISTS
READ {
  MATCH (e:Entity)
  WHERE e.updated_at > incoming_since
  RETURN e
}

// Get statistics about the knowledge graph
CREATE PROCEDURE get_graph_stats()
IF NOT EXISTS
READ {
  CALL {
    MATCH (:IPCore) RETURN count(*) AS ip_cores
  }
  CALL {
    MATCH (:Register) RETURN count(*) AS registers
  }
  CALL {
    MATCH (:Bus) RETURN count(*) AS buses
  }
  CALL {
    MATCH (:Interrupt) RETURN count(*) AS interrupts
  }
  CALL {
    MATCH (:ClockDomain) RETURN count(*) AS clocks
  }
  CALL {
    MATCH (:PowerDomain) RETURN count(*) AS powers
  }
  CALL {
    MATCH (:Chunk) RETURN count(*) AS chunks
  }
  RETURN {
    ip_cores: ip_cores,
    registers: registers,
    buses: buses,
    interrupts: interrupts,
    clocks: clocks,
    powers: powers,
    chunks: chunks
  }
}

// ============================================================================
// Sample Queries for Consumer System
// ============================================================================

// Find all registers for an IP Core
// MATCH (ip:IPCore {name: $ip_name})-[:HAS_REG]->(reg:Register)
// RETURN reg

// Find path from IP Core to Clock
// MATCH path = (ip:IPCore {name: $ip_name})-[:CLOCKED_BY*]->(clk:ClockDomain)
// RETURN path

// Find all entities in a chunk
// MATCH (c:Chunk {chunk_id: $chunk_id})-[:CONTAINS_ENTITY]->(e:Entity)
// RETURN e

// Find related entities (entities connected to the same IP)
// MATCH (ip:IPCore {name: $ip_name})-[:HAS_REG|HAS_INTERRUPT|CONNECTED_TO]->(e:Entity)
// RETURN e

// Find shortest path between two entities
// MATCH path = shortestPath(
//   (start:Entity {name: $start_name})-[*..5]-(end:Entity {name: $end_name})
// )
// RETURN path

// Multi-hop query: Find all IPs connected through a bus
// MATCH (ip1:IPCore)-[:CONNECTED_TO]->(bus:Bus)<-[:CONNECTED_TO]-(ip2:IPCore)
// WHERE ip1.name = $ip_name
// RETURN ip2, bus

// Entity context query: Get entity with all related entities
// MATCH (e:Entity {name: $entity_name})-[r]-(related:Entity)
// RETURN e, type(r) as relationship_type, related

// ============================================================================
// Comments for Documentation
// ============================================================================

// The graph database stores SoC-specific entities and their relationships:
// - IP Cores and their registers, interrupts, bus connections
// - Clock and power domain relationships
// - Chunks linked to entities for hybrid vector+graph search
//
// All entities have created_at and updated_at timestamps for incremental sync.
//
// The query system can use both vector similarity (from PostgreSQL) and
// graph traversal (from Neo4j) for comprehensive semantic search.
