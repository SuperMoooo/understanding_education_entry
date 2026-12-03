"""Extract numbers from the DGEEC "Prosseguimento de estudos" (progression to further study)
PDF reports.

The per-institution table lists, for each academic year, one row per public
institution, e.g.  "I. P. de Tomar 99 52% 6% 0% 42%".  The year label is a
merged cell whose text position is unreliable, so the year is assigned by
order: the institution's rows appear in the same order as the years in
"Tabela 1" (national series). The extractor checks that the counts match and
leaves the year empty if they do not, so a layout change is visible.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pdfplumber

from .. import config

# parser -> the columns of its two tables: "institution" (per institution) and "national".
COLUMNS = {
    "dgeec_ctesp": {
        "institution": ["n_graduates", "pct_licenciatura_same_institution",
                        "pct_licenciatura_other_institution", "pct_other_level", "pct_not_found"],
        "national": ["n_graduates", "pct_ctesp", "pct_licenciatura", "pct_integrated_masters",
                     "pct_other_level", "pct_not_found"],
    },
    "dgeec_licenciatura": {
        "institution": ["n_graduates", "pct_further_study_same_institution",
                        "pct_further_study_other_institution", "pct_other_level", "pct_not_found"],
        "national": ["n_graduates", "pct_masters", "pct_doctorate", "pct_specialisation",
                     "pct_other_level", "pct_not_found"],
    },
}

YEAR = r"(\d{4}/\d{4})"  # "2020/2021"
NUMBER = r"(\d{1,3}(?: \d{3})*|\d+)"  # a count, with or without a space for thousands: "5 162" or "5162"
PERCENT = r"(\d+)%"  # "52%"
INSTITUTION_PERCENTAGES = 4  # the per-institution table has 4 % columns after the count


def _pages(path: Path) -> list[str]:
    """The text of every page of a PDF ("" for a page without text)."""
    with pdfplumber.open(path) as pdf:
        return [page.extract_text() or "" for page in pdf.pages]


def _to_int(number: str) -> int:
    """'5 162' -> 5162 (the reports separate thousands with a space)."""
    return int(number.replace(" ", ""))


def _national_table(text: str, n_percentages: int) -> list[tuple[str | int, ...]]:
    """Rows of "Tabela 1" (national series): (year, graduates, % ...), one per year.

    Only the text between "Tabela 1" and "Tabela 2" is searched, so other tables with the
    same shape are not picked up. A row is a whole line: year, count, then n_percentages values.
    """
    start = text.find("Tabela 1")
    if start < 0:
        return []
    end = text.find("Tabela 2", start)
    table = text[start:end if end > 0 else None]
    row_pattern = re.compile(rf"^{YEAR}\s+{NUMBER}" + rf"\s+{PERCENT}" * n_percentages + r"\s*$", re.MULTILINE)
    return [
        (match.group(1), _to_int(match.group(2)), *map(int, match.groups()[2:]))
        for match in row_pattern.finditer(table)
    ]


def extract(path: Path, parser: str, source_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (institution rows, national rows) from one report."""
    columns = COLUMNS[parser]
    pages = _pages(path)
    text = "\n".join(pages)

    national_rows = _national_table(text, len(columns["national"]) - 1)
    years = [str(row[0]) for row in national_rows]
    national = pd.DataFrame(national_rows, columns=["graduation_year", *columns["national"]])

    # the institution's name, its count of graduates, then the percentages
    institution_row = re.compile(
        rf"{config.INSTITUTION_NAME_REGEX}\s+{NUMBER}" + rf"\s+{PERCENT}" * INSTITUTION_PERCENTAGES
    )
    found = []
    for page_number, page in enumerate(pages, 1):
        for line in page.splitlines():
            match = institution_row.search(line)
            if match:
                found.append((page_number, _to_int(match.group(1)), *map(int, match.groups()[1:])))
    institution = pd.DataFrame(found, columns=["page", *columns["institution"]])
    # the year is assigned by order (see the module docstring); only safe if the counts match
    if len(found) == len(years):
        institution.insert(0, "graduation_year", years)
        institution["check"] = ""
    else:
        institution.insert(0, "graduation_year", None)
        institution["check"] = f"{len(found)} rows vs {len(years)} years: confirm in the PDF"
        print(f"  ! {source_id}: {len(found)} institution rows but {len(years)} years in Tabela 1")

    for table in (institution, national):
        table["source"] = source_id
        table["report_latest_year"] = max(years) if years else None
    return institution, national


def combine(frames: list[pd.DataFrame], value_columns: list[str]) -> pd.DataFrame:
    """One row per year, taken from the most recent report. Flags years where
    reports disagree."""
    if not frames:
        return pd.DataFrame()
    all_rows = pd.concat(frames, ignore_index=True).dropna(subset=["graduation_year"])
    all_rows = all_rows.sort_values(["graduation_year", "report_latest_year"])
    newest_per_year = all_rows.groupby("graduation_year").tail(1).copy()
    # reports disagree on a year when any value column has more than one distinct value
    disagree = all_rows.groupby("graduation_year")[value_columns].nunique().gt(1).any(axis=1)
    newest_per_year["reports_disagree"] = newest_per_year["graduation_year"].map(disagree)
    return newest_per_year.reset_index(drop=True)
