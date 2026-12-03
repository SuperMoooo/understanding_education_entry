"""Project settings. Change these when the project is reused in later years."""

from pathlib import Path

# This file is src/pipeline/config.py: three levels up is the project root (sources.csv, data/).
ROOT = Path(__file__).resolve().parents[2]
SOURCES_CSV = ROOT / "sources.csv"
RAW_DIR = ROOT / "data" / "raw"  # 1. ingestion: original files
INTERIM_DIR = ROOT / "data" / "interim"  # 2. extraction: rows of the institution, as published
PROCESSED_DIR = ROOT / "data" / "processed"  # 3. cleaning: ready for analysis
MANIFEST_CSV = ROOT / "data" / "manifest.csv"
INTERIM_XLSX = INTERIM_DIR / "ipt_extracted.xlsx"
PROCESSED_XLSX = PROCESSED_DIR / "ipt_clean.xlsx"

# Rows with this many students or fewer are flagged (small_sample), not dropped.
SMALL_SAMPLE_MAX_N = 5

# Institution of interest. InfoCursos is filtered by code first, then by name;
# the DGEEC PDFs only have the short name ("I.P. Tomar", "I. P. de Tomar").
# The name regex also matches "Universidade Politécnica de Tomar".
INSTITUTION_CODE = "3240"
INSTITUTION_NAME_REGEX = r"Tomar"

# Comparison group for InfoCursos benchmarks: the values of the source columns
# "TipoEnsino" (teaching type) and "Natureza" (public or private sector).
PEER_TEACHING_TYPE = "Politécnico"
PEER_SECTOR = "Público"

# Degree labels of the InfoCursos "Grau" column that are compared (before harmonisation).
COMPARED_DEGREE_LABELS = ["CTeSP", "Licenciatura 1.º ciclo", "Licenciatura"]

USER_AGENT = "understanding-education-entry/0.1 (academic project)"
