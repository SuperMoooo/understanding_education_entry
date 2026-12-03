"""Check that the numbers quoted in the report (docs/agvd_proj1.pdf) come out of the notebooks."""

from __future__ import annotations

import pandas as pd

# (what the number is, value in the report, value computed now, decimals shown in the report)
ReportNumber = tuple[str, float, float | None, int]


def check_against_report(numbers: list[ReportNumber]) -> pd.DataFrame:
    """A table of report vs computed values; fails if any computed value, rounded as the
    report shows it, differs from the report."""
    table = pd.DataFrame(numbers, columns=["number", "report", "computed", "decimals"])
    table["equal"] = [
        computed is not None and round(computed, decimals) == in_report
        for in_report, computed, decimals in table[["report", "computed", "decimals"]].itertuples(index=False)
    ]
    assert table["equal"].all(), table[~table["equal"]]
    return table
