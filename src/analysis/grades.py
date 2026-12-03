"""Q6 · Final grades of graduates (InfoCursos, 2 academic years of graduates per edition).

Higher grades do not necessarily mean more learning: assessment criteria differ between
courses, degrees and schools.
"""

from __future__ import annotations

import pandas as pd

from .data import IPT, POLYTECHNICS, weighted_mean

GRADES = {f"PercentagemNota{grade}": grade for grade in range(10, 21)}  # column -> grade
GRADUATES = "NumeroDiplomados2AnosRaides"


def mean_grade_from_distribution(table: pd.DataFrame) -> pd.Series:
    """Mean grade from the % of graduates at each whole grade (10 to 20).

    The comparison tables only have the distribution, not the published mean, so the mean
    is rebuilt this way for every school (the IPT included), and the means are comparable.
    """
    columns = [column for column in GRADES if column in table]
    percentages = table[columns]
    return (percentages * [GRADES[c] for c in columns]).sum(axis=1) / percentages.sum(axis=1)


def ipt_vs_polytechnics(final_grades: pd.DataFrame, comparison: pd.DataFrame) -> pd.DataFrame:
    """Grade distribution and mean grade, IPT (latest edition) and polytechnics, per degree."""
    columns = [column for column in GRADES if column in final_grades]
    edition = int(final_grades["edition"].max())
    ipt = weighted_mean(
        final_grades[final_grades["edition"] == edition], ["Grau"], columns, GRADUATES
    )
    polytechnics = weighted_mean(comparison, ["Grau"], columns, GRADUATES)
    table = pd.concat(
        [ipt.assign(group=IPT), polytechnics.assign(group=POLYTECHNICS)], ignore_index=True
    )
    table["mean_grade"] = mean_grade_from_distribution(table)
    return table


def distribution(table: pd.DataFrame) -> pd.DataFrame:
    """One row per degree × group × grade, with the % of graduates (`pct`)."""
    long = table.melt(
        id_vars=["Grau", "group"],
        value_vars=[column for column in GRADES if column in table],
        var_name="grade",
        value_name="pct",
    )
    long["grade"] = long["grade"].map(GRADES)
    return long


def share_between(
    table: pd.DataFrame, degree: str, group: str, lowest_grade: int, highest_grade: int
) -> float:
    """% of the graduates of `degree` and `group` with a grade from `lowest_grade` to `highest_grade`."""
    row = table[(table["Grau"] == degree) & (table["group"] == group)].iloc[0]
    columns = [
        column for column, grade in GRADES.items()
        if lowest_grade <= grade <= highest_grade and column in row
    ]
    return float(row[columns].sum())


def mean_grade_trend(final_grades: pd.DataFrame) -> pd.DataFrame:
    """The published mean final grade (NotaFinalMedia) at the IPT per edition and degree."""
    return weighted_mean(final_grades, ["edition", "Grau"], ["NotaFinalMedia"], GRADUATES)


def comparison_with_mean_grade(comparison: pd.DataFrame) -> pd.DataFrame:
    """The comparison table between polytechnics with the rebuilt mean grade (`mean_grade`)."""
    return comparison.assign(mean_grade=mean_grade_from_distribution(comparison))
