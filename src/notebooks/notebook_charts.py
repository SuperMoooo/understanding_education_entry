"""Matplotlib style and colours shared by the six notebooks (the dashboard uses Altair instead).

Colours (checked for a white background): the IPT in green and the other polytechnics in grey,
the licenciatura in blue, the three schools in orange, teal and violet.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.data import IPT, POLYTECHNICS

IPT_COLOUR, OTHERS_COLOUR, LICENCIATURA_COLOUR = "#5a9a14", "#8a94a0", "#1f77b4"
# The licenciatura first: it has every year, so it fixes the order of the horizontal axis.
DEGREE_COLOURS = {"Licenciatura": LICENCIATURA_COLOUR, "CTeSP": IPT_COLOUR}
GROUP_COLOURS = {IPT: IPT_COLOUR, POLYTECHNICS: OTHERS_COLOUR}
SCHOOL_COLOURS = ["#f47230", "#00b894", "#6a4ce2"]
# Height per bar of a ranking, in inches, plus room for the axis.
RANKING_BAR_INCHES, RANKING_MARGIN_INCHES = 0.22, 0.8


def use_notebook_style() -> None:
    """Pandas display options and the matplotlib look used in every notebook."""
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:.2f}".format)
    plt.rcParams.update({
        "figure.figsize": (9, 3.6),
        "figure.dpi": 110,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "#e6e6e6",
        "grid.linewidth": 0.6,
        "lines.linewidth": 2,
        "lines.markersize": 5,
        "font.size": 9,
        "legend.frameon": False,
    })


def plot_ranking(ranked: pd.DataFrame, column: str, title: str) -> None:
    """Horizontal bars, one polytechnic per row (highest value on top); the IPT in green.

    `ranked` comes from `analysis.data.rank_institutions`.
    """
    colours = np.where(ranked["is_institution"], IPT_COLOUR, OTHERS_COLOUR)
    _, axis = plt.subplots(figsize=(7, RANKING_BAR_INCHES * len(ranked) + RANKING_MARGIN_INCHES))
    axis.barh(ranked["name"], ranked[column], color=colours, height=0.7)
    axis.invert_yaxis()  # the highest value on top
    axis.set_xlabel(title)
    axis.grid(axis="y", visible=False)
    plt.show()
