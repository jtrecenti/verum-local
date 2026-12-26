import type { Situacao } from "@/lib/api";

export const SITUACOES: Record<Situacao, { nome: string; cor: string; proximo: string }> = {
  lendo: { nome: "Lendo o PDF", cor: "bg-azul-100 text-[#174a6b]", proximo: "Espere a leitura terminar." },
  aguardando: { nome: "Pronto para extrair", cor: "bg-[#fdebd3] text-[#7d4300]", proximo: "Clique em Extrair dados." },
  na_fila: { nome: "Na fila", cor: "bg-azul-100 text-[#174a6b]", proximo: "Vai começar em instantes." },
  extraindo: { nome: "Extraindo", cor: "bg-azul-100 text-[#174a6b]", proximo: "O modelo está lendo o documento." },
  extraido: { nome: "Processado", cor: "bg-[#ece8f8] text-[#46338a]", proximo: "Pronto para exportar. Abra se quiser revisar." },
  em_revisao: { nome: "Em revisão", cor: "bg-[#ece8f8] text-[#46338a]", proximo: "Continue a revisão." },
  revisado: { nome: "Revisado", cor: "bg-[#dcf2e5] text-[#14603a]", proximo: "Pronto para exportar." },
  erro: { nome: "Com erro", cor: "bg-[#fbe0d7] text-[#8c2505]", proximo: "Veja o motivo e tente de novo." },
};

export function Selo({ situacao }: { situacao: Situacao }) {
  const s = SITUACOES[situacao];
  return <span title={s.proximo} className={`inline-block rounded-full px-2.5 py-0.5 text-sm font-medium whitespace-nowrap ${s.cor}`}>{s.nome}</span>;
}
