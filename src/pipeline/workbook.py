"""Write and read the workbooks the pipeline produces (one Excel file plus one CSV per sheet)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config

# Codes have leading zeros ("0903"): read as text so they survive.
CODE_COLUMNS = ("CodigoEstabelecimento", "CodigoUnidadeOrganica", "CodigoCurso")


def write(sheets: dict[str, pd.DataFrame], xlsx: Path) -> None:
    """Write sheets to an Excel workbook plus one CSV per sheet in the same folder."""
    xlsx.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(xlsx, engine="openpyxl") as excel:
        for name, sheet in sheets.items():
            sheet.to_excel(excel, sheet_name=name, index=False)
    for name, sheet in sheets.items():
        sheet.to_csv(xlsx.parent / f"{name}.csv", index=False, encoding="utf-8")
    print(f"wrote {xlsx.relative_to(config.ROOT)} ({len(sheets)} sheets) + CSVs")


def read(xlsx: Path) -> dict[str, pd.DataFrame]:
    """Read every sheet of a workbook written by `write`, codes kept as text."""
    return pd.read_excel(xlsx, sheet_name=None, dtype={column: str for column in CODE_COLUMNS})
