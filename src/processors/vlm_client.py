"""Multimodal LLM Client

通过API调用多模态大模型处理图片。
支持多种VLM提供商：通义千问VL、GPT-4V、Claude Vision等。
"""

import base64
import requests
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum


class VLMProvider(Enum):
    """VLM提供商"""
    QWEN_VL = "qwen_vl"          # 通义千问VL
    GPT4V = "gpt4v"              # GPT-4 Vision
    CLAUDE_VISION = "claude"       # Claude Vision
    GLM_VL = "glm_vl"             # 智谱GLM-4V
    DOUBAO_VL = "doubao_vl"       # 豆包VL（字节）
    BAICHUAN_VL = "baichuan_vl"   # 百川智能


class ImageType(Enum):
    """图片类型"""
    ARCHITECTURE = "architecture"    # 架构图
    FLOW_CHART = "flow_chart"      # 流程图
    TABLE = "table"                 # 表格
    DIAGRAM = "diagram"            # 其他图示
    TEXT_DENSE = "text_dense"       # 密集文字
    UNKNOWN = "unknown"


@dataclass
class VLMResult:
    """VLM处理结果"""
    text: str                      # 提取/描述的文字
    entities: List[str]             # 识别的实体
    image_type: ImageType           # 图片类型
    structure: Optional[Dict] = None  # 结构化信息
    raw_response: Dict = None       # 原始响应


class VLMClient:
    """
    多模态大模型客户端。

    支持通过API调用多种VLM提供商。
    """

    def __init__(self, config: Dict[str, Any]):
        """
        初始化VLM客户端。

        Args:
            config: VLM配置
                - provider: 提供商 (qwen_vl, gpt4v, claude, etc.)
                - api_key: API密钥
                - base_url: API端点（可选）
                - model: 模型名称（可选）
                - timeout: 超时时间
        """
        self.provider = VLMProvider(config.get('provider', 'qwen_vl'))
        self.api_key = config.get('api_key', '')
        self.base_url = config.get('base_url')
        self.model = config.get('model')
        self.timeout = config.get('timeout', 60)

        # 提示词模板
        self.prompts = self._load_prompts()

    def _load_prompts(self) -> Dict[str, str]:
        """加载不同场景的提示词"""
        return {
            'classify': """
请分析这张图片，判断它的类型。只返回类型名称，不要有其他内容。

可选类型：
- architecture: 系统架构图，显示模块组成和连接关系
- flow_chart: 流程图，显示操作步骤或数据流
- table: 表格图片
- diagram: 其他类型的技术图示
- text_dense: 密集的纯文字内容
- unknown: 无法确定

回答格式：类型
            """,

            'architecture': """
这是一张SoC系统架构图。

请分析这张图并提供以下信息：
1. 图中包含哪些IP核或模块？（列出所有能看到的模块名称）
2. 这些模块之间如何连接？（说明总线类型、方向）
3. 有哪些时钟域或电源域？

回答格式（JSON）：
{
  "modules": ["模块1", "模块2", ...],
  "connections": [
    {"from": "模块A", "to": "模块B", "bus": "AXI/APB等"}
  ],
  "clocks": ["时钟域1", ...],
  "powers": ["电源域1", ...],
  "summary": "用一两句话描述整体架构"
}
            """,

            'flow_chart': """
这是一张流程图。

请分析并回答：
1. 流程的主要步骤是什么？
2. 涉及哪些模块或组件？
3. 数据或信号的流动方向？

回答格式（JSON）：
{
  "steps": ["步骤1", "步骤2", ...],
  "components": ["组件1", ...],
  "direction": "数据流动描述",
  "summary": "用一句话总结这个流程"
}
            """,

            'table': """
这是一张表格图片。

请识别表格内容并提取：
1. 表头有哪些列？
2. 每一行对应什么内容？

回答格式（JSON）：
{
  "headers": ["列1", "列2", ...],
  "rows": [
    {"列1": "值1", "列2": "值2", ...},
    ...
  ],
  "summary": "表格的主要内容"
}
            """,

            'general': """
这是一张技术文档中的图片。

请分析这张图并回答：
1. 图片的主要内容是什么？
2. 图中提到了哪些技术术语、模块名称或参数？
3. 这张图与文档上下文说明了什么技术要点？

请用清晰的结构化方式回答。
            """
        }

    def classify_image(self, image_data: bytes) -> ImageType:
        """
        分类图片类型。

        Args:
            image_data: 图片二进制数据

        Returns:
            图片类型
        """
        prompt = self.prompts['classify']

        if self.provider == VLMProvider.QWEN_VL:
            result = self._call_qwen_vl(image_data, prompt)
        elif self.provider == VLMProvider.GPT4V:
            result = self._call_gpt4v(image_data, prompt)
        elif self.provider == VLMProvider.CLAUDE_VISION:
            result = self._call_claude(image_data, prompt)
        else:
            result = self._call_generic(image_data, prompt)

        # 解析结果
        text = result.get('text', '').strip().lower()
        for img_type in ImageType:
            if img_type.value in text:
                return img_type

        return ImageType.UNKNOWN

    def analyze_image(
        self,
        image_data: bytes,
        image_type: Optional[ImageType] = None,
        context: Optional[str] = None
    ) -> VLMResult:
        """
        分析图片内容。

        Args:
            image_data: 图片二进制数据
            image_type: 图片类型（可选，会自动分类）
            context: 周围文字上下文（可选）

        Returns:
            VLM处理结果
        """
        # 自动分类
        if image_type is None:
            image_type = self.classify_image(image_data)

        # 选择提示词
        if image_type == ImageType.ARCHITECTURE:
            prompt = self.prompts['architecture']
        elif image_type == ImageType.FLOW_CHART:
            prompt = self.prompts['flow_chart']
        elif image_type == ImageType.TABLE:
            prompt = self.prompts['table']
        else:
            prompt = self.prompts['general']

        # 添加上下文
        if context:
            prompt = f"以下是与图片相关的文字上下文：\n{context}\n\n" + prompt

        # 调用API
        if self.provider == VLMProvider.QWEN_VL:
            response = self._call_qwen_vl(image_data, prompt)
        elif self.provider == VLMProvider.GPT4V:
            response = self._call_gpt4v(image_data, prompt)
        elif self.provider == VLMProvider.CLAUDE_VISION:
            response = self._call_claude(image_data, prompt)
        else:
            response = self._call_generic(image_data, prompt)

        # 解析结果
        text = response.get('text', '')
        entities = self._extract_entities(text)
        structure = self._parse_structure(text, image_type)

        return VLMResult(
            text=text,
            entities=entities,
            image_type=image_type,
            structure=structure,
            raw_response=response
        )

    def _call_qwen_vl(self, image_data: bytes, prompt: str) -> Dict[str, Any]:
        """调用通义千问VL API"""
        # 编码图片为base64
        image_base64 = base64.b64encode(image_data).decode('utf-8')

        url = self.base_url or "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"

        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }

        model = self.model or "qwen-vl-max-latest"

        payload = {
            "model": model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"image": image_base64},
                            {"text": prompt}
                        ]
                    }
                ]
            },
            "parameters": {
                "result_format": "message"
            }
        }

        response = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        result = response.json()

        # 提取文本
        text = ""
        if 'output' in result and 'choices' in result['output']:
            text = result['output']['choices'][0]['message']['content'][0]['text']

        return {
            'text': text,
            'raw': result
        }

    def _call_gpt4v(self, image_data: bytes, prompt: str) -> Dict[str, Any]:
        """调用GPT-4 Vision API"""
        import base64

        image_base64 = base64.b64encode(image_data).decode('utf-8')

        url = self.base_url or "https://api.openai.com/v1/chat/completions"

        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }

        model = self.model or "gpt-4o"

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}},
                        {"type": "text", "text": prompt}
                    ]
                }
            ],
            "max_tokens": 2000
        }

        response = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        result = response.json()

        text = result['choices'][0]['message']['content']

        return {
            'text': text,
            'raw': result
        }

    def _call_claude(self, image_data: bytes, prompt: str) -> Dict[str, Any]:
        """调用Claude Vision API"""
        image_base64 = base64.b64encode(image_data).decode('utf-8')

        url = self.base_url or "https://api.anthropic.com/v1/messages"

        headers = {
            'x-api-key': self.api_key,
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01'
        }

        model = self.model or "claude-3-5-sonnet-20241022"

        media_type = "image/jpeg"
        if image_data[:4] == b'\x89PNG':
            media_type = "image/png"

        payload = {
            "model": model,
            "max_tokens": 2000,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_base64}},
                        {"type": "text", "text": prompt}
                    ]
                }
            ]
        }

        response = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        result = response.json()

        text = result['content'][0]['text']

        return {
            'text': text,
            'raw': result
        }

    def _call_generic(self, image_data: bytes, prompt: str) -> Dict[str, Any]:
        """通用API调用（通过自定义base_url）"""
        if not self.base_url:
            raise ValueError("base_url is required for generic API")

        image_base64 = base64.b64encode(image_data).decode('utf-8')

        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }

        # 通用格式，适配大多数API
        payload = {
            "model": self.model or "default",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"image": image_base64},
                        {"text": prompt}
                    ]
                }
            ]
        }

        response = requests.post(self.base_url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        result = response.json()

        # 尝试从常见位置提取文本
        text = ""
        if 'choices' in result:
            text = result['choices'][0]['message']['content']
        elif 'output' in result and 'text' in result['output']:
            text = result['output']['text']
        elif 'text' in result:
            text = result['text']
        else:
            text = str(result)

        return {
            'text': text,
            'raw': result
        }

    def _extract_entities(self, text: str) -> List[str]:
        """从文本中提取实体"""
        import re

        entities = []

        # 匹配常见的SoC实体模式
        entity_patterns = [
            r'\b(CPU|GPU|NPU|DSP|VPU|DMA|UART|SPI|I2C|GPIO|USB|PCIe|DDR|SRAM)\b',
            r'\b[A-Z]{2,}_(CORE|MODULE|IP|CTRL|REG|BUS)\b',
            r'\b(AXI|APB|AHB|PCIe)\b',
            r'\b(IRQ|INT)[_\d]+\b',
            r'\b(CLK|PCLK|HCLK)[_A-Z0-9]*\b',
        ]

        for pattern in entity_patterns:
            matches = re.findall(pattern, text)
            entities.extend(matches)

        return list(set(entities))

    def _parse_structure(self, text: str, image_type: ImageType) -> Optional[Dict]:
        """解析结构化信息"""
        import json
        import re

        # 尝试提取JSON
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        # 如果不是JSON，返回None
        return None


def create_vlm_client(config: Dict[str, Any]) -> VLMClient:
    """
    创建VLM客户端的便捷函数。

    Args:
        config: VLM配置
            {
                'provider': 'qwen_vl',  # 或 'gpt4v', 'claude'
                'api_key': 'your_api_key',
                'base_url': 'optional_custom_url',
                'model': 'optional_model_name'
            }

    Returns:
        VLMClient实例
    """
    return VLMClient(config)
