"""Document Parsers Package

Provides parsers for various document formats:
- Word (.docx)
- PowerPoint (.pptx)
- Markdown (.md)
- Plain text (.txt)
- HTML web pages
"""

from typing import List, Optional
import os

from src.parsers.base import BaseParser, ParseError, get_parser_for_file
from src.parsers.word_parser import WordParser
from src.parsers.ppt_parser import PPTParser
from src.parsers.text_parser import TextParser, MarkdownParser
from src.parsers.web_parser import WebParser


class ParserFactory:
    """Factory for creating appropriate parsers based on file type"""

    # Default parsers
    DEFAULT_PARSERS = [
        WordParser,
        PPTParser,
        MarkdownParser,
        TextParser,
        WebParser,
    ]

    def __init__(self, parsers: Optional[List[BaseParser]] = None, config: Optional[dict] = None):
        """
        Initialize parser factory.

        Args:
            parsers: List of parser classes to use. If None, uses default parsers.
            config: Configuration dictionary to pass to parsers.
        """
        self.config = config or {}
        parser_classes = parsers or self.DEFAULT_PARSERS
        self.parsers = [parser_cls(self.config.get(parser_cls.__name__, {}))
                       for parser_cls in parser_classes]

    def get_parser(self, file_path: str) -> Optional[BaseParser]:
        """
        Get appropriate parser for a file.

        Args:
            file_path: Path to file

        Returns:
            Parser that can handle the file, or None
        """
        return get_parser_for_file(file_path, self.parsers)

    def parse(self, file_path: str) -> Optional['Document']:
        """
        Parse a file using appropriate parser.

        Args:
            file_path: Path to file

        Returns:
            Document object, or None if no parser available

        Raises:
            FileNotFoundError: If file doesn't exist
            ParseError: If parsing fails
        """
        parser = self.get_parser(file_path)
        if not parser:
            raise ValueError(f"No parser available for file: {file_path}")

        return parser.parse(file_path)

    def can_parse(self, file_path: str) -> bool:
        """Check if a parser is available for the file"""
        return self.get_parser(file_path) is not None

    def get_supported_extensions(self) -> List[str]:
        """Get list of all supported file extensions"""
        extensions = []
        for parser in self.parsers:
            extensions.extend(parser.get_supported_extensions())
        return list(set(extensions))


# Convenience functions
def parse_document(file_path: str, config: Optional[dict] = None) -> 'Document':
    """
    Parse a document file.

    Args:
        file_path: Path to document file
        config: Configuration dictionary

    Returns:
        Document object
    """
    factory = ParserFactory(config=config)
    return factory.parse(file_path)


def can_parse(file_path: str) -> bool:
    """Check if a parser is available for the file"""
    factory = ParserFactory()
    return factory.can_parse(file_path)


__all__ = [
    'BaseParser',
    'ParseError',
    'ParserFactory',
    'WordParser',
    'PPTParser',
    'TextParser',
    'MarkdownParser',
    'WebParser',
    'parse_document',
    'can_parse',
]
