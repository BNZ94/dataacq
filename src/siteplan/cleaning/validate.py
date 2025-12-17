"""
Image validation: detect corrupt or unusable images.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from PIL import Image

from ..common.config import get_data_path, load_pipeline_config
from ..common.io import compute_sha256, append_jsonl, ensure_dir, load_jsonl
from ..common.logging import get_logger, log_progress
from ..common.schemas import CleanImageEntry
from .normalize import normalize_image
from .dedupe import compute_phash, dedupe_images

logger = get_logger(__name__)


def validate_image(image_path: Path | str) -> dict[str, Any]:
    """
    Validate an image file.
    
    Args:
        image_path: Path to image file
        
    Returns:
        Dictionary with validation results
    """
    image_path = Path(image_path)
    
    result = {
        "path": str(image_path),
        "exists": False,
        "readable": False,
        "corrupt": True,
        "width": 0,
        "height": 0,
        "format": None,
        "mode": None,
        "file_size": 0,
        "error": None,
    }
    
    if not image_path.exists():
        result["error"] = "File not found"
        return result
    
    result["exists"] = True
    result["file_size"] = image_path.stat().st_size
    
    try:
        img = Image.open(image_path)
        result["readable"] = True
        
        # Try to load the image data (some corrupt images fail here)
        img.load()
        
        result["corrupt"] = False
        result["width"] = img.width
        result["height"] = img.height
        result["format"] = img.format
        result["mode"] = img.mode
        
    except Exception as e:
        result["error"] = str(e)
    
    return result


def is_corrupt(image_path: Path | str) -> bool:
    """
    Check if an image file is corrupt.
    
    Args:
        image_path: Path to image file
        
    Returns:
        True if corrupt or unreadable
    """
    result = validate_image(image_path)
    return result["corrupt"]


def is_too_small(
    image_path: Path | str,
    min_size: int = 64,
) -> bool:
    """
    Check if an image is too small.
    
    Args:
        image_path: Path to image file
        min_size: Minimum dimension in pixels
        
    Returns:
        True if image is too small
    """
    result = validate_image(image_path)
    
    if result["corrupt"]:
        return True
    
    return result["width"] < min_size or result["height"] < min_size


def has_bad_aspect_ratio(
    image_path: Path | str,
    max_ratio: float = 5.0,
) -> bool:
    """
    Check if an image has an extreme aspect ratio.
    
    Args:
        image_path: Path to image file
        max_ratio: Maximum acceptable aspect ratio
        
    Returns:
        True if aspect ratio is too extreme
    """
    result = validate_image(image_path)
    
    if result["corrupt"] or result["width"] == 0 or result["height"] == 0:
        return True
    
    ratio = max(result["width"], result["height"]) / min(result["width"], result["height"])
    return ratio > max_ratio


def validate_images_for_source(
    source_name: str,
    pipeline_config: dict[str, Any] | None = None,
) -> Generator[CleanImageEntry, None, None]:
    """
    Validate, normalize, and deduplicate images for a source.
    
    This is the main cleaning pipeline that:
    1. Validates images (skips corrupt)
    2. Normalizes images (resize + format)
    3. Computes hashes
    4. Deduplicates
    5. Saves clean images and manifest
    
    Args:
        source_name: Source identifier
        pipeline_config: Pipeline configuration
        
    Yields:
        CleanImageEntry for each successfully cleaned image
    """
    pipeline_config = pipeline_config or load_pipeline_config()
    clean_config = pipeline_config.get("cleaning", {})
    
    target_size = clean_config.get("target_size", 1024)
    output_format = clean_config.get("output_format", "png")
    padding_color = tuple(clean_config.get("padding_color", [255, 255, 255]))
    min_final_size = clean_config.get("min_final_size", 64)
    max_aspect_ratio = clean_config.get("max_aspect_ratio", 5.0)
    dedupe_dist = clean_config.get("dedupe_phash_dist", 8)
    
    # Input: classified images
    images_dir = get_data_path("extracted_images") / source_name
    classified_path = images_dir / "classified.jsonl"
    
    if not classified_path.exists():
        logger.warning(f"No classification manifest for {source_name}")
        return
    
    # Output directory
    output_dir = get_data_path("clean_site_plans") / source_name
    ensure_dir(output_dir)
    
    # Output manifest
    manifest_path = output_dir / "manifest.jsonl"
    
    # Load existing manifest to track what's already processed
    existing_hashes: set[str] = set()
    if manifest_path.exists():
        for entry in load_jsonl(manifest_path):
            if entry.get("sha256"):
                existing_hashes.add(entry["sha256"])
    
    # Load classified images (site plans only)
    site_plans = []
    for entry in load_jsonl(classified_path):
        if entry.get("label") == "site_plan":
            site_plans.append(entry)
    
    logger.info(f"Processing {len(site_plans)} site plan images for {source_name}")
    
    # Process images
    processed_images = []
    stats = {
        "total": len(site_plans),
        "corrupt_skipped": 0,
        "too_small_skipped": 0,
        "bad_ratio_skipped": 0,
        "normalized": 0,
    }
    
    for i, entry in enumerate(site_plans):
        raw_path = Path(entry.get("raw_image_path", ""))
        
        if not raw_path.exists():
            logger.debug(f"Raw image not found: {raw_path}")
            continue
        
        # Validate
        validation = validate_image(raw_path)
        
        if validation["corrupt"]:
            stats["corrupt_skipped"] += 1
            logger.debug(f"Skipping corrupt: {raw_path}")
            continue
        
        if validation["width"] < min_final_size or validation["height"] < min_final_size:
            stats["too_small_skipped"] += 1
            logger.debug(f"Skipping too small: {raw_path}")
            continue
        
        if has_bad_aspect_ratio(raw_path, max_aspect_ratio):
            stats["bad_ratio_skipped"] += 1
            logger.debug(f"Skipping bad aspect ratio: {raw_path}")
            continue
        
        # Normalize
        temp_path = output_dir / f"temp_{raw_path.stem}.{output_format}"
        
        norm_result = normalize_image(
            input_path=raw_path,
            output_path=temp_path,
            target_size=target_size,
            output_format=output_format.upper(),
            padding_color=padding_color,
        )
        
        if not norm_result["success"]:
            stats["corrupt_skipped"] += 1
            continue
        
        # Compute hashes
        sha256 = compute_sha256(temp_path)
        phash = compute_phash(temp_path)
        
        if not phash:
            temp_path.unlink(missing_ok=True)
            stats["corrupt_skipped"] += 1
            continue
        
        # Skip if already processed
        if sha256 in existing_hashes:
            temp_path.unlink(missing_ok=True)
            continue
        
        stats["normalized"] += 1
        
        # Store processed image info
        processed_images.append({
            "temp_path": str(temp_path),
            "sha256": sha256,
            "phash": phash,
            "entry": entry,
            "original_width": norm_result["original_width"],
            "original_height": norm_result["original_height"],
        })
        
        log_progress(logger, i + 1, len(site_plans))
    
    # Deduplicate
    logger.info(f"Deduplicating {len(processed_images)} images...")
    
    kept, removed = dedupe_images(
        processed_images,
        phash_key="phash",
        score_key="classification_score",
        max_distance=dedupe_dist,
    )
    
    stats["duplicates_removed"] = len(removed)
    
    # Clean up removed duplicates
    for dup in removed:
        temp_path = Path(dup["temp_path"])
        temp_path.unlink(missing_ok=True)
    
    # Rename kept images to final names and yield entries
    for img_data in kept:
        temp_path = Path(img_data["temp_path"])
        sha256 = img_data["sha256"]
        
        # Final path using SHA256
        final_path = output_dir / f"{sha256}.{output_format}"
        
        # Rename temp to final
        if temp_path.exists():
            temp_path.rename(final_path)
        
        entry = img_data["entry"]
        
        clean_entry = CleanImageEntry(
            source_name=source_name,
            clean_image_path=str(final_path),
            sha256=sha256,
            phash=img_data["phash"],
            original_raw_image_path=entry.get("raw_image_path", ""),
            pdf_url=entry.get("pdf_url", ""),
            pdf_local_path=entry.get("pdf_local_path", ""),
            page_number=entry.get("page_number", 0),
            classification_score=entry.get("score", 0.0),
            classification_model=entry.get("model_id", ""),
            original_width=img_data["original_width"],
            original_height=img_data["original_height"],
            final_width=target_size,
            final_height=target_size,
            is_duplicate=False,
        )
        
        # Append to manifest
        append_jsonl(manifest_path, clean_entry.model_dump())
        
        yield clean_entry
    
    logger.info(
        f"Cleaning complete for {source_name}: "
        f"{len(kept)} kept, {stats['duplicates_removed']} duplicates, "
        f"{stats['corrupt_skipped']} corrupt, "
        f"{stats['too_small_skipped']} too small"
    )
