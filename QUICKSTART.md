# 快速开始指南

## 数据写入系统（本系统）

### 1. 安装

```bash
# 克隆项目
git clone <repo_url>
cd data_wrapper

# 安装依赖
pip install -r requirements.txt
```

### 2. 启动数据库

```bash
# 使��Docker Compose
docker-compose up -d

# 或使用Make
make run-db
```

### 3. 初始化数据库

```bash
python -m src.cli init-pg -w your_password
```

### 4. 处理文档

```bash
# DRY RUN（不写入数据库）
python -m src.cli process examples/register_description.md

# 实际写入
python -m src.cli process examples/register_description.md --no-dry-run
```

### 5. 查看状态

```bash
python -m src.cli status
```

---

## 查询系统（下游系统）

### 步骤1: 设置只读用户

```bash
# 在写入系统服务器上运行
python shared/scripts/setup_consumer_db.py
```

按提示输入密码后，会生成 `.env.consumer` 文件。

### 步骤2: 安装SDK

```bash
# 将sdk目录复制到查询系统项目
cp -r sdk/ <query_system>/sdk/
cp shared/docs/api.md <query_system>/docs/

# 安装依赖
pip install psycopg2-binary neo4j
```

### 步骤3: 配置环境变量

```bash
# 复制并配置环境变量
cp .env.consumer .env
# 编辑.env，设置数据库连接信息
```

### 步骤4: 查询数据

```python
from sdk.client import create_client

# 创建客户端
client = create_client(
    postgres_host="localhost",
    postgres_port=5432,
    postgres_database="soc_knowledge",
    postgres_user="soc_reader",
    postgres_password="your_password",
    neo4j_uri="bolt://localhost:7687",
    neo4j_user="soc_reader",
    neo4j_password="your_password"
)

# 设置嵌入模型
from FlagEmbedding import BGEM3FlagModel
model = BGEM3FlagModel(model_name_or_path="BAAI/bge-m3")
client.set_embedding_model(model)

# 查询
results = client.text_search("NPU寄存器配置", limit=5)
for r in results:
    print(f"{r.similarity:.2f}: {r.content[:50]}...")

# 获取实体详情
entity = client.get_entity("NPU_CORE")
print(f"{entity.name}: {entity.description}")

# 混合查询
result = client.hybrid_search("NPU的时钟和中断", include_relations=True)
print(f"找到 {len(result['chunks'])} 个文档块")
print(f"涉及 {len(result['entities'])} 个实体")

# 关闭连接
client.close()
```

---

## 增量同步

查询系统定期获取更新：

```python
from datetime import datetime, timedelta
from sdk.client import create_client

client = create_client(...)

# 获取最近1小时的更新
last_check = datetime.now() - timedelta(hours=1)
updates = client.get_updates_since(last_check)

print(f"有 {len(updates)} 条新数据")

# 更新本地缓存
for update in updates:
    # 处理更新...
    pass

client.close()
```

---

## Docker Compose 部署

### 单机部署

```yaml
# docker-compose.yml
services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: soc_writer
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: soc_knowledge
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  neo4j:
    image: neo4j:5.26.0-community
    environment:
      NEO4J_AUTH: neo4j/${NEO4J_PASSWORD}
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - neo4j_data:/data
```

### 分布式部署

写入系统和查询系统在不同服务器：

**写入系统**:
- 连接本地PostgreSQL作为writer用户
- 处理文档并写入数据

**查询系统**:
- 远程连接PostgreSQL作为reader用户
- 只执行查询操作

---

## 常见问题

### 1. 连接失败

检查数据库是否启动：
```bash
docker-compose ps
```

检查网络连接：
```bash
telnet localhost 5432
telnet localhost 7687
```

### 2. 向量搜索返回空

确保pgvector扩展已安装：
```sql
SELECT extname FROM pg_extension WHERE extname = 'vector';
```

### 3. 嵌入模型加载慢

使用本地模型或缓存：
```python
# 首次运行会下载模型
# 后续运行使用缓存
model = BGEM3FlagModel(
    model_name_or_path="BAAI/bge-m3",
    cache_dir="./cache/models"
)
```

---

## 性能优化

### PostgreSQL

```sql
-- 创建向量索引（需要先有数据）
CREATE INDEX ON document_chunks
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- 定期分析表
ANALYZE document_chunks;
```

### Neo4j

```cypher
-- 创建约束（唯一性 + 索引）
CREATE CONSTRAINT entity_name_unique
FOR (e:Entity) REQUIRE e.name IS UNIQUE;
```

---

## 监控

### 健康检查

```bash
# PostgreSQL
docker exec soc-postgres pg_isready

# Neo4j
curl http://localhost:7474
```

### 统计信息

```bash
python -m src.cli status
```

---

## 更多资源

- [API文档](shared/docs/api.md)
- [Schema定义](shared/schemas/)
- [查询示例](sdk/examples/query_example.py)
