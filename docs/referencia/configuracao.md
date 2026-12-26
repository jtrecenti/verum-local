# Variáveis de ambiente

Vão no arquivo `.env`, ao lado do `compose.yaml`. Todas são opcionais. Depois de mudar, rode `docker compose up -d`.

| Variável | Padrão | Para quê |
|---|---|---|
| `OPENAI_API_KEY` | | Chave da OpenAI |
| `ANTHROPIC_API_KEY` | | Chave da Anthropic |
| `GEMINI_API_KEY` | | Chave do Google |
| `VERUM_COMPATIVEL_URL` | | Endereço do servidor compatível, terminado em `/v1` |
| `VERUM_COMPATIVEL_CHAVE` | | Chave do servidor compatível, se houver |
| `VERUM_PORTA` | `8321` | Porta no seu computador |
| `VERUM_PASTA` | `./verum-dados` | Pasta dos dados |
| `VERUM_HOSTS` | | Outros nomes aceitos no endereço, separados por vírgula. [Leia antes](../desenvolvimento/seguranca.md#abrir-para-a-rede) |
| `VERUM_BUSCAR_PRECOS` | `true` | Baixar a [tabela pública de preços](../usar/chaves-e-modelos.md#preco-de-modelos-novos) quando aparece um modelo novo |
| `PUID`, `PGID` | dono da pasta | Dono dos arquivos criados, no Linux |
| `TZ` | `America/Sao_Paulo` | Fuso horário |

Chave definida aqui vale no lugar da digitada na tela.

As preferências da tela (modelo padrão, teto, quantos documentos ao mesmo tempo) ficam no banco e vão junto na cópia de segurança.
