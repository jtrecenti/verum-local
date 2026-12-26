import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, impede, type Achado, type Inconsistencias, type Regra } from "@/lib/api";
import { plural } from "@/lib/formato";
import { Aviso, Botao, Cabecalho, Campo, Carregando, Dialogo, Erro, Vazio } from "@/partes/basicos";

type Rascunho = Omit<Regra, "id"> & { id?: number };
const MODELO = `def verificar(doc):
    # devolva um texto quando a regra for violada, ou None
    bloco = doc.get("nome_do_bloco") or {}
    if vazio(bloco.get("nome_da_variavel")):
        return "A variável está vazia."
    return None`;

function Achados({ tema, achados, novaAba }: { tema: string; achados: Achado[]; novaAba?: boolean }) {
  return <ul className="divide-y divide-linha">{achados.map((a) => (
    <li key={a.documento} className="py-2"><Link target={novaAba ? "_blank" : undefined} className="font-medium text-azul-700 hover:underline" to={`/temas/${tema}/revisao/${a.documento}`}>{a.nome}</Link><p className="text-sm text-suave">{a.motivo}</p></li>))}</ul>;
}

function Editor({ inicial, tema, aoFechar }: { inicial: Rascunho; tema: string; aoFechar: () => void }) {
  const qc = useQueryClient();
  const [r, setR] = useState(inicial);
  const [pedido, setPedido] = useState("");
  const muda = (p: Partial<Rascunho>) => setR((x) => ({ ...x, ...p }));
  const gerar = useMutation({ mutationFn: () => api<{ nome: string; descricao: string; codigo: string }>(`/temas/${tema}/regras/gerar`, { corpo: { pedido } }), onSuccess: (g) => { muda(g); testar.reset(); } });
  const testar = useMutation({ mutationFn: () => api<{ achados: Achado[]; erro: string }>(`/temas/${tema}/regras/testar`, { corpo: { codigo: r.codigo } }) });
  const salvar = useMutation({
    mutationFn: () => api(r.id ? `/regras/${r.id}` : `/temas/${tema}/regras`, { metodo: r.id ? "PUT" : "POST", corpo: { nome: r.nome, descricao: r.descricao, codigo: r.codigo, ativa: r.ativa } }),
    onSuccess: async () => { await qc.invalidateQueries(); aoFechar(); },
  });
  return (
    <Dialogo aberto largo titulo={r.id ? "Editar regra" : "Nova regra"} aoFechar={aoFechar}>
      <div className="space-y-5">
        <form onSubmit={(e) => { e.preventDefault(); gerar.mutate(); }}>
          <Campo rotulo="Escreva a regra em português" dica="A IA transforma em código. Você também pode escrever o código direto, abaixo.">
            {(id, d) => <div className="flex gap-2"><input id={id} aria-describedby={d} className="campo" value={pedido} minLength={5} required onChange={(e) => setPedido(e.target.value)} placeholder="Se houve condenação, a pena precisa estar preenchida" /><Botao type="submit" ocupado={gerar.isPending}><Sparkles className="size-4" aria-hidden />Gerar</Botao></div>}
          </Campo>
        </form>
        <Erro erro={gerar.error} />
        <Campo rotulo="Nome">{(id) => <input id={id} className="campo" value={r.nome} onChange={(e) => muda({ nome: e.target.value })} />}</Campo>
        <Campo rotulo="Código" dica="Funções prontas: data(x), numero(x), vazio(x), simples(x), dias(a, b). Roda isolado, sem acesso a arquivos nem à internet.">
          {(id, d) => <textarea id={id} aria-describedby={d} spellCheck={false} rows={10} className="campo font-mono text-sm" value={r.codigo} onChange={(e) => { muda({ codigo: e.target.value }); testar.reset(); }} />}
        </Campo>
        {testar.data && (testar.data.erro ? <Aviso tom="erro" titulo="A regra falhou">{testar.data.erro}</Aviso>
          : <Aviso tom={testar.data.achados.length ? "aviso" : "certo"} titulo={testar.data.achados.length ? `${plural(testar.data.achados.length, "documento viola", "documentos violam")} a regra` : "Nenhum documento viola a regra"}><div className="max-h-40 overflow-auto"><Achados tema={tema} achados={testar.data.achados} novaAba /></div></Aviso>)}
        <Erro erro={testar.error ?? salvar.error} />
        <div className="flex justify-end gap-2">
          <Botao className="mr-auto" ocupado={testar.isPending} onClick={() => testar.mutate()}>Testar nos dados</Botao>
          <Botao onClick={aoFechar}>Cancelar</Botao><Botao estilo="principal" disabled={!r.nome.trim()} ocupado={salvar.isPending} onClick={() => salvar.mutate()}>Salvar regra</Botao>
        </div>
      </div>
    </Dialogo>
  );
}

export function Regras() {
  const { tema } = useParams();
  const qc = useQueryClient();
  const [editando, setEditando] = useState<Rascunho | null>(null);
  const [apagando, setApagando] = useState<Regra | null>(null);
  const regras = useQuery({ queryKey: ["regras", tema], queryFn: () => api<Regra[]>(`/temas/${tema}/regras`) });
  const inc = useQuery({ queryKey: ["inconsistencias", tema], queryFn: () => api<Inconsistencias>(`/temas/${tema}/inconsistencias`) });
  const ligar = useMutation({ mutationFn: (r: Regra) => api(`/regras/${r.id}`, { metodo: "PUT", corpo: { nome: r.nome, descricao: r.descricao, codigo: r.codigo, ativa: !r.ativa } }), onSuccess: () => qc.invalidateQueries() });
  const apagar = useMutation({ mutationFn: (r: Regra) => api(`/regras/${r.id}`, { metodo: "DELETE" }), onSuccess: () => { setApagando(null); void qc.invalidateQueries(); } });
  const nova = () => setEditando({ nome: "", descricao: "", codigo: MODELO, ativa: true });
  if (impede(regras)) return <Erro erro={regras.error} />;
  if (!regras.data) return <Carregando />;
  const resultado = new Map(inc.data?.regras.map((r) => [r.id, r]));
  const comErro = inc.data?.regras.filter((r) => r.erro).length ?? 0;
  const ordem = [...regras.data].sort((a, b) => (resultado.get(b.id)?.achados.length ?? 0) - (resultado.get(a.id)?.achados.length ?? 0));
  return (
    <>
      <Cabecalho titulo="Inconsistências" descricao="Regras que procuram contradições nos dados extraídos, como uma denúncia anterior ao crime.">
        <Botao data-passeio="nova-regra" estilo="principal" onClick={nova}><Plus className="size-4" aria-hidden />Nova regra</Botao>
      </Cabecalho>
      <Erro erro={inc.error ?? ligar.error ?? apagar.error} />
      {!regras.data.length ? <Vazio titulo="Nenhuma regra ainda"><p>Escreva em português o que não pode acontecer nos seus dados. A IA transforma em regra.</p><Botao estilo="principal" onClick={nova}>Criar a primeira</Botao></Vazio> : <>
        {comErro > 0 && <Aviso className="mb-3" tom="erro" titulo={`${plural(comErro, "regra não rodou", "regras não rodaram")}`}>O resultado abaixo não conta com {comErro === 1 ? "ela" : "elas"}. Edite para corrigir.</Aviso>}
        {inc.data && comErro < inc.data.regras.length && <Aviso className="mb-5" tom={inc.data.total ? "aviso" : "certo"} titulo={inc.data.total ? `${plural(inc.data.total, "possível contradição", "possíveis contradições")} em ${plural(inc.data.documentos, "documento", "documentos")}` : `Nenhuma contradição em ${plural(inc.data.documentos, "documento", "documentos")}`}>
          {inc.data.total > 0 && "Abra o documento para decidir se o erro é da extração ou do próprio processo."}</Aviso>}
        <ul data-passeio="resultado" className="space-y-3">{ordem.map((r) => {
          const x = resultado.get(r.id);
          return (
            <li key={r.id} className={`cartao p-5 ${r.ativa ? "" : "opacity-65"}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><h2 className="text-lg">{r.nome}</h2><p className="text-suave">{r.descricao}</p></div>
                <div className="flex items-center gap-1">
                  <label className="mr-2 flex items-center gap-1.5 text-sm"><input type="checkbox" checked={r.ativa} onChange={() => ligar.mutate(r)} /> Ativa</label>
                  <button type="button" aria-label={`Editar ${r.nome}`} className="rounded p-1.5 text-suave hover:bg-azul-50" onClick={() => setEditando(r)}><Pencil className="size-4" /></button>
                  <button type="button" aria-label={`Excluir ${r.nome}`} className="rounded p-1.5 text-suave hover:bg-azul-50 hover:text-perigo" onClick={() => setApagando(r)}><Trash2 className="size-4" /></button>
                </div>
              </div>
              {x?.erro && <Aviso tom="erro" className="mt-3">{x.erro}</Aviso>}
              {!!x?.achados.length && <div className="mt-3 max-h-72 overflow-auto rounded-lg bg-[#fff7ec] px-4 py-1"><Achados tema={tema!} achados={x.achados} /></div>}
            </li>);
        })}</ul>
      </>}
      {editando && <Editor key={editando.id ?? "nova"} inicial={editando} tema={tema!} aoFechar={() => setEditando(null)} />}
      <Dialogo aberto={!!apagando} titulo="Excluir esta regra?" aoFechar={() => setApagando(null)}><p>{apagando?.nome}</p><div className="mt-6 flex justify-end gap-2"><Botao onClick={() => setApagando(null)}>Cancelar</Botao><Botao estilo="perigo" ocupado={apagar.isPending} onClick={() => apagar.mutate(apagando!)}>Excluir</Botao></div></Dialogo>
    </>
  );
}
