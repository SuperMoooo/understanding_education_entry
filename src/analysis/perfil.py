"""P1 · Quem entra: sexo, nacionalidade e idade dos inscritos, CTeSP vs licenciatura.

As três folhas contam *todos* os inscritos no curso nesse ano letivo, não só os que
entraram. Só há dados do IPT (o pipeline não extrai estas folhas para as outras escolas).
"""

from __future__ import annotations

import pandas as pd

from .dados import CHAVE_CURSO

# Escalões de idade da InfoCursos: coluna -> rótulo. Os últimos quatro juntam vários anos.
IDADES = {
    "Numero1_18Anos": "≤18",
    "Numero19Anos": "19",
    "Numero20Anos": "20",
    "Numero21Anos": "21",
    "Numero22Anos": "22",
    "Numero23Anos": "23",
    "Numero24Anos": "24",
    "Numero25_27Anos": "25–27",
    "Numero28_30Anos": "28–30",
    "Numero31_39Anos": "31–39",
    "Numero40_99Anos": "40+",
}
IDADES_25_OU_MAIS = ["Numero25_27Anos", "Numero28_30Anos", "Numero31_39Anos", "Numero40_99Anos"]

INDICADORES = {
    "pct_mulheres": "% mulheres",
    "pct_estrangeiros": "% estrangeiros",
    "pct_25_mais": "% com 25 ou mais anos",
}

CONTAGENS = [
    "NumeroInscritos",
    "NumeroMulheres",
    "NumeroHomens",
    "NumeroPortugueses",
    "NumeroEstrangeiros",
    "NumeroTotalInscritos",
    *IDADES,
]


def perfil_por_curso(
    sexo: pd.DataFrame, nacionalidade: pd.DataFrame, idade: pd.DataFrame
) -> pd.DataFrame:
    """Uma linha por curso × edição com as contagens de sexo, nacionalidade e idade juntas."""
    if sexo.empty or nacionalidade.empty or idade.empty:
        return pd.DataFrame()
    descricao = [*CHAVE_CURSO, "Grau", "NomeCurso", "UnidadeOrganica", "AnoLetivo"]
    perfil = sexo[
        [*descricao, "NumeroInscritos", "NumeroHomens", "NumeroMulheres", "amostra_pequena"]
    ]
    perfil = perfil.merge(
        nacionalidade[[*CHAVE_CURSO, "NumeroPortugueses", "NumeroEstrangeiros"]],
        on=CHAVE_CURSO,
        how="outer",
    )
    return perfil.merge(
        idade[[*CHAVE_CURSO, "NumeroTotalInscritos", *[coluna for coluna in IDADES if coluna in idade]]],
        on=CHAVE_CURSO,
        how="outer",
    )


def indicadores(perfil: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Soma as contagens por grupo e passa-as a percentagens (`INDICADORES`).

    Cada percentagem usa o seu próprio total (mulheres + homens, portugueses + estrangeiros,
    soma das idades), porque um curso pode ter uma folha publicada e outra suprimida.
    """
    somas = perfil.groupby(por, as_index=False)[CONTAGENS].sum(min_count=1)
    somas["pct_mulheres"] = (
        100 * somas["NumeroMulheres"] / (somas["NumeroMulheres"] + somas["NumeroHomens"])
    )
    somas["pct_estrangeiros"] = (
        100
        * somas["NumeroEstrangeiros"]
        / (somas["NumeroEstrangeiros"] + somas["NumeroPortugueses"])
    )
    somas["pct_25_mais"] = (
        100 * somas[IDADES_25_OU_MAIS].sum(axis=1) / somas[list(IDADES)].sum(axis=1)
    )
    return somas


def ano_mais_recente_ctesp(por_ano: pd.DataFrame) -> str:
    """O último ano letivo com inscritos em CTeSP numa tabela de `indicadores` por AnoLetivo."""
    return por_ano.loc[por_ano["Grau"] == "CTeSP", "AnoLetivo"].max()


def distribuicao_idades(por_ano: pd.DataFrame, ano: str) -> pd.DataFrame:
    """% dos inscritos em cada escalão de idade, por grau, num ano letivo (formato longo)."""
    do_ano = por_ano[por_ano["AnoLetivo"] == ano]
    longa = do_ano.melt(
        id_vars=["Grau"], value_vars=list(IDADES), var_name="idade", value_name="n"
    )
    longa["pct"] = 100 * longa["n"] / longa.groupby("Grau")["n"].transform("sum")
    longa["idade"] = longa["idade"].map(IDADES)
    return longa


def primeiro_ano_e_maximo(por_ano: pd.DataFrame, indicador: str, grau: str = "CTeSP") -> dict:
    """O valor de `indicador` no primeiro ano com dados e no ano em que foi mais alto."""
    serie = por_ano[por_ano["Grau"] == grau].set_index("AnoLetivo")[indicador].dropna()
    return {
        "ano_inicial": serie.index[0],
        "valor_inicial": serie.iat[0],
        "ano_maximo": serie.idxmax(),
        "valor_maximo": serie.max(),
    }
