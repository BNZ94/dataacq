"""Tests for Pydantic schemas."""

from datetime import datetime

import pytest

from siteplan.common.schemas import (
    PDFManifestEntry,
    ImageManifestEntry,
    ClassifiedImageEntry,
    CleanImageEntry,
    MongoDocument,
    QAReport,
    QAReportStats,
    create_mongo_document,
)


class TestPDFManifestEntry:
    """Tests for PDFManifestEntry schema."""
    
    def test_create_valid_entry(self):
        """Test creating a valid PDF manifest entry."""
        entry = PDFManifestEntry(
            source_name="test-county",
            start_url="https://example.com/meetings",
            pdf_url="https://example.com/doc.pdf",
            pdf_local_path="/data/raw_pdfs/test-county/doc.pdf",
            http_status=200,
            sha256="abc123",
        )
        assert entry.source_name == "test-county"
        assert entry.http_status == 200
        assert entry.error is None
    
    def test_entry_with_error(self):
        """Test creating an entry with an error."""
        entry = PDFManifestEntry(
            source_name="test-county",
            start_url="https://example.com/meetings",
            pdf_url="https://example.com/doc.pdf",
            pdf_local_path="/data/raw_pdfs/test-county/doc.pdf",
            http_status=404,
            sha256="",
            error="Not found",
        )
        assert entry.error == "Not found"
        assert entry.http_status == 404


class TestImageManifestEntry:
    """Tests for ImageManifestEntry schema."""
    
    def test_create_valid_entry(self):
        """Test creating a valid image manifest entry."""
        entry = ImageManifestEntry(
            source_name="test-county",
            pdf_url="https://example.com/doc.pdf",
            pdf_local_path="/data/raw_pdfs/test-county/doc.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/extracted_images/test-county/doc_p001_i000.png",
            width=800,
            height=600,
        )
        assert entry.page_number == 1
        assert entry.image_index == 0
        assert entry.error is None


class TestClassifiedImageEntry:
    """Tests for ClassifiedImageEntry schema."""
    
    def test_create_site_plan_entry(self):
        """Test creating a site plan classification entry."""
        entry = ClassifiedImageEntry(
            source_name="test-county",
            pdf_url="https://example.com/doc.pdf",
            pdf_local_path="/data/raw_pdfs/test-county/doc.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/extracted_images/test-county/doc_p001_i000.png",
            width=800,
            height=600,
            label="site_plan",
            score=0.85,
            positive_score=0.90,
            negative_score=0.20,
            model_id="openai/clip-vit-base-patch32",
            threshold=0.3,
        )
        assert entry.label == "site_plan"
        assert entry.score == 0.85


class TestQAReport:
    """Tests for QA report schemas."""
    
    def test_create_empty_report(self):
        """Test creating an empty QA report."""
        report = QAReport()
        assert len(report.sources) == 0
        assert report.totals is None
    
    def test_create_report_with_stats(self):
        """Test creating a report with statistics."""
        stats = QAReportStats(
            source_name="test-county",
            pdfs_downloaded=10,
            images_extracted=100,
            final_count=50,
        )
        report = QAReport(sources=[stats], totals=stats)
        assert len(report.sources) == 1
        assert report.totals.final_count == 50
