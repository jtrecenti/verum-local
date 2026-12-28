<p align="center"><img src="interface/public/icone.svg" width="72" alt=""></p>
<h1 align="center">Verum AI</h1>
<p align="center">De PDF a planilha com IA, no seu computador e com a sua chave.</p>
<p align="center">
  <a href="https://github.com/jtrecenti/verum-local/actions/workflows/ci.yml"><img src="https://github.com/jtrecenti/verum-local/actions/workflows/ci.yml/badge.svg" alt="Testes"></a>
  <a href="https://jtrecenti.github.io/verum-local/"><img src="https://img.shields.io/badge/documenta%C3%A7%C3%A3o-site-20618a" alt="Documentação"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-0e2b47" alt="Licença MIT"></a>
</p>

Você diz o que quer saber de cada documento. Um modelo de IA preenche, você confere com a página ao lado e exporta para o Excel. Sem cadastro, sem senha e sem servidor de ninguém no meio.

![Revisão: a página do PDF com o trecho marcado, ao lado das variáveis extraídas](docs/imagens/revisao.png)

**[Ver o vídeo de dois minutos](https://youtu.be/8JDAx_NTG1o)**

## Começar

Só precisa do [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
git clone https://github.com/jtrecenti/verum-local.git
cd verum-local
docker compose up -d --build
```

Abra <http://localhost:8321> e clique em **Carregar exemplos**. Funciona sem chave. Para os seus documentos, guarde uma chave em **Configurações**.

## O que ele faz

- **Dicionário** de variáveis com versões, montado à mão ou com ajuda da IA.
- **PDF com texto ou digitalizado.** O reconhecimento de texto roda na sua máquina. Se a cópia é ruim, dá para mandar o PDF original ao modelo.
- **OpenAI, Anthropic, Google** ou um modelo local, com Ollama ou LM Studio.
- **Custo antes de gastar**, e um teto mensal que para a fila.
- **Revisão com prova.** O trecho citado aparece marcado na página, e o Verum acusa citação que não existe.
- **Acerto medido** por variável, modelo e versão do dicionário.
- **Regras** que procuram contradições, como uma denúncia anterior ao crime.
- **Excel, CSV e JSON.** E também linha de comando e API.

## Onde ficam os seus dados

Na pasta `verum-dados`, ao lado do `compose.yaml`. O contêiner é descartável: atualizar, recriar ou apagar não mexe nela.

```mermaid
flowchart LR
    V["Contêiner<br/>(descartável)"] <--> D["verum-dados/<br/>PDFs, banco e cópias"]
    V <--> K["volume verum-chaves<br/>chaves de API"]
    V -- "só o texto, só na extração" --> P["Provedor de IA<br/>que você escolheu"]
    D -. "Baixar cópia completa" .-> Z["cópia .zip<br/>guarde fora do computador"]
```

- Uma cópia do banco por dia, automática. Ficam as 14 últimas.
- **Configurações > Baixar cópia completa** gera um `.zip` com tudo, menos as chaves.
- Não ligue o Verum numa pasta do Dropbox, OneDrive ou Google Drive. Guarde lá a cópia.

Detalhes em [Armazenamento](https://jtrecenti.github.io/verum-local/armazenamento/).

## Para LLMs

Diga ao seu agente (Claude Code, Codex, Gemini CLI):

> Leia o AGENTS.md de https://github.com/jtrecenti/verum-local, instale o Verum AI e me avise quando eu puder abrir.

Instalar e provar que funciona, sem chave e sem custo:

```bash
docker compose up -d --build --wait
v() { docker compose exec -T verum verum "$@"; }
v diagnostico --json
v exemplos --json && v esperar
v extrair --tema "Exemplo: homicídios fictícios" --provedor demo --modelo demonstracao --esperar --json
v exportar --tema "Exemplo: homicídios fictícios" --formato json --saida - > exemplo.json
```

Regras para o agente:

1. Nunca peça nem leia a chave de API. A pessoa a cola em <http://localhost:8321/configuracoes>.
2. Extração na nuvem custa dinheiro. Rode `v extrair --tema ID --estimar --json`, mostre o custo e espere o sim.
3. Nunca apague `verum-dados` nem rode `docker compose down -v`.

O guia completo, com o uso em documentos próprios e os erros comuns, está em [AGENTS.md](AGENTS.md). Há também um [llms.txt](https://jtrecenti.github.io/verum-local/llms.txt).

## Dia a dia

| Para | Comando |
|---|---|
| Ligar | `docker compose up -d` |
| Desligar | `docker compose down` |
| Atualizar | `git pull && docker compose up -d --build` |
| Conferir | `docker compose exec verum verum diagnostico` |

## Segurança

Não há senha porque só o seu computador alcança o Verum. **Não abra a porta para a rede.** A extração na nuvem envia o texto dos documentos ao provedor, ou o PDF, se você escolher. Para não enviar nada, use um [modelo local](https://jtrecenti.github.io/verum-local/usar/chaves-e-modelos/#modelo-no-seu-computador).

## Contribuir

Veja [CONTRIBUTING.md](CONTRIBUTING.md) e a [arquitetura](https://jtrecenti.github.io/verum-local/desenvolvimento/arquitetura/). Falha de segurança: [SECURITY.md](SECURITY.md).

Licença [MIT](LICENSE).
