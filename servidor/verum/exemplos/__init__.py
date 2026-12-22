"""Documentos fictícios, para conhecer a ferramenta sem chave e sem dado real."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from verum import banco, preferencias
from verum.modelos import Tema

NOME = "Exemplo: homicídios fictícios"


def carregar() -> dict:
    from verum.api.documentos import guardar
    from verum.api.temas import criar_tema

    with banco.escrever() as s:
        tema = s.scalar(select(Tema).where(Tema.nome == NOME)) or criar_tema(
            s, NOME, "Processos inventados. Nenhuma pessoa ou caso é real.", "homicidio"
        )
        if not preferencias.todas(s)["provedor"]:
            preferencias.mudar(s, {"provedor": "demo", "modelo": "demonstracao"})
        tema_id = tema.id
    itens = []
    for pdf in sorted(Path(__file__).parent.glob("*.pdf")):
        with pdf.open("rb") as f:
            itens.append(guardar(tema_id, pdf.name, f))
    return {"tema_id": tema_id, "documentos": itens}
