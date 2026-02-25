"""Text Cleaner

Cleans and normalizes text content from documents.
"""

import re
from typing import List, Optional
from src.models.entities import Document, Section
from src.models.patterns import SoCPatterns


class TextCleaner:
    """Cleans and normalizes text content"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.patterns = SoCPatterns()

        # Cleaning options
        self.remove_extra_whitespace = self.config.get('remove_extra_whitespace', True)
        self.normalize_line_endings = self.config.get('normalize_line_endings', True)
        self.remove_page_numbers = self.config.get('remove_page_numbers', True)
        self.remove_headers_footers = self.config.get('remove_headers_footers', True)
        self.encoding_fixes = self.config.get('encoding_fixes', True)

    def clean(self, document: Document) -> Document:
        """
        Clean a document's content and sections.

        Args:
            document: Document to clean

        Returns:
            Document with cleaned content
        """
        # Clean full content
        document.content = self._clean_text(document.content)

        # Clean sections
        for section in document.sections:
            section.content = self._clean_text(section.content)

        return document

    def clean_text(self, text: str) -> str:
        """Clean a single text string"""
        return self._clean_text(text)

    def _clean_text(self, text: str) -> str:
        """Apply all cleaning rules to text"""
        if not text:
            return text

        # Apply pattern-based cleaning
        text = self.patterns.clean_text(text)

        # Additional cleaning
        text = self._remove_page_numbers(text)
        text = self._remove_headers_footers(text)
        text = self._normalize_whitespace(text)
        text = self._fix_encoding(text)

        return text.strip()

    def _remove_page_numbers(self, text: str) -> str:
        """Remove page numbers and similar artifacts"""
        if not self.remove_page_numbers:
            return text

        # Common page number patterns
        patterns = [
            r'^\s*第\s*\d+\s*页\s*$',  # 第 1 页
            r'^\s*Page\s*\d+\s*$',  # Page 1
            r'^\s*-?\s*\d+\s*-?\s*$',  # - 1 -
            r'^\s*\d+\s*/\s*\d+\s*$',  # 1/10
        ]

        lines = text.split('\n')
        cleaned = []

        for line in lines:
            is_page_number = False
            for pattern in patterns:
                if re.match(pattern, line.strip()):
                    is_page_number = True
                    break

            if not is_page_number:
                cleaned.append(line)

        return '\n'.join(cleaned)

    def _remove_headers_footers(self, text: str) -> str:
        """Remove common header/footer patterns"""
        if not self.remove_headers_footers:
            return text

        # Patterns that suggest headers/footers
        header_footer_patterns = [
            r'^.*保密.*$',
            r'^.*机密.*$',
            r'^.*Confidential.*$',
            r'^.*内部.*$',
            r'^.*Internal.*$',
            r'^.*草稿.*$',
            r'^.*Draft.*$',
            r'^\s*-{20,}\s*$',
        ]

        lines = text.split('\n')
        cleaned = []

        for line in lines:
            is_header_footer = False
            for pattern in header_footer_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    is_header_footer = True
                    break

            if not is_header_footer:
                cleaned.append(line)

        return '\n'.join(cleaned)

    def _normalize_whitespace(self, text: str) -> str:
        """Normalize whitespace in text"""
        if not self.remove_extra_whitespace:
            return text

        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)
        # Replace multiple tabs with single space
        text = re.sub(r'\t+', ' ', text)
        # Normalize line endings
        if self.normalize_line_endings:
            text = text.replace('\r\n', '\n').replace('\r', '\n')
        # Remove excessive blank lines
        text = re.sub(r'\n\s*\n\s*\n', '\n\n', text)

        return text

    def _fix_encoding(self, text: str) -> str:
        """Fix common encoding issues"""
        if not self.encoding_fixes:
            return text

        # Common encoding fixes are handled in patterns.clean_text()
        return text

    def _remove_noise_lines(self, text: str) -> str:
        """Remove noise lines that don't add value"""
        noise_patterns = [
            r'^\s*[◼▪▫●○■□]\s*$',  # Bullet marks alone
            r'^\s*_+\s*$',  # Underlines
            r'^\s*\.{3,}\s*$',  # Ellipsis
        ]

        lines = text.split('\n')
        cleaned = []

        for line in lines:
            is_noise = False
            for pattern in noise_patterns:
                if re.match(pattern, line.strip()):
                    is_noise = True
                    break

            if not is_noise:
                cleaned.append(line)

        return '\n'.join(cleaned)


def clean_document(document: Document, config: Optional[dict] = None) -> Document:
    """
    Convenience function to clean a document.

    Args:
        document: Document to clean
        config: Optional configuration

    Returns:
        Cleaned document
    """
    cleaner = TextCleaner(config)
    return cleaner.clean(document)


def clean_text(text: str, config: Optional[dict] = None) -> str:
    """
    Convenience function to clean text.

    Args:
        text: Text to clean
        config: Optional configuration

    Returns:
        Cleaned text
    """
    cleaner = TextCleaner(config)
    return cleaner.clean_text(text)
