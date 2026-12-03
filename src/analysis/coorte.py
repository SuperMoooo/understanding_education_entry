"""Em que ano do curso se perdem alunos: a mesma coorte seguida da entrada ao diploma.

Lê a folha `ic_Percurso Coorte`, construída por pipeline/percurso.py, que liga curso a curso
a situação 1 ano após entrar com a taxa de conclusão. Todas as % são dos alunos que entraram.
Usada nas perguntas P3 (abandono) e P4 (CTeSP vs licenciatura).
"""

from __future__ import annotations

import pandas as pd

from .dados import IPT, POLITECNICOS, media_ponderada, nome_curto

SAIU_1_ANO = "PercentagemSaiuEnsinoSuperior1Ano"
SAIU_DEPOIS = "PercentagemSaiuDepois1Ano"
MUDOU_1_ANO = "PercentagemMudouCurso1Ano"
CONTINUOU_1_ANO = "PercentagemContinuou1Ano"
CONCLUIU_NO_TEMPO = "PercentagemConclusaoTempoEsperado"
CONCLUIU_ATE_3_ANOS = "PercentagemConclusaoTempoEsperadoMaisTresAnos"
ALUNOS = "NumeroNovosInscritos"

# As partes de uma barra que soma 100 %, pela ordem em que aparecem: perdas no 1.º ano,
# perdas depois, neutro e conclusão (lê-se como uma escala divergente).
PERCURSO = {
    SAIU_1_ANO: "Saiu no 1.º ano",
    SAIU_DEPOIS: "Saiu no 2.º ano ou depois",
    MUDOU_1_ANO: "Mudou de curso/escola no 1.º ano",
    "concluiu_atraso": "Concluiu com atraso (até +3 anos)",
    CONCLUIU_NO_TEMPO: "Concluiu no tempo esperado",
}


def mais_recentes(percurso_coorte: pd.DataFrame) -> pd.DataFrame:
    """Fica, para cada grau, a edição mais recente: a última coorte que já se segue até ao fim."""
    edicao_mais_recente = percurso_coorte.groupby("Grau")["edicao"].transform("max")
    return percurso_coorte[percurso_coorte["edicao"] == edicao_mais_recente]


def agregar(coortes: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Médias ponderadas do percurso por grupo, mais as partes que a barra precisa."""
    agregado = media_ponderada(
        coortes,
        por,
        [SAIU_1_ANO, MUDOU_1_ANO, CONTINUOU_1_ANO, SAIU_DEPOIS, CONCLUIU_NO_TEMPO, CONCLUIU_ATE_3_ANOS],
        ALUNOS,
    )
    agregado["concluiu_atraso"] = agregado[CONCLUIU_ATE_3_ANOS] - agregado[CONCLUIU_NO_TEMPO]
    # Dos que ainda estavam no curso 1 ano depois de entrar, quantos não o chegaram a concluir.
    agregado["nao_conclui_apos_1_ano"] = 100 * agregado[SAIU_DEPOIS] / agregado[CONTINUOU_1_ANO]
    return agregado


def ipt_vs_politecnicos(coortes: pd.DataFrame) -> pd.DataFrame:
    """O percurso por grau no IPT e no conjunto dos politécnicos públicos (que inclui o IPT)."""
    ipt = agregar(coortes[coortes["eh_instituicao"].astype(bool)], ["Grau"]).assign(origem=IPT)
    politecnicos = agregar(coortes, ["Grau"]).assign(origem=POLITECNICOS)
    tabela = pd.concat([ipt, politecnicos], ignore_index=True)
    tabela["grupo"] = tabela["origem"] + " · " + tabela["Grau"]
    return tabela.sort_values(["Grau", "grupo"]).reset_index(drop=True)


def coortes_seguidas(coortes: pd.DataFrame) -> dict[str, str]:
    """Os anos de entrada seguidos em cada grau (ex.: {"CTeSP": "2018/19 + 2019/20"})."""
    return coortes.groupby("Grau")["coortes"].agg(lambda anos: anos.mode().iat[0]).to_dict()


def por_instituicao(coortes: pd.DataFrame) -> pd.DataFrame:
    """O percurso por politécnico público e grau, com `eh_instituicao` a marcar o IPT."""
    agregado = agregar(coortes, ["Estabelecimento", "Grau"])
    estabelecimentos_ipt = coortes.loc[coortes["eh_instituicao"].astype(bool), "Estabelecimento"]
    agregado["eh_instituicao"] = agregado["Estabelecimento"].isin(estabelecimentos_ipt)
    return agregado


def cursos_do_ipt(coortes: pd.DataFrame, grau: str = "CTeSP") -> pd.DataFrame:
    """Um curso do IPT por linha, do que perde mais alunos (1.º ano + depois) para o que perde menos.

    `curso` leva o n.º de alunos, e a escola quando dois cursos têm o mesmo nome.
    """
    cursos = coortes[coortes["eh_instituicao"].astype(bool) & (coortes["Grau"] == grau)].copy()
    cursos["concluiu_atraso"] = cursos[CONCLUIU_ATE_3_ANOS] - cursos[CONCLUIU_NO_TEMPO]
    cursos["curso"] = cursos["NomeCurso"]
    nome_repetido = cursos["curso"].duplicated(keep=False)
    cursos.loc[nome_repetido, "curso"] += " · " + nome_curto(
        cursos.loc[nome_repetido, "UnidadeOrganica"]
    )
    cursos["curso"] += " (n=" + cursos[ALUNOS].astype(int).astype(str) + ")"
    cursos["perda"] = cursos[SAIU_1_ANO] + cursos[SAIU_DEPOIS]
    return cursos.sort_values("perda", ascending=False)


def edicao_seguida(coortes: pd.DataFrame, grau: str) -> int:
    """A edição da InfoCursos (da folha de situação) a que pertence a coorte seguida."""
    return int(coortes.loc[coortes["Grau"] == grau, "edicao"].iat[0])


def duracoes(coortes: pd.DataFrame, grau: str) -> set[float]:
    """As durações de curso (anos) presentes num grau; licenciaturas podem ter 3 ou 4."""
    return set(pd.to_numeric(coortes.loc[coortes["Grau"] == grau, "DuracaoCurso"], errors="coerce").dropna())
