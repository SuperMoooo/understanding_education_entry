"""Altair charts of the dashboard. They only draw: the tables arrive ready from `analysis`.

Colours (checked for a dark background with a palette validator): the IPT in green and the
other polytechnics in grey, so the IPT stands out; the licenciatura in blue; the three
schools in three colours that are not confused with each other.
"""

from __future__ import annotations

import altair as alt
import pandas as pd

from analysis import cohort
from analysis.data import DEGREES, IPT, POLYTECHNICS

BACKGROUND = "#0e1117"  # Streamlit's dark theme background: separates stacked segments
# One step darker than the theme green (#74BC1F): that one leaves the lightness band
# recommended for marks on a dark background and "glows" more than the other colours.
IPT_COLOUR = "#6eb41d"
POLYTECHNICS_COLOUR = "#8a94a0"
LICENCIATURA_COLOUR = "#1f77b4"
SCHOOL_COLOURS = ["#e76624", "#00a888", "#9887ef"]  # orange, teal, violet

DEGREE_COLOURS = alt.Scale(domain=DEGREES, range=[IPT_COLOUR, LICENCIATURA_COLOUR])
GROUP_COLOURS = alt.Scale(domain=[IPT, POLYTECHNICS], range=[IPT_COLOUR, POLYTECHNICS_COLOUR])
# Path: a diverging scale, losses in red, neutral in grey, completion in blue.
PATH_COLOURS = alt.Scale(
    domain=list(cohort.PATH.values()),
    range=["#c23b3b", "#f09a92", "#6b717b", "#86b6ef", "#2a78d6"],
)
# Path segments dark enough for the number inside to be white.
DARK_SEGMENTS = {cohort.LEFT_YEAR_1, cohort.CHANGED_YEAR_1, cohort.COMPLETED_IN_TIME}
# Below this the number does not fit inside the segment: it stays in the tooltip only.
MIN_PCT_FOR_LABEL = 6
# Height of each horizontal bar, in pixels. With a fixed height for the whole chart,
# Streamlit drops its axis and legend and the bars got squashed (half the names hidden):
# with a height per bar, the chart grows with the number of bars.
BAR_HEIGHT = alt.Step(24)
STACKED_BAR_HEIGHT = alt.Step(36)
# Percentages rounded at the source sometimes add up to 100.1: without this the axis went to 110.
AXIS_0_TO_100 = alt.Scale(domain=[0, 100], nice=False, clamp=True)


def school_colours(schools: pd.Series) -> alt.Scale:
    """One fixed colour per school (in alphabetical order), the same in every chart."""
    names = sorted(schools.dropna().unique())
    return alt.Scale(domain=names, range=SCHOOL_COLOURS[: len(names)])


def ranking(
    ranked: pd.DataFrame,
    column: str,
    title: str,
    number_format: str = ".1f",
    points: bool = False,
) -> alt.Chart:
    """One public polytechnic per row, from the highest value to the lowest; the IPT in green.

    `ranked` comes from `analysis.data.rank_institutions`. With `points=True` it draws points
    on an axis that does not start at zero: meant for grades (13–16), where bars starting at
    zero would hide the differences.
    """
    base = alt.Chart(ranked).encode(
        x=alt.X(f"{column}:Q", title=title, scale=alt.Scale(zero=not points)),
        y=alt.Y("name:N", sort=None, title=None),
        color=alt.condition(
            alt.datum.is_institution, alt.value(IPT_COLOUR), alt.value(POLYTECHNICS_COLOUR)
        ),
        tooltip=[
            "Estabelecimento",
            alt.Tooltip(f"{column}:Q", format=number_format, title=title),
            alt.Tooltip("n_courses:Q", title="courses"),
            alt.Tooltip("students:Q", title="students"),
        ],
    )
    mark = base.mark_circle(size=90, opacity=1) if points else base.mark_bar(cornerRadiusEnd=3)
    return mark.properties(height=BAR_HEIGHT)


def stacked_bars(
    table: pd.DataFrame, y: str, labels: dict[str, str], y_title: str | None = None
) -> alt.Chart:
    """100 % stacked bars: one bar per row of `table`, one segment per column of `labels`."""
    long = table.melt(
        id_vars=[y],
        value_vars=[column for column in labels if column in table],
        var_name="indicator",
        value_name="pct",
    )
    long["order"] = long["indicator"].map({column: i for i, column in enumerate(labels)})
    long["indicator"] = long["indicator"].map(labels)
    return (
        alt.Chart(long)
        .mark_bar(stroke=BACKGROUND, strokeWidth=2)
        .encode(
            x=alt.X("pct:Q", title="% of students", stack="zero", scale=AXIS_0_TO_100),
            y=alt.Y(f"{y}:N", title=y_title, sort=list(table[y])),
            color=alt.Color(
                "indicator:N",
                sort=list(labels.values()),
                title=None,
                legend=alt.Legend(orient="bottom", columns=3),
            ),
            order="order:Q",
            tooltip=[y, "indicator", alt.Tooltip("pct:Q", format=".1f", title="%")],
        )
        .properties(height=STACKED_BAR_HEIGHT)
    )


def path_bars(table: pd.DataFrame, y: str) -> alt.LayerChart:
    """What happened to 100 students who entered: one bar per row of `table`.

    The segments are drawn by hand (start/end) instead of stacked by Altair, so the number
    of each segment sits in its centre.
    """
    long = table.melt(
        id_vars=[y, cohort.STUDENTS],
        value_vars=list(cohort.PATH),
        var_name="part",
        value_name="pct",
    )
    long["pct"] = long["pct"].fillna(0)
    long["outcome"] = long["part"].map(cohort.PATH)
    long["order"] = long["part"].map({part: i for i, part in enumerate(cohort.PATH)})
    long = long.sort_values([y, "order"])
    long["end"] = long.groupby(y)["pct"].cumsum()
    long["start"] = long["end"] - long["pct"]
    long["middle"] = (long["start"] + long["end"]) / 2
    long["dark_background"] = long["part"].isin(DARK_SEGMENTS)

    base = alt.Chart(long).encode(
        y=alt.Y(f"{y}:N", sort=list(table[y]), title=None, axis=alt.Axis(labelLimit=340))
    )
    bars = base.mark_bar(stroke=BACKGROUND, strokeWidth=2).encode(
        x=alt.X("start:Q", title="% of students who entered year 1", scale=AXIS_0_TO_100),
        x2="end:Q",
        color=alt.Color(
            "outcome:N",
            scale=PATH_COLOURS,
            sort=list(cohort.PATH.values()),
            title=None,
            legend=alt.Legend(orient="bottom", columns=3),
        ),
        tooltip=[
            alt.Tooltip(f"{y}:N", title="group"),
            "outcome",
            alt.Tooltip("pct:Q", format=".1f", title="%"),
            alt.Tooltip(f"{cohort.STUDENTS}:Q", title="students who entered"),
        ],
    )
    numbers = (
        base.transform_filter(alt.datum.pct >= MIN_PCT_FOR_LABEL)
        .mark_text(fontSize=11)
        .encode(
            x="middle:Q",
            text=alt.Text("pct:Q", format=".0f"),
            color=alt.condition(
                alt.datum.dark_background, alt.value("#ffffff"), alt.value("#0b0b0b")
            ),
        )
    )
    return (bars + numbers).properties(height=STACKED_BAR_HEIGHT)


def lines(
    table: pd.DataFrame,
    x: str,
    y: str,
    colour: str,
    y_title: str,
    scale: alt.Scale | None = None,
    extra_tooltip: tuple[str, ...] = (),
    zero: bool = True,
) -> alt.Chart:
    """One line per value of `colour`, along `x` (years or editions)."""
    # With a single line the chart title already says what it is; the legend would also
    # show the scale's values that are not in the chart (e.g. "Licenciatura" with no line).
    legend = alt.Undefined if table[colour].nunique() > 1 else None
    return (
        alt.Chart(table)
        .mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2)
        .encode(
            x=alt.X(f"{x}:O", title=None),
            y=alt.Y(f"{y}:Q", title=y_title, scale=alt.Scale(zero=zero)),
            color=alt.Color(f"{colour}:N", title=None, scale=scale or alt.Undefined, legend=legend),
            tooltip=[x, colour, alt.Tooltip(f"{y}:Q", format=".1f"), *extra_tooltip],
        )
    )


def grouped_bars(
    long: pd.DataFrame,
    x: str,
    x_order: list[str] | list[int],
    colour: str,
    scale: alt.Scale,
    x_title: str | None,
    y_title: str,
    facet: str | None = None,
) -> alt.Chart | alt.FacetChart:
    """Side-by-side bars (`colour` within each `x`), optionally one panel per value of `facet`.

    `long` has a `pct` column with the value of each bar.
    """
    chart = (
        alt.Chart(long)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            x=alt.X(f"{x}:N", sort=x_order, title=x_title, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset(f"{colour}:N"),
            y=alt.Y("pct:Q", title=y_title),
            color=alt.Color(f"{colour}:N", scale=scale, title=None),
            tooltip=[field for field in (facet, colour, x) if field]
            + [alt.Tooltip("pct:Q", format=".1f", title="%")],
        )
    )
    if facet is None:
        return chart.properties(height=280)
    return chart.properties(width=320, height=260).facet(column=alt.Column(f"{facet}:N", title=None))


def enrolment_by_school(table: pd.DataFrame) -> alt.Chart:
    """Enrolled students per academic year, stacked by school."""
    return (
        alt.Chart(table)
        .mark_bar(stroke=BACKGROUND, strokeWidth=1)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("enrolled:Q", title="CTeSP students enrolled"),
            color=alt.Color(
                "school:N",
                scale=school_colours(table["school"]),
                title=None,
                legend=alt.Legend(orient="bottom"),
            ),
            tooltip=["year", "school", "enrolled", "courses"],
        )
        .properties(height=320)
    )


def dropout_vs_factor(
    courses: pd.DataFrame, factor: str, label: str, dropout: str, students: str
) -> alt.Chart:
    """One point per course: `factor` on the horizontal axis, dropout on the vertical, size = students."""
    return (
        alt.Chart(courses.dropna(subset=[factor, dropout]))
        .mark_circle(opacity=0.85, stroke=BACKGROUND, strokeWidth=2)
        .encode(
            x=alt.X(f"{factor}:Q", title=label),
            y=alt.Y(f"{dropout}:Q", title="% not found"),
            size=alt.Size(f"{students}:Q", title="students", legend=None),
            color=alt.Color(
                "school:N",
                scale=school_colours(courses["school"]),
                title=None,
                legend=alt.Legend(orient="bottom"),
            ),
            tooltip=[
                "NomeCurso",
                "school",
                alt.Tooltip(f"{dropout}:Q", format=".1f", title="% not found"),
                alt.Tooltip(f"{factor}:Q", format=".1f", title=label),
                alt.Tooltip(f"{students}:Q", title="students"),
            ],
        )
        .properties(height=340)
    )
