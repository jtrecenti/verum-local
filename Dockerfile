# Uma imagem só: interface, API, fila e OCR. O que é da pessoa fica fora, em /dados.

FROM node:26-slim AS interface
WORKDIR /interface
COPY interface/package.json interface/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY interface/ ./
RUN npm run build

FROM python:3.12-slim AS servidor
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/servidor
COPY servidor/pyproject.toml servidor/uv.lock servidor/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY servidor/verum ./verum
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por tini tzdata \
 && rm -rf /var/lib/apt/lists/*
COPY --from=servidor /app/servidor/.venv /app/servidor/.venv
COPY --from=interface /interface/dist /app/interface
COPY LICENSE /app/
COPY scripts/verum-no-docker.sh /usr/local/bin/verum
RUN chmod 755 /usr/local/bin/verum && mkdir -p /dados /segredos
ENV VERUM_DADOS=/dados VERUM_SEGREDOS=/segredos VERUM_INTERFACE=/app/interface \
    VERUM_HOST=0.0.0.0 VERUM_PORTA=8321 VERUM_NO_DOCKER=1 TZ=America/Sao_Paulo PYTHONUNBUFFERED=1
# Sem VOLUME de propósito: ele criaria um volume anônimo, e os dados pareceriam salvos
# até o contêiner ser recriado. Sem montagem, o próprio Verum avisa na tela.
EXPOSE 8321
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8321/api/saude', timeout=4)"]
ENTRYPOINT ["tini", "-g", "--", "verum"]
CMD ["servir"]
