# CTeSP at the Polytechnic of Tomar (IPT / UPTomar)

Reproducible collection of public data on the IPT's CTeSP courses (short-cycle higher
technical professional courses): dropout, progression to a licenciatura (bachelor's degree)
and completion, compared with the licenciaturas and with the other public polytechnics.

## Structure

```text
src/
  pipeline/          1. collection and cleaning: sources -> data/processed/
    pipeline.py         runs the three stages (uv run pipeline)
    ingestion/          stage 1: download the sources in sources.csv -> data/raw/
    extraction/         stage 2: read InfoCursos and DGEEC, keep the IPT's rows -> data/interim/
    cleaning/           stage 3: logged cleaning rules -> data/processed/
    config.py           institution, comparison group, paths
    harmonisation.py    labels and columns renamed between InfoCursos editions
    workbook.py         writes/reads the Excel workbook + one CSV per sheet
  analysis/          2. the calculations, one module per question (Q1 student_profile ... Q6 grades)
  notebooks/         3. the exploration and the data tests, one notebook per question
  dashboard/         4. the presentation (Streamlit): only shows what analysis/ computes
data/                raw/ (not in git) -> interim/ -> processed/
docs/                report (agvd_proj1.pdf) and research questions
sources.csv          list of sources to download (edited by hand)
```

| Question | `analysis/` module | Notebook |
| --- | --- | --- |
| Q1 Who enrols? | `student_profile.py` | `01_who_enrols.ipynb` |
| Q2 Demand | `demand.py` | `02_demand.ipynb` |
| Q3 Dropout | `dropout.py`, `cohort.py` | `03_dropout.ipynb` |
| Q4 CTeSP vs licenciatura | `completion.py`, `cohort.py` | `04_ctesp_vs_licenciatura.ipynb` |
| Q5 Progression | `progression.py` | `05_progression.ipynb` |
| Q6 Final grades | `grades.py` | `06_final_grades.ipynb` |

The notebooks and the dashboard use the same `analysis/` functions, so their numbers never
diverge. The notebooks are where the data is tested (does it make sense? does the conclusion
hold in another edition? and without small samples?) and where every number quoted in the
report is checked; the dashboard only presents the conclusions. `notebooks/notebook_charts.py`
and `notebooks/report_numbers.py` hold the chart style and the report check the six notebooks share.

## How to run

```bash
uv sync                                   # installs everything, including pipeline/ and analysis/
uv run pipeline                           # 1. ingest + extract + clean -> data/processed/
uv run jupyter nbconvert --to notebook --execute --inplace src/notebooks/*.ipynb
                                          # 3. reruns the six notebooks (or open them in VS Code)
uv run streamlit run src/dashboard/app.py # 4. the presentation
```

Pipeline stages one at a time:

```bash
uv run pipeline ingest           # 1. downloads what is missing   -> data/raw/
uv run pipeline extract          # 2. extracts the IPT's rows     -> data/interim/
uv run pipeline clean            # 3. cleans for analysis         -> data/processed/
uv run pipeline ingest --force   # downloads everything again
```

`uv run python -m pipeline ...` does the same as `uv run pipeline ...`.

If `uv` fails with a certificate error (`invalid peer certificate`) on a network with a
proxy, add `--system-certs` (e.g. `uv sync --system-certs`) to use the Windows certificates;
the ingestion stage already does it by itself (`truststore`).

## `sources.csv` (edited by hand)

| column | meaning |
| --- | --- |
| `id` | unique name; files go to `data/raw/<id>/` |
| `enabled` | `1` downloads, `0` skips |
| `kind` | `file` = downloads `url` as it is · `index` = opens the page `url` and downloads the links matching `link_pattern` |
| `parser` | extractor to use: `infocursos`, `dgeec_ctesp`, `dgeec_licenciatura` or `none` (only keep) |
| `url` | base link |
| `link_pattern` | (`index` only) regex for the links; group 1 is used to sort |
| `select` | (`index` only) `all` or `latest` |
| `description` | free text |

**Reusing it in another year:** InfoCursos is `kind=index`, so the new edition
(`Infocursos_2027.xlsx`, …) is picked up by itself. When DGEEC publishes a new report on
progression by institution, add a `file` row with the `api/ficheiros/...` link and the matching
`parser`. The institution and the comparison group are in `pipeline/config.py`.

## Outputs

Column and sheet names published by InfoCursos (`NumeroInscritos`, `Situacao Apos 1 Ano`, …)
are kept as the source writes them, so they can be looked up in its technical note. Every
column and sheet the pipeline creates has an English name (`edition`, `small_sample`, …).

- `data/manifest.csv`: provenance of every file (URL, date, sha256, bytes). Generated.
- `data/raw/`: original files (not in git; recreated by the ingestion stage).
- `data/interim/ipt_extracted.xlsx` (+ CSVs): the IPT's rows as they come from the source.
  - `ic_<sheet>`: every InfoCursos edition (column `edition`)
  - `ic_cmp_<sheet>`: latest edition, weighted mean per public polytechnic × degree
  - `ic_Cohort Path`: the same entry cohort followed to the diploma, course by course, in
    every public polytechnic (column `is_institution`). Joins `Situacao Apos 1 Ano` (two
    cohorts per edition) with `Taxa de Conclusao` (one cohort per edition, two are joined)
    and separates those who leave in year 1 from those who leave later
    (`pipeline/extraction/cohort_path.py`)
  - `dg_ctesp_ipt` / `dg_ctesp_national`: situation of CTeSP graduates the following year
  - `dg_lic_ipt` / `dg_lic_national`: the same for licenciatura graduates (comparison)
  - `dg_*_all_reports`: every row of every report, to audit overlaps
  - `manifest`: copy of the manifest
- `data/processed/ipt_clean.xlsx` (+ CSVs): **use this one for the analysis.** Same sheets,
  cleaned by the rules of `pipeline/cleaning/clean.py`, plus `cleaning_log` (rule, sheet,
  number affected):
  1. only CTeSP and Licenciatura (master's degrees out)
  2. labels harmonised (`Licenciatura 1.º ciclo` → `Licenciatura`, `Publico` → `Público`, …)
  3. columns renamed between editions (e.g. `PercentagemAindaInscritosCurso` →
     `PercentagemInscritosMesmoEstabelecimentoCurso`, up to the 2021 edition)
  4. renamed sheets merged (`Idades` → `Inscritos por Idade`)
  5. sheets with the year in the column name (`Numero Inscritos`, `Percentil Entrada`) turned
     into long format, one row per course × year, keeping the newest edition
  6. percentiles 0–1 → 0–100; values outside the valid range → empty
  7. rows without any indicator (suppressed at the source) and years with 0 students removed
  8. empty columns and duplicate rows removed
  9. small samples (`n ≤ SMALL_SAMPLE_MAX_N` = 5, in `config.py`) **flagged** in `small_sample`, not removed

## Method notes

- In the DGEEC PDFs the year is assigned by the order of the rows (the same as in Table 1). If
  the number of rows does not match, the `check` column is filled in.
- "Not found in higher education" is not the same as dropout (it can be study abroad, a job,
  a later return).
- Dropout (1 year after entering) and progression (1 year after completing) are different measures.
- Leaving in year 2 or later = still in the course 1 year after entering − completed up to 3
  years after the expected time (minimum 0). Only courses with completion published for every
  cohort are linked, so the number of students in both sheets matches.
- In InfoCursos, `Desemprego Registado` and `Formas Ingresso` only cover licenciaturas.
