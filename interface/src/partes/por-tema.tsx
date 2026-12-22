import { useQuery } from "@tanstack/react-query";
import { type ComponentType, Fragment } from "react";
import { Link, useParams } from "react-router";
import { api, type Tema } from "@/lib/api";
import { Vazio } from "@/partes/basicos";

/** Cada tema tem a sua tela: trocar de tema não leva junto busca, página nem documentos marcados. */
export function PorTema({ tela: Tela }: { tela: ComponentType }) {
  const { tema } = useParams();
  const temas = useQuery({ queryKey: ["temas"], queryFn: () => api<Tema[]>("/temas") });
  if (temas.data && !temas.isFetching && !temas.data.some((t) => String(t.id) === tema)) {
    return <Vazio titulo="Este tema não existe"><p>Ele pode ter sido excluído, ou os dados foram trocados por uma cópia mais antiga.</p><Link className="text-azul-700 underline" to="/">Ir para o início</Link></Vazio>;
  }
  return <Fragment key={tema}><Tela /></Fragment>;
}
