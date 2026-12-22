import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, RouterProvider } from "react-router";
import "./estilo.css";
import { Vazio } from "@/partes/basicos";
import { Moldura } from "@/partes/moldura";
import { PorTema } from "@/partes/por-tema";
import { Ajuda } from "@/telas/ajuda";
import { Configuracoes } from "@/telas/configuracoes";
import { Dicionario } from "@/telas/dicionario";
import { Documentos } from "@/telas/documentos";
import { Exportar } from "@/telas/exportar";
import { Inicio } from "@/telas/inicio";
import { Painel } from "@/telas/painel";
import { Regras } from "@/telas/regras";
import { EscolherRevisao, Revisao } from "@/telas/revisao";

const cliente = new QueryClient({ defaultOptions: {
  // o servidor é este computador: ficar sem internet não pode segurar as gravações
  queries: { retry: 1, staleTime: 2000, networkMode: "always" }, mutations: { networkMode: "always" },
} });
const rotas = createBrowserRouter([
  {
    element: <Moldura />,
    children: [
      { index: true, element: <Inicio /> },
      { path: "temas/:tema", element: <PorTema tela={Painel} /> },
      { path: "temas/:tema/dicionario", element: <PorTema tela={Dicionario} /> },
      { path: "temas/:tema/documentos", element: <PorTema tela={Documentos} /> },
      { path: "temas/:tema/revisao", element: <PorTema tela={EscolherRevisao} /> },
      { path: "temas/:tema/revisao/:documento", element: <PorTema tela={Revisao} /> },
      { path: "temas/:tema/regras", element: <PorTema tela={Regras} /> },
      { path: "temas/:tema/exportar", element: <PorTema tela={Exportar} /> },
      { path: "configuracoes", element: <Configuracoes /> },
      { path: "ajuda", element: <Ajuda /> },
      { path: "*", element: <Vazio titulo="Esta página não existe"><Link className="text-azul-700 underline" to="/">Voltar ao início</Link></Vazio> },
    ],
  },
]);

createRoot(document.getElementById("raiz")!).render(
  <StrictMode><QueryClientProvider client={cliente}><RouterProvider router={rotas} /></QueryClientProvider></StrictMode>,
);
