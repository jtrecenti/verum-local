import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, impede, type Painel as Dados, type Situacao, type Tema, type Versao } from "@/lib/api";
import { numero, pct, plural, rotulo, usd } from "@/lib/formato";
import { Cabecalho, Carregando, Erro, Vazio } from "@/partes/basicos";
import { SITUACOES } from "@/partes/situacao";

/** Aqui a pergunta é o que já foi conferido; na lista de documentos, o que já foi processado. */
const nomeNoPainel = (s: Situacao) => (s === "extraido" ? "Não revisado" : SITUACOES[s].nome);

const nomeDe = (v: { chave: string; titulo: string }) => v.titulo || rotulo(v.chave.split(".").at(-1)!);

const CORES: Record<string, { nome: string; cor: string; sinal: string }> = {
  correto: { nome: "Correto", cor: "bg-[#2f9a60] text-white", sinal: "✓" },
  parcial: { nome: "Parcial", cor: "bg-[#f2b95c] text-[#4f2c00]", sinal: "~" },
  incorreto: { nome: "Incorreto", cor: "bg-[#c74318] text-white", sinal: "✕" },
  sem_avaliacao: { nome: "Não revisado", cor: "bg-[#cbdbe8]", sinal: "" },
  vazio: { nome: "Não encontrado", cor: "border border-[#d5dde5] bg-white", sinal: "" },
};

function Passos({ d, tema, base }: { d: Dados; tema: Tema; base: string }) {
  const s = d.situacoes;
  const extraidos = (s.extraido ?? 0) + (s.em_revisao ?? 0) + (s.revisado ?? 0);
  const faltaRevisar = (s.extraido ?? 0) + (s.em_revisao ?? 0);
  const proximo = !tema.dicionario_ativo ? { t: "Monte o dicionário", d: "Defina o que quer saber de cada documento.", para: "/dicionario", b: "Abrir dicionário" }
    : !d.documentos ? { t: "Envie os documentos", d: "Arraste os PDFs para a tela Documentos.", para: "/documentos", b: "Enviar PDFs" }
    : s.aguardando ? { t: `Extraia os dados de ${plural(s.aguardando, "documento", "documentos")}`, d: "O texto já foi lido. Falta o modelo preencher o dicionário.", para: "/documentos", b: "Ir para Documentos" }
    : faltaRevisar ? { t: `${plural(faltaRevisar, "documento não revisado", "documentos não revisados")}`, d: "Os dados já podem ser exportados. Revisar, nem que seja uma amostra, corrige os erros e mede o acerto do modelo.", para: "/revisao", b: "Revisar" }
    : extraidos ? { t: "Tudo revisado", d: "Os dados estão prontos para a planilha.", para: "/exportar", b: "Exportar" } : null;
  if (!proximo) return null;
  return (
    <section data-passeio="proximo" className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-xl bg-marinho px-6 py-5 text-white">
      <div><h2 className="text-lg text-white">{proximo.t}</h2><p className="text-[#cddbe8]">{proximo.d}</p></div>
      <Link to={base + proximo.para} className="rounded-lg bg-white px-4 py-2 font-medium text-marinho hover:bg-azul-100">{proximo.b}</Link>
    </section>
  );
}

export function Painel() {
  const { tema } = useParams();
  const [versao, setVersao] = useState("");
  const base = `/temas/${tema}`;
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  const versoes = useQuery({ queryKey: ["versoes", tema], queryFn: () => api<Versao[]>(`/temas/${tema}/dicionarios`) });
  const { data: d, error } = useQuery({
    queryKey: ["painel", tema, versao], queryFn: () => api<Dados>(`/temas/${tema}/painel${versao ? `?dicionario_id=${versao}` : ""}`),
    placeholderData: (a) => a, refetchInterval: (q) => (q.state.data?.situacoes.extraindo || q.state.data?.situacoes.lendo ? 2000 : false),
  });
  const atual = temas.data?.find((t) => String(t.id) === tema);
  if (impede({ data: d, error })) return <Erro erro={error} />;
  if (temas.data && !atual) return <Vazio titulo="Este tema não existe mais" />;
  if (!d || !atual) return <Carregando />;
  const soma = (k: "correto" | "parcial" | "incorreto") => d.variaveis.reduce((n, v) => n + v[k], 0);
  const avaliadas = soma("correto") + soma("parcial") + soma("incorreto");
  const ordenadas = [...d.variaveis].map((v) => ({ ...v, n: v.correto + v.parcial + v.incorreto })).sort((a, b) => (a.n ? a.correto / a.n : 2) - (b.n ? b.correto / b.n : 2));
  const comExtracoes = versoes.data?.filter((v) => v.extracoes) ?? [];
  const numeros = [
    { n: numero(d.documentos), r: "Documentos", d: plural(d.paginas, "página", "páginas") },
    { n: numero((d.situacoes.extraido ?? 0) + (d.situacoes.em_revisao ?? 0) + (d.situacoes.revisado ?? 0)), r: "Processados", d: d.situacoes.erro ? `${d.situacoes.erro} com erro` : "sem erros" },
    { n: numero(d.situacoes.revisado ?? 0), r: "Revisados", d: plural(avaliadas, "variável avaliada", "variáveis avaliadas") },
    { n: pct(soma("correto"), avaliadas), r: "Acerto do modelo", d: avaliadas ? "nas variáveis avaliadas" : "aparece depois da revisão" },
    { n: usd(d.custo_usd), r: "Custo deste tema", d: "todas as extrações" },
  ];
  return (
    <>
      <Cabecalho titulo={atual.nome} descricao={atual.descricao || undefined}>
        {comExtracoes.length > 1 && <select aria-label="Versão do dicionário" className="campo w-auto" value={versao} onChange={(e) => setVersao(e.target.value)}>
          <option value="">Última extração de cada documento</option>{comExtracoes.map((v) => <option key={v.id} value={v.id}>Só a versão {v.numero}</option>)}</select>}
      </Cabecalho>
      <Passos d={d} tema={atual} base={base} />
      <dl data-passeio="numeros" className="cartao mb-6 grid grid-cols-2 divide-linha md:grid-cols-5 md:divide-x">
        {numeros.map((x) => <div key={x.r} className="px-5 py-4"><dt className="text-sm text-suave">{x.r}</dt><dd><span className="block font-titulo text-2xl whitespace-nowrap text-marinho">{x.n}</span><span className="text-sm text-suave">{x.d}</span></dd></div>)}
      </dl>
      {d.documentos > 0 && (
        <p className="mb-6 flex flex-wrap gap-x-5 gap-y-1 text-sm">{(Object.keys(SITUACOES) as Situacao[]).filter((s) => d.situacoes[s]).map((s) => <span key={s}>{nomeNoPainel(s)}: <strong>{d.situacoes[s]}</strong></span>)}</p>
      )}
      {d.variaveis.length > 0 && <>
        <section data-passeio="acerto" className="cartao mb-6 overflow-hidden">
          <div className="px-5 pt-5 pb-3"><h2 className="text-lg">Acerto por variável</h2><p className="text-sm text-suave">As que mais erram vêm primeiro: são as instruções a melhorar no dicionário.</p></div>
          <div className="max-h-[32rem] overflow-auto" tabIndex={0} role="region" aria-label="Tabela de acerto por variável">
            <table className="w-full min-w-[40rem] text-left">
              <thead className="sticky top-0 bg-white text-sm text-suave"><tr className="border-b border-linha"><th className="px-5 py-2 font-medium">Variável</th><th className="w-2/5 px-3 font-medium">Avaliações</th><th className="px-3 text-right font-medium">Acerto</th><th className="px-5 text-right font-medium">Preenchidas</th></tr></thead>
              <tbody className="divide-y divide-linha">
                {ordenadas.map((v) => (
                  <tr key={v.chave}>
                    <th scope="row" className="px-5 py-2 font-normal"><span className="font-medium">{nomeDe(v)}</span> <span className="text-sm text-suave">{v.chave.split(".").slice(0, -1).map(rotulo).join(" › ")}</span></th>
                    <td className="px-3">
                      {v.n ? <div className="flex h-4 gap-0.5 overflow-hidden rounded" role="img" aria-label={`${v.correto} corretas, ${v.parcial} parciais, ${v.incorreto} incorretas`}>
                        {(["correto", "parcial", "incorreto"] as const).filter((k) => v[k]).map((k) => <div key={k} title={`${CORES[k]!.nome}: ${v[k]}`} className={CORES[k]!.cor} style={{ width: `${(100 * v[k]) / v.n}%` }} />)}
                      </div> : <span className="text-sm text-suave">sem avaliação</span>}
                    </td>
                    <td className="px-3 text-right tabular-nums">{pct(v.correto, v.n)}{v.n > 0 && <span className="text-sm text-suave"> de {v.n}</span>}</td>
                    <td className="px-5 text-right text-suave tabular-nums">{pct(v.preenchidas, v.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        {d.comparacao.length > 1 && (
          <section className="cartao mb-6 overflow-x-auto">
            <div className="px-5 pt-5 pb-3"><h2 className="text-lg">Versões e modelos</h2><p className="text-sm text-suave">Compare só quando os documentos avaliados forem os mesmos.</p></div>
            <table className="w-full text-left"><thead className="text-sm text-suave"><tr className="border-b border-linha"><th className="px-5 py-2 font-medium">Dicionário</th><th className="px-3 font-medium">Modelo</th><th className="px-3 text-right font-medium">Documentos</th><th className="px-3 text-right font-medium">Avaliadas</th><th className="px-5 text-right font-medium">Acerto</th></tr></thead>
              <tbody className="divide-y divide-linha">{d.comparacao.map((c) => <tr key={`${c.versao}${c.modelo}${c.enviado}`}><td className="px-5 py-2">Versão {c.versao}</td><td className="px-3">{c.modelo}{c.enviado === "original" && <span className="text-suave"> · PDF original</span>}</td><td className="px-3 text-right">{c.documentos}</td><td className="px-3 text-right">{c.avaliadas}</td><td className="px-5 text-right font-medium">{pct(c.corretas, c.avaliadas)}</td></tr>)}</tbody></table>
          </section>
        )}
        <section data-passeio="mapa" className="cartao p-5">
          <h2 className="text-lg">Mapa dos documentos</h2>
          <div className="mt-1 mb-4 flex flex-wrap gap-x-4 gap-y-1 text-sm">{Object.values(CORES).map((c) => <span key={c.nome} className="flex items-center gap-1.5"><span className={`grid size-4 place-items-center rounded-sm text-[10px] ${c.cor}`} aria-hidden>{c.sinal}</span>{c.nome}</span>)}</div>
          <div className="relative overflow-x-auto" tabIndex={0} role="region" aria-label="Mapa dos documentos">
            <table className="border-separate border-spacing-[3px]">
              <thead><tr><th /><>{d.variaveis.map((v) => <th key={v.chave} className="h-36 align-bottom" scope="col"><span className="block max-h-36 w-5 rotate-180 truncate text-left text-xs font-normal text-suave [writing-mode:vertical-rl]" title={v.chave}>{nomeDe(v)}</span></th>)}</></tr></thead>
              <tbody>{d.mapa.map((m) => (
                <tr key={m.documento_id}>
                  <th scope="row" className="max-w-56 truncate pr-2 text-left text-sm font-normal"><Link className="text-azul-700 hover:underline" to={`${base}/revisao/${m.documento_id}`}>{m.nome}</Link></th>
                  {d.variaveis.map((v) => { const c = CORES[m.celulas[v.chave] ?? "vazio"]!; return <td key={v.chave} title={`${nomeDe(v)}: ${c.nome}`} className={`size-5 rounded-sm text-center text-[11px] leading-none ${c.cor}`}><span className="sr-only">{c.nome}</span><span aria-hidden>{c.sinal}</span></td>; })}
                </tr>))}
              </tbody>
            </table>
          </div>
          {d.documentos > 200 && <p className="mt-3 text-sm text-suave">Mostrando os primeiros 200 documentos.</p>}
        </section>
      </>}
    </>
  );
}
