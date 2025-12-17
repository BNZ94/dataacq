"""
I/O utilities: path handling, hashing, JSONL helpers.
"""
from __future__ import annotations
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, Iterable

from .logging import get_logger

logger = get_logger(__name__)


def ensure_dir(path: Path | str) -> Path:
    """
    Ensure a directory exists, creating it if necessary.
    
    Args:
        path: Directory path to ensure exists
        
    Returns:
        Path object for the directory
    """
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_filename(name: str, max_length: int = 200) -> str:
    """
    Convert a string to a safe filename.
    
    Args:
        name: Original string
        max_length: Maximum filename length
        
    Returns:
        Safe filename string
    """
    # Normalize unicode characters
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")
    
    # Replace unsafe characters
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"_+", "_", name)
    name = name.strip("._")
    
    # Truncate if necessary
    if len(name) > max_length:
        name = name[:max_length]
    
    return name or "unnamed"


def compute_sha256(file_path: Path | str) -> str:
    """
    Compute SHA256 hash of a file.
    
    Args:
        file_path: Path to file
        
    Returns:
        Hex-encoded SHA256 hash
    """
    file_path = Path(file_path)
    sha256_hash = hashlib.sha256()
    
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256_hash.update(chunk)
    
    return sha256_hash.hexdigest()


def compute_sha256_bytes(data: bytes) -> str:
    """
    Compute SHA256 hash of bytes.
    
    Args:
        data: Bytes to hash
        
    Returns:
        Hex-encoded SHA256 hash
    """
    return hashlib.sha256(data).hexdigest()


def write_jsonl(
    file_path: Path | str,
    records: Iterable[dict[str, Any]],
    append: bool = False,
) -> int:
    """
    Write records to a JSONL file.
    
    Args:
        file_path: Output file path
        records: Iterable of dictionaries to write
        append: Whether to append to existing file
        
    Returns:
        Number of records written
    """
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    mode = "a" if append else "w"
    count = 0
    
    with open(file_path, mode, encoding="utf-8") as f:
        for record in records:
            # Convert datetime objects to ISO format
            serializable = _make_serializable(record)
            f.write(json.dumps(serializable, ensure_ascii=False) + "\n")
            count += 1
    
    return count


def append_jsonl(file_path: Path | str, record: dict[str, Any]) -> None:
    """
    Append a single record to a JSONL file.
    
    Args:
        file_path: Output file path
        record: Dictionary to append
    """
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    serializable = _make_serializable(record)
    with open(file_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(serializable, ensure_ascii=False) + "\n")


def read_jsonl(file_path: Path | str) -> Generator[dict[str, Any], None, None]:
    """
    Read records from a JSONL file.
    
    Args:
        file_path: Input file path
        
    Yields:
        Dictionary records from the file
    """
    file_path = Path(file_path)
    
    if not file_path.exists():
        return
    
    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse line {line_num} in {file_path}: {e}")


def load_jsonl(file_path: Path | str) -> list[dict[str, Any]]:
    """
    Load all records from a JSONL file into a list.
    
    Args:
        file_path: Input file path
        
    Returns:
        List of dictionary records
    """
    return list(read_jsonl(file_path))


def _make_serializable(obj: Any) -> Any:
    """Convert an object to JSON-serializable form."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, Path):
        return str(obj)
    elif isinstance(obj, dict):
        return {k: _make_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_make_serializable(item) for item in obj]
    elif hasattr(obj, "model_dump"):
        # Pydantic model
        return _make_serializable(obj.model_dump())
    elif hasattr(obj, "__dict__"):
        return _make_serializable(obj.__dict__)
    return obj


def get_file_size_mb(file_path: Path | str) -> float:
    """Get file size in megabytes."""
    return Path(file_path).stat().st_size / (1024 * 1024)


def normalize_url(base_url: str, relative_url: str) -> str:
    """
    Normalize a potentially relative URL against a base URL.
    
    Args:
        base_url: Base URL for resolving relative paths
        relative_url: URL that may be relative
        
    Returns:
        Absolute URL
    """
    from urllib.parse import urljoin, urlparse
    
    # Already absolute
    if relative_url.startswith(("http://", "https://")):
        return relative_url
    
    return urljoin(base_url, relative_url)


def get_url_filename(url: str) -> str:
    """Extract filename from URL."""
    from urllib.parse import urlparse, unquote
    
    parsed = urlparse(url)
    path = unquote(parsed.path)
    
    if path:
        return path.split("/")[-1]
    
    return "unnamed.pdf"


def is_valid_pdf_url(url: str) -> bool:
    """Check if URL appears to be a PDF link."""
    url_lower = url.lower()
    return url_lower.endswith(".pdf") or ".pdf?" in url_lower or "/pdf/" in url_lower
