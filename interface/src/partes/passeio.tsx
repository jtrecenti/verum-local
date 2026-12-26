import { X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { type Caixa, lugarDoCartao, PASSEIOS, type Passo } from "@/lib/passeio";
import { Botao } from "@/partes/basicos";

const visivel = (nome: string) => [...document.querySelectorAll<HTMLElement>(`[data-passeio="${nome}"]`)].find((e) => e.getClientRects().length > 0);

function Aberto({ passos, aoFechar }: { passos: Passo[]; aoFechar: () => void }) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const cartao = useRef<HTMLDivElement>(null);
  const seguir = useRef<HTMLButtonElement>(null);
  const [n, setN] = useState(0);
  const [luz, setLuz] = useState<Caixa | null>(null);
  const [lugar, setLugar] = useState({ x: -9999, y: 0 });
  const passo = passos[n]!;
  const ultimo = n === passos.length - 1;

  useEffect(() => { const d = dialogo.current!; if (!d.open) d.showModal(); }, []);
  useLayoutEffect(() => {
    const e = passo.alvo ? visivel(passo.alvo) : undefined;
    e?.scrollIntoView({ block: e.offsetHeight > innerHeight * 0.6 ? "start" : "center" });
    seguir.current?.focus();
    // a tela por trás continua viva (a fila anda, a janela muda de tamanho): a luz segue o alvo
    let quadro = 0, antes = "";
    const medir = () => {
      const r = e?.isConnected ? e.getBoundingClientRect() : null;
      let caixa: Caixa | null = null;
      if (r) {
        const x = Math.max(4, r.left - 6), y = Math.max(4, r.top - 6);
        caixa = { x, y, w: Math.min(innerWidth - 4, r.right + 6) - x, h: Math.min(innerHeight - 4, r.bottom + 6) - y };
        if (caixa.w <= 0 || caixa.h <= 0) caixa = null;
      }
      const c = cartao.current!;
      const p = lugarDoCartao(caixa, { w: c.offsetWidth, h: c.offsetHeight }, { w: innerWidth, h: innerHeight });
      const agora = JSON.stringify([caixa, p]);
      if (agora !== antes) { antes = agora; setLuz(caixa); setLugar(p); }
      quadro = requestAnimationFrame(medir);
    };
    medir();
    return () => cancelAnimationFrame(quadro);
  }, [passo]);

  const fechar = () => dialogo.current?.close(); // fechar por aqui devolve o foco ao botão ?
  return (
    <dialog ref={dialogo} aria-labelledby="passeio-titulo" aria-describedby="passeio-texto" onClose={aoFechar} data-testid="passeio"
      onKeyDown={(e) => { if (e.key === "ArrowRight" && !ultimo) setN(n + 1); if (e.key === "ArrowLeft" && n) setN(n - 1); }}
      className={`fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden p-0 text-tinta backdrop:bg-transparent ${luz ? "bg-transparent" : "bg-marinho/65"}`}>
      {luz && <div aria-hidden data-testid="passeio-luz" className="absolute rounded-lg ring-2 ring-laranja transition-[left,top,width,height] duration-200"
        style={{ left: luz.x, top: luz.y, width: luz.w, height: luz.h, boxShadow: "0 0 0 2px var(--color-laranja), 0 0 0 200vmax rgb(14 43 71 / 0.65)" }} />}
      <div ref={cartao} style={{ left: lugar.x, top: lugar.y }} className="absolute w-[22.5rem] max-w-[calc(100vw-1.5rem)] rounded-xl bg-white p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <h2 id="passeio-titulo" className="text-lg">{passo.titulo}</h2>
          <button type="button" onClick={fechar} aria-label="Fechar o tutorial" className="-m-1 rounded p-1 text-suave hover:bg-azul-50"><X className="size-5" /></button>
        </div>
        <p id="passeio-texto" aria-live="polite" className="mt-1.5">{passo.texto}</p>
        <div className="mt-4 flex items-center justify-between gap-3">
          <span className="text-sm text-suave">{n + 1} de {passos.length}</span>
          <div className="flex gap-2">
            {n > 0 && <Botao pequeno onClick={() => setN(n - 1)}>Voltar</Botao>}
            <button ref={seguir} type="button" onClick={() => (ultimo ? fechar() : setN(n + 1))} className="rounded-lg border border-marinho bg-marinho px-3 py-1 text-sm font-medium text-white hover:bg-marinho-claro">{ultimo ? "Concluir" : "Próximo"}</button>
          </div>
        </div>
      </div>
    </dialog>
  );
}

/** O "?" discreto no canto. Fica na margem da página, para não cobrir nada. */
export function Passeio({ nome }: { nome: string }) {
  const [passos, setPassos] = useState<Passo[] | null>(null);
  const abrir = () => {
    const daTela = PASSEIOS[nome]!.filter((p) => !p.alvo || visivel(p.alvo));
    setPassos(daTela.length ? daTela : PASSEIOS[nome]!.slice(0, 1));
  };
  return (
    <>
      <button type="button" onClick={abrir} data-passeio="ajuda-da-tela" aria-label="Tutorial desta tela" title="Tutorial desta tela"
        className="fixed right-3 bottom-3 z-20 grid size-7 place-items-center rounded-full border border-[#b9c5d1] bg-white font-medium text-suave hover:border-azul-700 hover:text-azul-700 lg:right-1">?</button>
      {passos && <Aberto passos={passos} aoFechar={() => setPassos(null)} />}
    </>
  );
}
