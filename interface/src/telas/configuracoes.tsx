import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, KeyRound, RotateCcw, Upload } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { api, impede, type Armazenamento, type Configuracoes as Dados, type Diagnostico, type Preco, type Preferencias, type Provedor, type Tema } from "@/lib/api";
import { bytes, dataHora, lerNumero, plural, usd, valorEmTexto } from "@/lib/formato";
import { Aviso, Botao, Cabecalho, Campo, Carregando, Dialogo, Erro } from "@/partes/basicos";

function Secao({ titulo, passeio, descricao, children }: { titulo: string; passeio?: string; descricao?: string; children: ReactNode }) {
  return (
    <section className="mb-8 grid gap-x-8 gap-y-3 lg:grid-cols-[15rem_minmax(0,1fr)]" aria-label={titulo} data-passeio={passeio}>
      <div><h2 className="text-lg">{titulo}</h2>{descricao && <p className="text-sm text-suave">{descricao}</p>}</div>
      <div className="cartao p-5">{children}</div>
    </section>
  );
}

const ONDE: Record<string, string> = {
  openai: "https://platform.openai.com/api-keys", anthropic: "https://platform.claude.com/settings/keys", gemini: "https://aistudio.google.com/apikey",
};

function Chave({ p }: { p: Provedor }) {
  const qc = useQueryClient();
  const c = p.chave!;
  const [editando, setEditando] = useState(false);
  const [chave, setChave] = useState("");
  const [url, setUrl] = useState(c.url || "http://host.docker.internal:11434/v1");
  const local = p.id === "compativel";
  const testar = useMutation({ mutationFn: () => api<{ ok: boolean; mensagem: string; modelos: string[] }>(`/chaves/${p.id}/testar`, { metodo: "POST" }) });
  const guardar = useMutation({
    mutationFn: () => api(`/chaves/${p.id}`, { metodo: "PUT", corpo: { chave, url: local ? url : "" } }),
    onSuccess: async () => { setChave(""); setEditando(false); await qc.invalidateQueries({ queryKey: ["config"] }); testar.mutate(); },
  });
  const apagar = useMutation({ mutationFn: () => api(`/chaves/${p.id}`, { metodo: "DELETE" }), onSuccess: () => { testar.reset(); void qc.invalidateQueries({ queryKey: ["config"] }); } });
  return (
    <li className="py-4 first:pt-0 last:pb-0" data-provedor={p.id}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base">{p.nome}</h3>
          <p className="text-sm text-suave">
            {!c.configurada ? "Sem chave" : local ? c.url : <>Chave terminada em <strong>{c.final || "…"}</strong></>}
            {c.origem === "ambiente" && ` · vem da variável ${local ? "VERUM_COMPATIVEL_URL" : c.variavel}`}
          </p>
        </div>
        <div className="flex gap-2">
          {c.configurada && <Botao pequeno ocupado={testar.isPending} onClick={() => testar.mutate()}>Testar</Botao>}
          {c.origem !== "ambiente" && <Botao pequeno onClick={() => setEditando(!editando)}>{c.configurada ? "Trocar" : "Configurar"}</Botao>}
          {c.origem === "arquivo" && <Botao pequeno estilo="perigo" ocupado={apagar.isPending} onClick={() => apagar.mutate()}>Apagar</Botao>}
        </div>
      </div>
      {editando && (
        <form className="mt-3 space-y-3 rounded-lg bg-fundo p-4" autoComplete="off" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
          {local && <Campo rotulo="Endereço" dica="Termina em /v1. No Docker, o seu computador se chama host.docker.internal. Ollama: porta 11434. LM Studio: porta 1234.">{(id, d) => <input id={id} aria-describedby={d} type="url" className="campo" value={url} onChange={(e) => setUrl(e.target.value)} required />}</Campo>}
          <Campo rotulo={local ? "Chave (se o servidor pedir)" : "Chave de API"} dica={ONDE[p.id] ? <>Crie em <a className="text-azul-700 underline" target="_blank" rel="noreferrer" href={ONDE[p.id]}>{ONDE[p.id]!.replace("https://", "")}</a>. Ela fica só neste computador, fora da pasta de dados.</> : undefined}>
            {(id, d) => <input id={id} aria-describedby={d} type="password" autoComplete="off" className="campo" value={chave} onChange={(e) => setChave(e.target.value)} required={!local} />}
          </Campo>
          <Erro erro={guardar.error} />
          <Botao type="submit" estilo="principal" pequeno ocupado={guardar.isPending}><KeyRound className="size-4" aria-hidden />Guardar e testar</Botao>
        </form>
      )}
      {testar.data && (testar.data.ok
        ? <Aviso tom="certo" className="mt-3">Funcionando. {plural(testar.data.modelos.length, "modelo disponível", "modelos disponíveis")}.</Aviso>
        : <Aviso tom="erro" className="mt-3">{testar.data.mensagem}</Aviso>)}
      <Erro erro={testar.error ?? apagar.error} />
    </li>
  );
}

function ModeloPadrao({ d, salvo, aoSalvar }: { d: Dados; salvo: boolean; aoSalvar: (v: boolean) => void }) {
  const qc = useQueryClient();
  const p = d.preferencias;
  const [provedor, setProvedor] = useState(p.provedor);
  const [digitado, setModelo] = useState(p.modelo);
  const modelo = digitado.trimEnd();
  const [esforco, setEsforco] = useState(p.esforco);
  const [preco, setPreco] = useState<{ entrada: string; saida: string } | null>(null);
  const [janela, setJanela] = useState("");
  const x = d.provedores.find((v) => v.id === provedor);
  const conhecido = x?.modelos.find((m) => m.id === modelo);
  const chave = `${provedor}:${modelo}`;
  const precoAtual = p.precos[chave];
  const [parado, setParado] = useState(modelo);
  useEffect(() => { const t = setTimeout(() => setParado(modelo), 600); return () => clearTimeout(t); }, [modelo]);
  // modelo novo: o servidor procura nas tabelas públicas, e só depois que a pessoa para de digitar
  const buscavel = !!modelo && !conhecido && !!x?.fonte_dos_precos;
  const busca = useQuery({ queryKey: ["preco", provedor, parado], queryFn: () => api<Preco>(`/precos?${new URLSearchParams({ provedor, modelo: parado })}`), enabled: buscavel && parado === modelo, staleTime: 600_000 });
  const procurando = buscavel && (parado !== modelo || busca.isFetching);
  const publico = buscavel && !procurando && busca.data?.entrada_usd != null ? busca.data : null;
  const lista = useQuery({ queryKey: ["modelos", provedor], queryFn: () => api<{ modelos: string[] }>(`/chaves/${provedor}/testar`, { metodo: "POST" }), enabled: !!x?.disponivel && provedor !== "demo", staleTime: 600_000 });
  const salvar = useMutation({
    mutationFn: () => {
      const corpo: Partial<Preferencias> = { provedor, modelo, esforco };
      if (preco) {
        const { [chave]: _antigo, ...outros } = p.precos;
        const [entrada, saida] = [lerNumero(preco.entrada), lerNumero(preco.saida)];
        // igual ao da tabela não vira preço fixo: a tabela sabe das faixas e das mudanças de data
        const tabela = conhecido ?? publico;
        const daTabela = tabela && entrada === tabela.entrada_usd && saida === tabela.saida_usd;
        if (daTabela || (!preco.entrada.trim() && !preco.saida.trim())) corpo.precos = outros;
        else if (entrada === null || saida === null) throw new Error("Informe os dois preços, de entrada e de saída, como 0,25. Deixe os dois em branco para voltar ao preço conhecido.");
        else corpo.precos = { ...outros, [chave]: { entrada, saida } };
      }
      if (janela) corpo.janelas = { ...p.janelas, [chave]: Number(janela) };
      return api("/configuracoes", { metodo: "PATCH", corpo });
    },
    onSuccess: () => { setPreco(null); setJanela(""); aoSalvar(true); void qc.invalidateQueries(); },
  });
  const daConta = lista.data?.modelos ?? [];
  const foraDaConta = !!modelo && !conhecido && daConta.length > 0 && !daConta.includes(modelo);
  const sugestoes = [...new Set([...(x?.modelos.map((m) => m.id) ?? []), ...daConta])];
  return (
    <form className="space-y-4" onChange={() => aoSalvar(false)} onSubmit={(e) => { e.preventDefault(); salvar.mutate(); }}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Campo rotulo="Provedor">{(id) => <select id={id} className="campo" value={provedor} onChange={(e) => { setProvedor(e.target.value); setModelo(d.provedores.find((v) => v.id === e.target.value)?.modelos[0]?.id ?? ""); setPreco(null); }}>
          {!provedor && <option value="">Escolha</option>}{d.provedores.map((v) => <option key={v.id} value={v.id} disabled={!v.disponivel}>{v.nome}{v.disponivel ? "" : " (sem chave)"}</option>)}</select>}</Campo>
        <Campo rotulo="Modelo" dica={conhecido?.dica ?? (foraDaConta ? "Este nome não está entre os modelos da sua conta. Confira na lista do campo." : undefined)}>
          {(id, dica) => <><input id={id} aria-describedby={dica} list="modelos" className="campo" value={digitado} onChange={(e) => { setModelo(e.target.value.trimStart().replace(/\s+(?=\S)/g, "-")); setPreco(null); }} required /><datalist id="modelos">{sugestoes.map((m) => <option key={m} value={m} />)}</datalist></>}</Campo>
      </div>
      <Campo rotulo="Esforço de raciocínio" dica="Mais esforço custa mais e demora mais. Baixo resolve a maioria das extrações.">
        {(id, dica) => <select id={id} aria-describedby={dica} className="campo sm:w-1/2" value={esforco} onChange={(e) => setEsforco(e.target.value)}><option value="low">Baixo</option><option value="medium">Médio</option><option value="high">Alto</option><option value="">Deixar com o modelo</option></select>}
      </Campo>
      {modelo && provedor !== "demo" && (
        <div className="rounded-lg bg-fundo px-4 py-3 text-sm">
          {precoAtual ? <p>Preço informado por você: {usd(precoAtual.entrada)} de entrada e {usd(precoAtual.saida)} de saída, por milhão de tokens.</p>
            : conhecido?.entrada_usd != null ? <p>Preço: {usd(conhecido.entrada_usd)} de entrada e {usd(conhecido.saida_usd)} de saída, por milhão de tokens. Conferido em {d.precos_conferidos_em.split("-").reverse().join("/")} na <a className="text-azul-700 underline" href={x?.fonte_dos_precos} target="_blank" rel="noreferrer">página oficial</a>. Documentos muito longos podem ter preço maior.</p>
            : procurando ? <p role="status">Procurando o preço…</p>
            : publico ? <p>Preço: {usd(publico.entrada_usd)} de entrada e {usd(publico.saida_usd)} de saída, por milhão de tokens. Encontrado na tabela pública {publico.fonte}, em {publico.conferido_em.split("-").reverse().join("/")}. Confira na <a className="text-azul-700 underline" href={x?.fonte_dos_precos} target="_blank" rel="noreferrer">página oficial</a>.</p>
            : <p>Não achei o preço deste modelo. Sem ele, o custo não aparece e o teto mensal não funciona.</p>}
          {preco ? <div className="mt-3 flex flex-wrap items-end gap-3">
            <label>Entrada (US$)<input className="campo w-28" inputMode="decimal" value={preco.entrada} onChange={(e) => setPreco({ ...preco, entrada: e.target.value })} /></label>
            <label>Saída (US$)<input className="campo w-28" inputMode="decimal" value={preco.saida} onChange={(e) => setPreco({ ...preco, saida: e.target.value })} /></label>
            <label>Janela (tokens)<input className="campo w-32" inputMode="numeric" placeholder={String(p.janelas[chave] ?? conhecido?.janela ?? publico?.janela ?? "automática")} value={janela} onChange={(e) => setJanela(e.target.value.replace(/\D/g, ""))} /></label>
          </div> : <button type="button" className="mt-1 text-azul-700 underline" onClick={() => setPreco({ entrada: valorEmTexto(precoAtual?.entrada ?? (conhecido ?? publico)?.entrada_usd), saida: valorEmTexto(precoAtual?.saida ?? (conhecido ?? publico)?.saida_usd) })}>Corrigir preço ou janela</button>}
        </div>
      )}
      <Erro erro={salvar.error} />
      <div className="flex items-center gap-3"><Botao type="submit" estilo="principal" ocupado={salvar.isPending} disabled={!provedor || !modelo}>Salvar modelo</Botao>{salvo && <span role="status" className="flex items-center gap-1 text-certo"><CheckCircle2 className="size-4" aria-hidden />Salvo</span>}</div>
    </form>
  );
}

const ENVIOS: { id: Preferencias["envio"]; nome: string; dica: string }[] = [
  { id: "texto", nome: "Só o texto, com OCR", dica: "O texto é lido no seu computador, e o OCR reconhece as páginas digitalizadas. O PDF não sai daqui. É o único modo que serve para qualquer modelo." },
  { id: "digitalizados", nome: "PDF original nos digitalizados, sem OCR", dica: "Quem lê a imagem é o modelo. Costuma acertar mais em cópia ruim, carimbo e manuscrito. Os PDFs que já têm texto seguem como texto." },
  { id: "original", nome: "PDF original em todos", dica: "Para quando tabelas, figuras ou a posição na página importam. Costuma custar mais." },
];

function Leitura({ d }: { d: Dados }) {
  const qc = useQueryClient();
  const salvar = useMutation({ mutationFn: (envio: Preferencias["envio"]) => api("/configuracoes", { metodo: "PATCH", corpo: { envio } }), onSuccess: () => qc.invalidateQueries(), onError: () => setAtual(d.preferencias.envio) });
  const [atual, setAtual] = useState(d.preferencias.envio);
  return (
    <fieldset>
      <legend className="mb-3">O que o modelo recebe de cada documento</legend>
      <div className="space-y-3">{ENVIOS.map((e) => (
        <label key={e.id} className="flex cursor-pointer gap-3">
          <input type="radio" name="envio" className="mt-1.5 shrink-0 self-start" checked={atual === e.id} onChange={() => { setAtual(e.id); salvar.mutate(e.id); }} aria-describedby={`envio-${e.id}`} />
          <span><strong className="font-medium">{e.nome}</strong><br /><span id={`envio-${e.id}`} className="text-sm text-suave">{e.dica}</span></span>
        </label>))}</div>
      {atual !== "texto" && <p className="mt-3 text-sm text-suave">O modelo precisa aceitar PDF. Cada arquivo pode ter até 45 MB. Em página que é só imagem, o trecho citado não fica marcado: confira olhando a página.</p>}
      {salvar.isSuccess && <p role="status" className="mt-3 flex items-center gap-1 text-certo"><CheckCircle2 className="size-4" aria-hidden />Salvo. Vale para as próximas extrações.</p>}
      <Erro erro={salvar.error} />
    </fieldset>
  );
}

function Limites({ d }: { d: Dados }) {
  const qc = useQueryClient();
  const [teto, setTeto] = useState(valorEmTexto(d.preferencias.teto_mensal_usd));
  const [paralelo, setParalelo] = useState(String(d.preferencias.paralelismo));
  const salvar = useMutation({ mutationFn: async () => {
    const valor = lerNumero(teto);
    if (valor === null) throw new Error("Não entendi o teto. Escreva um número, como 50 ou 1.000,50. Zero desliga.");
    await api("/configuracoes", { metodo: "PATCH", corpo: { teto_mensal_usd: valor, paralelismo: Number(paralelo) } });
  }, onSuccess: () => qc.invalidateQueries({ queryKey: ["config"] }) });
  return (
    <form className="space-y-4" onChange={() => salvar.reset()} onSubmit={(e) => { e.preventDefault(); salvar.mutate(); }}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Campo rotulo="Teto mensal (US$)" dica={<>Ao chegar nele, a extração para. Zero desliga. Gasto deste mês: {usd(d.gasto_do_mes_usd)}.</>}>{(id, dica) => <input id={id} aria-describedby={dica} className="campo" inputMode="decimal" value={teto} onChange={(e) => setTeto(e.target.value)} required />}</Campo>
        <Campo rotulo="Documentos ao mesmo tempo" dica="De 1 a 16. Diminua se o provedor reclamar do ritmo.">{(id, dica) => <input id={id} aria-describedby={dica} className="campo" type="number" min={1} max={16} value={paralelo} onChange={(e) => setParalelo(e.target.value)} required />}</Campo>
      </div>
      <Erro erro={salvar.error} />
      <div className="flex items-center gap-3"><Botao type="submit" ocupado={salvar.isPending}>Salvar limites</Botao>{salvar.isSuccess && <span role="status" className="text-certo">Salvo</span>}</div>
    </form>
  );
}

const MOTIVOS: Record<string, string> = { diaria: "automática", manual: "feita por você", atualizacao: "antes de atualizar", restauracao: "antes de restaurar" };

function Dados_() {
  const qc = useQueryClient();
  const { data: a, error } = useQuery({ queryKey: ["armazenamento"], queryFn: () => api<Armazenamento>("/armazenamento") });
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [voltar, setVoltar] = useState<string | null>(null);
  const copiar = useMutation({ mutationFn: () => api("/armazenamento/copias", { metodo: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["armazenamento"] }) });
  const restaurar = useMutation({
    mutationFn: () => {
      if (voltar) return api<{ documentos: number }>(`/armazenamento/copias/${voltar}/restaurar`, { metodo: "POST" });
      const form = new FormData(); form.append("arquivo", arquivo!);
      return api<{ documentos: number; guardado_em?: string }>("/armazenamento/restaurar", { form });
    },
    onSettled: () => {
      setArquivo(null); setVoltar(null);
      // os números dos temas e documentos se repetem entre um banco e outro: nada do anterior serve
      qc.removeQueries({ type: "inactive" });
      void qc.invalidateQueries();
    },
  });
  if (impede({ data: a, error })) return <Erro erro={error} />;
  if (!a) return <Carregando />;
  return (
    <div className="space-y-5">
      <p>Tudo fica em <code className="rounded bg-fundo px-1.5 py-0.5 text-sm break-all">{a.pasta}</code>{a.no_docker && <>, que no seu computador é a pasta <strong>verum-dados</strong>, ao lado do compose.yaml</>}. Recriar ou atualizar o contêiner não mexe nela.</p>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {[["Documentos", a.documentos], ["Banco de dados", a.banco], ["Cópias", a.copias], ["Livre no disco", a.disco_livre]].map(([r, v]) => <div key={r}><dt className="text-sm text-suave">{r}</dt><dd className="font-titulo text-xl text-marinho">{bytes(v as number)}</dd></div>)}
      </dl>
      <div className="flex flex-wrap gap-2">
        <a href="/api/armazenamento/copia.zip" download className="inline-flex items-center gap-2 rounded-lg border border-marinho bg-marinho px-4 py-2 font-medium text-white hover:bg-marinho-claro"><Download className="size-4" aria-hidden />Baixar cópia completa</a>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#b9c5d1] px-4 py-2 font-medium text-marinho hover:bg-azul-50 has-focus-visible:outline-2"><Upload className="size-4" aria-hidden />Restaurar de um arquivo
          <input type="file" accept=".zip" className="sr-only" onChange={(e) => { restaurar.reset(); setArquivo(e.target.files?.[0] ?? null); e.target.value = ""; }} /></label>
      </div>
      <p className="text-sm text-suave">A cópia completa leva o banco, os PDFs e os textos. As chaves de API não vão junto.</p>
      {restaurar.isSuccess && <Aviso tom="certo" titulo="Cópia restaurada">{plural(restaurar.data.documentos, "documento", "documentos")}. O que havia antes foi guardado na pasta copias.</Aviso>}
      <Erro erro={restaurar.error ?? copiar.error} />
      <div>
        <div className="mb-1 flex items-center justify-between"><h3 className="text-base">Cópias do banco</h3><Botao pequeno ocupado={copiar.isPending} onClick={() => copiar.mutate()}>Fazer uma agora</Botao></div>
        <p className="mb-2 text-sm text-suave">Uma por dia, automática. Guardam dicionários, extrações e revisões, sem os PDFs.</p>
        {a.copias_automaticas.length ? <ul className="max-h-56 divide-y divide-linha overflow-auto rounded-lg border border-linha">{a.copias_automaticas.map((c) => (
          <li key={c.nome} className="flex items-center justify-between gap-3 px-3 py-2 text-sm"><span>{dataHora(c.criada_em)} <span className="text-suave">· {MOTIVOS[c.motivo] ?? c.motivo} · {bytes(c.tamanho)}</span></span><Botao pequeno estilo="leve" onClick={() => { restaurar.reset(); setVoltar(c.nome); }}><RotateCcw className="size-3.5" aria-hidden />Voltar a esta</Botao></li>))}</ul>
          : <p className="text-sm text-suave">Nenhuma ainda.</p>}
      </div>
      <Dialogo aberto={!!arquivo || !!voltar} titulo="Trocar os dados atuais?" aoFechar={() => { setArquivo(null); setVoltar(null); }}>
        <p>{arquivo ? <>Tudo que está no Verum agora será trocado pelo conteúdo de <strong>{arquivo.name}</strong>.</> : "Dicionários, extrações e revisões voltam a ser como eram nesta cópia. Documentos enviados depois dela saem da lista."} O estado atual fica guardado na pasta copias.</p>
        <div className="mt-6 flex justify-end gap-2"><Botao onClick={() => { setArquivo(null); setVoltar(null); }}>Cancelar</Botao><Botao estilo="perigo" ocupado={restaurar.isPending} onClick={() => restaurar.mutate()}>Trocar os dados</Botao></div>
      </Dialogo>
    </div>
  );
}

function Saude() {
  const { data, error, refetch, isFetching } = useQuery({ queryKey: ["diagnostico"], queryFn: () => api<Diagnostico>("/diagnostico") });
  if (impede({ data, error })) return <Erro erro={error} />;
  if (!data) return <Carregando />;
  const cor = { ok: "bg-certo", aviso: "bg-laranja", erro: "bg-perigo" };
  const nome = { ok: "Certo", aviso: "Atenção", erro: "Problema" };
  return <><ul className="space-y-2.5">{data.itens.map((i) => <li key={i.nome} className="flex gap-3"><span className={`mt-1.5 size-2.5 shrink-0 rounded-full ${cor[i.estado]}`} role="img" aria-label={nome[i.estado]} /><p><strong className="font-medium">{i.nome}</strong><br /><span className="text-sm break-all text-suave">{i.detalhe}</span></p></li>)}</ul>
    <Botao pequeno className="mt-4" ocupado={isFetching} onClick={() => refetch()}>Conferir de novo</Botao></>;
}

function Temas() {
  const qc = useQueryClient();
  const ir = useNavigate();
  const { tema: aberto } = useParams();
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  const [apagando, setApagando] = useState<Tema | null>(null);
  const [confirma, setConfirma] = useState("");
  const renomear = useMutation({ mutationFn: (t: { id: number; nome: string }) => api(`/temas/${t.id}`, { metodo: "PATCH", corpo: { nome: t.nome } }), onSuccess: () => qc.invalidateQueries() });
  const apagar = useMutation({ mutationFn: (t: Tema) => api(`/temas/${t.id}`, { metodo: "DELETE" }), onSuccess: async (_r, t) => { setApagando(null); await qc.invalidateQueries(); if (aberto === String(t.id)) ir("/"); } });
  return (
    <>
      <ul className="divide-y divide-linha">{temas.data?.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center gap-3 py-2 first:pt-0 last:pb-0">
          <input aria-label={`Nome do tema ${t.nome}`} className="campo min-w-48 flex-1" defaultValue={t.nome} onBlur={(e) => { const nome = e.target.value.trim(); if (nome && nome !== t.nome) renomear.mutate({ id: t.id, nome }); else e.target.value = t.nome; }} />
          <span className="text-sm text-suave">{plural(t.documentos, "documento", "documentos")}</span>
          <Botao pequeno estilo="perigo" onClick={() => { setConfirma(""); setApagando(t); }}>Excluir</Botao>
        </li>))}</ul>
      <Erro erro={renomear.error ?? apagar.error} />
      <Dialogo aberto={!!apagando} titulo="Excluir o tema?" aoFechar={() => setApagando(null)}>
        <p className="mb-4">Vão embora o dicionário, {plural(apagando?.documentos ?? 0, "documento", "documentos")}, as extrações e as revisões. Os PDFs ficam 30 dias na lixeira.</p>
        <Campo rotulo={`Para confirmar, digite: ${apagando?.nome ?? ""}`}>{(id) => <input id={id} className="campo" value={confirma} onChange={(e) => setConfirma(e.target.value)} />}</Campo>
        <div className="mt-6 flex justify-end gap-2"><Botao onClick={() => setApagando(null)}>Cancelar</Botao><Botao estilo="perigo" disabled={confirma !== apagando?.nome} ocupado={apagar.isPending} onClick={() => apagar.mutate(apagando!)}>Excluir tema</Botao></div>
      </Dialogo>
    </>
  );
}

export function Configuracoes() {
  // Fica aqui porque o formulário renasce quando o modelo salvo muda, e o aviso sumiria com ele.
  const [salvo, setSalvo] = useState(false);
  const { data: d, error } = useQuery({ queryKey: ["config"], queryFn: () => api<Dados>("/configuracoes") });
  if (impede({ data: d, error })) return <Erro erro={error} />;
  if (!d) return <Carregando />;
  return (
    <>
      <Cabecalho titulo="Configurações" />
      <Secao titulo="Chaves de API" passeio="chaves" descricao="Você usa a sua própria conta e paga direto ao provedor."><ul className="divide-y divide-linha">{d.provedores.filter((p) => p.chave).map((p) => <Chave key={p.id} p={p} />)}</ul></Secao>
      <Secao titulo="Modelo padrão" passeio="modelo" descricao="Usado nas extrações, na montagem do dicionário e nas regras."><ModeloPadrao key={`${d.preferencias.provedor}:${d.preferencias.modelo}`} d={d} salvo={salvo} aoSalvar={setSalvo} /></Secao>
      <Secao titulo="Leitura dos documentos" passeio="leitura" descricao="Com OCR ou com o arquivo original."><Leitura d={d} /></Secao>
      <Secao titulo="Limites" passeio="limites"><Limites d={d} /></Secao>
      <Secao titulo="Armazenamento" passeio="armazenamento" descricao="Onde estão os seus dados e como não perdê-los."><Dados_ /></Secao>
      {d.temas > 0 && <Secao titulo="Temas"><Temas /></Secao>}
      <Secao titulo="Diagnóstico" descricao={`Verum AI ${d.versao}`}><Saude /></Secao>
    </>
  );
}
