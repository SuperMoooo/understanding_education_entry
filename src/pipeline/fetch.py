"""Download every enabled source listed in sources.csv.

sources.csv columns:
  id            unique name; files are saved under data/raw/<id>/
  enabled       1 = fetch, 0 = skip
  kind          file  -> download `url` as-is
                index -> download the HTML at `url`, find links matching
                         `link_pattern` (regex) and download those
  parser        which extractor reads the file (see pipeline/build.py), or none
  url           base link
  link_pattern  (index only) regex for the links; group 1 is used to sort
  select        (index only) all | latest
  description   free text
"""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
import truststore

from . import config

truststore.inject_into_ssl()  # use the OS certificate store (needed on some Windows setups)

CONTENT_EXT = {
    "application/pdf": ".pdf",
    "text/html": ".html",
    "text/csv": ".csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
}
DOWNLOAD_TIMEOUT_SECONDS = 120  # the InfoCursos workbooks are tens of MB
INDEX_PAGE_TIMEOUT_SECONDS = 60
HASH_CHUNK_BYTES = 1 << 20  # hash 1 MiB at a time, so a large file is never fully in memory
ENABLED_VALUES = {"1", "true", "True", "yes"}
MANIFEST_FIELDS = ["source_id", "url", "local_path", "downloaded_at", "sha256", "bytes"]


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


@dataclass
class Downloaded:
    """A file on disk for a source; `cached` = it was already there and was not downloaded again."""

    source_id: str
    parser: str
    url: str
    path: Path
    sha256: str
    bytes: int
    downloaded_at: str
    cached: bool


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


def _session() -> requests.Session:
    """An HTTP session that identifies the project in its User-Agent."""
    session = requests.Session()
    session.headers["User-Agent"] = config.USER_AGENT
    return session


def _extension_for(response: requests.Response, url: str) -> str:
    """The file extension to save a download with.

    The DGEEC links (".../api/ficheiros/<id>") have no extension, so it comes from the
    file name the server suggests, else from the content type, else from the URL.
    """
    content_disposition = response.headers.get("Content-Disposition", "")
    # filename=report.pdf or filename="report.pdf"; stops at a quote or a semicolon
    suggested_name = re.search(r'filename="?([^";]+)"?', content_disposition)
    if suggested_name:
        return Path(suggested_name.group(1)).suffix.lower()
    content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if content_type in CONTENT_EXT:
        return CONTENT_EXT[content_type]
    return Path(url.split("?")[0]).suffix.lower() or ".bin"


def _sha256(path: Path) -> str:
    """The SHA-256 of a file, recorded in the manifest to prove which version was used."""
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(session, source: Source, url: str, stem: str, force: bool) -> Downloaded:
    """Save `url` as data/raw/<source id>/<stem>.<ext>, unless it is already there.

    With force=True the old copy is replaced. The extension is only known after the
    download, so an existing file is found by its stem, whatever its extension.
    """
    folder = config.RAW_DIR / source.id
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(folder.glob(f"{stem}.*"))
    if existing and not force:
        path = existing[0]
        return Downloaded(source.id, source.parser, url, path, _sha256(path), path.stat().st_size,
                          "", cached=True)
    response = session.get(url, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    path = folder / f"{stem}{_extension_for(response, url)}"
    for old_copy in existing:
        old_copy.unlink()
    path.write_bytes(response.content)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return Downloaded(source.id, source.parser, url, path, _sha256(path), len(response.content), now,
                      cached=False)


def _index_links(session, source: Source) -> list[tuple[str, str]]:
    """Return [(absolute_url, stem)] for links on the index page matching link_pattern.

    Sorted by the pattern's group 1 (the year, for InfoCursos), so select=latest takes the last.
    """
    if not source.link_pattern:
        raise ValueError(f"{source.id}: kind=index needs link_pattern")
    page = session.get(source.url, timeout=INDEX_PAGE_TIMEOUT_SECONDS)
    page.raise_for_status()
    # every href value, quoted with " or ' or not quoted at all
    hrefs = re.findall(r"""href\s*=\s*["']?([^"' >]+)""", page.text, flags=re.I)
    link_pattern = re.compile(source.link_pattern)
    # keyed by the sort key: a file linked twice on the page is downloaded once
    links_by_key: dict[str, tuple[str, str]] = {}
    for href in hrefs:
        match = link_pattern.search(href)
        if match:
            sort_key = match.group(1) if match.groups() else match.group(0)
            links_by_key[sort_key] = (urljoin(source.url, href), Path(href.split("?")[0]).stem)
    if not links_by_key:
        raise RuntimeError(f"{source.id}: no links matched {source.link_pattern!r} on {source.url}")
    sort_keys = sorted(links_by_key)
    if source.select == "latest":
        sort_keys = sort_keys[-1:]
    return [links_by_key[sort_key] for sort_key in sort_keys]


def fetch_all(force: bool = False, only: list[str] | None = None) -> list[Downloaded]:
    """Download all enabled sources (skips files already on disk unless force=True)."""
    session = _session()
    downloads: list[Downloaded] = []
    for source in load_sources():
        if not source.enabled or (only and source.id not in only):
            continue
        try:
            if source.kind == "file":
                targets = [(source.url, source.id)]
            elif source.kind == "index":
                targets = _index_links(session, source)
            else:
                raise ValueError(f"unknown kind {source.kind!r}")
            for url, stem in targets:
                download = _download(session, source, url, stem, force)
                downloads.append(download)
                print(f"[{'cache' if download.cached else 'get  '}] {source.id}: {download.path.name}")
        except Exception as error:  # one broken source must not stop the others; reported here
            print(f"[FAIL ] {source.id}: {error}")
    _write_manifest(downloads)
    return downloads


def _write_manifest(downloads: list[Downloaded]) -> None:
    """data/manifest.csv: one row per local file (url, date, sha256), merged with previous runs.

    A cached file keeps the download date from the run that really downloaded it.
    """
    rows_by_path: dict[str, dict] = {}
    if config.MANIFEST_CSV.exists():
        with open(config.MANIFEST_CSV, encoding="utf-8", newline="") as file:
            rows_by_path = {row["local_path"]: row for row in csv.DictReader(file)}
    for download in downloads:
        relative_path = download.path.relative_to(config.ROOT).as_posix()
        previous_row = rows_by_path.get(relative_path, {})
        rows_by_path[relative_path] = {
            "source_id": download.source_id,
            "url": download.url,
            "local_path": relative_path,
            "downloaded_at": download.downloaded_at or previous_row.get("downloaded_at", ""),
            "sha256": download.sha256,
            "bytes": download.bytes,
        }
    config.MANIFEST_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(config.MANIFEST_CSV, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for relative_path in sorted(rows_by_path):
            writer.writerow(rows_by_path[relative_path])
