"""Labels and column names that changed between InfoCursos editions, and how to unify them.

Shared by the extraction step (the cohort path compares every institution across editions)
and by the cleaning step (which logs every change it makes).
"""

# Older editions call the licenciatura "Licenciatura 1.º ciclo".
DEGREE_LABELS = {"Licenciatura 1.º ciclo": "Licenciatura"}

# Older editions write some labels without accents: {source column: {old label: label}}.
LABEL_FIXES = {
    "Natureza": {"Publico": "Público", "Privado": "Privado"},
    "TipoEnsino": {"Politecnico": "Politécnico", "Universitario": "Universitário"},
}

# The degrees the project studies; master's degrees and others are out of scope.
DEGREES_IN_SCOPE = {"CTeSP", "Licenciatura"}

# {sheet: {old column name: current column name}} (editions up to 2021 used the old names).
COLUMN_RENAMES = {
    "Situacao Apos 1 Ano": {
        "PercentagemAindaInscritosCurso": "PercentagemInscritosMesmoEstabelecimentoCurso",
        "PercentagemOutroCursoOutroEstabelecimento": "PercentagemNoutroEstabelecimento",
    },
}
