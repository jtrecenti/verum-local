import type { ReactNode } from "react";
import { Cabecalho } from "@/partes/basicos";

const DOCS = "https://jtrecenti.github.io/verum-local/";
const PERGUNTAS: [string, ReactNode][] = [
  ["Por onde começo?", <>Crie um tema, monte o dicionário (as variáveis que quer extrair), envie os PDFs, clique em Extrair dados e revise. O Painel sempre mostra o próximo passo.</>],
  ["Onde ficam os meus dados?", <>Na pasta <strong>verum-dados</strong>, ao lado do compose.yaml. Recriar ou atualizar o contêiner não mexe nela. Para levar tudo a outro computador, baixe a cópia completa em Configurações.</>],
  ["Meus documentos saem do computador?", <>A leitura do PDF e o reconhecimento de texto acontecem aqui. Na extração, o texto é enviado ao provedor do modelo que você escolheu. Para não enviar nada, use um modelo local, como o Ollama.</>],
  ["Quanto custa?", <>O Verum é gratuito. Você paga os tokens direto ao provedor. Antes de cada extração aparece o custo previsto, e o teto mensal interrompe a fila quando é atingido.</>],
  ["O que é “Citação não confere”?", <>O modelo citou um trecho que não existe no documento, ou que está em outra página. O valor pode até estar certo, mas a prova não vale: confira com atenção.</>],
  ["O que é “Lido em parte”?", <>O documento é maior que a janela do modelo, então o fim ficou de fora. Use um modelo com janela maior.</>],
  ["Mudei o dicionário. Perco a revisão?", <>Não. Cada versão guarda as próprias extrações. Ao extrair de novo, o que você já conferiu é aproveitado quando dá para comparar.</>],
  ["O texto do PDF saiu embaralhado.", <>Alguns PDFs trazem uma camada de texto ruim. Na revisão, abra “Ver texto lido” e clique em “Ler de novo pela imagem”. Depois extraia outra vez.</>],
];

export function Ajuda() {
  return (
    <>
      <Cabecalho titulo="Ajuda" descricao={<>A documentação completa está em <a className="text-azul-700 underline" href={DOCS} target="_blank" rel="noreferrer">{DOCS.replace("https://", "")}</a>. A API está descrita em <a className="text-azul-700 underline" href="/api/docs" target="_blank" rel="noreferrer">/api/docs</a>.</>} />
      <div data-passeio="perguntas" className="cartao max-w-3xl divide-y divide-linha">
        {PERGUNTAS.map(([p, r]) => <details key={p} className="group px-5 py-4"><summary className="font-medium text-marinho">{p}</summary><p className="mt-2">{r}</p></details>)}
      </div>
    </>
  );
}
