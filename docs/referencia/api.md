# API

A interface usa a mesma API que você. A descrição completa e sempre atual está no seu Verum, em <http://localhost:8321/api/docs>, e em formato OpenAPI em `/api/openapi.json`.

Não há autenticação: só este computador alcança a API. Pedidos vindos de outros sites são recusados.

## Principais rotas

| Rota | Faz |
|---|---|
| `GET /api/diagnostico` | Confere tudo |
| `GET`, `POST /api/temas` | Lista e cria temas |
| `POST /api/temas/{id}/dicionarios` | Grava uma versão do dicionário |
| `POST /api/dicionarios/validar` | Confere um dicionário sem gravar |
| `GET`, `POST /api/documentos` | Lista e envia PDFs |
| `POST /api/lotes/estimar` | Custo previsto |
| `POST /api/lotes` | Começa uma extração |
| `GET /api/fila` | O que está andando. `parada: true` quer dizer que terminou |
| `GET /api/documentos/{id}/revisao` | Valores extraídos, trechos e avaliações |
| `PUT /api/extracoes/{id}/avaliacoes` | Grava avaliações e correções |
| `GET /api/temas/{id}/exportar?formato=json` | Dados com as correções |
| `GET /api/temas/{id}/inconsistencias` | O que as regras acharam |
| `GET /api/armazenamento/copia.zip` | Cópia completa |

Os erros vêm como `{"detail": "mensagem em português"}`, com o código HTTP correspondente.

## Exemplo em Python

```python
import time
from pathlib import Path

import httpx

api = httpx.Client(base_url="http://localhost:8321/api", timeout=600)

def ok(r):
    if r.is_error:
        raise RuntimeError(r.text)
    return r.json()

def esperar():
    while not ok(api.get("/fila"))["parada"]:
        time.sleep(1)

tema = ok(api.post("/temas", json={"nome": "Acórdãos", "modelo_pronto": "decisao"}))["id"]
for pdf in Path("acordaos").glob("*.pdf"):
    with pdf.open("rb") as f:
        ok(api.post("/documentos", data={"tema_id": tema}, files={"arquivos": f}))
esperar()

print(ok(api.post("/lotes/estimar", json={"tema_id": tema}))["custo_usd"])
ok(api.post("/lotes", json={"tema_id": tema}))
esperar()

dados = ok(api.get(f"/temas/{tema}/exportar", params={"formato": "json"}))
for doc in dados["documentos"]:
    print(doc["arquivo"], doc["saida"])
```

Em R, use o pacote [httr2](https://httr2.r-lib.org/) com as mesmas rotas, ou leia a planilha exportada.
