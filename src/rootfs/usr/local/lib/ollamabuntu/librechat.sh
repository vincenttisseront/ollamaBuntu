#!/bin/bash
# =============================================================================
#  OllamaBuntu - déploiement et gestion de LibreChat (conteneurs Docker)
#    install | update | apply | start | stop | restart | remove | purge
#  Deux conteneurs en réseau hôte, publiés seulement sur 127.0.0.1 :
#    librechat (application, port 3080) et librechat-mongodb (base, port 27017).
#  La console OllamaBuntu publie LibreChat en HTTPS sur le port 8443, comme Open WebUI
#  (une seule des deux interfaces est déployée à la fois).
# =============================================================================
set -Eeuo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
IMAGE=${OB_LIBRECHAT_IMAGE:-ghcr.io/danny-avila/librechat-dev:latest}
MONGO_IMAGE=${OB_LIBRECHAT_MONGO_IMAGE:-docker.io/library/mongo:8.0.17}
NAME=librechat
DB_NAME=librechat-mongodb
DIR=${OB_LIBRECHAT_DIR:-/var/lib/ollamabuntu/librechat}
ENVF=${OB_LIBRECHAT_ENV:-/etc/ollamabuntu/librechat.env}
ADMINF=${OB_LIBRECHAT_ADMIN:-/etc/ollamabuntu/librechat-admin.env}
PORT=3080
MONGO_PORT=27017
# Recherche dans les documents (RAG) : API de lecture + base pgvector, seulement si la console a écrit $RAGF.
RAGF=${OB_LIBRECHAT_RAG:-/etc/ollamabuntu/librechat-rag.env}
RAG_NAME=librechat-rag
VEC_NAME=librechat-vectordb
RAG_IMAGE=${OB_LIBRECHAT_RAG_IMAGE:-ghcr.io/danny-avila/librechat-rag-api-dev-lite:latest}
VEC_IMAGE=${OB_LIBRECHAT_VECTOR_IMAGE:-docker.io/pgvector/pgvector:0.8.0-pg15-trixie}
RAG_PORT=8001
VEC_PORT=5433
EMBED_MODEL=nomic-embed-text
MIN_FREE_KB=${OB_LIBRECHAT_MIN_FREE_KB:-6291456}
OWNER=1000:1000
say() { echo ">>> $*"; }
trap 'say "ERREUR à la ligne $LINENO : $BASH_COMMAND"' ERR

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
    say "ERREUR : moins de 6 Go libres pour Docker ($((free / 1024)) Mo)."
    exit 1
  fi
}

prepare_dirs() {
  install -d -o "${OWNER%%:*}" -g "${OWNER##*:}" "$DIR" "$DIR/mongo" "$DIR/uploads" "$DIR/logs" "$DIR/images"
  [[ -s $DIR/librechat.yaml ]] || { echo "# vide : remplacé par la console" > "$DIR/librechat.yaml"; }
}

# Le fichier librechat.yaml est écrit par la console (décrit le routeur OllamaBuntu comme point d'accès).
run_mongo() {
  docker rm -f "$DB_NAME" >/dev/null 2>&1 || true
  # La base n'est jamais ouverte au réseau : réseau hôte, mais mongod n'écoute que sur 127.0.0.1 (pas d'authentification).
  docker run -d --name "$DB_NAME" --restart always --network host --user "$OWNER" \
    -v "$DIR/mongo":/data/db --log-driver json-file --log-opt max-size=10m --log-opt max-file=2 \
    "$MONGO_IMAGE" mongod --noauth --bind_ip 127.0.0.1 --port "$MONGO_PORT" >/dev/null
}

wait_mongo() {
  local i
  say "Démarrage de MongoDB..."
  for ((i = 0; i < 40; i++)); do
    if (exec 3<>"/dev/tcp/127.0.0.1/$MONGO_PORT") 2>/dev/null; then say "MongoDB répond."; return 0; fi
    sleep 3
  done
  say "ERREUR : MongoDB ne répond pas. Dernières lignes de son journal :"
  docker logs --tail 40 "$DB_NAME" 2>&1 || true
  return 1
}

ensure_mongo() {
  local st
  st=$(docker inspect -f '{{.State.Status}}' "$DB_NAME" 2>/dev/null || echo absent)
  case $st in
    running) return 0 ;;
    absent) run_mongo; wait_mongo ;;
    *) docker start "$DB_NAME" >/dev/null 2>&1 || run_mongo; wait_mongo ;;
  esac
}

rag_value() { grep -m1 "^$1=" "$RAGF" | cut -d= -f2-; }

# Lance (ou retire) la base pgvector et l'API RAG selon la présence de $RAGF. Tout écoute sur 127.0.0.1 seulement.
ensure_rag() {
  if [[ ! -f $RAGF ]]; then
    docker rm -f "$RAG_NAME" "$VEC_NAME" >/dev/null 2>&1 || true
    return 0
  fi
  say "Recherche dans les documents : base pgvector et API RAG"
  install -d -o 999 -g 999 "$DIR/pgdata"
  docker image inspect "$VEC_IMAGE" >/dev/null 2>&1 || docker pull "$VEC_IMAGE"
  docker image inspect "$RAG_IMAGE" >/dev/null 2>&1 || docker pull "$RAG_IMAGE"
  if ! curl -fsS http://127.0.0.1:11434/api/tags 2>/dev/null | grep -q "\"$EMBED_MODEL"; then
    say "Téléchargement du modèle d'embedding $EMBED_MODEL"
    /usr/local/bin/ollama pull "$EMBED_MODEL" || say "AVERTISSEMENT : modèle $EMBED_MODEL non téléchargé (accès Internet d'Ollama coupé ?) : la recherche dans les documents échouera."
  fi
  docker rm -f "$VEC_NAME" "$RAG_NAME" >/dev/null 2>&1 || true
  docker run -d --name "$VEC_NAME" --restart always --network host \
    -e POSTGRES_DB="$(rag_value POSTGRES_DB)" -e POSTGRES_USER="$(rag_value POSTGRES_USER)" -e POSTGRES_PASSWORD="$(rag_value POSTGRES_PASSWORD)" \
    -v "$DIR/pgdata":/var/lib/postgresql/data --log-driver json-file --log-opt max-size=10m --log-opt max-file=2 \
    "$VEC_IMAGE" postgres -c listen_addresses=127.0.0.1 -c port="$VEC_PORT" >/dev/null
  local i
  for ((i = 0; i < 30; i++)); do
    (exec 3<>"/dev/tcp/127.0.0.1/$VEC_PORT") 2>/dev/null && break
    sleep 2
  done
  docker run -d --name "$RAG_NAME" --restart always --network host --env-file "$RAGF" \
    --log-driver json-file --log-opt max-size=10m --log-opt max-file=2 "$RAG_IMAGE" >/dev/null
}

run_container() {
  prepare_dirs
  ensure_mongo
  ensure_rag
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run -d --name "$NAME" --restart always --network host --user "$OWNER" --env-file "$ENVF" \
    -v "$DIR/librechat.yaml":/app/librechat.yaml:ro -v "$DIR/uploads":/app/uploads -v "$DIR/logs":/app/api/logs \
    -v "$DIR/images":/app/client/public/images \
    --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 "$IMAGE" >/dev/null
}

wait_ready() {
  local i
  say "Démarrage de LibreChat (jusqu'à 5 minutes au premier lancement)..."
  for ((i = 0; i < 100; i++)); do
    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then say "LibreChat répond."; return 0; fi
    sleep 3
  done
  say "ERREUR : LibreChat ne répond pas. Dernières lignes de son journal :"
  docker logs --tail 60 "$NAME" 2>&1 || true
  return 1
}

# Crée le compte administrateur par l'API d'inscription (le premier compte inscrit devient administrateur). Le mot de passe est lu dans le
# fichier réservé à root : jamais dans une ligne de commande.
create_admin() {
  [[ -f $ADMINF ]] || return 0
  say "Création du compte administrateur"
  python3 - "$ADMINF" "$PORT" <<'PY'
import sys, json, re, urllib.request, urllib.error
env = {}
for line in open(sys.argv[1], encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.rstrip("\n").split("=", 1)
        env[k] = v
user = re.sub(r"[^A-Za-z0-9_.-]", "", env["ADMIN_EMAIL"].split("@")[0])[:40] or "admin"
body = json.dumps({"name": env["ADMIN_NAME"], "email": env["ADMIN_EMAIL"], "username": user,
                   "password": env["ADMIN_PASSWORD"], "confirm_password": env["ADMIN_PASSWORD"]}).encode()
req = urllib.request.Request("http://127.0.0.1:%s/api/auth/register" % sys.argv[2], body, {"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=90) as r:
        print(">>> LibreChat a répondu %d" % r.status)
except urllib.error.HTTPError as e:
    print(">>> ERREUR : LibreChat a refusé la création du compte (%d) : %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))
    sys.exit(1)
PY
  rm -f "$ADMINF"
  # L'inscription libre est refusée dès que l'administrateur existe.
  sed -i 's/^ALLOW_REGISTRATION=.*/ALLOW_REGISTRATION=false/' "$ENVF"
  say "Compte administrateur créé ; inscription libre fermée."
  run_container
  wait_ready
}

case "${1:-}" in
  install)
    [[ -f $ENVF ]] || { say "ERREUR : configuration absente ($ENVF)."; exit 1; }
    need_docker
    check_space
    say "Téléchargement de l'image $IMAGE"
    docker pull "$IMAGE"
    say "Téléchargement de l'image $MONGO_IMAGE"
    docker pull "$MONGO_IMAGE"
    run_container
    wait_ready
    create_admin
    say "LibreChat est prêt : https://<adresse-du-serveur>:8443/"
    ;;
  update)
    need_docker
    [[ ! -f $RAGF ]] || { docker pull "$RAG_IMAGE" || true; docker rm -f "$RAG_NAME" >/dev/null 2>&1 || true; }
    say "Téléchargement de la dernière image $IMAGE (la base MongoDB n'est jamais changée de version automatiquement)"
    docker pull "$IMAGE"
    run_container
    wait_ready
    docker image prune -f >/dev/null 2>&1 || true
    say "Mise à jour terminée."
    ;;
  apply)
    need_docker
    say "Application de la configuration (recréation du conteneur, données conservées)"
    run_container
    wait_ready
    say "Configuration appliquée."
    ;;
  start)   docker start "$DB_NAME" "$NAME" >/dev/null; [[ ! -f $RAGF ]] || docker start "$VEC_NAME" "$RAG_NAME" >/dev/null 2>&1 || true ;;
  stop)    docker stop "$NAME" "$DB_NAME" >/dev/null; docker stop "$RAG_NAME" "$VEC_NAME" >/dev/null 2>&1 || true ;;
  restart) docker restart "$DB_NAME" "$NAME" >/dev/null; [[ ! -f $RAGF ]] || docker restart "$VEC_NAME" "$RAG_NAME" >/dev/null 2>&1 || true ;;
  remove)
    docker rm -f "$NAME" "$DB_NAME" "$RAG_NAME" "$VEC_NAME" >/dev/null 2>&1 || true
    say "Conteneurs supprimés. Les conversations et comptes restent dans $DIR."
    ;;
  purge)
    docker rm -f "$NAME" "$DB_NAME" "$RAG_NAME" "$VEC_NAME" >/dev/null 2>&1 || true
    rm -rf "$DIR"
    rm -f "$ENVF" "$ADMINF" "$RAGF" /etc/ollamabuntu/librechat-url.env /etc/ollamabuntu/librechat-sso.json /etc/ollamabuntu/librechat-files.json
    say "LibreChat et toutes ses données ont été supprimés."
    ;;
  *) echo "usage : $0 install|update|apply|start|stop|restart|remove|purge" >&2; exit 2 ;;
esac
