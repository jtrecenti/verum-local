import { useSyncExternalStore } from "react";

/** Avaliações que o servidor não gravou. Fora da tela, porque a resposta pode chegar depois de a pessoa sair dela. */
export type Falha = { tema: string; documento: string; caminho: string; mensagem: string; digitado?: unknown };

let falhas: Falha[] = [];
const ouvintes = new Set<() => void>();
const mudar = (novas: Falha[]) => { falhas = novas; ouvintes.forEach((f) => f()); };
const assinar = (f: () => void) => { ouvintes.add(f); return () => { ouvintes.delete(f); }; };

export const limparFalha = (documento: string, caminho?: string) =>
  mudar(falhas.filter((f) => f.documento !== documento || (caminho !== undefined && f.caminho !== caminho)));
export const anotarFalha = (f: Falha) => { limparFalha(f.documento, f.caminho); mudar([...falhas, f]); };
export const useFalhas = () => useSyncExternalStore(assinar, () => falhas);
