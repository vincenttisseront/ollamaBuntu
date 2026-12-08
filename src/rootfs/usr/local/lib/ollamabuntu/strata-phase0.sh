#!/usr/bin/env bash
# Phase 0 : test de faisabilité de Strata sur le serveur OllamaBuntu.
# Ne modifie pas l'appliance : lecture seule (check) et requêtes HTTP (bench).
#
#   strata-phase0.sh check                      prérequis : GPU, ROCm, RAM, disque
#   strata-phase0.sh bench URL MODELE [N]       débit (jetons/s) d'un point d'accès
#                                               compatible OpenAI, ~8K de contexte
#
# Exemples de bench :
#   llama.cpp (référence) : strata-phase0.sh bench http://127.0.0.1:11700 qwen4
#   Strata                : strata-phase0.sh bench http://127.0.0.1:8080  qwen4
# Critère de passage : au moins 25 jetons/s au décodage (15,5 avec llama.cpp).
set -u

cmd="${1:-}"

check() {
  echo "== GPU =="
  if command -v rocminfo >/dev/null 2>&1; then
    rocminfo 2>/dev/null | grep -Eo 'gfx[0-9a-f]+' | sort -u | sed 's/^/arch : /'
  else
    echo "rocminfo absent (normal : Ollama n'apporte que les bibliothèques d'exécution)"
  fi
  for d in /usr/local/lib/ollama/rocm* /opt/rocm*; do
    [ -d "$d" ] && echo "ROCm : $d"
  done
  command -v hipcc >/dev/null 2>&1 && echo "hipcc : présent" || echo "hipcc : absent (nécessaire pour une compilation HIP)"
  echo "== Mémoire =="
  free -g | awk 'NR==1||NR==2||NR==3'
  echo "== Disque (modèles) =="
  df -h /var/lib 2>/dev/null | tail -1
  echo "== Moteurs en cours =="
  ss -ltnp 2>/dev/null | grep -E ':(11[0-9]{3}|8080)\b' || echo "aucun"
}

bench() {
  local url="${1:-}" model="${2:-}" n="${3:-3}"
  [ -n "$url" ] && [ -n "$model" ] || { echo "usage : $0 bench URL MODELE [N]" >&2; exit 2; }
  python3 -I - "$url" "$model" "$n" <<'PY'
import json, sys, time, urllib.error, urllib.request

url, model, n = sys.argv[1].rstrip("/"), sys.argv[2], int(sys.argv[3])
# ~8K jetons de contexte : texte répétitif, identique d'un essai à l'autre.
para = "Le serveur d'inférence répond aux applications de l'entreprise. "
prompt = (para * 520) + "\nRésume en une phrase."

def run(max_tokens):
    body = json.dumps({
        "model": model, "stream": True, "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(url + "/v1/chat/completions", body,
                                 {"Content-Type": "application/json"})
    t0 = time.time(); first = None; toks = 0
    with urllib.request.urlopen(req, timeout=1800) as r:
        for line in r:
            if not line.startswith(b"data:") or b"[DONE]" in line:
                continue
            try:
                d = json.loads(line[5:])
            except ValueError:
                continue
            ch = (d.get("choices") or [{}])[0].get("delta") or {}
            if ch.get("content") or ch.get("reasoning_content"):
                if first is None:
                    first = time.time()
                toks += 1
    end = time.time()
    return first - t0 if first else None, (toks - 1) / (end - first) if first and toks > 1 else None, toks

print("essai   1er jeton (s)   décodage (jetons/s)   jetons")
res = []
for i in range(n):
    try:
        ttft, tps, toks = run(128)
    except (urllib.error.URLError, OSError) as e:
        print("\nRien ne répond sur %s (%s)." % (url, getattr(e, "reason", e)))
        print("Démarrez d'abord le moteur à mesurer : Strata par l'étape « Lancer », un moteur llama.cpp par l'onglet « Moteur MoE ».")
        sys.exit(3)
    res.append(tps)
    print(f"{i+1:<7} {ttft if ttft is None else round(ttft,1)!s:<16} {tps if tps is None else round(tps,1)!s:<21} {toks}")
ok = [x for x in res[1:] if x]  # le premier essai chauffe le cache de pages
if ok:
    best = max(ok)
    print(f"\ndécodage à chaud : {best:.1f} jetons/s ->",
          "PASSE (>= 25)" if best >= 25 else "SOUS LE SEUIL (< 25)")
PY
}

case "$cmd" in
  check) check ;;
  bench) shift; bench "$@" ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
