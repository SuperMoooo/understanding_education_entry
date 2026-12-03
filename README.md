# CTeSP no Politécnico de Tomar (IPT / UPTomar)

Recolha reprodutível de dados públicos sobre os CTeSP do IPT (abandono, prosseguimento
para licenciatura, conclusão) e comparação com as licenciaturas.

## Estrutura

```text
src/
  pipeline/     1. recolha e limpeza: fontes -> data/processed/
  analysis/     2. as contas, um módulo por pergunta (P1 perfil ... P6 notas)
  notebooks/    3. analise_exploratoria.ipynb: a exploração e os testes aos dados
  dashboard/    4. a apresentação (Streamlit): só mostra o que analysis/ calcula
data/           raw/ (fora do git) -> interim/ -> processed/
docs/           relatório (agvd_proj1.pdf) e perguntas de investigação
sources.csv     lista de fontes a descarregar (editada à mão)
```

O notebook e o dashboard usam as mesmas funções de `analysis/`, por isso os números
nunca divergem. O notebook é onde se testa (os dados fazem sentido? a conclusão aguenta
outra edição? e sem amostras pequenas?); o dashboard só apresenta as conclusões.

## Como correr

```bash
uv sync                                   # instala tudo, incluindo pipeline/ e analysis/
uv run python -m pipeline                 # 1. fetch + build + clean -> data/processed/
uv run jupyter nbconvert --to notebook --execute --inplace src/notebooks/analise_exploratoria.ipynb
                                          # 3. volta a correr a exploração (ou abrir no VS Code)
uv run streamlit run src/dashboard/app.py # 4. a apresentação
```

Passos do pipeline em separado:

```bash
uv run python -m pipeline fetch      # 1. descarrega o que falta     -> data/raw/
uv run python -m pipeline build      # 2. extrai as linhas do IPT    -> data/interim/
uv run python -m pipeline clean      # 3. limpa para análise         -> data/processed/
uv run python -m pipeline fetch --force   # volta a descarregar tudo
```

Se o `uv` der erro de certificado (`invalid peer certificate`) numa rede com proxy,
acrescentar `--system-certs` (ex.: `uv sync --system-certs`) para usar os certificados do
Windows; o `fetch` do pipeline já o faz sozinho (`truststore`).

## `sources.csv` (editado à mão)

| coluna | significado |
| --- | --- |
| `id` | nome único; ficheiros vão para `data/raw/<id>/` |
| `enabled` | `1` descarrega, `0` ignora |
| `kind` | `file` = descarrega o `url` tal como está · `index` = abre a página `url` e descarrega os links que batem com `link_pattern` |
| `parser` | extrator a usar: `infocursos`, `dgeec_ctesp`, `dgeec_licenciatura` ou `none` (só guardar) |
| `url` | link base |
| `link_pattern` | (só `index`) regex dos links; o grupo 1 serve para ordenar |
| `select` | (só `index`) `all` ou `latest` |
| `description` | texto livre |

**Reutilizar noutro ano:** a InfoCursos é `kind=index`, por isso a edição nova
(`Infocursos_2027.xlsx`, …) é apanhada sozinha. Quando a DGEEC publicar um relatório
novo de prosseguimento por IES, acrescenta uma linha `file` com o link `api/ficheiros/...`
e o `parser` respetivo. A instituição e o grupo de comparação estão em `pipeline/config.py`.

## Saídas

- `data/manifest.csv`: proveniência de cada ficheiro (URL, data, sha256, bytes). Gerado.
- `data/raw/`: ficheiros originais (fora do git; recriados pelo `fetch`).
- `data/interim/ipt_extraido.xlsx` (+ CSVs): linhas do IPT tal como vêm da fonte.
  - `ic_<folha>`: todas as edições da InfoCursos (coluna `edicao`)
  - `ic_cmp_<folha>`: edição mais recente, média ponderada por politécnico público × grau
  - `ic_Percurso Coorte`: a mesma coorte de entrada seguida até ao diploma, curso a curso, em
    todos os politécnicos públicos (coluna `eh_instituicao`). Junta `Situacao Apos 1 Ano` (duas
    coortes por edição) com `Taxa de Conclusao` (uma coorte por edição, juntam-se duas) e
    separa quem sai no 1.º ano de quem sai depois (`pipeline/percurso.py`)
  - `dg_ctesp_ipt` / `dg_ctesp_nacional`: situação dos diplomados CTeSP no ano seguinte
  - `dg_lic_ipt` / `dg_lic_nacional`: o mesmo para licenciados (comparação)
  - `dg_*_todas`: todas as linhas de todos os relatórios, para auditar sobreposições
  - `fontes`: cópia do manifest
- `data/processed/ipt_limpo.xlsx` (+ CSVs): **usar este para a análise.** Mesmas folhas,
  limpas pelas regras de `pipeline/clean.py`, mais `limpeza_log` (regra, folha, n.º afetados):
  1. só CTeSP e Licenciatura (mestrados fora)
  2. rótulos uniformizados (`Licenciatura 1.º ciclo` → `Licenciatura`, `Publico` → `Público`, …)
  3. colunas renomeadas entre edições (ex.: `PercentagemAindaInscritosCurso` →
     `PercentagemInscritosMesmoEstabelecimentoCurso`, até à edição 2021)
  4. folhas renomeadas juntas (`Idades` → `Inscritos por Idade`)
  5. folhas com o ano no nome da coluna (`Numero Inscritos`, `Percentil Entrada`) passam a
     formato longo, uma linha por curso × ano, fica a edição mais recente
  6. percentis 0–1 → 0–100; valores fora do intervalo válido → vazio
  7. linhas sem nenhum indicador (suprimidas na fonte) e anos com 0 inscritos removidos
  8. colunas vazias e linhas duplicadas removidas
  9. amostras pequenas (`n ≤ MAX_N_PEQUENA` = 5, em `config.py`) **sinalizadas** em `amostra_pequena`, não removidas

## Notas de método

- Nos PDFs da DGEEC o ano é atribuído pela ordem das linhas (igual à da Tabela 1). Se o
  número de linhas não bater certo, a coluna `verificar` fica preenchida.
- "Não encontrado no ensino superior" não é o mesmo que abandono (pode ser estrangeiro,
  emprego, regresso mais tarde).
- Abandono (1 ano após entrar) e prosseguimento (1 ano após concluir) são medidas diferentes.
- Saída no 2.º ano ou depois = continuava no curso 1 ano após entrar − concluiu até 3 anos após
  o tempo esperado (mínimo 0). Só se ligam cursos com a conclusão publicada para todas as
  coortes, por isso o n.º de alunos das duas folhas coincide.
- Na InfoCursos, `Desemprego Registado` e `Formas Ingresso` só têm licenciaturas.
