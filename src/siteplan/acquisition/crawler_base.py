"""
Base interface for web crawlers.
"""
from __future__ import annotations
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urljoin, urlparse

from ..common.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CrawlResult:
    """Result from crawling a page."""
    
    url: str
    pdf_urls: list[str] = field(default_factory=list)
    linked_pages: list[str] = field(default_factory=list)
    success: bool = True
    error: str | None = None
    crawled_at: datetime = field(default_factory=datetime.utcnow)


class BaseCrawler(ABC):
    """Base class for web crawlers."""
    
    # Default patterns for URLs that should NOT be followed
    # These are typically document viewer pages, not actual PDFs
    DEFAULT_DENY_PATTERNS = [
        r"/DocumentCenter/View/",  # CivicPlus document viewer (returns HTML, not PDF)
        r"\?bidId=",  # Bid system viewer pages
        r"/AgendaCenter/ViewFile/",  # Agenda viewer pages (HTML wrappers)
    ]
    
    def __init__(
        self,
        source_config: dict[str, Any],
        pipeline_config: dict[str, Any],
    ):
        """
        Initialize the crawler.
        
        Args:
            source_config: Source configuration from counties.yaml
            pipeline_config: Pipeline configuration from pipeline.yaml
        """
        self.source_config = source_config
        self.pipeline_config = pipeline_config
        self.source_name = source_config.get("name", "unknown")
        
        # PDF link pattern - now supports query strings by default
        pdf_pattern = source_config.get("pdf_link_regex", r".*\.pdf(\?.*)?$")
        self.pdf_regex = re.compile(pdf_pattern, re.IGNORECASE)
        
        # URL deny patterns - URLs matching these will not be crawled or treated as PDFs
        deny_patterns = source_config.get("deny_url_regexes", self.DEFAULT_DENY_PATTERNS)
        self.deny_regexes = [re.compile(p, re.IGNORECASE) for p in deny_patterns]
        
        # Download settings
        download_config = pipeline_config.get("download", {})
        self.user_agent = download_config.get(
            "user_agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
        )
        self.timeout = download_config.get("timeout_sec", 30)
        self.max_pages = source_config.get(
            "max_pages",
            download_config.get("max_pages", 10)
        )
        
        # Tracking
        self.visited_urls: set[str] = set()
        self.pdf_urls: set[str] = set()
    
    @abstractmethod
    def fetch_page(self, url: str) -> tuple[str, int]:
        """
        Fetch a page and return its HTML content.
        
        Args:
            url: URL to fetch
            
        Returns:
            Tuple of (html_content, status_code)
        """
        pass
    
    @abstractmethod
    def close(self) -> None:
        """Clean up resources."""
        pass
    
    def crawl(self) -> list[str]:
        """
        Crawl the source and return discovered PDF URLs.
        
        Returns:
            List of discovered PDF URLs
        """
        start_urls = self.source_config.get("start_urls", [])
        
        if not start_urls:
            logger.warning(f"No start URLs for source {self.source_name}")
            return []
        
        # Queue of URLs to visit
        to_visit = list(start_urls)
        pages_crawled = 0
        
        while to_visit and pages_crawled < self.max_pages:
            url = to_visit.pop(0)
            
            if url in self.visited_urls:
                continue
            
            result = self.crawl_page(url)
            self.visited_urls.add(url)
            pages_crawled += 1
            
            if result.success:
                # Add discovered PDFs
                for pdf_url in result.pdf_urls:
                    self.pdf_urls.add(pdf_url)
                
                # Add linked pages to queue
                for linked_url in result.linked_pages:
                    if linked_url not in self.visited_urls:
                        to_visit.append(linked_url)
            
            logger.info(
                f"[{self.source_name}] Crawled {pages_crawled}/{self.max_pages} pages, "
                f"found {len(self.pdf_urls)} PDFs"
            )
        
        return list(self.pdf_urls)
    
    def crawl_page(self, url: str) -> CrawlResult:
        """
        Crawl a single page.
        
        Args:
            url: URL to crawl
            
        Returns:
            CrawlResult with discovered links
        """
        try:
            html, status = self.fetch_page(url)
            
            if status != 200:
                return CrawlResult(
                    url=url,
                    success=False,
                    error=f"HTTP {status}"
                )
            
            pdf_urls, linked_pages = self.extract_links(url, html)
            
            return CrawlResult(
                url=url,
                pdf_urls=pdf_urls,
                linked_pages=linked_pages,
                success=True
            )
            
        except Exception as e:
            logger.error(f"Error crawling {url}: {e}")
            return CrawlResult(
                url=url,
                success=False,
                error=str(e)
            )
    
    def extract_links(self, base_url: str, html: str) -> tuple[list[str], list[str]]:
        """
        Extract PDF links and page links from HTML.
        
        Args:
            base_url: Base URL for resolving relative links
            html: HTML content
            
        Returns:
            Tuple of (pdf_urls, page_urls)
        """
        from bs4 import BeautifulSoup
        
        # Use html.parser instead of lxml to avoid crashes on malformed HTML
        # with XML namespace issues (e.g., "not enough values to unpack" error)
        soup = BeautifulSoup(html, "html.parser")
        pdf_urls = []
        page_urls = []
        
        base_domain = urlparse(base_url).netloc
        
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            
            # Skip empty, javascript, and mailto links
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            
            # Resolve relative URLs
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)
            
            # Only follow same-domain links
            if parsed.netloc != base_domain:
                continue
            
            # Check if it's a PDF
            if self.is_pdf_link(full_url):
                pdf_urls.append(full_url)
            elif self.should_follow_link(full_url):
                page_urls.append(full_url)
        
        # Also check for PDF links in iframes
        for iframe in soup.find_all("iframe", src=True):
            src = iframe["src"].strip()
            full_url = urljoin(base_url, src)
            if self.is_pdf_link(full_url):
                pdf_urls.append(full_url)
        
        return list(set(pdf_urls)), list(set(page_urls))
    
    def _is_denied_url(self, url: str) -> bool:
        """
        Check if URL matches any deny pattern.
        
        These are typically document viewer pages that return HTML
        instead of actual PDF files.
        """
        for regex in self.deny_regexes:
            if regex.search(url):
                logger.debug(f"URL denied by pattern: {url}")
                return True
        return False
    
    def is_pdf_link(self, url: str) -> bool:
        """
        Check if URL is a direct PDF link.
        
        Returns False for document viewer URLs that may contain
        PDF-like patterns but actually serve HTML wrapper pages.
        """
        # First check deny list - viewer pages are not real PDFs
        if self._is_denied_url(url):
            return False
        
        # Check for .pdf extension (with optional query string)
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if parsed.path.lower().endswith(".pdf"):
            return True
        
        # Check against configured regex
        if self.pdf_regex.search(url):
            return True
        
        return False
    
    def should_follow_link(self, url: str) -> bool:
        """
        Determine if a page link should be followed.
        
        Args:
            url: URL to check
            
        Returns:
            True if link should be followed
        """
        # Don't follow denied URLs (document viewers, etc.)
        if self._is_denied_url(url):
            return False
        
        # Get follow patterns from config
        link_patterns = self.source_config.get("link_patterns", [
            ".*(agenda|packet|meeting|minutes|planning|commission).*",
            ".*\\d{4}.*"  # Year patterns
        ])
        
        url_lower = url.lower()
        
        for pattern in link_patterns:
            if re.search(pattern, url_lower, re.IGNORECASE):
                return True
        
        return False
