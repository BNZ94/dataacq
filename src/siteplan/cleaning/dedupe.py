"""
Perceptual hash based deduplication.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from typing import Any

import imagehash
from PIL import Image

from ..common.config import load_pipeline_config
from ..common.logging import get_logger

logger = get_logger(__name__)


def compute_phash(image_path: Path | str, hash_size: int = 16) -> str | None:
    """
    Compute perceptual hash for an image.
    
    Args:
        image_path: Path to image file
        hash_size: Size of the hash (larger = more precision)
        
    Returns:
        Hex string representation of phash, or None if failed
    """
    try:
        img = Image.open(image_path)
        phash = imagehash.phash(img, hash_size=hash_size)
        return str(phash)
    except Exception as e:
        logger.debug(f"Failed to compute phash for {image_path}: {e}")
        return None


def compute_dhash(image_path: Path | str, hash_size: int = 16) -> str | None:
    """
    Compute difference hash for an image.
    
    Args:
        image_path: Path to image file
        hash_size: Size of the hash
        
    Returns:
        Hex string representation of dhash, or None if failed
    """
    try:
        img = Image.open(image_path)
        dhash = imagehash.dhash(img, hash_size=hash_size)
        return str(dhash)
    except Exception as e:
        logger.debug(f"Failed to compute dhash for {image_path}: {e}")
        return None


def hamming_distance(hash1: str, hash2: str) -> int:
    """
    Compute Hamming distance between two hex hash strings.
    
    Args:
        hash1: First hash string
        hash2: Second hash string
        
    Returns:
        Hamming distance (number of differing bits)
    """
    h1 = imagehash.hex_to_hash(hash1)
    h2 = imagehash.hex_to_hash(hash2)
    return h1 - h2


def find_duplicates(
    images: list[dict[str, Any]],
    phash_key: str = "phash",
    max_distance: int = 8,
) -> dict[str, list[dict[str, Any]]]:
    """
    Find groups of duplicate images based on perceptual hash.
    
    Args:
        images: List of image records with phash values
        phash_key: Key in record containing phash
        max_distance: Maximum Hamming distance to consider duplicates
        
    Returns:
        Dictionary mapping canonical phash to list of duplicate records
    """
    # Group by exact phash first
    exact_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    
    for img in images:
        phash = img.get(phash_key)
        if phash:
            exact_groups[phash].append(img)
    
    # Now find near-duplicates
    hashes = list(exact_groups.keys())
    merged_groups: dict[str, list[dict[str, Any]]] = {}
    visited: set[str] = set()
    
    for i, h1 in enumerate(hashes):
        if h1 in visited:
            continue
        
        group = list(exact_groups[h1])
        visited.add(h1)
        
        # Find similar hashes
        for j in range(i + 1, len(hashes)):
            h2 = hashes[j]
            if h2 in visited:
                continue
            
            try:
                dist = hamming_distance(h1, h2)
                if dist <= max_distance:
                    group.extend(exact_groups[h2])
                    visited.add(h2)
            except Exception:
                continue
        
        if len(group) > 1:
            merged_groups[h1] = group
    
    return merged_groups


def dedupe_images(
    images: list[dict[str, Any]],
    phash_key: str = "phash",
    score_key: str = "classification_score",
    max_distance: int = 8,
    keep: str = "best",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Deduplicate images, keeping the best version of each.
    
    Args:
        images: List of image records
        phash_key: Key containing phash
        score_key: Key containing quality/classification score
        max_distance: Maximum Hamming distance for duplicates
        keep: Strategy: "best" (highest score), "first", "largest"
        
    Returns:
        Tuple of (kept_images, removed_images)
    """
    duplicates = find_duplicates(images, phash_key, max_distance)
    
    # Build lookup of images by identifier
    all_images = {img.get("clean_image_path") or img.get("raw_image_path"): img for img in images}
    
    kept = []
    removed = []
    processed_paths: set[str] = set()
    
    for canonical_hash, group in duplicates.items():
        # Sort by criteria
        if keep == "best":
            # Sort by score (descending)
            group.sort(key=lambda x: x.get(score_key, 0), reverse=True)
        elif keep == "largest":
            # Sort by dimensions (descending)
            group.sort(
                key=lambda x: x.get("original_width", 0) * x.get("original_height", 0),
                reverse=True,
            )
        # "first" keeps original order
        
        # Keep first, mark rest as duplicates
        best = group[0]
        best_path = best.get("clean_image_path") or best.get("raw_image_path")
        
        kept.append(best)
        processed_paths.add(best_path)
        
        for dup in group[1:]:
            dup_path = dup.get("clean_image_path") or dup.get("raw_image_path")
            dup["is_duplicate"] = True
            dup["duplicate_of"] = best.get("sha256", best_path)
            removed.append(dup)
            processed_paths.add(dup_path)
    
    # Add non-duplicate images
    for path, img in all_images.items():
        if path not in processed_paths:
            kept.append(img)
    
    logger.info(f"Deduplication: kept {len(kept)}, removed {len(removed)} duplicates")
    
    return kept, removed


def get_duplicate_stats(duplicates: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """
    Get statistics about found duplicates.
    
    Args:
        duplicates: Dictionary from find_duplicates()
        
    Returns:
        Statistics dictionary
    """
    total_groups = len(duplicates)
    total_duplicates = sum(len(g) - 1 for g in duplicates.values())
    avg_group_size = sum(len(g) for g in duplicates.values()) / max(total_groups, 1)
    max_group_size = max((len(g) for g in duplicates.values()), default=0)
    
    return {
        "duplicate_groups": total_groups,
        "total_duplicates": total_duplicates,
        "avg_group_size": avg_group_size,
        "max_group_size": max_group_size,
    }
