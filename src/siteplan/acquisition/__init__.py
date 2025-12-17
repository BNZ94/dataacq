"""
Acquisition module for crawling and downloading PDFs.
"""

from .crawler_base import BaseCrawler, CrawlResult
from .crawler_requests import RequestsCrawler
from .crawler_selenium import SeleniumCrawler
from .download import PDFDownloader, download_pdfs_for_source

__all__ = [
    "BaseCrawler",
    "CrawlResult",
    "RequestsCrawler",
    "SeleniumCrawler",
    "PDFDownloader",
    "download_pdfs_for_source",
]
