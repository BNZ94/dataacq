"""
Extract text metadata from PDFs, including meeting dates.
"""
from __future__ import annotations
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from ..common.logging import get_logger

logger = get_logger(__name__)

# Common date patterns in meeting agendas
DATE_PATTERNS = [
    # Full dates
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}",
    r"\d{1,2}/\d{1,2}/\d{4}",
    r"\d{4}-\d{2}-\d{2}",
    r"\d{1,2}-\d{1,2}-\d{4}",
    # Month abbreviations
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[.\s]+\d{1,2},?\s+\d{4}",
]

# Patterns that suggest a meeting date context
MEETING_CONTEXT_PATTERNS = [
    r"meeting\s+date",
    r"agenda\s+for",
    r"meeting\s+of",
    r"regular\s+meeting",
    r"special\s+meeting",
    r"planning\s+commission",
]


def extract_pdf_metadata(pdf_path: Path | str) -> dict[str, Any]:
    """
    Extract metadata from a PDF file.
    
    Args:
        pdf_path: Path to PDF file
        
    Returns:
        Dictionary containing metadata
    """
    pdf_path = Path(pdf_path)
    metadata = {
        "filename": pdf_path.name,
        "pages": 0,
        "title": None,
        "author": None,
        "creation_date": None,
        "modification_date": None,
        "producer": None,
    }
    
    if not pdf_path.exists():
        return metadata
    
    try:
        doc = fitz.open(pdf_path)
        metadata["pages"] = len(doc)
        
        doc_meta = doc.metadata or {}
        
        metadata["title"] = doc_meta.get("title")
        metadata["author"] = doc_meta.get("author")
        metadata["producer"] = doc_meta.get("producer")
        
        # Parse dates
        if doc_meta.get("creationDate"):
            metadata["creation_date"] = _parse_pdf_date(doc_meta["creationDate"])
        if doc_meta.get("modDate"):
            metadata["modification_date"] = _parse_pdf_date(doc_meta["modDate"])
        
        doc.close()
        
    except Exception as e:
        logger.error(f"Failed to extract metadata from {pdf_path}: {e}")
    
    return metadata


def extract_meeting_date(pdf_path: Path | str) -> datetime | None:
    """
    Try to extract a meeting date from a PDF.
    
    Looks at:
    1. Filename patterns
    2. PDF metadata
    3. First page text
    
    Args:
        pdf_path: Path to PDF file
        
    Returns:
        Extracted datetime or None if not found
    """
    pdf_path = Path(pdf_path)
    
    # Try filename first
    date = _extract_date_from_filename(pdf_path.name)
    if date:
        return date
    
    # Try PDF metadata
    metadata = extract_pdf_metadata(pdf_path)
    if metadata.get("creation_date"):
        return metadata["creation_date"]
    
    # Try first page text
    try:
        doc = fitz.open(pdf_path)
        if len(doc) > 0:
            first_page = doc[0]
            text = first_page.get_text()[:5000]  # First 5000 chars
            
            date = _extract_date_from_text(text)
            if date:
                doc.close()
                return date
        
        doc.close()
        
    except Exception as e:
        logger.debug(f"Failed to extract date from PDF text: {e}")
    
    return None


def _extract_date_from_filename(filename: str) -> datetime | None:
    """Extract date from filename."""
    # Common patterns in filenames
    patterns = [
        # YYYY-MM-DD or YYYYMMDD
        (r"(\d{4})[-_]?(\d{2})[-_]?(\d{2})", "%Y%m%d"),
        # MM-DD-YYYY or MMDDYYYY
        (r"(\d{2})[-_]?(\d{2})[-_]?(\d{4})", "%m%d%Y"),
    ]
    
    for pattern, _ in patterns:
        match = re.search(pattern, filename)
        if match:
            groups = match.groups()
            try:
                if len(groups[0]) == 4:  # Year first
                    return datetime(int(groups[0]), int(groups[1]), int(groups[2]))
                else:  # Month first
                    return datetime(int(groups[2]), int(groups[0]), int(groups[1]))
            except ValueError:
                continue
    
    return None


def _extract_date_from_text(text: str) -> datetime | None:
    """Extract date from text content."""
    text_lower = text.lower()
    
    # Check if this looks like meeting content
    has_context = any(
        re.search(pattern, text_lower) for pattern in MEETING_CONTEXT_PATTERNS
    )
    
    if not has_context:
        return None
    
    # Try each date pattern
    for pattern in DATE_PATTERNS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        
        for match in matches:
            date = _parse_date_string(match)
            if date:
                return date
    
    return None


def _parse_date_string(date_str: str) -> datetime | None:
    """Parse a date string into datetime."""
    formats = [
        "%B %d, %Y",
        "%B %d %Y",
        "%b. %d, %Y",
        "%b %d, %Y",
        "%b. %d %Y",
        "%b %d %Y",
        "%m/%d/%Y",
        "%Y-%m-%d",
        "%m-%d-%Y",
    ]
    
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    
    return None


def _parse_pdf_date(pdf_date: str) -> datetime | None:
    """Parse PDF date format (D:YYYYMMDDHHmmSS)."""
    if not pdf_date:
        return None
    
    # Remove 'D:' prefix if present
    if pdf_date.startswith("D:"):
        pdf_date = pdf_date[2:]
    
    # Handle timezone suffix
    pdf_date = re.sub(r"[+-]\d{2}'\d{2}'?$", "", pdf_date)
    pdf_date = pdf_date.replace("Z", "")
    
    try:
        # Try full format
        if len(pdf_date) >= 14:
            return datetime.strptime(pdf_date[:14], "%Y%m%d%H%M%S")
        elif len(pdf_date) >= 8:
            return datetime.strptime(pdf_date[:8], "%Y%m%d")
    except ValueError:
        pass
    
    return None


def extract_text_from_pdf(pdf_path: Path | str, max_pages: int = 5) -> str:
    """
    Extract text content from first N pages of a PDF.
    
    Args:
        pdf_path: Path to PDF file
        max_pages: Maximum pages to extract
        
    Returns:
        Extracted text content
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        return ""
    
    try:
        doc = fitz.open(pdf_path)
        text_parts = []
        
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            text_parts.append(page.get_text())
        
        doc.close()
        return "\n".join(text_parts)
        
    except Exception as e:
        logger.error(f"Failed to extract text from {pdf_path}: {e}")
        return ""
