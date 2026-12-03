"""In which year of the course students are lost: the same cohort followed from entry to diploma.

Reads the sheet `ic_Cohort Path`, built by pipeline/extraction/cohort_path.py, which links,
course by course, the situation 1 year after entering with the completion rate. Every % is
of the students who entered. Used by questions Q3 (dropout) and Q4 (CTeSP vs licenciatura).
"""

from __future__ import annotations

import pandas as pd

from pipeline.extraction import cohort_path

from .data import IPT, POLYTECHNICS, short_name, weighted_mean

SHEET = f"ic_{cohort_path.SHEET_NAME}"
LEFT_YEAR_1 = cohort_path.LEFT_HIGHER_EDUCATION_YEAR_1
LEFT_LATER = cohort_path.LEFT_AFTER_YEAR_1
CHANGED_YEAR_1 = cohort_path.CHANGED_COURSE_YEAR_1
CONTINUED_YEAR_1 = cohort_path.CONTINUED_YEAR_1
COMPLETED_IN_TIME = "PercentagemConclusaoTempoEsperado"
COMPLETED_WITHIN_3_YEARS = "PercentagemConclusaoTempoEsperadoMaisTresAnos"
STUDENTS = cohort_path.NEW_STUDENTS
COMPLETED_LATE = "completed_late"
NOT_COMPLETING_AFTER_YEAR_1 = "pct_not_completing_after_year_1"

# The parts of a bar that adds up to 100 %, in the order they are drawn: losses in year 1,
# losses later, neutral and completion (it reads as a diverging scale).
PATH = {
    LEFT_YEAR_1: "Left in year 1",
    LEFT_LATER: "Left in year 2 or later",
    CHANGED_YEAR_1: "Changed course/school in year 1",
    COMPLETED_LATE: "Completed late (up to +3 years)",
    COMPLETED_IN_TIME: "Completed in expected time",
}


def latest(cohort_paths: pd.DataFrame) -> pd.DataFrame:
    """Keep, for each degree, the latest edition: the last cohort that can be followed to the end."""
    latest_edition = cohort_paths.groupby("Grau")["edition"].transform("max")
    return cohort_paths[cohort_paths["edition"] == latest_edition]


def aggregate(cohorts: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Weighted means of the path per group, plus the parts the bar needs."""
    aggregated = weighted_mean(
        cohorts,
        by,
        [LEFT_YEAR_1, CHANGED_YEAR_1, CONTINUED_YEAR_1, LEFT_LATER, COMPLETED_IN_TIME,
         COMPLETED_WITHIN_3_YEARS],
        STUDENTS,
    )
    aggregated[COMPLETED_LATE] = aggregated[COMPLETED_WITHIN_3_YEARS] - aggregated[COMPLETED_IN_TIME]
    # Of those still in the course 1 year after entering, how many never completed it.
    aggregated[NOT_COMPLETING_AFTER_YEAR_1] = 100 * aggregated[LEFT_LATER] / aggregated[CONTINUED_YEAR_1]
    return aggregated


def ipt_vs_polytechnics(cohorts: pd.DataFrame) -> pd.DataFrame:
    """The path per degree at the IPT and across public polytechnics (which include the IPT)."""
    ipt = aggregate(cohorts[cohorts["is_institution"].astype(bool)], ["Grau"]).assign(group=IPT)
    polytechnics = aggregate(cohorts, ["Grau"]).assign(group=POLYTECHNICS)
    table = pd.concat([ipt, polytechnics], ignore_index=True)
    table["group_label"] = table["group"] + " · " + table["Grau"]
    return table.sort_values(["Grau", "group_label"]).reset_index(drop=True)


def followed_cohorts(cohorts: pd.DataFrame) -> dict[str, str]:
    """The entry years followed in each degree (e.g. {"CTeSP": "2018/19 + 2019/20"})."""
    return cohorts.groupby("Grau")["cohorts"].agg(lambda years: years.mode().iat[0]).to_dict()


def by_institution(cohorts: pd.DataFrame) -> pd.DataFrame:
    """The path per public polytechnic and degree, with `is_institution` marking the IPT."""
    aggregated = aggregate(cohorts, ["Estabelecimento", "Grau"])
    ipt_institutions = cohorts.loc[cohorts["is_institution"].astype(bool), "Estabelecimento"]
    aggregated["is_institution"] = aggregated["Estabelecimento"].isin(ipt_institutions)
    return aggregated


def ipt_courses(cohorts: pd.DataFrame, degree: str = "CTeSP") -> pd.DataFrame:
    """One IPT course per row, from the one that loses most students (year 1 + later) to the least.

    `course` carries the number of students, and the school when two courses share a name.
    """
    courses = cohorts[cohorts["is_institution"].astype(bool) & (cohorts["Grau"] == degree)].copy()
    courses[COMPLETED_LATE] = courses[COMPLETED_WITHIN_3_YEARS] - courses[COMPLETED_IN_TIME]
    courses["course"] = courses["NomeCurso"]
    repeated_name = courses["course"].duplicated(keep=False)
    courses.loc[repeated_name, "course"] += " · " + short_name(courses.loc[repeated_name, "UnidadeOrganica"])
    courses["course"] += " (n=" + courses[STUDENTS].astype(int).astype(str) + ")"
    courses["loss"] = courses[LEFT_YEAR_1] + courses[LEFT_LATER]
    return courses.sort_values("loss", ascending=False)


def followed_edition(cohorts: pd.DataFrame, degree: str) -> int:
    """The InfoCursos edition (of the situation sheet) the followed cohort belongs to."""
    return int(cohorts.loc[cohorts["Grau"] == degree, "edition"].iat[0])


def course_lengths(cohorts: pd.DataFrame, degree: str) -> set[float]:
    """The course lengths (years) in a degree; licenciaturas can last 3 or 4 years."""
    lengths = pd.to_numeric(cohorts.loc[cohorts["Grau"] == degree, "DuracaoCurso"], errors="coerce")
    return set(lengths.dropna())
