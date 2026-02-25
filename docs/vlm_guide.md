# VLM图片处理指南

## 概述

本系统支持通过API调用多模态大模型（VLM）来处理文档中的图片，特别是架构图、流程图等复杂图片。

## 支持的VLM提供商

| 提供商 | 标识 | 模型示例 | 说明 |
|--------|------|----------|------|
| 通义千问VL | `qwen_vl` | qwen-vl-max-latest | 阿里云，推荐使用 |
| GPT-4 Vision | `gpt4v` | gpt-4o | OpenAI |
| Claude Vision | `claude` | claude-3-5-sonnet | Anthropic |
| 智谱GLM | `glm_vl` | glm-4v | 智谱AI |
| 豆包VL | `doubao_vl` | - | 字节跳动 |

## 配置步骤

### 1. 获取API密钥

**通义千问VL（推荐）**：
1. 访问 [阿里云DashScope](https://dashscope.console.aliyun.com/apiKey)
2. 创建API密钥
3. 新用户有免费额度

**GPT-4V**：
1. 访问 [OpenAI API](https://platform.openai.com/api-keys)
2. 创建API密钥

**Claude Vision**：
1. 访问 [Anthropic Console](https://console.anthropic.com/)
2. 创建API密钥

### 2. 配置环境变量

编辑 `.env` 文件：

```bash
# 启用VLM
VLM_ENABLED=true

# 选择提供商
VLM_PROVIDER=qwen_vl

# API密钥
VLM_API_KEY=your_api_key_here

# 可选：指定模型
VLM_MODEL=qwen-vl-max-latest
```

### 3. 运行系统

```bash
# 确保Word解析器启用了图片提取
# config/config.yaml中设置：
#   word:
#     extract_images: true
#     vlm_enabled: true

# 处理文档
python -m src.cli process document.docx --no-dry-run
```

## 处理流程

```
Word文档
    ↓
提取图片
    ↓
┌─────────────────┐
│ 图片分类         │ → architecture / flow_chart / table / etc
├─────────────────┤
│ 获取上下文       │ → 前后文段落
├─────────────────┤
│ 调用VLM API     │ → 分析图片内容
├─────────────────┤
│ 生成图片块       │ → 包含描述、实体、结构信息
└─────────────────┘
    ↓
与其他内容一起分块、向量化
```

## 输出示例

### 架构图处理

**输入图片**：SoC架构图

**VLM输出**：
```json
{
  "modules": ["CPU", "NPU", "DMA_CTRL", "DDR_CTRL"],
  "connections": [
    {"from": "CPU", "to": "NPU", "bus": "AXI"},
    {"from": "NPU", "to": "DDR_CTRL", "bus": "AXI"}
  ],
  "clocks": ["CLK_CPU", "CLK_NPU"],
  "summary": "SoC包含CPU和NPU两个核心，通过AXI总线连接到DDR控制器"
}
```

**存储到向量库的内容**：
```
【章节】系统架构
【图片类型】architecture
【前文】SoC核心包含以下处理单元...
【图片描述】SoC包含CPU和NPU两个核心，通过AXI总线连接到DDR控制器
【识别实体】CPU, NPU, DMA_CTRL, DDR_CTRL, AXI
【后文】如图所示，各模块之间通过...
```

## 费用估算

以通义千问VL为例：

| 操作 | 调用次数 | 单次费用 | 总费用 |
|------|----------|----------|--------|
| 架构图分析 | ~100张 | ¥0.01 | ~¥1 |
| 流程图分析 | ~50张 | ¥0.01 | ~¥0.5 |

**省钱技巧**：
1. 通义千问新用户有免费额度
2. 可以只对重要图片使用VLM
3. 使用缓存避免重复分析

## API调用示例

### 直接调用VLM客户端

```python
from src.processors.vlm_client import VLMClient, VLMProvider

# 配置
config = {
    'provider': 'qwen_vl',
    'api_key': 'your_api_key',
    'model': 'qwen-vl-max-latest'
}

# 创建客户端
client = VLMClient(config)

# 读取图片
with open('architecture.png', 'rb') as f:
    image_data = f.read()

# 分类图片类型
image_type = client.classify_image(image_data)
print(f"图片类型: {image_type}")

# 分析图片
result = client.analyze_image(
    image_data,
    context="这是NPU核心的架构说明"
)

print(f"描述: {result.text}")
print(f"实体: {result.entities}")
print(f"结构: {result.structure}")
```

## 故障排查

### 1. API调用失败

```
Error: 401 Unauthorized
```

**解决**：检查API密钥是否正确

### 2. 图片处理超时

```
Error: timeout
```

**解决**：增加超时设置
```yaml
vlm_config:
  timeout: 120  # 增加到120秒
```

### 3. 内存不足

**解决**：
1. 处理大图片前先压缩
2. 批量处理时控制并发数

## 最佳实践

1. **选择合适的提供商**
   - 国内用户：通义千问VL（延迟低、价格便宜）
   - 国际用户：GPT-4V（质量高）

2. **控制成本**
   - 只对架构图、流程图使用VLM
   - 表格用传统OCR即可

3. **提高质量**
   - 提供上下文信息
   - 使用结构化提示词

4. **缓存结果**
   - 对相同图片缓存VLM结果
   - 避免重复调用API
