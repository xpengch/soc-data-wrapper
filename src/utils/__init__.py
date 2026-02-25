"""Utility functions for the SoC Data Cleaning Tool."""

import os
import logging
from typing import Any, Dict
from pathlib import Path
import yaml


def setup_logging(
    log_level: str = "INFO",
    log_file: str = None,
    log_format: str = None
) -> logging.Logger:
    """
    Set up logging configuration.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional log file path
        log_format: Optional custom log format

    Returns:
        Configured logger instance
    """
    if log_format is None:
        log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # Create logger
    logger = logging.getLogger("soc_data")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Clear existing handlers
    logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter(log_format))
    logger.addHandler(console_handler)

    # File handler (if specified)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setFormatter(logging.Formatter(log_format))
        logger.addHandler(file_handler)

    return logger


def load_yaml_config(config_path: str) -> Dict[str, Any]:
    """
    Load YAML configuration file.

    Args:
        config_path: Path to YAML file

    Returns:
        Configuration dictionary
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def save_yaml_config(config: Dict[str, Any], output_path: str):
    """
    Save configuration to YAML file.

    Args:
        config: Configuration dictionary
        output_path: Output file path
    """
    with open(output_path, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False, allow_unicode=True)


def validate_config(config: Dict[str, Any]) -> tuple[bool, list[str]]:
    """
    Validate configuration dictionary.

    Args:
        config: Configuration dictionary

    Returns:
        Tuple of (is_valid, error_messages)
    """
    errors = []

    # Check required sections
    required_sections = ['database', 'etl', 'embedding']
    for section in required_sections:
        if section not in config:
            errors.append(f"Missing required section: {section}")

    # Check database configuration
    if 'database' in config:
        db_config = config['database']

        if 'postgres' not in db_config and 'neo4j' not in db_config:
            errors.append("At least one database (postgres or neo4j) must be configured")

        # Validate PostgreSQL config
        if 'postgres' in db_config:
            pg = db_config['postgres']
            if pg.get('enabled', True):
                required_fields = ['host', 'port', 'database', 'user']
                for field in required_fields:
                    if field not in pg:
                        errors.append(f"PostgreSQL missing required field: {field}")

        # Validate Neo4j config
        if 'neo4j' in db_config:
            neo = db_config['neo4j']
            if neo.get('enabled', True):
                required_fields = ['uri', 'user']
                for field in required_fields:
                    if field not in neo:
                        errors.append(f"Neo4j missing required field: {field}")

    return len(errors) == 0, errors


def format_size(size_bytes: int) -> str:
    """
    Format byte size to human readable string.

    Args:
        size_bytes: Size in bytes

    Returns:
        Formatted string (e.g., "1.5 MB")
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def format_time(seconds: float) -> str:
    """
    Format seconds to human readable string.

    Args:
        seconds: Time in seconds

    Returns:
        Formatted string (e.g., "1h 23m 45s")
    """
    if seconds < 60:
        return f"{seconds:.1f}s"

    minutes = int(seconds // 60)
    seconds = seconds % 60

    if minutes < 60:
        return f"{minutes}m {seconds:.0f}s"

    hours = minutes // 60
    minutes = minutes % 60

    return f"{hours}h {minutes}m"


def create_progress_bar(total: int, description: str = "Processing"):
    """
    Create a progress bar for terminal output.

    Args:
        total: Total number of items
        description: Description text

    Returns:
        Progress bar object
    """
    try:
        from tqdm import tqdm
        return tqdm(total=total, desc=description)
    except ImportError:
        # Fallback to simple counter
        return SimpleProgress(total, description)


class SimpleProgress:
    """Simple progress counter when tqdm is not available."""

    def __init__(self, total: int, description: str):
        self.total = total
        self.description = description
        self.current = 0
        self.last_percent = -1

    def update(self, n: int = 1):
        """Update progress by n steps."""
        self.current += n
        percent = int(self.current * 100 / self.total)

        if percent > self.last_percent:
            print(f"\r{self.description}: {percent}% ({self.current}/{self.total})", end="")
            self.last_percent = percent

        if self.current >= self.total:
            print()  # New line when complete

    def close(self):
        """Close progress bar."""
        if self.current < self.total:
            self.update(self.total - self.current)


def ensure_dir(path: str) -> Path:
    """
    Ensure directory exists, create if not.

    Args:
        path: Directory path

    Returns:
        Path object
    """
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_file_hash(file_path: str) -> str:
    """
    Get MD5 hash of a file.

    Args:
        file_path: Path to file

    Returns:
        Hex digest of MD5 hash
    """
    import hashlib

    md5 = hashlib.md5()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b""):
            md5.update(chunk)

    return md5.hexdigest()


def batch_iterable(iterable, batch_size: int):
    """
    Split iterable into batches.

    Args:
        iterable: Input iterable
        batch_size: Size of each batch

    Yields:
        Batches of items
    """
    batch = []
    for item in iterable:
        batch.append(item)
        if len(batch) >= batch_size:
            yield batch
            batch = []

    if batch:
        yield batch


__all__ = [
    "setup_logging",
    "load_yaml_config",
    "save_yaml_config",
    "validate_config",
    "format_size",
    "format_time",
    "create_progress_bar",
    "ensure_dir",
    "get_file_hash",
    "batch_iterable",
]
