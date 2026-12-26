import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, FileText, Image as Imagem, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Aviso, Botao, Erro } from "@/partes/basicos";

type Caixa = { x: number; y: number; largura: number; altura: number };

/** A página do PDF como imagem, com o trecho citado marcado; ou o texto lido neste computador. */
export function PaginaDoPdf({ documento, paginas, pagina, trecho, original, aoMudar }: {
  documento: string; paginas: number; pagina: number; trecho: string; original: boolean; aoMudar: (n: number) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [modo, setModo] = useState<"imagem" | "texto">("imagem");
  const marca = useRef<HTMLElement>(null);
  const caixas = useQuery({
    queryKey: ["trecho", documento, pagina, trecho],
    queryFn: () => api<Caixa[]>(`/documentos/${documento}/paginas/${pagina}/trecho?${new URLSearchParams({ texto: trecho })}`),
    enabled: !!trecho, staleTime: Infinity,
  });
  const texto = useQuery({ queryKey: ["texto", documento], queryFn: () => api<string>(`/documentos/${documento}/texto`), enabled: modo === "texto", staleTime: Infinity });
  const reler = useMutation({ mutationFn: (id: string) => api(`/documentos/${id}/reler`, { corpo: { forcar_ocr: true } }) });
  const pedido = reler.variables === documento;
  useEffect(() => { marca.current?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [caixas.data, modo, texto.data]);

  const daPagina = texto.data?.split(/^\[página \d+\]\n/m)[pagina] ?? "";
  // o mesmo afrouxamento de espaços que o servidor faz ao conferir a citação
  const padrao = trecho ? new RegExp(trecho.trim().split(/\s+/).map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "i") : null;
  const achado = padrao ? daPagina.match(padrao) : null;
  const botao = "rounded p-1.5 text-marinho hover:bg-azul-50 disabled:opacity-35";

  return (
    <section aria-label="Documento" className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border border-linha bg-[#e8edf2]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-linha bg-white px-3 py-1.5">
        <div className="flex items-center gap-1">
          <button type="button" className={botao} aria-label="Página anterior" disabled={pagina <= 1} onClick={() => aoMudar(pagina - 1)}><ChevronLeft className="size-5" /></button>
          <label className="flex items-center gap-1.5 text-sm">Página
            <input aria-label="Número da página" type="number" min={1} max={paginas} value={pagina} onChange={(e) => { const n = Number(e.target.value); if (n >= 1 && n <= paginas) aoMudar(n); }} className="campo w-16 py-0.5 text-center" /> de {paginas}</label>
          <button type="button" className={botao} aria-label="Próxima página" disabled={pagina >= paginas} onClick={() => aoMudar(pagina + 1)}><ChevronRight className="size-5" /></button>
        </div>
        <div className="flex items-center gap-1">
          {modo === "imagem" && <>
            <button type="button" className={botao} aria-label="Diminuir" disabled={zoom <= 0.6} onClick={() => setZoom(zoom - 0.2)}><ZoomOut className="size-5" /></button>
            <button type="button" className={botao} aria-label="Aumentar" disabled={zoom >= 2.4} onClick={() => setZoom(zoom + 0.2)}><ZoomIn className="size-5" /></button>
          </>}
          <button type="button" className="flex items-center gap-1.5 rounded px-2 py-1 text-sm text-azul-700 hover:bg-azul-50" onClick={() => setModo(modo === "imagem" ? "texto" : "imagem")}>
            {modo === "imagem" ? <><FileText className="size-4" aria-hidden />Ver texto lido</> : <><Imagem className="size-4" aria-hidden />Ver página</>}
          </button>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-4" tabIndex={0} role="region" aria-label="Conteúdo da página">
        {modo === "imagem" ? (
          <div className="relative mx-auto bg-white shadow-md" style={{ width: `${zoom * 100}%`, maxWidth: `${zoom * 820}px` }}>
            <img src={`/api/documentos/${documento}/paginas/${pagina}.png?largura=${zoom > 1.4 ? 2000 : 1200}`} alt={`Página ${pagina} do documento`} className="block w-full" />
            {caixas.data?.map((c, i) => (
              <mark key={i} ref={i === 0 ? (marca as React.RefObject<HTMLElement>) : undefined} data-testid="trecho-marcado" className="absolute rounded-xs bg-[#ffb300]/40 ring-2 ring-laranja/70"
                style={{ left: `${c.x * 100 - 0.4}%`, top: `${c.y * 100 - 0.3}%`, width: `${c.largura * 100 + 0.8}%`, height: `${c.altura * 100 + 0.6}%` }} />
            ))}
          </div>
        ) : <>
          <div className="mx-auto mb-3 max-w-3xl text-sm">
            {pedido && reler.isSuccess ? <Aviso>Lendo de novo a partir da imagem. Quando terminar, extraia o documento outra vez.</Aviso>
              : <p className="flex flex-wrap items-center gap-3">{original ? "O modelo leu o PDF original. Este texto serve só para conferir as citações." : "Este é o texto que o modelo recebe. Se estiver embaralhado:"} <Botao pequeno ocupado={pedido && reler.isPending} onClick={() => reler.mutate(documento)}>Ler de novo pela imagem</Botao></p>}
            <Erro erro={pedido && reler.error} />
          </div>
          <pre className="mx-auto max-w-3xl bg-white p-6 font-sans leading-relaxed whitespace-pre-wrap shadow-md">
            {achado ? <>{daPagina.slice(0, achado.index)}<mark ref={marca as React.RefObject<HTMLElement>} className="bg-[#ffd480]">{achado[0]}</mark>{daPagina.slice(achado.index! + achado[0].length)}</> : daPagina || "Nada foi lido nesta página."}
          </pre>
        </>}
      </div>
    </section>
  );
}
