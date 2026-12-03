"""Q1 · Who enrols: sex, nationality and age of enrolled students, CTeSP vs licenciatura.

The three sheets count *all* students enrolled in the course that academic year, not only
those who entered. There is only IPT data (the pipeline does not extract these sheets for
other institutions).
"""

from __future__ import annotations

import pandas as pd

from .data import COURSE_KEY

# InfoCursos age bands: column -> label. The last four group several ages together.
AGE_BANDS = {
    "Numero1_18Anos": "≤18",
    "Numero19Anos": "19",
    "Numero20Anos": "20",
    "Numero21Anos": "21",
    "Numero22Anos": "22",
    "Numero23Anos": "23",
    "Numero24Anos": "24",
    "Numero25_27Anos": "25–27",
    "Numero28_30Anos": "28–30",
    "Numero31_39Anos": "31–39",
    "Numero40_99Anos": "40+",
}
AGE_25_OR_OVER = ["Numero25_27Anos", "Numero28_30Anos", "Numero31_39Anos", "Numero40_99Anos"]

INDICATORS = {
    "pct_women": "% women",
    "pct_foreign": "% foreign students",
    "pct_25_plus": "% aged 25 or over",
}

COUNTS = [
    "NumeroInscritos",
    "NumeroMulheres",
    "NumeroHomens",
    "NumeroPortugueses",
    "NumeroEstrangeiros",
    "NumeroTotalInscritos",
    *AGE_BANDS,
]


def profile_by_course(
    sex: pd.DataFrame, nationality: pd.DataFrame, age: pd.DataFrame
) -> pd.DataFrame:
    """One row per course × edition with the counts of sex, nationality and age together."""
    if sex.empty or nationality.empty or age.empty:
        return pd.DataFrame()
    description = [*COURSE_KEY, "Grau", "NomeCurso", "UnidadeOrganica", "AnoLetivo"]
    profile = sex[[*description, "NumeroInscritos", "NumeroHomens", "NumeroMulheres", "small_sample"]]
    profile = profile.merge(
        nationality[[*COURSE_KEY, "NumeroPortugueses", "NumeroEstrangeiros"]],
        on=COURSE_KEY,
        how="outer",
    )
    return profile.merge(
        age[[*COURSE_KEY, "NumeroTotalInscritos", *[column for column in AGE_BANDS if column in age]]],
        on=COURSE_KEY,
        how="outer",
    )


def indicators(profile: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sum the counts per group and turn them into percentages (`INDICATORS`).

    Each percentage uses its own total (women + men, Portuguese + foreign, sum of the age
    bands), because a course can have one sheet published and another suppressed.
    """
    sums = profile.groupby(by, as_index=False)[COUNTS].sum(min_count=1)
    sums["pct_women"] = 100 * sums["NumeroMulheres"] / (sums["NumeroMulheres"] + sums["NumeroHomens"])
    sums["pct_foreign"] = (
        100 * sums["NumeroEstrangeiros"] / (sums["NumeroEstrangeiros"] + sums["NumeroPortugueses"])
    )
    sums["pct_25_plus"] = 100 * sums[AGE_25_OR_OVER].sum(axis=1) / sums[list(AGE_BANDS)].sum(axis=1)
    return sums


def latest_ctesp_year(by_year: pd.DataFrame) -> str:
    """The last academic year with CTeSP students in a table of `indicators` by AnoLetivo."""
    return str(by_year.loc[by_year["Grau"] == "CTeSP", "AnoLetivo"].max())


def age_distribution(by_year: pd.DataFrame, year: str) -> pd.DataFrame:
    """% of enrolled students in each age band, per degree, in one academic year (long format)."""
    of_year = by_year[by_year["AnoLetivo"] == year]
    long = of_year.melt(id_vars=["Grau"], value_vars=list(AGE_BANDS), var_name="age", value_name="n")
    long["pct"] = 100 * long["n"] / long.groupby("Grau")["n"].transform("sum")
    long["age"] = long["age"].map(AGE_BANDS)
    return long


def first_year_and_peak(
    by_year: pd.DataFrame, indicator: str, degree: str = "CTeSP"
) -> dict[str, str | float]:
    """The value of `indicator` in the first year with data and in the year it was highest."""
    series = by_year[by_year["Grau"] == degree].set_index("AnoLetivo")[indicator].dropna()
    return {
        "first_year": str(series.index[0]),
        "first_value": float(series.iat[0]),
        "peak_year": str(series.idxmax()),
        "peak_value": float(series.max()),
    }
