"""Read InfoCursos yearly workbooks (Infocursos_YYYY.xlsx).

Every data sheet has a few title rows and then a header row that starts with
"Estabelecimento". The header row is detected instead of hard-coded so older
and future editions still work. Codes are kept as text (leading zeros).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .. import config

TEXT_COLUMN_PREFIXES = ("Codigo",)
TEXT_COLUMNS = {
    "Estabelecimento", "UnidadeOrganica", "Natureza", "TipoEnsino", "NomeCurso", "Grau",
    "AnosInscritosPrimeiroAnoPrimeiraVez", "AnoInscritosPrimeiroAnoPrimeiraVez", "AnoLetivo",
    "AnosLetivosDiplomados", "Fonte", "AmostraAceite", "DuracaoCurso",
}
HEADER_SEARCH_ROWS = 15  # the header row is always within the first rows of a sheet
# A column becomes numeric only if at least 90 % of its values parse as numbers; otherwise it
# holds labels such as "2019/20" and a few stray numbers must not turn the rest into blanks.
MIN_NUMERIC_SHARE = 0.9


def edition_of(path: Path) -> int | None:
    """The edition year in the file name (Infocursos_2026.xlsx -> 2026)."""
    match = re.search(r"(\d{4})", path.stem)
    return int(match.group(1)) if match else None


def _header_row(raw: pd.DataFrame) -> int | None:
    """Index of the row that holds the column names (it contains "Estabelecimento")."""
    for row in range(min(HEADER_SEARCH_ROWS, len(raw))):
        if "Estabelecimento" in raw.iloc[row].astype(str).str.strip().tolist():
            return row
    return None


def read_workbook(path: Path) -> dict[str, pd.DataFrame]:
    """Return {sheet_name: tidy DataFrame} for every data sheet in one edition."""
    sheets: dict[str, pd.DataFrame] = {}
    raw_sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=str)
    for name, raw in raw_sheets.items():
        header = _header_row(raw)
        if header is None:
            continue  # e.g. "Nota Técnica"
        sheet = raw.iloc[header + 1:].copy()
        sheet.columns = [str(column).strip() for column in raw.iloc[header]]
        sheet = sheet.loc[:, [column for column in sheet.columns if column and column != "nan"]]
        sheet = sheet.dropna(how="all")
        sheet = sheet[sheet["Estabelecimento"].notna()]  # drops footnotes below the table
        for column in sheet.columns:
            if column in TEXT_COLUMNS or column.startswith(TEXT_COLUMN_PREFIXES):
                sheet[column] = sheet[column].str.strip()
                continue
            as_numbers = pd.to_numeric(sheet[column], errors="coerce")
            if as_numbers.notna().sum() >= sheet[column].notna().sum() * MIN_NUMERIC_SHARE:
                sheet[column] = as_numbers
        sheet.insert(0, "edition", edition_of(path))
        sheets[name.strip()] = sheet.reset_index(drop=True)
    return sheets


def is_institution(df: pd.DataFrame) -> pd.Series:
    """True for the rows of the institution (by code, or by name for editions without code)."""
    by_code = df.get("CodigoEstabelecimento", pd.Series("", index=df.index)).astype(str).str.strip()
    by_name = df["Estabelecimento"].astype(str).str.contains(config.INSTITUTION_NAME_REGEX, regex=True)
    return (by_code == config.INSTITUTION_CODE) | by_name


def _first_column(df: pd.DataFrame, prefix: str) -> str | None:
    """The first column whose name starts with `prefix`."""
    return next((column for column in df.columns if column.startswith(prefix)), None)


def peer_comparison(df: pd.DataFrame) -> pd.DataFrame | None:
    """Weighted averages of the 'Percentagem*' columns by institution and degree,
    for public polytechnics. Weight = the first 'Numero*' column of the sheet."""
    percentage_columns = [column for column in df.columns if column.startswith("Percentagem")]
    weight = _first_column(df, "Numero")
    if not percentage_columns or weight is None:
        return None
    peers = df[
        (df.get("TipoEnsino") == config.PEER_TEACHING_TYPE)
        & (df.get("Natureza") == config.PEER_SECTOR)
        & (df["Grau"].isin(config.COMPARED_DEGREE_LABELS))
    ].copy()
    if peers.empty:
        return None
    peers = peers[peers[weight].notna() & (peers[weight] > 0)]
    rows = []
    for (institution, degree), courses in peers.groupby(["Estabelecimento", "Grau"]):
        row = {"edition": courses["edition"].iat[0], "Estabelecimento": institution, "Grau": degree,
               "n_courses": len(courses), weight: courses[weight].sum()}
        for column in percentage_columns:
            # each % ignores the courses where it was not published
            is_published = courses[column].notna()
            row[column] = (
                (courses.loc[is_published, column] * courses.loc[is_published, weight]).sum()
                / courses.loc[is_published, weight].sum()
                if is_published.any()
                else None
            )
        rows.append(row)
    comparison = pd.DataFrame(rows)
    comparison["is_institution"] = comparison["Estabelecimento"].str.contains(
        config.INSTITUTION_NAME_REGEX
    )
    return comparison.sort_values(["Grau", "Estabelecimento"]).reset_index(drop=True)
