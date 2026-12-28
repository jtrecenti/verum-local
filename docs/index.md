# Verum AI

O Verum AI transforma uma pilha de PDFs em planilha. Você diz o que quer saber de cada documento, um modelo de IA preenche, você confere com a página ao lado e exporta.

Ele roda no seu computador, sem cadastro e sem senha. A chave de IA é sua, e os documentos ficam numa pasta sua.

![Tela de revisão: a página do PDF com o trecho marcado, ao lado das variáveis extraídas](imagens/revisao.png)

## Em dois minutos

<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/8JDAx_NTG1o" title="Verum AI em dois minutos" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe></div>

## Como funciona

```mermaid
flowchart LR
    A["Dicionário<br/>o que você quer saber"] --> C
    B["PDFs<br/>inclusive digitalizados"] --> C["Extração<br/>modelo de IA"]
    C --> D["Revisão<br/>você confere"]
    D --> E["Planilha<br/>Excel, CSV ou JSON"]
    D -. "onde o modelo erra" .-> A
```

1. **Dicionário.** A lista de variáveis: nome, tipo e uma instrução em português para cada uma.
2. **Documentos.** O texto é lido na sua máquina. Página digitalizada passa por reconhecimento de texto, ou vai inteira ao modelo, se você preferir.
3. **Extração.** O modelo que você escolheu preenche o dicionário. O custo previsto aparece antes.
4. **Revisão.** Cada valor pode vir com a página e o trecho de onde saiu. O Verum confere se o trecho existe mesmo.
5. **Exportação.** Uma linha por documento, com uma aba para cada lista.

## Começar em três comandos

```bash
git clone https://github.com/jtrecenti/verum-local.git
cd verum-local
docker compose up -d --build
```

Abra <http://localhost:8321> e clique em **Carregar exemplos**. São cinco processos fictícios que funcionam sem chave nenhuma.

[Instalar passo a passo](comecar/instalar.md){ .md-button .md-button--primary }
[Fazer o primeiro projeto](comecar/primeiro-projeto.md){ .md-button }

## O que sai do seu computador

| O quê | Onde acontece |
|---|---|
| PDFs, dicionários, extrações e revisões | Na pasta `verum-dados`, no seu computador |
| Leitura do PDF e reconhecimento de texto | No seu computador |
| Extração com OpenAI, Anthropic ou Google | O **texto** do documento vai para o provedor escolhido. Se você [escolher assim](usar/extracao.md#com-ou-sem-ocr), vai o arquivo PDF |
| Extração com Ollama ou LM Studio | No seu computador |
| Preço de um modelo novo | O Verum baixa uma tabela pública. Nada seu vai no pedido |
| Estatísticas de uso | Não existem |

Se os documentos são sigilosos, veja [como usar um modelo local](usar/chaves-e-modelos.md#modelo-no-seu-computador).
