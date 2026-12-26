export type Passo = { alvo?: string; titulo: string; texto: string };
export type Caixa = { x: number; y: number; w: number; h: number };

/** O tutorial de cada tela. `alvo` casa com `data-passeio`; passo cujo alvo não está na tela é pulado. */
export const PASSEIOS: Record<string, Passo[]> = {
  inicio: [
    { titulo: "Boas-vindas ao Verum AI", texto: "Ele lê uma pilha de PDFs e devolve uma planilha. Você diz o que quer saber, um modelo de IA preenche e você confere." },
    { alvo: "exemplos", titulo: "Comece pelos exemplos", texto: "São cinco processos fictícios com tudo pronto. É a forma mais rápida de conhecer as telas, sem chave e sem custo." },
    { alvo: "criar-tema", titulo: "Ou vá direto aos seus documentos", texto: "Um tema reúne documentos do mesmo tipo, como sentenças de homicídio, e a lista do que extrair deles." },
    { alvo: "chave", titulo: "A chave é sua", texto: "Para usar IA nos seus documentos, cole a chave de um provedor. Você paga direto a ele, e há um teto mensal de gasto." },
    { alvo: "ajuda-da-tela", titulo: "Este botão está em todas as telas", texto: "Clique no ? sempre que quiser uma explicação da tela em que está." },
  ],
  painel: [
    { alvo: "titulo", titulo: "O painel do tema", texto: "Um resumo do que já foi feito e de como o modelo está se saindo." },
    { alvo: "tema", titulo: "Trocar de tema", texto: "Cada tema tem os próprios documentos e o próprio dicionário. O botão + cria outro." },
    { alvo: "proximo", titulo: "O próximo passo", texto: "Esta faixa sempre diz o que dá para fazer agora." },
    { alvo: "numeros", titulo: "Os números", texto: "O acerto conta só o que você avaliou na revisão. Sem revisão, ele não aparece." },
    { alvo: "acerto", titulo: "Onde o modelo erra", texto: "As variáveis com menos acerto vêm primeiro. São as instruções a melhorar no dicionário." },
    { alvo: "mapa", titulo: "O mapa", texto: "Cada linha é um documento e cada coluna, uma variável. Clique no nome para abrir a revisão." },
  ],
  dicionario: [
    { alvo: "titulo", titulo: "O dicionário", texto: "É a lista do que você quer saber de cada documento. O modelo preenche exatamente isto." },
    { alvo: "montar", titulo: "Montar com IA", texto: "Descreva a pesquisa em português e receba uma proposta para ajustar. Precisa de uma chave." },
    { alvo: "campos", titulo: "Blocos e variáveis", texto: "Abra uma variável para escrever a instrução. Diga o que é, onde aparece e como decidir nos casos difíceis. Listas servem para o que se repete, como vítimas." },
    { alvo: "versoes", titulo: "Nada se perde", texto: "Cada mudança salva vira uma versão, com as extrações dela." },
    { alvo: "salvar", titulo: "Salve antes de extrair", texto: "A extração usa a última versão salva. O botão acende quando há algo novo." },
  ],
  documentos: [
    { alvo: "titulo", titulo: "Os documentos", texto: "Aqui você envia os PDFs e pede a extração." },
    { alvo: "enviar", titulo: "Envie os PDFs", texto: "Clique aqui ou arraste os arquivos para a tela. Digitalizados também servem." },
    { alvo: "extrair", titulo: "Extraia os dados", texto: "Antes de começar aparecem o modelo e o custo previsto. Nada é gasto sem você confirmar." },
    { alvo: "filtro", titulo: "Encontre um documento", texto: "Busque pelo nome ou filtre pela situação." },
    { alvo: "lista", titulo: "Acompanhe a situação", texto: "Processado quer dizer que os dados já estão prontos para exportar. Revisar é opcional: clique no nome para conferir." },
  ],
  revisao: [
    { alvo: "titulo", titulo: "A revisão", texto: "Confira o que o modelo respondeu com o documento ao lado. Você pode revisar tudo ou só uma amostra." },
    { alvo: "pagina", titulo: "O documento", texto: "Ao clicar numa variável, a página certa abre com o trecho citado marcado." },
    { alvo: "variaveis", titulo: "Julgue cada resposta", texto: "Correto, parcial ou incorreto. Se estiver errada, escreva o valor certo: é ele que vai para a planilha." },
    { alvo: "progresso", titulo: "O que falta", texto: "Mostre só o que falta ou, depois de ler tudo, aprove o resto de uma vez." },
    { alvo: "teclado", titulo: "Mais rápido pelo teclado", texto: "As setas andam entre as variáveis. C, P e I marcam correto, parcial e incorreto." },
    { alvo: "vizinhos", titulo: "Outro documento", texto: "O que você marcou já está salvo. É só seguir em frente." },
  ],
  regras: [
    { alvo: "titulo", titulo: "As inconsistências", texto: "Regras que procuram contradições nos dados, como uma denúncia anterior ao crime. Rodam no seu computador, sem custo." },
    { alvo: "nova-regra", titulo: "Crie uma regra", texto: "Escreva em português o que não pode acontecer. A IA transforma em código, e você testa antes de salvar." },
    { alvo: "resultado", titulo: "O que foi encontrado", texto: "Cada item leva ao documento. O erro pode ser da extração ou do próprio processo: quem decide é você." },
  ],
  exportar: [
    { alvo: "titulo", titulo: "A planilha", texto: "Baixe os dados já com as suas correções." },
    { alvo: "formato", titulo: "O formato", texto: "Excel para abrir e ler, CSV para R e Python, JSON para programas." },
    { alvo: "versao", titulo: "A versão do dicionário", texto: "As colunas mudam com o dicionário, então cada arquivo traz uma versão só." },
    { alvo: "so-revisados", titulo: "Com ou sem revisão", texto: "Por padrão entram todos os documentos processados. Marque aqui para levar só os que você revisou por inteiro." },
  ],
  configuracoes: [
    { alvo: "titulo", titulo: "As configurações", texto: "Chaves, modelo, gastos e os seus dados." },
    { alvo: "chaves", titulo: "As chaves de API", texto: "Cole a chave de um provedor e teste. Ela fica só neste computador e não entra nas cópias de segurança." },
    { alvo: "modelo", titulo: "O modelo padrão", texto: "Comece por um barato e suba se o acerto não bastar. O preço aparece aqui, inclusive o de modelos novos." },
    { alvo: "leitura", titulo: "Com ou sem OCR", texto: "O modelo pode receber o texto reconhecido no seu computador ou o PDF original. Nos digitalizados ruins, o original costuma acertar mais." },
    { alvo: "limites", titulo: "O teto mensal", texto: "Quando o gasto do mês chega nele, a extração para." },
    { alvo: "armazenamento", titulo: "Os seus dados", texto: "Tudo fica numa pasta comum. Baixe a cópia completa de vez em quando e guarde fora deste computador." },
  ],
  ajuda: [
    { alvo: "titulo", titulo: "A ajuda", texto: "A documentação completa está no endereço desta frase, com guias passo a passo." },
    { alvo: "perguntas", titulo: "Perguntas comuns", texto: "Clique numa pergunta para ver a resposta." },
  ],
};

/** Qual tutorial vale para o endereço. */
export function passeioDe(caminho: string): string | null {
  if (caminho === "/") return "inicio";
  const [a, , c] = caminho.split("/").filter(Boolean);
  const nome = a === "temas" ? (c ?? "painel") : a!;
  return nome !== "inicio" && Object.hasOwn(PASSEIOS, nome) ? nome : null;
}

const FOLGA = 14;
const MARGEM = 12;
const entre = (v: number, min: number, max: number) => Math.max(min, Math.min(v, Math.max(min, max)));

/** Onde pôr o cartão sem cobrir o alvo. Se nenhum lado couber, ele fica embaixo, por cima. */
export function lugarDoCartao(alvo: Caixa | null, cartao: { w: number; h: number }, tela: { w: number; h: number }): { x: number; y: number } {
  if (!alvo) return { x: Math.max(MARGEM, (tela.w - cartao.w) / 2), y: Math.max(MARGEM, (tela.h - cartao.h) / 2) };
  const x = entre(alvo.x + alvo.w / 2 - cartao.w / 2, MARGEM, tela.w - cartao.w - MARGEM);
  const y = entre(alvo.y + alvo.h / 2 - cartao.h / 2, MARGEM, tela.h - cartao.h - MARGEM);
  const abaixo = alvo.y + alvo.h + FOLGA, acima = alvo.y - FOLGA - cartao.h;
  const direita = alvo.x + alvo.w + FOLGA, esquerda = alvo.x - FOLGA - cartao.w;
  if (abaixo + cartao.h + MARGEM <= tela.h) return { x, y: abaixo };
  if (acima >= MARGEM) return { x, y: acima };
  if (direita + cartao.w + MARGEM <= tela.w) return { x: direita, y };
  if (esquerda >= MARGEM) return { x: esquerda, y };
  return { x, y: Math.max(MARGEM, tela.h - cartao.h - MARGEM) };
}
