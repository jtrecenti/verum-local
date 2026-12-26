"""PDF -> texto com marcadores ``[página N]``.

Cada página usa o texto que já vem no PDF; se ela não tiver texto que preste (página
escaneada), é desenhada e passa pelo Tesseract. Tudo na própria máquina.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium

from verum.config import config, nucleos

MINIMO_POR_PAGINA = 40
"""Letras e números. Menos que isso costuma ser só o carimbo eletrônico numa digitalização."""
PAGINAS_MAXIMAS = 20_000
"""Um arquivo estragado pode dizer que tem um milhão."""
PONTOS_POR_POLEGADA = 300
LADO_MAXIMO = 5_000

# O PDFium não aguenta duas threads ao mesmo tempo, nem em documentos diferentes.
_pdfium = threading.Lock()


class PdfRuim(ValueError):
    pass


class PaginaRuim(PdfRuim):
    """Só esta página não abre. O resto do documento serve."""


@dataclass(frozen=True)
class Leitura:
    texto: str
    paginas: int
    origem: str
    """nativo, ocr, misto, ocr_alheio ou sem_ocr"""


@contextmanager
def _aberto(arquivo: Path) -> Iterator[pdfium.PdfDocument]:
    """Só use com ``_pdfium`` na mão."""
    try:
        doc = pdfium.PdfDocument(arquivo)
    except pdfium.PdfiumError as e:
        if "assword" in str(e):
            raise PdfRuim("O PDF está protegido por senha. Tire a senha e envie de novo.") from e
        raise PdfRuim("O PDF está danificado e não abre.") from e
    try:
        yield doc
    finally:
        doc.close()


def _pagina(doc: pdfium.PdfDocument, i: int) -> pdfium.PdfPage:
    try:
        return doc[i]
    except pdfium.PdfiumError as e:
        raise PaginaRuim(f"A página {i + 1} está danificada e não abre.") from e


def contar_paginas(arquivo: Path) -> int:
    with _pdfium, _aberto(arquivo) as doc:
        if not len(doc):
            raise PdfRuim("O PDF não tem nenhuma página.")
        if len(doc) > PAGINAS_MAXIMAS:
            raise PdfRuim(f"O PDF diz ter {len(doc)} páginas. Ele está danificado, ou precisa ser dividido.")
        return len(doc)


def _nativo(arquivo: Path, i: int) -> str:
    with _pdfium, _aberto(arquivo) as doc:
        pagina = _pagina(doc, i)
        texto = pagina.get_textpage().get_text_bounded()
    return texto.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()


def _tem_figura(arquivo: Path, i: int) -> bool:
    """Falso para página em branco, ou só com uma linha de texto: ali não há o que reconhecer."""
    with _pdfium, _aberto(arquivo) as doc:
        return any(o.type != pdfium.raw.FPDF_PAGEOBJ_TEXT for o in _pagina(doc, i).get_objects(max_depth=1))


def _e_foto(arquivo: Path, i: int) -> bool:
    """A página inteira é uma imagem? Se também tem texto, ele veio do OCR de outro programa."""
    with _pdfium, _aberto(arquivo) as doc:
        pagina = _pagina(doc, i)
        area = pagina.get_width() * pagina.get_height()
        for o in pagina.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
            x0, y0, x1, y1 = o.get_bounds()
            if (x1 - x0) * (y1 - y0) > 0.7 * area:
                return True
    return False


def desenhar(arquivo: Path, i: int, *, largura: int | None = None, formato: str = "PNG") -> bytes:
    """A página ``i`` (de zero) em imagem."""
    with _pdfium, _aberto(arquivo) as doc:
        if not 0 <= i < len(doc):
            raise IndexError("página inexistente")
        pagina = _pagina(doc, i)
        w, h = pagina.get_size()
        escala = largura / w if largura else PONTOS_POR_POLEGADA / 72
        # página gigante (planta, foto mal digitalizada) comeria a memória toda
        escala = min(escala, LADO_MAXIMO / max(w, h, 1))
        imagem = pagina.render(scale=escala, grayscale=largura is None).to_pil()
    buf = io.BytesIO()
    imagem.convert("RGB" if formato == "JPEG" else imagem.mode).save(
        buf, formato, **({"quality": 85} if formato == "JPEG" else {"compress_level": 1}))
    return buf.getvalue()


def onde(arquivo: Path, i: int, trecho: str) -> list[dict[str, float]]:
    """Retângulos do trecho na página, em frações da largura e da altura.

    Só acha quando a página tem texto nativo. A busca ignora espaço e quebra de linha,
    porque a citação vem com a frase inteira e o PDF guarda linha por linha.
    """
    alvo = re.sub(r"\s+", "", trecho).casefold()
    if len(alvo) < 6:
        return []
    with _pdfium, _aberto(arquivo) as doc:
        if not 0 <= i < len(doc):
            return []
        pagina = _pagina(doc, i)
        w, h = pagina.get_size()
        tp = pagina.get_textpage()
        letras, posicoes = [], []
        for n, c in enumerate(tp.get_text_range()):
            if not c.isspace():
                letras.append(c.casefold()[:1])
                posicoes.append(n)
        inicio = "".join(letras).find(alvo)
        if inicio < 0 or not w or not h:
            return []
        de, ate = posicoes[inicio], posicoes[min(inicio + len(alvo), len(posicoes)) - 1]
        n_ret = tp.count_rects(de, ate - de + 1)
        caixas = [tp.get_rect(k) for k in range(n_ret)]
    return [
        {"x": esq / w, "y": 1 - topo / h, "largura": (dir_ - esq) / w, "altura": (topo - base) / h}
        for esq, base, dir_, topo in caixas
    ]


def ocr(imagem: bytes) -> str:
    # psm 1 percebe a página deitada ou de cabeça para baixo. O 3 leria só lixo, calado.
    try:
        r = subprocess.run(
            [config().tesseract, "stdin", "stdout", "-l", "por", "--psm", "1"],
            input=imagem, capture_output=True, timeout=300,
            # uma thread por página, e as páginas em paralelo: rende mais do que o contrário
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    except FileNotFoundError as e:
        raise PdfRuim("O Tesseract não está instalado, e este PDF é digitalizado.") from e
    except subprocess.TimeoutExpired as e:
        raise PdfRuim("O reconhecimento de texto de uma página demorou demais.") from e
    if r.returncode:
        raise PdfRuim(f"O Tesseract falhou: {r.stderr.decode(errors='replace')[-200:]}")
    return r.stdout.decode(errors="replace").strip()


def _uteis(texto: str) -> int:
    return sum(c.isalnum() for c in texto)


def _ilegivel(texto: str) -> bool:
    # fonte sem mapa de caracteres devolve símbolos: há "texto", mas ilegível
    estranhos = sum(c == "�" or "" <= c <= "" for c in texto)
    return estranhos > 0 and estranhos >= _uteis(texto) * 0.1


def _presta(texto: str) -> bool:
    return _uteis(texto) >= MINIMO_POR_PAGINA and not _ilegivel(texto)


def ler(
    arquivo: Path, *, forcar_ocr: bool = False, com_ocr: bool = True,
    parar: Callable[[], bool] = lambda: False,
) -> Leitura:
    """Sem ``com_ocr``, página que é só imagem fica em branco: quem vai lê-la é o modelo."""
    total = contar_paginas(arquivo)
    paginas: list[str] = []
    para_ocr: list[int] = []
    ruins: set[int] = set()
    for i in range(total):
        try:
            nativo = "" if forcar_ocr else _nativo(arquivo, i)
        except PaginaRuim:
            nativo = ""
        paginas.append(nativo)
        if not _presta(nativo):
            para_ocr.append(i)

    def uma(i: int) -> tuple[int, str]:
        if parar():
            raise InterruptedError
        try:
            imagem = desenhar(arquivo, i)
        except PaginaRuim:
            ruins.add(i)
            return i, ""
        return i, ocr(imagem)

    lidas, por_ler = 0, False
    if para_ocr and not com_ocr:
        for i in para_ocr:
            try:
                por_ler = _tem_figura(arquivo, i) or _ilegivel(paginas[i]) or por_ler
            except PaginaRuim:
                ruins.add(i)
            if _ilegivel(paginas[i]):
                paginas[i] = ""
    elif para_ocr:
        with ThreadPoolExecutor(max_workers=max(1, min(nucleos() - 1, 8))) as grupo:
            for i, texto in grupo.map(uma, para_ocr):
                # o OCR só substitui se achou mais: página com duas linhas de texto nativo
                # e nenhuma imagem não pode perder as duas linhas
                if texto and (_ilegivel(paginas[i]) or _uteis(texto) > _uteis(paginas[i])):
                    paginas[i] = texto
                    lidas += 1
    if not por_ler and not any(p.strip() for p in paginas):
        raise PdfRuim("Não encontrei nenhum texto neste PDF, nem com reconhecimento de imagem.")
    for i in ruins:  # quem lê precisa saber que falta um pedaço
        paginas[i] = "(página danificada no arquivo, não foi lida)"
    # se o próprio documento trouxer "[página 3]" escrito, não pode passar por marcador nosso
    limpas = (re.sub(r"\[página (\d+)\]", r"(página \1)", p) for p in paginas)
    texto = "\n\n".join(f"[página {i}]\n{p}" for i, p in enumerate(limpas, 1))
    if por_ler:
        return Leitura(texto, total, "sem_ocr")
    if not lidas:
        fotos = any(i not in ruins and _e_foto(arquivo, i) for i in range(total))
        return Leitura(texto, total, "ocr_alheio" if fotos else "nativo")
    origem = "ocr" if lidas == total else "misto"
    return Leitura(texto, total, origem)
