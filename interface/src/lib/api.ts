/** Conversa com o servidor local. Todo erro vira uma frase em português. */

export class ErroDaApi extends Error {
  constructor(mensagem: string, readonly codigo: number) {
    super(mensagem);
  }
}

/** O servidor caiu ou está reiniciando. A moldura avisa e reconecta; a tela fica onde está. */
let fora = false;
const ouvintes = new Set<() => void>();
export const servidor = {
  fora: () => fora,
  assinar: (f: () => void) => { ouvintes.add(f); return () => { ouvintes.delete(f); }; },
};
function estaFora(v: boolean) { if (v !== fora) { fora = v; ouvintes.forEach((f) => f()); } }

/** O erro que justifica trocar a tela por uma mensagem: queda breve, com dados já na tela, não justifica. */
export function impede(q: { data: unknown; error: Error | null }) {
  const passageiro = q.error instanceof ErroDaApi && [0, 502, 503].includes(q.error.codigo);
  return q.error && !(q.data !== undefined && passageiro) ? q.error : null;
}

export async function api<T>(rota: string, opcoes: { metodo?: string; corpo?: unknown; form?: FormData } = {}): Promise<T> {
  const { metodo = opcoes.corpo !== undefined || opcoes.form ? "POST" : "GET", corpo, form } = opcoes;
  let r: Response;
  try {
    r = await fetch(`/api${rota}`, {
      method: metodo,
      headers: corpo !== undefined ? { "content-type": "application/json" } : undefined,
      body: form ?? (corpo !== undefined ? JSON.stringify(corpo) : undefined),
    });
    estaFora(false);
  } catch {
    estaFora(true);
    throw new ErroDaApi("O Verum não está respondendo. Confira se ele está ligado.", 0);
  }
  if (!r.ok) {
    const dados = await r.json().catch(() => null);
    throw new ErroDaApi(dados?.detail ?? `Algo deu errado (erro ${r.status}).`, r.status);
  }
  if (r.status === 204) return undefined as T;
  const tipo = r.headers.get("content-type") ?? "";
  return (tipo.includes("json") ? r.json() : r.text()) as Promise<T>;
}

export type Situacao = "lendo" | "aguardando" | "na_fila" | "extraindo" | "extraido" | "em_revisao" | "revisado" | "erro";
export type Resultado = "correto" | "parcial" | "incorreto";

export type Tema = {
  id: number; nome: string; descricao: string; documentos: number;
  dicionario_ativo: { id: number; numero: number; variaveis: number } | null;
};
export type Versao = {
  id: number; numero: number; nota: string; ativo: boolean; criado_em: string; variaveis: number; extracoes: number;
  esquema?: Esquema;
};
export type Esquema = {
  type?: string | string[]; description?: string; enum?: (string | null)[]; items?: Esquema;
  properties?: Record<string, Esquema>; [outro: string]: unknown;
};
export type Documento = {
  id: string; tema_id: number; nome: string; tamanho: number; paginas: number; origem_texto: string; caracteres: number;
  situacao_texto: string; criado_em: string; situacao: Situacao; erro: string; tarefa_id: number | null;
  extracao: {
    id: number; modelo: string; variaveis: number; avaliadas: number; custo_usd: number | null; criado_em: string; cortado: boolean;
  } | null;
};
export type ListaDeDocumentos = { total: number; contagem: Partial<Record<Situacao, number>>; itens: Documento[] };
export type Lote = {
  id: number; provedor: string; modelo: string; versao_dicionario: number; criado_em: string; interrompido: string;
  aguardando: string; total: number; pendente: number; rodando: number; feita: number; erro: number; cancelada: number; terminado: boolean;
};
export type Estimativa = {
  documentos: number; originais: number; provedor: string; modelo: string; versao_dicionario: number; tokens: number; custo_usd: number | null;
  base: "medido" | "estimado"; leituras_por_documento: number; gasto_do_mes_usd: number; teto_mensal_usd: number;
  passa_do_teto: boolean; sai_da_maquina: boolean; pronto: boolean;
};
export type Variavel = {
  caminho: string; chave: string; grupo: string; grupo_titulo: string; variavel: string; titulo: string; tipo: string; opcoes: string[]; instrucao: string; valor: unknown;
  explicacao: { pagina: number | null; trecho: string; conferido?: boolean; sem_texto?: boolean; conferencia?: string; pagina_encontrada?: number } | null;
  avaliacao: { resultado: Resultado; tem_correcao: boolean; valor_corrigido: unknown; nota: string; derivada: boolean } | null;
};
export type Revisao = {
  documento: { id: string; nome: string; paginas: number; tema_id: number };
  extracao: {
    id: number; ultima: boolean; provedor: string; modelo: string; enviado: "texto" | "original"; versao_dicionario: number; avisos: string[];
    custo_usd: number | null; tokens_entrada: number; tokens_saida: number; segundos: number; criado_em: string;
    caracteres_usados: number; caracteres_totais: number;
  };
  variaveis: Variavel[];
};
export type Modelo = {
  id: string; nome: string; janela: number; dica: string; entrada_usd: number | null; saida_usd: number | null;
};
export type Preco = { entrada_usd: number | null; saida_usd: number | null; janela: number; fonte: string; conferido_em: string };
export type Provedor = {
  id: string; nome: string; disponivel: boolean; fonte_dos_precos: string; modelos: Modelo[];
  chave: { configurada: boolean; origem: "" | "ambiente" | "arquivo"; final: string; url: string; variavel: string } | null;
};
export type Preferencias = {
  provedor: string; modelo: string; esforco: string; envio: "texto" | "digitalizados" | "original"; paralelismo: number; teto_mensal_usd: number;
  precos: Record<string, { entrada: number; saida: number }>; janelas: Record<string, number>;
};
export type Configuracoes = {
  versao: string; preferencias: Preferencias; gasto_do_mes_usd: number; temas: number; aviso: string;
  sumiria_com_o_conteiner: boolean; provedores: Provedor[]; precos_conferidos_em: string;
};
export type Painel = {
  documentos: number; paginas: number; situacoes: Partial<Record<Situacao, number>>; custo_usd: number; gasto_do_mes_usd: number;
  variaveis: { chave: string; titulo: string; total: number; preenchidas: number; correto: number; parcial: number; incorreto: number }[];
  mapa: { documento_id: string; nome: string; celulas: Record<string, string> }[];
  comparacao: { dicionario_id: number; versao: number; modelo: string; enviado: "texto" | "original"; documentos: number; avaliadas: number; corretas: number }[];
};
export type Regra = { id: number; nome: string; descricao: string; codigo: string; ativa: boolean };
export type Achado = { documento: string; nome: string; motivo: string };
export type Inconsistencias = { documentos: number; total: number; regras: (Regra & { achados: Achado[]; erro: string })[] };
export type Armazenamento = {
  pasta: string; no_docker: boolean; banco: number; documentos: number; copias: number; lixeira: number;
  disco_livre: number; disco_total: number; copias_automaticas: { nome: string; motivo: string; tamanho: number; criada_em: string }[];
};
export type Diagnostico = { estado: string; itens: { nome: string; estado: "ok" | "aviso" | "erro"; detalhe: string }[] };
