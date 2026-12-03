"""Q4 · CTeSP vs licenciatura: how many of those who enter complete, and how fast.

"Expected time" follows the length of each degree: 2 years for CTeSP, 3 (or 4) for the
licenciatura. Each edition follows a different entry cohort in each degree.
"""

from __future__ import annotations

import pandas as pd

from .data import IPT, POLYTECHNICS, weighted_mean

# The rates are cumulative: "up to +3 years" includes those who completed in expected time.
COMPLETION = {
    "PercentagemConclusaoTempoEsperado": "In expected time",
    "PercentagemConclusaoTempoEsperadoMaisUmAno": "Up to +1 year",
    "PercentagemConclusaoTempoEsperadoMaisTresAnos": "Up to +3 years",
}
IN_EXPECTED_TIME = "PercentagemConclusaoTempoEsperado"
STUDENTS = "NumeroInscritosPrimeiroAnoPrimeiraVez"


def ipt_vs_polytechnics(rates: pd.DataFrame, comparison: pd.DataFrame) -> pd.DataFrame:
    """Completion rates at the IPT (latest edition) and at public polytechnics, per degree."""
    columns = [column for column in COMPLETION if column in rates]
    edition = int(rates["edition"].max())
    ipt = weighted_mean(rates[rates["edition"] == edition], ["Grau"], columns, STUDENTS)
    polytechnics = weighted_mean(comparison, ["Grau"], columns, STUDENTS)
    return pd.concat(
        [ipt.assign(group=IPT), polytechnics.assign(group=POLYTECHNICS)], ignore_index=True
    )


def to_long(table: pd.DataFrame) -> pd.DataFrame:
    """One row per degree × group × measure, with the measure's label and the percentage (`pct`)."""
    long = table.melt(
        id_vars=["Grau", "group"],
        value_vars=[column for column in COMPLETION if column in table],
        var_name="measure",
        value_name="pct",
    )
    long["measure"] = long["measure"].map(COMPLETION)
    return long


def cohort_by_degree(rates: pd.DataFrame) -> dict[str, str]:
    """The entry year the latest edition follows, in each degree."""
    of_edition = rates[rates["edition"] == rates["edition"].max()]
    return (
        of_edition.dropna(subset=["AnoInscritosPrimeiroAnoPrimeiraVez"])
        .groupby("Grau")["AnoInscritosPrimeiroAnoPrimeiraVez"]
        .first()
        .to_dict()
    )
