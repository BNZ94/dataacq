"""
Static HTML crawler using requests + BeautifulSoup.
"""

import random
import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..common.logging import get_logger
from .crawler_base import BaseCrawler

logger = get_logger(__name__)


class RequestsCrawler(BaseCrawler):
    """Crawler for static HTML pages using requests."""
    
    def __init__(
        self,
        source_config: dict[str, Any],
        pipeline_config: dict[str, Any],
    ):
        super().__init__(source_config, pipeline_config)
        
        # Get download settings
        download_config = pipeline_config.get("download", {})
        self.sleep_min = download_config.get("sleep_min_sec", 1.0)
        self.sleep_max = download_config.get("sleep_max_sec", 3.0)
        retries = download_config.get("retries", 3)
        
        # Setup session with retry strategy
        self.session = requests.Session()
        
        retry_strategy = Retry(
            total=retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"],
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Set headers
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        })
    
    def fetch_page(self, url: str) -> tuple[str, int]:
        """
        Fetch a page using requests.
        
        Args:
            url: URL to fetch
            
        Returns:
            Tuple of (html_content, status_code)
        """
        # Polite delay
        delay = random.uniform(self.sleep_min, self.sleep_max)
        time.sleep(delay)
        
        logger.debug(f"Fetching (requests): {url}")
        
        try:
            response = self.session.get(
                url,
                timeout=self.timeout,
                allow_redirects=True,
            )
            
            return response.text, response.status_code
            
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout fetching {url}")
            return "", 408
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error for {url}: {e}")
            return "", 0
    
    def close(self) -> None:
        """Close the requests session."""
        self.session.close()
