import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, FolderInput, Play, Search, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { api, impede, type ListaDeDocumentos, type Lote, type Situacao } from "@/lib/api";
import { bytes, plural, usd } from "@/lib/formato";
import { Aviso, Barra, Botao, Cabecalho, Carregando, Dialogo, Erro } from "@/partes/basicos";
import { DialogoExtrair } from "@/partes/extrair";
import { Selo, SITUACOES } from "@/partes/situacao";

type Envio = { nome: string; resultado: "incluido" | "repetido" | "recusado"; mensagem: string };
const POR_PAGINA = 50;
const ANDANDO: Situacao[] = ["lendo", "na_fila", "extraindo"];

function LoteEmCurso({ lote }: { lote: Lote }) {
  const qc = useQueryClient();
  const cancelar = useMutation({ mutationFn: () => api(`/lotes/${lote.id}/cancelar`, { metodo: "POST" }), onSuccess: () => qc.invalidateQueries() });
  const feitos = lote.feita + lote.erro + lote.cancelada;
  return (
    <section className="cartao mb-5 p-5" aria-label="Extração em andamento">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
        <p><span className="font-medium text-marinho">Extraindo com {lote.modelo}</span> <span className="text-suave">· {lote.feita} de {lote.total}{lote.erro > 0 && `, ${lote.erro} com erro`}</span></p>
        <Botao pequeno estilo="perigo" ocupado={cancelar.isPending} onClick={() => cancelar.mutate()}>Cancelar o que falta</Botao>
      </div>
      <Barra valor={feitos} total={lote.total} rotulo="Progresso da extração" />
      {lote.aguardando && <p className="mt-2 text-sm text-suave">Tentando de novo: {lote.aguardando}</p>}
    </section>
  );
}

export function Documentos() {
  const { tema } = useParams();
  const qc = useQueryClient();
  const arquivo = useRef<HTMLInputElement>(null);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<Situacao | "">("");
  const [pagina, setPagina] = useState(1);
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const [envio, setEnvio] = useState<{ feitos: number; total: number } | null>(null);
  const [resultado, setResultado] = useState<Envio[]>([]);
  const [arrastando, setArrastando] = useState(false);
  const [extraindo, setExtraindo] = useState<string[] | "pendentes" | null>(null);
  const [excluindo, setExcluindo] = useState<string[] | null>(null);

  const lista = useQuery({
    queryKey: ["documentos", tema, busca, filtro, pagina],
    queryFn: () => api<ListaDeDocumentos>(`/documentos?${new URLSearchParams({ tema_id: tema!, busca, situacao: filtro, pagina: String(pagina), por_pagina: String(POR_PAGINA) })}`),
    placeholderData: (antes) => antes,
    refetchInterval: (q) => (ANDANDO.some((s) => q.state.data?.contagem[s]) ? 1200 : false),
  });
  const andando = ANDANDO.some((s) => lista.data?.contagem[s]);
  // cada documento pronto muda o gasto do mês, que fica no menu
  const feitos = (lista.data?.contagem.extraido ?? 0) + (lista.data?.contagem.erro ?? 0);
  useEffect(() => { void qc.invalidateQueries({ queryKey: ["config"] }); }, [feitos, andando, qc]);
  const lotes = useQuery({ queryKey: ["lotes", tema], queryFn: () => api<Lote[]>(`/lotes?tema_id=${tema}&limite=3`), refetchInterval: andando ? 1200 : false });
  const entrada = useQuery({ queryKey: ["entrada"], queryFn: () => api<{ total: number }>("/entrada"), refetchInterval: 15_000 });
  const importar = useMutation({
    mutationFn: () => api<Envio[]>("/entrada/importar", { corpo: { tema_id: Number(tema) } }),
    onSuccess: (r) => { setResultado(r); void qc.invalidateQueries(); },
  });
  const excluir = useMutation({
    mutationFn: async (ids: string[]) => { for (const id of ids) await api(`/documentos/${id}`, { metodo: "DELETE" }); },
    onSettled: () => { setExcluindo(null); setMarcados(new Set()); qc.removeQueries({ type: "inactive" }); void qc.invalidateQueries(); },
  });
  const ultima = Math.max(1, Math.ceil((lista.data?.total ?? 0) / POR_PAGINA));
  // excluir a última página, ou o filtro encolher, não pode deixar a pessoa numa página vazia
  useEffect(() => { if (lista.data && !lista.isPlaceholderData && pagina > ultima) setPagina(ultima); }, [lista.data, lista.isPlaceholderData, pagina, ultima]);

  async function enviar(arquivos: File[]) {
    if (!arquivos.length) return;
    setResultado([]); setEnvio({ feitos: 0, total: arquivos.length });
    const fila = [...arquivos];
    const saida: Envio[] = [];
    // um arquivo por pedido: um PDF recusado não leva os outros, e dá para mostrar o progresso
    await Promise.all(Array.from({ length: 3 }, async () => {
      for (let f = fila.shift(); f; f = fila.shift()) {
        const form = new FormData();
        form.append("tema_id", tema!); form.append("arquivos", f);
        try { saida.push(...(await api<Envio[]>("/documentos", { form }))); }
        catch (e) { saida.push({ nome: f.name, resultado: "recusado", mensagem: (e as Error).message }); }
        setEnvio((v) => v && { ...v, feitos: v.feitos + 1 });
      }
    }));
    setEnvio(null); setResultado(saida);
    void qc.invalidateQueries();
  }

  if (impede(lista)) return <Erro erro={lista.error} />;
  if (!lista.data) return <Carregando />;
  const { itens, total, contagem } = lista.data;
  const todos = Object.values(contagem).reduce((a, b) => a + b, 0);
  const prontos = contagem.aguardando ?? 0;
  const loteAberto = lotes.data?.find((l) => !l.terminado);
  const ultimo = lotes.data?.[0];
  const incluidos = resultado.filter((r) => r.resultado === "incluido").length;
  const problemas = resultado.filter((r) => r.resultado !== "incluido");
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));
  const marcar = (ids: string[], sim: boolean) => setMarcados((m) => { const n = new Set(m); for (const id of ids) if (sim) n.add(id); else n.delete(id); return n; });

  return (
    <div onDragOver={(e) => { e.preventDefault(); setArrastando(true); }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setArrastando(false); }}
      onDrop={(e) => { e.preventDefault(); setArrastando(false); void enviar([...e.dataTransfer.files]); }}>
      <Cabecalho titulo="Documentos" descricao="Envie os PDFs, espere a leitura e extraia os dados.">
        {!!entrada.data?.total && <Botao ocupado={importar.isPending} onClick={() => importar.mutate()}><FolderInput className="size-4" aria-hidden />Importar da pasta ({entrada.data.total})</Botao>}
        <Botao data-passeio="enviar" onClick={() => arquivo.current?.click()} ocupado={!!envio}><FileUp className="size-4" aria-hidden />Enviar PDFs</Botao>
        <Botao data-passeio="extrair" estilo="principal" disabled={!marcados.size && !prontos && !contagem.lendo && !contagem.erro} onClick={() => setExtraindo(marcados.size ? [...marcados] : "pendentes")}>
          <Play className="size-4" aria-hidden />Extrair dados{marcados.size ? ` (${marcados.size})` : ""}
        </Botao>
        <input ref={arquivo} type="file" accept="application/pdf,.pdf" multiple className="hidden" aria-label="Escolher PDFs" onChange={(e) => { void enviar([...(e.target.files ?? [])]); e.target.value = ""; }} />
      </Cabecalho>

      {envio && <div className="cartao mb-5 p-5"><p className="mb-2">Enviando {envio.feitos} de {envio.total}…</p><Barra valor={envio.feitos} total={envio.total} rotulo="Progresso do envio" /></div>}
      {resultado.length > 0 && (
        <Aviso tom={problemas.length ? "aviso" : "certo"} className="mb-5" titulo={incluidos ? `${plural(incluidos, "documento incluído", "documentos incluídos")}` : "Nenhum documento incluído"}>
          {problemas.length > 0 ? <ul className="mt-1 max-h-40 list-disc overflow-auto pl-5">{problemas.map((p, i) => <li key={i}><strong>{p.nome}</strong>: {p.mensagem}</li>)}</ul>
            : <p>O texto está sendo lido. Quando terminar, clique em Extrair dados.</p>}
        </Aviso>
      )}
      <Erro erro={importar.error ?? excluir.error} />
      {loteAberto ? <LoteEmCurso lote={loteAberto} /> : ultimo?.interrompido && ultimo.cancelada > 0 && (
        <Aviso tom="aviso" className="mb-5" titulo={`A última extração parou: ${plural(ultimo.cancelada, "documento ficou", "documentos ficaram")} de fora`}>{ultimo.interrompido}</Aviso>
      )}

      {!todos ? (
        <button type="button" onClick={() => arquivo.current?.click()} className={`flex w-full flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-20 text-center ${arrastando ? "border-azul-700 bg-azul-50" : "border-[#b9c5d1] bg-white hover:bg-azul-50"}`}>
          <FileUp className="size-9 text-azul-700" aria-hidden />
          <span className="font-titulo text-xl text-marinho">Solte os PDFs aqui</span>
          <span className="text-suave">ou clique para escolher. Digitalizados também servem.</span>
        </button>
      ) : (
        <div className={`cartao overflow-hidden ${arrastando ? "ring-3 ring-azul-500" : ""}`}>
          <div data-passeio="filtro" className="flex flex-wrap items-center gap-3 border-b border-linha p-3">
            <div className="relative min-w-52 flex-1">
              <Search className="absolute top-2.5 left-3 size-4 text-suave" aria-hidden />
              <input type="search" aria-label="Buscar pelo nome" placeholder="Buscar pelo nome" className="campo pl-9" value={busca} onChange={(e) => { setBusca(e.target.value); setPagina(1); }} />
            </div>
            <select aria-label="Filtrar por situação" className="campo w-auto" value={filtro} onChange={(e) => { setFiltro(e.target.value as Situacao); setPagina(1); }}>
              <option value="">Todas as situações ({todos})</option>
              {(Object.keys(SITUACOES) as Situacao[]).filter((s) => contagem[s] || s === filtro).map((s) => <option key={s} value={s}>{SITUACOES[s].nome} ({contagem[s] ?? 0})</option>)}
            </select>
            {marcados.size > 0 && <Botao estilo="perigo" onClick={() => setExcluindo([...marcados])}><Trash2 className="size-4" aria-hidden />Excluir ({marcados.size})</Botao>}
          </div>
          {!andando && !prontos && !marcados.size && !contagem.erro && <p className="border-b border-linha bg-fundo px-4 py-2 text-sm text-suave">Todos já foram extraídos. Para extrair de novo, com outro modelo ou dicionário, marque os documentos.</p>}
          <div data-passeio="lista" className="overflow-x-auto">
            <table className="w-full min-w-[44rem]">
              <thead className="text-left text-sm text-suave"><tr className="border-b border-linha">
                <th className="w-10 px-4 py-2.5"><input type="checkbox" aria-label="Marcar todos desta página" checked={itens.length > 0 && itens.every((d) => marcados.has(d.id))}
                  onChange={(e) => marcar(itens.map((d) => d.id), e.target.checked)} /></th>
                <th className="py-2.5 font-medium">Documento</th><th className="px-3 font-medium">Situação</th><th className="px-3 font-medium">Revisão</th><th className="px-3 font-medium">Modelo</th><th className="px-4 text-right font-medium">Custo</th>
              </tr></thead>
              <tbody className="divide-y divide-linha">
                {itens.map((d) => (
                  <tr key={d.id} className="align-top hover:bg-[#fafcfe]">
                    <td className="px-4 py-3"><input type="checkbox" aria-label={`Marcar ${d.nome}`} checked={marcados.has(d.id)}
                      onChange={(e) => marcar([d.id], e.target.checked)} /></td>
                    <td className="py-3 pr-3">
                      {d.extracao ? <Link className="font-medium break-all text-azul-700 hover:underline" to={`/temas/${tema}/revisao/${d.id}`}>{d.nome}</Link>
                        : <a className="font-medium break-all text-azul-700 hover:underline" href={`/api/documentos/${d.id}/pdf`}>{d.nome}</a>}
                      <p className="text-sm text-suave">{plural(d.paginas, "página", "páginas")} · {bytes(d.tamanho)}{d.origem_texto === "ocr" && " · digitalizado"}{d.origem_texto === "ocr_alheio" && " · digitalizado, com texto de outro programa"}{d.origem_texto === "sem_ocr" && " · digitalizado, sem OCR"}{d.origem_texto === "misto" && " · parte digitalizada"}</p>
                      {d.erro && <p className="mt-1 text-sm text-perigo">{d.erro}</p>}
                    </td>
                    <td className="px-3 py-3"><Selo situacao={d.situacao} />{d.extracao?.cortado && <p className="mt-1 text-sm text-[#8a4a00]">Lido em parte</p>}</td>
                    <td className="px-3 py-3 text-sm whitespace-nowrap text-suave">{d.extracao ? `${d.extracao.avaliadas} de ${d.extracao.variaveis}` : "—"}</td>
                    <td className="px-3 py-3 text-sm text-suave">{d.extracao?.modelo ?? "—"}</td>
                    <td className="px-4 py-3 text-right text-sm whitespace-nowrap text-suave">{d.extracao ? usd(d.extracao.custo_usd) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!itens.length && <p className="p-8 text-center text-suave">Nenhum documento com este filtro.</p>}
          </div>
          {paginas > 1 && (
            <nav aria-label="Páginas" className="flex items-center justify-between border-t border-linha p-3 text-sm">
              <Botao pequeno disabled={pagina === 1} onClick={() => setPagina(pagina - 1)}>Anterior</Botao>
              <span>Página {pagina} de {paginas}</span>
              <Botao pequeno disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</Botao>
            </nav>
          )}
        </div>
      )}
      {extraindo && <DialogoExtrair tema={Number(tema)} documentos={extraindo} aoFechar={() => setExtraindo(null)} aoComecar={() => { setExtraindo(null); setMarcados(new Set()); setResultado([]); }} />}
      <Dialogo aberto={!!excluindo} titulo={`Excluir ${plural(excluindo?.length ?? 0, "documento", "documentos")}?`} aoFechar={() => setExcluindo(null)}>
        <p>As extrações e revisões deles são apagadas. Os PDFs ficam 30 dias na pasta lixeira.</p>
        <div className="mt-6 flex justify-end gap-2"><Botao onClick={() => setExcluindo(null)}>Cancelar</Botao><Botao estilo="perigo" ocupado={excluir.isPending} onClick={() => excluir.mutate(excluindo!)}>Excluir</Botao></div>
      </Dialogo>
    </div>
  );
}

