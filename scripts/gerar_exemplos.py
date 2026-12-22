"""Gera os PDFs fictícios de servidor/verum/exemplos.

    cd servidor && uv run python ../scripts/gerar_exemplos.py

Tudo é inventado. O segmento 8.99 dos números de processo não existe em tribunal nenhum.
"""

import io
import random
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

SAIDA = Path(__file__).parent.parent / "servidor" / "verum" / "exemplos"
T = ParagraphStyle("t", fontName="Times-Bold", fontSize=13, alignment=TA_CENTER, leading=17, spaceAfter=10)
P = ParagraphStyle("p", fontName="Times-Roman", fontSize=11.5, alignment=TA_JUSTIFY, leading=17,
                   firstLineIndent=1.2 * cm, spaceAfter=8)
L = ParagraphStyle("l", fontName="Times-Roman", fontSize=11.5, leading=17, spaceAfter=2)

CASOS = [
    dict(
        arquivo="processo-ficticio-01.pdf", n="0000101-11.2021.8.99.0001", comarca="Serra Clara",
        tipo="Homicídio consumado", fato="14/03/2021", denuncia="02/06/2021", meio="Arma de fogo",
        vitimas=[("Anselmo Rocha Prado", "Masculino", 34)],
        acusados=[("Valter Nunes Teixeira", "Masculino", "vizinho")],
        historia="Consta que a vítima e o acusado discutiam havia meses por causa da divisa entre os dois "
                 "terrenos. Na noite dos fatos, após nova desavença, o acusado efetuou dois disparos contra "
                 "a vítima, que morreu no local.",
        laudo="17/03/2021", balistica="Sim", decisao="Pronúncia", data_pron="20/09/2022",
        juri="11/05/2023", resultado="Condenação", pena=14),
    dict(
        arquivo="processo-ficticio-02.pdf", n="0000202-22.2020.8.99.0002", comarca="Monte Alvo",
        tipo="Feminicídio consumado", fato="08/11/2020", denuncia="15/01/2021", meio="Arma branca",
        vitimas=[("Lucineide Farias Couto", "Feminino", 29)],
        acusados=[("Edmar Couto Siqueira", "Masculino", "ex-companheiro")],
        historia="Segundo a denúncia, o acusado não aceitava o fim do relacionamento, encerrado dois meses "
                 "antes. Havia medida protetiva em vigor. Ele esperou a vítima na saída do trabalho e a "
                 "golpeou com uma faca.",
        laudo="10/11/2020", balistica="Não", decisao="Pronúncia", data_pron="03/08/2021",
        juri="22/03/2022", resultado="Condenação", pena=21),
    dict(  # a denúncia vem antes do fato: serve para mostrar as regras de conferência
        arquivo="processo-ficticio-03.pdf", n="0000303-33.2022.8.99.0001", comarca="Serra Clara",
        tipo="Homicídio tentado", fato="25/07/2022", denuncia="12/04/2022", meio="Agressão física",
        vitimas=[("Rubens Tavares Milão", "Masculino", 41), ("Celina Tavares Milão", "Feminino", 38)],
        acusados=[("Otávio Lemos Brandão", "Masculino", "cunhado")],
        historia="Durante uma festa de família, o acusado passou a agredir o casal com uma barra de "
                 "madeira, por causa de uma dívida. As vítimas foram socorridas por vizinhos e "
                 "sobreviveram.",
        laudo=None, balistica="Não", decisao="Desclassificação", data_pron="30/01/2023",
        juri=None, resultado=None, pena=None),
    dict(
        arquivo="processo-ficticio-04-digitalizado.pdf", n="0000404-44.2019.8.99.0003", comarca="Rio Manso",
        tipo="Homicídio consumado", fato="02/02/2019", denuncia="19/05/2019", meio="Arma de fogo",
        vitimas=[("Jonas Pereira Valadão", "Masculino", 22)],
        acusados=[("Marcelo Dias Quintana", "Masculino", "desconhecido"),
                  ("Priscila Amaral Reis", "Feminino", "desconhecida")],
        historia="Narra a acusação que os dois acusados abordaram a vítima para roubar sua motocicleta e "
                 "que, diante da reação, um deles atirou.",
        laudo="05/02/2019", balistica="Sim", decisao="Impronúncia", data_pron="14/10/2020",
        juri=None, resultado=None, pena=None, digitalizado=True),
    dict(
        arquivo="processo-ficticio-05.pdf", n="0000505-55.2021.8.99.0002", comarca="Monte Alvo",
        tipo="Homicídio consumado", fato="30/09/2021", denuncia="10/12/2021", meio="Arma branca",
        vitimas=[("Sebastião Louro Pimenta", "Masculino", 57)],
        acusados=[("Geraldo Pinto Ameno", "Masculino", "colega de trabalho")],
        historia="Os dois trabalhavam na mesma obra. De acordo com testemunhas, a vítima teria zombado do "
                 "acusado diante dos colegas, e este, no dia seguinte, a atacou com uma ferramenta "
                 "pontiaguda. A defesa sustentou legítima defesa.",
        laudo="01/10/2021", balistica="Não", decisao="Pronúncia", data_pron="18/08/2022",
        juri="09/02/2023", resultado="Absolvição", pena=None),
]


def _moldura(c: canvas.Canvas, doc) -> None:
    c.saveState()
    c.setFont("Helvetica-Bold", 8)
    c.setFillGray(0.35)
    c.drawCentredString(A4[0] / 2, A4[1] - 1.1 * cm, "DOCUMENTO FICTÍCIO - EXEMPLO DO VERUM LOCAL - NENHUMA PESSOA OU CASO É REAL")
    c.setFont("Helvetica", 8)
    c.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"fls. {doc.page}")
    c.restoreState()


def montar(caso: dict) -> bytes:
    f = [Paragraph("MINISTÉRIO PÚBLICO", T), Paragraph("DENÚNCIA", T), Spacer(1, 8)]
    f += [Paragraph(f"{r}: {v}", L) for r, v in (
        ("Número do processo", caso["n"]), ("Comarca", caso["comarca"]), ("Tipo de crime", caso["tipo"]),
        ("Data do fato", caso["fato"]), ("Data da denúncia", caso["denuncia"]),
        ("Meio empregado", caso["meio"]))]
    f.append(Spacer(1, 10))
    f.append(Paragraph(
        "O Ministério Público, no uso de suas atribuições, oferece denúncia contra a pessoa acusada "
        "adiante qualificada, pelos fatos que passa a expor.", P))
    for nome, sexo, idade in caso["vitimas"]:
        f += [Paragraph(f"{r}: {v}", L) for r, v in (("Vítima", nome), ("Sexo", sexo), ("Idade", f"{idade} anos"))]
    for nome, sexo, relacao in caso["acusados"]:
        f += [Paragraph(f"{r}: {v}", L) for r, v in (("Acusado", nome), ("Sexo", sexo), ("Relação com a vítima", relacao))]
    f += [PageBreak(), Paragraph("DOS FATOS E DA PROVA", T), Paragraph(caso["historia"], P)]
    f.append(Paragraph(
        "A autoridade policial ouviu testemunhas presenciais e juntou imagens de câmeras próximas. Os "
        "depoimentos são coerentes entre si quanto à dinâmica do ocorrido.", P))
    if caso["laudo"]:
        f += [Paragraph("Houve laudo necroscópico: Sim", L), Paragraph(f"Data do laudo necroscópico: {caso['laudo']}", L)]
    else:
        f.append(Paragraph("Houve laudo necroscópico: Não", L))
    f.append(Paragraph(f"Houve laudo balístico: {caso['balistica']}", L))
    f += [PageBreak(), Paragraph("PODER JUDICIÁRIO", T), Paragraph(f"COMARCA DE {caso['comarca'].upper()}", T)]
    f.append(Paragraph(
        "Encerrada a instrução, com a oitiva das testemunhas e o interrogatório, vieram os autos "
        "conclusos para decisão.", P))
    f.append(Paragraph(f"Decisão de pronúncia: {caso['decisao']}", L))
    f.append(Paragraph(f"Data da pronúncia: {caso['data_pron']}", L))
    if caso["juri"]:
        f.append(Spacer(1, 8))
        f.append(Paragraph("Submetido o caso ao Tribunal do Júri, os jurados responderam aos quesitos.", P))
        f += [Paragraph(f"Data do júri: {caso['juri']}", L), Paragraph(f"Resultado do júri: {caso['resultado']}", L)]
        if caso["pena"]:
            f.append(Paragraph(f"Pena em anos: {caso['pena']} anos de reclusão", L))
    f.append(Spacer(1, 14))
    f.append(Paragraph("Publique-se. Registre-se. Intimem-se.", P))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.2 * cm,
                      bottomMargin=2 * cm, title=caso["arquivo"], author="Verum Local (fictício)",
                      invariant=1).build(f, onFirstPage=_moldura, onLaterPages=_moldura)
    return buf.getvalue()


def digitalizar(pdf: bytes) -> bytes:
    """Imagem torta e granulada, sem camada de texto, como saída de scanner."""
    random.seed(7)
    paginas = []
    for pagina in pdfium.PdfDocument(pdf):
        im = pagina.render(scale=170 / 72, grayscale=True).to_pil().convert("L")
        im = im.rotate(random.uniform(-0.5, 0.5), fillcolor=250, resample=Image.BICUBIC)
        ruido = Image.effect_noise(im.size, 18)
        im = Image.blend(im, ruido, 0.06).filter(ImageFilter.GaussianBlur(0.4))
        paginas.append(im)
    buf = io.BytesIO()
    paginas[0].save(buf, "PDF", save_all=True, append_images=paginas[1:], resolution=170, quality=60)
    return buf.getvalue()


for caso in CASOS:
    dados = montar(caso)
    (SAIDA / caso["arquivo"]).write_bytes(digitalizar(dados) if caso.get("digitalizado") else dados)
    print(caso["arquivo"])
