#!/usr/bin/env python3
"""
Export the cleaned dataset to a distributable format.

Creates:
- A ZIP archive of all cleaned images
- A merged manifest.jsonl with all metadata
- A summary report
"""

import argparse
import json
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

# Add src to path if running directly
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from siteplan.common.config import get_data_path, get_all_sources
from siteplan.common.io import load_jsonl, write_jsonl, ensure_dir
from siteplan.qa.report import generate_report


def export_dataset(
    output_dir: Path,
    include_raw: bool = False,
    sources: list[str] | None = None,
) -> dict:
    """
    Export the dataset to a distributable format.
    
    Args:
        output_dir: Directory for export output
        include_raw: Whether to include raw extracted images
        sources: List of sources to include (None for all)
        
    Returns:
        Export statistics
    """
    ensure_dir(output_dir)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    stats = {
        "timestamp": timestamp,
        "sources": [],
        "total_images": 0,
        "total_size_mb": 0,
    }
    
    # Get sources
    if sources is None:
        all_sources = get_all_sources()
        sources = [s.get("name") for s in all_sources if s.get("name")]
    
    # Collect all clean images
    all_manifests = []
    image_paths = []
    
    for source_name in sources:
        clean_dir = get_data_path("clean_site_plans") / source_name
        manifest_path = clean_dir / "manifest.jsonl"
        
        if not manifest_path.exists():
            continue
        
        source_stats = {
            "name": source_name,
            "images": 0,
        }
        
        for entry in load_jsonl(manifest_path):
            clean_path = Path(entry.get("clean_image_path", ""))
            
            if clean_path.exists():
                all_manifests.append(entry)
                image_paths.append(clean_path)
                source_stats["images"] += 1
        
        stats["sources"].append(source_stats)
        stats["total_images"] += source_stats["images"]
    
    print(f"Found {stats['total_images']} images from {len(stats['sources'])} sources")
    
    # Write merged manifest
    manifest_output = output_dir / f"manifest_{timestamp}.jsonl"
    write_jsonl(manifest_output, all_manifests)
    print(f"Written manifest: {manifest_output}")
    
    # Create ZIP archive
    zip_path = output_dir / f"siteplan_dataset_{timestamp}.zip"
    
    print(f"Creating archive: {zip_path}")
    
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # Add manifest
        zf.write(manifest_output, "manifest.jsonl")
        
        # Add images
        for i, img_path in enumerate(image_paths):
            if img_path.exists():
                # Flatten structure: images/<sha256>.png
                arcname = f"images/{img_path.name}"
                zf.write(img_path, arcname)
                
                if (i + 1) % 100 == 0:
                    print(f"  Added {i + 1}/{len(image_paths)} images...")
        
        # Add raw images if requested
        if include_raw:
            print("Adding raw images...")
            for source_name in sources:
                images_dir = get_data_path("extracted_images") / source_name
                if images_dir.exists():
                    for img_path in images_dir.rglob("*.png"):
                        arcname = f"raw/{source_name}/{img_path.name}"
                        zf.write(img_path, arcname)
    
    # Get file size
    stats["total_size_mb"] = zip_path.stat().st_size / (1024 * 1024)
    
    print(f"Archive size: {stats['total_size_mb']:.1f} MB")
    
    # Generate and save report
    report = generate_report()
    report_path = output_dir / f"report_{timestamp}.json"
    
    with open(report_path, "w") as f:
        json.dump(report.model_dump(), f, indent=2, default=str)
    
    print(f"Written report: {report_path}")
    
    # Write stats
    stats_path = output_dir / f"export_stats_{timestamp}.json"
    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)
    
    print(f"\nExport complete!")
    print(f"  Archive: {zip_path}")
    print(f"  Manifest: {manifest_output}")
    print(f"  Report: {report_path}")
    print(f"  Stats: {stats_path}")
    
    return stats


def main():
    parser = argparse.ArgumentParser(
        description="Export site plan dataset to distributable format"
    )
    parser.add_argument(
        "-o", "--output",
        type=Path,
        default=Path("exports"),
        help="Output directory for export files",
    )
    parser.add_argument(
        "--include-raw",
        action="store_true",
        help="Include raw extracted images in archive",
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        help="Specific sources to include (default: all)",
    )
    
    args = parser.parse_args()
    
    export_dataset(
        output_dir=args.output,
        include_raw=args.include_raw,
        sources=args.sources,
    )


if __name__ == "__main__":
    main()
