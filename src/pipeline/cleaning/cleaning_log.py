"""The record of what the cleaning changed, written to the `cleaning_log` sheet for the report."""

from __future__ import annotations

import pandas as pd

LOG_COLUMNS = ["sheet", "rule", "affected", "detail"]


class CleaningLog:
    """The rows of `cleaning_log`: which rule touched how many rows or columns of which sheet."""

    def __init__(self) -> None:
        self.rows: list[dict[str, str | int]] = []

    def add(self, sheet: str, rule: str, affected: int, detail: str = "") -> None:
        """Record a rule; rules that affected nothing are left out to keep the log short."""
        if affected:
            self.rows.append({"sheet": sheet, "rule": rule, "affected": affected, "detail": detail})

    def frame(self) -> pd.DataFrame:
        """The log as a table."""
        return pd.DataFrame(self.rows, columns=LOG_COLUMNS)
