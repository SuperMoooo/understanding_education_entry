"""P4 · CTeSP vs licenciatura: quantos dos que entram concluem, e em quanto tempo.

"Tempo esperado" respeita a duração de cada grau: 2 anos no CTeSP, 3 (ou 4) na
licenciatura. Cada edição segue uma coorte de entrada diferente em cada grau.
"""

from __future__ import annotations

import pandas as pd

from .dados import IPT, POLITECNICOS, media_ponderada

# As taxas são cumulativas: "até +3 anos" inclui quem concluiu no tempo esperado.
CONCLUSAO = {
    "PercentagemConclusaoTempoEsperado": "No tempo esperado",
    "PercentagemConclusaoTempoEsperadoMaisUmAno": "Até +1 ano",
    "PercentagemConclusaoTempoEsperadoMaisTresAnos": "Até +3 anos",
}
NO_TEMPO_ESPERADO = "PercentagemConclusaoTempoEsperado"
ALUNOS = "NumeroInscritosPrimeiroAnoPrimeiraVez"


def ipt_vs_politecnicos(taxa: pd.DataFrame, comparacao: pd.DataFrame) -> pd.DataFrame:
    """Taxas de conclusão no IPT (edição mais recente) e nos politécnicos públicos, por grau."""
    colunas = [coluna for coluna in CONCLUSAO if coluna in taxa]
    edicao = int(taxa["edicao"].max())
    ipt = media_ponderada(taxa[taxa["edicao"] == edicao], ["Grau"], colunas, ALUNOS)
    politecnicos = media_ponderada(comparacao, ["Grau"], colunas, ALUNOS)
    return pd.concat(
        [ipt.assign(origem=IPT), politecnicos.assign(origem=POLITECNICOS)], ignore_index=True
    )


def em_formato_longo(tabela: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por grau × origem × medida, com o rótulo da medida e a percentagem (`pct`)."""
    longa = tabela.melt(
        id_vars=["Grau", "origem"],
        value_vars=[coluna for coluna in CONCLUSAO if coluna in tabela],
        var_name="medida",
        value_name="pct",
    )
    longa["medida"] = longa["medida"].map(CONCLUSAO)
    return longa


def coorte_por_grau(taxa: pd.DataFrame) -> dict[str, str]:
    """O ano de entrada que a edição mais recente segue, em cada grau."""
    da_edicao = taxa[taxa["edicao"] == taxa["edicao"].max()]
    return (
        da_edicao.dropna(subset=["AnoInscritosPrimeiroAnoPrimeiraVez"])
        .groupby("Grau")["AnoInscritosPrimeiroAnoPrimeiraVez"]
        .first()
        .to_dict()
    )
