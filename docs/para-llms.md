# Para LLMs

Esta página é para agentes como Claude Code, Codex e Gemini CLI. Eles conseguem instalar e operar o Verum sozinhos.

## O que pedir ao agente

> Instale o Verum Local seguindo https://jtrecenti.github.io/verum-local/para-llms/ e me avise quando eu puder abrir. Depois me ajude a montar um dicionário para os PDFs da pasta `~/acordaos`.

## Instruções para o agente

--8<-- "AGENTS.md:operar"

## Montar um dicionário com a pessoa

1. Leia de 3 a 5 documentos com ela antes de propor variáveis.
2. Proponha de 5 a 10 variáveis, com categorias fechadas e uma opção "Sem informação".
3. Mostre o dicionário e espere a aprovação.
4. Grave, extraia uma amostra pequena e peça a revisão na tela.
5. Leia o acerto em `GET /api/temas/{id}/painel` e melhore as instruções das variáveis que mais erram.

O formato está em [Dicionário](usar/dicionario.md#json).

## Arquivos para máquinas

- [`llms.txt`](https://jtrecenti.github.io/verum-local/llms.txt): índice da documentação.
- `http://localhost:8321/api/openapi.json`: a API completa, no Verum ligado.
- [`AGENTS.md`](https://github.com/jtrecenti/verum-local/blob/main/AGENTS.md): o mesmo guia, mais as regras para quem mexe no código.
