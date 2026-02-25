"""SoC Knowledge Base Query SDK 使用��例

演示如何使用SDK查询SoC知识库。
"""

from sdk.client import create_client, SoCKnowledgeClient


def main():
    # ==================== 创建客户端 ====================

    # 方式1: 使用便捷函数
    client = create_client(
        postgres_host="localhost",
        postgres_port=5432,
        postgres_database="soc_knowledge",
        postgres_user="soc_reader",
        postgres_password="your_password",
        neo4j_uri="bolt://localhost:7687",
        neo4j_user="neo4j",
        neo4j_password="your_password"
    )

    # 方式2: 使用配置字典
    # client = SoCKnowledgeClient(
    #     postgres_config={
    #         'host': 'localhost',
    #         'port': 5432,
    #         'database': 'soc_knowledge',
    #         'user': 'soc_reader',
    #         'password': 'your_password',
    #     },
    #     neo4j_config={
    #         'uri': 'bolt://localhost:7687',
    #         'user': 'neo4j',
    #         'password': 'your_password',
    #     }
    # )

    # ==================== 设置嵌入模型 ====================

    # 使用BGE-M3模型（需��装FlagEmbedding）
    # from FlagEmbedding import BGEM3FlagModel
    # model = BGEM3FlagModel(model_name_or_path="BAAI/bge-m3")
    # client.set_embedding_model(model)

    # 或使用本地API
    # import requests
    # class LocalEmbeddingModel:
    #     def encode(self, text, return_dense=True):
    #         response = requests.post(
    #             "http://localhost:11434/api/embed",
    #             json={"model": "nomic-embed-text", "input": text}
    #         )
    #         return {'dense_vecs': response.json()['embeddings']}
    # client.set_embedding_model(LocalEmbeddingModel())

    # ==================== 示例1: 简单文本搜索 ====================

    print("=" * 50)
    print("示例1: 文本搜索")
    print("=" * 50)

    # results = client.text_search(
    #     query_text="NPU控制寄存器的配置",
    #     limit=5
    # )

    # for i, result in enumerate(results, 1):
    #     print(f"\n结果 {i}:")
    #     print(f"  相似度: {result.similarity:.3f}")
    #     print(f"  类型: {result.chunk_type}")
    #     print(f"  来源: {result.source}")
    #     print(f"  内容: {result.content[:100]}...")
    #     print(f"  实体: {', '.join(result.entity_ids)}")

    # ==================== 示例2: 向量搜索（带过滤） ====================

    print("\n" + "=" * 50)
    print("示例2: 向量搜索（带过滤）")
    print("=" * 50)

    # 假设已有查询向量
    # query_embedding = model.encode("NPU的寄存器配置")['dense_vecs']

    # results = client.vector_search(
    #     query_embedding=query_embedding.tolist(),
    #     limit=10,
    #     chunk_types=['register', 'table'],  # 只查寄存器和表格
    #     entity_ids=['NPU_CORE'],             # 包含NPU_CORE实体
    #     min_similarity=0.7                    # 相似度>0.7
    # )

    # ==================== 示例3: 实体查询 ====================

    print("\n" + "=" * 50)
    print("示例3: 实体查询")
    print("=" * 50)

    # entity = client.get_entity("NPU_CORE")
    # if entity:
    #     print(f"实体名称: {entity.name}")
    #     print(f"实体类型: {entity.type}")
    #     print(f"描述: {entity.description}")
    #     print(f"属性: {entity.attributes}")

    # ==================== 示例4: 关系网络查询 ====================

    print("\n" + "=" * 50)
    print("示例4: 关系网络")
    print("=" * 50)

    # entities, relations = client.get_entity_relations("NPU_CORE", max_depth=2)
    #
    # print(f"\n找到 {len(entities)} 个相关实体:")
    # for entity in entities:
    #     print(f"  - {entity.name} ({entity.type})")
    #
    # print(f"\n找到 {len(relations)} 个关系:")
    # for rel in relations[:10]:  # 只显示前10个
    #     print(f"  {rel.source} --[{rel.relation_type}]--> {rel.target}")

    # ==================== 示例5: 混合搜索 ====================

    print("\n" + "=" * 50)
    print("示例5: 混合搜索（向量+图）")
    print("=" * 50)

    # result = client.hybrid_search(
    #     query_text="NPU的时钟配置和中断处理",
    #     limit=5,
    #     include_relations=True
    # )
    #
    # print(f"\n找到 {len(result['chunks'])} 个相关文档块")
    # print(f"涉及 {len(result['entities'])} 个实体")
    # print(f"包含 {len(result['relations'])} 个关系")
    #
    # 显示结果
    # for i, chunk in enumerate(result['chunks'], 1):
    #     print(f"\n块 {i}: {chunk.chunk_type} - 相似度 {chunk.similarity:.3f}")
    #     print(f"  {chunk.content[:100]}...")

    # ==================== 示例6: 增量同步 ====================

    print("\n" + "=" * 50)
    print("示例6: 增量同步")
    print("=" * 50)

    # from datetime import datetime, timedelta
    #
    # # 获取最近1小时的更新
    # last_check = datetime.now() - timedelta(hours=1)
    # updates = client.get_updates_since(last_check)
    #
    # print(f"自 {last_check} 以来有 {len(updates)} 条更新")
    #
    # 保存这个时间点，下次使用
    # current_time = datetime.now()

    # ==================== 示例7: 统计信息 ====================

    print("\n" + "=" * 50)
    print("示例7: 统计信息")
    print("=" * 50)

    # stats = client.get_stats()
    #
    # if 'postgres' in stats:
    #     pg_stats = stats['postgres']
    #     print(f"\nPostgreSQL:")
    #     print(f"  总文档块: {pg_stats['total_chunks']}")
    #     print(f"  总来源: {pg_stats['total_sources']}")
    #     print(f"  最后更新: {pg_stats['last_updated']}")
    #
    # if 'neo4j' in stats:
    #     neo4j_stats = stats['neo4j']
    #     print(f"\nNeo4j:")
    #     print(f"  总实体: {neo4j_stats['total_entities']}")

    # ==================== 示例8: 复杂查询 ====================

    print("\n" + "=" * 50)
    print("示例8: 复杂查询（RAG场景）")
    print("=" * 50)

    # 场景：用户询问"NPU如何配置DMA传输"

    # 1. 语义搜索相关文档
    # query = "NPU DMA传输配置"
    # chunks = client.text_search(query, limit=3)
    #
    # # 2. 提取相关实体
    # entity_names = set()
    # for chunk in chunks:
    #     entity_names.update(chunk.entity_ids)
    #
    # # 3. 获取实体关系
    # all_relations = []
    # for name in entity_names:
    #     _, relations = client.get_entity_relations(name, max_depth=1)
    #     all_relations.extend(relations)
    #
    # # 4. 组织结果供LLM使用
    # context = {
    #     "relevant_documents": [
    #         {
    #             "content": chunk.content,
    #             "source": chunk.source,
    #             "similarity": chunk.similarity
    #         }
    #         for chunk in chunks
    #     ],
    #     "related_entities": [
    #         {"name": name, "type": client.get_entity(name).type}
    #         for name in entity_names
    #     ],
    #     "entity_relations": [
    #         {
    #             "source": r.source,
    #             "relation": r.relation_type,
    #             "target": r.target
    #         }
    #         for r in all_relations
    #     ]
    # }
    #
    # # 5. 传递给LLM生成答案
    # # answer = llm.generate(query, context)

    # ==================== 关闭连接 ====================

    client.close()
    print("\n演示完成")


if __name__ == '__main__':
    # 检查依赖
    try:
        import psycopg2
        from neo4j import GraphDatabase
        print("所有依赖已安装，运行示例...")
        # main()
        print("\n注意: 请配置数据库密码后取消注释代码运行")
    except ImportError as e:
        print(f"缺少依赖: {e}")
        print("请安装: pip install psycopg2 neo4j")
