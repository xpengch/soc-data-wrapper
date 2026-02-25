"""Base Parser Interface

Abstract base class for all document parsers.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
from src.models.entities import Document


class BaseParser(ABC):
    """Abstract base class for document parsers"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}

    @abstractmethod
    def parse(self, file_path: str) -> Document:
        """
        Parse a document file and return structured Document object.

        Args:
            file_path: Path to the document file

        Returns:
            Document object with parsed content and metadata

        Raises:
            FileNotFoundError: If file doesn't exist
            ParseError: If file cannot be parsed
        """
        pass

    @abstractmethod
    def can_parse(self, file_path: str) -> bool:
        """
        Check if this parser can handle the given file.

        Args:
            file_path: Path to check

        Returns:
            True if this parser can parse the file
        """
        pass

    @abstractmethod
    def get_supported_extensions(self) -> List[str]:
        """Return list of file extensions supported by this parser"""
        pass


class ParseError(Exception):
    """Exception raised when parsing fails"""

    def __init__(self, message: str, file_path: str, cause: Optional[Exception] = None):
        self.message = message
        self.file_path = file_path
        self.cause = cause
        super().__init__(f"ParseError in {file_path}: {message}")


def get_parser_for_file(file_path: str, parsers: List[BaseParser]) -> Optional[BaseParser]:
    """
    Get appropriate parser for a file based on extension.

    Args:
        file_path: Path to file
        parsers: List of available parsers

    Returns:
        Parser that can handle the file, or None
    """
    for parser in parsers:
        if parser.can_parse(file_path):
            return parser
    return None
