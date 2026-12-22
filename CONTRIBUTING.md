# Contribuir

Obrigado pelo interesse. Para mudança grande, abra uma issue antes, para combinar o caminho.

## Preparar

Você precisa de [uv](https://docs.astral.sh/uv/), Node 24, Docker e Tesseract com português (`tesseract-ocr-por`).

```bash
cd servidor && uv sync && uv run verum servir      # API em http://localhost:8321
cd interface && npm ci && npm run dev              # telas com recarga automática
```

## Antes de abrir a PR

```bash
cd servidor && uv run ruff check . && uv run pytest
cd interface && npm run lint && npm test && npm run build
./scripts/testar-docker.sh
cd interface && npm run e2e
```

- Conserto de erro vem com um teste que falhava antes.
- Código, telas e documentação em português, com frases curtas.
- Nenhum documento real, nome de pessoa ou chave no repositório.
- Mudança que toca nos dados da pessoa explica na PR o que acontece se faltar luz no meio.

As imagens da documentação são refeitas por `npm run fotos`, em `interface/`.
