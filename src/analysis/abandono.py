"""P3 · Abandono: onde estão os novos alunos 1 ano depois de entrarem (InfoCursos).

"Não encontrado no ensino superior" é a melhor aproximação ao abandono, mas não é igual:
inclui quem foi estudar para o estrangeiro, foi trabalhar ou volta mais tarde.
Cada edição junta duas coortes de entrada e edições seguidas partilham uma, por isso os
valores de edições diferentes não se somam.
"""

from __future__ import annotations

import pandas as pd

from . import perfil
from .dados import CHAVE_CURSO, IPT, POLITECNICOS, media_ponderada, nome_curto

# Situação 1 ano após entrar, pela ordem lógica (de "correu bem" a "saiu").
SITUACAO = {
    "PercentagemDiplomadosCurso": "Diplomado",
    "PercentagemInscritosMesmoEstabelecimentoCurso": "Inscrito no mesmo curso",
    "PercentagemOutroCursoMesmoEstabelecimento": "Outro curso, mesma escola",
    "PercentagemNoutroEstabelecimento": "Noutra escola",
    "PercentagemNaoEncontradosEnsinoSuperior": "Não encontrado (≈ abandono)",
}
ABANDONO = "PercentagemNaoEncontradosEnsinoSuperior"
ALUNOS = "NumeroInscritosPrimeiroAnoPrimeiraVez2Anos"  # novos alunos das 2 coortes: o peso

# O que pode andar junto com o abandono, entre cursos: o tamanho e o perfil do curso.
FATORES = {ALUNOS: "N.º de alunos (2 coortes)", **perfil.INDICADORES}
# Com menos cursos do que isto, uma correlação não quer dizer nada.
MIN_CURSOS_CORRELACAO = 5


def colunas_situacao(situacao: pd.DataFrame) -> list[str]:
    """As colunas de `SITUACAO` que existem na tabela."""
    return [coluna for coluna in SITUACAO if coluna in situacao]


def ultima_edicao(situacao: pd.DataFrame) -> int:
    """A edição mais recente da InfoCursos na tabela."""
    return int(situacao["edicao"].max())


def ipt_vs_politecnicos(situacao: pd.DataFrame, comparacao: pd.DataFrame) -> pd.DataFrame:
    """Situação 1 ano após entrar no IPT (edição mais recente) e nos politécnicos públicos.

    Uma linha por origem × grau; `grupo` junta as duas ("IPT · CTeSP") para os gráficos.
    """
    colunas = colunas_situacao(situacao)
    ipt = media_ponderada(
        situacao[situacao["edicao"] == ultima_edicao(situacao)], ["Grau"], colunas, ALUNOS
    ).assign(origem=IPT)
    politecnicos = media_ponderada(comparacao, ["Grau"], colunas, ALUNOS).assign(
        origem=POLITECNICOS
    )
    tabela = pd.concat([ipt, politecnicos], ignore_index=True)
    tabela["grupo"] = tabela["origem"] + " · " + tabela["Grau"]
    return tabela.sort_values(["Grau", "grupo"]).reset_index(drop=True)


def serie(situacao: pd.DataFrame) -> pd.DataFrame:
    """Abandono no IPT por edição e grau, com as duas coortes que cada edição junta."""
    abandono = media_ponderada(situacao, ["edicao", "Grau"], [ABANDONO], ALUNOS)
    coortes = situacao.groupby("edicao")["AnosInscritosPrimeiroAnoPrimeiraVez"].first()
    abandono["coortes"] = abandono["edicao"].map(coortes)
    return abandono


def por_escola(situacao: pd.DataFrame) -> pd.DataFrame:
    """Abandono no CTeSP por escola do IPT, em cada edição."""
    ctesp = situacao[situacao["Grau"] == "CTeSP"].copy()
    ctesp["escola"] = nome_curto(ctesp["UnidadeOrganica"])
    return media_ponderada(ctesp, ["edicao", "escola"], [ABANDONO], ALUNOS)


def escolas_que_ja_foram_a_mais_baixa(abandono_por_escola: pd.DataFrame) -> list[str]:
    """As escolas que, em alguma edição, tiveram o abandono mais baixo do IPT.

    Se fosse sempre a mesma escola, a escola explicaria parte do abandono; se muda de
    edição para edição, a diferença entre escolas não é estável.
    """
    mais_baixa = abandono_por_escola.loc[
        abandono_por_escola.groupby("edicao")[ABANDONO].idxmin(), "escola"
    ]
    return sorted(mais_baixa.unique())


def cursos_ctesp(
    situacao: pd.DataFrame, perfil_cursos: pd.DataFrame, edicao: int
) -> pd.DataFrame:
    """Os cursos CTeSP do IPT numa edição: situação 1 ano depois + perfil dos inscritos.

    O perfil é de todos os inscritos no curso; o abandono, só dos que entraram.
    """
    cursos = situacao[(situacao["edicao"] == edicao) & (situacao["Grau"] == "CTeSP")].copy()
    cursos["escola"] = nome_curto(cursos["UnidadeOrganica"])
    if perfil_cursos.empty:
        return cursos
    perfil_da_edicao = perfil.indicadores(
        perfil_cursos[perfil_cursos["edicao"] == edicao], CHAVE_CURSO
    )
    return cursos.merge(
        perfil_da_edicao[[*CHAVE_CURSO, *perfil.INDICADORES]], on=CHAVE_CURSO, how="left"
    )


def correlacao_spearman(x: pd.Series, y: pd.Series) -> float:
    """Correlação de Spearman = a de Pearson calculada sobre as ordens (rank) dos valores.

    As ordens não dependem de um curso extremo nem de a relação ser uma reta.
    """
    return x.rank().corr(y.rank())


def forca_da_correlacao(rho: float) -> str:
    """Rótulo habitual para o tamanho de uma correlação: fraca, moderada ou forte."""
    if abs(rho) < 0.3:
        return "fraca"
    if abs(rho) < 0.6:
        return "moderada"
    return "forte"


def correlacoes_com_abandono(cursos: pd.DataFrame) -> pd.DataFrame:
    """Spearman entre cada fator de `FATORES` e o abandono, entre os cursos da tabela.

    Uma linha por fator, da associação mais forte para a mais fraca. É uma associação entre
    cursos: não prova causa nem diz nada sobre cada aluno.
    """
    linhas = []
    for coluna, rotulo in FATORES.items():
        if coluna not in cursos:
            continue
        com_valor = cursos.dropna(subset=[coluna, ABANDONO])
        if len(com_valor) < MIN_CURSOS_CORRELACAO:
            continue
        rho = correlacao_spearman(com_valor[coluna], com_valor[ABANDONO])
        linhas.append(
            {
                "fator": rotulo,
                "coluna": coluna,
                "rho": rho,
                "força": forca_da_correlacao(rho),
                "n_cursos": len(com_valor),
            }
        )
    return pd.DataFrame(linhas).sort_values("rho", key=abs, ascending=False)


def correlacao_por_edicao(
    situacao: pd.DataFrame, perfil_cursos: pd.DataFrame, fator: str
) -> pd.DataFrame:
    """Spearman entre `fator` e o abandono em cada edição com CTeSP.

    Uma correlação numa só edição (18 cursos) pode ser acaso: se a associação for real,
    deve aparecer, com o mesmo sinal, nas outras edições.
    """
    edicoes = sorted(situacao.loc[situacao["Grau"] == "CTeSP", "edicao"].unique())
    linhas = []
    for edicao in edicoes:
        cursos = cursos_ctesp(situacao, perfil_cursos, edicao)
        if fator not in cursos:
            continue
        com_valor = cursos.dropna(subset=[fator, ABANDONO])
        if len(com_valor) < MIN_CURSOS_CORRELACAO:
            continue
        linhas.append(
            {
                "edicao": int(edicao),
                "rho": correlacao_spearman(com_valor[fator], com_valor[ABANDONO]),
                "n_cursos": len(com_valor),
            }
        )
    return pd.DataFrame(linhas, columns=["edicao", "rho", "n_cursos"])


def cursos_acima_de(cursos: pd.DataFrame, limiar: float) -> pd.DataFrame:
    """Os cursos com abandono acima de `limiar` (%), do mais alto para o mais baixo."""
    return cursos[cursos[ABANDONO] > limiar].sort_values(ABANDONO, ascending=False)
