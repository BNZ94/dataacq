"""
PDF downloader with retries, user-agent, and deduplication.
"""
from __future__ import annotations
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Generator
from urllib.parse import unquote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..common.config import get_data_path, load_pipeline_config
from ..common.io import (
    append_jsonl,
    compute_sha256,
    ensure_dir,
    load_jsonl,
    safe_filename,
)
from ..common.logging import get_logger, log_progress
from ..common.schemas import PDFManifestEntry
from .crawler_selenium import get_crawler

logger = get_logger(__name__)


class PDFDownloader:
    """PDF downloader with retry logic and deduplication."""
    
    def __init__(self, pipeline_config: dict[str, Any] | None = None):
        """
        Initialize the downloader.
        
        Args:
            pipeline_config: Pipeline configuration
        """
        self.config = pipeline_config or load_pipeline_config()
        download_config = self.config.get("download", {})
        
        self.user_agent = download_config.get(
            "user_agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
        )
        self.timeout = download_config.get("timeout_sec", 30)
        self.retries = download_config.get("retries", 3)
        self.retry_delay = download_config.get("retry_delay_sec", 5)
        self.sleep_min = download_config.get("sleep_min_sec", 1.0)
        self.sleep_max = download_config.get("sleep_max_sec", 3.0)
        self.max_size_mb = download_config.get("max_pdf_size_mb", 100)
        self.chunk_size = download_config.get("chunk_size_bytes", 8192)
        
        # Setup session
        self.session = self._create_session()
        
        # Track downloaded files by SHA256
        self.downloaded_hashes: set[str] = set()
    
    def _create_session(self) -> requests.Session:
        """Create a requests session with retry strategy."""
        session = requests.Session()
        
        retry_strategy = Retry(
            total=self.retries,
            backoff_factor=self.retry_delay,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET"],
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "application/pdf,*/*",
            "Accept-Language": "en-US,en;q=0.5",
        })
        
        return session
    
    def download_pdf(
        self,
        url: str,
        output_dir: Path,
        source_name: str,
        start_url: str,
    ) -> PDFManifestEntry:
        """
        Download a single PDF file.
        
        Args:
            url: PDF URL
            output_dir: Directory to save PDF
            source_name: Source identifier
            start_url: URL where PDF was discovered
            
        Returns:
            PDFManifestEntry with download result
        """
        # Polite delay
        delay = random.uniform(self.sleep_min, self.sleep_max)
        time.sleep(delay)
        
        # Generate filename
        filename = self._get_filename(url)
        local_path = output_dir / filename
        
        # Check if already exists
        if local_path.exists():
            try:
                sha256 = compute_sha256(local_path)
                if sha256 in self.downloaded_hashes:
                    logger.debug(f"Skipping duplicate: {url}")
                    return PDFManifestEntry(
                        source_name=source_name,
                        start_url=start_url,
                        pdf_url=url,
                        pdf_local_path=str(local_path),
                        http_status=200,
                        file_bytes=local_path.stat().st_size,
                        sha256=sha256,
                    )
            except Exception:
                pass
        
        logger.info(f"Downloading: {url}")
        
        try:
            response = self.session.get(
                url,
                timeout=self.timeout,
                stream=True,
            )
            response.raise_for_status()
            
            # Check content type
            content_type = response.headers.get("Content-Type", "")
            if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
                logger.warning(f"Not a PDF: {url} (Content-Type: {content_type})")
            
            # Check size
            content_length = response.headers.get("Content-Length")
            if content_length:
                size_mb = int(content_length) / (1024 * 1024)
                if size_mb > self.max_size_mb:
                    return PDFManifestEntry(
                        source_name=source_name,
                        start_url=start_url,
                        pdf_url=url,
                        pdf_local_path="",
                        http_status=response.status_code,
                        sha256="",
                        error=f"File too large: {size_mb:.1f}MB > {self.max_size_mb}MB",
                    )
            
            # Download to temporary file first
            temp_path = local_path.with_suffix(".tmp")
            total_bytes = 0
            
            with open(temp_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=self.chunk_size):
                    if chunk:
                        f.write(chunk)
                        total_bytes += len(chunk)
                        
                        # Check size during download
                        if total_bytes > self.max_size_mb * 1024 * 1024:
                            temp_path.unlink(missing_ok=True)
                            return PDFManifestEntry(
                                source_name=source_name,
                                start_url=start_url,
                                pdf_url=url,
                                pdf_local_path="",
                                http_status=response.status_code,
                                sha256="",
                                error=f"File too large during download",
                            )
            
            # Compute hash
            sha256 = compute_sha256(temp_path)
            
            # Check for duplicate by hash
            if sha256 in self.downloaded_hashes:
                temp_path.unlink()
                logger.debug(f"Skipping duplicate content: {url}")
                # Find existing file
                existing = next(
                    (f for f in output_dir.glob("*.pdf") 
                     if f.exists() and compute_sha256(f) == sha256),
                    None
                )
                return PDFManifestEntry(
                    source_name=source_name,
                    start_url=start_url,
                    pdf_url=url,
                    pdf_local_path=str(existing) if existing else "",
                    http_status=response.status_code,
                    file_bytes=total_bytes,
                    sha256=sha256,
                )
            
            # Move to final location
            temp_path.rename(local_path)
            self.downloaded_hashes.add(sha256)
            
            logger.info(f"Downloaded: {filename} ({total_bytes/1024:.1f}KB)")
            
            return PDFManifestEntry(
                source_name=source_name,
                start_url=start_url,
                pdf_url=url,
                pdf_local_path=str(local_path),
                http_status=response.status_code,
                file_bytes=total_bytes,
                sha256=sha256,
            )
            
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else 0
            logger.error(f"HTTP error downloading {url}: {e}")
            return PDFManifestEntry(
                source_name=source_name,
                start_url=start_url,
                pdf_url=url,
                pdf_local_path="",
                http_status=status,
                sha256="",
                error=str(e),
            )
            
        except Exception as e:
            logger.error(f"Error downloading {url}: {e}")
            return PDFManifestEntry(
                source_name=source_name,
                start_url=start_url,
                pdf_url=url,
                pdf_local_path="",
                http_status=0,
                sha256="",
                error=str(e),
            )
    
    def _get_filename(self, url: str) -> str:
        """Generate a safe filename from URL."""
        parsed = urlparse(url)
        path = unquote(parsed.path)
        
        # Get filename from path
        if path:
            filename = path.split("/")[-1]
        else:
            filename = "unnamed.pdf"
        
        # Ensure .pdf extension
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        
        # Make safe
        filename = safe_filename(filename)
        
        return filename
    
    def close(self) -> None:
        """Close the session."""
        self.session.close()


def download_pdfs_for_source(
    source_config: dict[str, Any],
    pipeline_config: dict[str, Any] | None = None,
    max_pdfs: int | None = None,
) -> Generator[PDFManifestEntry, None, None]:
    """
    Download PDFs for a single source.
    
    Args:
        source_config: Source configuration
        pipeline_config: Pipeline configuration
        max_pdfs: Maximum number of PDFs to download
        
    Yields:
        PDFManifestEntry for each downloaded PDF
    """
    pipeline_config = pipeline_config or load_pipeline_config()
    source_name = source_config.get("name", "unknown")
    
    # Setup output directory
    output_dir = get_data_path("raw_pdfs") / source_name
    ensure_dir(output_dir)
    
    # Manifest file
    manifest_path = output_dir / "manifest.jsonl"
    
    # Load existing manifest to track what's already downloaded
    existing_hashes: set[str] = set()
    existing_urls: set[str] = set()
    
    if manifest_path.exists():
        for entry in load_jsonl(manifest_path):
            if entry.get("sha256"):
                existing_hashes.add(entry["sha256"])
            if entry.get("pdf_url"):
                existing_urls.add(entry["pdf_url"])
    
    # Get crawler
    crawler = get_crawler(source_config, pipeline_config)
    
    try:
        # Crawl for PDF URLs
        logger.info(f"Crawling {source_name} for PDF links...")
        pdf_urls = crawler.crawl()
        
        if not pdf_urls:
            logger.warning(f"No PDFs found for {source_name}")
            return
        
        logger.info(f"Found {len(pdf_urls)} PDF URLs for {source_name}")
        
        # Filter already downloaded
        new_urls = [u for u in pdf_urls if u not in existing_urls]
        
        if max_pdfs:
            new_urls = new_urls[:max_pdfs]
        
        if not new_urls:
            logger.info(f"All PDFs already downloaded for {source_name}")
            return
        
        logger.info(f"Downloading {len(new_urls)} new PDFs for {source_name}")
        
        # Download PDFs
        downloader = PDFDownloader(pipeline_config)
        downloader.downloaded_hashes = existing_hashes
        
        start_urls = source_config.get("start_urls", [""])
        start_url = start_urls[0] if start_urls else ""
        
        try:
            for i, pdf_url in enumerate(new_urls):
                entry = downloader.download_pdf(
                    url=pdf_url,
                    output_dir=output_dir,
                    source_name=source_name,
                    start_url=start_url,
                )
                
                # Append to manifest
                append_jsonl(manifest_path, entry.model_dump())
                
                yield entry
                
                log_progress(logger, i + 1, len(new_urls), pdf_url.split("/")[-1])
                
        finally:
            downloader.close()
            
    finally:
        crawler.close()
