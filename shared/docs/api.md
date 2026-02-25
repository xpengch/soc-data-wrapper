# SoC Knowledge Base API 文档

## 概述

本文档描述SoC芯片知识库的数据格式和查询接口，供下游查询系统使用。

## 数据库连接

### PostgreSQL

```python
import psycopg2

conn = psycopg2.connect(
    host="localhost",
    port=5432,
    database="soc_knowledge",
    user="soc_reader",  # 使用只读用户
    password="your_password"
)
```

### Neo4j

```python
from neo4j import GraphDatabase

driver = GraphDatabase.driver(
    "bolt://localhost:7687",
    auth=("neo4j", "your_password")
)
```

## PostgreSQL Schema

### document_chunks 表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | SERIAL | 主键 |
| chunk_id | VARCHAR(64) | 唯一块ID |
| content | TEXT | 文本内容 |
| embedding | vector(1024) | 向量嵌入 |
| source | VARCHAR(512) | 源文件路径 |
| source_type | VARCHAR(32) | 文件类型 (docx/pptx/md/txt/html) |
| page_number | INTEGER | 页码 |
| section_name | VARCHAR(256) | 章节名称 |
| chunk_type | VARCHAR(32) | 块类型 (register/table/code/text/discussion) |
| entity_ids | TEXT[] | 关联的实体名称列表 |
| metadata | JSONB | 元数据 |
| created_at | TIMESTAMP | 创建时间 |
| updated_at | TIMESTAMP | 更新时间 |
| version | INTEGER | 版本号 |
| is_active | BOOLEAN | 是否有效 |

## Neo4j Schema

### 节点类型

| 标签 | 属性 | 说明 |
|------|------|------|
| IPCore | name, description, base_address, source | IP核模块 |
| Register | name, address, width, access, reset_value | 寄存器 |
| Bus | name, type, width, frequency | 总线接口 |
| Interrupt | name, number, priority, trigger | 中断 |
| ClockDomain | name, frequency | 时钟域 |
| PowerDomain | name, voltage | 电源域 |
| BitField | name, bits, description | 位域 |
| Chunk | chunk_id, content, source | 文档块 |

### 关系类型

| 关系 | 说明 |
|------|------|
| HAS_REG | IP核包含寄存器 |
| CONNECTED_TO | 连接到总线 |
| HAS_INTERRUPT | 产生中断 |
| CLOCKED_BY | 由时钟驱动 |
| POWERED_BY | 由电源供电 |
| HAS_BITFIELD | 包含位域 |
| CONTAINS_ENTITY | 块包含实体 |

## 查询示例

### 1. 向量相似度搜索

```sql
-- 查询最相似的文档块
SELECT
    chunk_id,
    content,
    source,
    chunk_type,
    entity_ids,
    1 - (embedding <=> '[<向量>]') AS similarity
FROM document_chunks
WHERE embedding IS NOT NULL
    AND is_active = TRUE
ORDER BY embedding <=> '[<向量>]'
LIMIT 10;
```

Python示例：

```python
import numpy as np
from pgvector.psycopg2 import register_vector

# 注册向量类型
register_vector(conn)

# 生成查询向量（使用BGE-M3）
query_text = "NPU的寄存器配置"
query_embedding = embedding_model.encode(query_text)['dense_vecs']

# 执行查询
cur.execute("""
    SELECT
        chunk_id,
        content,
        source,
        chunk_type,
        1 - (embedding <=> %s) AS similarity
    FROM document_chunks
    WHERE embedding IS NOT NULL AND is_active = TRUE
    ORDER BY embedding <=> %s
    LIMIT 10
""", (query_embedding.tolist(), query_embedding.tolist()))

results = cur.fetchall()
```

### 2. 按实体类型过滤

```sql
-- 查询包含特定实体的块
SELECT
    chunk_id,
    content,
    entity_ids
FROM document_chunks
WHERE 'NPU_CORE' = ANY(entity_ids)
    AND is_active = TRUE;
```

### 3. 按块类型过滤

```sql
-- 只查询寄存器相关的块
SELECT
    chunk_id,
    content,
    source
FROM document_chunks
WHERE chunk_type = 'register'
    AND is_active = TRUE;
```

### 4. 混合查询（向量 + 元数据）

```sql
-- 语义搜索 + 类型过滤 + 实体过滤
SELECT
    chunk_id,
    content,
    chunk_type,
    entity_ids,
    1 - (embedding <=> %s) AS similarity
FROM document_chunks
WHERE embedding IS NOT NULL
    AND is_active = TRUE
    AND chunk_type = ANY(%s)  -- ['register', 'table']
    AND entity_ids && %s       -- ['NPU_CORE', 'DMA_CTRL']
ORDER BY embedding <=> %s
LIMIT 10;
```

### 5. 增量同步查询

```sql
-- 获取更新的数据（用于同步）
SELECT *
FROM document_chunks
WHERE updated_at > '2024-01-20 10:00:00'
ORDER BY updated_at DESC;
```

## Neo4j 查询示例

### 1. 查找IP核的所有寄存器

```cypher
MATCH (ip:IPCore {name: 'NPU_CORE'})-[:HAS_REG]->(reg:Register)
RETURN reg.name, reg.address, reg.description
```

### 2. 查找实体间的关系

```cypher
MATCH path = (start:Entity {name: 'NPU_CORE'})-[*..3]-(end:Entity)
RETURN path
```

### 3. 查找相关实体（同一IP下的实体）

```cypher
MATCH (ip:IPCore {name: 'NPU_CORE'})-[r]-(related:Entity)
RETURN ip.name, type(r) AS relation_type, related.name
```

### 4. 查找时钟域下的所有模块

```cypher
MATCH (clk:ClockDomain {name: 'CLK_NPU'})<-[:CLOCKED_BY]-(module:Entity)
RETURN module.name, labels(module)[0] AS module_type
```

### 5. 混合查询：向量图联合

先从PostgreSQL获取相关chunks，再从Neo4j获取相关实体：

```python
# 1. 向量搜索获取chunks
chunk_ids = [c['chunk_id'] for c in vector_results]

# 2. 获取这些chunks关联的实体
with driver.session() as session:
    result = session.run("""
        MATCH (c:Chunk)-[:CONTAINS_ENTITY]->(e:Entity)
        WHERE c.chunk_id IN $chunk_ids
        RETURN DISTINCT e.name, labels(e)[0] AS entity_type
    """, chunk_ids=chunk_ids)

    entities = [record.data() for record in result]

# 3. 获取实体间的关系
entity_names = [e['name'] for e in entities]
with driver.session() as session:
    result = session.run("""
        MATCH (e1:Entity)-[r]-(e2:Entity)
        WHERE e1.name IN $names AND e2.name IN $names
        RETURN e1.name, type(r) AS relation_type, e2.name
    """, names=entity_names)

    relations = [record.data() for record in result]
```

## 数据类型映射

### PostgreSQL -> Python

| PostgreSQL | Python |
|------------|--------|
| VARCHAR | str |
| TEXT | str |
| INTEGER | int |
| TIMESTAMP | datetime.datetime |
| vector | list[float] or numpy.ndarray |
| TEXT[] | list[str] |
| JSONB | dict |

### Neo4j -> Python

| Neo4j | Python |
|-------|--------|
| String | str |
| Integer | int |
| Float | float |
| DateTime | datetime.datetime |
| List | list |
| Map | dict |

## 错误处理

### 连接错误

```python
try:
    conn = psycopg2.connect(...)
except psycopg2.OperationalError as e:
    print(f"Database connection failed: {e}")
```

### 查询错误

```python
try:
    cur.execute("SELECT ...")
except psycopg2.Error as e:
    print(f"Query failed: {e}")
```

## 性能优化建议

1. **使用连接池**: 复用数据库连接
2. **批量查询**: 使用 `ANY()` 和 `&&` 操作符
3. **向量索引**: 确保 IVFFlat 或 HNSW 索引已创建
4. **限制返回数量**: 使用 LIMIT
5. **只查询需要的字段**: 避免使用 `SELECT *`

## 监控指标

```sql
-- 获取数据库统计
SELECT * FROM get_db_stats();

-- 获取表大小
SELECT
    pg_size_pretty(pg_total_relation_size('document_chunks')) AS total_size,
    pg_size_pretty(pg_relation_size('document_chunks')) AS table_size;
```
