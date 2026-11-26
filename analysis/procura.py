"""P2 · Procura: n.º de inscritos em CTeSP por ano letivo, escola e curso.

Mede a procura efetiva (todos os inscritos no curso). Não são vagas: nenhuma fonte pública
agregada publica vagas nem colocados dos CTeSP.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .dados import nome_curto

# 2014/15 tem só 1 curso: medir o crescimento a partir daí exageraria-o.
MIN_CURSOS_ANO_COMPLETO = 5
# Um curso é "novo" se o primeiro ano com inscritos está entre os últimos 3 anos letivos.
ANOS_CURSO_NOVO = 3


@dataclass(frozen=True)
class ResumoProcura:
    """Os anos-chave da série de inscritos: base, pico e o mais recente."""

    ano_base: str
    inscritos_base: int
    cursos_base: int
    ano_pico: str
    inscritos_pico: int
    ano_atual: str
    inscritos_atual: int
    cursos_atual: int

    @property
    def variacao_desde_base(self) -> float:
        """Variação (%) dos inscritos do ano base até ao ano mais recente."""
        return 100 * (self.inscritos_atual / self.inscritos_base - 1)

    @property
    def variacao_desde_pico(self) -> float:
        """Variação (%) dos inscritos do pico até ao ano mais recente (0 se o pico é agora)."""
        return 100 * (self.inscritos_atual / self.inscritos_pico - 1)


def inscritos_ctesp(inscritos: pd.DataFrame) -> pd.DataFrame:
    """As linhas de CTeSP com pelo menos 1 inscrito, com o nome curto da escola (`escola`)."""
    ctesp = inscritos[
        (inscritos["Grau"] == "CTeSP") & (inscritos["NumeroInscritos"] > 0)
    ].copy()
    ctesp["escola"] = nome_curto(ctesp["UnidadeOrganica"])
    return ctesp


def totais_por_ano(ctesp: pd.DataFrame) -> pd.DataFrame:
    """Inscritos e n.º de cursos com inscritos, por ano letivo."""
    return ctesp.groupby("ano", as_index=False).agg(
        inscritos=("NumeroInscritos", "sum"), cursos=("CodigoCurso", "nunique")
    )


def resumir(totais: pd.DataFrame) -> ResumoProcura:
    """Ano base (o 1.º com pelo menos MIN_CURSOS_ANO_COMPLETO cursos), pico e ano atual."""
    base = totais[totais["cursos"] >= MIN_CURSOS_ANO_COMPLETO].iloc[0]
    pico = totais.loc[totais["inscritos"].idxmax()]
    atual = totais.iloc[-1]
    return ResumoProcura(
        ano_base=base["ano"],
        inscritos_base=int(base["inscritos"]),
        cursos_base=int(base["cursos"]),
        ano_pico=pico["ano"],
        inscritos_pico=int(pico["inscritos"]),
        ano_atual=atual["ano"],
        inscritos_atual=int(atual["inscritos"]),
        cursos_atual=int(atual["cursos"]),
    )


def inscritos_por_escola(ctesp: pd.DataFrame) -> pd.DataFrame:
    """Inscritos e n.º de cursos por ano letivo e escola."""
    return ctesp.groupby(["ano", "escola"], as_index=False).agg(
        inscritos=("NumeroInscritos", "sum"), cursos=("CodigoCurso", "nunique")
    )


def variacao_no_ultimo_ano(por_escola: pd.DataFrame) -> pd.DataFrame:
    """Inscritos de cada escola no penúltimo (`antes`) e no último ano letivo (`depois`)."""
    por_ano = por_escola.pivot(index="ano", columns="escola", values="inscritos").sort_index()
    return pd.DataFrame(
        {"antes": por_ano.iloc[-2], "depois": por_ano.iloc[-1]}
    ).reset_index().assign(ano_antes=por_ano.index[-2], ano_depois=por_ano.index[-1])


def estado_do_curso(primeiro_ano: str, ultimo_ano: str, anos: list[str]) -> str:
    """"fechado" se não tem inscritos no ano mais recente, "novo" se abriu nos últimos
    ANOS_CURSO_NOVO anos, senão "ativo"."""
    if ultimo_ano < anos[-1]:
        return f"fechado (último ano {ultimo_ano})"
    if primeiro_ano >= anos[-ANOS_CURSO_NOVO]:
        return f"novo (desde {primeiro_ano})"
    return "ativo"


def evolucao_por_curso(ctesp: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por curso: estado, inscritos em cada ano (`evolução`), no ano atual e no pico.

    Um curso reestruturado pode mudar de código e aparecer como um fechado + um novo.
    """
    anos = sorted(ctesp["ano"].unique())
    ano_atual = anos[-1]
    cursos = []
    for (_codigo, nome, escola), curso in ctesp.groupby(["CodigoCurso", "NomeCurso", "escola"]):
        inscritos_por_ano = curso.set_index("ano")["NumeroInscritos"]
        primeiro_ano, ultimo_ano = inscritos_por_ano.index.min(), inscritos_por_ano.index.max()
        cursos.append(
            {
                "curso": nome,
                "escola": escola,
                "estado": estado_do_curso(primeiro_ano, ultimo_ano, anos),
                "evolução": [float(inscritos_por_ano.get(ano, 0)) for ano in anos],
                f"inscritos {ano_atual}": inscritos_por_ano.get(ano_atual),
                "pico": inscritos_por_ano.max(),
                "1.º ano": primeiro_ano,
            }
        )
    return pd.DataFrame(cursos).sort_values(
        ["estado", f"inscritos {ano_atual}"], ascending=[True, False]
    )
