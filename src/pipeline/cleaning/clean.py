"""Clean the extracted workbook (data/interim) into the analysis workbook (data/processed).

Every rule is logged (sheet, rule, rows/columns affected) to the sheet `cleaning_log`
so the cleaning can be described and defended in the report.

Rules
  1. Keep only the degrees in scope (CTeSP, Licenciatura); drop master's etc.
  2. Harmonise labels: "Licenciatura 1.º ciclo" -> "Licenciatura", "Publico" -> "Público", ...
  3. Harmonise columns renamed between InfoCursos editions (COLUMN_RENAMES).
  4. Merge sheets that changed name (Idades -> Inscritos por Idade).
  5. Reshape sheets with the year in the column name to long format
     (one row per course x year) and keep the value from the newest edition.
  6. Put percentages/percentiles on a 0-100 scale; values outside the valid range -> empty.
  7. Drop rows where every indicator is empty (InfoCursos suppresses small/new courses),
     and years with 0 enrolled students.
  8. Drop columns that are completely empty; drop exact duplicate rows.
  9. Flag (do not drop) small samples: n <= config.SMALL_SAMPLE_MAX_N -> small_sample = True.
"""

from __future__ import annotations

import re

import pandas as pd

from .. import config
from ..extraction.build import ALL_REPORTS_SUFFIX
from ..extraction.cohort_path import COMPLETION_STUDENTS, NEW_STUDENTS
from ..harmonisation import COLUMN_RENAMES, DEGREE_LABELS, DEGREES_IN_SCOPE, LABEL_FIXES
from .cleaning_log import CleaningLog

SHEET_ALIASES = {"Idades": "Inscritos por Idade"}

# Sheets whose year lives in the column name: {sheet: [(regex, metric name)]},
# e.g. "2019/2020" -> NumeroInscritos for year 2019/2020; "PercentilMedio2021" -> year 2021.
WIDE_SHEETS = {
    "Numero Inscritos": [(r"^(\d{4}/\d{4})$", "NumeroInscritos")],
    "Percentil Entrada": [
        (r"^PercentilMedio(\d{4})$", "PercentilMedio"),
        (r"^NotaIngressoMedia(\d{4})$", "NotaIngressoMedia"),
        (r"^NumeroMatriculadosCNA(\d{4})$", "NumeroMatriculadosCNA"),
    ],
}
# Some editions call the column "NumeroDiplomadosDesempregados (média ...)": any name starting so.
UNEMPLOYED_GRADUATES_PATTERN = r"^NumeroDiplomadosDesempregados"
UNEMPLOYED_GRADUATES = "NumeroDiplomadosDesempregados"

ID_COLUMNS = ["Estabelecimento", "CodigoEstabelecimento", "UnidadeOrganica",
              "CodigoUnidadeOrganica", "Natureza", "TipoEnsino", "NomeCurso", "CodigoCurso", "Grau"]
ALWAYS_DROPPED = ["Observações", "Total"]  # empty notes; "Total" is a sum of a moving window
# one course x year, whatever the edition it came from (rule 5)
COURSE_YEAR_KEY = ["CodigoUnidadeOrganica", "CodigoCurso", "Grau", "year"]
# Student counts: InfoCursos names them Numero*; the cohort path adds its own two.
PROJECT_COUNT_COLUMNS = (NEW_STUDENTS, COMPLETION_STUDENTS)
PERCENTAGE_PREFIXES = ("Percentagem", "Taxa", "pct_")


def _is_count(column: str) -> bool:
    """True for a column that counts students (not an indicator)."""
    return column.startswith("Numero") or column in PROJECT_COUNT_COLUMNS


def _indicator_columns(df: pd.DataFrame) -> list[str]:
    """Numeric columns that are not identifiers nor the edition: the values of the sheet."""
    return [column for column in df.columns
            if column not in ID_COLUMNS and column != "edition"
            and pd.api.types.is_numeric_dtype(df[column])]


def _size_column(df: pd.DataFrame) -> str | None:
    """The column with the number of students: the first count column of the sheet."""
    return next((column for column in df.columns if _is_count(column)), None)


def _harmonise_labels(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 2: the same label written the same way in every edition."""
    for column, mapping in LABEL_FIXES.items():
        if column in df:
            before = df[column].copy()
            df[column] = df[column].replace(mapping)
            log.add(sheet, f"2 harmonise {column}", int((before != df[column]).sum()), str(mapping))
    if "Grau" in df:
        before = df["Grau"].copy()
        df["Grau"] = df["Grau"].replace(DEGREE_LABELS)
        log.add(sheet, "2 harmonise Grau", int((before != df["Grau"]).sum()), str(DEGREE_LABELS))
    return df


def _keep_degrees_in_scope(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 1: only CTeSP and Licenciatura (labels must be harmonised first)."""
    if "Grau" not in df:
        return df
    in_scope = df["Grau"].isin(DEGREES_IN_SCOPE)
    log.add(sheet, "1 out of scope (degree)", int((~in_scope).sum()),
            ", ".join(sorted(df.loc[~in_scope, "Grau"].dropna().unique())))
    return df[in_scope]


def _harmonise_renamed_columns(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 3: one column per indicator, whatever name each edition gave it."""
    renamed = {old: new for old, new in COLUMN_RENAMES.get(sheet, {}).items() if old in df}
    for old, new in renamed.items():
        # an edition fills either the old or the new column: keep whichever has the value
        df[new] = df[new].fillna(df[old]) if new in df else df[old]
        log.add(sheet, "3 harmonise columns", int(df[old].notna().sum()), f"{old} -> {new}")
    df = df.drop(columns=list(renamed))

    unemployed_columns = [column for column in df.columns
                          if re.match(UNEMPLOYED_GRADUATES_PATTERN, column)]
    has_variant_names = len(unemployed_columns) > 1 or (
        len(unemployed_columns) == 1 and unemployed_columns[0] != UNEMPLOYED_GRADUATES
    )
    if has_variant_names:
        # the first non-empty value across the variants, row by row
        df[UNEMPLOYED_GRADUATES] = df[unemployed_columns].bfill(axis=1).iloc[:, 0]
        df = df.drop(columns=[column for column in unemployed_columns if column != UNEMPLOYED_GRADUATES])
        log.add(sheet, "3 harmonise columns", len(unemployed_columns),
                "NumeroDiplomadosDesempregados (média ...) -> NumeroDiplomadosDesempregados")
    return df


def _to_long(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 5: wide year columns -> one row per course x year; the newest edition wins.

    Each edition repeats the last few years, so the same course x year appears in several
    editions; the newest one has the most up-to-date (sometimes corrected) value.
    """
    metrics = []
    for pattern, metric in WIDE_SHEETS[sheet]:
        year_columns = [column for column in df.columns if re.match(pattern, column)]
        if not year_columns:
            continue
        long = df.melt(id_vars=["edition", *[c for c in ID_COLUMNS if c in df]], value_vars=year_columns,
                       var_name="year", value_name=metric).dropna(subset=[metric])
        long["year"] = long["year"].str.extract(pattern, expand=False)
        metrics.append(long)
    if not metrics:
        return df
    merged = metrics[0]
    for metric in metrics[1:]:
        merged = merged.merge(metric, on=[*merged.columns.intersection(metric.columns)], how="outer")
    rows_before = len(merged)
    merged = merged.sort_values("edition").groupby(COURSE_YEAR_KEY, as_index=False, dropna=False).last()
    log.add(sheet, "5 long format (course x year)", rows_before - len(merged),
            "rows repeated across editions removed; the newest edition is kept")
    return merged.rename(columns={"edition": "source_edition"})


def _drop_years_without_students(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 7: a year with 0 enrolled means the course did not exist yet (or had closed)."""
    if "NumeroInscritos" not in df:
        return df
    no_students = df["NumeroInscritos"] == 0
    log.add(sheet, "7 years with 0 enrolled (course did not exist yet)", int(no_students.sum()))
    return df[~no_students]


def _scale(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 6: percentiles come as 0-1 in the source -> 0-100, like the percentages.
    Values outside the valid range are source errors: set to empty and logged."""
    for column in [c for c in df.columns if c.startswith("PercentilMedio")]:
        invalid = df[column].notna() & ~df[column].between(0, 1)
        log.add(sheet, "6 invalid value -> empty", int(invalid.sum()), f"{column} outside 0-1")
        df.loc[invalid, column] = None
        df[column] = df[column] * 100
        log.add(sheet, "6 scale 0-1 -> 0-100", int(df[column].notna().sum()), column)
    for column in [c for c in df.columns if c.startswith(PERCENTAGE_PREFIXES)]:
        invalid = df[column].notna() & ~df[column].between(0, 100)
        log.add(sheet, "6 invalid value -> empty", int(invalid.sum()), f"{column} outside 0-100")
        df.loc[invalid, column] = None
    return df


def _drop_suppressed_rows(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 7: rows whose every indicator is empty (InfoCursos hides small or new courses).

    The student counts are left out of the test: a suppressed row can still have them.
    """
    indicators = [column for column in _indicator_columns(df) if not _is_count(column)]
    if not indicators:
        return df
    suppressed = df[indicators].isna().all(axis=1)
    log.add(sheet, "7 no indicators (suppressed at source)", int(suppressed.sum()))
    return df[~suppressed]


def _drop_empty_columns_and_duplicates(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 8: columns with no value at all, and rows repeated exactly."""
    empty_columns = [column for column in df.columns
                     if column in ALWAYS_DROPPED or df[column].isna().all()]
    log.add(sheet, "8 empty/removed columns", len(empty_columns), ", ".join(empty_columns))
    df = df.drop(columns=empty_columns)
    rows_before = len(df)
    df = df.drop_duplicates()
    log.add(sheet, "8 duplicate rows", rows_before - len(df))
    return df


def _flag_small_samples(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 9: small_sample = few students. Flagged, not dropped, so no course disappears."""
    size_column = _size_column(df)
    if size_column:
        df["small_sample"] = df[size_column] <= config.SMALL_SAMPLE_MAX_N
        log.add(sheet, f"9 flag n <= {config.SMALL_SAMPLE_MAX_N}", int(df["small_sample"].sum()),
                f"column {size_column}; not removed")
    return df


def clean_infocursos(name: str, df: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    """Apply the cleaning rules to one InfoCursos sheet (ic_<sheet>), in the order that works.

    The order matters: labels are harmonised before filtering by degree, and wide sheets
    are reshaped before rescaling, so the year columns are already gone.
    """
    sheet = name.removeprefix("ic_")
    df = df.copy()
    df = _harmonise_labels(df, sheet, log)
    df = _keep_degrees_in_scope(df, sheet, log)
    df = _harmonise_renamed_columns(df, sheet, log)
    if sheet in WIDE_SHEETS:
        df = _to_long(df, sheet, log)
        df = _drop_years_without_students(df, sheet, log)
    df = _scale(df, sheet, log)
    df = _drop_suppressed_rows(df, sheet, log)
    df = _drop_empty_columns_and_duplicates(df, sheet, log)
    df = _flag_small_samples(df, sheet, log)
    return df.reset_index(drop=True)


def clean_dgeec(name: str, df: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    """Clean one DGEEC sheet: drop working columns and flag years with few graduates."""
    df = df.copy()
    # "page" only helped to check the PDF; "check" is dropped only when nothing is flagged
    working_columns = [column for column in ("page", "check")
                       if column in df and (column == "page" or df[column].isna().all())]
    df = df.drop(columns=working_columns)
    if "n_graduates" in df:
        df["small_sample"] = df["n_graduates"] <= config.SMALL_SAMPLE_MAX_N
        log.add(name, f"9 flag n <= {config.SMALL_SAMPLE_MAX_N}", int(df["small_sample"].sum()))
    if "graduation_year" in df:
        year_unknown = df["graduation_year"].isna()
        log.add(name, "year to confirm in the PDF", int(year_unknown.sum()))
    return df


def clean_sheets(sheets: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Clean every sheet of the interim workbook; adds the `cleaning_log` sheet."""
    log = CleaningLog()
    # rule 4: merge renamed sheets before cleaning, so they get the same rules
    for old, new in SHEET_ALIASES.items():
        old_sheet, new_sheet = f"ic_{old}", f"ic_{new}"
        if old_sheet in sheets:
            sheets[new_sheet] = pd.concat([sheets.pop(old_sheet), sheets.get(new_sheet)], ignore_index=True)
            log.add(new, "4 merge renamed sheet", 1, f"{old} -> {new}")

    cleaned: dict[str, pd.DataFrame] = {}
    for name, df in sheets.items():
        if name.startswith("ic_cmp_"):
            # already aggregated by the extraction: only labels and degree scope need fixing
            comparison = _harmonise_labels(df.copy(), name, log)
            cleaned[name] = _keep_degrees_in_scope(comparison, name, log).reset_index(drop=True)
        elif name.startswith("ic_"):
            cleaned[name] = clean_infocursos(name, df, log)
        elif name.startswith("dg_") and not name.endswith(ALL_REPORTS_SUFFIX):
            cleaned[name] = clean_dgeec(name, df, log)
        elif name == "manifest":
            cleaned[name] = df
        # dg_*_all_reports is an audit sheet: stays in data/interim only
    cleaned["cleaning_log"] = log.frame()
    return cleaned
