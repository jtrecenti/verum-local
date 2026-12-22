# Testes

| Camada | O que prova | Onde |
|---|---|---|
| Servidor | Regras, fila, cópias, segurança | `servidor/testes` |
| Interface | Conversão do dicionário e formatos | `interface/src/lib/*.test.ts` |
| Docker | Dados sobrevivem ao que costuma apagá-los | `scripts/testar-docker.sh` |
| Navegador | O caminho da pessoa, do começo ao fim | `interface/e2e` |
| Provedores | Extração de verdade em cada modelo | `servidor/testes/test_reais.py` |

## Rodar

```bash
cd servidor && uv run pytest
cd interface && npm ci && npm test
./scripts/testar-docker.sh
cd interface && npx playwright install chromium && npm run e2e
```

Os dois últimos usam a imagem de verdade, com pastas temporárias. Nunca tocam em `verum-dados`.

## O teste do Docker

1. Extrai, revisa, apaga o contêiner e recria. Tudo tem de estar igual, inclusive a chave.
2. Mata o contêiner no meio do trabalho. Ao voltar, a fila termina.
3. Liga um segundo na mesma pasta. Ele tem de se recusar.
4. Faz a cópia, começa numa pasta vazia e restaura. Tudo tem de estar igual.
5. Liga sem montar a pasta. O aviso tem de aparecer.

"Igual" compara documentos, valores, revisões e a soma de cada PDF.

## No navegador

Os testes usam o Chromium pelo [Playwright](https://playwright.dev). Um erro de JavaScript em qualquer página reprova o teste. Eles cobrem:

- o caminho completo, dos exemplos à planilha baixada;
- dicionário montado à mão, versões e JSON;
- envio, recusa, repetição e arrastar;
- chave que não vaza e modelo local, com um servidor falso no lugar do Ollama;
- cópia, exclusão e restauração;
- o que a pessoa digitou não se perde com servidor lento, queda do servidor ou clique errado;
- acessibilidade WCAG 2.1 AA em todas as telas, com o [axe](https://github.com/dequelabs/axe-core);
- telas no tamanho de celular;
- outro site tentando alcançar o Verum.

## Provedores de verdade

```bash
cd servidor && VERUM_TESTES_REAIS=1 uv run pytest -m reais
```

Precisa das chaves no ambiente e gasta alguns centavos de dólar. Não roda na integração contínua.
