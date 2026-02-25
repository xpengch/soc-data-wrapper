"""PowerPoint Parser

Parses PowerPoint (.pptx) presentations using python-pptx.
"""

import os
from typing import List, Optional
from pptx import Presentation

from src.models.entities import Document, Section
from src.parsers.base import BaseParser, ParseError


class PPTParser(BaseParser):
    """Parser for PowerPoint (.pptx) presentations"""

    def __init__(self, config: Optional[dict] = None):
        super().__init__(config)
        self.extract_notes = self.config.get('extract_notes', True)

    def can_parse(self, file_path: str) -> bool:
        """Check if file is a .pptx file"""
        return file_path.lower().endswith('.pptx')

    def get_supported_extensions(self) -> List[str]:
        return ['.pptx']

    def parse(self, file_path: str) -> Document:
        """
        Parse PowerPoint presentation into structured Document object.

        Args:
            file_path: Path to .pptx file

        Returns:
            Document object with parsed content
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            prs = Presentation(file_path)
        except Exception as e:
            raise ParseError(f"Failed to open PowerPoint file", file_path, e)

        sections = []
        full_content = []

        # Extract metadata
        metadata = self._extract_metadata(prs)

        # Process slides
        for slide_num, slide in enumerate(prs.slides, start=1):
            section = self._process_slide(slide, slide_num, file_path)
            sections.append(section)
            full_content.append(section.content)

        content = "\n\n---\n\n".join(full_content)

        return Document(
            source=file_path,
            content=content,
            doc_type="pptx",
            sections=sections,
            metadata=metadata
        )

    def _extract_metadata(self, prs: Presentation) -> dict:
        """Extract presentation metadata"""
        metadata = {
            'slides': len(prs.slides),
        }

        # Extract core properties if available
        core_props = prs.core_properties
        if core_props:
            metadata.update({
                'title': core_props.title or '',
                'author': core_props.author or '',
                'created': str(core_props.created) if core_props.created else '',
                'modified': str(core_props.modified) if core_props.modified else '',
            })

        return metadata

    def _process_slide(self, slide, slide_num: int, source: str) -> Section:
        """Process a single slide"""
        parts = []

        # Title
        title = self._extract_slide_title(slide)
        if title:
            parts.append(f"# {title}")

        # Body content
        body = self._extract_slide_body(slide)
        if body:
            parts.append(body)

        # Notes
        if self.extract_notes:
            notes = self._extract_slide_notes(slide)
            if notes:
                parts.append(f"\n[Notes]\n{notes}")

        content = "\n\n".join(parts)

        return Section(
            content=content,
            title=title or f"Slide {slide_num}",
            level=1,
            metadata={
                'slide_number': slide_num,
                'source': source,
            }
        )

    def _extract_slide_title(self, slide) -> str:
        """Extract slide title"""
        # Title is usually the first text box at the top
        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text.strip()
                if text and len(text) < 100:  # Title is usually short
                    return text
        return ""

    def _extract_slide_body(self, slide) -> str:
        """Extract slide body content"""
        body_parts = []

        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text.strip()
                # Skip if this looks like the title (already extracted)
                if text and len(text) >= 100 or '\n' in text:
                    body_parts.append(text)

        return "\n\n".join(body_parts)

    def _extract_slide_notes(self, slide) -> str:
        """Extract slide notes"""
        notes_slide = slide.notes_slide
        if not notes_slide:
            return ""

        notes_parts = []
        for shape in notes_slide.shapes:
            if shape.has_text_frame:
                text = shape.text.strip()
                if text:
                    notes_parts.append(text)

        return "\n\n".join(notes_parts)
