"""Presentation: the path of CTeSP students at the Polytechnic of Tomar (IPT / UPTomar).

Run from the project root:
    uv run pipeline                           # builds data/processed/ (only if it is missing)
    uv run streamlit run src/dashboard/app.py

This file only presents. The calculations live in `analysis/` (the same ones the notebooks in
src/notebooks/ use, where the exploration and the tests are) and the charts in charts.py.
One tab per question, in the order of the student's path: who enrols -> how many enrol ->
how many drop out -> how many complete -> how many go on -> with what grade they leave.
Each tab opens with the answer; the numbers are computed, not written by hand.
"""

import charts  # same folder: streamlit puts the script's folder on sys.path
import pandas as pd
import streamlit as st

from analysis import (
    cohort,
    completion,
    data,
    demand,
    dropout,
    grades,
    progression,
    student_profile,
)
from analysis.data import IPT, POLYTECHNICS, SMALL_SAMPLE_MAX_N

# The report's threshold (section 7) for the list of courses to review first.
HIGH_DROPOUT_THRESHOLD = 48
# Below this, a course has too few students for a reliable value (one student = 3+ pp).
FEW_STUDENTS = 30

# How each profile indicator reads in a sentence ("CTeSP has more foreign students").
WHO = {
    "pct_women": "women",
    "pct_foreign": "foreign students",
    "pct_25_plus": "students aged 25 or over",
}

# st.cache_data keeps every CSV read: Streamlit reruns the script on every click.
load = st.cache_data(data.load)


# --------------------------------------------------------------------------- text
def pct(number: float, decimals: int = 1) -> str:
    """A percentage to display: 36.9%."""
    return f"{number:.{decimals}f}%"


def more_or_fewer(difference: float) -> str:
    """"more" if the difference is positive, "fewer" otherwise."""
    return "more" if difference > 0 else "fewer"


def join_words(items: list[str]) -> str:
    """["a", "b", "c"] -> "a, b and c"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def ordinal(number: int) -> str:
    """1 -> "1st", 2 -> "2nd", 3 -> "3rd", 4 -> "4th", 11 -> "11th", 22 -> "22nd"."""
    # 11, 12 and 13 take "th" although they end in 1, 2 and 3.
    if 11 <= number % 100 <= 13:
        return f"{number}th"
    return f"{number}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th') }"


def ranking_caption(ranked: pd.DataFrame, when: str) -> None:
    """Write the IPT's position (1 = highest value) below a ranking."""
    position = data.ipt_position(ranked)
    if position is not None:
        st.caption(
            f"Tomar: {ordinal(position)} highest value among {len(ranked)} public polytechnics ({when})."
        )


def show_ranking(
    comparison: pd.DataFrame,
    degree: str,
    column: str,
    title: str,
    when: str,
    number_format: str = ".1f",
    points: bool = False,
    students_column: str | None = None,
) -> None:
    """Ranking of the public polytechnics in one degree, with the IPT's position below."""
    ranked = data.rank_institutions(comparison, degree, column, students_column)
    if ranked.empty:
        st.info("No comparison data.")
        return
    st.altair_chart(charts.ranking(ranked, column, title, number_format, points), width="stretch")
    ranking_caption(ranked, when)


# --------------------------------------------------------------------------- 1. profile
def show_who_enrols(course_profiles: pd.DataFrame) -> None:
    """Q1: profile of enrolled students (sex, nationality, age), CTeSP vs licenciatura."""
    if course_profiles.empty:
        st.info("No profile data.")
        return
    by_year = student_profile.indicators(course_profiles, ["AnoLetivo", "Grau"])
    year = student_profile.latest_ctesp_year(by_year)
    of_year = by_year[by_year["AnoLetivo"] == year].set_index("Grau")
    ctesp, licenciatura = of_year.loc["CTeSP"], of_year.loc["Licenciatura"]

    differences = [
        f"{more_or_fewer(ctesp[indicator] - licenciatura[indicator])} {WHO[indicator]}"
        for indicator in student_profile.INDICATORS
    ]
    st.subheader(f"Compared with the licenciatura, CTeSP has {join_words(differences)}")
    st.caption(
        f"Every student enrolled at the IPT in {year} (all years of the course): "
        f"{ctesp['NumeroInscritos']:.0f} in CTeSP and {licenciatura['NumeroInscritos']:.0f} in "
        "licenciatura. Only IPT data: the pipeline does not extract these sheets for other schools."
    )
    for column, (indicator, label) in zip(st.columns(3), student_profile.INDICATORS.items(), strict=True):
        column.metric(
            f"{label} · CTeSP ({year})",
            pct(ctesp[indicator]),
            delta=f"{ctesp[indicator] - licenciatura[indicator]:+.1f} pp vs licenciatura",
            delta_color="off",
        )

    st.markdown(f"#### Age of enrolled students ({year})")
    st.altair_chart(
        charts.grouped_bars(
            student_profile.age_distribution(by_year, year),
            x="age",
            x_order=list(student_profile.AGE_BANDS.values()),
            colour="Grau",
            scale=charts.DEGREE_COLOURS,
            x_title="Age",
            y_title="% of enrolled students",
        ),
        width="stretch",
    )
    st.caption(
        "The 25–27, 28–30, 31–39 and 40+ bands group several ages: compare the bars between "
        "degrees, not the height between bands."
    )

    st.markdown("#### Trend")
    for column, (indicator, label) in zip(st.columns(3), student_profile.INDICATORS.items(), strict=True):
        column.altair_chart(
            charts.lines(
                by_year,
                "AnoLetivo",
                indicator,
                "Grau",
                label,
                scale=charts.DEGREE_COLOURS,
                extra_tooltip=("NumeroInscritos",),
            ).properties(height=240),
            width="stretch",
        )
    foreign = student_profile.first_year_and_peak(by_year, "pct_foreign")
    older = student_profile.first_year_and_peak(by_year, "pct_25_plus")
    st.markdown(
        "The change over time is larger than the difference between degrees: in CTeSP, foreign "
        f"students went from {pct(foreign['first_value'])} ({foreign['first_year']}) to "
        f"{pct(foreign['peak_value'])} ({foreign['peak_year']}), and students aged 25 or over "
        f"from {pct(older['first_value'])} to {pct(older['peak_value'])} ({older['peak_year']})."
    )


# --------------------------------------------------------------------------- 2. demand
def show_demand(enrolled: pd.DataFrame) -> None:
    """Q2: the number of CTeSP students over time, per school and per course."""
    if enrolled.empty:
        st.info("No enrolment data.")
        return
    ctesp = demand.ctesp_enrolment(enrolled)
    summary = demand.summarise(demand.totals_by_year(ctesp))

    if summary.peak_year == summary.current_year:
        st.subheader(
            f"CTeSP enrolment grew {summary.change_since_base:.0f}% since {summary.base_year} "
            "and is at its peak"
        )
    else:
        st.subheader(
            f"CTeSP enrolment grew {summary.change_since_base:.0f}% since {summary.base_year}, "
            f"but fell {abs(summary.change_since_peak):.0f}% from the {summary.peak_year} peak"
        )
    st.caption(
        "Number of enrolled students (all years of the course) per academic year, InfoCursos. "
        "It measures actual demand, not places offered, which no public source publishes. "
        f"Base = {summary.base_year}, the 1st year with at least {demand.MIN_COURSES_FULL_YEAR} courses."
    )
    column_1, column_2, column_3 = st.columns(3)
    column_1.metric(
        f"CTeSP students ({summary.current_year})",
        f"{summary.current_enrolled}",
        delta=f"{summary.change_since_base:+.0f}% since {summary.base_year}",
    )
    column_2.metric(f"Peak ({summary.peak_year})", f"{summary.peak_enrolled}")
    column_3.metric(
        f"Active courses ({summary.current_year})",
        f"{summary.current_courses}",
        delta=f"{summary.current_courses - summary.base_courses:+d} since {summary.base_year}",
        delta_color="off",
    )

    by_school = demand.enrolment_by_school(ctesp)
    st.altair_chart(charts.enrolment_by_school(by_school), width="stretch")
    last_year = demand.change_in_last_year(by_school)
    st.caption(
        f"From {last_year['year_before'].iat[0]} to {last_year['year_after'].iat[0]}: "
        + "; ".join(f"{row.school} {row.before:.0f} → {row.after:.0f}" for row in last_year.itertuples())
        + "."
    )

    st.markdown("#### Which courses grow, shrink, opened or closed?")
    by_course = demand.trend_by_course(ctesp)
    years = sorted(ctesp["year"].unique())
    st.dataframe(
        by_course,
        hide_index=True,
        width="stretch",
        column_config={
            "trend": st.column_config.LineChartColumn(f"trend {years[0]}–{years[-1]}", y_min=0)
        },
    )
    st.caption(
        f"“New” = opened in the last {demand.NEW_COURSE_YEARS} years. “Closed” = no students in "
        "the latest year. A restructured course can change code and show up as closed + new."
    )


# --------------------------------------------------------------------------- 3. dropout
def show_dropout(
    situation: pd.DataFrame,
    comparison: pd.DataFrame,
    course_profiles: pd.DataFrame,
    cohorts: pd.DataFrame,
) -> None:
    """Q3: CTeSP dropout, against the other polytechnics, by year of the course, school and course."""
    edition = dropout.latest_edition(situation)
    situation_now = dropout.ipt_vs_polytechnics(situation, comparison)
    dropout_ipt = data.value(situation_now, dropout.DROPOUT, "CTeSP", IPT)
    dropout_polytechnics = data.value(situation_now, dropout.DROPOUT, "CTeSP", POLYTECHNICS)
    dropout_licenciatura = data.value(situation_now, dropout.DROPOUT, "Licenciatura", IPT)
    if dropout_ipt is None or dropout_polytechnics is None or dropout_licenciatura is None:
        st.info("No dropout data for the latest edition.")
        return

    st.subheader(
        f"{pct(dropout_ipt)} of new CTeSP students are not in higher education one year later: "
        f"{dropout_ipt - dropout_polytechnics:+.1f} pp against the public polytechnics"
    )
    st.caption(
        "Students enrolled in year 1 for the first time (2 cohorts per edition), 1 year later. "
        "“Not found in higher education” is the best proxy for dropout, but it includes "
        "students who went to study abroad or stopped and came back later."
    )
    column_1, column_2, column_3 = st.columns(3)
    column_1.metric(
        "CTeSP dropout · IPT",
        pct(dropout_ipt),
        delta=f"{dropout_ipt - dropout_polytechnics:+.1f} pp vs polytechnics",
        delta_color="inverse",  # more dropout is worse: the arrow turns red
    )
    column_2.metric("CTeSP dropout · public polytechnics", pct(dropout_polytechnics))
    column_3.metric("Licenciatura dropout · IPT", pct(dropout_licenciatura))

    st.altair_chart(
        charts.stacked_bars(situation_now, "group_label", dropout.SITUATION), width="stretch"
    )
    st.caption(f"InfoCursos edition {edition}. Means weighted by the number of students of each course.")

    st.markdown("#### Comparison with the other public polytechnics (CTeSP)")
    show_ranking(
        comparison, "CTeSP", dropout.DROPOUT, "% not found in higher education",
        when=f"edition {edition}",
    )

    st.markdown("#### Trend at the IPT")
    ctesp_series = dropout.series(situation).query("Grau == 'CTeSP'")
    st.altair_chart(
        charts.lines(
            ctesp_series,
            "edition",
            dropout.DROPOUT,
            "Grau",
            "% not found",
            scale=charts.DEGREE_COLOURS,
            extra_tooltip=("cohorts", "n_courses"),
        ),
        width="stretch",
    )
    st.caption("CTeSP only appears in InfoCursos from the 2019 edition.")

    show_year_students_leave(situation, cohorts)
    show_school_or_course(situation, course_profiles, edition)


def show_year_students_leave(situation: pd.DataFrame, cohorts: pd.DataFrame) -> None:
    """Q3: the same CTeSP cohort followed to the end: do they leave in year 1 or later?"""
    st.markdown("### Do they leave in year 1 or year 2?")
    path = cohort.ipt_vs_polytechnics(cohorts) if not cohorts.empty else pd.DataFrame()
    if path.empty or not ((path["Grau"] == "CTeSP") & (path["group"] == IPT)).any():
        st.info("No data to follow a CTeSP cohort to the end of the course.")
        return
    ctesp_path = path[path["Grau"] == "CTeSP"]
    ipt = ctesp_path[ctesp_path["group"] == IPT].iloc[0]
    polytechnics = ctesp_path[ctesp_path["group"] == POLYTECHNICS].iloc[0]
    entry_years = cohort.followed_cohorts(cohorts)["CTeSP"]

    st.caption(
        f"The same students followed from year 1 to the diploma: they entered CTeSP in "
        f"{entry_years}. Links, course by course, the situation 1 year after entering with the "
        "completion rate. “Year 2 or later” = still in the course 1 year after entering, but "
        "had not completed it 3 years after the expected time (5 years after entering)."
    )
    for column, indicator, label in zip(
        st.columns(3),
        (cohort.LEFT_YEAR_1, cohort.LEFT_LATER, cohort.NOT_COMPLETING_AFTER_YEAR_1),
        (
            "Leave in year 1 · IPT",
            "Leave in year 2 or later · IPT",
            "Of those who pass year 1, do not complete",
        ),
        strict=True,
    ):
        column.metric(
            label,
            pct(ipt[indicator]),
            delta=f"{ipt[indicator] - polytechnics[indicator]:+.1f} pp vs polytechnics",
            delta_color="inverse",
        )
    st.altair_chart(charts.path_bars(ctesp_path, "group_label"), width="stretch")
    difference_year_1 = ipt[cohort.LEFT_YEAR_1] - polytechnics[cohort.LEFT_YEAR_1]
    difference_later = ipt[cohort.LEFT_LATER] - polytechnics[cohort.LEFT_LATER]
    st.markdown(
        f"For every **100 students** who enter a CTeSP at the IPT, **{ipt[cohort.LEFT_YEAR_1]:.0f}** "
        f"leave higher education in year 1 and **{ipt[cohort.CHANGED_YEAR_1]:.0f}** change "
        f"course or school; another **{ipt[cohort.LEFT_LATER]:.0f}** pass year 1 but never "
        "complete. Against the public polytechnics, the gap is mostly "
        f"**{'in year 1' if difference_year_1 > difference_later else 'in year 2 or later'}** "
        f"({difference_year_1:+.1f} pp in year 1, {difference_later:+.1f} pp later)."
    )
    situation_of_cohort = situation[
        (situation["edition"] == cohort.followed_edition(cohorts, "CTeSP"))
        & (situation["Grau"] == "CTeSP")
    ]
    st.caption(
        f"IPT: {int(ipt['n_courses'])} of {len(situation_of_cohort)} courses and "
        f"{ipt[cohort.STUDENTS]:.0f} of {situation_of_cohort[dropout.STUDENTS].sum():.0f} students; "
        "the other courses have no completion rate published for all their cohorts. "
        f"Public polytechnics: {int(polytechnics['n_courses'])} courses, "
        f"{polytechnics[cohort.STUDENTS]:.0f} students (IPT included). “Left in year 2 or later” "
        "also includes those who changed course later and the few still enrolled 5 years later."
    )

    st.markdown("#### Comparison with the other public polytechnics (CTeSP)")
    by_institution = cohort.by_institution(cohorts)
    column_1, column_2 = st.columns(2)
    with column_1:
        st.markdown("**Leave in year 1**")
        show_ranking(
            by_institution, "CTeSP", cohort.LEFT_YEAR_1, "% left in year 1",
            when=f"entries {entry_years}", students_column=cohort.STUDENTS,
        )
    with column_2:
        st.markdown("**Leave in year 2 or later**")
        show_ranking(
            by_institution, "CTeSP", cohort.LEFT_LATER, "% left in year 2 or later",
            when=f"entries {entry_years}", students_column=cohort.STUDENTS,
        )

    st.markdown("#### By course (IPT, CTeSP)")
    courses = cohort.ipt_courses(cohorts, "CTeSP")
    st.altair_chart(charts.path_bars(courses, "course"), width="stretch")
    st.caption(
        "Sorted by the total who left without completing (year 1 + later). In courses with few "
        "students, one student moves the value several percentage points."
    )


def show_school_or_course(
    situation: pd.DataFrame, course_profiles: pd.DataFrame, edition: int
) -> None:
    """Q3: does dropout depend on the school, or on the size or profile of the course?"""
    st.markdown("### Does dropout depend on the school or on the course?")
    by_school = dropout.by_school(situation)
    courses = dropout.ctesp_courses(situation, course_profiles, edition)
    correlations = dropout.correlations_with_dropout(courses)

    schools_column, courses_column = st.columns([1, 1])
    with schools_column:
        show_schools_edition_by_edition(by_school, edition)
    with courses_column:
        # the factor with the strongest association in this edition (the table is sorted by |ρ|)
        show_strongest_factor(situation, course_profiles, courses, correlations.iloc[0], edition)

    st.markdown(f"#### Course size and profile vs dropout (edition {edition})")
    st.dataframe(
        correlations[["factor", "rho", "strength", "n_courses"]].rename(columns={"rho": "Spearman ρ"}),
        hide_index=True,
        column_config={"Spearman ρ": st.column_config.NumberColumn(format="%+.2f")},
    )

    st.markdown(f"#### CTeSP courses (edition {edition})")
    columns = dropout.situation_columns(situation)
    table = (
        courses[["NomeCurso", "school", dropout.STUDENTS, *columns, "small_sample"]]
        .rename(columns={dropout.STUDENTS: "n students", **dropout.SITUATION})
        .sort_values(dropout.SITUATION[dropout.DROPOUT], ascending=False)
    )
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            label: st.column_config.NumberColumn(format="%.1f %%")
            for label in dropout.SITUATION.values()
        },
    )


def show_schools_edition_by_edition(by_school: pd.DataFrame, edition: int) -> None:
    """Dropout per school in each edition: if the lines cross, the school does not explain it."""
    st.markdown("**By school, edition by edition**")
    st.altair_chart(
        charts.lines(
            by_school,
            "edition",
            dropout.DROPOUT,
            "school",
            "% not found",
            scale=charts.school_colours(by_school["school"]),
            extra_tooltip=("n_courses",),
        ).properties(height=340),
        width="stretch",
    )
    ever_lowest = dropout.schools_ever_lowest(by_school)
    now = by_school[by_school["edition"] == edition].sort_values(dropout.DROPOUT, ascending=False)
    st.caption(
        f"Edition {edition}: "
        + ", ".join(f"{row.school} {pct(getattr(row, dropout.DROPOUT))}" for row in now.itertuples())
        + f". {len(ever_lowest)} different schools have had the lowest dropout: the order "
        "changes from edition to edition, so the school does not explain dropout in a stable way."
    )


def show_strongest_factor(
    situation: pd.DataFrame,
    course_profiles: pd.DataFrame,
    courses: pd.DataFrame,
    strongest: pd.Series,
    edition: int,
) -> None:
    """One point per course: dropout vs the most associated factor, and whether it repeats."""
    st.markdown(f"**By course: dropout vs {strongest['factor']}**")
    st.altair_chart(
        charts.dropout_vs_factor(
            courses, strongest["column"], strongest["factor"], dropout.DROPOUT, dropout.STUDENTS
        ),
        width="stretch",
    )
    # A correlation in a single edition can be chance: show its range in the other editions.
    by_edition = dropout.correlation_by_edition(situation, course_profiles, strongest["column"])
    earlier = by_edition[by_edition["edition"] != edition]
    st.caption(
        f"Spearman ρ = {strongest['rho']:+.2f} ({strongest['strength']}, {strongest['n_courses']} "
        f"courses, edition {edition}). In earlier editions, ρ ranged from "
        f"{earlier['rho'].min():+.2f} to {earlier['rho'].max():+.2f}: the association does not "
        "repeat in a stable way. It is an association between courses, not proof of cause."
    )


# --------------------------------------------------------------------------- 4. CTeSP vs licenciatura
def show_ctesp_vs_licenciatura(
    situation: pd.DataFrame,
    rates: pd.DataFrame,
    rates_comparison: pd.DataFrame,
    cohorts: pd.DataFrame,
) -> None:
    """Q4: dropout, completion and the year students are lost, CTeSP vs licenciatura."""
    if rates.empty:
        st.info("No completion data.")
        return
    edition = int(rates["edition"].max())
    completion_now = completion.ipt_vs_polytechnics(rates, rates_comparison)
    in_time_ipt = data.value(completion_now, completion.IN_EXPECTED_TIME, "CTeSP", IPT)
    in_time_polytechnics = data.value(completion_now, completion.IN_EXPECTED_TIME, "CTeSP", POLYTECHNICS)
    if in_time_ipt is None or in_time_polytechnics is None:
        st.info("No CTeSP completion data for the latest edition.")
        return

    st.subheader(
        f"Only {pct(in_time_ipt)} of the IPT's CTeSP students complete in the expected time, "
        f"against {pct(in_time_polytechnics)} at the public polytechnics"
    )
    st.caption(
        "CTeSP lasts 2 years and the licenciatura 3. “Expected time” follows the length of each."
    )

    st.markdown("#### Dropout (1 year after entering)")
    st.altair_chart(
        charts.lines(
            dropout.series(situation),
            "edition",
            dropout.DROPOUT,
            "Grau",
            "% not found",
            scale=charts.DEGREE_COLOURS,
            extra_tooltip=("cohorts",),
        ),
        width="stretch",
    )

    st.markdown("#### Completion")
    st.altair_chart(
        charts.grouped_bars(
            completion.to_long(completion_now),
            x="measure",
            x_order=list(completion.COMPLETION.values()),
            colour="group",
            scale=charts.GROUP_COLOURS,
            x_title=None,
            y_title="% who completed",
            facet="Grau",
        )
    )
    st.caption(
        f"Edition {edition}; students who entered in "
        + "; ".join(f"{year} ({degree})" for degree, year in completion.cohort_by_degree(rates).items())
        + ". Each degree follows a different cohort."
    )
    for column, degree in zip(st.columns(2), data.DEGREES, strict=True):
        with column:
            st.markdown(f"**{degree}: % who completed in the expected time**")
            show_ranking(
                rates_comparison, degree, completion.IN_EXPECTED_TIME,
                "% completed in expected time", when=f"edition {edition}",
            )
    show_path_by_degree(cohorts)


def show_path_by_degree(cohorts: pd.DataFrame) -> None:
    """Q4: in which year of the course students are lost, CTeSP vs licenciatura, IPT vs polytechnics."""
    st.markdown("#### In which year of the course are students lost?")
    if cohorts.empty:
        st.info("No data to follow a cohort to the end of the course.")
        return
    path = cohort.ipt_vs_polytechnics(cohorts)
    st.altair_chart(charts.path_bars(path, "group_label"), width="stretch")
    ipt_path = path[path["group"] == IPT].set_index("Grau")
    if set(data.DEGREES) <= set(ipt_path.index):
        sentences = [
            f"{degree} loses more students "
            f"**{'in year 1' if row[cohort.LEFT_YEAR_1] > row[cohort.LEFT_LATER] else 'in year 2 or later'}** "
            f"({row[cohort.LEFT_YEAR_1]:.0f} against {row[cohort.LEFT_LATER]:.0f} of every 100 who enter)"
            for degree, row in ipt_path.loc[data.DEGREES].iterrows()
        ]
        st.markdown("At the IPT, " + "; ".join(sentences) + ".")
    only_3_year_licenciaturas = cohort.course_lengths(cohorts, "Licenciatura") == {3}
    st.caption(
        "The same students followed from entry to diploma (situation 1 year after entering + "
        "completion rate, course by course). Entries: "
        + "; ".join(f"{degree} {years}" for degree, years in cohort.followed_cohorts(cohorts).items())
        + ". "
        + ("Only 3-year licenciaturas: the 4-year ones follow another cohort. "
           if only_3_year_licenciaturas else "")
        + "In the licenciatura, “year 2 or later” covers two years of the course (2nd and 3rd); "
        "in CTeSP, only the 2nd."
    )


# --------------------------------------------------------------------------- 5. progression
def show_progression(
    ipt_report: pd.DataFrame, national: pd.DataFrame, licenciatura_report: pd.DataFrame
) -> None:
    """Q5: how many CTeSP graduates go on to a licenciatura, and whether they stay at the IPT."""
    if ipt_report.empty:
        st.info("No DGEEC data for CTeSP.")
        return
    graduates = progression.ctesp_graduates_ipt(ipt_report)
    reference = progression.reference_year(graduates)
    staying_at_ipt = progression.share_staying_at_ipt(reference)

    st.subheader(
        f"{reference['pct_licenciatura']:.0f}% of the {reference['graduation_year']} CTeSP "
        "graduates went on to a licenciatura"
        + (f", and {staying_at_ipt:.0f}% of those stayed at the IPT" if staying_at_ipt is not None else "")
    )
    st.caption(
        "Situation in the academic year after the diploma (DGEEC reports by institution). "
        "Measured 1 year after *completing*, not after entering."
    )
    column_1, column_2, column_3 = st.columns(3)
    column_1.metric(
        f"Go on to a licenciatura ({reference['graduation_year']})",
        f"{reference['pct_licenciatura']:.0f}%",
    )
    if staying_at_ipt is not None:
        column_2.metric("Of those, stay at the IPT", f"{staying_at_ipt:.0f}%")
    column_3.metric("CTeSP graduates that year", f"{int(reference['n_graduates'])}")

    graduates["year"] = (
        graduates["graduation_year"] + " (n=" + graduates["n_graduates"].astype(int).astype(str) + ")"
    )
    st.altair_chart(
        charts.stacked_bars(graduates, "year", progression.PROGRESSION, "Graduation year"),
        width="stretch",
    )

    st.markdown("#### IPT vs national: % going on to a licenciatura")
    st.altair_chart(
        charts.lines(
            progression.ipt_vs_national(graduates, national),
            "graduation_year",
            "pct_licenciatura",
            "group",
            "%",
        ),
        width="stretch",
    )
    if not licenciatura_report.empty:
        continuing = progression.licenciatura_graduates_continuing(licenciatura_report)
        st.caption(
            "For comparison: among the IPT's licenciatura graduates, only "
            f"{continuing['pct_continuing'].min():.0f}–{continuing['pct_continuing'].max():.0f}% "
            f"kept studying the next year ({continuing['graduation_year'].iat[0]} to "
            f"{continuing['graduation_year'].iat[-1]}). CTeSP works much more as a bridge."
        )

    if graduates["small_sample"].any():
        st.warning(
            f"Years with {SMALL_SAMPLE_MAX_N} or fewer graduates (unreliable): "
            + ", ".join(graduates.loc[graduates["small_sample"], "graduation_year"])
        )
    if graduates["reports_disagree"].any():
        st.warning("Some years have different values in different reports (the newest is used).")
    st.info(
        "**Why change school?** The data shows *how many* go to another school, but not *why*. "
        "Explaining that (courses on offer, conditions, location) would need another source, "
        "for example a survey."
    )


# --------------------------------------------------------------------------- 6. grades
def show_grades(final_grades: pd.DataFrame, comparison: pd.DataFrame) -> None:
    """Q6: final grade of CTeSP graduates against the licenciatura and the other polytechnics."""
    if final_grades.empty:
        st.info("No grade data.")
        return
    edition = int(final_grades["edition"].max())
    grades_now = grades.ipt_vs_polytechnics(final_grades, comparison)
    mean_ipt = data.value(grades_now, "mean_grade", "CTeSP", IPT)
    mean_polytechnics = data.value(grades_now, "mean_grade", "CTeSP", POLYTECHNICS)
    if mean_ipt is None or mean_polytechnics is None:
        st.info("No CTeSP grade data for the latest edition.")
        return
    # Equal to the 2nd decimal place: that is how they appear on screen.
    if round(mean_ipt, 2) == round(mean_polytechnics, 2):
        comparative = "equal to"
    else:
        comparative = "above" if mean_ipt > mean_polytechnics else "below"

    st.subheader(
        f"The IPT's CTeSP graduates finish with a mean of {mean_ipt:.2f}, "
        f"{comparative} the public polytechnics ({mean_polytechnics:.2f})"
    )
    st.caption(
        "Final grade of graduates (2 years of graduates per edition), InfoCursos. Higher grades "
        "do not necessarily mean more learning: assessment criteria differ between courses, "
        "degrees and schools."
    )
    show_mean_grades(grades_now)

    st.markdown(f"#### Grade distribution (edition {edition})")
    st.altair_chart(
        charts.grouped_bars(
            grades.distribution(grades_now),
            x="grade",
            x_order=list(grades.GRADES.values()),
            colour="group",
            scale=charts.GROUP_COLOURS,
            x_title="Final grade",
            y_title="% of graduates",
            facet="Grau",
        )
    )
    st.markdown(
        f"At the IPT, {grades.share_between(grades_now, 'CTeSP', IPT, 14, 16):.0f}% of CTeSP "
        "graduates finish with 14 to 16; in the licenciatura, "
        f"{grades.share_between(grades_now, 'Licenciatura', IPT, 12, 13):.0f}% finish with 12 or 13."
    )

    st.markdown("#### Trend of the mean grade at the IPT")
    st.altair_chart(
        charts.lines(
            grades.mean_grade_trend(final_grades),
            "edition",
            "NotaFinalMedia",
            "Grau",
            "Mean final grade",
            scale=charts.DEGREE_COLOURS,
            zero=False,
        ),
        width="stretch",
    )

    st.markdown("#### Comparison with the other public polytechnics")
    comparison_with_mean = grades.comparison_with_mean_grade(comparison)
    for column, degree in zip(st.columns(2), data.DEGREES, strict=True):
        with column:
            st.markdown(f"**{degree}**")
            show_ranking(
                comparison_with_mean, degree, "mean_grade", "Mean final grade",
                when=f"edition {edition}", number_format=".2f", points=True,
            )


def show_mean_grades(grades_now: pd.DataFrame) -> None:
    """Four metrics side by side: mean grade of each degree, at the IPT and at public polytechnics."""
    degree_and_group = [(degree, group) for degree in data.DEGREES for group in (IPT, POLYTECHNICS)]
    for column, (degree, group) in zip(st.columns(4), degree_and_group, strict=True):
        mean = data.value(grades_now, "mean_grade", degree, group)
        if mean is not None:
            label = "IPT" if group == IPT else "polytechnics"
            column.metric(f"Mean grade {degree} · {label}", f"{mean:.2f}")


# --------------------------------------------------------------------------- conclusions
def show_conclusions(
    situation: pd.DataFrame,
    situation_comparison: pd.DataFrame,
    course_profiles: pd.DataFrame,
    rates: pd.DataFrame,
    rates_comparison: pd.DataFrame,
    ipt_report: pd.DataFrame,
) -> None:
    """The report's five conclusions and recommendations, with the numbers computed now."""
    st.subheader("Conclusions and recommendations")
    edition = dropout.latest_edition(situation)
    show_conclusion_dropout(situation, situation_comparison)
    show_conclusion_courses(situation, course_profiles, edition)
    show_conclusion_foreign_students(situation, course_profiles, edition)
    show_conclusion_completion(rates, rates_comparison)
    show_conclusion_progression(ipt_report)


def show_conclusion_dropout(situation: pd.DataFrame, situation_comparison: pd.DataFrame) -> None:
    """Conclusion 1: CTeSP dropout at the IPT against the public polytechnics."""
    situation_now = dropout.ipt_vs_polytechnics(situation, situation_comparison)
    dropout_ipt = data.value(situation_now, dropout.DROPOUT, "CTeSP", IPT)
    dropout_polytechnics = data.value(situation_now, dropout.DROPOUT, "CTeSP", POLYTECHNICS)
    if dropout_ipt is None or dropout_polytechnics is None:
        return
    ranked = data.rank_institutions(situation_comparison, "CTeSP", dropout.DROPOUT)
    position = data.ipt_position(ranked)
    st.markdown(
        f"**1. Dropout is the main problem.** {pct(dropout_ipt)} of new CTeSP students are not "
        f"in higher education one year later ({dropout_ipt - dropout_polytechnics:+.1f} pp against "
        f"the public polytechnics; {ordinal(position) if position else '?'} highest of {len(ranked)}). "
        "Follow-up in year 1 is recommended.  \n"
        "*Uncertainty:* “not found” is not the same as dropout."
    )


def show_conclusion_courses(situation: pd.DataFrame, course_profiles: pd.DataFrame, edition: int) -> None:
    """Conclusion 2: the courses with most dropout, to review first."""
    courses = dropout.ctesp_courses(situation, course_profiles, edition)
    to_review = dropout.courses_above(courses, HIGH_DROPOUT_THRESHOLD)
    small = int((to_review[dropout.STUDENTS] < FEW_STUDENTS).sum())
    st.markdown(
        "**2. Prioritise courses, not schools.** The schools swap places from edition to "
        f"edition, but courses range from {pct(courses[dropout.DROPOUT].min())} to "
        f"{pct(courses[dropout.DROPOUT].max())} dropout. The {len(to_review)} courses above "
        f"{HIGH_DROPOUT_THRESHOLD}% should be the first to review: "
        f"{join_words(list(to_review['NomeCurso']))}.  \n"
        f"*Uncertainty:* {small} of these have fewer than {FEW_STUDENTS} students in two cohorts."
    )


def show_conclusion_foreign_students(
    situation: pd.DataFrame, course_profiles: pd.DataFrame, edition: int
) -> None:
    """Conclusion 3: foreign students, with the caveat that the association is not stable."""
    foreign = dropout.correlation_by_edition(situation, course_profiles, "pct_foreign")
    rho_now = foreign.loc[foreign["edition"] == edition, "rho"].iat[0]
    earlier = foreign[foreign["edition"] != edition]
    by_year = student_profile.indicators(course_profiles, ["AnoLetivo", "Grau"])
    trend = student_profile.first_year_and_peak(by_year, "pct_foreign")
    st.markdown(
        "**3. Understand what is happening with foreign students.** They went from "
        f"{pct(trend['first_value'])} to as much as {pct(trend['peak_value'])} of CTeSP students, "
        f"and in edition {edition} the courses with more foreign students have more dropout "
        f"(ρ = {rho_now:+.2f}). It is worth finding out, with the academic services, whether these "
        "students leave the country, change their plans or need support (language, timetables, work).  \n"
        f"*Uncertainty:* in earlier editions, ρ ranged from {earlier['rho'].min():+.2f} to "
        f"{earlier['rho'].max():+.2f}; it is an association between courses, not a cause."
    )


def show_conclusion_completion(rates: pd.DataFrame, rates_comparison: pd.DataFrame) -> None:
    """Conclusion 4: how many complete CTeSP in the expected time, against peers."""
    completion_now = completion.ipt_vs_polytechnics(rates, rates_comparison)
    in_time_ipt = data.value(completion_now, completion.IN_EXPECTED_TIME, "CTeSP", IPT)
    in_time_polytechnics = data.value(completion_now, completion.IN_EXPECTED_TIME, "CTeSP", POLYTECHNICS)
    if in_time_ipt is None or in_time_polytechnics is None:
        return
    ranked = data.rank_institutions(rates_comparison, "CTeSP", completion.IN_EXPECTED_TIME)
    position = data.ipt_position(ranked)
    st.markdown(
        "**4. Completion is far below peers.** "
        f"{pct(in_time_ipt)} complete in two years, against {pct(in_time_polytechnics)} at the "
        f"public polytechnics ({ordinal(position) if position else '?'} of {len(ranked)}). It is worth "
        "reviewing where students get stuck (internship, course units with more failures).  \n"
        f"*Uncertainty:* these are students who entered in {completion.cohort_by_degree(rates).get('CTeSP')}."
    )


def show_conclusion_progression(ipt_report: pd.DataFrame) -> None:
    """Conclusion 5: CTeSP as a way into the IPT's licenciaturas."""
    graduates = progression.ctesp_graduates_ipt(ipt_report)
    # the years with few graduates (2015/16: 5) would give a misleading range
    reliable = graduates[~graduates["small_sample"]]
    same, other = "pct_licenciatura_same_institution", "pct_licenciatura_other_institution"
    st.markdown(
        "**5. CTeSP already feeds the IPT's licenciaturas.** "
        f"{reliable[same].min():.0f}–{reliable[same].max():.0f}% of graduates go on to a "
        f"licenciatura at the IPT and never more than {reliable[other].max():.0f}% go to another "
        "school. Reducing dropout and raising completion in CTeSP is also a way to bring "
        "students into the licenciaturas.  \n"
        f"*Uncertainty:* the per-institution data only goes up to {graduates['graduation_year'].iat[-1]}."
    )


# --------------------------------------------------------------------------- data and method
def show_data_and_method() -> None:
    """Definitions, origin of the data and cleaning log."""
    st.subheader("Data and method")
    st.markdown("""
- **Profile and demand** = every student enrolled in the course (not only those who entered that year), InfoCursos.
- **Dropout** = students *not found in higher education* 1 year after entering (InfoCursos).
  It is not the same as dropout: it can be study abroad, a job or a later return.
- **Year students leave** (year 1 vs year 2 or later) = the same cohort followed in two InfoCursos
  sheets, linked course by course (`ic_Cohort Path`): *Situation after 1 year* (each edition pools
  two entry cohorts) and *Completion rate* (one cohort per edition; two are pooled).
  “Left in year 2 or later” = still in the course 1 year after entering, but had not completed it
  3 years after the expected time. It includes those who changed course later and the few still
  enrolled. Only courses with a completion rate published for all their cohorts are included.
- **Progression** = situation 1 year after *completing* CTeSP (DGEEC reports by institution).
  It is a different measure from dropout, about a different group of students.
- **Grades** = final grade of graduates; the mean of the other schools is computed from the
  distribution by grade (10–20).
- School means are **weighted by the number of students** of each course.
- Comparison = every public polytechnic, latest InfoCursos edition.
- **Small samples** (n ≤ 5) are included and flagged in the `small_sample` column; the
  notebooks confirm that removing them does not change the conclusions.
- **Places offered**: no aggregated public source publishes CTeSP places and placements (each
  institution sets them), so demand is measured by enrolled students.
- Collection and cleaning in `pipeline/` (ingestion, extraction, cleaning), calculations in
  `analysis/`, exploration and tests in the six notebooks of `src/notebooks/`. Every cleaning
  rule is logged below.
""")
    st.markdown("#### Cleaning log")
    st.dataframe(load("cleaning_log"), hide_index=True, width="stretch")
    st.markdown("#### Source files")
    st.dataframe(
        load("manifest"),
        hide_index=True,
        width="stretch",
        column_config={"url": st.column_config.LinkColumn()},
    )


# --------------------------------------------------------------------------- page
def main() -> None:
    """Build the page: header and one tab per question."""
    st.set_page_config(page_title="CTeSP at the IPT", layout="wide")
    st.title("CTeSP at the Polytechnic of Tomar")
    st.caption(
        "The student's path: who enrols → how many enrol → how many drop out → how many complete "
        "→ how many go on → with what grade they leave. Public data from InfoCursos and DGEEC."
    )

    situation = load("ic_Situacao Apos 1 Ano")
    if situation.empty:
        st.error("data/processed/ is missing. Run `uv run pipeline` first.")
        st.stop()
    situation_comparison = load("ic_cmp_Situacao Apos 1 Ano")
    course_profiles = student_profile.profile_by_course(
        load("ic_Inscritos por Sexo"),
        load("ic_Inscritos por Nacionalidade"),
        load("ic_Inscritos por Idade"),
    )
    cohort_paths = load(cohort.SHEET)
    cohorts = cohort.latest(cohort_paths) if not cohort_paths.empty else cohort_paths
    rates, rates_comparison = load("ic_Taxa de Conclusao"), load("ic_cmp_Taxa de Conclusao")
    ipt_report = load("dg_ctesp_ipt")

    tabs = st.tabs(
        [
            "1. Who enrols",
            "2. Demand",
            "3. Dropout",
            "4. CTeSP vs Licenciatura",
            "5. Progression",
            "6. Final grades",
            "Conclusions",
            "Data and method",
        ]
    )
    with tabs[0]:
        show_who_enrols(course_profiles)
    with tabs[1]:
        show_demand(load("ic_Numero Inscritos"))
    with tabs[2]:
        show_dropout(situation, situation_comparison, course_profiles, cohorts)
    with tabs[3]:
        show_ctesp_vs_licenciatura(situation, rates, rates_comparison, cohorts)
    with tabs[4]:
        show_progression(ipt_report, load("dg_ctesp_national"), load("dg_lic_ipt"))
    with tabs[5]:
        show_grades(load("ic_Classificacoes Finais"), load("ic_cmp_Classificacoes Finais"))
    with tabs[6]:
        show_conclusions(
            situation, situation_comparison, course_profiles, rates, rates_comparison, ipt_report
        )
    with tabs[7]:
        show_data_and_method()


main()
