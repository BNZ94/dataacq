"""
CLIP model for image classification.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image

from ..common.config import load_pipeline_config
from ..common.logging import get_logger

logger = get_logger(__name__)

# Global classifier instance
_classifier_instance = None


class CLIPClassifier:
    """CLIP-based classifier for site plan detection."""
    
    def __init__(
        self,
        model_name: str = "openai/clip-vit-base-patch32",
        device: str = "cpu",
        positive_texts: list[str] | None = None,
        negative_texts: list[str] | None = None,
    ):
        """
        Initialize the CLIP classifier.
        
        Args:
            model_name: HuggingFace model identifier
            device: Device to run on (cpu or cuda)
            positive_texts: Text prompts for site plans
            negative_texts: Text prompts for non-site plans
        """
        self.model_name = model_name
        self.device = device
        
        # Load default prompts if not provided
        config = load_pipeline_config()
        cls_config = config.get("classification", {})
        
        self.positive_texts = positive_texts or cls_config.get("positive_texts", [
            "architectural site plan",
            "building site plan drawing",
        ])
        self.negative_texts = negative_texts or cls_config.get("negative_texts", [
            "company logo",
            "photograph of people",
        ])
        
        # Lazy load model
        self._model = None
        self._processor = None
        self._text_embeddings = None
    
    def _load_model(self) -> None:
        """Load the CLIP model and processor."""
        if self._model is not None:
            return
        
        logger.info(f"Loading CLIP model: {self.model_name}")
        
        try:
            from transformers import CLIPModel, CLIPProcessor
            
            self._processor = CLIPProcessor.from_pretrained(self.model_name)
            self._model = CLIPModel.from_pretrained(self.model_name)
            self._model.to(self.device)
            self._model.eval()
            
            # Pre-compute text embeddings
            self._compute_text_embeddings()
            
            logger.info(f"CLIP model loaded on {self.device}")
            
        except Exception as e:
            logger.error(f"Failed to load CLIP model: {e}")
            raise
    
    def _compute_text_embeddings(self) -> None:
        """Pre-compute text embeddings for prompts."""
        all_texts = self.positive_texts + self.negative_texts
        
        with torch.no_grad():
            inputs = self._processor(
                text=all_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            text_features = self._model.get_text_features(**inputs)
            text_features = text_features / text_features.norm(dim=-1, keepdim=True)
            
            self._text_embeddings = text_features
            self._num_positive = len(self.positive_texts)
    
    def classify_image(
        self,
        image_path: Path | str,
    ) -> dict[str, Any]:
        """
        Classify a single image.
        
        Args:
            image_path: Path to image file
            
        Returns:
            Dictionary with classification results
        """
        self._load_model()
        
        try:
            image = Image.open(image_path).convert("RGB")
        except Exception as e:
            logger.error(f"Failed to load image {image_path}: {e}")
            return {
                "error": str(e),
                "label": "not_site_plan",
                "score": 0.0,
                "positive_score": 0.0,
                "negative_score": 0.0,
            }
        
        with torch.no_grad():
            inputs = self._processor(
                images=image,
                return_tensors="pt",
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            image_features = self._model.get_image_features(**inputs)
            image_features = image_features / image_features.norm(dim=-1, keepdim=True)
            
            # Compute similarities
            similarities = (image_features @ self._text_embeddings.T).squeeze(0)
            
            # Split into positive and negative
            positive_sims = similarities[:self._num_positive]
            negative_sims = similarities[self._num_positive:]
            
            positive_score = positive_sims.max().item()
            negative_score = negative_sims.max().item()
            
            # Final score: difference between best positive and best negative
            score = positive_score - negative_score
        
        return {
            "label": "site_plan" if score >= 0 else "not_site_plan",
            "score": score,
            "positive_score": positive_score,
            "negative_score": negative_score,
        }
    
    def classify_images_batch(
        self,
        image_paths: list[Path | str],
        batch_size: int = 16,
    ) -> list[dict[str, Any]]:
        """
        Classify multiple images in batches.
        
        Args:
            image_paths: List of image paths
            batch_size: Batch size for processing
            
        Returns:
            List of classification results
        """
        self._load_model()
        
        results = []
        
        for i in range(0, len(image_paths), batch_size):
            batch_paths = image_paths[i:i + batch_size]
            batch_results = self._classify_batch(batch_paths)
            results.extend(batch_results)
        
        return results
    
    def _classify_batch(
        self,
        image_paths: list[Path | str],
    ) -> list[dict[str, Any]]:
        """Classify a batch of images."""
        results = []
        valid_images = []
        valid_indices = []
        
        # Load images
        for idx, path in enumerate(image_paths):
            try:
                image = Image.open(path).convert("RGB")
                valid_images.append(image)
                valid_indices.append(idx)
            except Exception as e:
                logger.debug(f"Failed to load image {path}: {e}")
                results.append({
                    "error": str(e),
                    "label": "not_site_plan",
                    "score": 0.0,
                    "positive_score": 0.0,
                    "negative_score": 0.0,
                })
        
        if not valid_images:
            return results + [{
                "error": "Failed to load",
                "label": "not_site_plan",
                "score": 0.0,
                "positive_score": 0.0,
                "negative_score": 0.0,
            }] * (len(image_paths) - len(results))
        
        # Process batch
        with torch.no_grad():
            inputs = self._processor(
                images=valid_images,
                return_tensors="pt",
                padding=True,
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            image_features = self._model.get_image_features(**inputs)
            image_features = image_features / image_features.norm(dim=-1, keepdim=True)
            
            # Compute similarities for all images
            similarities = image_features @ self._text_embeddings.T
            
            # Process each image's results
            batch_results = []
            for sim in similarities:
                positive_sims = sim[:self._num_positive]
                negative_sims = sim[self._num_positive:]
                
                positive_score = positive_sims.max().item()
                negative_score = negative_sims.max().item()
                score = positive_score - negative_score
                
                batch_results.append({
                    "label": "site_plan" if score >= 0 else "not_site_plan",
                    "score": score,
                    "positive_score": positive_score,
                    "negative_score": negative_score,
                })
        
        # Merge results in correct order
        final_results = [None] * len(image_paths)
        result_idx = 0
        
        for i in range(len(image_paths)):
            if i in valid_indices:
                batch_idx = valid_indices.index(i)
                final_results[i] = batch_results[batch_idx]
            else:
                final_results[i] = results[result_idx]
                result_idx += 1
        
        return final_results


def get_classifier(
    model_name: str | None = None,
    device: str | None = None,
    force_new: bool = False,
) -> CLIPClassifier:
    """
    Get a classifier instance (singleton pattern).
    
    Args:
        model_name: Model identifier (uses config if None)
        device: Device to use (uses config if None)
        force_new: Force creation of new instance
        
    Returns:
        CLIPClassifier instance
    """
    global _classifier_instance
    
    if _classifier_instance is not None and not force_new:
        return _classifier_instance
    
    config = load_pipeline_config()
    cls_config = config.get("classification", {})
    
    model_name = model_name or cls_config.get("model_name", "openai/clip-vit-base-patch32")
    
    # Determine device
    if device is None:
        device = cls_config.get("device", "cpu")
        if device == "cuda" and not torch.cuda.is_available():
            logger.warning("CUDA requested but not available, falling back to CPU")
            device = "cpu"
    
    _classifier_instance = CLIPClassifier(
        model_name=model_name,
        device=device,
        positive_texts=cls_config.get("positive_texts"),
        negative_texts=cls_config.get("negative_texts"),
    )
    
    return _classifier_instance
