"""
Sample images for manual QA review.
"""
from __future__ import annotations
import random
import shutil
from pathlib import Path
from typing import Any

from ..common.config import get_data_path, load_pipeline_config
from ..common.io import ensure_dir, load_jsonl, write_jsonl
from ..common.logging import get_logger

logger = get_logger(__name__)


def sample_images(
    source_name: str,
    sample_size: int | None = None,
    random_seed: int | None = None,
) -> list[dict[str, Any]]:
    """
    Sample images from cleaned set for QA review.
    
    Args:
        source_name: Source identifier
        sample_size: Number of images to sample (uses config if None)
        random_seed: Random seed for reproducibility
        
    Returns:
        List of sampled image entries
    """
    config = load_pipeline_config()
    qa_config = config.get("qa", {})
    
    sample_size = sample_size or qa_config.get("sample_size", 50)
    random_seed = random_seed or qa_config.get("random_seed", 42)
    
    # Load clean manifest
    clean_dir = get_data_path("clean_site_plans") / source_name
    manifest_path = clean_dir / "manifest.jsonl"
    
    if not manifest_path.exists():
        logger.warning(f"No clean manifest for {source_name}")
        return []
    
    entries = list(load_jsonl(manifest_path))
    
    if not entries:
        return []
    
    # Sample
    random.seed(random_seed)
    
    if len(entries) <= sample_size:
        sampled = entries
    else:
        sampled = random.sample(entries, sample_size)
    
    return sampled


def create_qa_sample(
    source_name: str,
    sample_size: int | None = None,
    random_seed: int | None = None,
) -> dict[str, Any]:
    """
    Create a QA sample directory with sampled images.
    
    Args:
        source_name: Source identifier
        sample_size: Number of images to sample
        random_seed: Random seed for reproducibility
        
    Returns:
        Dictionary with sample statistics
    """
    # Sample images
    sampled = sample_images(source_name, sample_size, random_seed)
    
    if not sampled:
        return {
            "source_name": source_name,
            "sample_count": 0,
            "images": [],
        }
    
    # Create QA directory
    qa_dir = get_data_path("qa_samples") / source_name
    ensure_dir(qa_dir)
    
    # Copy images
    copied_images = []
    
    for entry in sampled:
        clean_path = Path(entry.get("clean_image_path", ""))
        
        if not clean_path.exists():
            continue
        
        # Copy to QA directory
        dest_path = qa_dir / clean_path.name
        
        try:
            shutil.copy2(clean_path, dest_path)
            copied_images.append({
                "filename": clean_path.name,
                "source_path": str(clean_path),
                "qa_path": str(dest_path),
                "sha256": entry.get("sha256", ""),
                "score": entry.get("classification_score", 0.0),
                "pdf_url": entry.get("pdf_url", ""),
                "page_number": entry.get("page_number", 0),
            })
        except Exception as e:
            logger.error(f"Failed to copy {clean_path}: {e}")
    
    # Save QA manifest
    qa_manifest_path = qa_dir / "qa_manifest.jsonl"
    write_jsonl(qa_manifest_path, copied_images)
    
    result = {
        "source_name": source_name,
        "sample_count": len(copied_images),
        "qa_directory": str(qa_dir),
        "manifest_path": str(qa_manifest_path),
        "images": copied_images,
    }
    
    logger.info(f"Created QA sample for {source_name}: {len(copied_images)} images")
    
    return result


def create_qa_samples_all(
    sample_size: int | None = None,
    random_seed: int | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Create QA samples for all sources.
    
    Args:
        sample_size: Number of images per source
        random_seed: Random seed for reproducibility
        
    Returns:
        Dictionary mapping source names to sample results
    """
    from ..common.config import get_all_sources
    
    results = {}
    sources = get_all_sources()
    
    for source in sources:
        source_name = source.get("name")
        if source_name:
            results[source_name] = create_qa_sample(
                source_name=source_name,
                sample_size=sample_size,
                random_seed=random_seed,
            )
    
    return results


def get_qa_sample_paths(source_name: str) -> list[Path]:
    """
    Get paths to QA sample images.
    
    Args:
        source_name: Source identifier
        
    Returns:
        List of image paths
    """
    qa_dir = get_data_path("qa_samples") / source_name
    
    if not qa_dir.exists():
        return []
    
    return list(qa_dir.glob("*.png")) + list(qa_dir.glob("*.jpg"))
