"""
Pydantic schemas for manifests and MongoDB documents.
"""
from __future__ import annotations
from datetime import datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class PDFManifestEntry(BaseModel):
    """Schema for PDF download manifest entries."""
    
    source_name: str = Field(..., description="Source/county identifier")
    start_url: str = Field(..., description="URL where PDF was discovered")
    pdf_url: str = Field(..., description="Direct URL to PDF file")
    pdf_local_path: str = Field(..., description="Local filesystem path")
    discovered_at: datetime = Field(default_factory=datetime.utcnow)
    http_status: int = Field(..., description="HTTP status code from download")
    file_bytes: int = Field(0, description="File size in bytes")
    sha256: str = Field(..., description="SHA256 hash of file content")
    error: Optional[str] = Field(None, description="Error message if download failed")


class ImageManifestEntry(BaseModel):
    """Schema for extracted image manifest entries."""
    
    source_name: str = Field(..., description="Source/county identifier")
    pdf_url: str = Field(..., description="URL of source PDF")
    pdf_local_path: str = Field(..., description="Local path to source PDF")
    page_number: int = Field(..., description="1-based page number in PDF")
    image_index: int = Field(..., description="0-based image index on page")
    raw_image_path: str = Field(..., description="Path to extracted image")
    width: int = Field(..., description="Image width in pixels")
    height: int = Field(..., description="Image height in pixels")
    extracted_at: datetime = Field(default_factory=datetime.utcnow)
    error: Optional[str] = Field(None, description="Error message if extraction failed")


class ClassifiedImageEntry(ImageManifestEntry):
    """Schema for classified image manifest entries."""
    
    label: Literal["site_plan", "not_site_plan"] = Field(
        ..., description="Classification label"
    )
    score: float = Field(..., description="Classification confidence score")
    positive_score: float = Field(0.0, description="Max similarity to positive prompts")
    negative_score: float = Field(0.0, description="Max similarity to negative prompts")
    model_id: str = Field(..., description="Model identifier used")
    threshold: float = Field(..., description="Classification threshold used")
    classified_at: datetime = Field(default_factory=datetime.utcnow)


class CleanImageEntry(BaseModel):
    """Schema for cleaned/normalized image manifest entries."""
    
    source_name: str = Field(..., description="Source/county identifier")
    clean_image_path: str = Field(..., description="Path to cleaned image")
    sha256: str = Field(..., description="SHA256 hash of cleaned image")
    phash: str = Field(..., description="Perceptual hash for deduplication")
    original_raw_image_path: str = Field(..., description="Path to original raw image")
    
    # PDF reference
    pdf_url: str = Field(..., description="URL of source PDF")
    pdf_local_path: str = Field(..., description="Local path to source PDF")
    page_number: int = Field(..., description="Page number in PDF")
    
    # Classification info
    classification_score: float = Field(..., description="Classification score")
    classification_model: str = Field(..., description="Model used for classification")
    
    # Image dimensions
    original_width: int = Field(..., description="Original image width")
    original_height: int = Field(..., description="Original image height")
    final_width: int = Field(..., description="Final image width after processing")
    final_height: int = Field(..., description="Final image height after processing")
    
    # Processing info
    is_duplicate: bool = Field(False, description="Whether this is a duplicate")
    duplicate_of: Optional[str] = Field(None, description="SHA256 of original if duplicate")
    processed_at: datetime = Field(default_factory=datetime.utcnow)


class MongoSourceInfo(BaseModel):
    """Source information subdocument for MongoDB."""
    
    pdf_url: str
    pdf_local_path: str
    page_number: int


class MongoImageInfo(BaseModel):
    """Image information subdocument for MongoDB."""
    
    raw_path: str
    clean_path: str
    width: int
    height: int
    format: str = "png"
    phash: str


class MongoClassificationInfo(BaseModel):
    """Classification information subdocument for MongoDB."""
    
    label: str
    score: float
    positive_score: float
    negative_score: float
    model: str
    threshold: float


class MongoTimestamps(BaseModel):
    """Timestamps subdocument for MongoDB."""
    
    crawled_at: datetime
    extracted_at: datetime
    classified_at: datetime
    processed_at: datetime


class MongoDocument(BaseModel):
    """Schema for MongoDB document."""
    
    id: str = Field(..., alias="_id", description="Document ID: sha256:<hash>")
    source_name: str = Field(..., description="Source/county identifier")
    source: MongoSourceInfo = Field(..., description="PDF source information")
    image: MongoImageInfo = Field(..., description="Image information")
    classification: MongoClassificationInfo = Field(
        ..., description="Classification information"
    )
    timestamps: MongoTimestamps = Field(..., description="Processing timestamps")
    
    model_config = ConfigDict(populate_by_name=True)


class QAReportStats(BaseModel):
    """Statistics for QA report."""
    
    source_name: str
    pdfs_downloaded: int = 0
    pdfs_failed: int = 0
    images_extracted: int = 0
    images_classified_site_plan: int = 0
    images_classified_not_site_plan: int = 0
    images_cleaned: int = 0
    duplicates_removed: int = 0
    corrupt_skipped: int = 0
    final_count: int = 0
    
    # Score statistics
    avg_classification_score: float = 0.0
    min_classification_score: float = 0.0
    max_classification_score: float = 0.0


class QAReport(BaseModel):
    """Full QA report schema."""
    
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    sources: List[QAReportStats] = Field(default_factory=list)
    totals: Optional[QAReportStats] = None
    sample_images: List[str] = Field(default_factory=list)


def create_mongo_document(
    clean_entry: CleanImageEntry,
    classified_entry: ClassifiedImageEntry,
    pdf_entry: PDFManifestEntry,
) -> dict[str, Any]:
    """
    Create a MongoDB document from pipeline entries.
    
    Args:
        clean_entry: Cleaned image entry
        classified_entry: Classification entry
        pdf_entry: PDF manifest entry
        
    Returns:
        Dictionary suitable for MongoDB insertion
    """
    doc = MongoDocument(
        _id=f"sha256:{clean_entry.sha256}",
        source_name=clean_entry.source_name,
        source=MongoSourceInfo(
            pdf_url=clean_entry.pdf_url,
            pdf_local_path=clean_entry.pdf_local_path,
            page_number=clean_entry.page_number,
        ),
        image=MongoImageInfo(
            raw_path=clean_entry.original_raw_image_path,
            clean_path=clean_entry.clean_image_path,
            width=clean_entry.final_width,
            height=clean_entry.final_height,
            format="png",
            phash=clean_entry.phash,
        ),
        classification=MongoClassificationInfo(
            label=classified_entry.label,
            score=classified_entry.score,
            positive_score=classified_entry.positive_score,
            negative_score=classified_entry.negative_score,
            model=classified_entry.model_id,
            threshold=classified_entry.threshold,
        ),
        timestamps=MongoTimestamps(
            crawled_at=pdf_entry.discovered_at,
            extracted_at=classified_entry.extracted_at,
            classified_at=classified_entry.classified_at,
            processed_at=clean_entry.processed_at,
        ),
    )
    
    return doc.model_dump(by_alias=True)
