import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";

type Estilo = "principal" | "normal" | "leve" | "perigo";
const ESTILOS: Record<Estilo, string> = {
  principal: "bg-marinho text-white border-marinho hover:bg-marinho-claro",
  normal: "bg-white text-marinho border-[#b9c5d1] hover:bg-azul-50 hover:border-azul-700",
  leve: "bg-transparent text-azul-700 border-transparent hover:bg-azul-50",
  perigo: "bg-white text-perigo border-[#dcb3a5] hover:bg-[#fdf1ed]",
};

export function Botao({ estilo = "normal", ocupado, pequeno, className = "", children, disabled, ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { estilo?: Estilo; ocupado?: boolean; pequeno?: boolean }) {
  return (
    <button type="button" {...p} disabled={disabled || ocupado} aria-busy={ocupado || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-lg border font-medium whitespace-nowrap transition-colors disabled:opacity-55 ${pequeno ? "px-2.5 py-1 text-sm" : "px-4 py-2"} ${ESTILOS[estilo]} ${className}`}>
      {ocupado && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Cabecalho({ titulo, descricao, children }: { titulo: string; descricao?: ReactNode; children?: ReactNode }) {
  useEffect(() => { document.title = `${titulo} · Verum AI`; }, [titulo]);
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div data-passeio="titulo">
        <h1 className="text-[1.75rem] leading-tight">{titulo}</h1>
        {descricao && <p className="mt-1 max-w-2xl text-suave">{descricao}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </header>
  );
}

const TONS = {
  info: { icone: Info, cor: "border-azul-300 bg-azul-50", icor: "text-azul-700" },
  certo: { icone: CheckCircle2, cor: "border-[#a9d6bb] bg-[#eff9f3]", icor: "text-certo" },
  aviso: { icone: AlertTriangle, cor: "border-[#f3c98f] bg-[#fff7ec]", icor: "text-[#a85800]" },
  erro: { icone: XCircle, cor: "border-[#e9b5a5] bg-[#fdf1ed]", icor: "text-perigo" },
} as const;

export function Aviso({ tom = "info", titulo, children, className = "" }: { tom?: keyof typeof TONS; titulo?: string; children?: ReactNode; className?: string }) {
  const { icone: Icone, cor, icor } = TONS[tom];
  return (
    <div role={tom === "erro" ? "alert" : "status"} className={`flex gap-3 rounded-lg border px-4 py-3 ${cor} ${className}`}>
      <Icone className={`mt-0.5 size-5 shrink-0 ${icor}`} aria-hidden />
      <div className="min-w-0 flex-1">{titulo && <p className="font-medium text-marinho">{titulo}</p>}{children}</div>
    </div>
  );
}

export function Erro({ erro }: { erro: unknown }) {
  return erro ? <Aviso tom="erro">{(erro as Error).message}</Aviso> : null;
}

export function Carregando() {
  return <p className="flex items-center gap-2 py-10 text-suave" role="status"><Loader2 className="size-5 animate-spin" aria-hidden /> Carregando…</p>;
}

export function Vazio({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="cartao px-6 py-14 text-center">
      <h2 className="text-xl">{titulo}</h2>
      {children && <div className="mx-auto mt-2 flex max-w-lg flex-col items-center gap-4 text-suave">{children}</div>}
    </div>
  );
}

export function Campo({ rotulo, dica, children }: { rotulo: string; dica?: ReactNode; children: (id: string, dicaId?: string) => ReactNode }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium text-marinho">{rotulo}</label>
      {children(id, dica ? `${id}-d` : undefined)}
      {dica && <p id={`${id}-d`} className="mt-1 text-sm text-suave">{dica}</p>}
    </div>
  );
}

export function Dialogo({ aberto, titulo, aoFechar, children, largo }: { aberto: boolean; titulo: string; aoFechar: () => void; children: ReactNode; largo?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (aberto && d && !d.open) d.showModal();
    if (!aberto && d?.open) d.close();
  }, [aberto]);
  if (!aberto) return null;
  return (
    // clicar fora não fecha: quase todo diálogo tem um formulário, e o clique perdido o apagaria
    <dialog ref={ref} aria-labelledby={id} onClose={aoFechar}
      className={`m-auto max-h-[88vh] w-[calc(100vw-2rem)] rounded-xl p-0 text-tinta shadow-2xl ${largo ? "max-w-3xl" : "max-w-lg"}`}>
      <div className="p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id={id} className="text-xl">{titulo}</h2>
          <button type="button" onClick={aoFechar} aria-label="Fechar" className="-m-1 rounded p-1 text-suave hover:bg-azul-50"><X className="size-5" /></button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Barra({ valor, total, rotulo, cor = "bg-azul-700" }: { valor: number; total: number; rotulo: string; cor?: string }) {
  const p = total ? (100 * valor) / total : 0;
  return (
    <div role="progressbar" aria-label={rotulo} aria-valuenow={Math.round(p)} aria-valuemin={0} aria-valuemax={100} className="h-2 w-full overflow-hidden rounded-full bg-[#e3e9ef]">
      <div className={`h-full rounded-full transition-[width] ${cor}`} style={{ width: `${p}%` }} />
    </div>
  );
}
