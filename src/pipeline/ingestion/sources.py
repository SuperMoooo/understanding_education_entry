"""The list of sources to download: sources.csv, edited by hand.

sources.csv columns:
  id            unique name; files are saved under data/raw/<id>/
  enabled       1 = fetch, 0 = skip
  kind          file  -> download `url` as-is
                index -> download the HTML at `url`, find links matching
                         `link_pattern` (regex) and download those
  parser        which extractor reads the file (see pipeline/extraction/build.py), or none
  url           base link
  link_pattern  (index only) regex for the links; group 1 is used to sort
  select        (index only) all | latest
  description   free text
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .. import config

ENABLED_VALUES = {"1", "true", "True", "yes"}


@dataclass
class Source:
    """One row of sources.csv."""

    id: str
    enabled: bool
    kind: str
    parser: str
    url: str
    link_pattern: str
    select: str
    description: str


def load_sources(path: Path = config.SOURCES_CSV) -> list[Source]:
    """Read sources.csv, filling the defaults of empty optional columns.

    Raises ValueError if two rows share an id (their files would overwrite each other).
    """
    with open(path, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    sources = [
        Source(
            id=row["id"].strip(),
            enabled=row.get("enabled", "1").strip() in ENABLED_VALUES,
            kind=(row.get("kind") or "file").strip(),
            parser=(row.get("parser") or "none").strip() or "none",
            url=row["url"].strip(),
            link_pattern=(row.get("link_pattern") or "").strip(),
            select=(row.get("select") or "all").strip() or "all",
            description=(row.get("description") or "").strip(),
        )
        for row in rows
    ]
    ids = [source.id for source in sources]
    duplicate_ids = {source_id for source_id in ids if ids.count(source_id) > 1}
    if duplicate_ids:
        raise ValueError(f"Duplicate ids in sources.csv: {sorted(duplicate_ids)}")
    return sources
