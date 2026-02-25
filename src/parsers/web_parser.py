"""Web Page Parser

Parses HTML web pages using BeautifulSoup4.
"""

import os
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from src.models.entities import Document, Section
from src.parsers.base import BaseParser, ParseError


class WebParser(BaseParser):
    """Parser for HTML web pages"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self.timeout = self.config.get('timeout', 20)
        self.user_agent = self.config.get('user_agent', 'SoC-Data-Wrapper/1.0')
        self.max_pages = self.config.get('max_pages', 100)

    def can_parse(self, file_path: str) -> bool:
        """Check if URL is a web page"""
        if not file_path.startswith(('http://', 'https://')):
            return False

        parsed = urlparse(file_path)
        return bool(parsed.netloc)

    def get_supported_extensions(self) -> List[str]:
        return []  # URLs don't have extensions

    def parse(self, url: str) -> Document:
        """
        Parse web page into structured Document object.

        Args:
            url: URL of the web page

        Returns:
            Document object with parsed content
        """
        try:
            headers = {'User-Agent': self.user_agent}
            response = requests.get(url, headers=headers, timeout=self.timeout)
            response.raise_for_status()
        except Exception as e:
            raise ParseError(f"Failed to fetch URL", url, e)

        # Parse HTML
        soup = BeautifulSoup(response.content, 'html.parser')

        # Extract metadata
        metadata = self._extract_metadata(soup, response)

        # Extract main content
        content, sections = self._extract_content(soup, url)

        return Document(
            source=url,
            content=content,
            doc_type="html",
            sections=sections,
            metadata=metadata
        )

    def _extract_metadata(self, soup: BeautifulSoup, response) -> dict:
        """Extract page metadata"""
        metadata = {
            'url': response.url,
            'status_code': response.status_code,
            'content_length': len(response.content),
        }

        # Meta tags
        title = soup.find('title')
        if title:
            metadata['title'] = title.get_text().strip()

        description = soup.find('meta', attrs={'name': 'description'})
        if description:
            metadata['description'] = description.get('content', '')

        keywords = soup.find('meta', attrs={'name': 'keywords'})
        if keywords:
            metadata['keywords'] = keywords.get('content', '')

        return metadata

    def _extract_content(self, soup: BeautifulSoup, base_url: str) -> tuple:
        """Extract main content and sections"""
        # Remove script, style, and navigation elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header']):
            element.decompose()

        sections = []
        full_content = []

        # Extract text by heading hierarchy
        current_section = None
        current_content = []

        headings = soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
        headings.append((None, None))  # Sentinel for final section

        for i, (heading, sentinel) in enumerate(zip(headings, headings[1:] + [None])):
            if heading is None:
                break

            # Save previous section
            if current_section:
                section_content = self._clean_text('\n'.join(current_content))
                current_section.content = section_content
                if section_content.strip():
                    sections.append(current_section)
                    full_content.append(section_content)
                current_content = []

            # Start new section
            level = int(heading.name[1])  # h1 -> 1, h2 -> 2, etc.
            title = heading.get_text().strip()
            current_section = Section(
                content="",
                title=title,
                level=level,
                metadata={'source': base_url}
            )

            # Get content until next heading
            next_element = sentinel
            sibling = heading.next_sibling

            while sibling and sibling != next_element:
                if hasattr(sibling, 'name'):
                    if sibling.name in ['p', 'div', 'span', 'li', 'td']:
                        text = sibling.get_text(separator=' ', strip=True)
                        if text:
                            current_content.append(text)
                    elif sibling.name == 'table':
                        table_text = self._extract_table(sibling)
                        if table_text:
                            current_content.append(table_text)
                    elif sibling.name in ['ul', 'ol']:
                        list_text = self._extract_list(sibling)
                        if list_text:
                            current_content.append(list_text)
                sibling = sibling.next_sibling

        # Handle content before first heading
        if not sections and soup.body:
            first_heading = soup.body.find(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
            if first_heading:
                before_heading = []
                sibling = soup.body.contents[0]
                while sibling and sibling != first_heading:
                    if hasattr(sibling, 'get_text'):
                        text = sibling.get_text(separator=' ', strip=True)
                        if text:
                            before_heading.append(text)
                    sibling = sibling.next_sibling

                if before_heading:
                    section = Section(
                        content=self._clean_text('\n'.join(before_heading)),
                        title="Introduction",
                        level=0,
                        metadata={'source': base_url}
                    )
                    sections.insert(0, section)

        # Final section content
        if current_section and current_content:
            section_content = self._clean_text('\n'.join(current_content))
            current_section.content = section_content
            if section_content.strip():
                sections.append(current_section)
                full_content.append(section_content)

        content = '\n\n'.join(full_content)

        return content, sections

    def _extract_table(self, table) -> str:
        """Extract table content"""
        rows = []
        for row in table.find_all('tr'):
            cells = []
            for cell in row.find_all(['th', 'td']):
                cell_text = cell.get_text(separator=' ', strip=True)
                cells.append(cell_text)
            rows.append(' | '.join(cells))
        return '\n'.join(rows)

    def _extract_list(self, list_elem) -> str:
        """Extract list content"""
        items = []
        for item in list_elem.find_all('li'):
            text = item.get_text(separator=' ', strip=True)
            if text:
                items.append(f"- {text}")
        return '\n'.join(items)

    def _clean_text(self, text: str) -> str:
        """Clean extracted text"""
        # Remove multiple spaces
        text = re.sub(r'\s+', ' ', text)
        # Remove special characters
        text = re.sub(r'[\xa0\u200b\u200c\u200d]', '', text)
        return text.strip()
