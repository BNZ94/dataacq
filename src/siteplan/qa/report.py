"""
Generate QA reports and pipeline statistics.
"""
from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ..common.config import get_data_path, load_pipeline_config, get_all_sources
from ..common.io import ensure_dir, load_jsonl, write_jsonl
from ..common.logging import get_logger
from ..common.schemas import QAReportStats, QAReport

logger = get_logger(__name__)


def generate_source_stats(source_name: str) -> QAReportStats:
    """
    Generate statistics for a single source.
    
    Args:
        source_name: Source identifier
        
    Returns:
        QAReportStats object
    """
    stats = QAReportStats(source_name=source_name)
    
    # PDF stats
    pdf_dir = get_data_path("raw_pdfs") / source_name
    pdf_manifest = pdf_dir / "manifest.jsonl"
    
    if pdf_manifest.exists():
        for entry in load_jsonl(pdf_manifest):
            if entry.get("error"):
                stats.pdfs_failed += 1
            else:
                stats.pdfs_downloaded += 1
    
    # Extraction stats
    images_dir = get_data_path("extracted_images") / source_name
    image_manifest = images_dir / "manifest.jsonl"
    
    if image_manifest.exists():
        for entry in load_jsonl(image_manifest):
            if not entry.get("error"):
                stats.images_extracted += 1
    
    # Classification stats
    classified_manifest = images_dir / "classified.jsonl"
    scores = []
    
    if classified_manifest.exists():
        for entry in load_jsonl(classified_manifest):
            if entry.get("label") == "site_plan":
                stats.images_classified_site_plan += 1
            else:
                stats.images_classified_not_site_plan += 1
            
            if "score" in entry:
                scores.append(entry["score"])
    
    if scores:
        stats.avg_classification_score = sum(scores) / len(scores)
        stats.min_classification_score = min(scores)
        stats.max_classification_score = max(scores)
    
    # Cleaning stats
    clean_dir = get_data_path("clean_site_plans") / source_name
    clean_manifest = clean_dir / "manifest.jsonl"
    
    duplicates = 0
    corrupt = 0
    
    if clean_manifest.exists():
        for entry in load_jsonl(clean_manifest):
            if entry.get("is_duplicate"):
                duplicates += 1
            else:
                stats.images_cleaned += 1
    
    stats.duplicates_removed = duplicates
    
    # Estimate corrupt from difference
    if stats.images_classified_site_plan > 0:
        expected = stats.images_classified_site_plan
        actual = stats.images_cleaned + duplicates
        stats.corrupt_skipped = max(0, expected - actual)
    
    stats.final_count = stats.images_cleaned
    
    return stats


def generate_report(
    source_name: str | None = None,
    output_format: str = "json",
) -> QAReport:
    """
    Generate a comprehensive QA report.
    
    Args:
        source_name: Specific source (None for all sources)
        output_format: Output format (json or markdown)
        
    Returns:
        QAReport object
    """
    report = QAReport()
    
    if source_name:
        sources = [source_name]
    else:
        sources = [s.get("name") for s in get_all_sources() if s.get("name")]
    
    # Collect stats for each source
    for src in sources:
        stats = generate_source_stats(src)
        report.sources.append(stats)
    
    # Compute totals
    totals = QAReportStats(source_name="TOTAL")
    
    for s in report.sources:
        totals.pdfs_downloaded += s.pdfs_downloaded
        totals.pdfs_failed += s.pdfs_failed
        totals.images_extracted += s.images_extracted
        totals.images_classified_site_plan += s.images_classified_site_plan
        totals.images_classified_not_site_plan += s.images_classified_not_site_plan
        totals.images_cleaned += s.images_cleaned
        totals.duplicates_removed += s.duplicates_removed
        totals.corrupt_skipped += s.corrupt_skipped
        totals.final_count += s.final_count
    
    # Average scores
    all_scores = [s.avg_classification_score for s in report.sources if s.avg_classification_score > 0]
    if all_scores:
        totals.avg_classification_score = sum(all_scores) / len(all_scores)
        totals.min_classification_score = min(s.min_classification_score for s in report.sources if s.min_classification_score != 0)
        totals.max_classification_score = max(s.max_classification_score for s in report.sources)
    
    report.totals = totals
    
    # Get sample image paths
    qa_dir = get_data_path("qa_samples")
    if source_name:
        sample_dir = qa_dir / source_name
        if sample_dir.exists():
            report.sample_images = [
                str(p) for p in sample_dir.glob("*.png")
            ][:10]
    
    return report


def save_report(
    report: QAReport,
    source_name: str | None = None,
    output_format: str = "json",
) -> Path:
    """
    Save report to file.
    
    Args:
        report: QAReport object
        source_name: Source name (for filename)
        output_format: json or markdown
        
    Returns:
        Path to saved report
    """
    qa_dir = get_data_path("qa_samples")
    ensure_dir(qa_dir)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if source_name:
        base_name = f"report_{source_name}_{timestamp}"
    else:
        base_name = f"report_all_{timestamp}"
    
    if output_format == "markdown":
        report_path = qa_dir / f"{base_name}.md"
        content = _format_markdown_report(report)
    else:
        report_path = qa_dir / f"{base_name}.json"
        content = json.dumps(report.model_dump(), indent=2, default=str)
    
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(content)
    
    logger.info(f"Report saved to {report_path}")
    return report_path


def _format_markdown_report(report: QAReport) -> str:
    """Format report as Markdown."""
    lines = [
        "# Site Plan Dataset QA Report",
        f"\nGenerated: {report.generated_at.isoformat()}",
        "",
        "## Summary",
        "",
    ]
    
    if report.totals:
        t = report.totals
        lines.extend([
            f"- **Total PDFs Downloaded:** {t.pdfs_downloaded}",
            f"- **PDFs Failed:** {t.pdfs_failed}",
            f"- **Images Extracted:** {t.images_extracted}",
            f"- **Classified as Site Plan:** {t.images_classified_site_plan}",
            f"- **Classified as Not Site Plan:** {t.images_classified_not_site_plan}",
            f"- **Final Cleaned Images:** {t.final_count}",
            f"- **Duplicates Removed:** {t.duplicates_removed}",
            f"- **Corrupt/Skipped:** {t.corrupt_skipped}",
            "",
            f"- **Avg Classification Score:** {t.avg_classification_score:.3f}",
            f"- **Score Range:** [{t.min_classification_score:.3f}, {t.max_classification_score:.3f}]",
            "",
        ])
    
    lines.extend([
        "## Per-Source Statistics",
        "",
        "| Source | PDFs | Images | Site Plans | Cleaned | Duplicates |",
        "|--------|------|--------|------------|---------|------------|",
    ])
    
    for s in report.sources:
        lines.append(
            f"| {s.source_name} | {s.pdfs_downloaded} | {s.images_extracted} | "
            f"{s.images_classified_site_plan} | {s.images_cleaned} | {s.duplicates_removed} |"
        )
    
    lines.append("")
    
    if report.sample_images:
        lines.extend([
            "## Sample Images",
            "",
        ])
        for img in report.sample_images[:5]:
            lines.append(f"- `{img}`")
    
    return "\n".join(lines)


def print_summary(source_name: str | None = None) -> None:
    """
    Print a summary of pipeline statistics to console.
    
    Args:
        source_name: Specific source or None for all
    """
    report = generate_report(source_name)
    
    print("\n" + "=" * 60)
    print("SITE PLAN DATASET - PIPELINE SUMMARY")
    print("=" * 60)
    
    if report.totals:
        t = report.totals
        print(f"\n{'Metric':<35} {'Count':>10}")
        print("-" * 47)
        print(f"{'PDFs Downloaded':<35} {t.pdfs_downloaded:>10}")
        print(f"{'PDFs Failed':<35} {t.pdfs_failed:>10}")
        print(f"{'Images Extracted':<35} {t.images_extracted:>10}")
        print(f"{'Classified as Site Plan':<35} {t.images_classified_site_plan:>10}")
        print(f"{'Classified as Not Site Plan':<35} {t.images_classified_not_site_plan:>10}")
        print(f"{'Final Cleaned Images':<35} {t.final_count:>10}")
        print(f"{'Duplicates Removed':<35} {t.duplicates_removed:>10}")
        print(f"{'Corrupt/Skipped':<35} {t.corrupt_skipped:>10}")
        
        print(f"\n{'Avg Classification Score':<35} {t.avg_classification_score:>10.3f}")
        print(f"{'Min Classification Score':<35} {t.min_classification_score:>10.3f}")
        print(f"{'Max Classification Score':<35} {t.max_classification_score:>10.3f}")
    
    if len(report.sources) > 1:
        print(f"\n{'Source':<25} {'PDFs':>8} {'Images':>8} {'Clean':>8}")
        print("-" * 51)
        for s in report.sources:
            print(f"{s.source_name:<25} {s.pdfs_downloaded:>8} {s.images_extracted:>8} {s.final_count:>8}")
    
    print("\n" + "=" * 60 + "\n")
