"""SoC Knowledge Base Query SDK

客户端SDK，供下游查询系统使用。
提供向量检索、���查询等高级查询功能。
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass
import numpy as np

try:
    import psycopg2
    from psycopg2 import pool
    from psycopg2.extras import RealDictCursor
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False

try:
    from neo4j import GraphDatabase
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False


@dataclass
class SearchResult:
    """搜索结果"""
    chunk_id: str
    content: str
    source: str
    chunk_type: str
    entity_ids: List[str]
    similarity: float = 0.0
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class EntityInfo:
    """实体信息"""
    name: str
    type: str
    description: Optional[str] = None
    attributes: Dict[str, Any] = None

    def __post_init__(self):
        if self.attributes is None:
            self.attributes = {}


@dataclass
class RelationInfo:
    """关系信息"""
    source: str
    target: str
    relation_type: str
    properties: Dict[str, Any] = None

    def __post_init__(self):
        if self.properties is None:
            self.properties = {}


class SoCKnowledgeClient:
    """
    SoC知识库查询客户端。

    提供统一的接口查询向量库和图数据库。
    """

    def __init__(
        self,
        postgres_config: Optional[Dict[str, Any]] = None,
        neo4j_config: Optional[Dict[str, Any]] = None
    ):
        """
        初始化客户端。

        Args:
            postgres_config: PostgreSQL配置
            neo4j_config: Neo4j配置
        """
        self.postgres_config = postgres_config or {}
        self.neo4j_config = neo4j_config or {}

        # 连接池
        self.pg_pool = None
        self.neo4j_driver = None

        # 嵌入模型（可选，用于向量搜索）
        self.embedding_model = None

        if postgres_config:
            self._init_postgres()

        if neo4j_config:
            self._init_neo4j()

    def _init_postgres(self):
        """初始化PostgreSQL连接"""
        if not PSYCOPG2_AVAILABLE:
            raise ImportError("psycopg2 is required for PostgreSQL queries")

        self.pg_pool = psycopg2.pool.ThreadedConnectionPool(
            1,
            10,
            host=self.postgres_config.get('host', 'localhost'),
            port=self.postgres_config.get('port', 5432),
            database=self.postgres_config.get('database', 'soc_knowledge'),
            user=self.postgres_config.get('user', 'soc_reader'),
            password=self.postgres_config.get('password', ''),
        )

    def _init_neo4j(self):
        """初始化Neo4j连接"""
        if not NEO4J_AVAILABLE:
            raise ImportError("neo4j is required for graph queries")

        self.neo4j_driver = GraphDatabase.driver(
            self.neo4j_config.get('uri', 'bolt://localhost:7687'),
            auth=(
                self.neo4j_config.get('user', 'neo4j'),
                self.neo4j_config.get('password', '')
            )
        )

    def set_embedding_model(self, model):
        """设置嵌入模型用于向量搜索"""
        self.embedding_model = model

    # ==================== 向量搜索 ====================

    def vector_search(
        self,
        query_embedding: List[float],
        limit: int = 10,
        chunk_types: Optional[List[str]] = None,
        entity_ids: Optional[List[str]] = None,
        min_similarity: float = 0.0
    ) -> List[SearchResult]:
        """
        向量相似度搜索。

        Args:
            query_embedding: 查询向量
            limit: 返回结果数量
            chunk_types: 过滤块类型
            entity_ids: 过滤实体ID列表
            min_similarity: 最小相似度阈值

        Returns:
            搜索结果列表
        """
        if not self.pg_pool:
            raise RuntimeError("PostgreSQL not configured")

        conn = self.pg_pool.getconn()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # 构建查询条件
                conditions = ["embedding IS NOT NULL", "is_active = TRUE"]
                params = [query_embedding, query_embedding]

                if chunk_types:
                    conditions.append("chunk_type = ANY(%s)")
                    params.append(chunk_types)

                if entity_ids:
                    conditions.append("entity_ids && %s")
                    params.append(entity_ids)

                where_clause = " AND ".join(conditions)

                query = f"""
                    SELECT
                        chunk_id,
                        content,
                        source,
                        chunk_type,
                        entity_ids,
                        metadata,
                        1 - (embedding <=> %s) AS similarity
                    FROM document_chunks
                    WHERE {where_clause}
                    ORDER BY embedding <=> %s
                    LIMIT %s
                """

                params.append(limit)
                cur.execute(query, params)

                results = []
                for row in cur.fetchall():
                    if row['similarity'] >= min_similarity:
                        results.append(SearchResult(
                            chunk_id=row['chunk_id'],
                            content=row['content'],
                            source=row['source'],
                            chunk_type=row['chunk_type'],
                            entity_ids=row['entity_ids'] or [],
                            similarity=row['similarity'],
                            metadata=row['metadata'] or {}
                        ))

                return results

        finally:
            self.pg_pool.putconn(conn)

    def text_search(
        self,
        query_text: str,
        limit: int = 10,
        **kwargs
    ) -> List[SearchResult]:
        """
        文本搜索（自动转换为向量搜索）。

        Args:
            query_text: 查询文本
            limit: 返回结果数量
            **kwargs: 其他参数传递给vector_search

        Returns:
            搜索结果列表
        """
        if not self.embedding_model:
            raise RuntimeError("Embedding model not set. Use set_embedding_model() first.")

        # 生成查询向量
        if hasattr(self.embedding_model, 'encode'):
            result = self.embedding_model.encode(query_text, return_dense=True)
            if isinstance(result, dict):
                query_embedding = result['dense_vecs'].tolist()
            else:
                query_embedding = result.tolist()
        else:
            raise RuntimeError("Unsupported embedding model")

        return self.vector_search(query_embedding, limit, **kwargs)

    # ==================== 实体查询 ====================

    def get_entity(self, name: str) -> Optional[EntityInfo]:
        """
        获取实体信息。

        Args:
            name: 实体名称

        Returns:
            实体信息或None
        """
        if not self.neo4j_driver:
            raise RuntimeError("Neo4j not configured")

        with self.neo4j_driver.session() as session:
            result = session.run(
                "MATCH (e:Entity {name: $name}) RETURN e",
                name=name
            )

            record = result.single()
            if record:
                node = record["e"]
                return EntityInfo(
                    name=node["name"],
                    type=list(node.labels - {"Entity"})[0] if len(node.labels) > 1 else "Entity",
                    description=node.get("description"),
                    attributes=dict(node)
                )

        return None

    def get_entity_relations(
        self,
        entity_name: str,
        max_depth: int = 2
    ) -> Tuple[List[EntityInfo], List[RelationInfo]]:
        """
        获取实体的关系网络。

        Args:
            entity_name: 实体名称
            max_depth: 最大深度

        Returns:
            (实体列表, 关系列表)
        """
        if not self.neo4j_driver:
            raise RuntimeError("Neo4j not configured")

        with self.neo4j_driver.session() as session:
            # 获取相关实体
            result = session.run(f"""
                MATCH (start:Entity {{name: $name}})-[*1..{max_depth}]-(related:Entity)
                RETURN DISTINCT related
            """, name=entity_name)

            entities = []
            for record in result:
                node = record["related"]
                entities.append(EntityInfo(
                    name=node["name"],
                    type=list(node.labels - {"Entity"})[0] if len(node.labels) > 1 else "Entity",
                    description=node.get("description")
                ))

            # 获取关��
            result = session.run(f"""
                MATCH (e1:Entity {{name: $name}})-[r]-(e2:Entity)
                RETURN e1.name AS source, type(r) AS rel_type, e2.name AS target, properties(r) AS props
            """, name=entity_name)

            relations = []
            for record in result:
                relations.append(RelationInfo(
                    source=record["source"],
                    target=record["target"],
                    relation_type=record["rel_type"],
                    properties=dict(record["props"]) if record["props"] else {}
                ))

        return entities, relations

    # ==================== 混合查询 ====================

    def hybrid_search(
        self,
        query_text: str,
        limit: int = 10,
        include_relations: bool = True
    ) -> Dict[str, Any]:
        """
        混合搜索：向量搜索 + 图关系扩展。

        Args:
            query_text: 查询文本
            limit: 返回结果数量
            include_relations: 是否包含关系信息

        Returns:
            包含chunks、entities、relations的字典
        """
        # 1. 向量搜索
        chunks = self.text_search(query_text, limit)

        # 2. 提取实体
        entity_names = set()
        for chunk in chunks:
            entity_names.update(chunk.entity_ids)

        # 3. 获取实体详情
        entities = {}
        for name in entity_names:
            entity = self.get_entity(name)
            if entity:
                entities[name] = entity

        # 4. 获取关系（如果需要）
        relations = []
        if include_relations and entity_names:
            with self.neo4j_driver.session() as session:
                names_list = list(entity_names)
                result = session.run("""
                    MATCH (e1:Entity)-[r]-(e2:Entity)
                    WHERE e1.name IN $names AND e2.name IN $names
                    RETURN e1.name, type(r) AS rel_type, e2.name
                """, names=names_list)

                for record in result:
                    relations.append(RelationInfo(
                        source=record["e1.name"],
                        target=record["e2.name"],
                        relation_type=record["rel_type"]
                    ))

        return {
            "chunks": chunks,
            "entities": entities,
            "relations": relations
        }

    # ==================== 增量同步 ====================

    def get_updates_since(self, timestamp: datetime) -> List[Dict[str, Any]]:
        """
        获取指定时间之后的更新。

        Args:
            timestamp: 起始时间戳

        Returns:
            更新的chunks列表
        """
        if not self.pg_pool:
            raise RuntimeError("PostgreSQL not configured")

        conn = self.pg_pool.getconn()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT *
                    FROM document_chunks
                    WHERE is_active = TRUE AND updated_at > %s
                    ORDER BY updated_at DESC
                """, (timestamp,))

                return [dict(row) for row in cur.fetchall()]

        finally:
            self.pg_pool.putconn(conn)

    # ==================== 统计信息 ====================

    def get_stats(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        stats = {}

        if self.pg_pool:
            conn = self.pg_pool.getconn()
            try:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT
                            COUNT(*) as total_chunks,
                            COUNT(DISTINCT source) as total_sources,
                            MAX(updated_at) as last_updated
                        FROM document_chunks
                        WHERE is_active = TRUE
                    """)
                    stats['postgres'] = dict(cur.fetchone())
            finally:
                self.pg_pool.putconn(conn)

        if self.neo4j_driver:
            with self.neo4j_driver.session() as session:
                result = session.run("""
                    MATCH (e:Entity)
                    RETURN count(e) as total_entities
                """)
                record = result.single()
                stats['neo4j'] = {'total_entities': record["total_entities"]}

        return stats

    def close(self):
        """关闭所有连接"""
        if self.pg_pool:
            self.pg_pool.closeall()
            self.pg_pool = None

        if self.neo4j_driver:
            self.neo4j_driver.close()
            self.neo4j_driver = None


# 便捷函数
def create_client(
    postgres_host: str = "localhost",
    postgres_port: int = 5432,
    postgres_database: str = "soc_knowledge",
    postgres_user: str = "soc_reader",
    postgres_password: str = "",
    neo4j_uri: str = "bolt://localhost:7687",
    neo4j_user: str = "neo4j",
    neo4j_password: str = ""
) -> SoCKnowledgeClient:
    """
    创建知识库客户端的便捷函数。

    Returns:
        SoCKnowledgeClient实例
    """
    postgres_config = {
        'host': postgres_host,
        'port': postgres_port,
        'database': postgres_database,
        'user': postgres_user,
        'password': postgres_password,
    }

    neo4j_config = {
        'uri': neo4j_uri,
        'user': neo4j_user,
        'password': neo4j_password,
    }

    return SoCKnowledgeClient(postgres_config, neo4j_config)
