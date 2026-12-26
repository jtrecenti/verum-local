import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate, useNavigate } from "react-router";
import { api, impede, type Configuracoes, type Tema } from "@/lib/api";
import { Botao, Cabecalho, Carregando, Erro } from "@/partes/basicos";
import { NovoTema } from "@/partes/novo-tema";

export function Inicio() {
  const ir = useNavigate();
  const qc = useQueryClient();
  const [criando, setCriando] = useState(false);
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  const config = useQuery({ queryKey: ["config"], queryFn: () => api<Configuracoes>("/configuracoes") });
  const exemplos = useMutation({
    mutationFn: () => api<{ tema_id: number }>("/exemplos", { metodo: "POST" }),
    // primeiro sair daqui: com um tema na lista, o próprio Início redireciona para o painel
    onSuccess: async (r) => { await ir(`/temas/${r.tema_id}/documentos`); void qc.invalidateQueries(); },
  });
  if (impede(temas)) return <Erro erro={temas.error} />;
  if (!temas.data || !config.data) return <Carregando />;
  if (temas.data.length) {
    const lembrado = temas.data.find((t) => String(t.id) === localStorage.getItem("verum-tema"));
    return <Navigate to={`/temas/${(lembrado ?? temas.data[0]!).id}`} replace />;
  }
  const temChave = config.data.provedores.some((p) => p.id !== "demo" && p.disponivel);
  return (
    <div className="mx-auto max-w-3xl pt-6">
      <Cabecalho titulo="De PDF a planilha, no seu computador"
        descricao="Você diz o que quer saber de cada documento, um modelo de IA preenche, você confere e exporta." />
      <div className="cartao divide-y divide-linha">
        <section className="flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="max-w-md"><h2 className="text-lg">Conhecer com exemplos</h2>
            <p className="text-suave">Cinco processos fictícios e um dicionário pronto. Não precisa de chave e não gasta nada.</p></div>
          <Botao data-passeio="exemplos" estilo="principal" ocupado={exemplos.isPending} onClick={() => exemplos.mutate()}>Carregar exemplos</Botao>
        </section>
        <section className="flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="max-w-md"><h2 className="text-lg">Começar com os meus documentos</h2>
            <p className="text-suave">Crie um tema, monte o dicionário e envie os PDFs.</p></div>
          <Botao data-passeio="criar-tema" onClick={() => setCriando(true)}>Criar um tema</Botao>
        </section>
        <section className="flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="max-w-md"><h2 className="text-lg">{temChave ? "Chave de IA configurada" : "Configurar a chave de IA"}</h2>
            <p className="text-suave">{temChave ? "Você pode trocar o modelo quando quiser." : "OpenAI, Anthropic, Google, ou um modelo rodando na sua máquina. Pode ficar para depois."}</p></div>
          <Botao data-passeio="chave" onClick={() => ir("/configuracoes")}>{temChave ? "Ver configurações" : "Configurar"}</Botao>
        </section>
      </div>
      <div className="mt-4"><Erro erro={exemplos.error} /></div>
      <p className="mt-6 text-sm text-suave">Os documentos ficam numa pasta deste computador. Ao extrair com um modelo na nuvem, o texto deles é enviado ao provedor que você escolher.</p>
      <NovoTema aberto={criando} aoFechar={() => setCriando(false)} />
    </div>
  );
}
