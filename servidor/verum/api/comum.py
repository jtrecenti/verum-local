from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from verum.modelos import Base


class Corpo(BaseModel):
    """Corpo de pedido: campo desconhecido é erro, para um agente não errar em silêncio."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def buscar[T: Base](s: Session, tabela: type[T], id_: Any, nome: str) -> T:
    achado = s.get(tabela, id_)
    if achado is None:
        raise HTTPException(404, f"{nome} não encontrado(a).")
    return achado


def iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None
