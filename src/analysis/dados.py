"""Ler as tabelas limpas e as contas que todas as perguntas partilham.

O notebook (src/notebooks/) e o dashboard (src/dashboard/) calculam tudo com o pacote `analysis`,
por isso mostram sempre os mesmos números. Só se lê data/processed/; para o recriar:
`uv run python -m pipeline`.
"""

from __future__ import annotations

import pandas as pd

from pipeline import config

PASTA_PROCESSADOS = config.PROCESSED_DIR
MAX_N_PEQUENA = config.MAX_N_PEQUENA
GRAUS = ["CTeSP", "Licenciatura"]
IPT, POLITECNICOS = "IPT", "Politécnicos públicos"  # as duas origens de cada comparação

# Os códigos têm zeros à esquerda ("0903"): lidos como texto para não os perder.
COLUNAS_DE_CODIGO = {
    coluna: str
    for coluna in ("CodigoCurso", "CodigoUnidadeOrganica", "CodigoEstabelecimento")
}

# Identifica um curso numa edição da InfoCursos (o mesmo curso repete-se em várias edições).
CHAVE_CURSO = ["edicao", "CodigoUnidadeOrganica", "CodigoCurso"]

# Abreviaturas para os nomes caberem nos eixos dos gráficos. A ordem importa: os nomes
# completos ("Escola Superior de Gestão") têm de ser trocados antes do genérico.
ABREVIATURAS = [
    ("Instituto Politécnico", "IP"),
    ("Universidade Politécnica", "UP"),
    ("Escola Superior de Tecnologia", "ES Tecnologia"),
    ("Escola Superior de Gestão", "ES Gestão"),
    ("Escola Superior", "ES"),
]


def carregar(folha: str) -> pd.DataFrame:
    """A folha `folha` de data/processed/ (o CSV com esse nome), ou uma tabela vazia se faltar."""
    caminho = PASTA_PROCESSADOS / f"{folha}.csv"
    if not caminho.exists():
        return pd.DataFrame()
    return pd.read_csv(caminho, dtype=COLUNAS_DE_CODIGO)


def media_ponderada(
    tabela: pd.DataFrame, por: list[str], colunas: list[str], peso: str
) -> pd.DataFrame:
    """Média de cada coluna em `colunas`, por grupo `por`, ponderada pelo n.º de alunos `peso`.

    Uma média simples daria o mesmo peso a um curso de 5 alunos e a um de 50. Cada coluna
    ignora os seus próprios vazios (percentagem não publicada), por isso o denominador pode
    mudar de coluna para coluna. Devolve também `n_cursos` e o total de alunos (`peso`).
    """
    linhas = []
    for chave, grupo in tabela.groupby(por):
        # groupby com uma lista devolve sempre a chave como tuplo
        linha = dict(
            zip(por, chave if isinstance(chave, tuple) else (chave,), strict=True)
        )
        linha["n_cursos"] = len(grupo)
        linha[peso] = grupo[peso].sum()
        for coluna in colunas:
            tem_valor = grupo[coluna].notna() & grupo[peso].notna() & (grupo[peso] > 0)
            linha[coluna] = (
                (grupo.loc[tem_valor, coluna] * grupo.loc[tem_valor, peso]).sum()
                / grupo.loc[tem_valor, peso].sum()
                if tem_valor.any()
                else None
            )
        linhas.append(linha)
    return pd.DataFrame(linhas, columns=[*por, "n_cursos", peso, *colunas])


def sem_amostras_pequenas(tabela: pd.DataFrame) -> pd.DataFrame:
    """A tabela sem as linhas que o pipeline marcou como amostra pequena (n ≤ MAX_N_PEQUENA)."""
    if "amostra_pequena" not in tabela:
        return tabela
    return tabela[~tabela["amostra_pequena"].astype(bool)]


def nome_curto(nomes: pd.Series) -> pd.Series:
    """Nomes de instituições e escolas abreviados ("Instituto Politécnico de Tomar" -> "IP de Tomar")."""
    for longo, curto in ABREVIATURAS:
        nomes = nomes.str.replace(longo, curto, regex=False)
    return nomes


def valor(tabela: pd.DataFrame, coluna: str, grau: str, origem: str | None = None):
    """O valor de `coluna` na linha de `grau` (e de `origem`, se dada), ou None se não houver."""
    linhas = tabela["Grau"] == grau
    if origem is not None:
        linhas &= tabela["origem"] == origem
    return tabela.loc[linhas, coluna].iat[0] if linhas.any() else None


def ordenar_instituicoes(
    comparacao: pd.DataFrame, grau: str, coluna: str
) -> pd.DataFrame:
    """Os politécnicos públicos de um grau, do valor mais alto de `coluna` para o mais baixo.

    Acrescenta `nome` (abreviado para caber no gráfico), `alunos` (o n.º de alunos em que
    assenta o valor) e `posicao` (1 = valor mais alto).
    """
    ordenadas = comparacao[comparacao["Grau"] == grau].dropna(subset=[coluna]).copy()
    ordenadas["nome"] = nome_curto(ordenadas["Estabelecimento"])
    # As tabelas de comparação têm uma só coluna Numero*: o n.º de alunos (ou de diplomados).
    coluna_alunos = next(c for c in ordenadas.columns if c.startswith("Numero"))
    ordenadas["alunos"] = ordenadas[coluna_alunos]
    ordenadas["eh_instituicao"] = ordenadas["eh_instituicao"].astype(bool)
    ordenadas = ordenadas.sort_values(coluna, ascending=False).reset_index(drop=True)
    ordenadas["posicao"] = ordenadas.index + 1
    return ordenadas


def posicao_do_ipt(ordenadas: pd.DataFrame) -> int | None:
    """Posição do IPT (1 = valor mais alto) numa tabela de `ordenar_instituicoes`."""
    linha_ipt = ordenadas[ordenadas["eh_instituicao"]]
    return int(linha_ipt["posicao"].iat[0]) if len(linha_ipt) else None
