"""Tests for PDF extraction module."""

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from siteplan.extraction.pdf_images import (
    extract_images_from_pdf,
    count_images_in_pdf,
)


class TestExtractImages:
    """Tests for image extraction functions."""
    
    def test_extract_from_nonexistent_pdf(self, tmp_path: Path):
        """Test extraction from non-existent PDF returns empty."""
        fake_pdf = tmp_path / "nonexistent.pdf"
        result = list(extract_images_from_pdf(
            fake_pdf,
            tmp_path / "output",
            "test-source",
        ))
        assert len(result) == 0
    
    @patch("siteplan.extraction.pdf_images.fitz")
    def test_extract_catches_errors(self, mock_fitz, tmp_path: Path):
        """Test that extraction catches and handles errors gracefully."""
        mock_fitz.open.side_effect = Exception("PDF error")
        
        pdf_path = tmp_path / "test.pdf"
        pdf_path.touch()
        
        result = list(extract_images_from_pdf(
            pdf_path,
            tmp_path / "output",
            "test-source",
        ))
        
        # Should return empty on error
        assert len(result) == 0


class TestCountImages:
    """Tests for counting images in PDFs."""
    
    def test_count_nonexistent_pdf(self, tmp_path: Path):
        """Test counting images in non-existent PDF returns 0."""
        fake_pdf = tmp_path / "nonexistent.pdf"
        count = count_images_in_pdf(fake_pdf)
        assert count == 0
