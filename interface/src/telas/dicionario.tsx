import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, ChevronUp, Code2, Download, History, List, Plus, Sparkles, Square, Trash2, Upload } from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { useBlocker, useParams } from "react-router";
import { api, impede, type Esquema, type ListaDeDocumentos, type Tema, type Versao } from "@/lib/api";
import { type Campo as No, contar, mover, nomeValido, novoCampo, paraCampos, paraEsquema, problemas, TIPOS, type Tipo, trocar } from "@/lib/dicionario";
import { dataHora, plural } from "@/lib/formato";
import { Aviso, Botao, Cabecalho, Campo, Carregando, Dialogo, Erro, Vazio } from "@/partes/basicos";

type Acoes = { mudar: (uid: string, fazer: (c: No) => No | null) => void; mover: (uid: string, passo: -1 | 1) => void; excluir: (c: No) => void };
const icone = "rounded p-1.5 text-suave hover:bg-azul-50 hover:text-azul-700 disabled:opacity-30";

function Ordem({ c, acoes, primeiro, ultimo }: { c: No; acoes: Acoes; primeiro: boolean; ultimo: boolean }) {
  const nome = c.nome || "campo sem nome";
  return (
    <div className="flex shrink-0">
      <button type="button" className={icone} disabled={primeiro} aria-label={`Subir ${nome}`} onClick={() => acoes.mover(c.uid, -1)}><ChevronUp className="size-4" /></button>
      <button type="button" className={icone} disabled={ultimo} aria-label={`Descer ${nome}`} onClick={() => acoes.mover(c.uid, 1)}><ChevronDown className="size-4" /></button>
      <button type="button" className={`${icone} hover:text-perigo`} aria-label={`Excluir ${nome}`} onClick={() => acoes.excluir(c)}><Trash2 className="size-4" /></button>
    </div>
  );
}

const Variavel = memo(function Variavel({ c, erros, acoes, primeiro, ultimo }: { c: No; erros: Map<string, string>; acoes: Acoes; primeiro: boolean; ultimo: boolean }) {
  const erro = erros.get(c.uid);
  const [abriu, setAberta] = useState(!c.nome);
  const aberta = abriu || !!erro;
  const muda = (p: Partial<No>) => acoes.mudar(c.uid, (x) => ({ ...x, ...p }));
  const comOpcoes = c.tipo === "categoria" || c.tipo === "multipla";
  const nome = c.nome || "campo sem nome";
  return (
    <li className="px-4 py-2.5" data-campo={c.nome}>
      <div className="flex items-start gap-2">
        <button type="button" className={`${icone} mt-0.5`} aria-expanded={aberta} aria-label={`${aberta ? "Recolher" : "Abrir"} ${nome}`} onClick={() => setAberta(!aberta)}>{aberta ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}</button>
        <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-[minmax(0,1fr)_12rem]">
          <div>
            <input aria-label="Nome da variável" aria-invalid={!!erro} className={`campo py-1 font-medium ${erro ? "border-perigo" : ""}`} value={c.nome} placeholder="nome_da_variavel" onChange={(e) => muda({ nome: nomeValido(e.target.value) })} />
            {erro && <p className="mt-0.5 text-sm text-perigo">{erro}</p>}
          </div>
          <select aria-label={`Tipo de ${nome}`} className="campo py-1" value={c.tipo} onChange={(e) => { muda({ tipo: e.target.value as Tipo }); setAberta(true); }}>
            {TIPOS.map((t) => <option key={t.id} value={t.id} title={t.dica}>{t.nome}</option>)}
          </select>
        </div>
        <Ordem c={c} acoes={acoes} primeiro={primeiro} ultimo={ultimo} />
      </div>
      {!aberta && c.instrucao && <p className="mt-0.5 truncate pl-9 text-sm text-suave">{c.instrucao}</p>}
      {aberta && (
        <div className="mt-3 space-y-3 pr-2 pb-2 pl-9">
          <Campo rotulo="Instrução para o modelo" dica="Diga o que é, onde costuma aparecer e como decidir nos casos difíceis.">
            {(id, d) => <textarea id={id} aria-describedby={d} rows={2} className="campo" value={c.instrucao} onChange={(e) => muda({ instrucao: e.target.value })} />}
          </Campo>
          <Campo rotulo="Nome na tela (opcional)" dica="Com acentos e espaços, do jeito que você quer ler na revisão.">
            {(id, d) => <input id={id} aria-describedby={d} className="campo" value={c.titulo} onChange={(e) => muda({ titulo: e.target.value })} />}
          </Campo>
          {comOpcoes && (
            <Campo rotulo="Categorias" dica="Uma por linha. Inclua uma saída, como Sem informação.">
              {(id, d) => <textarea id={id} aria-describedby={d} rows={Math.min(10, Math.max(3, c.categorias.length + 1))} className="campo" value={c.categorias.join("\n")} onChange={(e) => muda({ categorias: e.target.value.split("\n") })} />}
            </Campo>
          )}
          <label className="flex items-start gap-2.5"><input type="checkbox" className="mt-1" checked={c.origem} onChange={(e) => muda({ origem: e.target.checked })} />
            <span>Pedir a página e o trecho de onde saiu<br /><span className="text-sm text-suave">O Verum confere se o trecho existe no documento. Aumenta um pouco o custo.</span></span></label>
        </div>
      )}
    </li>
  );
});

const temErro = (filhos: No[], erros: Map<string, string>): boolean => filhos.some((f) => erros.has(f.uid) || temErro(f.filhos, erros));

function Grupo({ c, erros, acoes, primeiro, ultimo, nivel }: { c: No; erros: Map<string, string>; acoes: Acoes; primeiro: boolean; ultimo: boolean; nivel: number }) {
  const [abriu, setAberto] = useState(true);
  const erro = erros.get(c.uid);
  // recolhido, o bloco esconderia o campo que impede de salvar
  const aberto = abriu || temErro(c.filhos, erros);
  const lista = c.tipo === "lista";
  const incluir = (tipo: Tipo) => acoes.mudar(c.uid, (x) => ({ ...x, filhos: [...x.filhos, novoCampo(tipo)] }));
  return (
    <li className={nivel ? "border-l-4 border-azul-100" : "cartao overflow-hidden"} data-campo={c.nome}>
      <div className="flex items-start gap-2 bg-[#f1f6fa] px-4 py-3">
        <button type="button" className={`${icone} mt-0.5`} aria-expanded={aberto} aria-label={`${aberto ? "Recolher" : "Abrir"} bloco ${c.nome}`} onClick={() => setAberto(!aberto)}>{aberto ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}</button>
        <div className="grid min-w-0 flex-1 gap-2 md:grid-cols-[14rem_minmax(0,1fr)]">
          <div>
            <input aria-label={lista ? "Nome da lista" : "Nome do bloco"} aria-invalid={!!erro} className={`campo py-1 font-medium ${erro ? "border-perigo" : ""}`} value={c.nome} placeholder={lista ? "nome_da_lista" : "nome_do_bloco"} onChange={(e) => { const nome = nomeValido(e.target.value); acoes.mudar(c.uid, (x) => ({ ...x, nome })); }} />
            {erro && <p className="mt-0.5 text-sm text-perigo">{erro}</p>}
          </div>
          <input aria-label={`Descrição de ${c.nome || "bloco"}`} className="campo py-1" value={c.instrucao} placeholder={lista ? "Uma entrada por…" : "O que este bloco reúne"} onChange={(e) => { const instrucao = e.target.value; acoes.mudar(c.uid, (x) => ({ ...x, instrucao })); }} />
        </div>
        <span className="mt-1.5 hidden items-center gap-1 text-sm whitespace-nowrap text-suave lg:flex">{lista ? <List className="size-4" aria-hidden /> : <Square className="size-4" aria-hidden />}{lista ? "Repete" : "Bloco"} · {contar(c.filhos)}</span>
        <Ordem c={c} acoes={acoes} primeiro={primeiro} ultimo={ultimo} />
      </div>
      {aberto && <>
        <Campos campos={c.filhos} erros={erros} acoes={acoes} nivel={nivel + 1} />
        <div className="flex gap-2 px-4 py-2.5"><Botao pequeno estilo="leve" onClick={() => incluir("texto")}><Plus className="size-4" aria-hidden />Variável</Botao>
          {nivel < 2 && <Botao pequeno estilo="leve" onClick={() => incluir("lista")}><Plus className="size-4" aria-hidden />Lista dentro deste bloco</Botao>}</div>
      </>}
    </li>
  );
}

function Campos({ campos, erros, acoes, nivel }: { campos: No[]; erros: Map<string, string>; acoes: Acoes; nivel: number }) {
  return (
    <ul className={nivel ? "divide-y divide-linha" : "space-y-4"}>
      {campos.map((c, i) => {
        const p = { c, erros, acoes, primeiro: i === 0, ultimo: i === campos.length - 1 };
        if (c.tipo === "bloco" || c.tipo === "lista") return <Grupo key={c.uid} {...p} nivel={nivel} />;
        return nivel ? <Variavel key={c.uid} {...p} /> : <li key={c.uid} className="cartao"><ul><Variavel {...p} /></ul></li>;
      })}
    </ul>
  );
}

function Gerar({ tema, aoFechar, aoPropor }: { tema: string; aoFechar: () => void; aoPropor: (e: Esquema) => void }) {
  const [objetivo, setObjetivo] = useState("");
  const [doc, setDoc] = useState("");
  const docs = useQuery({ queryKey: ["documentos", tema, "para-revisar"], queryFn: () => api<ListaDeDocumentos>(`/documentos?tema_id=${tema}&por_pagina=1000`) });
  const gerar = useMutation({ mutationFn: () => api<{ esquema: Esquema }>("/dicionarios/gerar", { corpo: { objetivo, documento_id: doc || null } }) });
  const prontos = docs.data?.itens.filter((d) => d.situacao_texto === "pronto") ?? [];
  return (
    <Dialogo aberto titulo="Montar com IA" aoFechar={aoFechar}>
      <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); 
        // aqui, e não na criação da mutação: se a pessoa fechar o diálogo antes, a proposta não troca nada
        gerar.mutate(undefined, { onSuccess: (r) => aoPropor(r.esquema) }); }}>
        <Campo rotulo="O que você quer estudar?" dica="Descreva o tipo de documento e as perguntas da pesquisa.">
          {(id, d) => <textarea id={id} aria-describedby={d} rows={5} className="campo" required minLength={10} value={objetivo} onChange={(e) => setObjetivo(e.target.value)} placeholder="Sentenças sobre plano de saúde: quem pede, o que pede, se ganhou, valor do dano moral e fundamento." />}
        </Campo>
        {prontos.length > 0 && <Campo rotulo="Documento de exemplo (opcional)" dica="O começo dele vai junto, para o modelo ver o que existe no texto.">
          {(id, d) => <select id={id} aria-describedby={d} className="campo" value={doc} onChange={(e) => setDoc(e.target.value)}><option value="">Nenhum</option>{prontos.map((x) => <option key={x.id} value={x.id}>{x.nome}</option>)}</select>}
        </Campo>}
        <Erro erro={gerar.error} />
        <div className="flex justify-end gap-2"><Botao onClick={aoFechar}>Cancelar</Botao><Botao type="submit" estilo="principal" ocupado={gerar.isPending}>{gerar.isPending ? "Montando…" : "Propor dicionário"}</Botao></div>
      </form>
    </Dialogo>
  );
}

function EditorJson({ esquema, aoFechar, aoUsar }: { esquema: Esquema; aoFechar: () => void; aoUsar: (e: Esquema) => void }) {
  const [texto, setTexto] = useState(() => JSON.stringify(esquema, null, 2));
  const validar = useMutation({
    mutationFn: async () => {
      let e: Esquema;
      try { e = JSON.parse(texto); } catch (x) { throw new Error(`Não é um JSON válido: ${(x as Error).message}`, { cause: x }); }
      const r = await api<{ valido: boolean; erros: string[] }>("/dicionarios/validar", { corpo: { esquema: e } });
      if (!r.valido) throw new Error(r.erros.join(" "));
      return e;
    },
  });
  const baixar = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([texto], { type: "application/json" })); a.download = "dicionario.json"; a.click();
  };
  return (
    <Dialogo aberto largo titulo="Dicionário em JSON Schema" aoFechar={aoFechar}>
      <p className="mb-3 text-suave">Copie para outro computador, ou cole aqui um dicionário vindo de fora, inclusive da versão em nuvem do Verum.</p>
      <textarea aria-label="JSON do dicionário" spellCheck={false} className="campo h-[45vh] font-mono text-sm" value={texto} onChange={(e) => setTexto(e.target.value)} />
      <div className="mt-3"><Erro erro={validar.error} /></div>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <label className="mr-auto inline-flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 font-medium text-azul-700 hover:bg-azul-50"><Upload className="size-4" aria-hidden />Abrir arquivo
          <input type="file" accept=".json,application/json" className="sr-only" onChange={async (e) => { const f = e.target.files?.[0]; if (f) setTexto(await f.text()); }} /></label>
        <Botao onClick={baixar}><Download className="size-4" aria-hidden />Baixar</Botao>
        <Botao estilo="principal" ocupado={validar.isPending} onClick={() => validar.mutate(undefined, { onSuccess: aoUsar })}>Usar este dicionário</Botao>
      </div>
    </Dialogo>
  );
}

type Diferenca = { incluidas: string[]; removidas: string[]; alteradas: { variavel: string; mudancas: { o_que: string; antes: unknown; depois: unknown }[] }[] };

function Versoes({ versoes, aoFechar, aoAbrir }: { versoes: Versao[]; aoFechar: () => void; aoAbrir: (v: Versao) => void }) {
  const qc = useQueryClient();
  const [aberta, setAberta] = useState<number | null>(null);
  const i = versoes.findIndex((v) => v.id === aberta);
  const anterior = versoes[i + 1];
  const dif = useQuery({ queryKey: ["dif", aberta], queryFn: () => api<Diferenca>(`/dicionarios/${anterior!.id}/comparar/${aberta}`), enabled: i >= 0 && !!anterior });
  const ativar = useMutation({ mutationFn: (id: number) => api(`/dicionarios/${id}/ativar`, { metodo: "POST" }), onSuccess: () => qc.invalidateQueries() });
  const mostra = (v: unknown) => (Array.isArray(v) ? v.join(", ") : String(v)) || "(vazio)";
  return (
    <Dialogo aberto largo titulo="Versões do dicionário" aoFechar={aoFechar}>
      <ul className="divide-y divide-linha">
        {versoes.map((v, n) => (
          <li key={v.id} className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div><p className="font-medium">Versão {v.numero}{v.ativo && <span className="ml-2 rounded-full bg-[#dcf2e5] px-2 py-0.5 text-sm text-[#14603a]">ativa</span>}</p>
                <p className="text-sm text-suave">{v.nota || "Sem descrição"} · {plural(v.variaveis, "variável", "variáveis")} · {plural(v.extracoes, "extração", "extrações")} · {dataHora(v.criado_em)}</p></div>
              <div className="flex gap-1">
                {n < versoes.length - 1 && <Botao pequeno estilo="leve" aria-expanded={aberta === v.id} onClick={() => setAberta(aberta === v.id ? null : v.id)}>O que mudou</Botao>}
                <Botao pequeno estilo="leve" onClick={() => aoAbrir(v)}>Abrir no editor</Botao>
                {!v.ativo && <Botao pequeno ocupado={ativar.isPending} onClick={() => ativar.mutate(v.id)}>Ativar</Botao>}
              </div>
            </div>
            {aberta === v.id && dif.data && (
              <div className="mt-3 space-y-2 rounded-lg bg-fundo p-4 text-sm">
                {dif.data.incluidas.length > 0 && <p><strong className="text-certo">Entraram:</strong> {dif.data.incluidas.join(", ")}</p>}
                {dif.data.removidas.length > 0 && <p><strong className="text-perigo">Saíram:</strong> {dif.data.removidas.join(", ")}</p>}
                {dif.data.alteradas.map((a) => <div key={a.variavel}><strong>{a.variavel}</strong>{a.mudancas.map((m) => <p key={m.o_que} className="pl-3">{m.o_que}: <del className="text-perigo">{mostra(m.antes)}</del> → <ins className="text-certo no-underline">{mostra(m.depois)}</ins></p>)}</div>)}
                {!dif.data.incluidas.length && !dif.data.removidas.length && !dif.data.alteradas.length && <p>Nenhuma variável mudou.</p>}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Dialogo>
  );
}

export function Dicionario() {
  const { tema } = useParams();
  const qc = useQueryClient();
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  const versoes = useQuery({ queryKey: ["versoes", tema], queryFn: () => api<Versao[]>(`/temas/${tema}/dicionarios`) });
  const ativo = versoes.data?.find((v) => v.ativo);
  const [versao, setVersao] = useState<{ tema: string; id: number; numero: number } | null>(null);
  const [campos, setCampos] = useState<No[]>([]);
  const [raiz, setRaiz] = useState<Esquema>({});
  const [desfazer, setDesfazer] = useState<{ campos: No[]; raiz: Esquema; oQue: string } | null>(null);
  const [aAbrir, setAAbrir] = useState<Versao | null>(null);
  const [salvo, setSalvo] = useState("");
  const [janela, setJanela] = useState<"" | "gerar" | "json" | "versoes" | "salvar">("");
  const [nota, setNota] = useState("");
  const [tentou, setTentou] = useState(0);
  const esquema = useMemo(() => paraEsquema(campos, raiz), [campos, raiz]);
  const agora = useMemo(() => JSON.stringify(esquema), [esquema]);
  const mudou = agora !== (salvo || JSON.stringify(paraEsquema([])));

  const abrir = useMutation({
    mutationFn: (v: { id: number }) => api<Versao>(`/dicionarios/${v.id}`),
    onSuccess: (v) => {
      const novos = paraCampos(v.esquema!);
      setCampos(novos); setRaiz(v.esquema!); setSalvo(JSON.stringify(paraEsquema(novos, v.esquema))); setVersao({ tema: tema!, id: v.id, numero: v.numero });
      setJanela(""); setAAbrir(null); setDesfazer(null); setTentou(0);
    },
  });
  const carregado = useRef("");
  const abrirVersao = abrir.mutate;
  useEffect(() => {
    // espera a resposta nova: a guardada pode ser de antes de uma restauração
    if (!versoes.data || versoes.isFetching || carregado.current === tema) return;
    carregado.current = tema!;
    setCampos([]); setRaiz({}); setSalvo(""); setVersao(null); setTentou(0);
    if (ativo) abrirVersao(ativo);
  }, [versoes.data, versoes.isFetching, tema, ativo, abrirVersao]);
  useEffect(() => {
    if (!mudou) return;
    const avisar = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", avisar);
    return () => window.removeEventListener("beforeunload", avisar);
  }, [mudou]);

  const saida = useBlocker(({ currentLocation: de, nextLocation: para }) => mudou && de.pathname !== para.pathname);
  // no primeiro campo com problema: ele pode estar bem longe do botão Salvar
  useEffect(() => { if (tentou) document.querySelector<HTMLElement>('#conteudo [aria-invalid="true"]')?.focus(); }, [tentou]);

  const salvar = useMutation({
    mutationFn: (x: { esquema: Esquema; texto: string }) => api<Versao>(`/temas/${tema}/dicionarios`, { corpo: { esquema: x.esquema, nota } }),
    // o que foi enviado, não o que está na tela: dá para continuar editando enquanto salva
    onSuccess: async (v, x) => { setSalvo(x.texto); setDesfazer(null); setVersao({ tema: tema!, id: v.id, numero: v.numero }); setJanela(""); setNota(""); setTentou(0); await qc.invalidateQueries(); },
  });
  const naTela = useRef({ campos, raiz });
  useEffect(() => { naTela.current = { campos, raiz }; }, [campos, raiz]);
  const acoes = useMemo<Acoes>(() => ({
    mudar: (uid, f) => { setDesfazer(null); setCampos((c) => trocar(c, uid, f)); },
    mover: (uid, p) => { setDesfazer(null); setCampos((c) => mover(c, uid, p)); },
    excluir: (x) => {
      const antes = naTela.current;
      setDesfazer({ ...antes, oQue: `${x.nome || "O campo sem nome"} foi excluído.` });
      setCampos(trocar(antes.campos, x.uid, () => null));
    },
  }), []);
  const erros = useMemo(() => problemas(campos), [campos]);
  const visiveis = tentou > 0 ? erros : new Map([...erros].filter(([, m]) => m === "Nome repetido."));
  const propor = (e: Esquema) => {
    setDesfazer(campos.length ? { campos, raiz, oQue: "O dicionário foi trocado." } : null);
    setCampos(paraCampos(e)); setRaiz(e); setJanela(""); setTentou(0);
  };

  if (impede(versoes) ?? impede(temas)) return <Erro erro={versoes.error ?? temas.error} />;
  if (!versoes.data || (abrir.isPending && !versao)) return <Carregando />;
  return (
    <>
      <Cabecalho titulo="Dicionário" descricao={<>As variáveis que o modelo preenche em cada documento. {versao ? `Versão ${versao.numero}` : "Ainda sem versão salva"} · {plural(contar(campos), "variável", "variáveis")}{mudou && campos.length > 0 && <strong className="text-[#8a4a00]"> · alterações não salvas</strong>}</>}>
        <Botao data-passeio="montar" onClick={() => setJanela("gerar")}><Sparkles className="size-4" aria-hidden />Montar com IA</Botao>
        <Botao onClick={() => setJanela("json")}><Code2 className="size-4" aria-hidden />JSON</Botao>
        {versoes.data.length > 0 && <Botao data-passeio="versoes" onClick={() => setJanela("versoes")}><History className="size-4" aria-hidden />Versões ({versoes.data.length})</Botao>}
        <Botao data-passeio="salvar" estilo="principal" disabled={!mudou || !campos.length} onClick={() => { setTentou(tentou + 1); if (!erros.size) setJanela("salvar"); }}>Salvar versão</Botao>
      </Cabecalho>
      <Erro erro={abrir.error} />
      {desfazer && <Aviso className="mb-4"><span className="flex flex-wrap items-center gap-3">{desfazer.oQue}<Botao pequeno onClick={() => { setCampos(desfazer.campos); setRaiz(desfazer.raiz); setDesfazer(null); }}>Desfazer</Botao></span></Aviso>}
      {tentou > 0 && erros.size > 0 && <Aviso tom="erro" className="mb-4">{plural(erros.size, "campo precisa", "campos precisam")} de ajuste antes de salvar.</Aviso>}
      {!campos.length ? (
        <Vazio titulo="O que você quer saber de cada documento?">
          <p>Organize as variáveis em blocos. Use uma lista quando houver várias entidades do mesmo tipo, como vítimas ou partes.</p>
          <div className="flex flex-wrap justify-center gap-2">
            <Botao estilo="principal" onClick={() => setJanela("gerar")}><Sparkles className="size-4" aria-hidden />Montar com IA</Botao>
            <Botao onClick={() => setCampos([{ ...novoCampo("bloco"), nome: "dados_gerais", filhos: [novoCampo()] }])}>Montar à mão</Botao>
          </div>
        </Vazio>
      ) : <>
        <div data-passeio="campos"><Campos campos={campos} erros={visiveis} acoes={acoes} nivel={0} /></div>
        <div className="mt-4 flex gap-2">
          <Botao onClick={() => setCampos([...campos, { ...novoCampo("bloco"), filhos: [novoCampo()] }])}><Plus className="size-4" aria-hidden />Bloco</Botao>
          <Botao onClick={() => setCampos([...campos, { ...novoCampo("lista"), filhos: [novoCampo()] }])}><Plus className="size-4" aria-hidden />Lista (repete)</Botao>
        </div>
      </>}
      {janela === "gerar" && <Gerar tema={tema!} aoFechar={() => setJanela("")} aoPropor={propor} />}
      {janela === "json" && <EditorJson esquema={esquema} aoFechar={() => setJanela("")} aoUsar={propor} />}
      {janela === "versoes" && <Versoes versoes={versoes.data} aoFechar={() => setJanela("")} aoAbrir={(v) => { if (mudou) { setJanela(""); setAAbrir(v); } else abrir.mutate(v); }} />}
      <Dialogo aberto={saida.state === "blocked" || !!aAbrir} titulo="Há alterações não salvas" aoFechar={() => { setAAbrir(null); saida.reset?.(); }}>
        <p>{aAbrir ? `Abrir a versão ${aAbrir.numero} descarta` : "Sair desta tela descarta"} o que você mudou no dicionário desde a última versão salva.</p>
        <Erro erro={abrir.error} />
        <div className="mt-6 flex justify-end gap-2">
          <Botao estilo="perigo" ocupado={abrir.isPending} onClick={() => { if (aAbrir) abrir.mutate(aAbrir); else saida.proceed?.(); }}>Descartar</Botao>
          <Botao estilo="principal" onClick={() => { setAAbrir(null); saida.reset?.(); }}>Continuar editando</Botao>
        </div>
      </Dialogo>
      <Dialogo aberto={janela === "salvar"} titulo={`Salvar versão ${(versoes.data[0]?.numero ?? 0) + 1}`} aoFechar={() => setJanela("")}>
        <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); salvar.mutate({ esquema, texto: agora }); }}>
          <Campo rotulo="O que mudou?" dica="As versões anteriores continuam guardadas, com as extrações delas.">{(id, d) => <input id={id} aria-describedby={d} className="campo" autoFocus value={nota} onChange={(e) => setNota(e.target.value)} />}</Campo>
          <Erro erro={salvar.error} />
          <div className="flex justify-end gap-2"><Botao onClick={() => setJanela("")}>Cancelar</Botao><Botao type="submit" estilo="principal" ocupado={salvar.isPending}>Salvar</Botao></div>
        </form>
      </Dialogo>
    </>
  );
}
