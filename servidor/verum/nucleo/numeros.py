"""Ler número escrito por gente ou por modelo, à brasileira.

A regra é não adivinhar: um texto com dois números ("10 anos e 6 meses", "34 ou 35")
não vira número nenhum. Juntar os algarismos daria 106, que parece um dado.
"""

import re


# Precisa se bastar: o código-fonte desta função também vai para a área isolada das regras.
def ler_numero(x):
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        if x != x or x in (float("inf"), float("-inf")):
            return None
        return int(x) if x.is_integer() and abs(x) < 2**53 else x
    texto = str(x)
    achados = list(re.finditer(r"\d+(?:[.,]\d+)*", texto))
    if len(achados) != 1:
        return None
    n = achados[0].group()
    # o traço só é sinal colado no número ou abrindo o texto; em "Idade - 34" é pontuação
    negativo = re.search(r"(^\s*[-−]\s*|[\s(][-−])(R\$\s*)?$", texto[: achados[0].start()])
    vezes = 1
    if escala := re.match(r"\s*(mil|milh(?:ão|ao|ões|oes)|mi|bilh(?:ão|ao|ões|oes)|bi)\b",
                          texto[achados[0].end():], re.IGNORECASE):
        nome = escala[1].lower()
        vezes = 10**3 if nome == "mil" else 10**6 if nome.startswith("mi") else 10**9
    pontos, virgulas = n.count("."), n.count(",")
    if pontos and virgulas:  # o último separador é o decimal: 1.234,56 ou 1,234.56
        decimal = "," if n.rfind(",") > n.rfind(".") else "."
        milhar = "." if decimal == "," else ","
    elif virgulas:  # 12,5; mas 1,234,567 só pode ser milhar
        decimal, milhar = (",", ".") if virgulas == 1 else ("", ",")
    elif pontos and re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", n):  # 10.000
        decimal, milhar = "", "."
    else:  # 12.5 e 0.125
        decimal, milhar = ".", ","
    inteiro, _, resto = n.partition(decimal) if decimal else (n, "", "")
    if "." in resto or "," in resto:
        return None
    if milhar in inteiro and not re.fullmatch(r"\d{1,3}(" + re.escape(milhar) + r"\d{3})+", inteiro):
        return None
    limpo = inteiro.replace(milhar, "")
    if not limpo.isdigit():
        return None
    valor = float(f"{limpo}.{resto}") if resto.strip("0") else int(limpo)
    if vezes > 1:
        valor = round(valor * vezes, 2)
        valor = int(valor) if valor == int(valor) else valor
    return -valor if negativo else valor
