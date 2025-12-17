"""
Dynamic crawler using Selenium for JavaScript-heavy pages.
"""

import random
import time
from typing import Any

from ..common.logging import get_logger
from .crawler_base import BaseCrawler

logger = get_logger(__name__)


class SeleniumCrawler(BaseCrawler):
    """Crawler for dynamic/JS-heavy pages using Selenium."""
    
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
        
        # Selenium driver - lazy initialization
        self._driver = None
    
    @property
    def driver(self):
        """Lazy initialization of Selenium driver."""
        if self._driver is None:
            self._driver = self._create_driver()
        return self._driver
    
    def _create_driver(self):
        """Create a Selenium WebDriver instance."""
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from webdriver_manager.chrome import ChromeDriverManager
            
            options = Options()
            options.add_argument("--headless")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument(f"user-agent={self.user_agent}")
            options.add_argument("--window-size=1920,1080")
            
            # Disable images for faster loading
            prefs = {
                "profile.managed_default_content_settings.images": 2,
            }
            options.add_experimental_option("prefs", prefs)
            
            try:
                # Try using webdriver-manager
                service = Service(ChromeDriverManager().install())
                driver = webdriver.Chrome(service=service, options=options)
            except Exception:
                # Fallback to system chromedriver
                logger.warning("webdriver-manager failed, using system chromedriver")
                driver = webdriver.Chrome(options=options)
            
            driver.set_page_load_timeout(self.timeout)
            
            return driver
            
        except ImportError:
            logger.error(
                "Selenium not properly installed. "
                "Install with: pip install selenium webdriver-manager"
            )
            raise
    
    def fetch_page(self, url: str) -> tuple[str, int]:
        """
        Fetch a page using Selenium.
        
        Args:
            url: URL to fetch
            
        Returns:
            Tuple of (html_content, status_code)
        """
        from selenium.common.exceptions import (
            TimeoutException,
            WebDriverException,
        )
        
        # Polite delay
        delay = random.uniform(self.sleep_min, self.sleep_max)
        time.sleep(delay)
        
        logger.debug(f"Fetching (selenium): {url}")
        
        try:
            self.driver.get(url)
            
            # Wait for page to load
            time.sleep(2)
            
            # Wait for any dynamic content
            self._wait_for_content()
            
            html = self.driver.page_source
            
            # We can't easily get status code from Selenium
            # Assume success if we got content
            status = 200 if html else 0
            
            return html, status
            
        except TimeoutException:
            logger.warning(f"Timeout loading {url}")
            return "", 408
            
        except WebDriverException as e:
            logger.error(f"WebDriver error for {url}: {e}")
            return "", 0
    
    def _wait_for_content(self, max_wait: int = 10) -> None:
        """
        Wait for dynamic content to load.
        
        Args:
            max_wait: Maximum seconds to wait
        """
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait
        
        try:
            # Wait for body to be present
            WebDriverWait(self.driver, max_wait).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Additional wait for any AJAX to complete
            time.sleep(1)
            
        except Exception:
            # Continue even if waiting fails
            pass
    
    def scroll_and_load(self, scrolls: int = 3) -> None:
        """
        Scroll down the page to trigger lazy loading.
        
        Args:
            scrolls: Number of scroll actions
        """
        for _ in range(scrolls):
            self.driver.execute_script(
                "window.scrollTo(0, document.body.scrollHeight);"
            )
            time.sleep(0.5)
    
    def close(self) -> None:
        """Close the Selenium driver."""
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception as e:
                logger.warning(f"Error closing Selenium driver: {e}")
            finally:
                self._driver = None


def get_crawler(
    source_config: dict[str, Any],
    pipeline_config: dict[str, Any],
) -> BaseCrawler:
    """
    Get the appropriate crawler based on source configuration.
    
    Args:
        source_config: Source configuration
        pipeline_config: Pipeline configuration
        
    Returns:
        Crawler instance (RequestsCrawler or SeleniumCrawler)
    """
    if source_config.get("dynamic", False):
        logger.info(f"Using Selenium crawler for {source_config.get('name')}")
        return SeleniumCrawler(source_config, pipeline_config)
    else:
        logger.info(f"Using requests crawler for {source_config.get('name')}")
        from .crawler_requests import RequestsCrawler
        return RequestsCrawler(source_config, pipeline_config)
