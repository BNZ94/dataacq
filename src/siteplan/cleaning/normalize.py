"""
Image normalization: resize and format conversion.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any, Tuple

from PIL import Image

from ..common.config import load_pipeline_config
from ..common.logging import get_logger

logger = get_logger(__name__)


def normalize_image(
    input_path: Path | str,
    output_path: Path | str,
    target_size: int = 1024,
    output_format: str = "PNG",
    padding_color: Tuple[int, int, int] = (255, 255, 255),
    jpeg_quality: int = 95,
) -> dict[str, Any]:
    """
    Normalize an image to a consistent format and resolution.
    
    Uses padding to preserve aspect ratio (does NOT stretch).
    
    Args:
        input_path: Path to input image
        output_path: Path to save normalized image
        target_size: Target size for both width and height
        output_format: Output format (PNG or JPEG)
        padding_color: RGB tuple for padding color
        jpeg_quality: Quality for JPEG output
        
    Returns:
        Dictionary with normalization results
    """
    input_path = Path(input_path)
    output_path = Path(output_path)
    
    result = {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "success": False,
        "original_width": 0,
        "original_height": 0,
        "final_width": target_size,
        "final_height": target_size,
        "error": None,
    }
    
    try:
        # Open image
        img = Image.open(input_path)
        
        result["original_width"] = img.width
        result["original_height"] = img.height
        
        # Convert to RGB if necessary
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, padding_color)
            if img.mode == "P":
                img = img.convert("RGBA")
            if "A" in img.mode:
                background.paste(img, mask=img.split()[-1])
            else:
                background.paste(img)
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")
        
        # Calculate scaling to fit in target_size while preserving aspect ratio
        original_width, original_height = img.size
        ratio = min(target_size / original_width, target_size / original_height)
        
        new_width = int(original_width * ratio)
        new_height = int(original_height * ratio)
        
        # Resize image
        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Create canvas with padding
        canvas = Image.new("RGB", (target_size, target_size), padding_color)
        
        # Center the image on canvas
        paste_x = (target_size - new_width) // 2
        paste_y = (target_size - new_height) // 2
        canvas.paste(img, (paste_x, paste_y))
        
        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save
        if output_format.upper() == "JPEG":
            canvas.save(output_path, "JPEG", quality=jpeg_quality)
        else:
            canvas.save(output_path, "PNG")
        
        result["success"] = True
        result["final_width"] = target_size
        result["final_height"] = target_size
        
    except Exception as e:
        logger.error(f"Failed to normalize {input_path}: {e}")
        result["error"] = str(e)
    
    return result


def resize_with_padding(
    img: Image.Image,
    target_size: int,
    padding_color: Tuple[int, int, int] = (255, 255, 255),
) -> Image.Image:
    """
    Resize an image to fit within target_size with padding.
    
    Args:
        img: PIL Image object
        target_size: Target size for both dimensions
        padding_color: RGB tuple for padding
        
    Returns:
        Resized and padded PIL Image
    """
    # Convert to RGB if needed
    if img.mode != "RGB":
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, padding_color)
            if img.mode == "P":
                img = img.convert("RGBA")
            if "A" in img.mode:
                background.paste(img, mask=img.split()[-1])
            else:
                background.paste(img)
            img = background
        else:
            img = img.convert("RGB")
    
    # Calculate scaling
    original_width, original_height = img.size
    ratio = min(target_size / original_width, target_size / original_height)
    
    new_width = int(original_width * ratio)
    new_height = int(original_height * ratio)
    
    # Resize
    img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
    
    # Create padded canvas
    canvas = Image.new("RGB", (target_size, target_size), padding_color)
    paste_x = (target_size - new_width) // 2
    paste_y = (target_size - new_height) // 2
    canvas.paste(img, (paste_x, paste_y))
    
    return canvas


def normalize_images_for_source(
    source_name: str,
    pipeline_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Normalize all site plan images for a source.
    
    This is a helper function - the full cleaning pipeline
    is in the clean command which also handles deduplication.
    
    Args:
        source_name: Source identifier
        pipeline_config: Pipeline configuration
        
    Returns:
        List of normalization results
    """
    pipeline_config = pipeline_config or load_pipeline_config()
    clean_config = pipeline_config.get("cleaning", {})
    
    target_size = clean_config.get("target_size", 1024)
    output_format = clean_config.get("output_format", "png")
    padding_color = tuple(clean_config.get("padding_color", [255, 255, 255]))
    jpeg_quality = clean_config.get("jpeg_quality", 95)
    
    from ..common.config import get_data_path
    from ..common.io import load_jsonl
    
    # Get classified images
    images_dir = get_data_path("extracted_images") / source_name
    classified_path = images_dir / "classified.jsonl"
    
    if not classified_path.exists():
        logger.warning(f"No classification manifest for {source_name}")
        return []
    
    # Output directory
    output_dir = get_data_path("clean_site_plans") / source_name
    output_dir.mkdir(parents=True, exist_ok=True)
    
    results = []
    
    for entry in load_jsonl(classified_path):
        if entry.get("label") != "site_plan":
            continue
        
        input_path = Path(entry.get("raw_image_path", ""))
        
        if not input_path.exists():
            continue
        
        # Generate output filename
        output_filename = f"{input_path.stem}_normalized.{output_format}"
        output_path = output_dir / output_filename
        
        result = normalize_image(
            input_path=input_path,
            output_path=output_path,
            target_size=target_size,
            output_format=output_format.upper(),
            padding_color=padding_color,
            jpeg_quality=jpeg_quality,
        )
        
        results.append(result)
    
    return results
