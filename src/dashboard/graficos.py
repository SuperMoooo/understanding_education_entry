"""Gráficos Altair do dashboard. Só desenham: as tabelas chegam prontas de `analysis`.

Cores (validadas para fundo escuro com o validador de paletas, ver o README):
o IPT a verde e os outros politécnicos a cinzento, para o IPT saltar à vista; a
licenciatura a azul; as três escolas com três cores que não se confundem entre si.
"""

from __future__ import annotations

import altair as alt
import pandas as pd

from analysis import coorte
from analysis.dados import GRAUS, IPT, POLITECNICOS

FUNDO = "#0e1117"  # o fundo do tema escuro do Streamlit: separa segmentos empilhados
# Um passo mais escuro que o verde do tema (#74BC1F): esse sai da banda de luminosidade
# recomendada para marcas em fundo escuro e "brilha" mais do que as outras cores.
COR_IPT = "#6eb41d"
COR_POLITECNICOS = "#8a94a0"
COR_LICENCIATURA = "#1f77b4"
CORES_ESCOLAS = ["#e76624", "#00a888", "#9887ef"]  # laranja, verde-água, violeta

CORES_GRAU = alt.Scale(domain=GRAUS, range=[COR_IPT, COR_LICENCIATURA])
CORES_ORIGEM = alt.Scale(domain=[IPT, POLITECNICOS], range=[COR_IPT, COR_POLITECNICOS])
# Percurso: escala divergente, perdas a vermelho, neutro a cinzento, conclusão a azul.
CORES_PERCURSO = alt.Scale(
    domain=list(coorte.PERCURSO.values()),
    range=["#c23b3b", "#f09a92", "#6b717b", "#86b6ef", "#2a78d6"],
)
# Segmentos do percurso escuros o suficiente para o número dentro ir a branco.
SEGMENTOS_ESCUROS = {coorte.SAIU_1_ANO, coorte.MUDOU_1_ANO, coorte.CONCLUIU_NO_TEMPO}
# Abaixo disto o número não cabe dentro do segmento: fica só na dica (tooltip).
MIN_PCT_PARA_ROTULO = 6
# Altura de cada barra horizontal, em píxeis. Com uma altura fixa para o gráfico todo, o
# Streamlit tira-lhe o eixo e a legenda e as barras ficavam esmagadas (e metade dos nomes
# escondidos): com uma altura por barra, o gráfico cresce com o n.º de barras.
ALTURA_BARRA = alt.Step(24)
ALTURA_BARRA_EMPILHADA = alt.Step(36)
# Percentagens arredondadas na fonte somam por vezes 100.1: sem isto o eixo ia até 110.
EIXO_0_A_100 = alt.Scale(domain=[0, 100], nice=False, clamp=True)


def cores_escolas(escolas: pd.Series) -> alt.Scale:
    """Uma cor fixa por escola (por ordem alfabética), igual em todos os gráficos."""
    nomes = sorted(escolas.dropna().unique())
    return alt.Scale(domain=nomes, range=CORES_ESCOLAS[: len(nomes)])


def ranking(
    ordenadas: pd.DataFrame,
    coluna: str,
    titulo: str,
    formato: str = ".1f",
    pontos: bool = False,
) -> alt.Chart:
    """Um politécnico público por linha, do valor mais alto para o mais baixo; o IPT a verde.

    `ordenadas` vem de `analysis.dados.ordenar_instituicoes`. Com `pontos=True` desenha
    pontos num eixo que não começa em zero: serve para notas (13–16), onde barras a partir
    de zero esconderiam as diferenças.
    """
    base = alt.Chart(ordenadas).encode(
        x=alt.X(f"{coluna}:Q", title=titulo, scale=alt.Scale(zero=not pontos)),
        y=alt.Y("nome:N", sort=None, title=None),
        color=alt.condition(
            alt.datum.eh_instituicao, alt.value(COR_IPT), alt.value(COR_POLITECNICOS)
        ),
        tooltip=[
            "Estabelecimento",
            alt.Tooltip(f"{coluna}:Q", format=formato, title=titulo),
            alt.Tooltip("n_cursos:Q", title="cursos"),
            alt.Tooltip("alunos:Q", title="alunos"),
        ],
    )
    marca = (
        base.mark_circle(size=90, opacity=1)
        if pontos
        else base.mark_bar(cornerRadiusEnd=3)
    )
    return marca.properties(height=ALTURA_BARRA)


def barras_empilhadas(
    tabela: pd.DataFrame, y: str, rotulos: dict[str, str], titulo_y: str | None = None
) -> alt.Chart:
    """Barras 100 % empilhadas: uma barra por linha de `tabela`, um segmento por coluna de `rotulos`."""
    longa = tabela.melt(
        id_vars=[y],
        value_vars=[coluna for coluna in rotulos if coluna in tabela],
        var_name="indicador",
        value_name="pct",
    )
    longa["ordem"] = longa["indicador"].map(
        {coluna: i for i, coluna in enumerate(rotulos)}
    )
    longa["indicador"] = longa["indicador"].map(rotulos)
    return (
        alt.Chart(longa)
        .mark_bar(stroke=FUNDO, strokeWidth=2)
        .encode(
            x=alt.X("pct:Q", title="% dos alunos", stack="zero", scale=EIXO_0_A_100),
            y=alt.Y(f"{y}:N", title=titulo_y, sort=list(tabela[y])),
            color=alt.Color(
                "indicador:N",
                sort=list(rotulos.values()),
                title=None,
                legend=alt.Legend(orient="bottom", columns=3),
            ),
            order="ordem:Q",
            tooltip=[y, "indicador", alt.Tooltip("pct:Q", format=".1f", title="%")],
        )
        .properties(height=ALTURA_BARRA_EMPILHADA)
    )


def barras_percurso(tabela: pd.DataFrame, y: str) -> alt.LayerChart:
    """O que aconteceu a 100 alunos que entraram: uma barra por linha de `tabela`.

    Os segmentos são desenhados à mão (início/fim) em vez de empilhados pelo Altair, para
    o número de cada segmento ficar centrado nele.
    """
    longa = tabela.melt(
        id_vars=[y, coorte.ALUNOS],
        value_vars=list(coorte.PERCURSO),
        var_name="parte",
        value_name="pct",
    )
    longa["pct"] = longa["pct"].fillna(0)
    longa["resultado"] = longa["parte"].map(coorte.PERCURSO)
    longa["ordem"] = longa["parte"].map(
        {parte: i for i, parte in enumerate(coorte.PERCURSO)}
    )
    longa = longa.sort_values([y, "ordem"])
    longa["fim"] = longa.groupby(y)["pct"].cumsum()
    longa["inicio"] = longa["fim"] - longa["pct"]
    longa["meio"] = (longa["inicio"] + longa["fim"]) / 2
    longa["fundo_escuro"] = longa["parte"].isin(SEGMENTOS_ESCUROS)

    base = alt.Chart(longa).encode(
        y=alt.Y(
            f"{y}:N", sort=list(tabela[y]), title=None, axis=alt.Axis(labelLimit=340)
        )
    )
    barras = base.mark_bar(stroke=FUNDO, strokeWidth=2).encode(
        x=alt.X(
            "inicio:Q",
            title="% dos alunos que entraram no 1.º ano",
            scale=EIXO_0_A_100,
        ),
        x2="fim:Q",
        color=alt.Color(
            "resultado:N",
            scale=CORES_PERCURSO,
            sort=list(coorte.PERCURSO.values()),
            title=None,
            legend=alt.Legend(orient="bottom", columns=3),
        ),
        tooltip=[
            alt.Tooltip(f"{y}:N", title="grupo"),
            "resultado",
            alt.Tooltip("pct:Q", format=".1f", title="%"),
            alt.Tooltip(f"{coorte.ALUNOS}:Q", title="alunos que entraram"),
        ],
    )
    numeros = (
        base.transform_filter(alt.datum.pct >= MIN_PCT_PARA_ROTULO)
        .mark_text(fontSize=11)
        .encode(
            x="meio:Q",
            text=alt.Text("pct:Q", format=".0f"),
            color=alt.condition(
                alt.datum.fundo_escuro, alt.value("#ffffff"), alt.value("#0b0b0b")
            ),
        )
    )
    return (barras + numeros).properties(height=ALTURA_BARRA_EMPILHADA)


def linhas(
    tabela: pd.DataFrame,
    x: str,
    y: str,
    cor: str,
    titulo_y: str,
    escala: alt.Scale | None = None,
    dica_extra: tuple = (),
    zero: bool = True,
) -> alt.Chart:
    """Uma linha por valor de `cor`, ao longo de `x` (anos ou edições)."""
    # Com uma só linha, o título do gráfico já diz o que é; a legenda mostraria também os
    # valores da escala que não estão no gráfico (ex.: "Licenciatura" sem linha).
    legenda = alt.Undefined if tabela[cor].nunique() > 1 else None
    return (
        alt.Chart(tabela)
        .mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2)
        .encode(
            x=alt.X(f"{x}:O", title=None),
            y=alt.Y(f"{y}:Q", title=titulo_y, scale=alt.Scale(zero=zero)),
            color=alt.Color(
                f"{cor}:N", title=None, scale=escala or alt.Undefined, legend=legenda
            ),
            tooltip=[x, cor, alt.Tooltip(f"{y}:Q", format=".1f"), *dica_extra],
        )
    )


def barras_agrupadas(
    longa: pd.DataFrame,
    x: str,
    ordem_x: list,
    cor: str,
    escala: alt.Scale,
    titulo_x: str | None,
    titulo_y: str,
    facetas: str | None = None,
) -> alt.Chart:
    """Barras lado a lado (`cor` dentro de cada `x`), opcionalmente uma faceta por `facetas`.

    `longa` tem uma coluna `pct` com o valor de cada barra.
    """
    grafico = (
        alt.Chart(longa)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            x=alt.X(
                f"{x}:N", sort=ordem_x, title=titulo_x, axis=alt.Axis(labelAngle=0)
            ),
            xOffset=alt.XOffset(f"{cor}:N"),
            y=alt.Y("pct:Q", title=titulo_y),
            color=alt.Color(f"{cor}:N", scale=escala, title=None),
            tooltip=[campo for campo in (facetas, cor, x) if campo]
            + [alt.Tooltip("pct:Q", format=".1f", title="%")],
        )
    )
    if facetas is None:
        return grafico.properties(height=280)
    return grafico.properties(width=320, height=260).facet(
        column=alt.Column(f"{facetas}:N", title=None)
    )


def inscritos_por_escola(tabela: pd.DataFrame) -> alt.Chart:
    """Inscritos por ano letivo, empilhados por escola."""
    return (
        alt.Chart(tabela)
        .mark_bar(stroke=FUNDO, strokeWidth=1)
        .encode(
            x=alt.X("ano:O", title=None),
            y=alt.Y("inscritos:Q", title="Inscritos CTeSP"),
            color=alt.Color(
                "escola:N",
                scale=cores_escolas(tabela["escola"]),
                title=None,
                legend=alt.Legend(orient="bottom"),
            ),
            tooltip=["ano", "escola", "inscritos", "cursos"],
        )
        .properties(height=320)
    )


def abandono_vs_fator(
    cursos: pd.DataFrame, fator: str, rotulo: str, abandono: str, alunos: str
) -> alt.Chart:
    """Um ponto por curso: `fator` no eixo horizontal, abandono no vertical, tamanho = alunos."""
    return (
        alt.Chart(cursos.dropna(subset=[fator, abandono]))
        .mark_circle(opacity=0.85, stroke=FUNDO, strokeWidth=2)
        .encode(
            x=alt.X(f"{fator}:Q", title=rotulo),
            y=alt.Y(f"{abandono}:Q", title="% não encontrados"),
            size=alt.Size(f"{alunos}:Q", title="alunos", legend=None),
            color=alt.Color(
                "escola:N",
                scale=cores_escolas(cursos["escola"]),
                title=None,
                legend=alt.Legend(orient="bottom"),
            ),
            tooltip=[
                "NomeCurso",
                "escola",
                alt.Tooltip(f"{abandono}:Q", format=".1f", title="% não encontrados"),
                alt.Tooltip(f"{fator}:Q", format=".1f", title=rotulo),
                alt.Tooltip(f"{alunos}:Q", title="alunos"),
            ],
        )
        .properties(height=340)
    )
