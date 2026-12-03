"""Run the data pipeline: ingestion -> extraction -> cleaning.

From the project root:

uv run pipeline                       all three stages (ingestion downloads new files only)
uv run pipeline ingest                1. download sources        -> data/raw/
uv run pipeline extract               2. extract IPT rows        -> data/interim/
uv run pipeline clean                 3. clean for analysis      -> data/processed/
uv run pipeline ingest --force        re-download everything
uv run pipeline ingest --only infocursos dgeec_ctesp_2020_21

`uv run python -m pipeline ...` does the same.
"""

from __future__ import annotations

import argparse

from . import config, workbook
from .cleaning import clean_sheets
from .extraction import build_sheets
from .ingestion import fetch_all

STAGES = ["all", "ingest", "extract", "clean"]


def run_ingestion(force: bool, only: list[str] | None) -> None:
    """Stage 1: download the enabled sources of sources.csv to data/raw/."""
    fetch_all(force=force, only=only)


def run_extraction() -> None:
    """Stage 2: read data/raw/ (through data/manifest.csv) and write data/interim/."""
    workbook.write(build_sheets(), config.INTERIM_XLSX)


def run_cleaning() -> None:
    """Stage 3: clean the interim workbook and write data/processed/."""
    workbook.write(clean_sheets(workbook.read(config.INTERIM_XLSX)), config.PROCESSED_XLSX)


def main() -> None:
    """Run the stage named on the command line (all three by default)."""
    parser = argparse.ArgumentParser(prog="pipeline")
    parser.add_argument("stage", nargs="?", default="all", choices=STAGES)
    parser.add_argument("--force", action="store_true", help="re-download files already on disk")
    parser.add_argument("--only", nargs="+", help="source ids from sources.csv")
    arguments = parser.parse_args()

    # Each stage reads what the previous one wrote: extraction finds the downloaded files
    # through data/manifest.csv, and cleaning reads the workbook extraction wrote.
    if arguments.stage in ("all", "ingest"):
        run_ingestion(arguments.force, arguments.only)
    if arguments.stage in ("all", "extract"):
        run_extraction()
    if arguments.stage in ("all", "clean"):
        run_cleaning()


if __name__ == "__main__":
    main()
