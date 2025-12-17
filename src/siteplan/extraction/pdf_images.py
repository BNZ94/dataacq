"""
Extract images from PDF pages using PyMuPDF.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

import fitz  # PyMuPDF
from PIL import Image
import io

from ..common.config import get_data_path, load_pipeline_config
from ..common.io import append_jsonl, ensure_dir, load_jsonl
from ..common.logging import get_logger, log_progress
from ..common.schemas import ImageManifestEntry

logger = get_logger(__name__)


def extract_images_from_pdf(
    pdf_path: Path | str,
    output_dir: Path,
    min_image_px: int = 100,
    max_images: int = 500,
) -> Generator[ImageManifestEntry, None, None]:
    """
    Extract embedded images from a PDF file.
    
    Args:
        pdf_path: Path to PDF file
        output_dir: Directory to save extracted images
        min_image_px: Minimum image dimension in pixels
        max_images: Maximum images to extract per PDF
        
    Yields:
        ImageManifestEntry for each extracted image
    """
    pdf_path = Path(pdf_path)
    ensure_dir(output_dir)
    
    if not pdf_path.exists():
        logger.error(f"PDF not found: {pdf_path}")
        return
    
    pdf_stem = pdf_path.stem
    image_count = 0
    
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        logger.error(f"Failed to open PDF {pdf_path}: {e}")
        return
    
    try:
        for page_num in range(len(doc)):
            if image_count >= max_images:
                logger.warning(f"Reached max images ({max_images}) for {pdf_path}")
                break
            
            page = doc[page_num]
            
            # Try embedded image extraction first
            try:
                images = page.get_images(full=True)
                
                for img_idx, img_info in enumerate(images):
                    if image_count >= max_images:
                        break
                    
                    xref = img_info[0]
                    
                    try:
                        base_image = doc.extract_image(xref)
                        
                        if not base_image:
                            continue
                        
                        image_bytes = base_image["image"]
                        width = base_image.get("width", 0)
                        height = base_image.get("height", 0)
                        
                        # Check minimum size
                        if width < min_image_px or height < min_image_px:
                            continue
                        
                        # Save image
                        output_filename = f"img_p{page_num + 1:04d}_{img_idx:03d}.png"
                        output_path = output_dir / output_filename
                        
                        # Convert to PNG
                        try:
                            img = Image.open(io.BytesIO(image_bytes))
                            
                            # Convert to RGB if necessary
                            if img.mode in ("RGBA", "LA", "P"):
                                background = Image.new("RGB", img.size, (255, 255, 255))
                                if img.mode == "P":
                                    img = img.convert("RGBA")
                                background.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
                                img = background
                            elif img.mode != "RGB":
                                img = img.convert("RGB")
                            
                            img.save(output_path, "PNG")
                            width, height = img.size
                            
                        except Exception as e:
                            logger.debug(f"Failed to convert image: {e}")
                            # Save raw bytes
                            ext = base_image.get("ext", "png")
                            output_filename = f"img_p{page_num + 1:04d}_{img_idx:03d}.{ext}"
                            output_path = output_dir / output_filename
                            with open(output_path, "wb") as f:
                                f.write(image_bytes)
                        
                        image_count += 1
                        
                        yield ImageManifestEntry(
                            source_name="",  # Will be set by caller
                            pdf_url="",  # Will be set by caller
                            pdf_local_path=str(pdf_path),
                            page_number=page_num + 1,
                            image_index=img_idx,
                            raw_image_path=str(output_path),
                            width=width,
                            height=height,
                        )
                        
                    except Exception as e:
                        logger.debug(f"Failed to extract image {xref} from {pdf_path}: {e}")
                        continue
                        
            except Exception as e:
                logger.debug(f"Error extracting images from page {page_num}: {e}")
                
                # Fallback: render page as image if no embedded images found
                if image_count == 0:
                    try:
                        pix = page.get_pixmap(dpi=150)
                        
                        if pix.width >= min_image_px and pix.height >= min_image_px:
                            output_filename = f"page_p{page_num + 1:04d}.png"
                            output_path = output_dir / output_filename
                            pix.save(output_path)
                            
                            image_count += 1
                            
                            yield ImageManifestEntry(
                                source_name="",
                                pdf_url="",
                                pdf_local_path=str(pdf_path),
                                page_number=page_num + 1,
                                image_index=0,
                                raw_image_path=str(output_path),
                                width=pix.width,
                                height=pix.height,
                            )
                    except Exception as render_e:
                        logger.debug(f"Failed to render page {page_num}: {render_e}")
                        
    finally:
        doc.close()
    
    logger.debug(f"Extracted {image_count} images from {pdf_path.name}")


def extract_images_for_source(
    source_name: str,
    pipeline_config: dict[str, Any] | None = None,
) -> Generator[ImageManifestEntry, None, None]:
    """
    Extract images from all PDFs for a source.
    
    Args:
        source_name: Source identifier
        pipeline_config: Pipeline configuration
        
    Yields:
        ImageManifestEntry for each extracted image
    """
    pipeline_config = pipeline_config or load_pipeline_config()
    extraction_config = pipeline_config.get("extraction", {})
    
    min_image_px = extraction_config.get("min_image_px", 100)
    max_images_per_pdf = extraction_config.get("max_images_per_pdf", 500)
    
    # Input: PDFs for this source
    pdf_dir = get_data_path("raw_pdfs") / source_name
    pdf_manifest_path = pdf_dir / "manifest.jsonl"
    
    if not pdf_manifest_path.exists():
        logger.warning(f"No PDF manifest found for {source_name}")
        return
    
    # Output directory
    output_base = get_data_path("extracted_images") / source_name
    ensure_dir(output_base)
    
    # Output manifest
    manifest_path = output_base / "manifest.jsonl"
    
    # Load existing manifest to track what's already extracted
    existing_pdfs: set[str] = set()
    if manifest_path.exists():
        for entry in load_jsonl(manifest_path):
            existing_pdfs.add(entry.get("pdf_local_path", ""))
    
    # Load PDF manifest
    pdf_entries = list(load_jsonl(pdf_manifest_path))
    
    # Filter to successful downloads only
    pdf_entries = [e for e in pdf_entries if e.get("pdf_local_path") and not e.get("error")]
    
    logger.info(f"Extracting images from {len(pdf_entries)} PDFs for {source_name}")
    
    for i, pdf_entry in enumerate(pdf_entries):
        pdf_path = Path(pdf_entry["pdf_local_path"])
        pdf_url = pdf_entry.get("pdf_url", "")
        
        # Skip if already extracted
        if str(pdf_path) in existing_pdfs:
            logger.debug(f"Skipping already extracted: {pdf_path.name}")
            continue
        
        if not pdf_path.exists():
            logger.warning(f"PDF not found: {pdf_path}")
            continue
        
        # Create output directory for this PDF
        pdf_output_dir = output_base / pdf_path.stem
        ensure_dir(pdf_output_dir)
        
        try:
            for entry in extract_images_from_pdf(
                pdf_path=pdf_path,
                output_dir=pdf_output_dir,
                min_image_px=min_image_px,
                max_images=max_images_per_pdf,
            ):
                # Fill in source info
                entry.source_name = source_name
                entry.pdf_url = pdf_url
                
                # Append to manifest
                append_jsonl(manifest_path, entry.model_dump())
                
                yield entry
                
        except Exception as e:
            logger.error(f"Error extracting from {pdf_path}: {e}")
            # Record the error
            error_entry = ImageManifestEntry(
                source_name=source_name,
                pdf_url=pdf_url,
                pdf_local_path=str(pdf_path),
                page_number=0,
                image_index=0,
                raw_image_path="",
                width=0,
                height=0,
                error=str(e),
            )
            append_jsonl(manifest_path, error_entry.model_dump())
        
        log_progress(logger, i + 1, len(pdf_entries), pdf_path.name)


def count_images_in_pdf(pdf_path: Path | str) -> int:
    """
    Count the number of images in a PDF without extracting them.
    
    Args:
        pdf_path: Path to PDF file
        
    Returns:
        Number of images in the PDF
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        return 0
    
    try:
        doc = fitz.open(pdf_path)
        count = 0
        
        for page in doc:
            images = page.get_images(full=True)
            count += len(images)
        
        doc.close()
        return count
        
    except Exception as e:
        logger.error(f"Failed to count images in {pdf_path}: {e}")
        return 0
