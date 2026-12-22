#!/bin/sh
# Roda o Verum como o dono da pasta de dados, e não como root: assim os arquivos em
# verum-dados são da pessoa, que consegue abrir, copiar e apagar sem sudo.
set -e
VERUM=/app/servidor/.venv/bin/verum

# já sem root (docker run --user), ou contêiner sem privilégio, em que o "root" daqui
# já é a própria pessoa lá fora
mapa=$(awk 'NR==1 {print $1 ":" $2}' /proc/self/uid_map)
if [ "$(id -u)" != 0 ] || [ "$mapa" != "0:0" ]; then
  exec "$VERUM" "$@"
fi

uid=${PUID:-$(stat -c %u /dados)}
gid=${PGID:-$(stat -c %g /dados)}
# pasta que o próprio Docker criou agora nasce do root
[ "$uid" = 0 ] && uid=1000
[ "$gid" = 0 ] && gid=1000

if [ "$1" = servir ]; then
  # o Docker Desktop simula o dono e pode recusar a troca; não faz falta lá
  for pasta in /dados /segredos; do
    find "$pasta" ! -user "$uid" -exec chown "$uid:$gid" {} + 2>/dev/null || true
  done
fi
export HOME=/tmp
exec setpriv --reuid "$uid" --regid "$gid" --clear-groups "$VERUM" "$@"
