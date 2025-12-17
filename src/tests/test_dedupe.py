"""
Tests for deduplication module.
"""

import pytest
from unittest.mock import patch, MagicMock


class TestPerceptualHash:
    """Tests for perceptual hashing functions."""
    
    def test_hamming_distance_identical(self):
        from siteplan.cleaning.dedupe import hamming_distance
        
        hash1 = "f0f0f0f0f0f0f0f0"
        hash2 = "f0f0f0f0f0f0f0f0"
        
        distance = hamming_distance(hash1, hash2)
        assert distance == 0
    
    def test_hamming_distance_different(self):
        from siteplan.cleaning.dedupe import hamming_distance
        
        hash1 = "f0f0f0f0f0f0f0f0"
        hash2 = "0f0f0f0f0f0f0f0f"
        
        distance = hamming_distance(hash1, hash2)
        assert distance > 0


class TestFindDuplicates:
    """Tests for duplicate finding."""
    
    def test_find_exact_duplicates(self):
        from siteplan.cleaning.dedupe import find_duplicates
        
        images = [
            {"path": "img1.png", "phash": "aaaa"},
            {"path": "img2.png", "phash": "aaaa"},
            {"path": "img3.png", "phash": "bbbb"},
        ]
        
        duplicates = find_duplicates(images, phash_key="phash", max_distance=0)
        
        # Should find one group of duplicates (img1 and img2)
        assert len(duplicates) == 1
        assert len(list(duplicates.values())[0]) == 2
    
    def test_no_duplicates(self):
        from siteplan.cleaning.dedupe import find_duplicates
        
        images = [
            {"path": "img1.png", "phash": "aaaa"},
            {"path": "img2.png", "phash": "bbbb"},
            {"path": "img3.png", "phash": "cccc"},
        ]
        
        duplicates = find_duplicates(images, phash_key="phash", max_distance=0)
        
        assert len(duplicates) == 0


class TestDedupeImages:
    """Tests for image deduplication."""
    
    def test_dedupe_keeps_best_score(self):
        from siteplan.cleaning.dedupe import dedupe_images
        
        images = [
            {"path": "img1.png", "phash": "aaaa", "classification_score": 0.5},
            {"path": "img2.png", "phash": "aaaa", "classification_score": 0.8},
            {"path": "img3.png", "phash": "bbbb", "classification_score": 0.6},
        ]
        
        kept, removed = dedupe_images(
            images,
            phash_key="phash",
            score_key="classification_score",
            max_distance=0,
            keep="best"
        )
        
        # Should keep 2 images (best from aaaa group + bbbb)
        assert len(kept) == 2
        assert len(removed) == 1
        
        # The kept image from aaaa group should be the one with score 0.8
        aaaa_kept = [img for img in kept if img["phash"] == "aaaa"]
        assert len(aaaa_kept) == 1
        assert aaaa_kept[0]["classification_score"] == 0.8
    
    def test_dedupe_marks_duplicates(self):
        from siteplan.cleaning.dedupe import dedupe_images
        
        images = [
            {"path": "img1.png", "phash": "aaaa", "sha256": "hash1", "classification_score": 0.8},
            {"path": "img2.png", "phash": "aaaa", "sha256": "hash2", "classification_score": 0.5},
        ]
        
        kept, removed = dedupe_images(images, max_distance=0)
        
        assert len(removed) == 1
        assert removed[0]["is_duplicate"] is True
        assert "duplicate_of" in removed[0]


class TestGetDuplicateStats:
    """Tests for duplicate statistics."""
    
    def test_stats_empty(self):
        from siteplan.cleaning.dedupe import get_duplicate_stats
        
        stats = get_duplicate_stats({})
        
        assert stats["duplicate_groups"] == 0
        assert stats["total_duplicates"] == 0
    
    def test_stats_with_duplicates(self):
        from siteplan.cleaning.dedupe import get_duplicate_stats
        
        duplicates = {
            "hash1": [{"path": "a"}, {"path": "b"}, {"path": "c"}],
            "hash2": [{"path": "d"}, {"path": "e"}],
        }
        
        stats = get_duplicate_stats(duplicates)
        
        assert stats["duplicate_groups"] == 2
        assert stats["total_duplicates"] == 3  # 2 from group1 + 1 from group2
        assert stats["max_group_size"] == 3
