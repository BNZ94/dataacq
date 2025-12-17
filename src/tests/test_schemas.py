"""
Tests for Pydantic schemas.
"""

import pytest
from datetime import datetime

from siteplan.common.schemas import (
    PDFManifestEntry,
    ImageManifestEntry,
    ClassifiedImageEntry,
    CleanImageEntry,
    MongoDocument,
    QAReportStats,
    create_mongo_document,
)


class TestPDFManifestEntry:
    """Tests for PDFManifestEntry schema."""
    
    def test_create_valid_entry(self):
        entry = PDFManifestEntry(
            source_name="test-source",
            start_url="https://example.com/meetings",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/raw_pdfs/test-source/agenda.pdf",
            http_status=200,
            file_bytes=1024,
            sha256="abc123def456",
        )
        
        assert entry.source_name == "test-source"
        assert entry.http_status == 200
        assert entry.sha256 == "abc123def456"
        assert entry.discovered_at is not None
    
    def test_entry_with_error(self):
        entry = PDFManifestEntry(
            source_name="test-source",
            start_url="https://example.com",
            pdf_url="https://example.com/broken.pdf",
            pdf_local_path="",
            http_status=404,
            sha256="",
            error="Not found",
        )
        
        assert entry.error == "Not found"
        assert entry.pdf_local_path == ""


class TestImageManifestEntry:
    """Tests for ImageManifestEntry schema."""
    
    def test_create_valid_entry(self):
        entry = ImageManifestEntry(
            source_name="test-source",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/raw_pdfs/test-source/agenda.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/extracted_images/test-source/agenda/img_p0001_000.png",
            width=800,
            height=600,
        )
        
        assert entry.page_number == 1
        assert entry.width == 800
        assert entry.height == 600


class TestClassifiedImageEntry:
    """Tests for ClassifiedImageEntry schema."""
    
    def test_site_plan_classification(self):
        entry = ClassifiedImageEntry(
            source_name="test-source",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/raw_pdfs/test-source/agenda.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/extracted_images/test-source/agenda/img.png",
            width=800,
            height=600,
            label="site_plan",
            score=0.85,
            positive_score=0.9,
            negative_score=0.05,
            model_id="openai/clip-vit-base-patch32",
            threshold=0.15,
        )
        
        assert entry.label == "site_plan"
        assert entry.score == 0.85
    
    def test_not_site_plan_classification(self):
        entry = ClassifiedImageEntry(
            source_name="test-source",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/raw_pdfs/test-source/agenda.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/extracted_images/test-source/agenda/img.png",
            width=100,
            height=100,
            label="not_site_plan",
            score=-0.5,
            model_id="openai/clip-vit-base-patch32",
            threshold=0.15,
        )
        
        assert entry.label == "not_site_plan"
        assert entry.score < 0


class TestCleanImageEntry:
    """Tests for CleanImageEntry schema."""
    
    def test_create_clean_entry(self):
        entry = CleanImageEntry(
            source_name="test-source",
            clean_image_path="/data/clean_site_plans/test-source/abc123.png",
            sha256="abc123def456",
            phash="f0f0f0f0f0f0f0f0",
            original_raw_image_path="/data/extracted_images/test-source/agenda/img.png",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/raw_pdfs/test-source/agenda.pdf",
            page_number=1,
            classification_score=0.85,
            classification_model="openai/clip-vit-base-patch32",
            original_width=800,
            original_height=600,
            final_width=1024,
            final_height=1024,
        )
        
        assert entry.sha256 == "abc123def456"
        assert entry.final_width == 1024
        assert entry.is_duplicate is False


class TestQAReportStats:
    """Tests for QAReportStats schema."""
    
    def test_default_stats(self):
        stats = QAReportStats(source_name="test-source")
        
        assert stats.pdfs_downloaded == 0
        assert stats.images_extracted == 0
        assert stats.final_count == 0
    
    def test_populated_stats(self):
        stats = QAReportStats(
            source_name="test-source",
            pdfs_downloaded=10,
            images_extracted=100,
            images_classified_site_plan=30,
            images_classified_not_site_plan=70,
            images_cleaned=25,
            duplicates_removed=5,
            final_count=25,
            avg_classification_score=0.42,
        )
        
        assert stats.pdfs_downloaded == 10
        assert stats.images_classified_site_plan == 30
        assert stats.avg_classification_score == 0.42


class TestMongoDocument:
    """Tests for MongoDB document creation."""
    
    def test_create_mongo_document(self):
        clean_entry = CleanImageEntry(
            source_name="test-source",
            clean_image_path="/data/clean/abc123.png",
            sha256="abc123def456",
            phash="f0f0f0f0",
            original_raw_image_path="/data/raw/img.png",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/pdfs/agenda.pdf",
            page_number=1,
            classification_score=0.85,
            classification_model="clip",
            original_width=800,
            original_height=600,
            final_width=1024,
            final_height=1024,
        )
        
        classified_entry = ClassifiedImageEntry(
            source_name="test-source",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/pdfs/agenda.pdf",
            page_number=1,
            image_index=0,
            raw_image_path="/data/raw/img.png",
            width=800,
            height=600,
            label="site_plan",
            score=0.85,
            positive_score=0.9,
            negative_score=0.05,
            model_id="clip",
            threshold=0.15,
        )
        
        pdf_entry = PDFManifestEntry(
            source_name="test-source",
            start_url="https://example.com",
            pdf_url="https://example.com/agenda.pdf",
            pdf_local_path="/data/pdfs/agenda.pdf",
            http_status=200,
            sha256="pdf123",
        )
        
        doc = create_mongo_document(clean_entry, classified_entry, pdf_entry)
        
        assert doc["_id"] == "sha256:abc123def456"
        assert doc["source_name"] == "test-source"
        assert doc["classification"]["label"] == "site_plan"
        assert doc["image"]["width"] == 1024
