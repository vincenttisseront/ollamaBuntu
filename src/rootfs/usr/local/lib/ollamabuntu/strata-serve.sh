#!/usr/bin/env bash
# Service ollamabuntu-strata (compte « strata ») : démarre ou arrête Strata selon le profil « Strata d'abord »
# écrit par la console (Performance > Strata) dans /etc/ollamabuntu/strata.env (STRATA_ARGS, lu par systemd).
#
#   strata-serve.sh start   « strata launch ... --no-tui » : rend la main quand le modèle est servi (le service reste actif)
#   strata-serve.sh stop    « strata launch --stop » : arrête le moteur et libère la mémoire vidéo
set -u
action="${1:-}"
export PATH="${HOME:-/var/lib/ollamabuntu/strata/home}/.local/bin:/usr/local/bin:/usr/bin:/bin"
command -v strata >/dev/null 2>&1 || { echo "Strata n'est pas installé (console > Performance > Strata > Installer)" >&2; exit 1; }
case "$action" in
  start)
    read -r -a args <<< "${STRATA_ARGS:-}"
    [ "${#args[@]}" -gt 0 ] && [ "${args[0]}" = launch ] || { echo "profil Strata absent ou invalide (STRATA_ARGS)" >&2; exit 1; }
    for a in "${args[@]}"; do
      [[ "$a" =~ ^[A-Za-z0-9._=:/@-]+$ ]] || { echo "argument refusé : $a" >&2; exit 1; }
    done
    for a in "${args[@]}"; do
      case "$a" in --stop|--status|--plan|--open) echo "argument refusé : $a" >&2; exit 1 ;; esac
    done
    exec strata "${args[@]}"
    ;;
  stop)
    exec strata launch --stop
    ;;
  *)
    sed -n '2,6p' "$0" >&2; exit 2
    ;;
esac
