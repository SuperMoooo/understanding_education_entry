"""Stage 1, ingestion: download the sources listed in sources.csv to data/raw/."""

from .fetch import fetch_all

__all__ = ["fetch_all"]
