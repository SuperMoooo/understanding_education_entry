"""Follow the same entry cohort through the course, to see *in which year* students leave.

InfoCursos has two sheets about the students who enrol in the 1st year for the 1st time:
  - "Situacao Apos 1 Ano" (situation after 1 year): where they are 1 year later. Each
    edition pools TWO entry cohorts (label "2019/20_2018/19").
  - "Taxa de Conclusao" (completion rate): how many finished in N, N+1 and N+3 years
    (N = course length). Each edition has ONE entry cohort (e.g. 2019/2020).
Pooling two completion editions gives the same students as one situation edition, so the
two sheets are matched course by course (CodigoUnidadeOrganica x CodigoCurso x Grau).

One row per course x cohort pair, public polytechnics only (is_institution marks the
institution). Every % is of the students who entered (weight new_students):
  pct_left_higher_education_year_1  not found in higher education 1 year after entering
  pct_changed_course_year_1         moved to another course/institution during year 1
  pct_continued_year_1              still in the course (or already graduated) after 1 year
  PercentagemConclusao*             finished the course in N / N+1 / N+3 years (cumulative,
                                    source column names)
  pct_left_after_year_1             continued after year 1 but did not finish by N+3
                                    (= pct_continued_year_1 - completion by N+3,
                                    floored at 0: a few students not found after year 1
                                    come back and finish)
The completion rate does not count students who switched course later, nor the few still
enrolled after N+3 years: both end up in pct_left_after_year_1.
Only courses whose cohorts all have a completion row are kept, so the counts match
(new_students == completion_students).
"""

from __future__ import annotations

import re

import pandas as pd

from .. import config
from ..harmonisation import COLUMN_RENAMES, DEGREE_LABELS, DEGREES_IN_SCOPE, LABEL_FIXES

SHEET_NAME = "Cohort Path"
SITUATION, COMPLETION = "Situacao Apos 1 Ano", "Taxa de Conclusao"
SOURCE_SHEETS = (SITUATION, COMPLETION)
COURSE_KEY = ["CodigoUnidadeOrganica", "CodigoCurso", "Grau"]  # one course, across editions
SITUATION_ENTRANTS = "NumeroInscritosPrimeiroAnoPrimeiraVez2Anos"  # students who entered (2 cohorts)
COMPLETION_ENTRANTS = "NumeroInscritosPrimeiroAnoPrimeiraVez"  # students who entered (1 cohort)
COMPLETION_RATES = [
    "PercentagemConclusaoTempoEsperado",
    "PercentagemConclusaoTempoEsperadoMaisUmAno",
    "PercentagemConclusaoTempoEsperadoMaisTresAnos",
]
ID_COLUMNS = ["Estabelecimento", "CodigoEstabelecimento", "UnidadeOrganica",
              "CodigoUnidadeOrganica", "Natureza", "TipoEnsino", "NomeCurso", "CodigoCurso", "Grau"]
# A course with none of these published has nothing to split into "left in year 1 / later".
SITUATION_PERCENTAGES = [
    "PercentagemNaoEncontradosEnsinoSuperior",
    "PercentagemInscritosMesmoEstabelecimentoCurso",
]

# The columns this module creates.
NEW_STUDENTS = "new_students"
COMPLETION_STUDENTS = "completion_students"
LEFT_HIGHER_EDUCATION_YEAR_1 = "pct_left_higher_education_year_1"
CHANGED_COURSE_YEAR_1 = "pct_changed_course_year_1"
CONTINUED_YEAR_1 = "pct_continued_year_1"
LEFT_AFTER_YEAR_1 = "pct_left_after_year_1"


def _academic_year(label: object) -> str | None:
    """'2018/2019' or '2018/19' -> '2018/19' (None if it is not an academic year)."""
    match = re.fullmatch(r"(\d{4})/(\d{2}|\d{4})", str(label).strip())
    return f"{match[1]}/{match[2][-2:]}" if match else None


def _cohorts(label: object) -> tuple[str, ...]:
    """'2019/20_2018/19' -> ('2018/19', '2019/20');  '2019/20_' -> ('2019/20',)."""
    return tuple(sorted({year for year in map(_academic_year, str(label).split("_")) if year}))


def _peers(df: pd.DataFrame) -> pd.DataFrame:
    """Public polytechnics, degrees in scope, labels harmonised across editions."""
    df = df.copy()
    for column, mapping in LABEL_FIXES.items():
        if column in df:
            df[column] = df[column].replace(mapping)
    df["Grau"] = df["Grau"].replace(DEGREE_LABELS)
    return df[
        (df.get("TipoEnsino") == config.PEER_TEACHING_TYPE)
        & (df.get("Natureza") == config.PEER_SECTOR)
        & df["Grau"].isin(DEGREES_IN_SCOPE)
    ]


def _situation(editions: list[pd.DataFrame]) -> pd.DataFrame:
    """The situation-after-1-year rows with entrants, columns harmonised, and their cohorts."""
    situation = _peers(pd.concat(editions, ignore_index=True))
    for old, new in COLUMN_RENAMES.get(SITUATION, {}).items():
        if old in situation:
            situation[new] = situation[new].fillna(situation[old]) if new in situation else situation[old]
    situation = situation[
        situation[SITUATION_ENTRANTS].notna() & (situation[SITUATION_ENTRANTS] > 0)
    ].copy()
    situation["cohorts"] = situation["AnosInscritosPrimeiroAnoPrimeiraVez"].map(_cohorts)
    return situation


def _completion(editions: list[pd.DataFrame]) -> pd.DataFrame:
    """The completion rows with entrants, one per course x cohort, ready to be pooled.

    For each rate k it adds k_n (graduates) and k_w (entrants), both empty where k was
    not published, so that pooling two cohorts gives sum(k_n) / sum(k_w).
    """
    completion = _peers(pd.concat(editions, ignore_index=True))
    completion = completion[
        completion[COMPLETION_ENTRANTS].notna() & (completion[COMPLETION_ENTRANTS] > 0)
    ].copy()
    completion["cohort"] = completion["AnoInscritosPrimeiroAnoPrimeiraVez"].map(_academic_year)
    # a cohort could appear in more than one edition: keep the newest
    completion = completion.sort_values("edition").drop_duplicates([*COURSE_KEY, "cohort"], keep="last")
    for rate in COMPLETION_RATES:
        is_published = completion[rate].notna()
        completion[f"{rate}_n"] = (completion[rate] * completion[COMPLETION_ENTRANTS] / 100).where(is_published)
        completion[f"{rate}_w"] = completion[COMPLETION_ENTRANTS].where(is_published)
    return completion


def _pool_cohorts(completion: pd.DataFrame) -> pd.DataFrame:
    """One row per course: the completion rates of its cohorts pooled into one."""
    pooled = completion.groupby(COURSE_KEY, as_index=False).agg(
        completion_cohorts=("cohort", lambda cohorts: tuple(sorted(cohorts))),
        **{COMPLETION_STUDENTS: (COMPLETION_ENTRANTS, "sum")},
        completion_editions=("edition", lambda editions: "+".join(map(str, sorted(editions)))),
        DuracaoCurso=("DuracaoCurso", "first"),
        **{f"{rate}_{part}": (f"{rate}_{part}", "sum") for rate in COMPLETION_RATES for part in ("n", "w")},
    )
    for rate in COMPLETION_RATES:  # 0/0 -> empty when the rate was never published for the course
        pooled[rate] = 100 * pooled[f"{rate}_n"] / pooled[f"{rate}_w"].replace(0, float("nan"))
    return pooled


def _split_path(edition: int, matched: pd.DataFrame) -> pd.DataFrame:
    """The path of each matched course (situation + pooled completion) as % of entrants."""
    path = matched[[column for column in ID_COLUMNS if column in matched]].copy()
    path.insert(0, "edition", edition)
    path.insert(1, "cohorts", matched["cohorts"].map(" + ".join))
    path["completion_editions"] = matched["completion_editions"]
    path["DuracaoCurso"] = matched["DuracaoCurso"]
    path[NEW_STUDENTS] = matched[SITUATION_ENTRANTS]
    path[COMPLETION_STUDENTS] = matched[COMPLETION_STUDENTS]
    path[LEFT_HIGHER_EDUCATION_YEAR_1] = matched["PercentagemNaoEncontradosEnsinoSuperior"]
    path[CHANGED_COURSE_YEAR_1] = (
        matched["PercentagemOutroCursoMesmoEstabelecimento"].fillna(0)
        + matched["PercentagemNoutroEstabelecimento"].fillna(0)
    )
    path[CONTINUED_YEAR_1] = (
        matched["PercentagemInscritosMesmoEstabelecimentoCurso"].fillna(0)
        + matched["PercentagemDiplomadosCurso"].fillna(0)
    )
    for rate in COMPLETION_RATES:
        path[rate] = matched[rate]
    # below 0 only when students not found after year 1 came back and finished
    path[LEFT_AFTER_YEAR_1] = (
        path[CONTINUED_YEAR_1] - path["PercentagemConclusaoTempoEsperadoMaisTresAnos"]
    ).clip(lower=0)
    has_situation = matched[SITUATION_PERCENTAGES].notna().any(axis=1).to_numpy()
    return path[has_situation]


def build(frames: dict[str, list[pd.DataFrame]]) -> pd.DataFrame | None:
    """frames: {sheet name: [one DataFrame per InfoCursos edition, all institutions]}."""
    if not frames.get(SITUATION) or not frames.get(COMPLETION):
        return None
    situation = _situation(frames[SITUATION])
    completion = _completion(frames[COMPLETION])

    paths = []
    for (edition, degree), situation_of_edition in situation.groupby(["edition", "Grau"]):
        # the cohorts this edition follows, e.g. ('2018/19', '2019/20')
        cohorts = tuple(sorted({year for pair in situation_of_edition["cohorts"] for year in pair}))
        same_cohorts = completion[(completion["Grau"] == degree) & completion["cohort"].isin(cohorts)]
        if same_cohorts.empty:
            continue
        pooled = _pool_cohorts(same_cohorts)
        matched = situation_of_edition.merge(
            pooled[[*COURSE_KEY, "completion_cohorts", COMPLETION_STUDENTS, "completion_editions",
                    "DuracaoCurso", *COMPLETION_RATES]],
            on=COURSE_KEY,
            how="inner",
        )
        # same students only: every cohort of the course in "Situacao" has its completion row
        # (a 4-year licenciatura has another cohort in the same completion edition)
        matched = matched[matched["cohorts"] == matched["completion_cohorts"]]
        if matched.empty:
            continue
        paths.append(_split_path(int(edition), matched))
    if not paths:
        return None

    result = pd.concat(paths, ignore_index=True)
    result["is_institution"] = (
        (result["CodigoEstabelecimento"].astype(str).str.strip() == config.INSTITUTION_CODE)
        | result["Estabelecimento"].str.contains(config.INSTITUTION_NAME_REGEX)
    )
    return result.sort_values(["edition", "Grau", "Estabelecimento", "NomeCurso"]).reset_index(drop=True)
