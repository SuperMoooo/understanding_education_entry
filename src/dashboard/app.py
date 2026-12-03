"""Apresentação: o percurso dos alunos de CTeSP no Politécnico de Tomar (IPT / UPTomar).

Correr na raiz do projeto:
    uv run python -m pipeline              # gera data/processed/ (só se ainda não existir)
    uv run streamlit run src/dashboard/app.py

Este ficheiro só apresenta. As contas estão em `analysis/` (as mesmas do notebook
src/notebooks/analise_exploratoria.ipynb, onde está a exploração e os testes) e os gráficos em
graficos.py. Um separador por pergunta, pela ordem do percurso do aluno: quem entra ->
quantos entram -> quantos abandonam -> quantos concluem -> quantos prosseguem -> com que
nota saem. Cada separador abre com a resposta; os números são calculados, não escritos à mão.
"""

import graficos  # same folder: streamlit puts the script's folder on sys.path
import pandas as pd
import streamlit as st

from analysis import (
    abandono,
    conclusao,
    coorte,
    dados,
    notas,
    perfil,
    procura,
    prosseguimento,
)
from analysis.dados import IPT, MAX_N_PEQUENA, POLITECNICOS

# Limiar do relatório (secção 7) para a lista de cursos a rever primeiro.
LIMIAR_ABANDONO_ALTO = 48
# Abaixo disto, um curso tem poucos alunos para um valor fiável (um aluno = 3+ pp).
POUCOS_ALUNOS = 30

# Como cada indicador do perfil se diz numa frase ("o CTeSP tem mais estrangeiros").
QUEM = {
    "pct_mulheres": "mulheres",
    "pct_estrangeiros": "estrangeiros",
    "pct_25_mais": "alunos com 25 ou mais anos",
}

# st.cache_data guarda cada CSV lido: o Streamlit volta a correr o script a cada clique.
carregar = st.cache_data(dados.carregar)


# --------------------------------------------------------------------------- texto
def pct(valor: float, casas: int = 1) -> str:
    """Uma percentagem para mostrar: 36.9 %."""
    return f"{valor:.{casas}f} %"


def mais_ou_menos(diferenca: float) -> str:
    """ "mais" se a diferença é positiva, "menos" se não."""
    return "mais" if diferenca > 0 else "menos"


def enumerar(itens: list[str]) -> str:
    """["a", "b", "c"] -> "a, b e c"."""
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def legenda_ranking(ordenadas: pd.DataFrame, quando: str) -> None:
    """Escreve por baixo de um ranking a posição do IPT (1 = valor mais alto)."""
    posicao = dados.posicao_do_ipt(ordenadas)
    if posicao is not None:
        st.caption(
            f"Tomar: {posicao}.º valor mais alto em {len(ordenadas)} politécnicos públicos ({quando})."
        )


def mostrar_ranking(
    comparacao: pd.DataFrame,
    grau: str,
    coluna: str,
    titulo: str,
    quando: str,
    formato: str = ".1f",
    pontos: bool = False,
) -> None:
    """Ranking dos politécnicos públicos num grau, com a posição do IPT por baixo."""
    ordenadas = dados.ordenar_instituicoes(comparacao, grau, coluna)
    if ordenadas.empty:
        st.info("Sem dados de comparação.")
        return
    st.altair_chart(
        graficos.ranking(ordenadas, coluna, titulo, formato, pontos), width="stretch"
    )
    legenda_ranking(ordenadas, quando)


# --------------------------------------------------------------------------- 1. perfil
def mostrar_quem_entra(perfil_cursos: pd.DataFrame) -> None:
    """P1: perfil dos inscritos (sexo, nacionalidade, idade), CTeSP vs licenciatura."""
    if perfil_cursos.empty:
        st.info("Sem dados de perfil.")
        return
    por_ano = perfil.indicadores(perfil_cursos, ["AnoLetivo", "Grau"])
    ano = perfil.ano_mais_recente_ctesp(por_ano)
    do_ano = por_ano[por_ano["AnoLetivo"] == ano].set_index("Grau")
    ctesp, licenciatura = do_ano.loc["CTeSP"], do_ano.loc["Licenciatura"]

    diferencas = [
        f"{mais_ou_menos(ctesp[indicador] - licenciatura[indicador])} {QUEM[indicador]}"
        for indicador in perfil.INDICADORES
    ]
    st.subheader(f"Face à licenciatura, o CTeSP tem {enumerar(diferencas)}")
    st.caption(
        f"Todos os inscritos no IPT em {ano} (todos os anos do curso): "
        f"{ctesp['NumeroInscritos']:.0f} em CTeSP e {licenciatura['NumeroInscritos']:.0f} em "
        "licenciatura. Só há dados do IPT: o pipeline não extrai estas folhas para as outras escolas."
    )
    for coluna, (indicador, rotulo) in zip(
        st.columns(3), perfil.INDICADORES.items(), strict=True
    ):
        coluna.metric(
            f"{rotulo} · CTeSP ({ano})",
            pct(ctesp[indicador]),
            delta=f"{ctesp[indicador] - licenciatura[indicador]:+.1f} pp vs licenciatura",
            delta_color="off",
        )

    st.markdown(f"#### Idade dos inscritos ({ano})")
    st.altair_chart(
        graficos.barras_agrupadas(
            perfil.distribuicao_idades(por_ano, ano),
            x="idade",
            ordem_x=list(perfil.IDADES.values()),
            cor="Grau",
            escala=graficos.CORES_GRAU,
            titulo_x="Idade",
            titulo_y="% dos inscritos",
        ),
        width="stretch",
    )
    st.caption(
        "Os escalões 25–27, 28–30, 31–39 e 40+ juntam vários anos de idade: compare as barras "
        "entre graus, não a altura entre escalões."
    )

    st.markdown("#### Evolução")
    for coluna, (indicador, rotulo) in zip(
        st.columns(3), perfil.INDICADORES.items(), strict=True
    ):
        coluna.altair_chart(
            graficos.linhas(
                por_ano,
                "AnoLetivo",
                indicador,
                "Grau",
                rotulo,
                escala=graficos.CORES_GRAU,
                dica_extra=("NumeroInscritos",),
            ).properties(height=240),
            width="stretch",
        )
    estrangeiros = perfil.primeiro_ano_e_maximo(por_ano, "pct_estrangeiros")
    mais_velhos = perfil.primeiro_ano_e_maximo(por_ano, "pct_25_mais")
    st.markdown(
        "A mudança no tempo é maior do que a diferença entre graus: no CTeSP, os estrangeiros "
        f"passaram de {pct(estrangeiros['valor_inicial'])} ({estrangeiros['ano_inicial']}) para "
        f"{pct(estrangeiros['valor_maximo'])} ({estrangeiros['ano_maximo']}), e os alunos com 25 ou "
        f"mais anos de {pct(mais_velhos['valor_inicial'])} para {pct(mais_velhos['valor_maximo'])} "
        f"({mais_velhos['ano_maximo']})."
    )


# --------------------------------------------------------------------------- 2. procura
def mostrar_procura(inscritos: pd.DataFrame) -> None:
    """P2: o n.º de inscritos em CTeSP ao longo do tempo, por escola e por curso."""
    if inscritos.empty:
        st.info("Sem dados de inscritos.")
        return
    ctesp = procura.inscritos_ctesp(inscritos)
    resumo = procura.resumir(procura.totais_por_ano(ctesp))

    if resumo.ano_pico == resumo.ano_atual:
        st.subheader(
            f"Os inscritos em CTeSP cresceram {resumo.variacao_desde_base:.0f} % desde "
            f"{resumo.ano_base} e estão no máximo"
        )
    else:
        st.subheader(
            f"Os inscritos em CTeSP cresceram {resumo.variacao_desde_base:.0f} % desde "
            f"{resumo.ano_base}, mas caíram {abs(resumo.variacao_desde_pico):.0f} % desde o pico "
            f"de {resumo.ano_pico}"
        )
    st.caption(
        "N.º de inscritos (todos os anos do curso) por ano letivo, InfoCursos. Mede a procura "
        f"efetiva, não as vagas, que nenhuma fonte pública publica. Base = {resumo.ano_base}, o "
        f"1.º ano com pelo menos {procura.MIN_CURSOS_ANO_COMPLETO} cursos."
    )
    coluna_1, coluna_2, coluna_3 = st.columns(3)
    coluna_1.metric(
        f"Inscritos CTeSP ({resumo.ano_atual})",
        f"{resumo.inscritos_atual}",
        delta=f"{resumo.variacao_desde_base:+.0f} % desde {resumo.ano_base}",
    )
    coluna_2.metric(f"Máximo ({resumo.ano_pico})", f"{resumo.inscritos_pico}")
    coluna_3.metric(
        f"Cursos ativos ({resumo.ano_atual})",
        f"{resumo.cursos_atual}",
        delta=f"{resumo.cursos_atual - resumo.cursos_base:+d} desde {resumo.ano_base}",
        delta_color="off",
    )

    por_escola = procura.inscritos_por_escola(ctesp)
    st.altair_chart(graficos.inscritos_por_escola(por_escola), width="stretch")
    ultimo_ano = procura.variacao_no_ultimo_ano(por_escola)
    st.caption(
        f"De {ultimo_ano['ano_antes'].iat[0]} para {ultimo_ano['ano_depois'].iat[0]}: "
        + "; ".join(
            f"{linha.escola} {linha.antes:.0f} → {linha.depois:.0f}"
            for linha in ultimo_ano.itertuples()
        )
        + "."
    )

    st.markdown("#### Que cursos crescem, diminuem, abriram ou fecharam?")
    por_curso = procura.evolucao_por_curso(ctesp)
    anos = sorted(ctesp["ano"].unique())
    st.dataframe(
        por_curso,
        hide_index=True,
        width="stretch",
        column_config={
            "evolução": st.column_config.LineChartColumn(
                f"evolução {anos[0]}–{anos[-1]}", y_min=0
            )
        },
    )
    st.caption(
        f"“Novo” = surgiu nos últimos {procura.ANOS_CURSO_NOVO} anos. “Fechado” = sem inscritos no "
        "ano mais recente. Um curso pode mudar de código ao ser reestruturado e aparecer como "
        "fechado + novo."
    )


# --------------------------------------------------------------------------- 3. abandono
def mostrar_abandono(
    situacao: pd.DataFrame,
    comparacao: pd.DataFrame,
    perfil_cursos: pd.DataFrame,
    coortes: pd.DataFrame,
) -> None:
    """P3: abandono no CTeSP, face aos outros politécnicos, por ano do curso, escola e curso."""
    edicao = abandono.ultima_edicao(situacao)
    situacao_agora = abandono.ipt_vs_politecnicos(situacao, comparacao)
    abandono_ipt = dados.valor(situacao_agora, abandono.ABANDONO, "CTeSP", IPT)
    abandono_politecnicos = dados.valor(
        situacao_agora, abandono.ABANDONO, "CTeSP", POLITECNICOS
    )
    abandono_licenciatura = dados.valor(
        situacao_agora, abandono.ABANDONO, "Licenciatura", IPT
    )

    st.subheader(
        f"{pct(abandono_ipt)} dos novos alunos de CTeSP não estão no ensino superior um ano "
        f"depois: {abandono_ipt - abandono_politecnicos:+.1f} pp face aos politécnicos públicos"
    )
    st.caption(
        "Alunos inscritos pela 1.ª vez no 1.º ano (2 coortes por edição), 1 ano depois. "
        "“Não encontrado no ensino superior” é a melhor aproximação ao abandono, mas inclui "
        "quem foi estudar para o estrangeiro ou interrompeu e voltou mais tarde."
    )
    coluna_1, coluna_2, coluna_3 = st.columns(3)
    coluna_1.metric(
        "Abandono CTeSP · IPT",
        pct(abandono_ipt),
        delta=f"{abandono_ipt - abandono_politecnicos:+.1f} pp vs politécnicos",
        delta_color="inverse",  # mais abandono é pior: a seta fica vermelha
    )
    coluna_2.metric(
        "Abandono CTeSP · politécnicos públicos", pct(abandono_politecnicos)
    )
    coluna_3.metric("Abandono Licenciatura · IPT", pct(abandono_licenciatura))

    st.altair_chart(
        graficos.barras_empilhadas(situacao_agora, "grupo", abandono.SITUACAO),
        width="stretch",
    )
    st.caption(
        f"Edição InfoCursos {edicao}. Médias ponderadas pelo n.º de alunos de cada curso."
    )

    st.markdown("#### Comparação com os outros politécnicos públicos (CTeSP)")
    mostrar_ranking(
        comparacao,
        "CTeSP",
        abandono.ABANDONO,
        "% não encontrados no ensino superior",
        quando=f"edição {edicao}",
    )

    st.markdown("#### Evolução no IPT")
    serie_ctesp = abandono.serie(situacao).query("Grau == 'CTeSP'")
    st.altair_chart(
        graficos.linhas(
            serie_ctesp,
            "edicao",
            abandono.ABANDONO,
            "Grau",
            "% não encontrados",
            escala=graficos.CORES_GRAU,
            dica_extra=("coortes", "n_cursos"),
        ),
        width="stretch",
    )
    st.caption("O CTeSP só aparece na InfoCursos a partir da edição 2019.")

    mostrar_ano_em_que_saem(situacao, coortes)
    mostrar_escola_ou_curso(situacao, perfil_cursos, edicao)


def mostrar_ano_em_que_saem(situacao: pd.DataFrame, coortes: pd.DataFrame) -> None:
    """P3: a mesma coorte de CTeSP seguida até ao fim: sai no 1.º ano ou depois?"""
    st.markdown("### Saem no 1.º ou no 2.º ano?")
    percurso = (
        coorte.ipt_vs_politecnicos(coortes) if not coortes.empty else pd.DataFrame()
    )
    if (
        percurso.empty
        or not ((percurso["Grau"] == "CTeSP") & (percurso["origem"] == IPT)).any()
    ):
        st.info("Sem dados para seguir uma coorte de CTeSP até ao fim do curso.")
        return
    percurso_ctesp = percurso[percurso["Grau"] == "CTeSP"]
    ipt = percurso_ctesp[percurso_ctesp["origem"] == IPT].iloc[0]
    politecnicos = percurso_ctesp[percurso_ctesp["origem"] == POLITECNICOS].iloc[0]
    anos_de_entrada = coorte.coortes_seguidas(coortes)["CTeSP"]

    st.caption(
        f"Os mesmos alunos seguidos do 1.º ano até ao diploma: entraram no CTeSP em "
        f"{anos_de_entrada}. Junta, curso a curso, a situação 1 ano após entrar com a taxa de "
        "conclusão. “2.º ano ou depois” = ainda estava no curso 1 ano depois de entrar, mas não "
        "o concluiu até 3 anos após o tempo esperado (5 anos depois de entrar)."
    )
    for coluna, indicador, rotulo in zip(
        st.columns(3),
        (coorte.SAIU_1_ANO, coorte.SAIU_DEPOIS, "nao_conclui_apos_1_ano"),
        (
            "Saem no 1.º ano · IPT",
            "Saem no 2.º ano ou depois · IPT",
            "Dos que passam o 1.º ano, não concluem",
        ),
        strict=True,
    ):
        coluna.metric(
            rotulo,
            pct(ipt[indicador]),
            delta=f"{ipt[indicador] - politecnicos[indicador]:+.1f} pp vs politécnicos",
            delta_color="inverse",
        )
    st.altair_chart(graficos.barras_percurso(percurso_ctesp, "grupo"), width="stretch")
    diferenca_1_ano = ipt[coorte.SAIU_1_ANO] - politecnicos[coorte.SAIU_1_ANO]
    diferenca_depois = ipt[coorte.SAIU_DEPOIS] - politecnicos[coorte.SAIU_DEPOIS]
    st.markdown(
        f"Por cada **100 alunos** que entram num CTeSP do IPT, **{ipt[coorte.SAIU_1_ANO]:.0f}** "
        f"saem do ensino superior logo no 1.º ano e **{ipt[coorte.MUDOU_1_ANO]:.0f}** mudam de "
        f"curso ou de escola; outros **{ipt[coorte.SAIU_DEPOIS]:.0f}** passam o 1.º ano mas não "
        "chegam a concluir. Face aos politécnicos públicos, a diferença está sobretudo "
        f"**{'no 1.º ano' if diferenca_1_ano > diferenca_depois else 'no 2.º ano ou depois'}** "
        f"({diferenca_1_ano:+.1f} pp no 1.º ano, {diferenca_depois:+.1f} pp depois)."
    )
    situacao_da_coorte = situacao[
        (situacao["edicao"] == coorte.edicao_seguida(coortes, "CTeSP"))
        & (situacao["Grau"] == "CTeSP")
    ]
    st.caption(
        f"IPT: {int(ipt['n_cursos'])} de {len(situacao_da_coorte)} cursos e "
        f"{ipt[coorte.ALUNOS]:.0f} de {situacao_da_coorte[abandono.ALUNOS].sum():.0f} alunos; os "
        "outros cursos não têm taxa de conclusão publicada para todas as suas coortes. "
        f"Politécnicos públicos: {int(politecnicos['n_cursos'])} cursos, "
        f"{politecnicos[coorte.ALUNOS]:.0f} alunos (inclui o IPT). “Saiu no 2.º ano ou depois” "
        "inclui também quem mudou de curso mais tarde e os poucos ainda inscritos 5 anos depois."
    )

    st.markdown("#### Comparação com os outros politécnicos públicos (CTeSP)")
    por_instituicao = coorte.por_instituicao(coortes)
    coluna_1, coluna_2 = st.columns(2)
    with coluna_1:
        st.markdown("**Saem no 1.º ano**")
        mostrar_ranking(
            por_instituicao,
            "CTeSP",
            coorte.SAIU_1_ANO,
            "% saiu no 1.º ano",
            quando=f"entradas {anos_de_entrada}",
        )
    with coluna_2:
        st.markdown("**Saem no 2.º ano ou depois**")
        mostrar_ranking(
            por_instituicao,
            "CTeSP",
            coorte.SAIU_DEPOIS,
            "% saiu no 2.º ano ou depois",
            quando=f"entradas {anos_de_entrada}",
        )

    st.markdown("#### Por curso (IPT, CTeSP)")
    cursos = coorte.cursos_do_ipt(coortes, "CTeSP")
    st.altair_chart(graficos.barras_percurso(cursos, "curso"), width="stretch")
    st.caption(
        "Ordenado pelo total que saiu sem concluir (1.º ano + depois). Em cursos com poucos "
        "alunos, um aluno muda o valor vários pontos percentuais."
    )


def mostrar_escola_ou_curso(
    situacao: pd.DataFrame, perfil_cursos: pd.DataFrame, edicao: int
) -> None:
    """P3: o abandono depende da escola, do tamanho ou do perfil do curso?"""
    st.markdown("### O abandono depende da escola ou do curso?")
    por_escola = abandono.por_escola(situacao)
    cursos = abandono.cursos_ctesp(situacao, perfil_cursos, edicao)
    correlacoes = abandono.correlacoes_com_abandono(cursos)

    coluna_escolas, coluna_cursos = st.columns([1, 1])
    with coluna_escolas:
        mostrar_escolas_edicao_a_edicao(por_escola, edicao)
    with coluna_cursos:
        # o fator com a associação mais forte nesta edição (a tabela vem ordenada por |ρ|)
        mostrar_fator_mais_forte(
            situacao, perfil_cursos, cursos, correlacoes.iloc[0], edicao
        )

    st.markdown(f"#### Tamanho e perfil do curso vs abandono (edição {edicao})")
    st.dataframe(
        correlacoes[["fator", "rho", "força", "n_cursos"]].rename(
            columns={"rho": "Spearman ρ"}
        ),
        hide_index=True,
        column_config={"Spearman ρ": st.column_config.NumberColumn(format="%+.2f")},
    )

    st.markdown(f"#### Cursos CTeSP (edição {edicao})")
    colunas = abandono.colunas_situacao(situacao)
    tabela = (
        cursos[["NomeCurso", "escola", abandono.ALUNOS, *colunas, "amostra_pequena"]]
        .rename(columns={abandono.ALUNOS: "n alunos", **abandono.SITUACAO})
        .sort_values(abandono.SITUACAO[abandono.ABANDONO], ascending=False)
    )
    st.dataframe(
        tabela,
        hide_index=True,
        width="stretch",
        column_config={
            rotulo: st.column_config.NumberColumn(format="%.1f %%")
            for rotulo in abandono.SITUACAO.values()
        },
    )


def mostrar_escolas_edicao_a_edicao(por_escola: pd.DataFrame, edicao: int) -> None:
    """Abandono por escola em cada edição: se as linhas se cruzam, a escola não o explica."""
    st.markdown("**Por escola, edição a edição**")
    st.altair_chart(
        graficos.linhas(
            por_escola,
            "edicao",
            abandono.ABANDONO,
            "escola",
            "% não encontrados",
            escala=graficos.cores_escolas(por_escola["escola"]),
            dica_extra=("n_cursos",),
        ).properties(height=340),
        width="stretch",
    )
    ja_foram_a_mais_baixa = abandono.escolas_que_ja_foram_a_mais_baixa(por_escola)
    agora = por_escola[por_escola["edicao"] == edicao].sort_values(
        abandono.ABANDONO, ascending=False
    )
    st.caption(
        f"Edição {edicao}: "
        + ", ".join(
            f"{linha.escola} {pct(getattr(linha, abandono.ABANDONO))}"
            for linha in agora.itertuples()
        )
        + f". {len(ja_foram_a_mais_baixa)} escolas diferentes já tiveram o abandono mais baixo: "
        "a ordem muda de edição para edição, por isso a escola não explica o abandono de forma estável."
    )


def mostrar_fator_mais_forte(
    situacao: pd.DataFrame,
    perfil_cursos: pd.DataFrame,
    cursos: pd.DataFrame,
    mais_forte: pd.Series,
    edicao: int,
) -> None:
    """Um ponto por curso: abandono vs o fator mais associado, e se a associação se repete."""
    st.markdown(f"**Por curso: abandono vs {mais_forte['fator']}**")
    st.altair_chart(
        graficos.abandono_vs_fator(
            cursos,
            mais_forte["coluna"],
            mais_forte["fator"],
            abandono.ABANDONO,
            abandono.ALUNOS,
        ),
        width="stretch",
    )
    # Uma correlação numa só edição pode ser acaso: mostra-se o intervalo nas outras edições.
    por_edicao = abandono.correlacao_por_edicao(
        situacao, perfil_cursos, mais_forte["coluna"]
    )
    anteriores = por_edicao[por_edicao["edicao"] != edicao]
    st.caption(
        f"Spearman ρ = {mais_forte['rho']:+.2f} ({mais_forte['força']}, {mais_forte['n_cursos']} "
        f"cursos, edição {edicao}). Nas edições anteriores, ρ variou entre "
        f"{anteriores['rho'].min():+.2f} e {anteriores['rho'].max():+.2f}: a associação não se "
        "repete de forma estável. É uma associação entre cursos, não prova causa."
    )


# --------------------------------------------------------------------------- 4. CTeSP vs licenciatura
def mostrar_ctesp_vs_licenciatura(
    situacao: pd.DataFrame,
    taxa: pd.DataFrame,
    comparacao_taxa: pd.DataFrame,
    coortes: pd.DataFrame,
) -> None:
    """P4: abandono, conclusão e ano em que se perdem alunos, CTeSP vs licenciatura."""
    if taxa.empty:
        st.info("Sem dados de conclusão.")
        return
    edicao = int(taxa["edicao"].max())
    conclusao_agora = conclusao.ipt_vs_politecnicos(taxa, comparacao_taxa)
    no_tempo_ipt = dados.valor(
        conclusao_agora, conclusao.NO_TEMPO_ESPERADO, "CTeSP", IPT
    )
    no_tempo_politecnicos = dados.valor(
        conclusao_agora, conclusao.NO_TEMPO_ESPERADO, "CTeSP", POLITECNICOS
    )

    st.subheader(
        f"Só {pct(no_tempo_ipt)} dos alunos de CTeSP do IPT concluem no tempo esperado, "
        f"contra {pct(no_tempo_politecnicos)} nos politécnicos públicos"
    )
    st.caption(
        "O CTeSP dura 2 anos e a licenciatura 3. “No tempo esperado” respeita a duração de cada um."
    )

    st.markdown("#### Abandono (1 ano após entrar)")
    st.altair_chart(
        graficos.linhas(
            abandono.serie(situacao),
            "edicao",
            abandono.ABANDONO,
            "Grau",
            "% não encontrados",
            escala=graficos.CORES_GRAU,
            dica_extra=("coortes",),
        ),
        width="stretch",
    )

    st.markdown("#### Conclusão")
    st.altair_chart(
        graficos.barras_agrupadas(
            conclusao.em_formato_longo(conclusao_agora),
            x="medida",
            ordem_x=list(conclusao.CONCLUSAO.values()),
            cor="origem",
            escala=graficos.CORES_ORIGEM,
            titulo_x=None,
            titulo_y="% que concluiu",
            facetas="Grau",
        )
    )
    st.caption(
        f"Edição {edicao}; alunos que entraram em "
        + "; ".join(
            f"{ano} ({grau})" for grau, ano in conclusao.coorte_por_grau(taxa).items()
        )
        + ". Cada grau segue uma coorte diferente."
    )
    for coluna, grau in zip(st.columns(2), dados.GRAUS, strict=True):
        with coluna:
            st.markdown(f"**{grau}: % que concluiu no tempo esperado**")
            mostrar_ranking(
                comparacao_taxa,
                grau,
                conclusao.NO_TEMPO_ESPERADO,
                "% concluiu no tempo esperado",
                quando=f"edição {edicao}",
            )
    mostrar_percurso_por_grau(coortes)


def mostrar_percurso_por_grau(coortes: pd.DataFrame) -> None:
    """P4: em que ano do curso se perdem alunos, CTeSP vs licenciatura, IPT vs politécnicos."""
    st.markdown("#### Em que ano do curso se perdem alunos?")
    if coortes.empty:
        st.info("Sem dados para seguir uma coorte até ao fim do curso.")
        return
    percurso = coorte.ipt_vs_politecnicos(coortes)
    st.altair_chart(graficos.barras_percurso(percurso, "grupo"), width="stretch")
    percurso_ipt = percurso[percurso["origem"] == IPT].set_index("Grau")
    if set(dados.GRAUS) <= set(percurso_ipt.index):
        artigo = {"CTeSP": "o CTeSP", "Licenciatura": "a licenciatura"}
        frases = [
            f"{artigo[grau]} perde mais alunos "
            f"**{'no 1.º ano' if linha[coorte.SAIU_1_ANO] > linha[coorte.SAIU_DEPOIS] else 'no 2.º ano ou depois'}** "
            f"({linha[coorte.SAIU_1_ANO]:.0f} contra {linha[coorte.SAIU_DEPOIS]:.0f} em cada 100 que entram)"
            for grau, linha in percurso_ipt.loc[dados.GRAUS].iterrows()
        ]
        st.markdown("No IPT, " + "; ".join(frases) + ".")
    so_licenciaturas_de_3_anos = coorte.duracoes(coortes, "Licenciatura") == {3}
    st.caption(
        "Os mesmos alunos seguidos da entrada ao diploma (situação 1 ano após entrar + taxa de "
        "conclusão, curso a curso). Entradas: "
        + "; ".join(
            f"{grau} {anos}" for grau, anos in coorte.coortes_seguidas(coortes).items()
        )
        + ". "
        + (
            "Só licenciaturas de 3 anos: as de 4 anos seguem outra coorte. "
            if so_licenciaturas_de_3_anos
            else ""
        )
        + "Na licenciatura, “2.º ano ou depois” cobre dois anos do curso (2.º e 3.º); no CTeSP, só o 2.º."
    )


# --------------------------------------------------------------------------- 5. prosseguimento
def mostrar_prosseguimento(
    relatorio_ipt: pd.DataFrame, nacional: pd.DataFrame, licenciados: pd.DataFrame
) -> None:
    """P5: quantos diplomados CTeSP seguem para licenciatura, e se ficam no IPT."""
    if relatorio_ipt.empty:
        st.info("Sem dados DGEEC para o CTeSP.")
        return
    diplomados = prosseguimento.diplomados_ctesp_ipt(relatorio_ipt)
    referencia = prosseguimento.ano_de_referencia(diplomados)
    fica_no_ipt = prosseguimento.percentagem_que_fica_no_ipt(referencia)

    st.subheader(
        f"{referencia['pct_licenciatura']:.0f} % dos diplomados CTeSP de "
        f"{referencia['ano_letivo_diploma']} seguiram para licenciatura"
        + (
            f", e {fica_no_ipt:.0f} % desses ficaram no IPT"
            if fica_no_ipt is not None
            else ""
        )
    )
    st.caption(
        "Situação no ano letivo seguinte ao diploma (relatórios DGEEC por instituição). "
        "Mede-se 1 ano após *concluir*, não após entrar."
    )
    coluna_1, coluna_2, coluna_3 = st.columns(3)
    coluna_1.metric(
        f"Seguem para licenciatura ({referencia['ano_letivo_diploma']})",
        f"{referencia['pct_licenciatura']:.0f} %",
    )
    if fica_no_ipt is not None:
        coluna_2.metric("Desses, ficam no IPT", f"{fica_no_ipt:.0f} %")
    coluna_3.metric("Diplomados CTeSP nesse ano", f"{int(referencia['n_diplomados'])}")

    diplomados["ano"] = (
        diplomados["ano_letivo_diploma"]
        + " (n="
        + diplomados["n_diplomados"].astype(int).astype(str)
        + ")"
    )
    st.altair_chart(
        graficos.barras_empilhadas(
            diplomados, "ano", prosseguimento.PROSSEGUIMENTO, "Ano do diploma"
        ),
        width="stretch",
    )

    st.markdown("#### IPT vs nacional: % que segue para licenciatura")
    st.altair_chart(
        graficos.linhas(
            prosseguimento.ipt_vs_nacional(diplomados, nacional),
            "ano_letivo_diploma",
            "pct_licenciatura",
            "grupo",
            "%",
        ),
        width="stretch",
    )
    if not licenciados.empty:
        continuam = prosseguimento.licenciados_que_continuam(licenciados)
        st.caption(
            "Para comparar: entre os licenciados do IPT, só "
            f"{continuam['pct_continua'].min():.0f}–{continuam['pct_continua'].max():.0f} % "
            f"continuaram a estudar no ano seguinte ({continuam['ano_letivo_diploma'].iat[0]} a "
            f"{continuam['ano_letivo_diploma'].iat[-1]}). O CTeSP funciona muito mais como ponte."
        )

    if diplomados["amostra_pequena"].any():
        st.warning(
            f"Anos com {MAX_N_PEQUENA} ou menos diplomados (pouco fiáveis): "
            + ", ".join(
                diplomados.loc[diplomados["amostra_pequena"], "ano_letivo_diploma"]
            )
        )
    if diplomados["relatorios_discordam"].any():
        st.warning(
            "Há anos em que relatórios diferentes dão valores diferentes (usa-se o mais recente)."
        )
    st.info(
        "**Porquê mudar de escola?** Os dados mostram *quantos* vão para outra escola, mas não "
        "*porquê*. Explicar isso (oferta de cursos, condições, localização) exigiria outra fonte, "
        "por exemplo um inquérito."
    )


# --------------------------------------------------------------------------- 6. notas
def mostrar_notas(classificacoes: pd.DataFrame, comparacao: pd.DataFrame) -> None:
    """P6: nota final dos diplomados CTeSP face à licenciatura e aos outros politécnicos."""
    if classificacoes.empty:
        st.info("Sem dados de classificações.")
        return
    edicao = int(classificacoes["edicao"].max())
    notas_agora = notas.ipt_vs_politecnicos(classificacoes, comparacao)
    media_ipt = dados.valor(notas_agora, "nota_media", "CTeSP", IPT)
    media_politecnicos = dados.valor(notas_agora, "nota_media", "CTeSP", POLITECNICOS)
    # Iguais à 2.ª casa decimal: é como aparecem no ecrã.
    if round(media_ipt, 2) == round(media_politecnicos, 2):
        comparativo = "igual à"
    else:
        comparativo = "acima da" if media_ipt > media_politecnicos else "abaixo da"

    st.subheader(
        f"Os diplomados CTeSP do IPT terminam com {media_ipt:.2f} de média, "
        f"{comparativo} dos politécnicos públicos ({media_politecnicos:.2f})"
    )
    st.caption(
        "Classificação final dos diplomados (2 anos de diplomados por edição), InfoCursos. "
        "Notas mais altas não significam necessariamente mais aprendizagem: os critérios de "
        "avaliação diferem entre cursos, graus e escolas."
    )
    mostrar_medias_das_notas(notas_agora)

    st.markdown(f"#### Distribuição das notas (edição {edicao})")
    st.altair_chart(
        graficos.barras_agrupadas(
            notas.distribuicao(notas_agora),
            x="nota",
            ordem_x=list(notas.NOTAS.values()),
            cor="origem",
            escala=graficos.CORES_ORIGEM,
            titulo_x="Nota final",
            titulo_y="% dos diplomados",
            facetas="Grau",
        )
    )
    st.markdown(
        f"No IPT, {notas.percentagem_entre(notas_agora, 'CTeSP', IPT, 14, 16):.0f} % dos "
        "diplomados CTeSP terminam com 14 a 16; na licenciatura, "
        f"{notas.percentagem_entre(notas_agora, 'Licenciatura', IPT, 12, 13):.0f} % terminam com 12 ou 13."
    )

    st.markdown("#### Evolução da nota média no IPT")
    st.altair_chart(
        graficos.linhas(
            notas.evolucao_nota_media(classificacoes),
            "edicao",
            "NotaFinalMedia",
            "Grau",
            "Nota final média",
            escala=graficos.CORES_GRAU,
            zero=False,
        ),
        width="stretch",
    )

    st.markdown("#### Comparação com os outros politécnicos públicos")
    comparacao_com_media = notas.comparacao_com_nota_media(comparacao)
    for coluna, grau in zip(st.columns(2), dados.GRAUS, strict=True):
        with coluna:
            st.markdown(f"**{grau}**")
            mostrar_ranking(
                comparacao_com_media,
                grau,
                "nota_media",
                "Nota final média",
                quando=f"edição {edicao}",
                formato=".2f",
                pontos=True,
            )


def mostrar_medias_das_notas(notas_agora: pd.DataFrame) -> None:
    """Quatro métricas lado a lado: nota média de cada grau, no IPT e nos politécnicos públicos."""
    grau_e_origem = [
        (grau, origem) for grau in dados.GRAUS for origem in (IPT, POLITECNICOS)
    ]
    for coluna, (grau, origem) in zip(st.columns(4), grau_e_origem, strict=True):
        media = dados.valor(notas_agora, "nota_media", grau, origem)
        if media is not None:
            rotulo = "IPT" if origem == IPT else "politécnicos"
            coluna.metric(f"Nota média {grau} · {rotulo}", f"{media:.2f}")


# --------------------------------------------------------------------------- conclusões
def mostrar_conclusoes(
    situacao: pd.DataFrame,
    comparacao_situacao: pd.DataFrame,
    perfil_cursos: pd.DataFrame,
    taxa: pd.DataFrame,
    comparacao_taxa: pd.DataFrame,
    relatorio_ipt: pd.DataFrame,
) -> None:
    """As cinco conclusões e recomendações do relatório, com os números calculados agora."""
    st.subheader("Conclusões e recomendações")
    edicao = abandono.ultima_edicao(situacao)
    mostrar_conclusao_abandono(situacao, comparacao_situacao)
    mostrar_conclusao_cursos(situacao, perfil_cursos, edicao)
    mostrar_conclusao_estrangeiros(situacao, perfil_cursos, edicao)
    mostrar_conclusao_taxa_de_conclusao(taxa, comparacao_taxa)
    mostrar_conclusao_prosseguimento(relatorio_ipt)


def mostrar_conclusao_abandono(
    situacao: pd.DataFrame, comparacao_situacao: pd.DataFrame
) -> None:
    """Conclusão 1: o abandono no CTeSP do IPT face aos politécnicos públicos."""
    situacao_agora = abandono.ipt_vs_politecnicos(situacao, comparacao_situacao)
    abandono_ipt = dados.valor(situacao_agora, abandono.ABANDONO, "CTeSP", IPT)
    abandono_politecnicos = dados.valor(
        situacao_agora, abandono.ABANDONO, "CTeSP", POLITECNICOS
    )
    ranking_abandono = dados.ordenar_instituicoes(
        comparacao_situacao, "CTeSP", abandono.ABANDONO
    )
    st.markdown(
        f"**1. O abandono é o principal problema.** {pct(abandono_ipt)} dos novos alunos de CTeSP "
        f"não estão no ensino superior um ano depois ({abandono_ipt - abandono_politecnicos:+.1f} pp "
        f"face aos politécnicos públicos; {dados.posicao_do_ipt(ranking_abandono)}.º valor mais alto "
        f"em {len(ranking_abandono)}). Recomenda-se acompanhamento no 1.º ano.  \n"
        "*Incerteza:* “não encontrado” não é o mesmo que abandono."
    )


def mostrar_conclusao_cursos(
    situacao: pd.DataFrame, perfil_cursos: pd.DataFrame, edicao: int
) -> None:
    """Conclusão 2: os cursos com mais abandono, a rever primeiro."""
    cursos = abandono.cursos_ctesp(situacao, perfil_cursos, edicao)
    a_rever = abandono.cursos_acima_de(cursos, LIMIAR_ABANDONO_ALTO)
    pequenos = int((a_rever[abandono.ALUNOS] < POUCOS_ALUNOS).sum())
    st.markdown(
        "**2. Priorizar cursos, não escolas.** As escolas trocam de posição de edição para "
        f"edição, mas os cursos vão de {pct(cursos[abandono.ABANDONO].min())} a "
        f"{pct(cursos[abandono.ABANDONO].max())} de abandono. Os {len(a_rever)} cursos acima de "
        f"{LIMIAR_ABANDONO_ALTO} % devem ser os primeiros a rever: "
        f"{enumerar(list(a_rever['NomeCurso']))}.  \n"
        f"*Incerteza:* {pequenos} destes têm menos de {POUCOS_ALUNOS} alunos em duas coortes."
    )


def mostrar_conclusao_estrangeiros(
    situacao: pd.DataFrame, perfil_cursos: pd.DataFrame, edicao: int
) -> None:
    """Conclusão 3: os alunos estrangeiros, com a ressalva de que a associação não é estável."""
    estrangeiros = abandono.correlacao_por_edicao(
        situacao, perfil_cursos, "pct_estrangeiros"
    )
    rho_agora = estrangeiros.loc[estrangeiros["edicao"] == edicao, "rho"].iat[0]
    anteriores = estrangeiros[estrangeiros["edicao"] != edicao]
    por_ano = perfil.indicadores(perfil_cursos, ["AnoLetivo", "Grau"])
    evolucao = perfil.primeiro_ano_e_maximo(por_ano, "pct_estrangeiros")
    st.markdown(
        "**3. Perceber o que se passa com os alunos estrangeiros.** Passaram de "
        f"{pct(evolucao['valor_inicial'])} para até {pct(evolucao['valor_maximo'])} dos inscritos "
        f"em CTeSP, e na edição {edicao} os cursos com mais estrangeiros têm mais abandono "
        f"(ρ = {rho_agora:+.2f}). Vale a pena perceber, com os serviços académicos, se estes alunos "
        "saem do país, mudam de vida ou precisam de apoio (língua, horários, trabalho).  \n"
        f"*Incerteza:* nas edições anteriores, ρ variou entre {anteriores['rho'].min():+.2f} e "
        f"{anteriores['rho'].max():+.2f}; é uma associação entre cursos, não causa."
    )


def mostrar_conclusao_taxa_de_conclusao(
    taxa: pd.DataFrame, comparacao_taxa: pd.DataFrame
) -> None:
    """Conclusão 4: quantos concluem o CTeSP no tempo esperado, face aos pares."""
    conclusao_agora = conclusao.ipt_vs_politecnicos(taxa, comparacao_taxa)
    ranking_conclusao = dados.ordenar_instituicoes(
        comparacao_taxa, "CTeSP", conclusao.NO_TEMPO_ESPERADO
    )
    st.markdown(
        "**4. A conclusão está muito abaixo dos pares.** "
        f"{pct(dados.valor(conclusao_agora, conclusao.NO_TEMPO_ESPERADO, 'CTeSP', IPT))} concluem "
        "em dois anos, contra "
        f"{pct(dados.valor(conclusao_agora, conclusao.NO_TEMPO_ESPERADO, 'CTeSP', POLITECNICOS))} nos "
        f"politécnicos públicos ({dados.posicao_do_ipt(ranking_conclusao)}.º em "
        f"{len(ranking_conclusao)}). Convém rever onde os alunos ficam presos (estágio, unidades "
        "curriculares com mais reprovações).  \n"
        f"*Incerteza:* são alunos que entraram em {conclusao.coorte_por_grau(taxa).get('CTeSP')}."
    )


def mostrar_conclusao_prosseguimento(relatorio_ipt: pd.DataFrame) -> None:
    """Conclusão 5: o CTeSP como porta de entrada para as licenciaturas do IPT."""
    diplomados = prosseguimento.diplomados_ctesp_ipt(relatorio_ipt)
    # os anos com poucos diplomados (2015/16: 5) dariam um intervalo enganador
    fiaveis = diplomados[~diplomados["amostra_pequena"]]
    st.markdown(
        "**5. O CTeSP já alimenta as licenciaturas do IPT.** "
        f"{fiaveis['pct_licenciatura_mesma_ies'].min():.0f}–{fiaveis['pct_licenciatura_mesma_ies'].max():.0f} % "
        "dos diplomados seguem para licenciatura no IPT e nunca mais de "
        f"{fiaveis['pct_licenciatura_outra_ies'].max():.0f} % vão para outra escola. Reduzir o abandono "
        "e aumentar a conclusão no CTeSP é também uma forma de captar alunos para as licenciaturas.  \n"
        f"*Incerteza:* os dados por instituição só vão até {diplomados['ano_letivo_diploma'].iat[-1]}."
    )


# --------------------------------------------------------------------------- dados e método
def mostrar_dados_e_metodo() -> None:
    """Definições, origem dos dados e registo de limpeza."""
    st.subheader("Dados e método")
    st.markdown("""
- **Perfil e procura** = todos os inscritos no curso (não só os que entraram nesse ano), InfoCursos.
- **Abandono** = alunos *não encontrados no ensino superior* 1 ano após entrar (InfoCursos).
  Não é igual a abandono: pode ser estrangeiro, emprego ou regresso mais tarde.
- **Em que ano saem** (1.º ano vs 2.º ano ou depois) = a mesma coorte seguida em duas folhas da
  InfoCursos, ligadas curso a curso (`ic_Percurso Coorte`): *Situação após 1 ano* (cada edição
  junta duas coortes de entrada) e *Taxa de conclusão* (uma coorte por edição; juntam-se duas).
  “Saiu no 2.º ano ou depois” = ainda estava no curso 1 ano depois de entrar, mas não o concluiu
  até 3 anos após o tempo esperado. Inclui quem mudou de curso mais tarde e os poucos ainda
  inscritos. Só entram cursos com taxa de conclusão publicada para todas as suas coortes.
- **Prosseguimento** = situação 1 ano após *concluir* o CTeSP (relatórios DGEEC por instituição).
  É uma medida diferente do abandono, sobre outro grupo de alunos.
- **Notas** = classificação final dos diplomados; a média das outras escolas é calculada a partir
  da distribuição por nota (10–20).
- As médias de escola são **ponderadas pelo n.º de alunos** de cada curso.
- Comparação = todos os politécnicos públicos, edição mais recente da InfoCursos.
- **Amostras pequenas** (n ≤ 5) estão incluídas e marcadas na coluna `amostra_pequena`; o
  notebook confirma que tirá-las não muda as conclusões.
- **Vagas**: nenhuma fonte pública agregada publica vagas e colocados dos CTeSP (são fixados
  por cada instituição), por isso a procura é medida pelos inscritos.
- Recolha e limpeza em `pipeline/`, contas em `analysis/`, exploração e testes em
  `src/notebooks/analise_exploratoria.ipynb`. Cada regra de limpeza está registada abaixo.
""")
    st.markdown("#### Registo de limpeza")
    st.dataframe(carregar("limpeza_log"), hide_index=True, width="stretch")
    st.markdown("#### Ficheiros de origem")
    st.dataframe(
        carregar("fontes"),
        hide_index=True,
        width="stretch",
        column_config={"url": st.column_config.LinkColumn()},
    )


# --------------------------------------------------------------------------- página
def main() -> None:
    """Monta a página: cabeçalho e um separador por pergunta."""
    st.set_page_config(page_title="CTeSP no IPT", layout="wide")
    st.title("CTeSP no Politécnico de Tomar")
    st.caption(
        "O percurso do aluno: quem entra → quantos entram → quantos abandonam → quantos concluem "
        "→ quantos prosseguem → com que nota saem. Dados públicos da InfoCursos e da DGEEC."
    )

    situacao = carregar("ic_Situacao Apos 1 Ano")
    if situacao.empty:
        st.error("Falta data/processed/. Corre primeiro `uv run python -m pipeline`.")
        st.stop()
    comparacao_situacao = carregar("ic_cmp_Situacao Apos 1 Ano")
    perfil_cursos = perfil.perfil_por_curso(
        carregar("ic_Inscritos por Sexo"),
        carregar("ic_Inscritos por Nacionalidade"),
        carregar("ic_Inscritos por Idade"),
    )
    percurso_coorte = carregar("ic_Percurso Coorte")
    coortes = (
        coorte.mais_recentes(percurso_coorte)
        if not percurso_coorte.empty
        else percurso_coorte
    )
    taxa, comparacao_taxa = (
        carregar("ic_Taxa de Conclusao"),
        carregar("ic_cmp_Taxa de Conclusao"),
    )
    relatorio_ipt = carregar("dg_ctesp_ipt")

    separadores = st.tabs(
        [
            "1. Quem entra",
            "2. Procura",
            "3. Abandono",
            "4. CTeSP vs Licenciatura",
            "5. Prosseguimento",
            "6. Notas finais",
            "Conclusões",
            "Dados e método",
        ]
    )
    with separadores[0]:
        mostrar_quem_entra(perfil_cursos)
    with separadores[1]:
        mostrar_procura(carregar("ic_Numero Inscritos"))
    with separadores[2]:
        mostrar_abandono(situacao, comparacao_situacao, perfil_cursos, coortes)
    with separadores[3]:
        mostrar_ctesp_vs_licenciatura(situacao, taxa, comparacao_taxa, coortes)
    with separadores[4]:
        mostrar_prosseguimento(
            relatorio_ipt, carregar("dg_ctesp_nacional"), carregar("dg_lic_ipt")
        )
    with separadores[5]:
        mostrar_notas(
            carregar("ic_Classificacoes Finais"),
            carregar("ic_cmp_Classificacoes Finais"),
        )
    with separadores[6]:
        mostrar_conclusoes(
            situacao,
            comparacao_situacao,
            perfil_cursos,
            taxa,
            comparacao_taxa,
            relatorio_ipt,
        )
    with separadores[7]:
        mostrar_dados_e_metodo()


main()
