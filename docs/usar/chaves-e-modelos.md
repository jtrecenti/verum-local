# Chaves, modelos e custo

Você usa a sua conta no provedor e paga direto a ele. O Verum não cobra nem vê a cobrança.

## Conseguir uma chave

| Provedor | Onde criar |
|---|---|
| OpenAI | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| Anthropic | [platform.claude.com](https://platform.claude.com/settings/keys) |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |

Crie uma chave só para o Verum, com limite de gasto no painel do provedor. Uma assinatura do ChatGPT, do Claude ou do Gemini não inclui uso da API: a cobrança é separada.

## Guardar a chave

=== "Na tela"

    **Configurações**, provedor, **Configurar**. Cole e clique em **Guardar e testar**.

=== "No terminal"

    ```bash
    docker compose exec verum verum chave openai
    ```

    A chave é lida sem aparecer na tela nem ficar no histórico.

=== "No arquivo .env"

    ```bash
    cp .env.example .env    # preencha OPENAI_API_KEY e ligue de novo
    docker compose up -d
    ```

    A chave do `.env` vale no lugar da digitada na tela.

Depois de guardada, a chave nunca mais aparece inteira, só os quatro últimos caracteres. Ela fica num volume do Docker separado dos dados e não entra nas cópias de segurança.

!!! warning "O que isso não protege"
    A chave não é criptografada em disco. Quem tem acesso de administrador ao seu computador consegue lê-la.

## Escolher o modelo

Preços em dólares por milhão de tokens, conferidos em **22/12/2026** nas páginas da [OpenAI](https://developers.openai.com/api/docs/pricing), da [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) e do [Google](https://aistudio.google.com/docs/pricing).

| Modelo | Entrada | Saída | Observação |
|---|---:|---:|---|
| GPT-6 Luna | 0,10 | 0,50 | Acima de 272 mil tokens, o dobro na entrada e 50% a mais na saída |
| GPT-6.1 Terra | 1,00 | 5,00 | Acima de 272 mil tokens, o dobro na entrada e 50% a mais na saída |
| GPT-6.2 Sol | 2,00 | 10,00 | Acima de 272 mil tokens, o dobro na entrada e 50% a mais na saída |
| Claude Haiku 5.5 | 0,10 | 0,50 | Cinco vezes mais acima de 100 mil tokens |
| Claude Sonnet 5.6 | 2,00 | 10,00 | |
| Claude Opus 5.6 | 4,00 | 20,00 | |
| Gemini 3.5 Flash-Lite | 0,30 | 2,50 | |
| Gemini 3.8 Flash | 0,75 | 3,75 | Dobra em 01/01/2027 |
| Gemini 4 Hydrogen | 1,50 | 7,50 | |

Qualquer outro modelo do provedor funciona: digite o nome dele. O preço e a janela dele são procurados sozinhos.

### Preço de modelos novos

A chave de API não serve para isso: nenhum dos três provedores informa preço por ela. Quando aparece um modelo fora da tabela acima, o Verum baixa duas tabelas públicas, a do [models.dev](https://models.dev) e a do [LiteLLM](https://github.com/BerriAI/litellm), e guarda por um dia. O pedido não leva a chave, o nome do modelo nem nada seu.

- A tabela acima, conferida na página oficial, vale na frente. O preço que você informar vale na frente de todos.
- As tabelas públicas são mantidas por voluntários e podem errar. A tela mostra de onde veio o preço e o link da página oficial.
- Se ninguém souber o preço, informe os dois valores em **Corrigir preço ou janela**. Deixe em branco para desfazer. Sem preço, o custo não aparece e o teto não funciona.
- Para não baixar nada, grave `VERUM_BUSCAR_PRECOS=false` no `.env`.

**Por onde começar:** teste um modelo barato em alguns documentos e revise. Suba de modelo só se o acerto não bastar. O Painel compara os modelos lado a lado.

## Teto mensal

O teto começa em US$ 10 por mês e fica em **Limites**. Antes de cada documento, o Verum soma o gasto do mês e para se o teto foi atingido. O que já estava com o modelo nessa hora termina, então o gasto pode passar um pouco.

Tudo que o provedor cobra entra na soma: extrações, respostas inválidas, dicionários e regras montados com IA. Excluir um documento não diminui o gasto.

O teto só vê os gastos feitos pelo Verum. Mantenha também o limite no painel do provedor.

## Modelo no seu computador

Com o [Ollama](https://ollama.com) ou o [LM Studio](https://lmstudio.ai), nenhum texto sai da sua máquina.

1. Instale o Ollama e baixe um modelo que caiba na sua memória, com `ollama pull NOME`.
2. Aumente a janela de contexto. O padrão é pequeno, e o Ollama corta o que não cabe **sem avisar**.
3. Em **Configurações**, abra **Servidor compatível** e informe o endereço:

    | Programa | Endereço |
    |---|---|
    | Ollama | `http://host.docker.internal:11434/v1` |
    | LM Studio | `http://host.docker.internal:1234/v1` |

4. Em **Modelo padrão**, escolha o servidor compatível e digite o nome do modelo. Em **Corrigir preço ou janela**, informe a mesma janela do passo 2 e preço zero.

=== "Linux (systemd)"

    ```bash
    sudo systemctl edit ollama
    ```

    ```ini
    [Service]
    Environment="OLLAMA_CONTEXT_LENGTH=32768"
    Environment="OLLAMA_HOST=172.17.0.1"
    ```

    ```bash
    sudo systemctl restart ollama
    ```

    O `OLLAMA_HOST` faz o Ollama atender o contêiner. O endereço `172.17.0.1` é o do Docker na instalação padrão. Não use `0.0.0.0`, que abriria o Ollama para a rede toda.

=== "Windows e macOS"

    Nas configurações do aplicativo do Ollama, aumente **Context length** para 32 mil ou mais. O endereço acima funciona sem outro ajuste.

!!! warning "Modelos pequenos erram mais"
    Um modelo que roda num notebook comum erra mais que os da nuvem, principalmente em documentos longos. Revise mais. Dividir o dicionário em temas menores ajuda.

Serviços que falam a API da OpenAI, como o OpenRouter, também entram por aqui. Nesse caso o texto sai do computador.
