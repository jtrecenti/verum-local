"""Preferências da pessoa, guardadas no banco."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from verum.modelos import Preferencia

PADROES: dict[str, Any] = {
    "provedor": "",
    "modelo": "",
    "esforco": "low",
    "envio": "texto",
    "paralelismo": 4,
    "teto_mensal_usd": 10.0,
    "precos": {},
    "janelas": {},
}


def todas(s: Session) -> dict[str, Any]:
    guardadas = {p.nome: p.valor for p in s.query(Preferencia) if p.nome in PADROES}
    return PADROES | guardadas


def mudar(s: Session, novas: dict[str, Any]) -> None:
    for nome, valor in novas.items():
        if nome not in PADROES:
            raise KeyError(nome)
        s.merge(Preferencia(nome=nome, valor=valor))
