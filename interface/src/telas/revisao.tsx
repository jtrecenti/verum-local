import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Check, ChevronLeft, ChevronRight, HelpCircle, Minus, Quote, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { api, impede, type Resultado, type Revisao as Dados, type Situacao, type Variavel } from "@/lib/api";
import { anotarFalha, type Falha, limparFalha, useFalhas } from "@/lib/falhas";
import { dataHora, numero, rotulo, rotuloDoGrupo, usd, valorEmTexto } from "@/lib/formato";
import { Aviso, Barra, Botao, Cabecalho, Carregando, Dialogo, Erro, Vazio } from "@/partes/basicos";
import { PaginaDoPdf } from "@/partes/pagina-do-pdf";

const useDocumentos = (tema?: string) => useQuery({
  queryKey: ["documentos", tema, "extraidos"],
  queryFn: () => api<{ id: string; situacao: Situacao }[]>(`/temas/${tema}/revisao`),
});

/** O menu Revisão leva ao primeiro documento que ainda falta. */
export function EscolherRevisao() {
  const { tema } = useParams();
  const docs = useDocumentos(tema);
  const { data } = docs;
  if (impede(docs)) return <Erro erro={docs.error} />;
  // espera a lista nova: a guardada pode apontar para um documento que já saiu
  if (!data || docs.isFetching) return <Carregando />;
  const proximo = data.find((d) => d.situacao === "em_revisao") ?? data.find((d) => d.situacao === "extraido") ?? data[0];
  if (proximo) return <Navigate to={`/temas/${tema}/revisao/${proximo.id}`} replace />;
  return <><Cabecalho titulo="Revisão" /><Vazio titulo="Nada para revisar ainda"><p>Primeiro extraia os dados de algum documento.</p><Link className="text-azul-700 underline" to={`/temas/${tema}/documentos`}>Ir para Documentos</Link></Vazio></>;
}

type Julgar = { caminho: string; resultado: Resultado | null; valor_corrigido?: unknown; tem_correcao?: boolean; nota?: string };

const JULGAMENTOS = [
  { id: "correto", nome: "Correto", tecla: "C", icone: Check, ligado: "bg-certo text-white border-certo" },
  { id: "parcial", nome: "Parcial", tecla: "P", icone: Minus, ligado: "bg-[#8a4a00] text-white border-[#8a4a00]" },
  { id: "incorreto", nome: "Incorreto", tecla: "I", icone: X, ligado: "bg-perigo text-white border-perigo" },
] as const;

/** Trocar entre parcial e incorreto não apaga a correção; marcar correto, sim: não há mais o que corrigir. */
const mudar = (v: Variavel, resultado: Resultado | null): Julgar => {
  const a = v.avaliacao;
  const corrige = resultado === "parcial" || resultado === "incorreto";
  return { caminho: v.caminho, resultado, nota: a?.nota ?? "", ...(a && corrige ? { valor_corrigido: a.valor_corrigido, tem_correcao: a.tem_correcao } : {}) };
};

function Correcao({ v, falha, julgar }: { v: Variavel; falha?: Falha; julgar: (j: Julgar) => void }) {
  const a = v.avaliacao!;
  const inicial = a.tem_correcao ? valorEmTexto(a.valor_corrigido) : "";
  const falhou = falha?.digitado !== undefined;
  const [texto, setTexto] = useState(falhou ? valorEmTexto(falha.digitado) : inicial);
  const [vazio, setVazio] = useState(a.tem_correcao && inicial === "");
  // se o servidor recusou, o que a pessoa digitou fica no campo para ela arrumar
  useEffect(() => { if (falhou) return; setTexto(inicial); setVazio(a.tem_correcao && inicial === ""); }, [inicial, a.tem_correcao, falhou]);
  const gravar = (valor: string, ficarVazio = vazio) => {
    if (valor === inicial && ficarVazio === (a.tem_correcao && inicial === "")) return;
    julgar({ ...mudar(v, a.resultado), valor_corrigido: valor || null, tem_correcao: !!valor || ficarVazio });
  };
  const id = `corrigir-${v.caminho}`;
  const opcoes = v.tipo === "boolean" ? ["Sim", "Não"] : v.tipo === "enum" ? v.opcoes : null;
  return (
    <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-2" onClick={(e) => e.stopPropagation()}>
      <label htmlFor={id} className="text-sm font-medium">Valor certo</label>
      {opcoes ? (
        <select id={id} className="campo max-w-xs flex-1 py-1" value={texto} disabled={vazio} onChange={(e) => { setTexto(e.target.value); gravar(e.target.value); }}>
          <option value="">Escolha</option>{opcoes.map((o) => <option key={o}>{o}</option>)}
        </select>
      ) : (
        <input id={id} className="campo min-w-40 flex-1 py-1" value={texto} disabled={vazio} placeholder={v.tipo === "array" ? "Separe com ponto e vírgula" : ""}
          onChange={(e) => setTexto(e.target.value)} onBlur={() => gravar(texto)} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
      )}
      <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={vazio} onChange={(e) => { setVazio(e.target.checked); setTexto(""); gravar("", e.target.checked); }} /> Deveria estar vazio</label>
    </div>
  );
}

function Linha({ v, falha, ativa, aoAtivar, julgar }: { v: Variavel; falha?: Falha; ativa: boolean; aoAtivar: () => void; julgar: (j: Julgar) => void }) {
  const ref = useRef<HTMLLIElement>(null);
  const [ajuda, setAjuda] = useState(false);
  useEffect(() => { if (ativa) ref.current?.scrollIntoView({ block: "nearest" }); }, [ativa]);
  const r = v.avaliacao?.resultado;
  const valor = valorEmTexto(v.valor);
  const e = v.explicacao;
  const nome = v.titulo || rotulo(v.variavel);
  return (
    <li ref={ref} aria-current={ativa || undefined} onClick={aoAtivar} data-caminho={v.caminho}
      className={`scroll-my-16 border-l-4 px-4 py-3 ${ativa ? "border-l-laranja bg-[#fffaf2]" : "border-l-transparent hover:bg-[#fafcfe]"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 text-sm text-suave">{nome}
            {v.instrucao && <button type="button" aria-expanded={ajuda} aria-label={`O que foi pedido em ${nome}`} onClick={() => setAjuda(!ajuda)} className="rounded text-suave hover:text-azul-700"><HelpCircle className="size-4" /></button>}
          </div>
          {ajuda && <p className="my-1 rounded bg-azul-50 px-2.5 py-1.5 text-sm">{v.instrucao}{v.opcoes.length > 0 && <><br /><span className="text-suave">Categorias: {v.opcoes.join(", ")}</span></>}</p>}
          <p className={`font-medium break-words ${valor ? "" : "font-normal text-suave italic"} ${r === "incorreto" && v.avaliacao?.tem_correcao ? "text-suave line-through" : ""}`}>{valor || "não encontrado"}</p>
        </div>
        <div role="group" aria-label={`Avaliar ${nome}`} className="flex shrink-0 gap-1">
          {JULGAMENTOS.map((j) => (
            <button key={j.id} type="button" title={`${j.nome} (${j.tecla})`} aria-label={j.nome} aria-pressed={r === j.id}
              onClick={(ev) => { ev.stopPropagation(); aoAtivar(); julgar(mudar(v, r === j.id ? null : j.id)); }}
              className={`rounded-md border p-1.5 ${r === j.id ? j.ligado : "border-[#b9c5d1] bg-white text-suave hover:border-azul-700 hover:text-azul-700"}`}><j.icone className="size-4" /></button>
          ))}
        </div>
      </div>
      {e && (
        <p className={`mt-1.5 flex gap-1.5 text-sm ${e.conferido || e.sem_texto ? "text-suave" : "text-[#8a4a00]"}`}>
          {e.conferido || e.sem_texto ? <Quote className="mt-0.5 size-3.5 shrink-0" aria-hidden /> : <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />}
          <span>“{e.trecho}” <span className="whitespace-nowrap">p. {e.pagina_encontrada ?? e.pagina ?? "?"}</span>{!e.conferido && <><br />{e.sem_texto ? "Esta página é só imagem. Confira olhando." : `Citação não confere: ${e.conferencia}.`}</>}</span>
        </p>
      )}
      {v.avaliacao?.derivada && <p className="mt-1 text-sm text-suave">Aproveitado da revisão anterior.</p>}
      {(r === "incorreto" || r === "parcial") && <Correcao v={v} falha={falha} julgar={julgar} />}
      {falha && <p role="alert" className="mt-1.5 text-sm font-medium text-perigo">Não foi gravado. {falha.mensagem}</p>}
    </li>
  );
}

export function Revisao() {
  const { tema, documento } = useParams();
  const qc = useQueryClient();
  const ir = useNavigate();
  const chave = useMemo(() => ["revisao", documento], [documento]);
  const consulta = useQuery({ queryKey: chave, queryFn: () => api<Dados>(`/documentos/${documento}/revisao`), staleTime: 0 });
  const { data } = consulta;
  const falhas = useFalhas();
  const docs = useDocumentos(tema);
  const [indice, setIndice] = useState(0);
  const [pagina, setPagina] = useState(1);
  const [trecho, setTrecho] = useState("");
  const [detalhes, setDetalhes] = useState(false);
  const [aprovando, setAprovando] = useState(false);
  const [soFaltam, setSoFaltam] = useState(false);
  const extracao = data?.extracao.id;
  const variaveis = useMemo(() => data?.variaveis ?? [], [data]);

  const ativar = useCallback((i: number) => {
    const v = variaveis[i];
    if (!v) return;
    setIndice(i);
    const p = v.explicacao?.pagina_encontrada ?? v.explicacao?.pagina;
    setTrecho(v.explicacao?.trecho ?? "");
    if (p) setPagina(p);
  }, [variaveis]);

  // ao abrir um documento, começa na primeira variável que falta
  const aberto = useRef("");
  useEffect(() => {
    if (!data || aberto.current === documento) return;
    aberto.current = documento!;
    setPagina(1);
    ativar(Math.max(0, data.variaveis.findIndex((v) => !v.avaliacao)));
  }, [data, documento, ativar]);

  const gravar = useMutation({
    // tudo vai nas variáveis: quando a resposta chega, a tela pode já estar em outro documento
    mutationFn: (x: { tema: string; documento: string; extracao: number; j: Julgar }) => api(`/extracoes/${x.extracao}/avaliacoes`, { metodo: "PUT", corpo: [x.j] }),
    mutationKey: ["avaliar"],
    scope: { id: "avaliar" }, // uma por vez, na ordem em que a pessoa clicou
    onMutate: async ({ documento, j }) => {
      const chave = ["revisao", documento];
      limparFalha(documento, j.caminho);
      // uma releitura pedida antes deste clique traria a tela de volta ao que era
      await qc.cancelQueries({ queryKey: chave });
      const antes = qc.getQueryData<Dados>(chave)?.variaveis.find((v) => v.caminho === j.caminho)?.avaliacao;
      // a tela responde na hora; se o servidor recusar, volta
      qc.setQueryData<Dados>(chave, (d) => d && { ...d, variaveis: d.variaveis.map((v) => {
        if (j.caminho !== v.caminho) return v;
        return { ...v, avaliacao: j.resultado && { resultado: j.resultado, tem_correcao: j.tem_correcao ?? false, valor_corrigido: j.valor_corrigido ?? null, nota: j.nota ?? "", derivada: false } };
      }) });
      return { antes };
    },
    onError: (e, { tema, documento, j }, c) => {
      anotarFalha({ tema, documento, caminho: j.caminho, mensagem: e.message, digitado: j.valor_corrigido });
      qc.setQueryData<Dados>(["revisao", documento], (d) => d && { ...d, variaveis: d.variaveis.map((v) => (v.caminho === j.caminho ? { ...v, avaliacao: c?.antes ?? null } : v)) });
    },
    onSettled: (_d, _e, { documento }) => {
      if (qc.isMutating({ mutationKey: ["avaliar"] }) > 1) return; // a última da fila relê
      const chave = ["revisao", documento];
      void qc.invalidateQueries({ queryKey: chave }); void qc.invalidateQueries({ queryKey: ["documentos"] }); void qc.invalidateQueries({ queryKey: ["painel"] });
    },
  });
  const enviar = gravar.mutate;
  const julgar = useCallback((j: Julgar) => enviar({ tema: tema!, documento: documento!, extracao: extracao!, j }), [enviar, tema, documento, extracao]);
  const aprovar = useMutation({
    mutationFn: () => api(`/extracoes/${extracao}/aprovar-restantes`, { metodo: "POST" }),
    scope: { id: "avaliar" },
    onSuccess: () => { setAprovando(false); void qc.invalidateQueries(); },
  });

  const extraidos = docs.data ?? [];
  const posicao = extraidos.findIndex((d) => d.id === documento);
  const vizinho = (passo: number) => extraidos[posicao + passo];

  useEffect(() => {
    function tecla(e: KeyboardEvent) {
      const alvo = e.target as HTMLElement;
      if (alvo.matches("input, select, textarea") || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
      const v = variaveis[indice];
      const j = JULGAMENTOS.find((x) => x.tecla.toLowerCase() === e.key.toLowerCase());
      if (j && v) {
        e.preventDefault();
        if (e.repeat) return; // segurar a tecla aprovaria tudo sem ninguém ler
        if (v.avaliacao?.resultado !== j.id) julgar(mudar(v, j.id));
        if (j.id === "correto") ativar(indice + 1);
      }
      else if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); ativar(indice + 1); }
      else if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); ativar(indice - 1); }
    }
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [variaveis, indice, julgar, ativar]);

  if (impede(consulta)) return <Erro erro={consulta.error} />;
  if (!data) return <Carregando />;
  const { extracao: x } = data;
  const feitas = variaveis.filter((v) => v.avaliacao).length;
  const cortado = x.caracteres_usados < x.caracteres_totais;
  const grupos = new Map<string, [Variavel, number][]>();
  variaveis.forEach((v, i) => { if (!soFaltam || !v.avaliacao || i === indice) grupos.set(v.grupo, [...(grupos.get(v.grupo) ?? []), [v, i]]); });

  return (
    <div className="flex flex-col gap-4 xl:h-[calc(100vh-3.5rem)]">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0" data-passeio="titulo">
          <Link to={`/temas/${tema}/documentos`} className="mb-0.5 inline-flex items-center gap-1 text-sm text-azul-700 hover:underline"><ArrowLeft className="size-4" aria-hidden />Documentos</Link>
          <h1 className="text-xl leading-tight break-all">{data.documento.nome}</h1>
        </div>
        <div className="flex items-center gap-2" data-passeio="vizinhos">
          <Botao pequeno disabled={!vizinho(-1)} onClick={() => ir(`/temas/${tema}/revisao/${vizinho(-1)!.id}`)}><ChevronLeft className="size-4" aria-hidden />Anterior</Botao>
          <span className="text-sm text-suave">{posicao + 1} de {extraidos.length}</span>
          <Botao pequeno disabled={!vizinho(1)} onClick={() => ir(`/temas/${tema}/revisao/${vizinho(1)!.id}`)}>Próximo<ChevronRight className="size-4" aria-hidden /></Botao>
        </div>
      </header>
      {cortado && <Aviso tom="aviso" titulo="O modelo não leu o documento inteiro">Entraram {numero(x.caracteres_usados)} de {numero(x.caracteres_totais)} caracteres. O fim, onde costumam estar as decisões, ficou de fora. Use um modelo com janela maior.</Aviso>}
      <Erro erro={aprovar.error} />
      <div className="grid min-h-0 flex-1 gap-4 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
        <div data-passeio="pagina" className="h-[70vh] min-h-0 xl:h-auto"><PaginaDoPdf documento={documento!} paginas={data.documento.paginas} pagina={pagina} trecho={trecho} original={x.enviado === "original"} aoMudar={(n) => { setPagina(n); }} /></div>
        <section aria-label="Variáveis" className="cartao flex min-h-0 flex-col overflow-hidden">
          <div data-passeio="progresso" className="space-y-2 border-b border-linha px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p data-testid="progresso"><strong>{feitas}</strong> de {variaveis.length} revisadas</p>
              <div className="flex items-center gap-3">
                <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={soFaltam} onChange={(e) => setSoFaltam(e.target.checked)} /> Só as que faltam</label>
                <Botao pequeno disabled={feitas === variaveis.length} onClick={() => setAprovando(true)}>Aprovar as que faltam</Botao>
              </div>
            </div>
            <Barra valor={feitas} total={variaveis.length} rotulo="Progresso da revisão" cor="bg-certo" />
            <button type="button" className="text-sm text-azul-700 hover:underline" aria-expanded={detalhes} onClick={() => setDetalhes(!detalhes)}>
              {x.modelo}{x.enviado === "original" && " · PDF original"} · versão {x.versao_dicionario}{x.avisos.length > 0 && ` · ${x.avisos.length} ${x.avisos.length === 1 ? "aviso" : "avisos"}`}
            </button>
            {detalhes && (
              <div className="rounded-lg bg-fundo px-3 py-2 text-sm">
                <p>Extraído em {dataHora(x.criado_em)}, em {numero(x.segundos)} s. {numero(x.tokens_entrada)} tokens de entrada, {numero(x.tokens_saida)} de saída, {usd(x.custo_usd)}.</p>
                {x.avisos.length > 0 && <ul className="mt-1 list-disc pl-5">{x.avisos.map((a, i) => <li key={i}>{a}</li>)}</ul>}
              </div>
            )}
          </div>
          <div data-passeio="variaveis" className="min-h-0 flex-1 overflow-y-auto">
            {[...grupos].map(([grupo, itens]) => (
              <div key={grupo}>
                <h2 className="sticky top-0 z-10 border-y border-linha bg-fundo px-4 py-1.5 text-base">{itens[0]![0].grupo_titulo || rotuloDoGrupo(grupo)}</h2>
                <ul className="divide-y divide-linha">{itens.map(([v, i]) => <Linha key={v.caminho} v={v} falha={falhas.find((f) => f.documento === documento && f.caminho === v.caminho)} ativa={i === indice} aoAtivar={() => ativar(i)} julgar={julgar} />)}</ul>
              </div>
            ))}
            {!grupos.size && <p className="p-10 text-center text-suave">Tudo revisado neste documento.</p>}
          </div>
          <p data-passeio="teclado" className="hidden border-t border-linha px-4 py-2 text-sm text-suave lg:block">Teclado: <kbd>↑</kbd> <kbd>↓</kbd> andam, <kbd>C</kbd> correto, <kbd>P</kbd> parcial, <kbd>I</kbd> incorreto.</p>
        </section>
      </div>
      <Dialogo aberto={aprovando} titulo="Aprovar as que faltam?" aoFechar={() => setAprovando(false)}>
        <p>As {variaveis.length - feitas} variáveis ainda sem avaliação serão marcadas como corretas. Isso entra na conta da acurácia, então só faça depois de olhar.</p>
        <div className="mt-6 flex justify-end gap-2"><Botao onClick={() => setAprovando(false)}>Cancelar</Botao><Botao estilo="principal" ocupado={aprovar.isPending} onClick={() => aprovar.mutate()}>Aprovar</Botao></div>
      </Dialogo>
    </div>
  );
}
