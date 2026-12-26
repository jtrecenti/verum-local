import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenText, ClipboardCheck, Download, FileStack, LayoutDashboard, LifeBuoy, ListChecks, type LucideIcon, Menu, Plus, Settings } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router";
import { api, type Configuracoes, servidor, type Tema } from "@/lib/api";
import { limparFalha, useFalhas } from "@/lib/falhas";
import { usd } from "@/lib/formato";
import { Aviso, Botao } from "@/partes/basicos";
import { passeioDe } from "@/lib/passeio";
import { NovoTema } from "@/partes/novo-tema";
import { Passeio } from "@/partes/passeio";

function Item({ para, icone: Icone, children, fim }: { para: string; icone: LucideIcon; children: string; fim?: boolean }) {
  return (
    <NavLink to={para} end={fim} className={({ isActive }) =>
      `flex items-center gap-3 rounded-lg px-3 py-2 transition-colors ${isActive ? "bg-white/15 font-medium text-white" : "text-[#cddbe8] hover:bg-white/8 hover:text-white"}`}>
      <Icone className="size-[1.15rem]" aria-hidden />{children}
    </NavLink>
  );
}

function ForaDoAr() {
  const qc = useQueryClient();
  const fora = useSyncExternalStore(servidor.assinar, servidor.fora);
  const estava = useRef(false);
  useQuery({ queryKey: ["vivo"], queryFn: () => api("/saude"), enabled: fora, refetchInterval: 2000, retry: false });
  useEffect(() => {
    if (estava.current && !fora) void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "vivo" });
    estava.current = fora;
  }, [fora, qc]);
  return fora ? <Aviso tom="erro" titulo="O Verum não está respondendo" className="mb-6">Confira se ele está ligado. Esta tela volta a funcionar sozinha quando ele responder.</Aviso> : null;
}

/** A pessoa digitou e saiu; o servidor recusou depois. Vale em qualquer tela. */
function NaoGravadas() {
  const { documento } = useParams();
  const de = useFalhas().find((f) => f.documento !== documento);
  if (!de) return null;
  return <Aviso tom="erro" className="mb-6" titulo="Uma avaliação não foi gravada">
    {de.mensagem} <span className="mt-1 flex items-center gap-3"><Link className="underline" to={`/temas/${de.tema}/revisao/${de.documento}`}>Voltar ao documento</Link><Botao pequeno onClick={() => limparFalha(de.documento)}>Deixar como estava</Botao></span>
  </Aviso>;
}

export function Moldura() {
  const { tema } = useParams();
  const local = useLocation();
  const ir = useNavigate();
  const [aberto, setAberto] = useState(false);
  const [criando, setCriando] = useState(false);
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  const config = useQuery({ queryKey: ["config"], queryFn: () => api<Configuracoes>("/configuracoes") });
  const lembrado = tema ?? localStorage.getItem("verum-tema") ?? "";
  const atual = temas.data?.find((t) => String(t.id) === lembrado) ?? temas.data?.[0];
  // Configurações e Ajuda não têm tema no endereço: o menu continua no último visitado.
  useEffect(() => { if (tema) localStorage.setItem("verum-tema", tema); }, [tema]);
  const base = atual ? `/temas/${atual.id}` : "";
  const c = config.data;
  const passeio = passeioDe(local.pathname);

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <a href="#conteudo" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-white focus:p-3">Ir para o conteúdo</a>
      <aside className="flex flex-col bg-marinho text-white lg:sticky lg:top-0 lg:h-screen lg:w-60 lg:shrink-0">
        <div className="flex items-center justify-between px-5 py-4 lg:pt-6">
          <Link to="/" className="flex items-center gap-2.5 font-titulo text-xl tracking-wide">
            <img src="/icone.svg" alt="" className="size-8 rounded-md ring-1 ring-white/25" />Verum <span className="font-light text-azul-300">AI</span>
          </Link>
          <button type="button" className="rounded p-1.5 lg:hidden" aria-expanded={aberto} aria-controls="menu" aria-label="Menu" onClick={() => setAberto(!aberto)}><Menu /></button>
        </div>
        <div id="menu" className={`${aberto ? "flex" : "hidden"} min-h-0 flex-1 flex-col px-3 pb-4 lg:flex`} onClick={(e) => { if ((e.target as HTMLElement).closest("a")) setAberto(false); }}>
          {!!temas.data?.length && (
            <div className="mb-4 px-1" data-passeio="tema">
              <label htmlFor="tema" className="mb-1 block text-sm text-[#b5c8d9]">Tema</label>
              <div className="flex gap-1.5">
                <select id="tema" value={atual?.id} onChange={(e) => ir(`/temas/${e.target.value}/documentos`)}
                  className="min-w-0 flex-1 rounded-lg border border-white/25 bg-marinho-claro px-2 py-1.5 text-white">
                  {temas.data.map((t) => <option key={t.id} value={t.id}>{t.nome}</option>)}
                </select>
                <button type="button" onClick={() => setCriando(true)} aria-label="Novo tema" title="Novo tema" className="rounded-lg border border-white/25 px-2 hover:bg-white/10"><Plus className="size-4" /></button>
              </div>
            </div>
          )}
          <nav aria-label="Principal" className="flex-1 space-y-0.5 overflow-y-auto">
            {atual && <>
              <Item para={base} icone={LayoutDashboard} fim>Painel</Item>
              <Item para={`${base}/dicionario`} icone={BookOpenText}>Dicionário</Item>
              <Item para={`${base}/documentos`} icone={FileStack}>Documentos</Item>
              <Item para={`${base}/revisao`} icone={ClipboardCheck}>Revisão</Item>
              <Item para={`${base}/regras`} icone={ListChecks}>Inconsistências</Item>
              <Item para={`${base}/exportar`} icone={Download}>Exportar</Item>
              <hr className="my-3 border-white/15" />
            </>}
            <Item para="/configuracoes" icone={Settings}>Configurações</Item>
            <Item para="/ajuda" icone={LifeBuoy}>Ajuda</Item>
          </nav>
          {c && (
            <p className="mt-3 px-3 text-sm leading-snug text-[#b5c8d9]">
              Gasto do mês: {usd(c.gasto_do_mes_usd)}
              {c.preferencias.teto_mensal_usd > 0 && <> de {usd(c.preferencias.teto_mensal_usd)}</>}
            </p>
          )}
        </div>
      </aside>
      <main id="conteudo" className="min-w-0 flex-1 px-5 pt-7 pb-14 lg:px-9 lg:pb-7">
        <div className={local.pathname.includes("/revisao/") ? "" : "mx-auto max-w-6xl"}>
          <ForaDoAr />
          <NaoGravadas />
          {c?.sumiria_com_o_conteiner && (
            <Aviso tom="erro" titulo="Seus dados vão sumir quando o contêiner for recriado" className="mb-6">
              Nenhuma pasta do computador está ligada a /dados. Pare o Verum e use o compose.yaml do projeto, ou acrescente <code>-v ./verum-dados:/dados</code>.
            </Aviso>
          )}
          {c?.aviso && <Aviso tom="aviso" titulo="Atenção aos seus dados" className="mb-6">{c.aviso}</Aviso>}
          <Outlet />
        </div>
      </main>
      {passeio && <Passeio key={local.pathname} nome={passeio} />}
      <NovoTema aberto={criando} aoFechar={() => setCriando(false)} />
    </div>
  );
}
