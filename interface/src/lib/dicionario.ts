/**
 * O dicionário na tela é uma árvore de campos; no servidor é um JSON Schema.
 * Ida e volta não podem perder nada: ver dicionario.test.ts.
 */
import type { Esquema } from "@/lib/api";

export type Tipo = "texto" | "numero" | "inteiro" | "sim_nao" | "categoria" | "lista_texto" | "multipla" | "bloco" | "lista";

export type Campo = {
  uid: string; nome: string; titulo: string; tipo: Tipo; instrucao: string; categorias: string[]; origem: boolean; filhos: Campo[];
  /** O que veio no esquema e a tela não edita, guardado para devolver igual. */
  extra?: Record<string, unknown>;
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
const opcoes = (e?: (string | null)[]) => (e ?? []).filter((x): x is string => !!x).map(String);

export function paraCampos(e: Esquema): Campo[] {
  const props = e.properties ?? {};
  return Object.entries(props).filter(([n]) => !n.endsWith(SUFIXO)).map(([nome, c]) => {
    const { type: _t, title, description, enum: categorias, items, properties: _p, ...extra } = c;
    const base: Campo = {
      ...novoCampo(), nome, titulo: (title as string) ?? "", instrucao: description ?? "", origem: nome + SUFIXO in props,
      ...(Object.keys(extra).length ? { extra } : {}),
    };
    const t = tipoDe(c);
    if (categorias) return { ...base, tipo: "categoria", categorias: opcoes(categorias) };
    if (t === "object") return { ...base, tipo: "bloco", filhos: paraCampos(c) };
    if (t === "array") {
      if (items && tipoDe(items) === "object") return { ...base, tipo: "lista", filhos: paraCampos(items) };
      if (items?.enum) return { ...base, tipo: "multipla", categorias: opcoes(items.enum) };
      return { ...base, tipo: "lista_texto" };
    }
    const simples: Record<string, Tipo> = { number: "numero", integer: "inteiro", boolean: "sim_nao" };
    return { ...base, tipo: simples[t] ?? "texto" };
  });
}

const explicacao = (nome: string): Esquema => ({
  type: "object", description: `De onde saiu o valor de ${nome}.`,
  properties: {
    pagina: { type: "integer", description: "Número do marcador [página N]." },
    trecho: { type: "string", description: "Frase copiada literalmente do documento." },
  },
});

export function paraEsquema(campos: Campo[]): Esquema {
  const properties: Record<string, Esquema> = {};
  for (const c of campos) {
    const base = { ...c.extra, ...(c.titulo.trim() ? { title: c.titulo.trim() } : {}), ...(c.instrucao.trim() ? { description: c.instrucao.trim() } : {}) };
    const categorias = c.categorias.map((x) => x.trim()).filter(Boolean);
    const { type, ...resto }: Esquema = {
      texto: { type: "string" }, numero: { type: "number" }, inteiro: { type: "integer" }, sim_nao: { type: "boolean" },
      categoria: { type: "string", enum: categorias },
      lista_texto: { type: "array", items: { type: "string" } },
      multipla: { type: "array", items: { type: "string", enum: categorias } },
      bloco: paraEsquema(c.filhos),
      lista: { type: "array", items: { ...paraEsquema(c.filhos), ...(c.titulo.trim() ? { title: c.titulo.trim() } : {}) } },
    }[c.tipo];
    properties[c.nome] = { type, ...base, ...resto };
    if (c.origem && c.tipo !== "bloco" && c.tipo !== "lista") properties[c.nome + SUFIXO] = explicacao(c.nome);
  }
  return { type: "object", properties };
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
