"""Q3 · Dropout: where new students are 1 year after entering (InfoCursos).

"Not found in higher education" is the best available proxy for dropout, but it is not the
same: it includes students who went to study abroad, went to work or come back later.
Each edition pools two entry cohorts and consecutive editions share one, so values from
different editions cannot be added up.
"""

from __future__ import annotations

import pandas as pd

from . import student_profile
from .data import COURSE_KEY, IPT, POLYTECHNICS, short_name, weighted_mean

# Situation 1 year after entering, in logical order (from "went well" to "left").
SITUATION = {
    "PercentagemDiplomadosCurso": "Graduated",
    "PercentagemInscritosMesmoEstabelecimentoCurso": "Still in the same course",
    "PercentagemOutroCursoMesmoEstabelecimento": "Other course, same school",
    "PercentagemNoutroEstabelecimento": "At another school",
    "PercentagemNaoEncontradosEnsinoSuperior": "Not found (≈ dropout)",
}
DROPOUT = "PercentagemNaoEncontradosEnsinoSuperior"
STUDENTS = "NumeroInscritosPrimeiroAnoPrimeiraVez2Anos"  # new students of the 2 cohorts: the weight

# What may go together with dropout, across courses: the size and the profile of the course.
FACTORS = {STUDENTS: "No. of students (2 cohorts)", **student_profile.INDICATORS}
# With fewer courses than this, a correlation means nothing.
MIN_COURSES_FOR_CORRELATION = 5
# Conventional cut-offs for the size of a correlation coefficient.
WEAK_BELOW, MODERATE_BELOW = 0.3, 0.6


def situation_columns(situation: pd.DataFrame) -> list[str]:
    """The columns of `SITUATION` that the table has."""
    return [column for column in SITUATION if column in situation]


def latest_edition(situation: pd.DataFrame) -> int:
    """The most recent InfoCursos edition in the table."""
    return int(situation["edition"].max())


def ipt_vs_polytechnics(situation: pd.DataFrame, comparison: pd.DataFrame) -> pd.DataFrame:
    """Situation 1 year after entering at the IPT (latest edition) and at public polytechnics.

    One row per group × degree; `group_label` joins both ("IPT · CTeSP") for the charts.
    """
    columns = situation_columns(situation)
    ipt = weighted_mean(
        situation[situation["edition"] == latest_edition(situation)], ["Grau"], columns, STUDENTS
    ).assign(group=IPT)
    polytechnics = weighted_mean(comparison, ["Grau"], columns, STUDENTS).assign(group=POLYTECHNICS)
    table = pd.concat([ipt, polytechnics], ignore_index=True)
    table["group_label"] = table["group"] + " · " + table["Grau"]
    return table.sort_values(["Grau", "group_label"]).reset_index(drop=True)


def series(situation: pd.DataFrame) -> pd.DataFrame:
    """Dropout at the IPT per edition and degree, with the two cohorts each edition pools."""
    dropout = weighted_mean(situation, ["edition", "Grau"], [DROPOUT], STUDENTS)
    cohorts = situation.groupby("edition")["AnosInscritosPrimeiroAnoPrimeiraVez"].first()
    dropout["cohorts"] = dropout["edition"].map(cohorts)
    return dropout


def by_school(situation: pd.DataFrame) -> pd.DataFrame:
    """CTeSP dropout per IPT school, in each edition."""
    ctesp = situation[situation["Grau"] == "CTeSP"].copy()
    ctesp["school"] = short_name(ctesp["UnidadeOrganica"])
    return weighted_mean(ctesp, ["edition", "school"], [DROPOUT], STUDENTS)


def schools_ever_lowest(dropout_by_school: pd.DataFrame) -> list[str]:
    """The schools that, in some edition, had the lowest dropout at the IPT.

    If it were always the same school, the school would explain part of the dropout; if it
    changes from edition to edition, the difference between schools is not stable.
    """
    lowest = dropout_by_school.loc[dropout_by_school.groupby("edition")[DROPOUT].idxmin(), "school"]
    return sorted(lowest.unique())


def ctesp_courses(
    situation: pd.DataFrame, course_profiles: pd.DataFrame, edition: int
) -> pd.DataFrame:
    """The IPT's CTeSP courses in one edition: situation 1 year later + profile of the students.

    The profile is of every student enrolled in the course; dropout, only of those who entered.
    """
    courses = situation[(situation["edition"] == edition) & (situation["Grau"] == "CTeSP")].copy()
    courses["school"] = short_name(courses["UnidadeOrganica"])
    if course_profiles.empty:
        return courses
    profile_of_edition = student_profile.indicators(
        course_profiles[course_profiles["edition"] == edition], COURSE_KEY
    )
    return courses.merge(
        profile_of_edition[[*COURSE_KEY, *student_profile.INDICATORS]], on=COURSE_KEY, how="left"
    )


def spearman_correlation(x: pd.Series, y: pd.Series) -> float:
    """Spearman correlation = the Pearson correlation computed on the ranks of the values.

    Ranks do not depend on one extreme course, nor on the relation being a straight line.
    """
    return float(x.rank().corr(y.rank()))


def correlation_strength(rho: float) -> str:
    """The usual label for the size of a correlation: weak, moderate or strong."""
    if abs(rho) < WEAK_BELOW:
        return "weak"
    if abs(rho) < MODERATE_BELOW:
        return "moderate"
    return "strong"


def correlations_with_dropout(courses: pd.DataFrame) -> pd.DataFrame:
    """Spearman between each factor of `FACTORS` and dropout, across the courses of the table.

    One row per factor, from the strongest association to the weakest. It is an association
    between courses: it does not prove cause and says nothing about each student.
    """
    rows = []
    for column, label in FACTORS.items():
        if column not in courses:
            continue
        with_value = courses.dropna(subset=[column, DROPOUT])
        if len(with_value) < MIN_COURSES_FOR_CORRELATION:
            continue
        rho = spearman_correlation(with_value[column], with_value[DROPOUT])
        rows.append(
            {
                "factor": label,
                "column": column,
                "rho": rho,
                "strength": correlation_strength(rho),
                "n_courses": len(with_value),
            }
        )
    return pd.DataFrame(rows).sort_values("rho", key=abs, ascending=False)


def correlation_by_edition(
    situation: pd.DataFrame, course_profiles: pd.DataFrame, factor: str
) -> pd.DataFrame:
    """Spearman between `factor` and dropout in each edition with CTeSP courses.

    A correlation in a single edition (18 courses) can be chance: if the association is real,
    it should show up, with the same sign, in the other editions.
    """
    editions = sorted(situation.loc[situation["Grau"] == "CTeSP", "edition"].unique())
    rows = []
    for edition in editions:
        courses = ctesp_courses(situation, course_profiles, edition)
        if factor not in courses:
            continue
        with_value = courses.dropna(subset=[factor, DROPOUT])
        if len(with_value) < MIN_COURSES_FOR_CORRELATION:
            continue
        rows.append(
            {
                "edition": int(edition),
                "rho": spearman_correlation(with_value[factor], with_value[DROPOUT]),
                "n_courses": len(with_value),
            }
        )
    return pd.DataFrame(rows, columns=["edition", "rho", "n_courses"])


def courses_above(courses: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """The courses with dropout above `threshold` (%), from the highest to the lowest."""
    return courses[courses[DROPOUT] > threshold].sort_values(DROPOUT, ascending=False)
