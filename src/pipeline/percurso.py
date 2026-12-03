"""Follow the same entry cohort through the course, to see *in which year* students leave.

InfoCursos has two sheets about the students who enrol in the 1st year for the 1st time:
  - "Situacao Apos 1 Ano": where they are 1 year later. Each edition pools TWO entry
    cohorts (label "2019/20_2018/19").
  - "Taxa de Conclusao": how many finished in N, N+1 and N+3 years (N = course length).
    Each edition has ONE entry cohort (e.g. 2019/2020).
Pooling two conclusion editions gives the same students as one situation edition, so the
two sheets are matched course by course (CodigoUnidadeOrganica x CodigoCurso x Grau).

One row per course x cohort pair, public polytechnics only (eh_instituicao marks the
institution). Every % is of the students who entered (weight NumeroNovosInscritos):
  PercentagemSaiuEnsinoSuperior1Ano  not found in higher education 1 year after entering
  PercentagemMudouCurso1Ano          moved to another course/institution during year 1
  PercentagemContinuou1Ano           still in the course (or already graduated) after 1 year
  PercentagemConclusao*              finished the course in N / N+1 / N+3 years (cumulative)
  PercentagemSaiuDepois1Ano          continued after year 1 but did not finish by N+3
                                     (= Continuou1Ano - ConclusaoTempoEsperadoMaisTresAnos,
                                     floored at 0: a few students not found after year 1
                                     come back and finish)
The conclusion rate does not count students who switched course later, nor the few still
enrolled after N+3 years: both end up in SaiuDepois1Ano.
Only courses whose cohorts all have a conclusion row are kept, so the counts match
(NumeroNovosInscritos == NumeroInscritosConclusao).
"""

from __future__ import annotations

import re

import pandas as pd

from . import config
from .clean import GRAU_MAP, GRAUS_OK, LABEL_MAP, RENAMES

SIT, CONC = "Situacao Apos 1 Ano", "Taxa de Conclusao"
SHEETS = (SIT, CONC)
KEY = ["CodigoUnidadeOrganica", "CodigoCurso", "Grau"]  # one course, across editions
W_SIT = "NumeroInscritosPrimeiroAnoPrimeiraVez2Anos"  # students who entered (2 cohorts)
W_CONC = "NumeroInscritosPrimeiroAnoPrimeiraVez"  # students who entered (1 cohort)
CONC_COLS = [
    "PercentagemConclusaoTempoEsperado",
    "PercentagemConclusaoTempoEsperadoMaisUmAno",
    "PercentagemConclusaoTempoEsperadoMaisTresAnos",
]
ID_COLS = ["Estabelecimento", "CodigoEstabelecimento", "UnidadeOrganica",
           "CodigoUnidadeOrganica", "Natureza", "TipoEnsino", "NomeCurso", "CodigoCurso", "Grau"]
# A course with none of these published has nothing to split into "left in year 1 / later".
SITUATION_PERCENTAGES = [
    "PercentagemNaoEncontradosEnsinoSuperior",
    "PercentagemInscritosMesmoEstabelecimentoCurso",
]


def _ano(label: object) -> str | None:
    """'2018/2019' or '2018/19' -> '2018/19' (None if it is not an academic year)."""
    match = re.fullmatch(r"(\d{4})/(\d{2}|\d{4})", str(label).strip())
    return f"{match[1]}/{match[2][-2:]}" if match else None


def _coortes(label: object) -> tuple[str, ...]:
    """'2019/20_2018/19' -> ('2018/19', '2019/20');  '2019/20_' -> ('2019/20',)."""
    return tuple(sorted({year for year in map(_ano, str(label).split("_")) if year}))


def _peers(df: pd.DataFrame) -> pd.DataFrame:
    """Public polytechnics, degrees in scope, labels harmonised across editions."""
    df = df.copy()
    for column, mapping in LABEL_MAP.items():
        if column in df:
            df[column] = df[column].replace(mapping)
    df["Grau"] = df["Grau"].replace(GRAU_MAP)
    return df[
        (df.get("TipoEnsino") == config.PEER_TIPO_ENSINO)
        & (df.get("Natureza") == config.PEER_NATUREZA)
        & df["Grau"].isin(GRAUS_OK)
    ]


def _situation(editions: list[pd.DataFrame]) -> pd.DataFrame:
    """The situation-after-1-year rows with entrants, columns harmonised, and their cohorts."""
    situation = _peers(pd.concat(editions, ignore_index=True))
    for old, new in RENAMES.get(SIT, {}).items():
        if old in situation:
            situation[new] = situation[new].fillna(situation[old]) if new in situation else situation[old]
    situation = situation[situation[W_SIT].notna() & (situation[W_SIT] > 0)].copy()
    situation["coortes"] = situation["AnosInscritosPrimeiroAnoPrimeiraVez"].map(_coortes)
    return situation


def _conclusion(editions: list[pd.DataFrame]) -> pd.DataFrame:
    """The conclusion rows with entrants, one per course x cohort, ready to be pooled.

    For each rate k it adds k_n (graduates) and k_w (entrants), both empty where k was
    not published, so that pooling two cohorts gives sum(k_n) / sum(k_w).
    """
    conclusion = _peers(pd.concat(editions, ignore_index=True))
    conclusion = conclusion[conclusion[W_CONC].notna() & (conclusion[W_CONC] > 0)].copy()
    conclusion["coorte"] = conclusion["AnoInscritosPrimeiroAnoPrimeiraVez"].map(_ano)
    # a cohort could appear in more than one edition: keep the newest
    conclusion = conclusion.sort_values("edicao").drop_duplicates([*KEY, "coorte"], keep="last")
    for rate in CONC_COLS:
        is_published = conclusion[rate].notna()
        conclusion[f"{rate}_n"] = (conclusion[rate] * conclusion[W_CONC] / 100).where(is_published)
        conclusion[f"{rate}_w"] = conclusion[W_CONC].where(is_published)
    return conclusion


def _pool_cohorts(conclusion: pd.DataFrame) -> pd.DataFrame:
    """One row per course: the conclusion rates of its cohorts pooled into one."""
    pooled = conclusion.groupby(KEY, as_index=False).agg(
        coortes_conc=("coorte", lambda cohorts: tuple(sorted(cohorts))),
        NumeroInscritosConclusao=(W_CONC, "sum"),
        edicoes_conclusao=("edicao", lambda editions: "+".join(map(str, sorted(editions)))),
        DuracaoCurso=("DuracaoCurso", "first"),
        **{f"{rate}_{part}": (f"{rate}_{part}", "sum") for rate in CONC_COLS for part in ("n", "w")},
    )
    for rate in CONC_COLS:  # 0/0 -> empty when the rate was never published for the course
        pooled[rate] = 100 * pooled[f"{rate}_n"] / pooled[f"{rate}_w"].replace(0, float("nan"))
    return pooled


def _split_path(edition: int, matched: pd.DataFrame) -> pd.DataFrame:
    """The path of each matched course (situation + pooled conclusion) as % of entrants."""
    path = matched[[column for column in ID_COLS if column in matched]].copy()
    path.insert(0, "edicao", edition)
    path.insert(1, "coortes", matched["coortes"].map(" + ".join))
    path["edicoes_conclusao"] = matched["edicoes_conclusao"]
    path["DuracaoCurso"] = matched["DuracaoCurso"]
    path["NumeroNovosInscritos"] = matched[W_SIT]
    path["NumeroInscritosConclusao"] = matched["NumeroInscritosConclusao"]
    path["PercentagemSaiuEnsinoSuperior1Ano"] = matched["PercentagemNaoEncontradosEnsinoSuperior"]
    path["PercentagemMudouCurso1Ano"] = (
        matched["PercentagemOutroCursoMesmoEstabelecimento"].fillna(0)
        + matched["PercentagemNoutroEstabelecimento"].fillna(0)
    )
    path["PercentagemContinuou1Ano"] = (
        matched["PercentagemInscritosMesmoEstabelecimentoCurso"].fillna(0)
        + matched["PercentagemDiplomadosCurso"].fillna(0)
    )
    for rate in CONC_COLS:
        path[rate] = matched[rate]
    # below 0 only when students not found after year 1 came back and finished
    path["PercentagemSaiuDepois1Ano"] = (
        path["PercentagemContinuou1Ano"] - path["PercentagemConclusaoTempoEsperadoMaisTresAnos"]
    ).clip(lower=0)
    has_situation = matched[SITUATION_PERCENTAGES].notna().any(axis=1).to_numpy()
    return path[has_situation]


def build(frames: dict[str, list[pd.DataFrame]]) -> pd.DataFrame | None:
    """frames: {sheet name: [one DataFrame per InfoCursos edition, all institutions]}."""
    if not frames.get(SIT) or not frames.get(CONC):
        return None
    situation = _situation(frames[SIT])
    conclusion = _conclusion(frames[CONC])

    paths = []
    for (edition, grau), situation_of_edition in situation.groupby(["edicao", "Grau"]):
        # the cohorts this edition follows, e.g. ('2018/19', '2019/20')
        cohorts = tuple(sorted({year for pair in situation_of_edition["coortes"] for year in pair}))
        same_cohorts = conclusion[(conclusion["Grau"] == grau) & conclusion["coorte"].isin(cohorts)]
        if same_cohorts.empty:
            continue
        pooled = _pool_cohorts(same_cohorts)
        matched = situation_of_edition.merge(
            pooled[[*KEY, "coortes_conc", "NumeroInscritosConclusao", "edicoes_conclusao",
                    "DuracaoCurso", *CONC_COLS]],
            on=KEY,
            how="inner",
        )
        # same students only: every cohort of the course in "Situacao" has its conclusion row
        # (a 4-year licenciatura has another cohort in the same conclusion edition)
        matched = matched[matched["coortes"] == matched["coortes_conc"]]
        if matched.empty:
            continue
        paths.append(_split_path(edition, matched))
    if not paths:
        return None

    result = pd.concat(paths, ignore_index=True)
    result["eh_instituicao"] = (
        (result["CodigoEstabelecimento"].astype(str).str.strip() == config.INSTITUTION_CODE)
        | result["Estabelecimento"].str.contains(config.INSTITUTION_NAME_REGEX)
    )
    return result.sort_values(["edicao", "Grau", "Estabelecimento", "NomeCurso"]).reset_index(drop=True)
