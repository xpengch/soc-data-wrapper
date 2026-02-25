"""Text and Markdown Parser

Parses plain text (.txt) and Markdown (.md) documents.
"""

import os
import re
from typing import List, Optional

from src.models.entities import Document, Section
from src.parsers.base import BaseParser, ParseError


class TextParser(BaseParser):
    """Parser for plain text documents"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)

    def can_parse(self, file_path: str) -> bool:
        """Check if file is a .txt file"""
        return file_path.lower().endswith('.txt')

    def get_supported_extensions(self) -> List[str]:
        return ['.txt']

    def parse(self, file_path: str) -> Document:
        """Parse plain text document"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            # Try alternative encodings
            try:
                with open(file_path, 'r', encoding='gbk') as f:
                    content = f.read()
            except Exception as e:
                raise ParseError("Failed to decode file", file_path, e)
        except Exception as e:
            raise ParseError("Failed to read file", file_path, e)

        # Create a single section
        section = Section(
            content=content,
            title="",
            level=0,
            metadata={'file_type': 'text'}
        )

        return Document(
            source=file_path,
            content=content,
            doc_type="txt",
            sections=[section],
            metadata={'file_type': 'text'}
        )


class MarkdownParser(BaseParser):
    """Parser for Markdown (.md) documents"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)

    def can_parse(self, file_path: str) -> bool:
        """Check if file is a .md file"""
        return file_path.lower().endswith('.md')

    def get_supported_extensions(self) -> List[str]:
        return ['.md']

    def parse(self, file_path: str) -> Document:
        """Parse Markdown document with structure"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            try:
                with open(file_path, 'r', encoding='gbk') as f:
                    content = f.read()
            except Exception as e:
                raise ParseError("Failed to decode file", file_path, e)
        except Exception as e:
            raise ParseError("Failed to read file", file_path, e)

        sections = self._parse_markdown_sections(content, file_path)

        return Document(
            source=file_path,
            content=content,
            doc_type="md",
            sections=sections,
            metadata={'file_type': 'markdown'}
        )

    def _parse_markdown_sections(self, content: str, source: str) -> List[Section]:
        """Parse Markdown into sections based on headings"""
        sections = []
        lines = content.split('\n')

        current_section = None
        current_content = []

        heading_pattern = re.compile(r'^(#{1,6})\s+(.+)$')

        for line in lines:
            heading_match = heading_pattern.match(line)

            if heading_match:
                # Save previous section
                if current_section:
                    current_section.content = '\n'.join(current_content).strip()
                    sections.append(current_section)

                # Start new section
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                current_section = Section(
                    content="",
                    title=title,
                    level=level,
                    metadata={'source': source}
                )
                current_content = []
            else:
                current_content.append(line)

        # Don't forget the last section
        if current_section:
            current_section.content = '\n'.join(current_content).strip()
            sections.append(current_section)
        elif current_content:
            # No headings, create a single section
            sections.append(Section(
                content='\n'.join(current_content).strip(),
                title="",
                level=0,
                metadata={'source': source}
            ))

        # Detect tables and code blocks
        self._detect_special_blocks(sections)

        return sections

    def _detect_special_blocks(self, sections: List[Section]):
        """Detect tables and code blocks within sections"""
        code_pattern = re.compile(r'```[\s\S]*?```')
        table_pattern = re.compile(r'^\|.*\|$')

        for section in sections:
            if code_pattern.search(section.content):
                section.is_code_block = True

            # Check for table-like content
            lines = section.content.split('\n')
            table_lines = [line for line in lines if table_pattern.match(line)]
            if len(table_lines) >= 3:  # At least header, separator, and one row
                section.is_table = True
