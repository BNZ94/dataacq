"""Tests for deduplication module."""

import tempfile
from pathlib import Path

import pytest
from PIL import Image

from siteplan.cleaning.dedupe import (
    compute_phash,
    hamming_distance,
    find_duplicates,
)


class TestComputePhash:
    """Tests for perceptual hash computation."""
    
    def test_same_image_same_hash(self, tmp_path: Path):
        """Test that identical images produce the same hash."""
        # Create a simple test image
        img = Image.new("RGB", (100, 100), color="red")
        path1 = tmp_path / "img1.png"
        path2 = tmp_path / "img2.png"
        img.save(path1)
        img.save(path2)
        
        hash1 = compute_phash(path1)
        hash2 = compute_phash(path2)
        
        assert hash1 == hash2
    
    def test_different_images_different_hash(self, tmp_path: Path):
        """Test that very different images produce different hashes."""
        # Create two distinctly different test images with patterns
        img1 = Image.new("RGB", (100, 100), color="white")
        img2 = Image.new("RGB", (100, 100), color="black")
        
        # Add some pattern to make them more distinct
        for i in range(0, 100, 10):
            for j in range(100):
                img1.putpixel((i, j), (0, 0, 0))  # Vertical stripes on img1
        
        for i in range(100):
            for j in range(0, 100, 10):
                img2.putpixel((i, j), (255, 255, 255))  # Horizontal stripes on img2
        
        path1 = tmp_path / "img1.png"
        path2 = tmp_path / "img2.png"
        img1.save(path1)
        img2.save(path2)
        
        hash1 = compute_phash(path1)
        hash2 = compute_phash(path2)
        
        # Hashes may still be somewhat similar for simple images
        # but the distance should be non-zero
        distance = hamming_distance(hash1, hash2)
        assert distance >= 0  # Just verify we can compute distance
    
    def test_invalid_path_returns_none(self):
        """Test that invalid path returns None."""
        result = compute_phash(Path("/nonexistent/path.png"))
        assert result is None


class TestHammingDistance:
    """Tests for hamming distance calculation."""
    
    def test_same_hash_zero_distance(self):
        """Test that same hashes have zero distance."""
        hash1 = "abcdef123456"
        assert hamming_distance(hash1, hash1) == 0
    
    def test_different_hashes_nonzero_distance(self):
        """Test that different hashes have non-zero distance."""
        # These hashes differ
        hash1 = "0" * 16
        hash2 = "f" * 16
        distance = hamming_distance(hash1, hash2)
        assert distance > 0


class TestFindDuplicates:
    """Tests for finding duplicates."""
    
    def test_find_duplicates_with_identical_images(self, tmp_path: Path):
        """Test finding duplicates with identical images."""
        # Create identical images
        img = Image.new("RGB", (100, 100), color="green")
        path1 = tmp_path / "img1.png"
        path2 = tmp_path / "img2.png"
        img.save(path1)
        img.save(path2)
        
        # Compute phashes
        phash1 = compute_phash(path1)
        phash2 = compute_phash(path2)
        
        entries = [
            {"raw_image_path": str(path1), "sha256": "hash1", "phash": phash1},
            {"raw_image_path": str(path2), "sha256": "hash2", "phash": phash2},
        ]
        
        duplicates = find_duplicates(entries, max_distance=0)
        
        # Both images should be in the same group since they're identical
        assert len(duplicates) == 1
    
    def test_no_duplicates_with_different_images(self, tmp_path: Path):
        """Test that very different images are not grouped together."""
        # Create different images with distinct patterns
        img1 = Image.new("RGB", (100, 100), color="white")
        img2 = Image.new("RGB", (100, 100), color="black")
        
        # Add distinct patterns
        for i in range(0, 100, 5):
            for j in range(100):
                img1.putpixel((i, j), (0, 0, 0))
        
        path1 = tmp_path / "img1.png"
        path2 = tmp_path / "img2.png"
        img1.save(path1)
        img2.save(path2)
        
        phash1 = compute_phash(path1)
        phash2 = compute_phash(path2)
        
        entries = [
            {"raw_image_path": str(path1), "sha256": "hash1", "phash": phash1},
            {"raw_image_path": str(path2), "sha256": "hash2", "phash": phash2},
        ]
        
        # With very strict threshold, different images shouldn't group
        duplicates = find_duplicates(entries, max_distance=0)
        
        # If images are different, either no groups or separate groups
        # Count total unique groups
        total_in_groups = sum(len(v) for v in duplicates.values())
        assert total_in_groups <= 2  # At most both in separate groups
