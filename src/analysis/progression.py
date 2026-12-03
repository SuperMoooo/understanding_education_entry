"""Q5 · Progression: what CTeSP graduates do in the academic year after their diploma.

Source: DGEEC reports by institution (up to 2020/21). It is measured 1 year after
*completing*, so it is a different population from the dropout one (1 year after *entering*).
"""

from __future__ import annotations

import pandas as pd

PROGRESSION = {
    "pct_licenciatura_same_institution": "Licenciatura at the IPT",
    "pct_licenciatura_other_institution": "Licenciatura at another school",
    "pct_other_level": "Other level",
    "pct_not_found": "Not found in higher education",
}


def ctesp_graduates_ipt(ipt_report: pd.DataFrame) -> pd.DataFrame:
    """One row per graduation year, with `pct_licenciatura` = at the IPT + at another school."""
    table = ipt_report.dropna(subset=["graduation_year"]).sort_values("graduation_year").copy()
    table["pct_licenciatura"] = (
        table["pct_licenciatura_same_institution"] + table["pct_licenciatura_other_institution"]
    )
    table["small_sample"] = table["small_sample"].astype(bool)
    table["reports_disagree"] = table["reports_disagree"].astype(bool)
    return table


def reference_year(graduates: pd.DataFrame) -> pd.Series:
    """The latest graduation year that is not a small sample (or the latest, if all are)."""
    reliable = graduates[~graduates["small_sample"]]
    return (reliable if len(reliable) else graduates).iloc[-1]


def share_staying_at_ipt(year: pd.Series) -> float | None:
    """Of the graduates who went on to a licenciatura, the % that stayed at the IPT."""
    if not year["pct_licenciatura"]:
        return None
    return float(100 * year["pct_licenciatura_same_institution"] / year["pct_licenciatura"])


def ipt_vs_national(graduates: pd.DataFrame, national: pd.DataFrame) -> pd.DataFrame:
    """% going on to a licenciatura the next year, IPT and national total, per graduation year.

    The national table shows the integrated master's apart; it is added to the licenciatura
    so it matches the licenciatura column of the per-institution table.
    """
    ipt = graduates[["graduation_year", "pct_licenciatura"]].assign(group="IPT")
    if national.empty:
        return ipt
    national_total = national.assign(
        pct_licenciatura=national["pct_licenciatura"] + national.get("pct_integrated_masters", 0)
    )[["graduation_year", "pct_licenciatura"]].assign(group="National")
    return pd.concat([ipt, national_total], ignore_index=True)


def licenciatura_graduates_continuing(licenciatura_report: pd.DataFrame) -> pd.DataFrame:
    """For comparison: % of the IPT's licenciatura graduates who keep studying the next year."""
    table = licenciatura_report.dropna(subset=["graduation_year"]).copy()
    table["pct_continuing"] = (
        table["pct_further_study_same_institution"] + table["pct_further_study_other_institution"]
    )
    return table.sort_values("graduation_year")
