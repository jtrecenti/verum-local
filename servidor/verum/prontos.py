"""Dicionários prontos para começar."""

from __future__ import annotations

from typing import Any


def _c(titulo: str, instrucao: str, *categorias: str, tipo: str = "string", origem: bool = False) -> dict:
    campo: dict[str, Any] = {"type": tipo, "title": titulo, "description": instrucao}
    if categorias:
        campo["enum"] = list(categorias)
    return campo | ({"_origem": True} if origem else {})


def _bloco(titulo: str, instrucao: str, **campos: dict) -> dict:
    props: dict[str, Any] = {}
    for nome, c in campos.items():
        com_origem = c.pop("_origem", False)
        props[nome] = c
        if com_origem:
            props[f"{nome}__explicacao"] = {
                "type": "object",
                "description": f"De onde saiu o valor de {nome}.",
                "properties": {
                    "pagina": {"type": "integer", "description": "Número do marcador [página N]."},
                    "trecho": {"type": "string", "description": "Frase copiada literalmente do documento."},
                },
            }
    return {"type": "object", "title": titulo, "description": instrucao, "properties": props}


def _lista(titulo: str, instrucao: str, **campos: dict) -> dict:
    bloco = _bloco(titulo, "", **campos)
    return {"type": "array", "title": titulo, "description": instrucao, "items": bloco}


def _antes(nome: str, a: tuple[str, str], b: tuple[str, str], frase: str) -> dict:
    """Regra "a data ``a`` não pode vir depois da data ``b``"."""
    return {
        "nome": nome,
        "descricao": frase,
        "codigo": (
            "def verificar(doc):\n"
            f'    antes = data((doc.get("{a[0]}") or {{}}).get("{a[1]}"))\n'
            f'    depois = data((doc.get("{b[0]}") or {{}}).get("{b[1]}"))\n'
            "    if antes and depois and depois < antes:\n"
            f'        return f"{frase} Diferença de {{dias(depois, antes)}} dias."\n'
            "    return None"
        ),
    }


SEXO = ("Masculino", "Feminino", "Sem informação")

HOMICIDIO = {
    "type": "object",
    "properties": {
        "processo": _bloco("Processo",
            "Dados gerais do processo.",
            numero_processo=_c("Número do processo", "Número do processo, no formato CNJ, como aparece no documento."),
            comarca=_c("Comarca", "Comarca ou cidade onde o processo tramita."),
            tipo_crime=_c("Tipo de crime", 
                "Crime de que trata a denúncia. Se houver mais de um, o mais grave.",
                "Homicídio consumado", "Homicídio tentado", "Feminicídio consumado",
                "Feminicídio tentado", "Outro", origem=True),
            data_fato=_c("Data do fato", "Data em que o crime aconteceu (dd/mm/aaaa).", origem=True),
            data_denuncia=_c("Data da denúncia", "Data em que o Ministério Público ofereceu a denúncia (dd/mm/aaaa).", origem=True),
            meio_empregado=_c("Meio empregado", 
                "Meio usado para cometer o crime.",
                "Arma de fogo", "Arma branca", "Agressão física", "Outro", "Sem informação", origem=True),
            motivacao=_c("Motivação", "Motivo do crime segundo a acusação, em uma frase curta."),
        ),
        "julgamento": _bloco("Julgamento",
            "Decisões ao longo do processo.",
            decisao_pronuncia=_c("Decisão da primeira fase", 
                "Decisão que encerrou a primeira fase do júri.",
                "Pronúncia", "Impronúncia", "Absolvição sumária", "Desclassificação", "Sem informação",
                origem=True),
            data_pronuncia=_c("Data da pronúncia", "Data da decisão de pronúncia (dd/mm/aaaa)."),
            data_juri=_c("Data do júri", "Data da sessão do Tribunal do Júri (dd/mm/aaaa)."),
            resultado_juri=_c("Resultado do júri", 
                "Resultado do julgamento pelos jurados.",
                "Condenação", "Absolvição", "Desclassificação", "Sem informação"),
            pena_anos=_c("Pena em anos", "Anos da pena aplicada. Só os anos, sem os meses.", tipo="integer"),
        ),
        "vitimas": _lista("Vítima",
            "Uma entrada por vítima.",
            nome=_c("Nome", "Nome da vítima, como no documento."),
            sexo=_c("Sexo", "Sexo da vítima.", *SEXO),
            idade=_c("Idade", "Idade da vítima na data do fato, em anos.", tipo="integer"),
        ),
        "acusados": _lista("Acusado",
            "Uma entrada por pessoa acusada.",
            nome=_c("Nome", "Nome da pessoa acusada, como no documento."),
            sexo=_c("Sexo", "Sexo da pessoa acusada.", *SEXO),
            relacao_com_vitima=_c("Relação com a vítima", "Relação com a vítima (cônjuge, vizinho, desconhecido...)."),
        ),
        "pericia": _bloco("Perícia",
            "Laudos periciais.",
            houve_laudo_necroscopico=_c("Houve laudo necroscópico", "Se há laudo necroscópico no processo.", "Sim", "Não"),
            data_laudo_necroscopico=_c("Data do laudo necroscópico", "Data do laudo necroscópico (dd/mm/aaaa)."),
            houve_laudo_balistico=_c("Houve laudo balístico", "Se há laudo de balística no processo.", "Sim", "Não"),
        ),
    },
}

REGRAS_HOMICIDIO = [
    _antes("Denúncia antes do fato", ("processo", "data_fato"), ("processo", "data_denuncia"),
           "A denúncia não pode ser anterior ao crime."),
    _antes("Pronúncia antes da denúncia", ("processo", "data_denuncia"), ("julgamento", "data_pronuncia"),
           "A pronúncia não pode ser anterior à denúncia."),
    _antes("Júri antes da pronúncia", ("julgamento", "data_pronuncia"), ("julgamento", "data_juri"),
           "A sessão do júri não pode ser anterior à pronúncia."),
    _antes("Laudo necroscópico antes do fato", ("processo", "data_fato"),
           ("pericia", "data_laudo_necroscopico"), "O laudo não pode ser anterior ao crime."),
    {
        "nome": "Júri sem pronúncia",
        "descricao": "Só vai a júri quem foi pronunciado.",
        "codigo": (
            "def verificar(doc):\n"
            '    j = doc.get("julgamento") or {}\n'
            '    decisao = j.get("decisao_pronuncia")\n'
            '    if not vazio(j.get("data_juri")) and decisao in ("Impronúncia", "Absolvição sumária"):\n'
            '        return f"Há sessão do júri, mas a decisão foi {decisao}."\n'
            "    return None"
        ),
    },
    {
        "nome": "Feminicídio com vítima masculina",
        "descricao": "No feminicídio, ao menos uma vítima é mulher.",
        "codigo": (
            "def verificar(doc):\n"
            '    tipo = simples((doc.get("processo") or {}).get("tipo_crime"))\n'
            '    sexos = [v.get("sexo") for v in doc.get("vitimas") or []]\n'
            '    if "feminicidio" in tipo and sexos and all(s == "Masculino" for s in sexos):\n'
            '        return "O crime é feminicídio, mas todas as vítimas são homens."\n'
            "    return None"
        ),
    },
]

DECISAO = {
    "type": "object",
    "properties": {
        "decisao": _bloco("Decisão",
            "Dados da decisão.",
            numero_processo=_c("Número do processo", "Número do processo, no formato CNJ, como aparece no documento."),
            orgao_julgador=_c("Órgão julgador", "Vara, câmara ou turma que decidiu."),
            data_decisao=_c("Data da decisão", "Data da decisão (dd/mm/aaaa).", origem=True),
            assunto=_c("Assunto", "Assunto principal, em poucas palavras."),
            resultado=_c("Resultado", "Resultado para quem fez o pedido ou recorreu.",
                         "Procedente", "Parcialmente procedente", "Improcedente", "Extinto sem mérito",
                         "Outro", origem=True),
            valor_condenacao=_c("Valor da condenação", "Valor total da condenação em reais, se houver.", tipo="number"),
            fundamento_principal=_c("Fundamento principal", "O principal argumento da decisão, em até duas frases."),
        ),
        "partes": _lista("Parte",
            "Uma entrada por parte do processo.",
            nome=_c("Nome", "Nome da parte."),
            polo=_c("Polo", "Em que lado do processo está.", "Ativo", "Passivo", "Outro"),
            tipo=_c("Tipo", "Natureza da parte.", "Pessoa física", "Empresa", "Poder público", "Outro"),
        ),
    },
}

PRONTOS: dict[str, dict[str, Any]] = {
    "homicidio": {
        "nome": "Processos de homicídio",
        "descricao": "Ações penais do Tribunal do Júri: fato, decisões, vítimas, acusados e perícia.",
        "esquema": HOMICIDIO, "regras": REGRAS_HOMICIDIO,
    },
    "decisao": {
        "nome": "Decisões judiciais",
        "descricao": "Sentenças e acórdãos em geral: resultado, fundamento, valor e partes.",
        "esquema": DECISAO, "regras": [],
    },
}
