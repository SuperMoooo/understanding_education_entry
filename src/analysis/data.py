"""Read the clean tables, plus the calculations every question shares.

The notebooks (src/notebooks/) and the dashboard (src/dashboard/) compute everything with the
`analysis` package, so they always show the same numbers. Only data/processed/ is read; to
rebuild it: `uv run pipeline`.
"""

from __future__ import annotations

import pandas as pd

from pipeline import config

PROCESSED_DIR = config.PROCESSED_DIR
SMALL_SAMPLE_MAX_N = config.SMALL_SAMPLE_MAX_N
DEGREES = ["CTeSP", "Licenciatura"]
IPT, POLYTECHNICS = "IPT", "Public polytechnics"  # the two groups of every comparison

# Codes have leading zeros ("0903"): read as text so they are not lost.
CODE_COLUMNS = {
    column: str for column in ("CodigoCurso", "CodigoUnidadeOrganica", "CodigoEstabelecimento")
}

# One course in one InfoCursos edition (the same course repeats across editions).
COURSE_KEY = ["edition", "CodigoUnidadeOrganica", "CodigoCurso"]

# Abbreviations so names fit on chart axes. The order matters: the full names
# ("Escola Superior de Gestão") must be replaced before the generic one.
ABBREVIATIONS = [
    ("Instituto Politécnico", "IP"),
    ("Universidade Politécnica", "UP"),
    ("Escola Superior de Tecnologia", "ES Tecnologia"),
    ("Escola Superior de Gestão", "ES Gestão"),
    ("Escola Superior", "ES"),
]


def load(sheet: str) -> pd.DataFrame:
    """The sheet `sheet` of data/processed/ (the CSV with that name), or an empty table if missing."""
    path = PROCESSED_DIR / f"{sheet}.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, dtype=CODE_COLUMNS)


def weighted_mean(
    table: pd.DataFrame, by: list[str], columns: list[str], weight: str
) -> pd.DataFrame:
    """Mean of each column in `columns`, per group `by`, weighted by the number of students `weight`.

    A plain mean would give a 5-student course the same weight as a 50-student one. Each
    column ignores its own blanks (percentage not published), so the denominator can change
    from column to column. Also returns `n_courses` and the total of students (`weight`).
    """
    rows = []
    for key, group in table.groupby(by):
        # groupby with a list always returns the key as a tuple
        row: dict[str, object] = dict(zip(by, key if isinstance(key, tuple) else (key,), strict=True))
        row["n_courses"] = len(group)
        row[weight] = group[weight].sum()
        for column in columns:
            has_value = group[column].notna() & group[weight].notna() & (group[weight] > 0)
            row[column] = (
                (group.loc[has_value, column] * group.loc[has_value, weight]).sum()
                / group.loc[has_value, weight].sum()
                if has_value.any()
                else None
            )
        rows.append(row)
    return pd.DataFrame(rows, columns=[*by, "n_courses", weight, *columns])


def without_small_samples(table: pd.DataFrame) -> pd.DataFrame:
    """The table without the rows the pipeline flagged as a small sample (n ≤ SMALL_SAMPLE_MAX_N)."""
    if "small_sample" not in table:
        return table
    return table[~table["small_sample"].astype(bool)]


def short_name(names: pd.Series) -> pd.Series:
    """Institution and school names shortened ("Instituto Politécnico de Tomar" -> "IP de Tomar")."""
    for long_name, abbreviation in ABBREVIATIONS:
        names = names.str.replace(long_name, abbreviation, regex=False)
    return names


def value(table: pd.DataFrame, column: str, degree: str, group: str | None = None) -> float | None:
    """The value of `column` in the row of `degree` (and of `group`, if given), or None if none."""
    rows = table["Grau"] == degree
    if group is not None:
        rows &= table["group"] == group
    if not rows.any():
        return None
    found = table.loc[rows, column].iat[0]
    return None if pd.isna(found) else float(found)


def rank_institutions(
    comparison: pd.DataFrame, degree: str, column: str, students_column: str | None = None
) -> pd.DataFrame:
    """The public polytechnics of one degree, from the highest value of `column` to the lowest.

    Adds `name` (shortened to fit a chart), `students` (the number of students the value
    rests on) and `position` (1 = highest value). `students_column` defaults to the table's
    first Numero* column: the comparison tables have only one, the number of students.
    """
    ranked = comparison[comparison["Grau"] == degree].dropna(subset=[column]).copy()
    ranked["name"] = short_name(ranked["Estabelecimento"])
    students_column = students_column or next(c for c in ranked.columns if c.startswith("Numero"))
    ranked["students"] = ranked[students_column]
    ranked["is_institution"] = ranked["is_institution"].astype(bool)
    ranked = ranked.sort_values(column, ascending=False).reset_index(drop=True)
    ranked["position"] = ranked.index + 1
    return ranked


def ipt_position(ranked: pd.DataFrame) -> int | None:
    """The IPT's position (1 = highest value) in a table from `rank_institutions`."""
    ipt_row = ranked[ranked["is_institution"]]
    return int(ipt_row["position"].iat[0]) if len(ipt_row) else None
