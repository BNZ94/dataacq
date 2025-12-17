"""
Configuration loader for YAML configs and environment variables.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv

# Load .env file if present
load_dotenv()

# Cache for loaded configs
_config_cache: dict[str, Any] = {}


def get_project_root() -> Path:
    """Get the project root directory."""
    # Navigate up from this file to find project root
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists():
            return parent
        if (parent / "configs").exists():
            return parent
    # Fallback to current working directory
    return Path.cwd()


def load_yaml_config(config_path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_pipeline_config(config_path: Path | None = None) -> dict[str, Any]:
    """
    Load the pipeline configuration.
    
    Args:
        config_path: Optional path to config file. If None, uses default location.
        
    Returns:
        Dictionary containing pipeline configuration.
    """
    cache_key = "pipeline"
    if cache_key in _config_cache and config_path is None:
        return _config_cache[cache_key]
    
    if config_path is None:
        config_path = get_project_root() / "configs" / "pipeline.yaml"
    
    config = load_yaml_config(config_path)
    
    # Apply environment variable overrides
    config = _apply_env_overrides(config)
    
    if config_path is None:
        _config_cache[cache_key] = config
    
    return config


def load_counties_config(config_path: Path | None = None) -> dict[str, Any]:
    """
    Load the counties/sources configuration.
    
    Args:
        config_path: Optional path to config file. If None, uses default location.
        
    Returns:
        Dictionary containing sources configuration.
    """
    cache_key = "counties"
    if cache_key in _config_cache and config_path is None:
        return _config_cache[cache_key]
    
    if config_path is None:
        config_path = get_project_root() / "configs" / "counties.yaml"
    
    config = load_yaml_config(config_path)
    
    if config_path is None:
        _config_cache[cache_key] = config
    
    return config


def get_config(key: str, default: Any = None) -> Any:
    """
    Get a configuration value by dot-notation key.
    
    Args:
        key: Dot-notation key like "download.timeout_sec"
        default: Default value if key not found
        
    Returns:
        Configuration value or default.
    """
    config = load_pipeline_config()
    
    parts = key.split(".")
    value = config
    
    for part in parts:
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return default
    
    return value


def _apply_env_overrides(config: dict[str, Any]) -> dict[str, Any]:
    """Apply environment variable overrides to config."""
    # Override MongoDB URI
    mongo_uri = os.getenv("MONGO_URI")
    if mongo_uri and "mongo" in config:
        config["mongo"]["uri"] = mongo_uri
    
    # Override device
    device = os.getenv("DEVICE")
    if device and "classification" in config:
        config["classification"]["device"] = device
    
    # Override log level
    log_level = os.getenv("LOG_LEVEL")
    if log_level and "logging" in config:
        config["logging"]["level"] = log_level
    
    # Override data directory
    data_dir = os.getenv("DATA_DIR")
    if data_dir and "paths" in config:
        config["paths"]["base_dir"] = data_dir
        # Update all path references
        for key in ["raw_pdfs", "extracted_images", "clean_site_plans", "qa_samples", "logs"]:
            if key in config["paths"]:
                config["paths"][key] = os.path.join(data_dir, key)
    
    return config


def get_source_by_name(name: str) -> dict[str, Any] | None:
    """
    Get a source configuration by name.
    
    Args:
        name: Source name/slug
        
    Returns:
        Source configuration dict or None if not found.
    """
    counties = load_counties_config()
    sources = counties.get("sources", [])
    defaults = counties.get("defaults", {})
    
    for source in sources:
        if source.get("name") == name:
            # Merge with defaults
            merged = {**defaults, **source}
            return merged
    
    return None


def get_all_sources() -> list[dict[str, Any]]:
    """
    Get all source configurations.
    
    Returns:
        List of all source configurations with defaults applied.
    """
    counties = load_counties_config()
    sources = counties.get("sources", [])
    defaults = counties.get("defaults", {})
    
    result = []
    for source in sources:
        merged = {**defaults, **source}
        result.append(merged)
    
    return result


def get_data_path(subdir: str = "") -> Path:
    """
    Get a path within the data directory.
    
    Args:
        subdir: Subdirectory within data (e.g., "raw_pdfs", "extracted_images")
        
    Returns:
        Path object for the requested directory.
    """
    config = load_pipeline_config()
    base_dir = config.get("paths", {}).get("base_dir", "data")
    
    path = get_project_root() / base_dir
    if subdir:
        path = path / subdir
    
    return path
