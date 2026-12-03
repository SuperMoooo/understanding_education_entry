"""P6 · Notas finais dos diplomados (InfoCursos, 2 anos letivos de diplomados por edição).

Notas mais altas não significam necessariamente mais aprendizagem: os critérios de
avaliação diferem entre cursos, graus e escolas.
"""

from __future__ import annotations

import pandas as pd

from .dados import IPT, POLITECNICOS, media_ponderada

NOTAS = {f"PercentagemNota{nota}": nota for nota in range(10, 21)}  # coluna -> nota
DIPLOMADOS = "NumeroDiplomados2AnosRaides"


def nota_media_da_distribuicao(tabela: pd.DataFrame) -> pd.Series:
    """Nota média a partir da % de diplomados em cada nota inteira (10 a 20).

    As tabelas de comparação só têm a distribuição, não a média publicada, por isso a média
    é reconstruída assim para todas as escolas (incluindo o IPT), e as médias comparam-se.
    """
    colunas = [coluna for coluna in NOTAS if coluna in tabela]
    percentagens = tabela[colunas]
    return (percentagens * [NOTAS[c] for c in colunas]).sum(axis=1) / percentagens.sum(axis=1)


def ipt_vs_politecnicos(classificacoes: pd.DataFrame, comparacao: pd.DataFrame) -> pd.DataFrame:
    """Distribuição das notas e nota média, IPT (edição mais recente) e politécnicos, por grau."""
    colunas = [coluna for coluna in NOTAS if coluna in classificacoes]
    edicao = int(classificacoes["edicao"].max())
    ipt = media_ponderada(
        classificacoes[classificacoes["edicao"] == edicao], ["Grau"], colunas, DIPLOMADOS
    )
    politecnicos = media_ponderada(comparacao, ["Grau"], colunas, DIPLOMADOS)
    tabela = pd.concat(
        [ipt.assign(origem=IPT), politecnicos.assign(origem=POLITECNICOS)], ignore_index=True
    )
    tabela["nota_media"] = nota_media_da_distribuicao(tabela)
    return tabela


def distribuicao(tabela: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por grau × origem × nota, com a % de diplomados (`pct`)."""
    longa = tabela.melt(
        id_vars=["Grau", "origem"],
        value_vars=[coluna for coluna in NOTAS if coluna in tabela],
        var_name="nota",
        value_name="pct",
    )
    longa["nota"] = longa["nota"].map(NOTAS)
    return longa


def percentagem_entre(
    tabela: pd.DataFrame, grau: str, origem: str, nota_minima: int, nota_maxima: int
) -> float:
    """% dos diplomados de `grau` e `origem` com nota entre `nota_minima` e `nota_maxima`."""
    linha = tabela[(tabela["Grau"] == grau) & (tabela["origem"] == origem)].iloc[0]
    colunas = [
        coluna for coluna, nota in NOTAS.items() if nota_minima <= nota <= nota_maxima and coluna in linha
    ]
    return float(linha[colunas].sum())


def evolucao_nota_media(classificacoes: pd.DataFrame) -> pd.DataFrame:
    """A nota final média publicada (NotaFinalMedia) do IPT por edição e grau."""
    return media_ponderada(classificacoes, ["edicao", "Grau"], ["NotaFinalMedia"], DIPLOMADOS)


def comparacao_com_nota_media(comparacao: pd.DataFrame) -> pd.DataFrame:
    """A tabela de comparação entre politécnicos com a nota média reconstruída (`nota_media`)."""
    return comparacao.assign(nota_media=nota_media_da_distribuicao(comparacao))
