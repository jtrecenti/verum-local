import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router";
import { api, type Versao } from "@/lib/api";
import { plural } from "@/lib/formato";
import { Botao, Cabecalho, Campo, Carregando, Erro, Vazio } from "@/partes/basicos";

const FORMATOS = [
  { id: "xlsx", nome: "Excel", dica: "Um arquivo com uma aba por tabela" },
  { id: "csv", nome: "CSV", dica: "Um .zip com um arquivo por tabela, para R, Python ou Stata" },
  { id: "json", nome: "JSON", dica: "Os dados com a estrutura original e o dicionário junto" },
];

/** Baixa pelo navegador, mas mostra o erro na tela em vez de abrir uma página com JSON. */
export async function baixar(rota: string) {
  const r = await fetch(`/api${rota}`);
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? "Não consegui gerar o arquivo.");
  const nome = r.headers.get("content-disposition")?.match(/filename="(.+?)"/)?.[1] ?? "verum";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob());
  a.download = nome;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}

export function Exportar() {
  const { tema } = useParams();
  const versoes = useQuery({ queryKey: ["versoes", tema], queryFn: () => api<Versao[]>(`/temas/${tema}/dicionarios`) });
  const [formato, setFormato] = useState("xlsx");
  const [versao, setVersao] = useState("");
  const [soRevisados, setSoRevisados] = useState(false);
  const [erro, setErro] = useState<unknown>(null);
  const [ocupado, setOcupado] = useState(false);
  if (!versoes.data) return versoes.error ? <Erro erro={versoes.error} /> : <Carregando />;
  const comDados = versoes.data.filter((v) => v.extracoes);
  const escolhida = versao || String((comDados.find((v) => v.ativo) ?? comDados[0])?.id ?? "");
  return (
    <>
      <Cabecalho titulo="Exportar" descricao="Os dados saem com as correções que você fez na revisão." />
      {!comDados.length ? <Vazio titulo="Ainda não há dados para exportar"><p>Extraia ao menos um documento na tela Documentos.</p></Vazio> : (
        <form className="cartao max-w-2xl space-y-6 p-6" onSubmit={async (e) => {
          e.preventDefault(); setErro(null); setOcupado(true);
          try { await baixar(`/temas/${tema}/exportar?formato=${formato}&dicionario_id=${escolhida}&so_revisados=${soRevisados}`); }
          catch (x) { setErro(x); } finally { setOcupado(false); }
        }}>
          <fieldset data-passeio="formato">
            <legend className="mb-1 font-medium text-marinho">Formato</legend>
            <div className="space-y-2">{FORMATOS.map((f) => (
              <label key={f.id} className="flex cursor-pointer items-baseline gap-3 rounded-lg border border-linha px-3 py-2.5 has-checked:border-azul-700 has-checked:bg-azul-50">
                <input type="radio" name="formato" checked={formato === f.id} onChange={() => setFormato(f.id)} />
                <span className="font-medium">{f.nome}</span><span className="text-sm text-suave">{f.dica}</span>
              </label>))}
            </div>
          </fieldset>
          <div data-passeio="versao"><Campo rotulo="Versão do dicionário" dica="As colunas dependem da versão, por isso cada arquivo traz uma só.">
            {(id, d) => <select id={id} aria-describedby={d} className="campo" value={escolhida} onChange={(e) => setVersao(e.target.value)}>
              {comDados.map((v) => <option key={v.id} value={v.id}>Versão {v.numero}{v.ativo ? " (ativa)" : ""} · {plural(v.extracoes, "extração", "extrações")}</option>)}
            </select>}
          </Campo></div>
          <label data-passeio="so-revisados" className="flex items-center gap-2.5"><input type="checkbox" checked={soRevisados} onChange={(e) => setSoRevisados(e.target.checked)} /> Só documentos com a revisão completa</label>
          <Erro erro={erro} />
          <Botao type="submit" estilo="principal" ocupado={ocupado}><Download className="size-4" aria-hidden />Baixar arquivo</Botao>
        </form>
      )}
    </>
  );
}
