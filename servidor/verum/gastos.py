"""O livro de gastos: uma linha por resposta paga, inclusive a que não serviu.

É dele que saem o gasto do mês e o teto. Somar as extrações não basta: resposta
inválida também é cobrada, e excluir um documento não devolve o dinheiro.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from verum import banco, catalogo, preferencias
from verum.modelos import Gasto


def do_mes(s: Session) -> float:
    hoje = datetime.now().astimezone()
    inicio = hoje.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    return s.scalar(
        select(func.coalesce(func.sum(Gasto.custo_usd), 0.0)).where(Gasto.criado_em >= inicio)
    )


def registrar(provedor: str, modelo: str, uso: str, entrada: int, saida: int) -> None:
    if provedor == "demo" or not (entrada or saida):
        return
    with banco.escrever() as s:
        precos = preferencias.todas(s)["precos"]
        s.add(Gasto(provedor=provedor, modelo=modelo, uso=uso, tokens_entrada=entrada,
                    tokens_saida=saida,
                    custo_usd=catalogo.custo(provedor, modelo, entrada, saida, precos=precos)))


def teto_atingido(s: Session, provedor: str, modelo: str) -> str:
    """Vazio se pode gastar; senão, a explicação para a pessoa."""
    p = preferencias.todas(s)
    teto = p["teto_mensal_usd"]
    gratis = catalogo.custo(provedor, modelo, 1, 1, precos=p["precos"]) == 0
    if not teto or gratis or do_mes(s) < teto:
        return ""
    return (f"O gasto do mês chegou ao teto de US$ {teto:.2f}. "
            "Aumente o teto em Configurações para continuar.")
