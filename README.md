# SoC芯片数据清理工具

为自研SoC芯片问题分析构建数据清理工具，支持多种文档格式的解析、实体抽取和向量化存储。

## 功能特性

- **多格式支持**: Word (.docx)、PowerPoint (.pptx)、Markdown (.md)、纯文本 (.txt)、网页
- **智能分块**: 基于内容类型的混合分块策略（结构化 + 语义）
- **实体抽取**: 规则驱动的SoC实体和关系抽取（IP核、寄存器、总线、中断、时钟、电源域）
- **图片处理**: 支持多模态大模型处理架构图、流程图等复杂图片
- **向量存储**: PostgreSQL + pgvector 存储文档嵌入
- **知识图谱**: Neo4j 存储实体和关系
- **读写分离**: 支持与查询系统共享数据库，自动时间戳同步

## 技术栈

| 组件 | 选型 |
|------|------|
| 编程语言 | Python 3.10+ |
| 向量库 | PostgreSQL + pgvector |
| 知识图谱 | Neo4j |
| 嵌入模型 | BAAI/bge-m3 (BGE-M3) |
| 文档解析 | python-docx, python-pptx |

## 项目结构

```
data_wrapper/
├── src/
│   ├── parsers/              # 文档解析器
│   ├── processors/           # 数据处理器
│   ├── models/               # SoC领域模型
│   ├── storage/              # 存储层
│   ├── main.py               # 主处理流程
│   └── cli.py                # CLI入口
├── config/
│   ├── config.yaml           # 系统配置
│   └── entities.yaml         # 实体规则配置
├── shared/
│   └── schemas/              # 共享数据库Schema
│       ├── postgres.sql      # PostgreSQL结构定义
│       └── neo4j.cql         # Neo4j结构定义
├── requirements.txt
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动数据库

使用 Docker Compose 快速启动：

```bash
docker-compose up -d
```

或手动启动：

```bash
# PostgreSQL + pgvector
docker run -d \
  --name soc-postgres \
  -e POSTGRES_PASSWORD=yourpassword \
  -e POSTGRES_DB=soc_knowledge \
  -p 5432:5432 \
  pgvector/pgvector:pg16

# Neo4j
docker run -d \
  --name soc-neo4j \
  -e NEO4J_AUTH=neo4j/yourpassword \
  -p 7474:7474 \
  -p 7687:7687 \
  neo4j:latest
```

### 3. 初始化数据库

```bash
python -m src.cli init-pg -w yourpassword
```

### 4. 配置

编辑 `config/config.yaml` 或使用环境变量：

```bash
export POSTGRES_HOST=localhost
export POSTGRES_PASSWORD=yourpassword
export NEO4J_URI=bolt://localhost:7687
export NEO4J_PASSWORD=yourpassword
```

### 5. 处理文档

```bash
# 处理单个文档（DRY RUN模式）
python -m src.cli process document.docx

# 处理目录
python -m src.cli process ./docs/

# 实际写入数据库
python -m src.cli process document.docx --no-dry-run

# 查看数据库状态
python -m src.cli status
```

## CLI 命令

| 命令 | 说明 |
|------|------|
| `process PATH` | 处理文档或目录 |
| `status` | 查看数据库统计 |
| `parse PATH` | 解析文档并显示结构（调试） |
| `extract PATH` | 抽取实体（调试） |
| `truncate` | 清空所有数据 |
| `init-pg` | 初始化PostgreSQL数据库 |
| `config-show` | 显示当前配置 |

## 数据库架构

### PostgreSQL Schema

```sql
document_chunks (
    id SERIAL PRIMARY KEY,
    chunk_id VARCHAR(64) UNIQUE,
    content TEXT NOT NULL,
    embedding vector(1024),
    source VARCHAR(512),
    chunk_type VARCHAR(32),
    entity_ids TEXT[],
    created_at TIMESTAMP,
    updated_at TIMESTAMP
)
```

完整Schema定义见 `shared/schemas/postgres.sql`

### Neo4j Schema

```cypher
(:IPCore)-[:HAS_REG]->(:Register)
(:IPCore)-[:CONNECTED_TO]->(:Bus)
(:IPCore)-[:HAS_INTERRUPT]->(:Interrupt)
(:IPCore)-[:CLOCKED_BY]->(:ClockDomain)
(:IPCore)-[:POWERED_BY]->(:PowerDomain)
```

完整Schema定义见 `shared/schemas/neo4j.cql`

## 实体类型

| 类型 | 说明 | 示例 |
|------|------|------|
| IP核 | CPU、GPU、NPU等 | `CPU0`, `NPU_CORE`, `DMA_CTRL` |
| 寄存器 | 配置寄存器 | `CTRL_REG`, `STATUS_REG` |
| 总线 | AXI、APB等 | `AXI`, `APB`, `AHB_BUS` |
| 中断 | 中断号 | `IRQ_0`, `IRQ_NPU_DONE` |
| 时钟域 | 时钟域 | `CLK_CPU`, `HCLK` |
| 电源域 | 电源域 | `PD_CPU`, `VDD_CORE` |

## VLM图片处理

系统支持通过API调用多模态大模型处理文档中的图片，特别是架构图、流程图等。

### 支持的VLM提供商

| 提供商 | 标识符 | 模型示例 |
|--------|--------|----------|
| 通义千问VL | `qwen_vl` | qwen-vl-max-latest |
| GPT-4 Vision | `gpt4v` | gpt-4o |
| Claude Vision | `claude` | claude-3-5-sonnet |
| 智谱GLM | `glm_vl` | glm-4v |
| 豆包VL | `doubao_vl` | - |

### 配置VLM

1. 获取API密钥
   - 通义千问: [DashScope控制台](https://dashscope.console.aliyun.com/apiKey)
   - GPT-4V: [OpenAI API Keys](https://platform.openai.com/api-keys)

2. 配置环境变量

```bash
# 启用VLM
export VLM_ENABLED=true
export VLM_PROVIDER=qwen_vl
export VLM_API_KEY=your_api_key
```

3. 启用Word图片提取

```yaml
# config/config.yaml
parsing:
  word:
    extract_images: true
    vlm_enabled: true
    vlm_config:
      provider: qwen_vl
      api_key: ${VLM_API_KEY}
```

详细配置见 [docs/vlm_guide.md](docs/vlm_guide.md)

## 配置说明

主要配置项：

```yaml
# 数据库连接
database:
  postgres:
    host: localhost
    port: 5432
    database: soc_knowledge
    user: soc_writer
  neo4j:
    uri: bolt://localhost:7687

# 嵌入模型
embedding:
  model_name: BAAI/bge-m3
  device: cpu  # or cuda

# ETL配置
etl:
  dry_run: true  # 关闭以实际写入数据库

# 分块策略
processing:
  chunking:
    max_size: 1000
    strategy: hybrid  # structured, semantic, hybrid
```

## 共享数据库

本系统设计支持与查询系统共享数据库：

1. **读写分离**: 本系统使用 `soc_writer` 用户写入，查询系统使用只读用户
2. **时间戳同步**: 所有数据更新自动更新 `updated_at` 字段
3. **增量同步**: 查询系统可通过 `updated_at` 时间戳获取增量更新

```sql
-- 查询系统获取更新
SELECT * FROM document_chunks
WHERE updated_at > '2024-01-20 10:00:00';
```

## 开发

```bash
# 运行测试
pytest

# 代码格式化
black src/

# 代码检查
flake8 src/
```

## License

MIT
