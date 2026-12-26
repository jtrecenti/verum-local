#!/usr/bin/env bash
# Sobe um Verum descartável, na imagem de verdade, para os testes de ponta a ponta.
# Nunca toca em verum-dados: usa uma pasta temporária, apagada no fim.
set -euo pipefail
PORTA=${1:-8397}
NOME=verum-e2e-$PORTA
DADOS=$(mktemp -d)
docker rm -f "$NOME" >/dev/null 2>&1 || true
trap 'docker rm -f "$NOME" >/dev/null 2>&1 || true; rm -rf "$DADOS"' EXIT
docker run --rm --name "$NOME" -p "127.0.0.1:$PORTA:8321" -v "$DADOS:/dados" \
  -e VERUM_PRECOS_URLS=http://host.docker.internal:8395/api.json \
  --add-host host.docker.internal:host-gateway verum-local &
wait $!
