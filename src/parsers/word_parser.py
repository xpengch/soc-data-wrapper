"""Word Document Parser

Parses Microsoft Word (.docx) documents using python-docx.
Supports image extraction for VLM processing.
"""

import os
import io
from typing import List, Optional, Tuple
from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml import parse_xml
from docx.oxml.ns import qn  # noqa: F401

from src.models.entities import Document, Section
from src.models.image_block import DocumentImage
from src.parsers.base import BaseParser, ParseError


class WordParser(BaseParser):
    """Parser for Microsoft Word (.docx) documents"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self.extract_tables = self.config.get('extract_tables', True)
        self.extract_images = self.config.get('extract_images', False)

        # 图片处理配置
        self.vlm_enabled = self.config.get('vlm_enabled', False)
        self.vlm_config = self.config.get('vlm_config', {})

        # 延迟导入VLM客户端
        self._vlm_client = None

    @property
    def vlm_client(self):
        """延迟初始化VLM客户端"""
        if self._vlm_client is None and self.vlm_enabled:
            from src.processors.vlm_client import VLMClient
            self._vlm_client = VLMClient(self.vlm_config)
        return self._vlm_client

    def can_parse(self, file_path: str) -> bool:
        """Check if file is a .docx file"""
        return file_path.lower().endswith('.docx')

    def get_supported_extensions(self) -> List[str]:
        return ['.docx']

    def parse(self, file_path: str) -> Document:
        """
        Parse Word document into structured Document object.

        Args:
            file_path: Path to .docx file

        Returns:
            Document object with parsed content
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            docx = DocxDocument(file_path)
        except Exception as e:
            raise ParseError(f"Failed to open Word document", file_path, e)

        sections = []
        current_section = None
        full_content = []
        images = []  # 存储提取的图片

        # Extract core properties
        metadata = self._extract_metadata(docx)

        # 提取图片
        if self.extract_images:
            images = self._extract_images(docx, file_path)
            metadata['images_count'] = len(images)

        # 收集段落文字用于上下文
        all_paragraphs = [p.text.strip() for p in docx.paragraphs if p.text.strip()]

        # Process document elements
        element_index = 0
        for element in docx.element.body:
            if element.tag.endswith('p'):  # Paragraph
                para = None
                for p in docx.paragraphs:
                    if p._element == element:
                        para = p
                        break

                if para:
                    section = self._process_paragraph(para, file_path)
                    if section:
                        if section.is_heading():
                            # Start new section
                            if current_section:
                                sections.append(current_section)
                            current_section = section
                        else:
                            # Add to current section
                            if not current_section:
                                current_section = Section(
                                    content=section.content,
                                    title="",
                                    level=0
                                )
                            else:
                                if current_section.content:
                                    current_section.content += "\n"
                                current_section.content += section.content

                        full_content.append(section.content)

            elif element.tag.endswith('tbl'):  # Table
                if self.extract_tables:
                    table = None
                    for t in docx.tables:
                        if t._element == element:
                            table = t
                            break

                    if table:
                        section = self._process_table(table, file_path)
                        if section:
                            sections.append(section)
                            full_content.append(section.content)

            # 图片处理（通过图片列表）
            # 我们在所有元素处理完后统一处理图片

        # 处理提取的图片
        if self.extract_images and images:
            for img in images:
                # 获取上下文
                preceding_text = self._get_preceding_text(all_paragraphs, img.position)
                following_text = self._get_following_text(all_paragraphs, img.position)
                section_title = current_section.title if current_section else ""

                # 更新图片的上下文信息
                img.preceding_text = preceding_text
                img.following_text = following_text
                img.section_title = section_title

                # 如果启用VLM，处理图片
                if self.vlm_client:
                    try:
                        from src.processors.vlm_client import VLMClient, ImageType
                        from src.models.image_block import ImageBlock

                        vlm_result = self.vlm_client.analyze_image(
                            img.image_data,
                            context=f"前文: {preceding_text}\n后文: {following_text}"
                        )

                        # 创建ImageBlock
                        image_block = ImageBlock(
                            source=file_path,
                            page_number=img.page_number,
                            position=img.position,
                            image_type=vlm_result.image_type,
                            description=vlm_result.text,
                            entities=vlm_result.entities,
                            structure=vlm_result.structure,
                            preceding_text=preceding_text,
                            following_text=following_text,
                            section_title=section_title,
                        )

                        # 添加为特殊section
                        section = Section(
                            content=image_block.to_chunk_content(),
                            title=f"[图片] {vlm_result.image_type.value}",
                            level=0,
                            metadata={
                                'type': 'image_block',
                                'image_type': vlm_result.image_type.value,
                                'entities': vlm_result.entities,
                                'image_id': image_block.id,
                            }
                        )
                        sections.append(section)
                        full_content.append(section.content)

                        metadata['images_processed'] = metadata.get('images_processed', 0) + 1

                    except Exception as e:
                        print(f"Warning: Failed to process image with VLM: {e}")
                        metadata['images_failed'] = metadata.get('images_failed', 0) + 1

        # Don't forget the last section
        if current_section:
            sections.append(current_section)

        # Create document object
        content = "\n".join(full_content)

        return Document(
            source=file_path,
            content=content,
            doc_type="docx",
            sections=sections,
            metadata=metadata
        )

    def _extract_metadata(self, docx: DocxDocument) -> dict:
        """Extract document metadata"""
        metadata = {
            'title': docx.core_properties.title or '',
            'author': docx.core_properties.author or '',
            'created': str(docx.core_properties.created) if docx.core_properties.created else '',
            'modified': str(docx.core_properties.modified) if docx.core_properties.modified else '',
            'pages': len(docx.paragraphs),
        }

        # Count tables
        metadata['tables_count'] = len(docx.tables)

        return metadata

    def _process_paragraph(self, paragraph: Paragraph, source: str) -> Optional[Section]:
        """Process a paragraph element"""
        text = paragraph.text.strip()
        if not text:
            return None

        # Check if it's a heading
        style_name = paragraph.style.name if paragraph.style else ''
        level = self._get_heading_level(style_name)

        section = Section(
            content=text,
            title=text if level > 0 else '',
            level=level,
            metadata={
                'style': style_name,
                'alignment': str(paragraph.alignment) if paragraph.alignment else '',
            }
        )

        return section

    def _process_table(self, table: Table, source: str) -> Section:
        """Process a table element"""
        rows_data = []

        for row in table.rows:
            cells = []
            for cell in row.cells:
                cell_text = cell.text.strip().replace('\n', ' ')
                cells.append(cell_text)
            rows_data.append(' | '.join(cells))

        content = '\n'.join(rows_data)

        return Section(
            content=content,
            title="Table",
            level=0,
            is_table=True,
            metadata={
                'rows': len(table.rows),
                'columns': len(table.columns) if table.rows else 0,
            }
        )

    def _get_heading_level(self, style_name: str) -> int:
        """Extract heading level from style name"""
        style_name = style_name.lower()

        if 'heading' in style_name or 'title' in style_name:
            # Extract number from "Heading 1" or "Title"
            for i in range(1, 10):
                if str(i) in style_name:
                    return i
            return 1

        if 'title' in style_name:
            return 1

        return 0

    def _extract_images(self, docx: DocxDocument, source: str) -> List[DocumentImage]:
        """
        提取文档中的所有图片。

        Args:
            docx: Word文档对象
            source: 源文件路径

        Returns:
            DocumentImage列表
        """
        images = []
        position = 0

        # 遍历所有关系中的图片
        for rel in docx.part.rels.values():
            if rel.target_ref.endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp')):
                try:
                    image_data = rel.target_part.blob

                    # 确定图片格式
                    image_format = rel.target_ref.split('.')[-1].lower()
                    if image_format == 'jpg':
                        image_format = 'jpeg'

                    # 创建DocumentImage
                    doc_image = DocumentImage(
                        image_data=image_data,
                        page_number=0,  # Word不区分页
                        position=position,
                        image_format=image_format,
                    )

                    images.append(doc_image)
                    position += 1

                except Exception as e:
                    print(f"Warning: Failed to extract image: {e}")

        return images

    def _get_preceding_text(self, paragraphs: List[str], position: int, window: int = 3) -> str:
        """
        获取图片前的文字上下文。

        Args:
            paragraphs: 所有段落文字列表
            position: 图片在文档中的位置
            window: 取前几个段落

        Returns:
            前文文字
        """
        if position <= 0 or not paragraphs:
            return ""

        # 简单策略：取位置前的几个段落
        start = max(0, min(position, len(paragraphs)) - window)
        preceding = paragraphs[start:min(position, len(paragraphs))]

        return " ".join(preceding)

    def _get_following_text(self, paragraphs: List[str], position: int, window: int = 3) -> str:
        """
        获取图片后的文字上下文。

        Args:
            paragraphs: 所有段落文字列表
            position: 图片在文档中的位置
            window: 取后几个段落

        Returns:
            后文文字
        """
        if position < 0 or not paragraphs:
            return ""

        # 简单策略：取位置后的几个段落
        start = min(position + 1, len(paragraphs))
        end = min(start + window, len(paragraphs))
        following = paragraphs[start:end]

        return " ".join(following)
