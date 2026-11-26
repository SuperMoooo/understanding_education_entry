"""Clean the extracted workbook (data/interim) into the analysis workbook (data/processed).

Every rule is logged (sheet, rule, rows/columns affected) to the sheet `limpeza_log`
so the cleaning can be described and defended in the report.

Rules
  1. Keep only the degrees in scope (CTeSP, Licenciatura); drop master's etc.
  2. Harmonise labels: "Licenciatura 1.º ciclo" -> "Licenciatura".
  3. Harmonise columns renamed between InfoCursos editions (RENAMES below).
  4. Merge sheets that changed name (Idades -> Inscritos por Idade).
  5. Reshape sheets with the year in the column name to long format
     (one row per course x year) and keep the value from the newest edition.
  6. Put percentages/percentiles on a 0-100 scale.
  7. Drop rows where every indicator is empty (InfoCursos suppresses small/new courses).
  8. Drop columns that are completely empty; drop exact duplicate rows.
  9. Flag (do not drop) small samples: n <= config.MAX_N_PEQUENA -> amostra_pequena = True.
"""

from __future__ import annotations

import re

import pandas as pd

from . import config

GRAU_MAP = {"Licenciatura 1.º ciclo": "Licenciatura"}
# older editions write some labels without accents
LABEL_MAP = {
    "Natureza": {"Publico": "Público", "Privado": "Privado"},
    "TipoEnsino": {"Politecnico": "Politécnico", "Universitario": "Universitário"},
}
GRAUS_OK = {"CTeSP", "Licenciatura"}

# old name -> current name (InfoCursos editions up to 2021 used the old names)
RENAMES = {
    "Situacao Apos 1 Ano": {
        "PercentagemAindaInscritosCurso": "PercentagemInscritosMesmoEstabelecimentoCurso",
        "PercentagemOutroCursoOutroEstabelecimento": "PercentagemNoutroEstabelecimento",
    },
}
SHEET_ALIASES = {"Idades": "Inscritos por Idade"}

# sheets whose year lives in the column name: {sheet: [(regex, metric name)]}
# e.g. "2019/2020" -> NumeroInscritos for ano 2019/2020; "PercentilMedio2021" -> ano 2021
WIDE = {
    "Numero Inscritos": [(r"^(\d{4}/\d{4})$", "NumeroInscritos")],
    "Percentil Entrada": [
        (r"^PercentilMedio(\d{4})$", "PercentilMedio"),
        (r"^NotaIngressoMedia(\d{4})$", "NotaIngressoMedia"),
        (r"^NumeroMatriculadosCNA(\d{4})$", "NumeroMatriculadosCNA"),
    ],
}
# Some editions call the column "NumeroDiplomadosDesempregados (média ...)": any name starting so.
UNEMPLOYED_GRADUATES_RX = r"^NumeroDiplomadosDesempregados"
UNEMPLOYED_GRADUATES = "NumeroDiplomadosDesempregados"

ID_COLS = ["Estabelecimento", "CodigoEstabelecimento", "UnidadeOrganica",
           "CodigoUnidadeOrganica", "Natureza", "TipoEnsino", "NomeCurso", "CodigoCurso", "Grau"]
DROP_ALWAYS = ["Observações", "Total"]  # empty notes; "Total" is a sum of a moving window
# one course x year, whatever the edition it came from (rule 5)
COURSE_YEAR_KEY = ["CodigoUnidadeOrganica", "CodigoCurso", "Grau", "ano"]


class CleaningLog:
    """The rows of `limpeza_log`: which rule touched how many rows or columns of which sheet."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, sheet: str, rule: str, affected: int, detail: str = "") -> None:
        """Record a rule; rules that affected nothing are left out to keep the log short."""
        if affected:
            self.rows.append({"folha": sheet, "regra": rule, "afetados": affected, "detalhe": detail})

    def frame(self) -> pd.DataFrame:
        """The log as a table."""
        return pd.DataFrame(self.rows, columns=["folha", "regra", "afetados", "detalhe"])


def _indicator_cols(df: pd.DataFrame) -> list[str]:
    """Numeric columns that are not identifiers nor the edition: the values of the sheet."""
    return [column for column in df.columns
            if column not in ID_COLS and column != "edicao" and pd.api.types.is_numeric_dtype(df[column])]


def _size_col(df: pd.DataFrame) -> str | None:
    """The column with the number of students: the first Numero* column of the sheet."""
    return next((column for column in df.columns if column.startswith("Numero")), None)


def _harmonise_labels(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 2: the same label written the same way in every edition."""
    for column, mapping in LABEL_MAP.items():
        if column in df:
            before = df[column].copy()
            df[column] = df[column].replace(mapping)
            log.add(sheet, f"2 harmonizar {column}", int((before != df[column]).sum()), str(mapping))
    if "Grau" in df:
        before = df["Grau"].copy()
        df["Grau"] = df["Grau"].replace(GRAU_MAP)
        log.add(sheet, "2 harmonizar Grau", int((before != df["Grau"]).sum()), str(GRAU_MAP))
    return df


def _keep_degrees_in_scope(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 1: only CTeSP and Licenciatura (labels must be harmonised first)."""
    if "Grau" not in df:
        return df
    in_scope = df["Grau"].isin(GRAUS_OK)
    log.add(sheet, "1 fora do âmbito (grau)", int((~in_scope).sum()),
            ", ".join(sorted(df.loc[~in_scope, "Grau"].dropna().unique())))
    return df[in_scope]


def _harmonise_renamed_columns(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 3: one column per indicator, whatever name each edition gave it."""
    renamed = {old: new for old, new in RENAMES.get(sheet, {}).items() if old in df}
    for old, new in renamed.items():
        # an edition fills either the old or the new column: keep whichever has the value
        df[new] = df[new].fillna(df[old]) if new in df else df[old]
        log.add(sheet, "3 harmonizar colunas", int(df[old].notna().sum()), f"{old} -> {new}")
    df = df.drop(columns=list(renamed))

    unemployed_columns = [column for column in df.columns if re.match(UNEMPLOYED_GRADUATES_RX, column)]
    has_variant_names = len(unemployed_columns) > 1 or (
        unemployed_columns and unemployed_columns[0] != UNEMPLOYED_GRADUATES
    )
    if has_variant_names:
        # the first non-empty value across the variants, row by row
        df[UNEMPLOYED_GRADUATES] = df[unemployed_columns].bfill(axis=1).iloc[:, 0]
        df = df.drop(columns=[column for column in unemployed_columns if column != UNEMPLOYED_GRADUATES])
        log.add(sheet, "3 harmonizar colunas", len(unemployed_columns),
                "NumeroDiplomadosDesempregados (média ...) -> NumeroDiplomadosDesempregados")
    return df


def _to_long(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 5: wide year columns -> one row per course x ano; the newest edition wins.

    Each edition repeats the last few years, so the same course x year appears in several
    editions; the newest one has the most up-to-date (sometimes corrected) value.
    """
    metrics = []
    for pattern, metric in WIDE[sheet]:
        year_columns = [column for column in df.columns if re.match(pattern, column)]
        if not year_columns:
            continue
        long = df.melt(id_vars=["edicao", *[c for c in ID_COLS if c in df]], value_vars=year_columns,
                       var_name="ano", value_name=metric).dropna(subset=[metric])
        long["ano"] = long["ano"].str.extract(pattern, expand=False)
        metrics.append(long)
    if not metrics:
        return df
    merged = metrics[0]
    for metric in metrics[1:]:
        merged = merged.merge(metric, on=[*merged.columns.intersection(metric.columns)], how="outer")
    rows_before = len(merged)
    merged = merged.sort_values("edicao").groupby(COURSE_YEAR_KEY, as_index=False, dropna=False).last()
    log.add(sheet, "5 formato longo (curso x ano)", rows_before - len(merged),
            "linhas repetidas entre edições removidas; fica a edição mais recente")
    return merged.rename(columns={"edicao": "edicao_fonte"})


def _drop_years_without_students(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 7: a year with 0 enrolled means the course did not exist yet (or had closed)."""
    if "NumeroInscritos" not in df:
        return df
    no_students = df["NumeroInscritos"] == 0
    log.add(sheet, "7 anos com 0 inscritos (curso ainda não existia)", int(no_students.sum()))
    return df[~no_students]


def _scale(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 6: percentiles come as 0-1 in the source -> 0-100, like the percentages.
    Values outside the valid range are source errors: set to empty and logged."""
    for column in [c for c in df.columns if c.startswith("PercentilMedio")]:
        invalid = df[column].notna() & ~df[column].between(0, 1)
        log.add(sheet, "6 valor inválido -> vazio", int(invalid.sum()), f"{column} fora de 0-1")
        df.loc[invalid, column] = None
        df[column] = df[column] * 100
        log.add(sheet, "6 escala 0-1 -> 0-100", int(df[column].notna().sum()), column)
    for column in [c for c in df.columns if c.startswith(("Percentagem", "Taxa"))]:
        invalid = df[column].notna() & ~df[column].between(0, 100)
        log.add(sheet, "6 valor inválido -> vazio", int(invalid.sum()), f"{column} fora de 0-100")
        df.loc[invalid, column] = None
    return df


def _drop_suppressed_rows(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 7: rows whose every indicator is empty (InfoCursos hides small or new courses).

    The Numero* counts are left out of the test: a suppressed row can still have them.
    """
    indicators = [column for column in _indicator_cols(df) if not column.startswith("Numero")]
    if not indicators:
        return df
    suppressed = df[indicators].isna().all(axis=1)
    log.add(sheet, "7 sem indicadores (suprimido na fonte)", int(suppressed.sum()))
    return df[~suppressed]


def _drop_empty_columns_and_duplicates(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 8: columns with no value at all, and rows repeated exactly."""
    empty_columns = [column for column in df.columns if column in DROP_ALWAYS or df[column].isna().all()]
    log.add(sheet, "8 colunas vazias/removidas", len(empty_columns), ", ".join(empty_columns))
    df = df.drop(columns=empty_columns)
    rows_before = len(df)
    df = df.drop_duplicates()
    log.add(sheet, "8 linhas duplicadas", rows_before - len(df))
    return df


def _flag_small_samples(df: pd.DataFrame, sheet: str, log: CleaningLog) -> pd.DataFrame:
    """Rule 9: amostra_pequena = few students. Flagged, not dropped, so no course disappears."""
    size_column = _size_col(df)
    if size_column:
        df["amostra_pequena"] = df[size_column] <= config.MAX_N_PEQUENA
        log.add(sheet, f"9 sinalizar n <= {config.MAX_N_PEQUENA}", int(df["amostra_pequena"].sum()),
                f"coluna {size_column}; não removidas")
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
    if sheet in WIDE:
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
    # "pagina" only helped to check the PDF; "verificar" is dropped only when nothing is flagged
    working_columns = [column for column in ("pagina", "verificar")
                       if column in df and (column == "pagina" or df[column].isna().all())]
    df = df.drop(columns=working_columns)
    if "n_diplomados" in df:
        df["amostra_pequena"] = df["n_diplomados"] <= config.MAX_N_PEQUENA
        log.add(name, f"9 sinalizar n <= {config.MAX_N_PEQUENA}", int(df["amostra_pequena"].sum()))
    if "ano_letivo_diploma" in df:
        year_unknown = df["ano_letivo_diploma"].isna()
        log.add(name, "ano por confirmar no PDF", int(year_unknown.sum()))
    return df


def clean(sheets: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Clean every sheet of the interim workbook; adds the `limpeza_log` sheet."""
    log = CleaningLog()
    # rule 4: merge renamed sheets before cleaning, so they get the same rules
    for old, new in SHEET_ALIASES.items():
        old_sheet, new_sheet = f"ic_{old}", f"ic_{new}"
        if old_sheet in sheets:
            sheets[new_sheet] = pd.concat([sheets.pop(old_sheet), sheets.get(new_sheet)], ignore_index=True)
            log.add(new, "4 juntar folha renomeada", 1, f"{old} -> {new}")

    cleaned: dict[str, pd.DataFrame] = {}
    for name, df in sheets.items():
        if name.startswith("ic_cmp_"):
            # already aggregated by build: only labels and degree scope need fixing
            comparison = _harmonise_labels(df.copy(), name, log)
            cleaned[name] = _keep_degrees_in_scope(comparison, name, log).reset_index(drop=True)
        elif name.startswith("ic_"):
            cleaned[name] = clean_infocursos(name, df, log)
        elif name.startswith("dg_") and not name.endswith("_todas"):
            cleaned[name] = clean_dgeec(name, df, log)
        elif name == "fontes":
            cleaned[name] = df
        # dg_*_todas is an audit sheet: stays in data/interim only
    cleaned["limpeza_log"] = log.frame()
    return cleaned
