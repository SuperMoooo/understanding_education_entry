"""Q2 · Demand: number of CTeSP students enrolled per academic year, school and course.

Measures actual demand (every student enrolled in the course). These are not places offered:
no aggregated public source publishes the places or placements of CTeSP courses.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .data import short_name

# 2014/15 has a single course: measuring growth from there would exaggerate it.
MIN_COURSES_FULL_YEAR = 5
# A course is "new" if its first year with students is among the last 3 academic years.
NEW_COURSE_YEARS = 3


@dataclass(frozen=True)
class DemandSummary:
    """The key years of the enrolment series: base, peak and the most recent."""

    base_year: str
    base_enrolled: int
    base_courses: int
    peak_year: str
    peak_enrolled: int
    current_year: str
    current_enrolled: int
    current_courses: int

    @property
    def change_since_base(self) -> float:
        """Change (%) in enrolled students from the base year to the most recent one."""
        return 100 * (self.current_enrolled / self.base_enrolled - 1)

    @property
    def change_since_peak(self) -> float:
        """Change (%) in enrolled students from the peak to the most recent year (0 if the peak is now)."""
        return 100 * (self.current_enrolled / self.peak_enrolled - 1)


def ctesp_enrolment(enrolled: pd.DataFrame) -> pd.DataFrame:
    """The CTeSP rows with at least 1 student, with the short school name (`school`)."""
    ctesp = enrolled[(enrolled["Grau"] == "CTeSP") & (enrolled["NumeroInscritos"] > 0)].copy()
    ctesp["school"] = short_name(ctesp["UnidadeOrganica"])
    return ctesp


def totals_by_year(ctesp: pd.DataFrame) -> pd.DataFrame:
    """Enrolled students and number of courses with students, per academic year."""
    return ctesp.groupby("year", as_index=False).agg(
        enrolled=("NumeroInscritos", "sum"), courses=("CodigoCurso", "nunique")
    )


def summarise(totals: pd.DataFrame) -> DemandSummary:
    """Base year (the 1st with at least MIN_COURSES_FULL_YEAR courses), peak and current year."""
    base = totals[totals["courses"] >= MIN_COURSES_FULL_YEAR].iloc[0]
    peak = totals.loc[totals["enrolled"].idxmax()]
    current = totals.iloc[-1]
    return DemandSummary(
        base_year=str(base["year"]),
        base_enrolled=int(base["enrolled"]),
        base_courses=int(base["courses"]),
        peak_year=str(peak["year"]),
        peak_enrolled=int(peak["enrolled"]),
        current_year=str(current["year"]),
        current_enrolled=int(current["enrolled"]),
        current_courses=int(current["courses"]),
    )


def enrolment_by_school(ctesp: pd.DataFrame) -> pd.DataFrame:
    """Enrolled students and number of courses per academic year and school."""
    return ctesp.groupby(["year", "school"], as_index=False).agg(
        enrolled=("NumeroInscritos", "sum"), courses=("CodigoCurso", "nunique")
    )


def change_in_last_year(by_school: pd.DataFrame) -> pd.DataFrame:
    """Each school's students in the second-to-last (`before`) and the last academic year (`after`)."""
    by_year = by_school.pivot(index="year", columns="school", values="enrolled").sort_index()
    return (
        pd.DataFrame({"before": by_year.iloc[-2], "after": by_year.iloc[-1]})
        .reset_index()
        .assign(year_before=by_year.index[-2], year_after=by_year.index[-1])
    )


def course_status(first_year: str, last_year: str, years: list[str]) -> str:
    """"closed" if it has no students in the latest year, "new" if it opened in the last
    NEW_COURSE_YEARS years, otherwise "active"."""
    if last_year < years[-1]:
        return f"closed (last year {last_year})"
    if first_year >= years[-NEW_COURSE_YEARS]:
        return f"new (since {first_year})"
    return "active"


def trend_by_course(ctesp: pd.DataFrame) -> pd.DataFrame:
    """One row per course: status, students in each year (`trend`), in the current year and at peak.

    A restructured course can change code and show up as one closed + one new course.
    """
    years = sorted(ctesp["year"].unique())
    current_year = years[-1]
    courses = []
    for (_code, name, school), course in ctesp.groupby(["CodigoCurso", "NomeCurso", "school"]):
        enrolled_by_year = course.set_index("year")["NumeroInscritos"]
        first_year, last_year = enrolled_by_year.index.min(), enrolled_by_year.index.max()
        courses.append(
            {
                "course": name,
                "school": school,
                "status": course_status(first_year, last_year, years),
                "trend": [float(enrolled_by_year.get(year, 0)) for year in years],
                f"enrolled {current_year}": enrolled_by_year.get(current_year),
                "peak": enrolled_by_year.max(),
                "first year": first_year,
            }
        )
    return pd.DataFrame(courses).sort_values(
        ["status", f"enrolled {current_year}"], ascending=[True, False]
    )
