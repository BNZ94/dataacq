"""
CLI entry points for the siteplan pipeline.

Usage:
    python -m siteplan crawl --source <name|all>
    python -m siteplan extract --source <name|all>
    python -m siteplan classify --source <name|all>
    python -m siteplan clean --source <name|all>
    python -m siteplan store --source <name|all>
    python -m siteplan qa --source <name|all>
    python -m siteplan all --source <name|all>
"""

from enum import Enum
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from .common.config import get_all_sources, get_source_by_name, load_pipeline_config
from .common.logging import setup_logging, get_logger, log_step_start, log_step_end

app = typer.Typer(
    name="siteplan",
    help="Site Plan Dataset Pipeline - Extract architectural site plans from government PDFs",
    add_completion=False,
)

console = Console()
logger = get_logger(__name__)


class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


def get_sources(source: str) -> list[dict]:
    """Get source configurations based on source argument."""
    if source.lower() == "all":
        return get_all_sources()
    else:
        src = get_source_by_name(source)
        if src is None:
            console.print(f"[red]Error: Source '{source}' not found[/red]")
            raise typer.Exit(1)
        return [src]


@app.command()
def crawl(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    limit_pdfs: Optional[int] = typer.Option(None, "--limit-pdfs", "-l", help="Max PDFs per source"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Crawl and download PDFs from configured sources."""
    setup_logging(log_level=log_level.value)
    
    from .acquisition import download_pdfs_for_source
    
    sources = get_sources(source)
    config = load_pipeline_config()
    
    console.print(f"\n[bold blue]Crawling {len(sources)} source(s)...[/bold blue]\n")
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "crawl", source=src_name)
        
        try:
            with console.status(f"[bold green]Crawling {src_name}..."):
                count = 0
                for entry in download_pdfs_for_source(
                    source_config=src,
                    pipeline_config=config,
                    max_pdfs=limit_pdfs,
                ):
                    count += 1
                    if entry.error:
                        console.print(f"  [red]✗[/red] {entry.pdf_url}: {entry.error}")
                    else:
                        console.print(f"  [green]✓[/green] {entry.pdf_local_path}")
                
                console.print(f"[green]Downloaded {count} PDFs for {src_name}[/green]\n")
                log_step_end(logger, "crawl", source=src_name, pdfs=count)
                
        except Exception as e:
            console.print(f"[red]Error crawling {src_name}: {e}[/red]")
            log_step_end(logger, "crawl", success=False, source=src_name, error=str(e))


@app.command()
def extract(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Extract images from downloaded PDFs."""
    setup_logging(log_level=log_level.value)
    
    from .extraction import extract_images_for_source
    
    sources = get_sources(source)
    config = load_pipeline_config()
    
    console.print(f"\n[bold blue]Extracting images from {len(sources)} source(s)...[/bold blue]\n")
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "extract", source=src_name)
        
        try:
            with console.status(f"[bold green]Extracting from {src_name}..."):
                count = 0
                for entry in extract_images_for_source(
                    source_name=src_name,
                    pipeline_config=config,
                ):
                    count += 1
                
                console.print(f"[green]Extracted {count} images for {src_name}[/green]\n")
                log_step_end(logger, "extract", source=src_name, images=count)
                
        except Exception as e:
            console.print(f"[red]Error extracting from {src_name}: {e}[/red]")
            log_step_end(logger, "extract", success=False, source=src_name, error=str(e))


@app.command()
def classify(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    device: str = typer.Option("cpu", "--device", "-d", help="Device (cpu or cuda)"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Classify extracted images using CLIP."""
    setup_logging(log_level=log_level.value)
    
    from .classification import classify_images_for_source
    
    sources = get_sources(source)
    config = load_pipeline_config()
    
    console.print(f"\n[bold blue]Classifying images from {len(sources)} source(s)...[/bold blue]\n")
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "classify", source=src_name)
        
        try:
            site_plans = 0
            total = 0
            
            with console.status(f"[bold green]Classifying {src_name}..."):
                for entry in classify_images_for_source(
                    source_name=src_name,
                    pipeline_config=config,
                    device=device,
                ):
                    total += 1
                    if entry.label == "site_plan":
                        site_plans += 1
            
            console.print(
                f"[green]Classified {total} images for {src_name}: "
                f"{site_plans} site plans[/green]\n"
            )
            log_step_end(logger, "classify", source=src_name, total=total, site_plans=site_plans)
            
        except Exception as e:
            console.print(f"[red]Error classifying {src_name}: {e}[/red]")
            log_step_end(logger, "classify", success=False, source=src_name, error=str(e))


@app.command()
def clean(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Clean and normalize site plan images."""
    setup_logging(log_level=log_level.value)
    
    from .cleaning import validate_images_for_source
    
    sources = get_sources(source)
    config = load_pipeline_config()
    
    console.print(f"\n[bold blue]Cleaning images from {len(sources)} source(s)...[/bold blue]\n")
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "clean", source=src_name)
        
        try:
            count = 0
            
            with console.status(f"[bold green]Cleaning {src_name}..."):
                for entry in validate_images_for_source(
                    source_name=src_name,
                    pipeline_config=config,
                ):
                    count += 1
            
            console.print(f"[green]Cleaned {count} images for {src_name}[/green]\n")
            log_step_end(logger, "clean", source=src_name, cleaned=count)
            
        except Exception as e:
            console.print(f"[red]Error cleaning {src_name}: {e}[/red]")
            log_step_end(logger, "clean", success=False, source=src_name, error=str(e))


@app.command()
def store(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Store metadata in MongoDB."""
    setup_logging(log_level=log_level.value)
    
    from .storage import ingest_source, get_mongo_client, create_indexes
    
    sources = get_sources(source)
    
    console.print(f"\n[bold blue]Storing metadata for {len(sources)} source(s)...[/bold blue]\n")
    
    # Test connection
    try:
        client = get_mongo_client()
        if not client.connect():
            console.print("[red]Failed to connect to MongoDB. Is it running?[/red]")
            raise typer.Exit(1)
        
        # Create indexes
        console.print("[dim]Creating indexes...[/dim]")
        create_indexes(client)
        
    except Exception as e:
        console.print(f"[red]MongoDB connection error: {e}[/red]")
        console.print("[yellow]Tip: Start MongoDB with: docker run -d -p 27017:27017 mongo[/yellow]")
        raise typer.Exit(1)
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "store", source=src_name)
        
        try:
            with console.status(f"[bold green]Storing {src_name}..."):
                stats = ingest_source(source_name=src_name, client=client)
            
            console.print(
                f"[green]Stored {stats['inserted']} documents for {src_name}[/green]\n"
            )
            log_step_end(logger, "store", source=src_name, **stats)
            
        except Exception as e:
            console.print(f"[red]Error storing {src_name}: {e}[/red]")
            log_step_end(logger, "store", success=False, source=src_name, error=str(e))


@app.command()
def qa(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    sample_size: int = typer.Option(50, "--sample-size", "-n", help="Number of images to sample"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Generate QA samples and reports."""
    setup_logging(log_level=log_level.value)
    
    from .qa import create_qa_sample, generate_report, save_report, print_summary
    
    sources = get_sources(source)
    
    console.print(f"\n[bold blue]Generating QA for {len(sources)} source(s)...[/bold blue]\n")
    
    for src in sources:
        src_name = src.get("name")
        log_step_start(logger, "qa", source=src_name)
        
        try:
            # Create sample
            with console.status(f"[bold green]Sampling {src_name}..."):
                result = create_qa_sample(
                    source_name=src_name,
                    sample_size=sample_size,
                )
            
            console.print(
                f"[green]Created QA sample for {src_name}: "
                f"{result['sample_count']} images[/green]"
            )
            
            log_step_end(logger, "qa", source=src_name, samples=result['sample_count'])
            
        except Exception as e:
            console.print(f"[red]Error in QA for {src_name}: {e}[/red]")
            log_step_end(logger, "qa", success=False, source=src_name, error=str(e))
    
    # Generate and save report
    console.print("\n[dim]Generating report...[/dim]")
    
    src_name = source if source.lower() != "all" else None
    report = generate_report(source_name=src_name)
    report_path = save_report(report, source_name=src_name)
    
    console.print(f"[green]Report saved to: {report_path}[/green]")
    
    # Print summary
    print_summary(source_name=src_name)


@app.command(name="all")
def run_all(
    source: str = typer.Option("all", "--source", "-s", help="Source name or 'all'"),
    limit_pdfs: Optional[int] = typer.Option(None, "--limit-pdfs", "-l", help="Max PDFs per source"),
    device: str = typer.Option("cpu", "--device", "-d", help="Device for classification"),
    skip_store: bool = typer.Option(False, "--skip-store", help="Skip MongoDB storage step"),
    log_level: LogLevel = typer.Option(LogLevel.INFO, "--log-level", help="Logging level"),
):
    """Run the complete pipeline: crawl -> extract -> classify -> clean -> store -> qa."""
    setup_logging(log_level=log_level.value)
    
    console.print("\n[bold blue]═══════════════════════════════════════════════[/bold blue]")
    console.print("[bold blue]  SITE PLAN DATASET PIPELINE - FULL RUN[/bold blue]")
    console.print("[bold blue]═══════════════════════════════════════════════[/bold blue]\n")
    
    sources = get_sources(source)
    config = load_pipeline_config()
    
    console.print(f"Processing {len(sources)} source(s)")
    console.print(f"Device: {device}")
    if limit_pdfs:
        console.print(f"PDF limit per source: {limit_pdfs}")
    console.print()
    
    # Import all modules
    from .acquisition import download_pdfs_for_source
    from .extraction import extract_images_for_source
    from .classification import classify_images_for_source
    from .cleaning import validate_images_for_source
    from .storage import ingest_source, get_mongo_client, create_indexes
    from .qa import create_qa_sample, generate_report, save_report, print_summary
    
    for src in sources:
        src_name = src.get("name")
        console.print(f"\n[bold cyan]{'─' * 50}[/bold cyan]")
        console.print(f"[bold cyan]Processing: {src_name}[/bold cyan]")
        console.print(f"[bold cyan]{'─' * 50}[/bold cyan]\n")
        
        # Step 1: Crawl
        console.print("[bold]Step 1/6: Crawling...[/bold]")
        try:
            pdf_count = 0
            for entry in download_pdfs_for_source(src, config, limit_pdfs):
                pdf_count += 1
            console.print(f"  [green]✓ Downloaded {pdf_count} PDFs[/green]")
        except Exception as e:
            console.print(f"  [red]✗ Crawl failed: {e}[/red]")
            continue
        
        # Step 2: Extract
        console.print("[bold]Step 2/6: Extracting images...[/bold]")
        try:
            img_count = sum(1 for _ in extract_images_for_source(src_name, config))
            console.print(f"  [green]✓ Extracted {img_count} images[/green]")
        except Exception as e:
            console.print(f"  [red]✗ Extraction failed: {e}[/red]")
            continue
        
        # Step 3: Classify
        console.print("[bold]Step 3/6: Classifying...[/bold]")
        try:
            site_plan_count = 0
            total = 0
            for entry in classify_images_for_source(src_name, config, device):
                total += 1
                if entry.label == "site_plan":
                    site_plan_count += 1
            console.print(f"  [green]✓ {site_plan_count}/{total} classified as site plans[/green]")
        except Exception as e:
            console.print(f"  [red]✗ Classification failed: {e}[/red]")
            continue
        
        # Step 4: Clean
        console.print("[bold]Step 4/6: Cleaning...[/bold]")
        try:
            clean_count = sum(1 for _ in validate_images_for_source(src_name, config))
            console.print(f"  [green]✓ Cleaned {clean_count} images[/green]")
        except Exception as e:
            console.print(f"  [red]✗ Cleaning failed: {e}[/red]")
            continue
        
        # Step 5: Store
        if not skip_store:
            console.print("[bold]Step 5/6: Storing in MongoDB...[/bold]")
            try:
                client = get_mongo_client()
                if client.connect():
                    create_indexes(client)
                    stats = ingest_source(src_name, client)
                    console.print(f"  [green]✓ Stored {stats['inserted']} documents[/green]")
                else:
                    console.print("  [yellow]⚠ MongoDB not available, skipping[/yellow]")
            except Exception as e:
                console.print(f"  [yellow]⚠ Storage skipped: {e}[/yellow]")
        else:
            console.print("[bold]Step 5/6: Storing in MongoDB...[/bold] [dim](skipped)[/dim]")
        
        # Step 6: QA
        console.print("[bold]Step 6/6: Generating QA sample...[/bold]")
        try:
            result = create_qa_sample(src_name)
            console.print(f"  [green]✓ Sampled {result['sample_count']} images[/green]")
        except Exception as e:
            console.print(f"  [red]✗ QA failed: {e}[/red]")
    
    # Final report
    console.print("\n[bold blue]═══════════════════════════════════════════════[/bold blue]")
    console.print("[bold blue]  PIPELINE COMPLETE[/bold blue]")
    console.print("[bold blue]═══════════════════════════════════════════════[/bold blue]\n")
    
    src_name = source if source.lower() != "all" else None
    report = generate_report(source_name=src_name)
    report_path = save_report(report, source_name=src_name)
    console.print(f"Report saved to: {report_path}")
    
    print_summary(source_name=src_name)


@app.command()
def list_sources():
    """List all configured sources."""
    sources = get_all_sources()
    
    console.print("\n[bold]Configured Sources:[/bold]\n")
    console.print(f"{'Name':<30} {'Dynamic':<10} {'URLs':<5}")
    console.print("─" * 50)
    
    for src in sources:
        name = src.get("name", "unknown")
        dynamic = "Yes" if src.get("dynamic") else "No"
        urls = len(src.get("start_urls", []))
        console.print(f"{name:<30} {dynamic:<10} {urls:<5}")
    
    console.print(f"\n[dim]Total: {len(sources)} sources[/dim]\n")


@app.command()
def stats(
    source: str = typer.Option(None, "--source", "-s", help="Source name (optional)"),
):
    """Show pipeline statistics."""
    from .qa import print_summary
    
    print_summary(source_name=source)


def main():
    """Main entry point."""
    app()


if __name__ == "__main__":
    main()
