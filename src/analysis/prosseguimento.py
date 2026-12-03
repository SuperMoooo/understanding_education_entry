"""P5 · Prosseguimento: o que fazem os diplomados CTeSP no ano letivo seguinte ao diploma.

Fonte: relatórios DGEEC por instituição (até 2020/21). Mede-se 1 ano depois de *concluir*,
por isso é uma população diferente da do abandono (1 ano depois de *entrar*).
"""

from __future__ import annotations

import pandas as pd

PROSSEGUIMENTO = {
    "pct_licenciatura_mesma_ies": "Licenciatura no IPT",
    "pct_licenciatura_outra_ies": "Licenciatura noutra escola",
    "pct_outro_nivel": "Outro nível",
    "pct_nao_encontrados": "Não encontrado no ensino superior",
}


def diplomados_ctesp_ipt(relatorio_ipt: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por ano do diploma, com `pct_licenciatura` = no IPT + noutra escola."""
    tabela = (
        relatorio_ipt.dropna(subset=["ano_letivo_diploma"])
        .sort_values("ano_letivo_diploma")
        .copy()
    )
    tabela["pct_licenciatura"] = (
        tabela["pct_licenciatura_mesma_ies"] + tabela["pct_licenciatura_outra_ies"]
    )
    tabela["amostra_pequena"] = tabela["amostra_pequena"].astype(bool)
    tabela["relatorios_discordam"] = tabela["relatorios_discordam"].astype(bool)
    return tabela


def ano_de_referencia(diplomados: pd.DataFrame) -> pd.Series:
    """O ano do diploma mais recente que não é amostra pequena (ou o mais recente, se todos o são)."""
    fiaveis = diplomados[~diplomados["amostra_pequena"]]
    return (fiaveis if len(fiaveis) else diplomados).iloc[-1]


def percentagem_que_fica_no_ipt(ano: pd.Series) -> float | None:
    """Dos diplomados que seguiram para licenciatura, a % que ficou no IPT."""
    if not ano["pct_licenciatura"]:
        return None
    return 100 * ano["pct_licenciatura_mesma_ies"] / ano["pct_licenciatura"]


def ipt_vs_nacional(diplomados: pd.DataFrame, nacional: pd.DataFrame) -> pd.DataFrame:
    """% que segue para licenciatura no ano seguinte, IPT e total nacional, por ano do diploma.

    A tabela nacional mostra o mestrado integrado à parte; soma-se à licenciatura para ficar
    comparável com a coluna de licenciatura da tabela por instituição.
    """
    ipt = diplomados[["ano_letivo_diploma", "pct_licenciatura"]].assign(grupo="IPT")
    if nacional.empty:
        return ipt
    total_nacional = nacional.assign(
        pct_licenciatura=nacional["pct_licenciatura"] + nacional.get("pct_mestrado_integrado", 0)
    )[["ano_letivo_diploma", "pct_licenciatura"]].assign(grupo="Nacional")
    return pd.concat([ipt, total_nacional], ignore_index=True)


def licenciados_que_continuam(relatorio_licenciados: pd.DataFrame) -> pd.DataFrame:
    """Para comparar: % dos licenciados do IPT que continuam a estudar no ano seguinte."""
    tabela = relatorio_licenciados.dropna(subset=["ano_letivo_diploma"]).copy()
    tabela["pct_continua"] = (
        tabela["pct_pos_licenciatura_mesma_ies"] + tabela["pct_pos_licenciatura_outra_ies"]
    )
    return tabela.sort_values("ano_letivo_diploma")
