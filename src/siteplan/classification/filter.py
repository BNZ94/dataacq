"""
Filter and classify images using CLIP.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from ..common.config import get_data_path, load_pipeline_config
from ..common.io import append_jsonl, ensure_dir, load_jsonl, write_jsonl
from ..common.logging import get_logger, log_progress
from ..common.schemas import ClassifiedImageEntry
from .model_clip import get_classifier
from .prompts import get_classification_threshold

logger = get_logger(__name__)


def classify_images_for_source(
    source_name: str,
    pipeline_config: dict[str, Any] | None = None,
    device: str | None = None,
) -> Generator[ClassifiedImageEntry, None, None]:
    """
    Classify all extracted images for a source.
    
    Args:
        source_name: Source identifier
        pipeline_config: Pipeline configuration
        device: Device to use for classification
        
    Yields:
        ClassifiedImageEntry for each classified image
    """
    pipeline_config = pipeline_config or load_pipeline_config()
    cls_config = pipeline_config.get("classification", {})
    
    threshold = cls_config.get("threshold", 0.15)
    batch_size = cls_config.get("batch_size", 16)
    model_name = cls_config.get("model_name", "openai/clip-vit-base-patch32")
    
    # Input: extracted images for this source
    images_dir = get_data_path("extracted_images") / source_name
    manifest_path = images_dir / "manifest.jsonl"
    
    if not manifest_path.exists():
        logger.warning(f"No image manifest found for {source_name}")
        return
    
    # Output manifest
    output_path = images_dir / "classified.jsonl"
    
    # Load existing classifications
    existing_paths: set[str] = set()
    if output_path.exists():
        for entry in load_jsonl(output_path):
            existing_paths.add(entry.get("raw_image_path", ""))
    
    # Load image manifest
    image_entries = list(load_jsonl(manifest_path))
    
    # Filter out already classified and errored entries
    to_classify = [
        e for e in image_entries
        if e.get("raw_image_path") 
        and e.get("raw_image_path") not in existing_paths
        and not e.get("error")
        and Path(e.get("raw_image_path", "")).exists()
    ]
    
    if not to_classify:
        logger.info(f"No new images to classify for {source_name}")
        return
    
    logger.info(f"Classifying {len(to_classify)} images for {source_name}")
    
    # Get classifier
    classifier = get_classifier(model_name=model_name, device=device)
    
    # Process in batches
    for i in range(0, len(to_classify), batch_size):
        batch = to_classify[i:i + batch_size]
        batch_paths = [Path(e["raw_image_path"]) for e in batch]
        
        # Classify batch
        results = classifier.classify_images_batch(batch_paths, batch_size=batch_size)
        
        # Create entries
        for entry, result in zip(batch, results):
            score = result["score"]
            
            # Apply threshold
            label = "site_plan" if score >= threshold else "not_site_plan"
            
            classified = ClassifiedImageEntry(
                source_name=source_name,
                pdf_url=entry.get("pdf_url", ""),
                pdf_local_path=entry.get("pdf_local_path", ""),
                page_number=entry.get("page_number", 0),
                image_index=entry.get("image_index", 0),
                raw_image_path=entry.get("raw_image_path", ""),
                width=entry.get("width", 0),
                height=entry.get("height", 0),
                extracted_at=datetime.fromisoformat(entry["extracted_at"]) 
                    if isinstance(entry.get("extracted_at"), str) 
                    else entry.get("extracted_at", datetime.utcnow()),
                label=label,
                score=score,
                positive_score=result.get("positive_score", 0.0),
                negative_score=result.get("negative_score", 0.0),
                model_id=model_name,
                threshold=threshold,
            )
            
            # Append to manifest
            append_jsonl(output_path, classified.model_dump())
            
            yield classified
        
        log_progress(logger, min(i + batch_size, len(to_classify)), len(to_classify))


def filter_site_plans(
    source_name: str,
    threshold: float | None = None,
) -> list[ClassifiedImageEntry]:
    """
    Get only site plan images for a source.
    
    Args:
        source_name: Source identifier
        threshold: Optional override for classification threshold
        
    Returns:
        List of ClassifiedImageEntry for site plans only
    """
    threshold = threshold or get_classification_threshold()
    
    images_dir = get_data_path("extracted_images") / source_name
    classified_path = images_dir / "classified.jsonl"
    
    if not classified_path.exists():
        logger.warning(f"No classification manifest found for {source_name}")
        return []
    
    site_plans = []
    
    for entry in load_jsonl(classified_path):
        # Check label or re-apply threshold
        if entry.get("label") == "site_plan" or entry.get("score", 0) >= threshold:
            site_plans.append(ClassifiedImageEntry(**entry))
    
    return site_plans


def get_classification_stats(source_name: str) -> dict[str, Any]:
    """
    Get classification statistics for a source.
    
    Args:
        source_name: Source identifier
        
    Returns:
        Dictionary with classification statistics
    """
    images_dir = get_data_path("extracted_images") / source_name
    classified_path = images_dir / "classified.jsonl"
    
    stats = {
        "total": 0,
        "site_plan": 0,
        "not_site_plan": 0,
        "avg_score": 0.0,
        "min_score": 0.0,
        "max_score": 0.0,
    }
    
    if not classified_path.exists():
        return stats
    
    scores = []
    
    for entry in load_jsonl(classified_path):
        stats["total"] += 1
        
        if entry.get("label") == "site_plan":
            stats["site_plan"] += 1
        else:
            stats["not_site_plan"] += 1
        
        if "score" in entry:
            scores.append(entry["score"])
    
    if scores:
        stats["avg_score"] = sum(scores) / len(scores)
        stats["min_score"] = min(scores)
        stats["max_score"] = max(scores)
    
    return stats
