"""
Structured logging setup for the pipeline.
"""
from __future__ import annotations
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import load_pipeline_config, get_project_root

# Global logger cache
_loggers: dict[str, logging.Logger] = {}
_initialized = False


class ColoredFormatter(logging.Formatter):
    """Colored formatter for console output."""
    
    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET = "\033[0m"
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        record.levelname = f"{color}{record.levelname}{self.RESET}"
        return super().format(record)


def setup_logging(
    log_level: str | None = None,
    log_file: Path | str | None = None,
    force_reinit: bool = False,
) -> None:
    """
    Setup structured logging for the pipeline.
    
    Args:
        log_level: Override log level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional specific log file path
        force_reinit: Force re-initialization of logging
    """
    global _initialized
    
    if _initialized and not force_reinit:
        return
    
    config = load_pipeline_config()
    log_config = config.get("logging", {})
    
    # Determine log level
    level_str = log_level or log_config.get("level", "INFO")
    level = getattr(logging, level_str.upper(), logging.INFO)
    
    # Get format strings
    log_format = log_config.get(
        "format", 
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )
    date_format = log_config.get("date_format", "%Y-%m-%d %H:%M:%S")
    
    # Create root logger
    root_logger = logging.getLogger("siteplan")
    root_logger.setLevel(level)
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_formatter = ColoredFormatter(log_format, datefmt=date_format)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)
    
    # File handler
    if log_file is None:
        log_dir = get_project_root() / config.get("paths", {}).get("logs", "data/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    else:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
    
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_formatter = logging.Formatter(log_format, datefmt=date_format)
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)
    
    _initialized = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a module.
    
    Args:
        name: Logger name (typically __name__ of the calling module)
        
    Returns:
        Logger instance configured for the pipeline.
    """
    # Ensure logging is set up
    setup_logging()
    
    # Convert module name to hierarchical logger name
    if name.startswith("siteplan."):
        logger_name = name
    else:
        logger_name = f"siteplan.{name}"
    
    if logger_name not in _loggers:
        _loggers[logger_name] = logging.getLogger(logger_name)
    
    return _loggers[logger_name]


def log_step_start(logger: logging.Logger, step_name: str, **kwargs: Any) -> None:
    """Log the start of a pipeline step."""
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    logger.info(f">>> Starting {step_name}" + (f" | {extra_info}" if extra_info else ""))


def log_step_end(
    logger: logging.Logger, 
    step_name: str, 
    success: bool = True,
    **kwargs: Any
) -> None:
    """Log the end of a pipeline step."""
    status = "completed" if success else "failed"
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    level = logging.INFO if success else logging.ERROR
    logger.log(level, f"<<< {step_name} {status}" + (f" | {extra_info}" if extra_info else ""))


def log_progress(
    logger: logging.Logger,
    current: int,
    total: int,
    message: str = "",
    log_every: int = 10,
) -> None:
    """Log progress at regular intervals."""
    if total > 0 and (current % log_every == 0 or current == total):
        pct = (current / total) * 100
        logger.info(f"Progress: {current}/{total} ({pct:.1f}%) {message}")
