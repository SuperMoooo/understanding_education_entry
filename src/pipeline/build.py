"""Turn the downloaded files into one Excel workbook for the institution.

Sheets (prefix ic_ = InfoCursos, dg_ = DGEEC):
  ic_<sheet>             institution rows of every InfoCursos sheet, all editions
  ic_cmp_<sheet>         latest edition: weighted % by public polytechnic x degree
  ic_Percurso Coorte     one entry cohort followed course by course (situation after year 1
                         + conclusion), every public polytechnic: see percurso.py
  dg_ctesp_ipt           CTeSP graduates' situation next year, institution, one row/year
  dg_ctesp_nacional      same, national
  dg_lic_ipt / dg_lic_nacional   licenciatura graduates (for comparison)
  dg_*_todas             every row from every report (to audit overlaps)
  fontes                 data/manifest.csv
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import pandas as pd

from . import config, extract_dgeec, extract_infocursos, percurso
from .fetch import load_sources

# Excel refuses these characters in sheet names and cuts names at 31 characters.
FORBIDDEN_IN_SHEET_NAME = "[]:*?/\\"
MAX_SHEET_NAME_LENGTH = 31
CODE_COLUMNS = ("CodigoEstabelecimento", "CodigoUnidadeOrganica", "CodigoCurso")

# DGEEC parser -> the short degree name used in its sheet names (dg_ctesp_ipt, dg_lic_ipt, ...)
DGEEC_SHEET_DEGREE = {"dgeec_ctesp": "ctesp", "dgeec_licenciatura": "lic"}


def _files_by_parser() -> dict[str, list[tuple[str, Path]]]:
    """Map parser -> [(source_id, path)] using sources.csv + data/manifest.csv."""
    parser_by_source = {
        source.id: source.parser for source in load_sources() if source.enabled
    }
    files_by_parser: dict[str, list] = defaultdict(list)
    if not config.MANIFEST_CSV.exists():
        raise FileNotFoundError("data/manifest.csv missing: run the fetch step first")
    with open(config.MANIFEST_CSV, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            parser = parser_by_source.get(row["source_id"])
            path = config.ROOT / row["local_path"]
            if parser and parser != "none" and path.exists():
                files_by_parser[parser].append((row["source_id"], path))
    return files_by_parser


def _sheet_name(name: str) -> str:
    """`name` made valid as an Excel sheet name."""
    cleaned = "".join("_" if char in FORBIDDEN_IN_SHEET_NAME else char for char in name)
    return cleaned[:MAX_SHEET_NAME_LENGTH]


def _infocursos_sheets(files: list[tuple[str, Path]]) -> dict[str, pd.DataFrame]:
    """The ic_ sheets: institution rows per sheet, peer comparison and the cohort path."""
    institution_rows: dict[str, list[pd.DataFrame]] = defaultdict(list)
    # every institution, but only for the sheets the cohort path needs (the rest is big)
    all_institutions: dict[str, list[pd.DataFrame]] = defaultdict(list)
    latest_workbook: dict[str, pd.DataFrame] = {}
    latest_edition = -1
    # sorted by path = by year, because files are named Infocursos_<year>.xlsx
    for _source_id, path in sorted(files, key=lambda file: str(file[1])):
        if path.suffix.lower() != ".xlsx":
            continue
        print(f"  infocursos: {path.name}")
        workbook = extract_infocursos.read_workbook(path)
        edition = extract_infocursos.edition_of(path) or 0
        for name, sheet in workbook.items():
            institution_rows[name].append(
                sheet[extract_infocursos.is_institution(sheet)]
            )
            if name in percurso.SHEETS:
                all_institutions[name].append(sheet)
        if edition > latest_edition:
            latest_edition, latest_workbook = edition, workbook

    sheets = {
        _sheet_name(f"ic_{name}"): pd.concat(frames, ignore_index=True)
        for name, frames in institution_rows.items()
    }
    # the comparison with other polytechnics uses the latest edition only
    for name, sheet in latest_workbook.items():
        comparison = extract_infocursos.peer_comparison(sheet)
        if comparison is not None:
            sheets[_sheet_name(f"ic_cmp_{name}")] = comparison
    cohort_path = percurso.build(all_institutions)
    if cohort_path is not None:
        sheets["ic_Percurso Coorte"] = cohort_path
    return sheets


def _dgeec_sheets(
    files_by_parser: dict[str, list[tuple[str, Path]]],
) -> dict[str, pd.DataFrame]:
    """The dg_ sheets: institution and national rows of the DGEEC reports, per degree."""
    sheets: dict[str, pd.DataFrame] = {}
    for parser, degree in DGEEC_SHEET_DEGREE.items():
        institution_frames, national_frames = [], []
        for source_id, path in files_by_parser.get(parser, []):
            print(f"  {parser}: {source_id}")
            institution, national = extract_dgeec.extract(path, parser, source_id)
            institution_frames.append(institution)
            national_frames.append(national)
        if not institution_frames:
            continue
        columns = extract_dgeec.COLUMNS[parser]
        sheets[f"dg_{degree}_ipt"] = extract_dgeec.combine(
            institution_frames, columns["ies"]
        )
        sheets[f"dg_{degree}_nacional"] = extract_dgeec.combine(
            national_frames, columns["nacional"]
        )
        sheets[f"dg_{degree}_ipt_todas"] = pd.concat(
            institution_frames, ignore_index=True
        )
    return sheets


def build() -> dict[str, pd.DataFrame]:
    """Every sheet of the interim workbook, from the files listed in data/manifest.csv."""
    files_by_parser = _files_by_parser()
    sheets = {
        **_infocursos_sheets(files_by_parser.get("infocursos", [])),
        **_dgeec_sheets(files_by_parser),
    }
    sheets["fontes"] = pd.read_csv(config.MANIFEST_CSV, dtype=str)
    return sheets


def write(sheets: dict[str, pd.DataFrame], xlsx: Path | None = None) -> None:
    """Write sheets to an Excel workbook plus one CSV per sheet in the same folder."""
    xlsx = xlsx or config.INTERIM_XLSX
    xlsx.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(xlsx, engine="openpyxl") as excel:
        for name, sheet in sheets.items():
            sheet.to_excel(excel, sheet_name=name, index=False)
    for name, sheet in sheets.items():
        sheet.to_csv(xlsx.parent / f"{name}.csv", index=False, encoding="utf-8")
    print(f"wrote {xlsx.relative_to(config.ROOT)} ({len(sheets)} sheets) + CSVs")


def read(xlsx: Path | None = None) -> dict[str, pd.DataFrame]:
    """Read a workbook written by `write` (codes kept as text, so leading zeros survive)."""
    xlsx = xlsx or config.INTERIM_XLSX
    return pd.read_excel(
        xlsx, sheet_name=None, dtype={column: str for column in CODE_COLUMNS}
    )
