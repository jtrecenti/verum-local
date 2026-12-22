"""Regras de conferência: a função ``verificar(doc)`` rodando em área isolada.

O código de uma regra pode ter sido escrito por um modelo de IA ou importado de
outra pessoa, então duas barreiras independentes:

1. o texto só passa se cada construção estiver numa lista do que é permitido;
2. roda em outro processo, sem variáveis de ambiente (onde estariam as chaves), com
   teto de memória e de tempo, e sem poder abrir nenhum arquivo ou conexão.
"""

from __future__ import annotations

import ast
import inspect
import json
import subprocess
import sys
import tempfile
from typing import Any

from verum.nucleo.numeros import ler_numero

SEGUNDOS = 10
MEMORIA = 512 * 1024 * 1024

FUNCOES = {
    "len", "str", "int", "float", "bool", "list", "dict", "set", "tuple", "min", "max", "sum",
    "abs", "round", "sorted", "any", "all", "enumerate", "zip", "range", "isinstance", "reversed",
}
AJUDANTES = {"data", "numero", "vazio", "simples", "dias"}
METODOS = {
    "get", "items", "keys", "values", "append", "extend", "add", "count", "index",
    "lower", "upper", "strip", "split", "startswith", "endswith", "replace", "join", "isdigit",
    "days", "day", "month", "year", "weekday",
}
_NOS = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign,
    ast.For, ast.While, ast.If, ast.Expr, ast.Pass, ast.Break, ast.Continue, ast.BoolOp, ast.BinOp,
    ast.UnaryOp, ast.IfExp, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp,
    ast.GeneratorExp, ast.comprehension, ast.Compare, ast.Call, ast.keyword, ast.FormattedValue,
    ast.JoinedStr, ast.Constant, ast.Attribute, ast.Subscript, ast.Name, ast.List, ast.Tuple,
    ast.Slice, ast.Lambda, ast.expr_context, ast.boolop, ast.operator, ast.unaryop, ast.cmpop,
    ast.Starred,
)

_EXECUTOR = r'''
import json, re, resource, sys, unicodedata
from datetime import date

SEGUNDOS, MEMORIA = int(sys.argv[1]), int(sys.argv[2])
for limite, valor in ((resource.RLIMIT_CPU, SEGUNDOS), (resource.RLIMIT_FSIZE, 0),
                      (resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, MEMORIA)):
    try:
        resource.setrlimit(limite, (valor, valor))
    except (ValueError, OSError):  # o macOS recusa o teto de memoria
        pass

def data(x):
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", str(x or ""))
    n = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(x or ""))
    try:
        if n: return date(int(n[1]), int(n[2]), int(n[3]))
        if m: return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        pass
    return None

#NUMERO
numero = ler_numero

def simples(x):
    t = unicodedata.normalize("NFD", str(x if x is not None else ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().casefold()

def vazio(x):
    if x is None or x == [] or x == {}: return True
    return simples(x) in ("", "sem informacao", "nao informado", "nao consta", "nao se aplica", "null", "none")

def dias(a, b):
    a, b = (a if isinstance(a, date) else data(a)), (b if isinstance(b, date) else data(b))
    return (b - a).days if a and b else None

pedido = json.load(sys.stdin)
import builtins
# daqui em diante nenhum arquivo ou conexão a mais pode ser aberto: nem as chaves, nem a internet
try:
    resource.setrlimit(resource.RLIMIT_NOFILE, (3, 3))
except (ValueError, OSError):
    pass
livres = {n: getattr(builtins, n) for n in pedido["funcoes"]}
def montar(codigo):
    ns = {"__builtins__": dict(livres), "data": data, "numero": numero, "simples": simples,
          "vazio": vazio, "dias": dias}
    exec(compile(codigo, "<regra>", "exec"), ns)
    return ns["verificar"]

saida = []
for regra in pedido["regras"]:
    achados, erro = [], ""
    try:
        f = montar(regra["codigo"])
        for doc in pedido["documentos"]:
            r = f(json.loads(doc["dados"]))
            if r:  # None, False, 0, "" e [] dizem o mesmo: nada a apontar
                texto = "A regra foi violada." if r is True else str(r)
                achados.append({"documento": doc["id"], "motivo": texto[:500]})
    except Exception as e:
        erro = f"{type(e).__name__}: {e}"[:300]
    saida.append({"regra": regra["id"], "achados": achados, "erro": erro})
sys.stdout.write(json.dumps(saida))
'''.replace("#NUMERO", inspect.getsource(ler_numero))


class RegraRecusada(ValueError):
    pass


def conferir_codigo(codigo: str) -> None:
    """Levanta ``RegraRecusada`` com a linha e o motivo."""
    if len(codigo) > 10_000:
        raise RegraRecusada("A regra é grande demais.")
    try:
        arvore = ast.parse(codigo)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        raise RegraRecusada(f"O código tem um erro de sintaxe: {e}") from e

    corpo = arvore.body
    if len(corpo) != 1 or not isinstance(corpo[0], ast.FunctionDef) or corpo[0].name != "verificar":
        raise RegraRecusada("A regra precisa ter só uma função, chamada verificar(doc).")
    f = corpo[0]
    a = f.args
    if len(a.args) != 1 or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or f.decorator_list:
        raise RegraRecusada("A função verificar recebe só um argumento: doc.")

    criados = {f.name}
    for no in ast.walk(arvore):
        if isinstance(no, ast.arg):
            criados.add(no.arg)
        elif isinstance(no, ast.Name) and isinstance(no.ctx, ast.Store):
            criados.add(no.id)
        elif isinstance(no, ast.FunctionDef):
            criados.add(no.name)
    for no in ast.walk(arvore):
        linha = f" (linha {no.lineno})" if hasattr(no, "lineno") else ""
        if not isinstance(no, _NOS):
            raise RegraRecusada(f"Construção não permitida: {type(no).__name__}{linha}.")
        nome = (
            no.id if isinstance(no, ast.Name) else
            no.arg if isinstance(no, ast.arg) else
            no.name if isinstance(no, ast.FunctionDef) else None
        )
        if nome and nome.startswith("_"):
            raise RegraRecusada(f"Nome não permitido: {nome}{linha}.")
        if isinstance(no, ast.Attribute) and no.attr not in METODOS:
            raise RegraRecusada(f"Atributo não permitido: .{no.attr}{linha}.")
        if (
            isinstance(no, ast.Name) and isinstance(no.ctx, ast.Load)
            and no.id not in criados | FUNCOES | AJUDANTES
        ):
            raise RegraRecusada(f"Nome desconhecido: {no.id}{linha}.")


def rodar(regras: list[dict], documentos: list[dict]) -> list[dict]:
    """``regras``: ``{id, codigo}``; ``documentos``: ``{id, dados}``.

    Devolve, por regra, ``{regra, achados: [{documento, motivo}], erro}``.
    """
    prontas, saida = [], []
    for r in regras:
        try:
            conferir_codigo(r["codigo"])
            prontas.append(r)
        except RegraRecusada as e:
            saida.append({"regra": r["id"], "achados": [], "erro": str(e)})
    if not prontas:
        return saida
    docs = [{"id": d["id"], "dados": json.dumps(d["dados"])} for d in documentos]
    # todas juntas é o caminho rápido; se uma travar, cada uma roda sozinha para que a
    # culpada não leve as outras
    juntas = _processo(prontas, docs)
    if juntas is not None:
        return saida + juntas
    for r in prontas:
        saida += _processo([r], docs) or [
            {"regra": r["id"], "achados": [], "erro": "A regra demorou demais ou usou memória demais."}
        ]
    return saida


def _processo(regras: list[dict], documentos: list[dict]) -> list[dict] | None:
    pedido: dict[str, Any] = {
        "regras": [{"id": r["id"], "codigo": r["codigo"]} for r in regras],
        "documentos": documentos, "funcoes": sorted(FUNCOES),
    }
    with tempfile.TemporaryDirectory(prefix="verum-regra-") as vazio:
        try:
            p = subprocess.run(
                [sys.executable, "-I", "-S", "-c", _EXECUTOR, str(SEGUNDOS), str(MEMORIA)],
                input=json.dumps(pedido).encode(), capture_output=True, cwd=vazio, env={},
                timeout=SEGUNDOS + 5,
            )
            return json.loads(p.stdout) if p.returncode == 0 else None
        except (subprocess.TimeoutExpired, ValueError, OSError):
            return None
