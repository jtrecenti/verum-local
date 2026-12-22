/**
 * O dicionário na tela é uma árvore de campos; no servidor é um JSON Schema.
 * Ida e volta não podem perder nada: ver dicionario.test.ts.
 */
import type { Esquema } from "@/lib/api";

export type Tipo = "texto" | "numero" | "inteiro" | "sim_nao" | "categoria" | "lista_texto" | "multipla" | "bloco" | "lista";

export type Campo = {
  uid: string; nome: string; titulo: string; tipo: Tipo; instrucao: string; categorias: string[]; origem: boolean; filhos: Campo[];
  /** O pedaço do esquema de onde veio. A tela não mostra tudo que ele pode ter; o que não foi editado volta igual. */
  original?: { nome: string; esquema: Esquema; explicacao?: Esquema };
};

export const TIPOS: { id: Tipo; nome: string; dica: string }[] = [
  { id: "texto", nome: "Texto", dica: "Nomes, datas, frases curtas" },
  { id: "categoria", nome: "Categoria", dica: "Uma opção de uma lista fechada" },
  { id: "multipla", nome: "Várias categorias", dica: "Uma ou mais opções de uma lista fechada" },
  { id: "inteiro", nome: "Número inteiro", dica: "Idade, quantidade" },
  { id: "numero", nome: "Número com decimais", dica: "Valores em reais" },
  { id: "sim_nao", nome: "Sim ou não", dica: "" },
  { id: "lista_texto", nome: "Lista de textos", dica: "Vários valores soltos" },
];

export const SUFIXO = "__explicacao";
let contador = 0;
export const novoUid = () => `c${++contador}`;

export const novoCampo = (tipo: Tipo = "texto"): Campo => ({
  uid: novoUid(), nome: "", titulo: "", tipo, instrucao: "", categorias: [], origem: false, filhos: [],
});

const tipoDe = (e: Esquema) => (Array.isArray(e.type) ? e.type.find((t) => t !== "null") : e.type) ?? "string";
const opcoes = (e?: (string | null)[]) => (e ?? []).filter((x) => x !== null && x !== "").map(String);

function ler(c: Esquema): Pick<Campo, "tipo" | "categorias" | "filhos"> {
  const nada = { categorias: [], filhos: [] };
  const t = tipoDe(c);
  if (c.enum) return { ...nada, tipo: "categoria", categorias: opcoes(c.enum) };
  if (t === "object") return { ...nada, tipo: "bloco", filhos: paraCampos(c) };
  if (t === "array") {
    const { items } = c;
    if (items && tipoDe(items) === "object") return { ...nada, tipo: "lista", filhos: paraCampos(items) };
    if (items?.enum) return { ...nada, tipo: "multipla", categorias: opcoes(items.enum) };
    return { ...nada, tipo: "lista_texto" };
  }
  const simples: Record<string, Tipo> = { number: "numero", integer: "inteiro", boolean: "sim_nao" };
  return { ...nada, tipo: simples[t] ?? "texto" };
}

export function paraCampos(e: Esquema): Campo[] {
  const props = e.properties ?? {};
  return Object.entries(props).filter(([n]) => !n.endsWith(SUFIXO)).map(([nome, c]) => ({
    ...novoCampo(), nome, titulo: (c.title as string) ?? "", instrucao: c.description ?? "", origem: nome + SUFIXO in props,
    original: { nome, esquema: c, explicacao: props[nome + SUFIXO] }, ...ler(c),
  }));
}

const explicacao = (nome: string): Esquema => ({
  type: "object", description: `De onde saiu o valor de ${nome}.`,
  properties: {
    pagina: { type: "integer", description: "Número do marcador [página N]." },
    trecho: { type: "string", description: "Frase copiada literalmente do documento." },
  },
});

/** As categorias da tela são texto; se vieram como número ou com null no esquema, voltam assim. */
function comCategorias(campo: Campo, antes: Esquema = {}): Esquema {
  const daTela = campo.categorias.map((x) => x.trim()).filter(Boolean);
  if (antes.enum && JSON.stringify(opcoes(antes.enum)) === JSON.stringify(daTela)) return antes;
  const antigas = (antes.enum ?? []) as unknown[];
  const novas = daTela.map((x) => antigas.find((v) => v !== null && String(v) === x) ?? x);
  const deTexto = novas.some((v) => typeof v === "string");
  const nulos = antigas.filter((v) => v === null || v === "");
  return { ...antes, type: deTexto ? "string" : (antes.type ?? "string"), enum: [...(deTexto ? daTela : novas), ...nulos] as string[] };
}

function umCampo(c: Campo): Esquema {
  const o = c.original?.esquema;
  const mesmoTipo = !!o && ler(o).tipo === c.tipo;
  const { type: _t, enum: _e, items: _i, properties: _p, required: _r, ...soltos } = o ?? {};
  const base: Esquema = mesmoTipo ? { ...o } : soltos;
  const titulo = c.titulo.trim();
  const mudouTitulo = c.titulo !== ((o?.title as string) ?? "");
  if (mudouTitulo) { if (titulo) base.title = titulo; else delete base.title; }
  if (c.instrucao !== (o?.description ?? "")) { if (c.instrucao.trim()) base.description = c.instrucao.trim(); else delete base.description; }
  const itens = mesmoTipo ? o.items : undefined;
  switch (c.tipo) {
    case "categoria": return comCategorias(c, base);
    case "multipla": return { ...base, type: base.type ?? "array", items: comCategorias(c, itens) };
    case "bloco": return paraEsquema(c.filhos, base);
    case "lista": {
      const { title, ...resto } = itens ?? {};
      return { ...base, type: base.type ?? "array", items: paraEsquema(c.filhos, mudouTitulo ? { ...resto, ...(titulo ? { title: titulo } : {}) } : { ...resto, ...(title !== undefined ? { title } : {}) }) };
    }
    case "lista_texto": return mesmoTipo ? base : { ...base, type: "array", items: { type: "string" } };
    default: return mesmoTipo ? base : { ...base, type: { texto: "string", numero: "number", inteiro: "integer", sim_nao: "boolean" }[c.tipo] };
  }
}

/** `raiz` é o objeto de onde os campos saíram: título, descrição e o que mais houver nele se mantêm. */
export function paraEsquema(campos: Campo[], raiz: Esquema = {}): Esquema {
  const properties: Record<string, Esquema> = {};
  for (const c of campos) {
    properties[c.nome] = umCampo(c);
    const { nome, explicacao: antes } = c.original ?? {};
    // a tela só oferece a origem nas variáveis, mas não apaga a de um bloco vindo de fora
    if (c.origem && (antes || (c.tipo !== "bloco" && c.tipo !== "lista"))) {
      // o texto padrão cita o nome da variável; o escrito por alguém fica como está
      const padrao = antes?.description === explicacao(nome ?? "").description;
      properties[c.nome + SUFIXO] = antes ? (padrao ? { ...antes, description: explicacao(c.nome).description } : antes) : explicacao(c.nome);
    }
  }
  const { required, ...resto } = raiz;
  // variável renomeada ou excluída sai da lista de obrigatórias, que apontaria para o nada
  return { ...resto, type: raiz.type ?? "object", properties, ...(Array.isArray(required) ? { required: required.filter((n) => n in properties) } : {}) };
}

/** Transforma o que a pessoa digita em nome válido: "Data do Fato" vira `data_do_fato`. */
export function nomeValido(s: string) {
  return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^[^a-z]+/, "");
}

export function problemas(campos: Campo[], onde = ""): Map<string, string> {
  const saida = new Map<string, string>();
  const vistos = new Map<string, number>();
  for (const c of campos) vistos.set(c.nome, (vistos.get(c.nome) ?? 0) + 1);
  for (const c of campos) {
    if (!c.nome) saida.set(c.uid, "Dê um nome.");
    else if (vistos.get(c.nome)! > 1) saida.set(c.uid, "Nome repetido.");
    else if (c.nome.endsWith(SUFIXO)) saida.set(c.uid, "Este final de nome é reservado.");
    else if ((c.tipo === "categoria" || c.tipo === "multipla") && !c.categorias.some((x) => x.trim())) saida.set(c.uid, "Inclua ao menos uma categoria.");
    else if ((c.tipo === "bloco" || c.tipo === "lista") && !c.filhos.length) saida.set(c.uid, "Inclua ao menos uma variável.");
    for (const [k, v] of problemas(c.filhos, `${onde}${c.nome}.`)) saida.set(k, v);
  }
  return saida;
}

export const contar = (campos: Campo[]): number =>
  campos.reduce((n, c) => n + (c.tipo === "bloco" || c.tipo === "lista" ? contar(c.filhos) : 1), 0);

export function trocar(campos: Campo[], uid: string, fazer: (c: Campo) => Campo | null): Campo[] {
  return campos.flatMap((c) => {
    if (c.uid === uid) { const novo = fazer(c); return novo ? [novo] : []; }
    return [c.filhos.length ? { ...c, filhos: trocar(c.filhos, uid, fazer) } : c];
  });
}

export function mover(campos: Campo[], uid: string, passo: -1 | 1): Campo[] {
  const i = campos.findIndex((c) => c.uid === uid);
  if (i < 0) return campos.map((c) => (c.filhos.length ? { ...c, filhos: mover(c.filhos, uid, passo) } : c));
  const j = i + passo;
  if (j < 0 || j >= campos.length) return campos;
  const novos = [...campos];
  [novos[i], novos[j]] = [novos[j]!, novos[i]!];
  return novos;
}
