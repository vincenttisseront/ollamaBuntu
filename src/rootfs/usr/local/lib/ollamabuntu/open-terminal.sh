#!/bin/bash
# =============================================================================
#  OllamaBuntu - Open Terminal pour Open WebUI (open-webui/open-terminal, MIT)
#    install | apply | update | start | stop | restart | remove | purge
#  Un conteneur sur un réseau Docker privé (ob-term) : un poste de travail Linux (shell, fichiers, Python, LibreOffice,
#  pandoc, navigateur sans écran) dans lequel les modèles d'Open WebUI exécutent des commandes et produisent des fichiers.
#  L'API n'est publiée que sur 127.0.0.1 (Open WebUI tourne en réseau hôte et la relaie aux utilisateurs). Depuis le conteneur,
#  le pare-feu de l'appliance ne laisse joindre le serveur que sur les ports déjà ouverts au réseau local (Ollama et les
#  services internes restent hors d'atteinte) ; avec le filtrage des sorties, ces ports-là sont bloqués eux aussi.
#  Un compte Linux par utilisateur d'Open WebUI (OPEN_TERMINAL_MULTI_USER) : les espaces de travail sont séparés, mais
#  ce n'est pas une frontière de sécurité entre utilisateurs (même conteneur).
#  Sorties réseau (réglage de la console) : packages = dépôts de paquets et GitHub seulement, internet = tout, none = rien.
#  Le filtrage est fait dans le conteneur (dnsmasq + iptables) : il demande NET_ADMIN, retirée avant le lancement du service.
# =============================================================================
set -Eeuo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
IMAGE=${OB_TERMINAL_IMAGE:-ghcr.io/open-webui/open-terminal:latest}
ENVF=${OB_TERMINAL_ENV:-/etc/ollamabuntu/open-terminal.env}
DIR=${OB_TERMINAL_DIR:-/var/lib/ollamabuntu/open-terminal}
NAME=ob-terminal
NET=ob-term
PORT=${OB_TERMINAL_PORT:-8003}
MIN_FREE_KB=${OB_TERMINAL_MIN_FREE_KB:-12582912}
# Dépôts de paquets (Python, Node, Debian) et GitHub : de quoi installer un outil manquant, sans accès au reste d'Internet.
PACKAGE_DOMAINS="pypi.org,files.pythonhosted.org,registry.npmjs.org,deb.debian.org,security.debian.org,github.com,*.githubusercontent.com,codeload.github.com,objects.githubusercontent.com"
say() { echo ">>> $*"; }
trap 'say "ERREUR à la ligne $LINENO : $BASH_COMMAND"' ERR
val() { grep -m1 "^$1=" "$ENVF" | cut -d= -f2- || true; }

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
    say "ERREUR : moins de 12 Go libres pour Docker ($((free / 1024)) Mo) : l'image d'Open Terminal est volumineuse (LibreOffice, navigateur)."
    exit 1
  fi
}

pull_image() {
  say "Téléchargement de l'image $IMAGE (plusieurs Go, patience)"
  docker pull "$IMAGE"
  say "Version de l'image : $(docker image inspect --format '{{index .RepoDigests 0}}' "$IMAGE" 2>/dev/null || echo inconnue)"
}

run_container() {
  [[ -f $ENVF ]] || { say "ERREUR : configuration absente ($ENVF)."; exit 1; }
  local key mem cpus net
  key=$(val API_KEY)
  [[ $key =~ ^[0-9a-f]{32,128}$ ]] || { say "ERREUR : clé d'API absente ou invalide dans $ENVF."; exit 1; }
  mem=$(val MEMORY); [[ $mem =~ ^[0-9]{1,3}g$ ]] || mem=4g
  cpus=$(val CPUS); [[ $cpus =~ ^[1-9][0-9]?$ ]] || cpus=2
  net=$(val NETWORK)
  install -d -m 0755 "$DIR" "$DIR/home"
  docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  local fw=()
  case $net in
    internet) say "Sorties réseau : Internet complet" ;;
    none) say "Sorties réseau : aucune"; fw=(--cap-add NET_ADMIN -e "OPEN_TERMINAL_ALLOWED_DOMAINS=") ;;
    *) say "Sorties réseau : dépôts de paquets et GitHub seulement"; fw=(--cap-add NET_ADMIN -e "OPEN_TERMINAL_ALLOWED_DOMAINS=$PACKAGE_DOMAINS") ;;
  esac
  say "Démarrage d'Open Terminal (mémoire $mem, $cpus processeur(s))"
  docker run -d --name "$NAME" --restart always --network "$NET" --init \
    --memory "$mem" --memory-swap "$mem" --cpus "$cpus" --pids-limit 2048 \
    --log-driver json-file --log-opt max-size=10m --log-opt max-file=2 \
    -p "127.0.0.1:$PORT:8000" \
    -v "$DIR/home":/home \
    -e OPEN_TERMINAL_API_KEY="$key" -e OPEN_TERMINAL_MULTI_USER=true -e OPEN_TERMINAL_ENABLE_AGENTS=false \
    -e OPEN_TERMINAL_MAX_SESSIONS=16 -e OPEN_TERMINAL_EXECUTE_TIMEOUT=120 \
    "${fw[@]}" "$IMAGE" >/dev/null
}

wait_ready() {
  local i
  say "Attente d'Open Terminal (jusqu'à 3 minutes)..."
  for ((i = 0; i < 60; i++)); do
    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then say "Open Terminal répond."; return 0; fi
    sleep 3
  done
  say "ERREUR : Open Terminal ne répond pas. Dernières lignes de son journal :"
  docker logs --tail 60 "$NAME" 2>&1 || true
  return 1
}

case "${1:-}" in
  install)
    need_docker; check_space; pull_image; run_container; wait_ready
    say "Open Terminal est prêt (127.0.0.1:$PORT, local à ce serveur ; les utilisateurs y accèdent depuis Open WebUI)."
    ;;
  apply)   need_docker; run_container; wait_ready; say "Configuration appliquée." ;;
  update)  need_docker; pull_image; run_container; wait_ready; docker image prune -f >/dev/null 2>&1 || true; say "Mise à jour terminée." ;;
  start)   docker start "$NAME" >/dev/null ;;
  stop)    docker stop "$NAME" >/dev/null ;;
  restart) docker restart "$NAME" >/dev/null ;;
  remove)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    say "Conteneur supprimé. Les espaces de travail des utilisateurs restent dans $DIR/home."
    ;;
  purge)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    rm -rf "$DIR"
    rm -f "$ENVF"
    say "Open Terminal et les espaces de travail des utilisateurs ont été supprimés."
    ;;
  *) echo "usage : $0 install|apply|update|start|stop|restart|remove|purge" >&2; exit 2 ;;
esac
