"""Stage 3, cleaning: apply the logged cleaning rules (data/interim/ -> data/processed/)."""

from .clean import clean_sheets

__all__ = ["clean_sheets"]
