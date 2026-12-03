// Builds ctesp-ipt.pptx: a 10–12 minute talk (in Portuguese) on the CTeSP pipeline,
// the barriers it solved and what the results ask of the IPT.
//
// Run from this folder:  npm install, then  npm run build
// (the build script sets NODE_PATH so the pptx skill's apply_theme.js finds pptxgenjs here;
// that helper lives in ~/.claude/skills/pptx, so building needs the skill installed).
// Every number comes from docs/agvd_proj1.pdf or data/processed/ (sources noted per constant).

const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(path.join(
  process.env.USERPROFILE || process.env.HOME,
  ".claude/skills/pptx/scripts/apply_theme.js",
));

const OUTPUT_FILE = "ctesp-ipt.pptx";

// ---------------------------------------------------------------------------
// Look: dark throughout, like the Streamlit dashboard (.streamlit/config.toml,
// src/dashboard/charts.py), so the deck and the dashboard share one palette.
// ---------------------------------------------------------------------------
const THEME = {
  name: "CTeSP IPT",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    // On a dark deck the scheme's "light" slots hold the text and the "dark" ones the
    // surfaces, so C.background1 is the text colour and C.text2 the card colour below.
    dk1: "0E1117", // slide background (the dashboard's dark theme)
    lt1: "F2F4F1", // main text
    dk2: "1A2230", // cards and table header
    lt2: "AEB6BF", // secondary text (8:1 on the background)
    accent1: "74BC1F", // IPT green, the dashboard's primaryColor: titles' accents, big numbers
    accent2: "8A94A0", // public polytechnics (neutral: the IPT is the focus)
    accent3: "E76624", // ESGT
    accent4: "00A888", // ESTA
    accent5: "9887EF", // ESTT
    accent6: "1F77B4", // licenciatura at another institution
    hlink: "74BC1F",
    folHlink: "9887EF",
  },
};

// Hex values for the options pptxgenjs only accepts as hex (backgrounds, chart colours).
const BACKGROUND_HEX = THEME.colors.dk1;
const TEXT_HEX = THEME.colors.lt1;
const MUTED_HEX = THEME.colors.lt2;
const GRID_HEX = "2A3340"; // recessive grid lines and row rules
// Chart marks use the dashboard's IPT_COLOUR, one step darker than the brand green:
// #74BC1F leaves the lightness band for marks on a dark surface (dataviz validator).
const IPT_MARK_HEX = "6EB41D";
const PEERS_MARK_HEX = THEME.colors.accent2;
const OTHER_INSTITUTION_HEX = THEME.colors.accent6;
const OTHER_LEVEL_HEX = "C9CFD6"; // a light neutral: its thin segment must show next to the grey of "not found"
// Entity → colour, the same on every slide (and in the dashboard).
const SCHOOL_COLOURS = {
  ESGT: THEME.colors.accent3,
  ESTA: THEME.colors.accent4,
  ESTT: THEME.colors.accent5,
};
// Code is shown in a monospace face: the one deliberate exception to the theme's two fonts.
const CODE_FONT = "Courier New";

// ---------------------------------------------------------------------------
// Data (report = docs/agvd_proj1.pdf)
// ---------------------------------------------------------------------------
// Report, Table 3 and Table 4 (InfoCursos 2026 edition), weighted by new students.
const NOT_FOUND_AFTER_ONE_YEAR = { ipt: [36.9, 21.1], peers: [25.6, 11.6] }; // [CTeSP, licenciatura]
const COMPLETED_ON_TIME = { ipt: [30.1, 39.4], peers: [45.8, 50.3] };
const DEGREES = ["CTeSP", "Licenciatura"];
// analysis.dropout.series (data/processed/ic_Situacao Apos 1 Ano.csv): IPT CTeSP, % not found
// 1 year after entering, per InfoCursos edition (each edition pools two entry cohorts).
const EDITIONS = ["2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"];
const CTESP_DROPOUT_BY_EDITION = [19.4, 21.3, 18.8, 29.7, 41.3, 37.2, 32.4, 36.9];

// data/processed/ic_Situacao Apos 1 Ano.csv, 2026 edition, IPT CTeSP courses
// (analysis.dropout.ctesp_courses). Ascending, so the highest bar is drawn on top.
// [label, school, new students in the two cohorts, % not found after 1 year]
// Courses with fewer new students than this get an asterisk: read their % with care.
const SMALL_COURSE_STUDENTS = 30;
const DROPOUT_BY_COURSE = [
  ["Contabilidade e Fiscalidade", "ESGT", 20, 5.0],
  ["Design Multimédia", "ESTT", 50, 16.0],
  ["Tecnologia no Desporto", "ESTT", 12, 16.7],
  ["Programação de Sistemas de Informação", "ESTT", 70, 21.4],
  ["Animação e Modelação 3D e Jogos", "ESTA", 56, 30.4],
  ["Marketing Digital", "ESGT", 87, 35.6],
  ["Informática", "ESTA", 84, 35.7],
  ["Segurança e Proteção Civil", "ESTT", 58, 36.2],
  ["Gestão Administrativa de RH", "ESGT", 74, 37.8],
  ["Sistemas Ferroviários", "ESTT", 34, 38.2],
  ["Som e Imagem", "ESTA", 36, 38.9],
  ["Gestão de Turismo", "ESGT", 33, 48.5],
  ["Contabilidade e Gestão", "ESGT", 49, 51.0],
  ["Informática de Gestão", "ESGT", 29, 51.7],
  ["Manutenção de Sistemas Mecatrónicos", "ESTA", 40, 52.5],
  ["Automação Industrial", "ESTT", 27, 55.6],
  ["Análises Laboratoriais", "ESTT", 24, 58.3],
  ["Energias Renováveis", "ESTT", 9, 66.7],
];
// Report, section 5.3.
const DROPOUT_BY_SCHOOL = [
  ["ESGT", "Gestão, Tomar", "39,7%"],
  ["ESTA", "Tecnologia, Abrantes", "38,0%"],
  ["ESTT", "Tecnologia, Tomar", "33,1%"],
];

// data/processed/dg_ctesp_ipt.csv (DGEEC report 2020/21). 2015/16 left out: 5 graduates.
const GRADUATION_YEARS = ["2016/17", "2017/18", "2018/19", "2019/20", "2020/21"];
const SITUATION_AFTER_DIPLOMA = [
  { name: "Licenciatura no IPT", values: [46, 52, 58, 52, 47], colour: IPT_MARK_HEX },
  { name: "Licenciatura noutra instituição", values: [3, 4, 2, 6, 5], colour: OTHER_INSTITUTION_HEX },
  { name: "Outro nível de ensino", values: [0, 2, 0, 0, 4], colour: OTHER_LEVEL_HEX },
  { name: "Não encontrado", values: [51, 42, 40, 42, 45], colour: PEERS_MARK_HEX },
];

// ---------------------------------------------------------------------------
// Frame
// ---------------------------------------------------------------------------
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333" × 7.5"
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "André Montoito";
pres.title = "O percurso dos alunos de CTeSP no Politécnico de Tomar";
const C = pres.SchemeColor;
const TEXT = C.background1;
const MUTED = C.background2;
const CARD = C.text2;
const GREEN = C.accent1;

const MARGIN_X = 0.6;
const CONTENT_W = 13.333 - 2 * MARGIN_X;
const CONTENT_TOP = 2.2;

pres.defineSlideMaster({
  title: "CAPA",
  background: { color: BACKGROUND_HEX },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: MARGIN_X, y: 1.3, w: 10, h: 0.4,
      fontSize: 14, bold: true, color: GREEN, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: MARGIN_X, y: 1.8, w: CONTENT_W, h: 1.1,
      fontSize: 48, bold: true, color: TEXT, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: MARGIN_X, y: 3.1, w: 9.6, h: 0.9,
      fontSize: 18, color: MUTED, margin: 0, valign: "top" }, text: "" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTEUDO",
  background: { color: BACKGROUND_HEX },
  margin: [0.5, MARGIN_X, 0.7, MARGIN_X],
  slideNumber: { x: 12.23, y: 6.95, w: 0.5, h: 0.3, fontSize: 10, color: MUTED_HEX, align: "right" },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: MARGIN_X, y: 0.45, w: 9, h: 0.32,
      fontSize: 13, bold: true, color: GREEN, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: MARGIN_X, y: 0.8, w: CONTENT_W, h: 1.25,
      fontSize: 34, bold: true, color: TEXT, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "source", type: "body", x: MARGIN_X, y: 6.9, w: 11.3, h: 0.4,
      fontSize: 10, color: MUTED, margin: 0, valign: "top" }, text: "" } },
  ],
});

/** A content slide with its eyebrow, action title and source line filled in. */
function addContentSlide({ section, eyebrow, title, source, notes }) {
  const slide = pres.addSlide({ masterName: "CONTEUDO", sectionTitle: section });
  slide.addText(eyebrow, { placeholder: "eyebrow" });
  slide.addText(title, { placeholder: "title" });
  if (source) slide.addText(source, { placeholder: "source" });
  slide.addNotes(notes);
  return slide;
}

/** Plain text box; every option object is fresh because pptxgenjs mutates them. */
function addText(slide, text, options) {
  slide.addText(text, { isTextBox: true, margin: 0, valign: "top", color: TEXT, fontSize: 14, ...options });
}

/** A big green serif numeral: the deck's repeated motif for steps and actions. */
function addNumeral(slide, text, options) {
  addText(slide, text, { fontFace: THEME.headFontFace, bold: true, color: GREEN, fontSize: 32, ...options });
}

function addCard(slide, x, y, w, h, objectName) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, fill: { color: CARD }, line: { type: "none" }, objectName,
  });
}

/** Chart options every chart shares, built fresh per call (pptxgenjs mutates options). */
function baseChartOptions() {
  return {
    catAxisLabelColor: MUTED_HEX,
    valAxisLabelColor: MUTED_HEX,
    catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 12,
    valAxisLabelFontSize: 11,
    catAxisLineShow: false,
    valAxisLineShow: false,
    valGridLine: { color: GRID_HEX, size: 0.5 },
    catGridLine: { style: "none" },
    dataLabelColor: TEXT_HEX,
    dataLabelFontFace: "+mn-lt",
    dataLabelFontSize: 12,
    legendColor: TEXT_HEX,
    legendFontFace: "+mn-lt",
    legendFontSize: 12,
    titleColor: TEXT_HEX,
    titleFontFace: "+mn-lt",
    titleFontSize: 14,
    showTitle: true,
  };
}

// ---------------------------------------------------------------------------
// 1 · Cover
// ---------------------------------------------------------------------------
{
  pres.addSection({ title: "Introdução" });
  const slide = pres.addSlide({ masterName: "CAPA", sectionTitle: "Introdução" });
  slide.addText("AGVD · Projeto 1 · Politécnico de Tomar", { placeholder: "eyebrow" });
  slide.addText("O percurso dos alunos de CTeSP no IPT", { placeholder: "title" });
  slide.addText(
    "Um pipeline reprodutível sobre dados públicos, os obstáculos que teve de resolver e o que os resultados pedem à escola.",
    { placeholder: "body" },
  );
  addText(slide, "André Montoito · dezembro de 2026", { x: MARGIN_X, y: 4.15, w: 6, h: 0.35, fontSize: 14, color: MUTED });

  // The talk's four parts, as a line of stops.
  const stops = ["Pipeline", "Obstáculos", "Resultados", "Ações"];
  const lineY = 5.95;
  const stopSpacing = CONTENT_W / stops.length;
  slide.addShape(pres.shapes.LINE, {
    x: MARGIN_X + 0.08, y: lineY, w: stopSpacing * (stops.length - 1), h: 0,
    line: { color: GRID_HEX, width: 1.5 }, objectName: "path-line",
  });
  stops.forEach((stop, index) => {
    const x = MARGIN_X + index * stopSpacing;
    slide.addShape(pres.shapes.OVAL, {
      x, y: lineY - 0.08, w: 0.16, h: 0.16, fill: { color: GREEN }, line: { type: "none" }, objectName: `path-stop-${index + 1}`,
    });
    addText(slide, stop, { x, y: lineY + 0.2, w: stopSpacing - 0.1, h: 0.35, fontSize: 13, color: MUTED });
  });
  slide.addNotes(
    "Este trabalho segue o percurso de um aluno de CTeSP no IPT: quem entra, quantos entram, quantos saem, quantos concluem, quantos prosseguem para licenciatura e com que nota. " +
      "Destina-se à Presidência e aos diretores de curso de CTeSP. Vou mostrar como os dados foram recolhidos, o que tornou isso difícil e o que os resultados dizem que o IPT deve fazer.",
  );
}

// ---------------------------------------------------------------------------
// 2 · Pipeline
// ---------------------------------------------------------------------------
{
  pres.addSection({ title: "Pipeline" });
  const slide = addContentSlide({
    section: "Pipeline",
    eyebrow: "O pipeline",
    title: "Três etapas transformam ficheiros públicos num único conjunto de dados limpo",
    source: "Fontes: InfoCursos (edições 2015–2026), relatórios DGEEC de prosseguimento de estudos, DGES",
    notes:
      "A recolha é um pipeline em Python. A etapa 1 descarrega as fontes listadas em sources.csv; a InfoCursos é lida a partir da página índice, por isso uma nova edição é apanhada sozinha. " +
      "A etapa 2 guarda as linhas do IPT (código 3240, ou o nome nas edições sem código) e calcula a média ponderada dos 20 politécnicos públicos. " +
      "A etapa 3 aplica nove regras de limpeza, todas registadas. Os notebooks e o dashboard usam as mesmas funções de análise, por isso os números nunca divergem.",
  });
  const stages = [
    ["1", "Recolher", "Descarrega as fontes de sources.csv. Novas edições da InfoCursos são encontradas sozinhas.", "→ data/raw/"],
    ["2", "Extrair", "Lê 12 edições em Excel e 7 relatórios PDF; guarda as linhas do IPT e a média dos 20 politécnicos.", "→ data/interim/"],
    ["3", "Limpar", "Aplica 9 regras, cada uma registada, para todas as edições se lerem da mesma forma.", "→ data/processed/"],
    ["", "Analisar", "6 notebooks testam cada número; o dashboard mostra os mesmos cálculos.", "→ relatório e dashboard"],
  ];
  const cardW = 2.75;
  const gap = (CONTENT_W - stages.length * cardW) / (stages.length - 1);
  const cardY = CONTENT_TOP + 0.05;
  const cardH = 3.0;
  stages.forEach(([number, name, description, output], index) => {
    const x = MARGIN_X + index * (cardW + gap);
    // The analysis is not a pipeline stage: an outlined card without a number, so the
    // title's "três etapas" matches what the slide shows.
    const isPipelineStage = number !== "";
    if (isPipelineStage) {
      addCard(slide, x, cardY, cardW, cardH, `stage-${index + 1}`);
      addNumeral(slide, number, { x: x + 0.25, y: cardY + 0.2, w: 0.8, h: 0.6, fontSize: 36 });
    } else {
      slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
        x, y: cardY, w: cardW, h: cardH, rectRadius: 0.08, fill: { color: BACKGROUND_HEX },
        line: { color: MUTED_HEX, width: 1, dashType: "dash" }, objectName: `stage-${index + 1}`,
      });
      addText(slide, "Depois", { x: x + 0.25, y: cardY + 0.35, w: 1.5, h: 0.4, fontSize: 16, bold: true, color: MUTED });
    }
    addText(slide, name, { x: x + 0.25, y: cardY + 0.85, w: cardW - 0.5, h: 0.4, fontSize: 20, bold: true });
    addText(slide, description, { x: x + 0.25, y: cardY + 1.3, w: cardW - 0.5, h: 1.2, fontSize: 14, color: MUTED });
    addText(slide, output, {
      x: x + 0.25, y: cardY + 2.55, w: cardW - 0.4, h: 0.3, fontSize: 12, color: GREEN,
      fontFace: isPipelineStage ? CODE_FONT : THEME.bodyFontFace,
    });
    if (index < stages.length - 1) {
      slide.addShape(pres.shapes.RIGHT_ARROW, {
        x: x + cardW + (gap - 0.24) / 2, y: cardY + cardH / 2 - 0.12, w: 0.24, h: 0.24,
        fill: { color: GREEN }, line: { type: "none" }, objectName: `stage-arrow-${index + 1}`,
      });
    }
  });
  const commandY = cardY + cardH + 0.35;
  addCard(slide, MARGIN_X, commandY, CONTENT_W, 0.85, "command");
  addText(slide, "uv run pipeline", { x: MARGIN_X + 0.3, y: commandY, w: 3.2, h: 0.85, valign: "middle", fontSize: 20, color: GREEN, fontFace: CODE_FONT, bold: true });
  addText(
    slide,
    "Um comando corre as três etapas. Cada download fica registado com URL, data e sha256 em data/manifest.csv, por isso tudo se pode refazer no próximo ano.",
    { x: MARGIN_X + 3.6, y: commandY, w: CONTENT_W - 3.9, h: 0.85, valign: "middle", fontSize: 14, color: MUTED },
  );
}

// ---------------------------------------------------------------------------
// 3 · Barrier: reading Excel and PDF
// ---------------------------------------------------------------------------
{
  pres.addSection({ title: "Obstáculos" });
  const slide = addContentSlide({
    section: "Obstáculos",
    eyebrow: "Obstáculo 1 · Ler as fontes",
    title: "Os dados vêm em Excel feito para pessoas e em tabelas dentro de PDF",
    source: "Código: pipeline/extraction/infocursos.py e dgeec.py · Nenhum ano do IPT ficou marcado; 2020/21 conferido à mão com a Tabela 5 do relatório",
    notes:
      "A InfoCursos publica um Excel por ano, com dezenas de MB e uma dúzia de folhas. Cada folha tem títulos por cima da tabela e o cabeçalho muda de linha entre edições, por isso o pipeline procura a linha que diz Estabelecimento em vez de assumir uma posição. " +
      "Uma coluna só passa a número se pelo menos 90% dos valores forem números, porque algumas misturam rótulos como 2019/20 com números. " +
      "Os dados de prosseguimento por instituição só existem nos relatórios PDF da DGEEC. O pdfplumber tira o texto, uma expressão regular apanha a linha do IPT, e o ano, que é uma célula fundida, é atribuído pela ordem da tabela nacional. Se as contagens não batem, a linha fica marcada para confirmar no PDF. Quando dois relatórios cobrem o mesmo ano, fica o mais recente.",
  });
  const columnW = 5.9;
  const columns = [
    {
      x: MARGIN_X,
      heading: "InfoCursos · Excel",
      detail: "12 edições anuais, uma dúzia de folhas cada",
      problem: "Títulos por cima da tabela, cabeçalho que muda de linha entre edições, notas de rodapé e códigos com zeros à esquerda.",
      steps: [
        "Procura o cabeçalho: a linha, entre as 15 primeiras, que diz “Estabelecimento”; os rodapés saem.",
        "Lê tudo como texto; uma coluna só passa a número se ≥ 90% dos valores o forem.",
        "Grava um Excel e um CSV por folha, para abrir em qualquer ferramenta.",
      ],
    },
    {
      x: MARGIN_X + CONTENT_W - columnW,
      heading: "DGEEC · PDF",
      detail: "7 relatórios de prosseguimento de estudos",
      steps: [
        "O pdfplumber extrai o texto de cada página.",
        "Uma expressão regular apanha a linha do IPT: nome, diplomados e quatro percentagens.",
        "O ano vem da ordem da Tabela 1; se as contagens não batem, a linha fica marcada “confirmar no PDF”.",
      ],
    },
  ];
  columns.forEach((column, columnIndex) => {
    addText(slide, column.heading, { x: column.x, y: CONTENT_TOP, w: columnW, h: 0.35, fontSize: 18, bold: true });
    addText(slide, column.detail, { x: column.x, y: CONTENT_TOP + 0.36, w: columnW, h: 0.3, fontSize: 13, color: MUTED });
    const boxY = CONTENT_TOP + 0.8;
    addCard(slide, column.x, boxY, columnW, 1.0, `source-sample-${columnIndex + 1}`);
    if (column.problem) {
      addText(slide, column.problem, { x: column.x + 0.25, y: boxY, w: columnW - 0.5, h: 1.0, valign: "middle", fontSize: 14, color: MUTED });
    } else {
      // One IPT row as the PDF text gives it, each value over what it means.
      const sampleCells = [
        ["I. P. de Tomar", "instituição", 1.8], ["99", "diplomados", 0.72], ["52%", "lic. no IPT", 0.72],
        ["6%", "lic. noutra", 0.72], ["0%", "outro nível", 0.72], ["42%", "não encontrado", 0.72],
      ];
      let cellX = column.x + 0.25;
      sampleCells.forEach(([value, meaning, width]) => {
        addText(slide, value, { x: cellX, y: boxY + 0.13, w: width, h: 0.38, fontSize: 14, color: GREEN, fontFace: CODE_FONT, bold: true });
        addText(slide, meaning, { x: cellX, y: boxY + 0.53, w: width - 0.05, h: 0.4, fontSize: 10, color: MUTED });
        cellX += width;
      });
    }
    column.steps.forEach((step, stepIndex) => {
      const y = boxY + 1.3 + stepIndex * 0.8;
      addNumeral(slide, String(stepIndex + 1), { x: column.x, y: y - 0.05, w: 0.45, h: 0.55, fontSize: 28 });
      addText(slide, step, { x: column.x + 0.55, y, w: columnW - 0.55, h: 0.75, fontSize: 14 });
    });
  });
}

// ---------------------------------------------------------------------------
// 4 · Barrier: inconsistent editions
// ---------------------------------------------------------------------------
{
  const slide = addContentSlide({
    section: "Obstáculos",
    eyebrow: "Obstáculo 2 · Inconsistências",
    title: "Doze edições escrevem os mesmos dados de formas diferentes",
    source: "Cada regra regista a folha e o n.º de linhas afetadas em data/processed/cleaning_log.csv. Valores ocultos: 238 linhas removidas / 209 sinalizadas.",
    notes:
      "Entre edições da InfoCursos mudam rótulos, nomes de colunas e de folhas, e a escala dos percentis. Cada edição repete os últimos anos, por isso o mesmo curso e ano aparece várias vezes: fica a edição mais recente, que tem o valor corrigido. " +
      "As amostras pequenas, até 5 alunos, passaram de removidas a sinalizadas: nenhum curso desaparece, mas nenhuma conclusão assenta nelas. " +
      "Há também perguntas sem resposta pública: as vagas e colocados de CTeSP não são publicados por nenhuma fonte agregada, por isso a pergunta sobre vagas foi trocada pela da procura. E os dados de prosseguimento por instituição param em 2020/21.",
  });
  const headerCell = (text) => ({ text, options: { bold: true, color: TEXT, fill: { color: THEME.colors.dk2 } } });
  const rule = { type: "solid", pt: 0.75, color: GRID_HEX };
  const none = { type: "none" };
  const bodyCell = (text, options = {}) => ({ text, options: { color: TEXT, border: [none, none, rule, none], ...options } });
  const changes = [
    // [what changed, example, cleaning rule, rows affected (data/processed/cleaning_log.csv)]
    ["Nome do grau", "“Licenciatura 1.º ciclo” nas edições antigas", "Passa a “Licenciatura”", "1 106"],
    ["Acentos", "“Publico”, “Politecnico”", "Acentos repostos", "5 158"],
    ["Colunas", "PercentagemAindaInscritosCurso, até 2021", "Junta-se ao nome novo", "276"],
    ["Folhas", "“Idades” passou a “Inscritos por Idade”", "Folhas juntas", "1 folha"],
    ["Ano no cabeçalho", "“2019/2020”, “PercentilMedio2021”", "Uma linha por curso × ano; vence a edição mais recente", "1 018"],
    ["Escalas", "Percentis 0–1, percentagens 0–100", "Tudo em 0–100; fora do intervalo fica vazio", "217"],
    ["Valores ocultos", "Cursos pequenos ou novos suprimidos na fonte", "Removidos; n ≤ 5 sinalizado, não removido", "238 / 209"],
  ];
  const rows = [
    [headerCell("O que muda"), headerCell("Exemplo"), headerCell("Regra de limpeza"), { text: "Linhas afetadas", options: { bold: true, color: TEXT, fill: { color: THEME.colors.dk2 }, align: "right" } }],
    ...changes.map(([what, example, fix, rowsAffected]) => [
      bodyCell(what, { bold: true }), bodyCell(example, { color: MUTED_HEX }), bodyCell(fix),
      bodyCell(rowsAffected, { bold: true, color: THEME.colors.accent1, align: "right" }),
    ]),
  ];
  slide.addTable(rows, {
    x: MARGIN_X, y: CONTENT_TOP, w: CONTENT_W, colW: [2.0, 4.2, 4.13, 1.8],
    fontSize: 12, fontFace: THEME.bodyFontFace, valign: "middle", margin: [0.06, 0.1, 0.06, 0.1], rowH: 0.5,
  });
}

// ---------------------------------------------------------------------------
// 5 · Result: dropout headline
// ---------------------------------------------------------------------------
{
  pres.addSection({ title: "Resultados" });
  const slide = addContentSlide({
    section: "Resultados",
    eyebrow: "Resultado 1 · Abandono",
    title: "Mais de um em cada três novos alunos de CTeSP sai no primeiro ano",
    source: "Fonte: InfoCursos, edição 2026, coortes 2023/24 e 2024/25 (n = 792). “Não encontrado” inclui quem foi trabalhar ou saiu do país.",
    notes:
      "Este é o principal problema. 36,9% dos novos alunos de CTeSP do IPT não estão no ensino superior um ano depois de entrar, contra 25,6% na média dos politécnicos públicos. " +
      "É o quarto valor mais alto em 20 instituições. O indicador subiu de 19,4% na edição 2019 para 41,3% em 2023 e está acima de 30% desde então. " +
      "Cuidado: não encontrado não é o mesmo que abandono. Pode ser emprego, saída do país ou regresso mais tarde.",
  });
  addText(slide, "36,9%", {
    x: MARGIN_X, y: CONTENT_TOP + 0.1, w: 6.2, h: 1.9, fontSize: 120, bold: true, color: GREEN, fontFace: THEME.headFontFace, valign: "middle",
  });
  addText(slide, "dos novos alunos de CTeSP do IPT não estão no ensino superior um ano depois de entrar.", {
    x: MARGIN_X, y: CONTENT_TOP + 2.15, w: 5.8, h: 1.0, fontSize: 20,
  });
  addText(slide, "Na média dos politécnicos públicos são 25,6%: o IPT é o 4.º mais alto em 20, atrás de Guarda, Açores e Bragança.", {
    x: MARGIN_X, y: CONTENT_TOP + 3.3, w: 5.8, h: 0.8, fontSize: 14, color: MUTED,
  });
  const chartX = 7.0;
  slide.addChart(
    pres.charts.LINE,
    [{ name: "CTeSP do IPT", labels: EDITIONS, values: CTESP_DROPOUT_BY_EDITION }],
    {
      ...baseChartOptions(),
      x: chartX, y: CONTENT_TOP - 0.05, w: CONTENT_W + MARGIN_X - chartX, h: 4.0,
      chartColors: [IPT_MARK_HEX], lineSize: 2, lineDataSymbol: "circle", lineDataSymbolSize: 7,
      title: "Não encontrados 1 ano após entrar, por edição (%)",
      showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 50, valAxisMajorUnit: 10,
      altText: "Abandono no CTeSP do IPT por edição da InfoCursos: 19,4% em 2019, pico de 41,3% em 2023, 36,9% em 2026.",
    },
  );
  addText(slide, "2019: 19,4% · pico em 2023: 41,3% · 2026: 36,9%", {
    x: chartX + 0.1, y: CONTENT_TOP + 4.05, w: 5.5, h: 0.35, fontSize: 12, color: MUTED,
  });
}

// ---------------------------------------------------------------------------
// 6 · Result: dropout and completion against peers
// ---------------------------------------------------------------------------
{
  const slide = addContentSlide({
    section: "Resultados",
    eyebrow: "Resultado 2 · CTeSP vs. licenciatura",
    title: "Os alunos de CTeSP do IPT saem mais e concluem menos do que nos outros politécnicos",
    source: "Fonte: InfoCursos, edição 2026. Politécnicos = média ponderada dos 20 públicos. Conclusão: entradas de 2018/19 e 2019/20; tempo esperado = 2 anos no CTeSP, 3 na licenciatura.",
    notes:
      "À esquerda, a percentagem de novos alunos não encontrados um ano depois: o CTeSP do IPT tem 36,9% contra 25,6% nos politécnicos; na licenciatura 21,1% contra 11,6%. " +
      "À direita, quem conclui no tempo esperado: só 30,1% dos alunos de CTeSP do IPT terminam em dois anos, contra 45,8%. O IPT é o 19.º em 20. Mesmo com três anos extra, menos de 40% terminam (38,1% contra 54,2%). " +
      "Na licenciatura o IPT também está abaixo: 39,4% contra 50,3%. Estes dados de conclusão são de coortes que apanharam a pandemia.",
  });
  const charts = [
    { title: "Não encontrados no ensino superior 1 ano após entrar (%)", data: NOT_FOUND_AFTER_ONE_YEAR, alt: "IPT vs politécnicos públicos, não encontrados 1 ano após entrar: CTeSP 36,9% vs 25,6%; licenciatura 21,1% vs 11,6%." },
    { title: "Concluem no tempo esperado (%)", data: COMPLETED_ON_TIME, alt: "IPT vs politécnicos públicos, conclusão no tempo esperado: CTeSP 30,1% vs 45,8%; licenciatura 39,4% vs 50,3%." },
  ];
  const chartW = 5.95;
  [["IPT", IPT_MARK_HEX], ["Politécnicos públicos", PEERS_MARK_HEX]].forEach(([name, colour], index) => {
    const x = MARGIN_X + index * 1.0;
    slide.addShape(pres.shapes.RECTANGLE, {
      x, y: CONTENT_TOP + 0.07, w: 0.18, h: 0.18, fill: { color: colour }, line: { type: "none" }, objectName: `legend-${index + 1}`,
    });
    addText(slide, name, { x: x + 0.26, y: CONTENT_TOP, w: index === 0 ? 0.6 : 2.4, h: 0.32, fontSize: 13 });
  });
  charts.forEach((chart, index) => {
    slide.addChart(
      pres.charts.BAR,
      [
        { name: "IPT", labels: DEGREES, values: chart.data.ipt },
        { name: "Politécnicos públicos", labels: DEGREES, values: chart.data.peers },
      ],
      {
        ...baseChartOptions(),
        x: MARGIN_X + index * (CONTENT_W - chartW), y: CONTENT_TOP + 0.4, w: chartW, h: 4.2,
        barDir: "col", barGrouping: "clustered", barGapWidthPct: 70,
        chartColors: [IPT_MARK_HEX, PEERS_MARK_HEX],
        title: chart.title,
        showLegend: false,
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
        valAxisMinVal: 0, valAxisMaxVal: 60, valAxisMajorUnit: 20,
        altText: chart.alt,
      },
    );
  });
}

// ---------------------------------------------------------------------------
// 7 · Result: course, not school
// ---------------------------------------------------------------------------
{
  const slide = addContentSlide({
    section: "Resultados",
    eyebrow: "Resultado 3 · Onde se concentra o abandono",
    title: "O abandono depende do curso, não da escola",
    source: "Fonte: InfoCursos, edição 2026: % de novos alunos não encontrados 1 ano depois. Entre parênteses, novos alunos das duas coortes; * menos de 30, ler com cautela.",
    notes:
      "Cada barra é um curso CTeSP do IPT, com a cor da sua escola. As cores misturam-se de cima a baixo: as três escolas têm cursos com pouco e com muito abandono. " +
      "As médias das escolas estão próximas (ESGT 39,7%, ESTA 38,0%, ESTT 33,1%) e a ordem muda de edição para edição: em 2025 a ESTA era a mais baixa, com 26,0%. " +
      "Entre cursos, a diferença vai de 5% a 66,7%, e 7 dos 18 cursos estão acima de 48%. O abandono acompanha a percentagem de estrangeiros (correlação de Spearman +0,77), a de alunos com 25 ou mais anos (+0,40), e é menor nos cursos maiores (−0,37). São associações entre 18 cursos, não provam causa. " +
      "Valores por curso: " + DROPOUT_BY_COURSE.slice().reverse().map(([name, , students, value]) => `${name} ${String(value).replace(".", ",")}% (n = ${students})`).join("; ") + ".",
  });
  slide.addChart(
    pres.charts.BAR,
    [{
      name: "Não encontrados 1 ano após entrar (%)",
      labels: DROPOUT_BY_COURSE.map(([name, , students]) => `${name} (${students})${students < SMALL_COURSE_STUDENTS ? " *" : ""}`),
      values: DROPOUT_BY_COURSE.map(([, , , value]) => value),
    }],
    {
      ...baseChartOptions(),
      x: MARGIN_X - 0.1, y: CONTENT_TOP - 0.15, w: 8.2, h: 4.75,
      barDir: "bar", barGapWidthPct: 45,
      chartColors: DROPOUT_BY_COURSE.map(([, school]) => SCHOOL_COLOURS[school]),
      showTitle: false, showLegend: false,
      catAxisLabelFontSize: 10, catAxisLabelColor: TEXT_HEX,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", dataLabelFontSize: 10,
      valAxisHidden: true, valGridLine: { style: "none" }, valAxisMinVal: 0, valAxisMaxVal: 75,
      altText: "Abandono por curso CTeSP do IPT, de 5% (Contabilidade e Fiscalidade) a 66,7% (Energias Renováveis), com cursos das três escolas espalhados por toda a escala.",
    },
  );

  // The legend doubles as the school averages, so colour is never the only key.
  const panelX = 8.95;
  const panelW = CONTENT_W + MARGIN_X - panelX;
  addText(slide, "Média por escola", { x: panelX, y: CONTENT_TOP, w: panelW, h: 0.35, fontSize: 16, bold: true });
  DROPOUT_BY_SCHOOL.forEach(([school, description, value], index) => {
    const y = CONTENT_TOP + 0.48 + index * 0.42;
    slide.addShape(pres.shapes.RECTANGLE, {
      x: panelX, y: y + 0.07, w: 0.18, h: 0.18, fill: { color: SCHOOL_COLOURS[school] }, line: { type: "none" }, objectName: `legend-${school}`,
    });
    addText(slide, [
      { text: `${school} `, options: { bold: true } },
      { text: description, options: { color: MUTED } },
    ], { x: panelX + 0.3, y, w: 2.6, h: 0.32, fontSize: 14 });
    addText(slide, value, { x: panelX + 2.9, y, w: panelW - 2.9, h: 0.32, fontSize: 14, bold: true, align: "right" });
  });
  addText(slide, "A ordem das escolas muda de edição para edição (em 2025 a ESTA era a mais baixa, com 26,0%).", {
    x: panelX, y: CONTENT_TOP + 1.8, w: panelW, h: 0.65, fontSize: 13, color: MUTED,
  });
  addText(slide, "Entre cursos, o abandono acompanha", { x: panelX, y: CONTENT_TOP + 2.6, w: panelW, h: 0.35, fontSize: 16, bold: true });
  const correlations = [
    ["% de estrangeiros", "+0,77"],
    ["% com 25 ou mais anos", "+0,40"],
    ["dimensão do curso", "−0,37"],
  ];
  correlations.forEach(([factor, rho], index) => {
    const y = CONTENT_TOP + 3.05 + index * 0.4;
    addText(slide, factor, { x: panelX, y, w: 2.9, h: 0.32, fontSize: 14 });
    addText(slide, `ρ = ${rho}`, { x: panelX + 2.9, y, w: panelW - 2.9, h: 0.32, fontSize: 14, bold: true, color: GREEN, align: "right" });
  });
  addText(slide, "Spearman, 18 cursos: associação, não causa.", {
    x: panelX, y: CONTENT_TOP + 4.3, w: panelW, h: 0.35, fontSize: 12, color: MUTED, italic: true,
  });
}

// ---------------------------------------------------------------------------
// 8 · Result: progression to a licenciatura
// ---------------------------------------------------------------------------
{
  const slide = addContentSlide({
    section: "Resultados",
    eyebrow: "Resultado 4 · Depois do diploma",
    title: "Metade dos diplomados CTeSP segue para licenciatura, quase sempre no IPT",
    source: "Fonte: DGEEC, relatório 2020/21: diplomados CTeSP do IPT, situação no ano letivo seguinte. Dados por instituição só até 2020/21.",
    notes:
      "Entre 2016/17 e 2020/21, metade a 60% dos diplomados CTeSP do IPT seguiram para licenciatura no ano seguinte, perto do valor nacional. " +
      "A grande maioria fica no IPT: em 2020/21, 47 dos 52 pontos percentuais. A ida para outra instituição nunca passou de 6%, por isso o IPT não perde diplomados CTeSP para outras escolas. " +
      "Os 40 a 51% não encontrados podem estar a trabalhar. Valores por ano (lic. IPT / lic. outra / outro nível / não encontrado): " +
      GRADUATION_YEARS.map((year, index) => `${year}: ${SITUATION_AFTER_DIPLOMA.map((series) => series.values[index]).join(" / ")}`).join("; ") + ". " +
      "Também a favor: os inscritos em CTeSP passaram de 251 em 2015/16 para 636 em 2024/25 (+153%), embora 14% abaixo do pico de 738 em 2023/24. E a nota final média dos diplomados CTeSP, 14,75, é igual à dos politécnicos públicos.",
  });
  slide.addChart(
    pres.charts.BAR,
    SITUATION_AFTER_DIPLOMA.map((series) => ({ name: series.name, labels: GRADUATION_YEARS, values: series.values })),
    {
      ...baseChartOptions(),
      x: MARGIN_X - 0.1, y: CONTENT_TOP - 0.1, w: 8.0, h: 4.7,
      barDir: "col", barGrouping: "stacked", barGapWidthPct: 60,
      chartColors: SITUATION_AFTER_DIPLOMA.map((series) => series.colour),
      title: "Situação no ano seguinte ao diploma (% dos diplomados)",
      showLegend: true, legendPos: "t",
      // Labels only on segments of 10 points or more: the thin ones would not fit a number.
      showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: '[<10]"";0', dataLabelColor: BACKGROUND_HEX,
      valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25,
      altText: "Diplomados CTeSP do IPT, 2016/17 a 2020/21: 46 a 58% seguem para licenciatura no IPT, 2 a 6% para licenciatura noutra instituição, 40 a 51% não encontrados.",
    },
  );
  const panelX = 8.95;
  const panelW = CONTENT_W + MARGIN_X - panelX;
  const highlights = [
    ["46–58%", "seguem para licenciatura no próprio IPT"],
    ["≤ 6%", "vão para outra instituição: o IPT não perde diplomados para outras escolas"],
    ["40–51%", "não encontrados: podem estar a trabalhar"],
  ];
  highlights.forEach(([value, label], index) => {
    const y = CONTENT_TOP + index * 1.2;
    addNumeral(slide, value, { x: panelX, y, w: panelW, h: 0.5, fontSize: 28 });
    addText(slide, label, { x: panelX, y: y + 0.5, w: panelW, h: 0.6, fontSize: 14, color: MUTED });
  });
}

// ---------------------------------------------------------------------------
// 9 · Recommendations
// ---------------------------------------------------------------------------
{
  pres.addSection({ title: "Recomendações" });
  const slide = addContentSlide({
    section: "Recomendações",
    eyebrow: "O que fazer",
    title: "O IPT deve começar pelo 1.º ano e pelos cursos com mais abandono",
    source: "Fonte: conclusões do relatório (secção 7), a partir dos resultados anteriores",
    notes:
      "Primeiro, acompanhar os alunos no primeiro ano, porque é aí que se perde mais de um terço. Segundo, priorizar cursos e não escolas: os sete cursos acima de 48% devem ser os primeiros a rever, embora alguns tenham menos de 30 alunos. " +
      "Terceiro, perceber com os serviços académicos porque saem os alunos estrangeiros e mais velhos: se saem do país, mudam de vida ou precisam de apoio em língua, horários ou trabalho. " +
      "Quarto, ver onde os alunos ficam presos, como o estágio ou as unidades curriculares com mais reprovações. Quinto, o CTeSP já alimenta as licenciaturas do IPT: reduzir o abandono e aumentar a conclusão também capta alunos para as licenciaturas. " +
      "Para reproduzir: uv sync e uv run pipeline na raiz do projeto; o dashboard corre com uv run streamlit run src/dashboard/app.py.",
  });
  const actions = [
    ["Acompanhar os alunos no 1.º ano", "36,9% não estão no ensino superior um ano depois, 11,3 pontos acima dos pares.", "“Não encontrado” não é sempre abandono."],
    ["Rever cursos, não escolas", "Começar pelos 7 cursos acima de 48%, como Energias Renováveis e Análises Laboratoriais.", "Alguns têm menos de 30 alunos."],
    ["Apoiar alunos estrangeiros e mais velhos", "Cursos com mais estrangeiros perdem mais alunos (ρ = +0,77): perceber se é língua, horários ou trabalho.", "Associação entre cursos, não causa."],
    ["Descobrir onde os alunos ficam presos", "Só 30,1% concluem em 2 anos (pares: 45,8%): ver estágios e UCs com mais reprovações.", "Coortes de 2018 a 2020."],
    ["Tratar o CTeSP como entrada nas licenciaturas", "Menos abandono no CTeSP significa mais alunos nas licenciaturas do IPT.", "Dados só até 2020/21."],
  ];
  const rowH = 0.88;
  const caveatX = 9.4;
  addText(slide, "Incerteza", { x: caveatX, y: CONTENT_TOP - 0.42, w: 3.3, h: 0.3, fontSize: 12, bold: true, color: MUTED });
  actions.forEach(([action, evidence, caveat], index) => {
    const y = CONTENT_TOP - 0.05 + index * rowH;
    if (index > 0) {
      slide.addShape(pres.shapes.LINE, {
        x: MARGIN_X, y: y - 0.06, w: CONTENT_W, h: 0, line: { color: GRID_HEX, width: 0.75 }, objectName: `action-rule-${index + 1}`,
      });
    }
    addNumeral(slide, String(index + 1), { x: MARGIN_X, y: y - 0.02, w: 0.5, h: 0.6, fontSize: 30 });
    addText(slide, action, { x: MARGIN_X + 0.65, y, w: caveatX - MARGIN_X - 0.95, h: 0.34, fontSize: 17, bold: true });
    addText(slide, evidence, { x: MARGIN_X + 0.65, y: y + 0.36, w: caveatX - MARGIN_X - 0.95, h: 0.42, fontSize: 13, color: MUTED });
    addText(slide, caveat, { x: caveatX, y, w: CONTENT_W + MARGIN_X - caveatX, h: 0.75, fontSize: 13, italic: true, color: MUTED, valign: "middle" });
  });
}

// ---------------------------------------------------------------------------
async function build() {
  await pres.writeFile({ fileName: OUTPUT_FILE });
  await applyTheme(OUTPUT_FILE, THEME);
  console.log(`Wrote ${OUTPUT_FILE}`);
}

build().catch((error) => {
  console.error(error);
  process.exit(1);
});
