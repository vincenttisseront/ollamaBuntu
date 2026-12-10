#!/bin/bash
# =============================================================================
#  OllamaBuntu - service d'exécution de code pour LibreChat (LibreCodeInterpreter, usnavy13, Apache 2.0)
#    install | apply | update | start | stop | restart | remove | purge
#  Trois conteneurs sur un réseau Docker privé (ob-code) : api (bac à sable nsjail), redis, garage (stockage S3).
#  Seul le port de l'API est publié, et seulement sur 127.0.0.1 (LibreChat tourne en réseau hôte).
#  Droits : l'API demande la capacité SYS_ADMIN (nsjail crée des espaces de noms et des cgroups) et AppArmor désactivé pour ce conteneur ;
#  pas de socket Docker, pas de mode privilégié. Le bac à sable n'a aucun accès réseau (ENABLE_SANDBOX_NETWORK=false).
# =============================================================================
set -Eeuo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
API_IMAGE=${OB_CODE_IMAGE:-ghcr.io/usnavy13/librecodeinterpreter:main}
REDIS_IMAGE=${OB_CODE_REDIS_IMAGE:-docker.io/library/redis:7-alpine}
GARAGE_IMAGE=${OB_CODE_GARAGE_IMAGE:-docker.io/dxflrs/garage:v2.3.0}
ENVF=${OB_CODE_ENV:-/etc/ollamabuntu/codeinterp.env}
DIR=${OB_CODE_DIR:-/var/lib/ollamabuntu/codeinterp}
NET=ob-code
API=ob-code-api
REDIS=ob-code-redis
GARAGE=ob-code-garage
PORT=${OB_CODE_PORT:-8002}
MEM=${OB_CODE_MEMORY:-4g}
MIN_FREE_KB=${OB_CODE_MIN_FREE_KB:-10485760}
say() { echo ">>> $*"; }
trap 'say "ERREUR à la ligne $LINENO : $BASH_COMMAND"' ERR
val() { grep -m1 "^$1=" "$ENVF" | cut -d= -f2-; }

need_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    say "Installation de Docker (paquet docker.io d'Ubuntu)"
    export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
    apt-get update
    apt-get install -y docker.io
  fi
  systemctl enable --now docker >/dev/null 2>&1 || systemctl start docker
}

check_space() {
  local free
  free=$(df -Pk /var/lib/docker 2>/dev/null | awk 'NR==2 {print $4}' || true)
  [[ -n $free ]] || free=$(df -Pk /var/lib | awk 'NR==2 {print $4}')
  if ((free < MIN_FREE_KB)); then
    say "ERREUR : moins de 10 Go libres pour Docker ($((free / 1024)) Mo) : l'image du service est volumineuse."
    exit 1
  fi
}

pull_all() {
  say "Téléchargement de l'image $API_IMAGE (plusieurs Go)"
  docker pull "$API_IMAGE"
  docker image inspect "$REDIS_IMAGE" >/dev/null 2>&1 || docker pull "$REDIS_IMAGE"
  docker image inspect "$GARAGE_IMAGE" >/dev/null 2>&1 || docker pull "$GARAGE_IMAGE"
  say "Version de l'image : $(docker image inspect --format '{{index .RepoDigests 0}}' "$API_IMAGE" 2>/dev/null || echo inconnue)"
}

run_all() {
  [[ -f $ENVF ]] || { say "ERREUR : configuration absente ($ENVF)."; exit 1; }
  install -d "$DIR" "$DIR/garage-meta" "$DIR/garage-data" "$DIR/redis" "$DIR/sandboxes" "$DIR/skill-deps" "$DIR/ssl"
  docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
  docker rm -f "$API" "$REDIS" "$GARAGE" >/dev/null 2>&1 || true
  cat > "$DIR/garage.toml" <<TOML
metadata_dir = "/var/lib/garage/meta"
data_dir = "/var/lib/garage/data"
db_engine = "sqlite"
replication_factor = 1
rpc_bind_addr = "[::]:3901"
rpc_secret = "$(val GARAGE_RPC_SECRET)"

[s3_api]
s3_region = "garage"
api_bind_addr = "[::]:3900"

[admin]
api_bind_addr = "[::]:3903"
TOML
  chmod 600 "$DIR/garage.toml"
  local logopts=(--log-driver json-file --log-opt max-size=10m --log-opt max-file=2)
  say "Démarrage de Redis et du stockage"
  docker run -d --name "$REDIS" --restart always --network "$NET" "${logopts[@]}" \
    -v "$DIR/redis":/data "$REDIS_IMAGE" \
    redis-server --appendonly yes --appendfsync everysec --maxmemory 256mb --maxmemory-policy allkeys-lru --requirepass "$(val REDIS_PASSWORD)" >/dev/null
  docker run -d --name "$GARAGE" --restart always --network "$NET" "${logopts[@]}" \
    -e GARAGE_DEFAULT_ACCESS_KEY="$(val S3_ACCESS_KEY)" -e GARAGE_DEFAULT_SECRET_KEY="$(val S3_SECRET_KEY)" -e GARAGE_DEFAULT_BUCKET=code-interpreter-files \
    -v "$DIR/garage-meta":/var/lib/garage/meta -v "$DIR/garage-data":/var/lib/garage/data -v "$DIR/garage.toml":/etc/garage.toml:ro \
    "$GARAGE_IMAGE" /garage server --single-node --default-bucket >/dev/null
  sleep 5
  say "Démarrage du service d'exécution de code"
  docker run -d --name "$API" --restart always --network "$NET" --init --memory "$MEM" "${logopts[@]}" \
    --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
    -p "127.0.0.1:$PORT:8000" \
    -e API_KEY="$(val API_KEY)" -e MASTER_API_KEY="$(val MASTER_API_KEY)" \
    -e REDIS_HOST="$REDIS" -e REDIS_PORT=6379 -e REDIS_PASSWORD="$(val REDIS_PASSWORD)" \
    -e S3_ENDPOINT="$GARAGE:3900" -e S3_ACCESS_KEY="$(val S3_ACCESS_KEY)" -e S3_SECRET_KEY="$(val S3_SECRET_KEY)" -e S3_BUCKET=code-interpreter-files \
    -e ENABLE_SANDBOX_NETWORK=false -e MAX_EXECUTION_TIME=120 -e MAX_MEMORY_MB=1024 -e LOG_LEVEL=INFO \
    -v "$DIR/sandboxes":/var/lib/code-interpreter/sandboxes -v "$DIR/skill-deps":/opt/skill-deps -v "$DIR/ssl":/app/ssl:ro \
    --tmpfs /tmp:size=512m,mode=1777,noexec,nosuid,nodev --tmpfs /app/data:size=100m \
    "$API_IMAGE" >/dev/null
}

wait_ready() {
  local i
  say "Attente du service (jusqu'à 3 minutes)..."
  for ((i = 0; i < 60; i++)); do
    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then say "Le service d'exécution de code répond."; return 0; fi
    sleep 3
  done
  say "ERREUR : le service d'exécution de code ne répond pas. Dernières lignes de son journal :"
  docker logs --tail 60 "$API" 2>&1 || true
  return 1
}

case "${1:-}" in
  install)
    need_docker; check_space; pull_all; run_all; wait_ready
    say "Service d'exécution de code prêt (127.0.0.1:$PORT, local à ce serveur)."
    ;;
  apply)   need_docker; run_all; wait_ready; say "Configuration appliquée." ;;
  update)  need_docker; pull_all; run_all; wait_ready; docker image prune -f >/dev/null 2>&1 || true; say "Mise à jour terminée." ;;
  start)   docker start "$REDIS" "$GARAGE" >/dev/null; docker start "$API" >/dev/null ;;
  stop)    docker stop "$API" "$GARAGE" "$REDIS" >/dev/null ;;
  restart) docker restart "$REDIS" "$GARAGE" >/dev/null; docker restart "$API" >/dev/null ;;
  remove)
    docker rm -f "$API" "$REDIS" "$GARAGE" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    say "Conteneurs supprimés. Les fichiers restent dans $DIR."
    ;;
  purge)
    docker rm -f "$API" "$REDIS" "$GARAGE" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    rm -rf "$DIR"
    rm -f "$ENVF"
    say "Le service d'exécution de code et ses données ont été supprimés."
    ;;
  *) echo "usage : $0 install|apply|update|start|stop|restart|remove|purge" >&2; exit 2 ;;
esac
