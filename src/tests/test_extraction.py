"""
Tests for extraction module.
"""

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
from datetime import datetime


class TestPDFTextMeta:
    """Tests for PDF text and metadata extraction."""
    
    def test_extract_date_from_filename_yyyymmdd(self):
        from siteplan.extraction.pdf_text_meta import _extract_date_from_filename
        
        result = _extract_date_from_filename("agenda_2024-03-15.pdf")
        
        assert result is not None
        assert result.year == 2024
        assert result.month == 3
        assert result.day == 15
    
    def test_extract_date_from_filename_mmddyyyy(self):
        from siteplan.extraction.pdf_text_meta import _extract_date_from_filename
        
        result = _extract_date_from_filename("meeting_03-15-2024.pdf")
        
        assert result is not None
        assert result.year == 2024
        assert result.month == 3
        assert result.day == 15
    
    def test_extract_date_from_filename_no_date(self):
        from siteplan.extraction.pdf_text_meta import _extract_date_from_filename
        
        result = _extract_date_from_filename("agenda.pdf")
        
        assert result is None
    
    def test_parse_date_string_full_month(self):
        from siteplan.extraction.pdf_text_meta import _parse_date_string
        
        result = _parse_date_string("March 15, 2024")
        
        assert result is not None
        assert result.year == 2024
        assert result.month == 3
        assert result.day == 15
    
    def test_parse_date_string_iso(self):
        from siteplan.extraction.pdf_text_meta import _parse_date_string
        
        result = _parse_date_string("2024-03-15")
        
        assert result is not None
        assert result.year == 2024
    
    def test_parse_pdf_date(self):
        from siteplan.extraction.pdf_text_meta import _parse_pdf_date
        
        result = _parse_pdf_date("D:20240315143022")
        
        assert result is not None
        assert result.year == 2024
        assert result.month == 3
        assert result.day == 15


class TestImageExtraction:
    """Tests for image extraction (mocked)."""
    
    @patch('siteplan.extraction.pdf_images.fitz')
    def test_count_images_in_pdf(self, mock_fitz):
        from siteplan.extraction.pdf_images import count_images_in_pdf
        
        # Setup mock
        mock_doc = MagicMock()
        mock_page1 = MagicMock()
        mock_page1.get_images.return_value = [(1,), (2,), (3,)]
        mock_page2 = MagicMock()
        mock_page2.get_images.return_value = [(4,), (5,)]
        
        mock_doc.__iter__ = lambda self: iter([mock_page1, mock_page2])
        mock_fitz.open.return_value = mock_doc
        
        # Create a fake path
        with patch('pathlib.Path.exists', return_value=True):
            count = count_images_in_pdf("/fake/path.pdf")
        
        assert count == 5


class TestImageManifestEntry:
    """Tests for image manifest entry creation."""
    
    def test_manifest_entry_creation(self):
        from siteplan.common.schemas import ImageManifestEntry
        
        entry = ImageManifestEntry(
            source_name="test-source",
            pdf_url="https://example.com/test.pdf",
            pdf_local_path="/data/test.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/images/img.png",
            width=800,
            height=600,
        )
        
        assert entry.source_name == "test-source"
        assert entry.page_number == 1
        assert entry.width == 800
        assert entry.extracted_at is not None


class TestValidation:
    """Tests for image validation."""
    
    @patch('PIL.Image.open')
    def test_validate_image_valid(self, mock_open):
        from siteplan.cleaning.validate import validate_image
        
        # Setup mock image
        mock_img = MagicMock()
        mock_img.width = 800
        mock_img.height = 600
        mock_img.format = "PNG"
        mock_img.mode = "RGB"
        mock_open.return_value = mock_img
        
        with patch('pathlib.Path.exists', return_value=True):
            with patch('pathlib.Path.stat') as mock_stat:
                mock_stat.return_value.st_size = 1024
                result = validate_image("/fake/image.png")
        
        assert result["readable"] is True
        assert result["corrupt"] is False
        assert result["width"] == 800
    
    def test_validate_image_not_found(self):
        from siteplan.cleaning.validate import validate_image
        
        result = validate_image("/nonexistent/path.png")
        
        assert result["exists"] is False
        assert result["corrupt"] is True
        assert "not found" in result["error"].lower()
