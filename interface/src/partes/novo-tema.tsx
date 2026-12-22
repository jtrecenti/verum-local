import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api, type Tema } from "@/lib/api";
import { plural } from "@/lib/formato";
import { Botao, Campo, Dialogo, Erro } from "@/partes/basicos";

type Pronto = { id: string; nome: string; descricao: string; variaveis: number };

export function NovoTema({ aberto, aoFechar }: { aberto: boolean; aoFechar: () => void }) {
  const [nome, setNome] = useState("");
  const [pronto, setPronto] = useState("");
  const ir = useNavigate();
  const qc = useQueryClient();
  const prontos = useQuery({ queryKey: ["prontos"], queryFn: () => api<Pronto[]>("/modelos-prontos"), enabled: aberto });
  const criar = useMutation({
    mutationFn: () => api<Tema>("/temas", { corpo: { nome, modelo_pronto: pronto || null } }),
    onSuccess: async (t) => {
      qc.setQueryData<Tema[]>(["temas"], (l) => l && [...l, t]);
      fechar();
      await ir(`/temas/${t.id}/${pronto ? "documentos" : "dicionario"}`);
      void qc.invalidateQueries();
    },
  });
  const fechar = () => { setNome(""); setPronto(""); criar.reset(); aoFechar(); };
  return (
    <Dialogo aberto={aberto} titulo="Novo tema" aoFechar={fechar}>
      <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); criar.mutate(); }}>
        <Campo rotulo="Nome" dica="Um tema reúne documentos do mesmo tipo e o dicionário para lê-los.">
          {(id, d) => <input id={id} aria-describedby={d} className="campo" value={nome} onChange={(e) => setNome(e.target.value)} required maxLength={120} autoFocus />}
        </Campo>
        <fieldset>
          <legend className="mb-1 font-medium text-marinho">Começar com</legend>
          <div className="space-y-2">
            {[{ id: "", nome: "Dicionário em branco", descricao: "Você define as variáveis, sozinho ou com ajuda da IA.", variaveis: 0 }, ...(prontos.data ?? [])].map((p) => (
              <label key={p.id} className="flex cursor-pointer gap-3 rounded-lg border border-linha px-3 py-2.5 has-checked:border-azul-700 has-checked:bg-azul-50">
                <input type="radio" name="pronto" checked={pronto === p.id} onChange={() => setPronto(p.id)} className="mt-1" />
                <span><span className="font-medium">{p.nome}</span>{p.variaveis > 0 && <span className="text-suave"> · {plural(p.variaveis, "variável", "variáveis")}</span>}<br /><span className="text-sm text-suave">{p.descricao}</span></span>
              </label>
            ))}
          </div>
        </fieldset>
        <Erro erro={criar.error} />
        <div className="flex justify-end gap-2"><Botao onClick={fechar}>Cancelar</Botao><Botao type="submit" estilo="principal" ocupado={criar.isPending}>Criar tema</Botao></div>
      </form>
    </Dialogo>
  );
}
