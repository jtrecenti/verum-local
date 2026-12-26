#!/usr/bin/env bash
# Prova, com o Docker de verdade, que os dados sobrevivem ao que costuma apagá-los.
#   ./scripts/testar-docker.sh
set -euo pipefail
cd "$(dirname "$0")/.."

export VERUM_PORTA=${VERUM_PORTA_DE_TESTE:-8398}
TRABALHO=$(mktemp -d)
export VERUM_PASTA=$TRABALHO/dados
export VERUM_BUSCAR_PRECOS=false OPENAI_API_KEY='' ANTHROPIC_API_KEY='' GEMINI_API_KEY='' VERUM_COMPATIVEL_URL='' VERUM_COMPATIVEL_CHAVE=''
API=http://127.0.0.1:$VERUM_PORTA/api
c() { docker compose -p verum-teste --env-file /dev/null "$@"; }
limpar() { c down -v --remove-orphans >/dev/null 2>&1 || true; docker rm -f verum-solto >/dev/null 2>&1 || true; rm -rf "$TRABALHO"; }
trap limpar EXIT
passou() { printf '  ok  %s\n' "$1"; }
falhou() { printf 'FALHOU  %s\n' "$1"; c logs --tail 40 || true; exit 1; }
confere() { [ "$2" = "$3" ] && passou "$1" || falhou "$1: esperava '$3', veio '$2'"; }
subir() { c up -d --wait --wait-timeout 90 >/dev/null 2>&1 || falhou "o contêiner não subiu"; }
verum() { c exec -T verum verum "$@"; }
# tudo que a pessoa vê: documentos, valores extraídos e revisões
retrato() {
  curl -fsS "$API/documentos?tema_id=1&por_pagina=1000" | python3 -c '
import hashlib, json, sys, urllib.request
base = sys.argv[1]
docs = json.load(sys.stdin)["itens"]
tudo = [docs] + [json.load(urllib.request.urlopen(f"{base}/documentos/{d["id"]}/revisao")) for d in docs]
tudo += [hashlib.sha256(urllib.request.urlopen(f"{base}/documentos/{d["id"]}/pdf").read()).hexdigest() for d in docs]
print(len(docs), hashlib.sha256(json.dumps(tudo, sort_keys=True).encode()).hexdigest()[:16])' "$API"
}

[ "${1:-}" = --sem-construir ] || c build -q
limpar 2>/dev/null; mkdir -p "$VERUM_PASTA"  # o clone do repositório já traz a pasta, com o dono certo

echo "1. Primeira vez"
subir
verum exemplos --json >/dev/null
verum esperar --limite 120 >/dev/null
verum extrair --esperar --json >/dev/null
E=$(curl -fsS "$API/documentos?tema_id=1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["itens"][0]["extracao"]["id"])')
curl -fsS -X PUT "$API/extracoes/$E/avaliacoes" -H 'content-type: application/json' \
  -d '[{"caminho":"processo.comarca","resultado":"incorreto","valor_corrigido":"Corrigida à mão"}]' >/dev/null
curl -fsS -X PUT "$API/chaves/openai" -H 'content-type: application/json' -d '{"chave":"sk-falsa-para-o-teste-9876"}' >/dev/null
ANTES=$(retrato)
confere "cinco documentos extraídos" "${ANTES% *}" 5
confere "os arquivos são de quem rodou o Docker, não do root" "$(stat -c %u "$VERUM_PASTA/verum.db")" "$(id -u)"
confere "a chave não está na pasta de dados" "$(grep -rl 'sk-falsa' "$VERUM_PASTA" | wc -l)" 0

echo "2. Apagar e recriar o contêiner"
INICIO=$(date +%s); c down >/dev/null 2>&1; FIM=$(date +%s)
[ $((FIM - INICIO)) -lt 15 ] && passou "desliga com calma, em $((FIM - INICIO)) s" || falhou "não atendeu ao pedido de desligar"
subir
confere "documentos, extrações e revisões iguais" "$(retrato)" "$ANTES"
confere "a chave continua lá" "$(curl -fsS "$API/configuracoes" | python3 -c 'import json,sys; print(json.load(sys.stdin)["provedores"][0]["chave"]["final"])')" 9876

echo "3. Cair a luz no meio do trabalho"
curl -fsS -X POST "$API/temas" -H 'content-type: application/json' -d '{"nome":"Queda","modelo_pronto":"homicidio"}' >/dev/null
python3 - "$VERUM_PASTA/entrada" servidor/verum/exemplos <<'P'
import pathlib, sys
# cópias diferentes entre si, para não serem barradas como repetidas
base = pathlib.Path(sys.argv[2], "processo-ficticio-04-digitalizado.pdf").read_bytes()
for i in range(8):
    pathlib.Path(sys.argv[1], f"digitalizado-{i}.pdf").write_bytes(base + f"\n% {i}\n".encode())
P
verum importar --tema Queda --json >/dev/null
c kill -s KILL >/dev/null 2>&1
subir
verum esperar --limite 180 >/dev/null
confere "os 8 PDFs que estavam na fila foram lidos" "$(curl -fsS "$API/documentos?tema_id=2" | python3 -c 'import json,sys; print(json.load(sys.stdin)["contagem"].get("aguardando"))')" 8
confere "o que já existia não mudou" "$(retrato)" "$ANTES"
confere "diagnóstico sem erro" "$(verum diagnostico --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["estado"] != "erro")')" True

echo "4. Dois contêineres na mesma pasta"
if docker run --rm --name verum-solto -v "$VERUM_PASTA:/dados" verum-local >"$TRABALHO/segundo.log" 2>&1; then falhou "o segundo não podia subir"; fi
grep -q "já está usando a pasta" "$TRABALHO/segundo.log" && passou "o segundo se recusa a abrir" || falhou "$(tail -3 "$TRABALHO/segundo.log")"

echo "5. Mudar de computador"
curl -fsS "$API/armazenamento/copia.zip" -o "$TRABALHO/copia.zip"
c down -v >/dev/null 2>&1; rm -rf "$VERUM_PASTA"; mkdir "$VERUM_PASTA"
subir
confere "computador novo começa vazio" "$(curl -fsS "$API/temas")" "[]"
curl -fsS -F "arquivo=@$TRABALHO/copia.zip" "$API/armazenamento/restaurar" >/dev/null
confere "restaurou tudo igual" "$(retrato)" "$ANTES"

echo "6. Esquecer de montar a pasta"
docker run -d --rm --name verum-solto verum-local >/dev/null
for _ in $(seq 60); do docker exec verum-solto verum diagnostico --json >"$TRABALHO/d.json" 2>/dev/null && break; sleep 0.5; done
grep -q "DENTRO do contêiner" "$TRABALHO/d.json" && passou "o Verum avisa que os dados vão sumir" || falhou "não avisou"

echo "Tudo certo."
