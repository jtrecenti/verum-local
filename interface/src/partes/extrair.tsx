import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, type Configuracoes, type Estimativa } from "@/lib/api";
import { numero, plural, usd } from "@/lib/formato";
import { Aviso, Botao, Campo, Carregando, Dialogo, Erro } from "@/partes/basicos";

/** Escolher o modelo e ver o custo antes de gastar. */
export function DialogoExtrair({ tema, documentos, aoFechar, aoComecar }: { tema: number; documentos: string[] | "pendentes"; aoFechar: () => void; aoComecar: () => void }) {
  const qc = useQueryClient();
  const config = useQuery({ queryKey: ["config"], queryFn: () => api<Configuracoes>("/configuracoes") });
  const [escolha, setEscolha] = useState("");
  const p = config.data?.preferencias;
  const atual = escolha || (p?.provedor ? `${p.provedor}|${p.modelo}` : "");
  const [provedor = "", modelo = ""] = atual.split(/\|(.*)/s);
  const corpo = { tema_id: tema, documentos, provedor, modelo };
  // Sem cache: o que falta extrair e o gasto mudam a cada lote.
  const est = useQuery({ queryKey: ["estimativa", corpo], queryFn: () => api<Estimativa>("/lotes/estimar", { corpo }), enabled: !!modelo, retry: false, staleTime: 0, gcTime: 0 });
  const comecar = useMutation({
    mutationFn: () => api("/lotes", { corpo }),
    onSuccess: async () => { await qc.invalidateQueries(); aoComecar(); },
  });
  const disponiveis = config.data?.provedores.filter((x) => x.disponivel) ?? [];
  const e = est.data;
  return (
    <Dialogo aberto titulo="Extrair dados" aoFechar={aoFechar}>
      {!config.data ? <Carregando /> : (
        <div className="space-y-5">
          <Campo rotulo="Modelo" dica={<>Para usar outro modelo ou provedor, abra <Link className="text-azul-700 underline" to="/configuracoes">Configurações</Link>.</>}>
            {(id, d) => (
              <select id={id} aria-describedby={d} className="campo" value={atual} onChange={(x) => setEscolha(x.target.value)}>
                {!atual && <option value="">Escolha</option>}
                {disponiveis.map((x) => (
                  <optgroup key={x.id} label={x.nome}>
                    {x.modelos.map((m) => <option key={m.id} value={`${x.id}|${m.id}`}>{m.nome}</option>)}
                    {p?.provedor === x.id && !x.modelos.some((m) => m.id === p.modelo) && <option value={`${x.id}|${p.modelo}`}>{p.modelo}</option>}
                  </optgroup>
                ))}
              </select>
            )}
          </Campo>
          {provedor === "demo" && <Aviso tom="aviso" titulo="Modo de demonstração">Não é IA: só entende os documentos de exemplo. Para os seus documentos, configure uma chave.</Aviso>}
          <Erro erro={est.error} />
          {e && (
            <dl className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-1.5 rounded-lg bg-fundo p-4">
              <dt>Documentos</dt><dd className="text-right font-medium">{numero(e.documentos)}</dd>
              <dt>Versão do dicionário</dt><dd className="text-right font-medium">{e.versao_dicionario}</dd>
              {e.leituras_por_documento > 1 && <><dt>Leituras por documento</dt><dd className="text-right font-medium">{e.leituras_por_documento}</dd></>}
              {e.originais > 0 && <><dt>Enviados como PDF original</dt><dd className="text-right font-medium" data-testid="originais">{numero(e.originais)}</dd></>}
              <dt>Custo {e.base === "medido" ? "previsto pelas extrações anteriores" : "estimado, para cima"}</dt><dd className="text-right font-medium" data-testid="custo">{usd(e.custo_usd)}</dd>
              <dt>Gasto do mês até agora</dt><dd className="text-right font-medium">{usd(e.gasto_do_mes_usd)}</dd>
            </dl>
          )}
          {e?.passa_do_teto && <Aviso tom="aviso">Isto deve passar do teto mensal de {usd(e.teto_mensal_usd)}. A extração para quando chegar lá.</Aviso>}
          {e?.custo_usd == null && e && <Aviso>Não achei o preço deste modelo, então não há como prever nem limitar o gasto. Você pode informar o preço em Configurações.</Aviso>}
          {e?.sai_da_maquina && <p className="text-sm text-suave">{e.originais === 0 ? "O texto dos documentos será enviado" : e.originais === e.documentos ? "Os arquivos PDF serão enviados" : "O texto dos documentos, e o arquivo PDF dos digitalizados, serão enviados"} ao provedor escolhido.</p>}
          <Erro erro={comecar.error} />
          <div className="flex justify-end gap-2">
            <Botao onClick={aoFechar}>Cancelar</Botao>
            <Botao estilo="principal" ocupado={comecar.isPending} disabled={!e?.documentos} onClick={() => comecar.mutate()}>
              {e ? `Extrair ${plural(e.documentos, "documento", "documentos")}` : "Extrair"}
            </Botao>
          </div>
        </div>
      )}
    </Dialogo>
  );
}
