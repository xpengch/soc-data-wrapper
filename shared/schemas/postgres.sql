-- PostgreSQL + pgvector Schema for SoC Knowledge Base
-- This schema is shared between the ETL system (writer) and query system (reader)
-- Version: 1.0.0

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================================
-- Main Document Chunks Table
-- ============================================================================
-- This table stores processed document chunks with their vector embeddings
-- The ETL system writes to this table, the query system reads from it

CREATE TABLE IF NOT EXISTS document_chunks (
    -- Primary key
    id SERIAL PRIMARY KEY,

    -- Unique chunk identifier (UUID-based)
    chunk_id VARCHAR(64) UNIQUE NOT NULL,

    -- Content
    content TEXT NOT NULL,

    -- Vector embedding (BGE-M3: 1024 dimensions)
    embedding vector(1024),

    -- Source information
    source VARCHAR(512) NOT NULL,           -- Source file path
    source_type VARCHAR(32),                -- docx, pptx, md, txt, html
    page_number INTEGER,
    section_name VARCHAR(256),

    -- Chunk classification
    chunk_type VARCHAR(32) NOT NULL,        -- register, table, code, text, discussion
    chunk_strategy VARCHAR(32),             -- structured, semantic, hybrid

    -- Entity associations (array of entity names)
    entity_ids TEXT[] DEFAULT '{}',

    -- Metadata (JSONB for flexibility)
    metadata JSONB DEFAULT '{}',

    -- Timestamps for synchronization
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    -- Version tracking
    version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE
);

-- ============================================================================
-- Indexes for Query Performance
-- ============================================================================

-- Vector similarity search index (IVFFlat for approximate search)
-- Note: Create after inserting some data for better IVF clustering
CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_ivfflat
    ON document_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- Alternative: HNSW index (better for dynamic data)
-- CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw
--     ON document_chunks USING hnsw (embedding vector_cosine_ops)
--     WITH (m = 16, ef_construction = 64);

-- Entity lookup index
CREATE INDEX IF NOT EXISTS idx_document_chunks_entity_ids
    ON document_chunks USING GIN (entity_ids);

-- Source file index
CREATE INDEX IF NOT EXISTS idx_document_chunks_source
    ON document_chunks (source);

-- Chunk type index
CREATE INDEX IF NOT EXISTS idx_document_chunks_type
    ON document_chunks (chunk_type);

-- Updated at index for incremental sync
CREATE INDEX IF NOT EXISTS idx_document_chunks_updated_at
    ON document_chunks (updated_at DESC);

-- Metadata index (for flexible queries)
CREATE INDEX IF NOT EXISTS idx_document_chunks_metadata
    ON document_chunks USING GIN (metadata);

-- Composite index for common queries
CREATE INDEX IF NOT EXISTS idx_document_chunks_source_type
    ON document_chunks (source, chunk_type);

-- ============================================================================
-- Functions and Triggers
-- ============================================================================

-- Auto-update timestamp function
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    NEW.version = OLD.version + 1;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for auto-updating timestamps
DROP TRIGGER IF EXISTS update_document_chunks_updated_at ON document_chunks;
CREATE TRIGGER update_document_chunks_updated_at
    BEFORE UPDATE ON document_chunks
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ============================================================================
-- Helper Views for Query System
-- ============================================================================

-- View for active chunks only
CREATE OR REPLACE VIEW active_chunks AS
SELECT * FROM document_chunks WHERE is_active = TRUE;

-- View for chunks by type
CREATE OR REPLACE VIEW register_chunks AS
SELECT * FROM active_chunks WHERE chunk_type = 'register';

CREATE OR REPLACE VIEW table_chunks AS
SELECT * FROM active_chunks WHERE chunk_type = 'table';

CREATE OR REPLACE VIEW code_chunks AS
SELECT * FROM active_chunks WHERE chunk_type = 'code';

-- View for chunks with entities
CREATE OR REPLACE VIEW chunks_with_entities AS
SELECT
    c.*,
    array_length(c.entity_ids, 1) as entity_count
FROM active_chunks c
WHERE array_length(c.entity_ids, 1) > 0;

-- ============================================================================
-- Statistics Function for Query System
-- ============================================================================

-- Function to get database statistics
CREATE OR REPLACE FUNCTION get_db_stats()
RETURNS JSON AS $$
DECLARE
    stats JSON;
BEGIN
    SELECT json_build_object(
        'total_chunks', (SELECT COUNT(*) FROM active_chunks),
        'register_chunks', (SELECT COUNT(*) FROM register_chunks),
        'table_chunks', (SELECT COUNT(*) FROM table_chunks),
        'code_chunks', (SELECT COUNT(*) FROM code_chunks),
        'chunks_with_entities', (SELECT COUNT(*) FROM chunks_with_entities),
        'last_updated', (SELECT MAX(updated_at) FROM active_chunks),
        'total_sources', (SELECT COUNT(DISTINCT source) FROM active_chunks)
    ) INTO stats;

    RETURN stats;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- Incremental Sync Support
-- ============================================================================

-- Function to get chunks updated after a timestamp
CREATE OR REPLACE FUNCTION get_chunks_since(since TIMESTAMP WITH TIME ZONE)
RETURNS SETOF document_chunks AS $$
BEGIN
    RETURN QUERY
    SELECT * FROM active_chunks
    WHERE updated_at > since
    ORDER BY updated_at DESC;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- Sample Query for Consumer System
-- ============================================================================

-- Vector similarity search (semantic search)
-- SELECT
--     chunk_id,
--     content,
--     source,
--     chunk_type,
--     entity_ids,
--     1 - (embedding <=> $1::vector) AS similarity
-- FROM document_chunks
-- WHERE embedding IS NOT NULL
--     AND is_active = TRUE
-- ORDER BY embedding <=> $1::vector
-- LIMIT 10;

-- Hybrid search: vector + metadata filter
-- SELECT
--     chunk_id,
--     content,
--     source,
--     chunk_type,
--     entity_ids,
--     1 - (embedding <=> $1::vector) AS similarity
-- FROM document_chunks
-- WHERE embedding IS NOT NULL
--     AND is_active = TRUE
--     AND chunk_type = ANY($2::varchar[])  -- Filter by chunk types
--     AND entity_ids && $3::text[]         -- Filter by entities
-- ORDER BY embedding <=> $1::vector
-- LIMIT 10;

-- ============================================================================
-- Comments for Documentation
-- ============================================================================

COMMENT ON TABLE document_chunks IS 'Stores document chunks with vector embeddings for semantic search';
COMMENT ON COLUMN document_chunks.chunk_id IS 'Unique identifier for each chunk (UUID format)';
COMMENT ON COLUMN document_chunks.embedding IS 'Vector embedding using BGE-M3 model (1024 dimensions)';
COMMENT ON COLUMN document_chunks.entity_ids IS 'Array of entity names associated with this chunk';
COMMENT ON COLUMN document_chunks.chunk_type IS 'Type: register, table, code, text, discussion';
COMMENT ON COLUMN document_chunks.updated_at IS 'Auto-updated timestamp for incremental sync';

COMMENT ON FUNCTION get_db_stats() IS 'Returns statistics about the knowledge base';
COMMENT ON FUNCTION get_chunks_since(TIMESTAMP WITH TIME ZONE) IS 'Returns chunks updated after given timestamp for incremental sync';
