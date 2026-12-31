#!/usr/bin/env python3
"""OllamaBuntu - routeur et contrôle d'accès de l'API Ollama.

  - Accès local (127.0.0.1:11434, HTTP) : console, Open WebUI, outils du serveur ;
    sans clé, tous droits.
  - Accès réseau (publication.json) : port et TLS au choix, filtrage par adresse,
    clés d'API (Authorization: Bearer) avec droits et modèles autorisés par clé.
  - Chaque requête est envoyée à l'instance Ollama du modèle demandé : groupe de GPU
    (pools.json) ou instance principale (127.0.0.1:11400). Réponses relayées en flux.
Bibliothèque standard de Python uniquement.
"""
import hashlib
import hmac
import http.client
import http.server
import ipaddress
import json
import os
import random
import re
import select
import socket
import ssl
import sys
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clientwatch  # noqa: E402
import limits  # noqa: E402
import agentguard  # noqa: E402
import balancing  # noqa: E402
import modelpick  # noqa: E402
import privacy  # noqa: E402
import rag  # noqa: E402
import rcache  # noqa: E402

ETC = os.environ.get("OB_ETC", "/etc/ollamabuntu")
POOLS_FILE = os.path.join(ETC, "pools.json")
ENGINES_FILE = os.path.join(ETC, "engines.json")   # moteurs llama.cpp (modèles MoE) : un démon compatible Ollama par modèle
PUB_FILE = os.path.join(ETC, "publication.json")
TLS_DIR = os.path.join(ETC, "router-tls")
USAGE_FILE = os.environ.get("OB_ROUTER_USAGE", "/var/lib/ollamabuntu-router/usage.json")
MAIN = os.environ.get("OB_MAIN", "127.0.0.1:11400")
LOCAL = os.environ.get("OB_ROUTER_LISTEN", "127.0.0.1:11434")
# Requêtes qui modifient le magasin de modèles : toujours l'instance principale
MANAGEMENT = ("/api/pull", "/api/push", "/api/delete", "/api/create", "/api/copy", "/api/blobs")
INFERENCE = ("/api/generate", "/api/chat", "/api/embed", "/api/embeddings",
             "/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/responses")
READ_GET = ("/", "/api/tags", "/api/ps", "/api/version", "/v1/models")
FILTERED = ("/api/tags", "/api/ps", "/v1/models")   # listes filtrées selon les modèles autorisés
POLICY_FILE = os.path.join(ETC, "ai-policy.json")
# Fonctions cloud d'Ollama (compte ollama.com, recherche et lecture web, inférence distante)
CLOUD_PATHS = ("/api/web_search", "/api/web_fetch", "/api/experimental/", "/api/me", "/api/signout", "/api/usage", "/api/balance")
HOP = {"connection", "keep-alive", "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade", "host"}
MAX_BODY = 512 * 1024 * 1024
_routes = {"mtime": None, "map": {}, "pools": []}
_pub = {"mtime": None, "data": {}, "keys": {}}
_pol = {"mtime": None, "data": {}}
LIMITS_FILE = os.environ.get("OB_ROUTER_LIMITS", os.path.join(os.path.dirname(USAGE_FILE), "limits.json"))
QUEUE_WAIT = int(os.environ.get("OB_QUEUE_WAIT", "600"))   # secondes d'attente d'une requête dont la clé a atteint son plafond
FIRST_BYTE_WAIT = int(os.environ.get("OB_FIRST_BYTE_WAIT", "120"))   # délai d'attente du premier octet avant de basculer sur un autre serveur (sauf le dernier candidat)
STREAM_IDLE = int(os.environ.get("OB_STREAM_IDLE", "300"))   # secondes sans aucun octet d'Ollama avant d'abandonner (remplace l'attente d'une heure)


def resp_sock(resp):
    """Socket vivante d'une réponse http.client (pour régler son délai) : conn.sock passe à None après getresponse(), la socket appartient à la réponse."""
    try:
        return resp.fp.raw._sock
    except AttributeError:
        return None
_limiter = limits.Limiter()
_tokens = limits.Tokens()
FLEET_ROUTES = os.path.join(ETC, "fleet-routes.json")
_fleet = {"mtime": None, "data": {"servers": [], "local": {}}}
_local_models = {"t": 0.0, "names": set(), "tags": []}
_rr = {}   # tour de rôle par modèle : deux modèles qui alternent ne doivent pas se fausser l'un l'autre
_inflight = {}   # requêtes en cours par serveur : "local" ou identifiant d'un serveur du parc
_inflight_lock = threading.Lock()
_slot_cv = threading.Condition(_inflight_lock)   # réveille les requêtes qui attendent une place sur un serveur du parc
_waiters = balancing.Waiters()
_perf = balancing.Perf()
POP_FILE = os.environ.get("OB_ROUTER_POP", "/var/lib/ollamabuntu-router/popularity.json")
_pop = balancing.Popularity(POP_FILE)   # requêtes par modèle et par heure : chargement à l'avance
COLD_COST = 1.5   # stratégie « modèle déjà chargé » : charger un modèle vaut 1,5 requête en attente
BALANCE_FILE = os.path.join(ETC, "balance.json")
REQLOG_CONF = os.path.join(ETC, "request-log.json")
_bal = {"mtime": None, "data": {}}
_rqc = {"mtime": None, "data": {}}
_health = limits.Health()
_aff = limits.Affinity()


auto_substitute = modelpick.auto_substitute   # règle partagée avec la console (carte « Répartition de charge »)


SUBSTITUTE_MODES = ("strict", "overflow", "always")


def balance_conf():
    """Réglages de la répartition (balance.json, écrit par la console) : remplacement de modèle, places par serveur, préchargement."""
    d = hot_json(BALANCE_FILE, _bal)
    mode = d.get("substitute_mode")
    if mode not in SUBSTITUTE_MODES:
        mode = "always" if d.get("substitute") is True else "strict"
    slots = {}
    for k, v in (d.get("slots") or {}).items() if isinstance(d.get("slots"), dict) else ():
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if 0 < n <= 64:
            slots[str(k)] = n   # 0 ou absent : pas de limite, comme avant (Ollama gère sa propre file)
    try:
        wait = max(1.0, min(float(d.get("overflow_wait", 8)), 600.0))
    except (TypeError, ValueError):
        wait = 8.0
    return {"substitute_mode": mode, "slots": slots, "overflow_wait": wait, "prewarm": d.get("prewarm") is True}


class _CertError(OSError):
    """Le certificat présenté par un serveur du parc n'est pas celui dont l'empreinte est épinglée."""


HEDGE_MIN = float(os.environ.get("OB_ROUTER_HEDGE_MIN", "3"))   # délai minimal (s) avant de doubler une requête lente


def hedge_delay(cand, model):
    """Attente du premier serveur avant de doubler la requête : le double de son délai habituel avant la première réponse, au moins HEDGE_MIN."""
    ikey = "local" if cand[0] == "local" else cand[3]["id"]
    t = _perf.ttft(ikey, (cand[3] or {}).get("use_model") or norm(model))
    return max(HEDGE_MIN, 2.0 * t) if t else max(HEDGE_MIN, 10.0)


def substitute_enabled():
    return balance_conf()["substitute_mode"] != "strict"


def key_substitution(key):
    """Remplacement de modèle voulu pour cette clé : son réglage, sinon celui de la console."""
    v = (key or {}).get("substitution")
    return v if v in SUBSTITUTE_MODES else balance_conf()["substitute_mode"]


def origin_label(v):
    """Texte court et sûr pour un nom de client ou de serveur transmis dans un en-tête (pas de retour à la ligne, 60 caractères)."""
    return re.sub(r"[^\w .@:/+-]", "?", str(v or ""))[:60].strip()


def remote_use(s, model, flex=False, want=None):
    """Modèle que ce serveur du parc utiliserait pour répondre à `model` (le même, ou le modèle de remplacement choisi par l'administrateur,
    ou, si `flex`, un modèle choisi automatiquement), sinon None."""
    have = {norm(m.get("name") or m.get("model")) for m in s.get("models", [])}
    if model in have:
        return model
    mp = {norm(k): norm(v) for k, v in (s.get("model_map") or {}).items() if k != "*"}
    sub = mp.get(model) or norm((s.get("model_map") or {}).get("*") or "")
    if sub and sub in have:
        return sub
    if flex:
        return auto_substitute(s.get("models", []), model, want, {norm(x) for x in s.get("loaded", [])})
    return None


_wake = {}   # modèle -> heure de la dernière demande dont seule la réponse d'un serveur endormi était possible (lu par la console, qui réveille ce serveur)


def sleeping_for(model, fl):
    """Serveur du parc injoignable mais réveillable (Wake-on-LAN réglé) qui possède ce modèle, ou None."""
    for s in fl.get("servers", []):
        if not s.get("online") and s.get("wake") and remote_use(s, model):
            return s
    return None


def inflight_add(key, delta):
    with _inflight_lock:
        _inflight[key] = max(0, _inflight.get(key, 0) + delta)
        if delta < 0:
            _slot_cv.notify_all()   # une place se libère : les requêtes en attente de ce serveur se réveillent


def hot_json(path, cache):
    """Fichier JSON de réglages, relu à chaud quand il change."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = None
    with _lock:
        if mtime != cache["mtime"]:
            try:
                with open(path, encoding="utf-8") as f:
                    cache["data"] = json.load(f)
            except (OSError, ValueError):
                cache["data"] = {}
            cache["mtime"] = mtime
        return cache["data"] if isinstance(cache["data"], dict) else {}


QUEUE_CONF = os.path.join(ETC, "queue.json")   # écrit par la console : plafond global et taille de la file
_qc = {"mtime": None, "data": {}}


def queue_conf():
    d = hot_json(QUEUE_CONF, _qc)

    def num(k, hi):
        try:
            return max(0, min(int(d.get(k) or 0), hi))
        except (TypeError, ValueError):
            return 0
    return {"max_active": num("max_active", 256), "max_queue": num("max_queue", 10000), "reserved": num("reserved", 255)}


REDIRECT_CONF = os.path.join(ETC, "redirects.json")   # écrit par la console : « les demandes pour X sont servies par Y »
_rdc = {"mtime": None, "data": {}}


def redirect_rules():
    """Règles actives : [(modèle demandé normalisé, modèle servi, pourcentage, conditions, repli)].
    Conditions facultatives (cascade) : short_chars (la demande ne dépasse pas N caractères), no_tools, no_images ; repli : si le modèle servi échoue, la demande repart avec le modèle demandé."""
    out = []
    for r in (hot_json(REDIRECT_CONF, _rdc).get("rules") or [])[:50]:
        if not isinstance(r, dict) or r.get("enabled") is False or not r.get("from") or not r.get("to"):
            continue
        try:
            pct = max(1, min(100, int(r.get("percent", 100))))
        except (TypeError, ValueError):
            pct = 100
        cond = {}
        try:
            sc = int(r.get("short_chars") or 0)
        except (TypeError, ValueError):
            sc = 0
        if sc > 0:
            cond["short_chars"] = min(sc, 10_000_000)
        for k in ("no_tools", "no_images"):
            if r.get(k) is True:
                cond[k] = True
        out.append((norm(r["from"]), str(r["to"]), pct, cond, r.get("fallback") is True))
    return out


def _text_of(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(str(p.get("text", "")) for p in c if isinstance(p, dict))
    return ""


def prompt_chars(d):
    """Taille du texte envoyé au modèle (messages, consigne système, invite), en caractères."""
    n = 0
    if isinstance(d.get("messages"), list):
        n += sum(len(_text_of(m.get("content"))) for m in d["messages"] if isinstance(m, dict))
    for k in ("prompt", "system"):
        if isinstance(d.get(k), str):
            n += len(d[k])
    return n


def has_images(d):
    if d.get("images"):
        return True
    for m in d.get("messages") or []:
        if isinstance(m, dict) and (m.get("images") or (isinstance(m.get("content"), list) and any(isinstance(p, dict) and p.get("type") in ("image_url", "image", "input_image") for p in m["content"]))):
            return True
    return False


def redirect_applies(d, cond):
    """La demande remplit-elle les conditions de la règle ? (sans condition : toujours)."""
    if cond.get("no_tools") and (d.get("tools") or d.get("functions")):
        return False
    if cond.get("no_images") and has_images(d):
        return False
    if cond.get("short_chars") and prompt_chars(d) > cond["short_chars"]:
        return False
    return True


def apply_redirect_ex(body, rules=None, rnd=None):
    """Remplace le modèle d'une requête d'inférence selon les règles (une seule étape, pas d'enchaînement).
    Retourne (corps, modèle demandé, modèle servi, repli) ; le corps est inchangé si aucune règle ne s'applique."""
    rules = redirect_rules() if rules is None else rules
    if not rules or not body:
        return body, None, None, False
    try:
        d = json.loads(body)
    except ValueError:
        return body, None, None, False
    if not isinstance(d, dict) or not d.get("model"):
        return body, None, None, False
    asked = str(d["model"])
    for rule in rules:
        src, dst, pct = rule[:3]
        cond = rule[3] if len(rule) > 3 else {}
        if norm(asked) == src and norm(dst) != src:
            if cond and not redirect_applies(d, cond):
                return body, None, None, False
            if pct < 100 and (rnd or random.random)() * 100 >= pct:
                return body, None, None, False
            d["model"] = dst
            return json.dumps(d, ensure_ascii=False).encode(), asked, dst, bool(rule[4]) if len(rule) > 4 else False
    return body, None, None, False


def apply_redirect(body, rules=None, rnd=None):
    """Comme apply_redirect_ex, sans l'indication de repli : (corps, modèle demandé, modèle servi)."""
    return apply_redirect_ex(body, rules, rnd)[:3]


FOLLOW_CONF = os.path.join(ETC, "follow-loaded.json")   # écrit par la console : {"enabled": true}
_flc = {"mtime": None, "data": {}}
FOLLOW_PATHS = ("/api/chat", "/api/generate", "/v1/chat/completions", "/v1/completions")
_loaded_cache = {"t": 0.0, "names": []}


def follow_loaded_enabled():
    return hot_json(FOLLOW_CONF, _flc).get("enabled") is True


def loaded_models():
    """Modèles de conversation chargés en ce moment, moteurs llama.cpp prêts d'abord (les modèles d'embeddings sont écartés)."""
    now = time.time()
    if now - _loaded_cache["t"] < 3:
        return list(_loaded_cache["names"])
    _, pools = routes()
    addrs = [("127.0.0.1:%d" % int(p["port"]), bool(p.get("engine"))) for p in pools] + [(MAIN, False)]
    eng, other = [], []
    for addr, is_engine in sorted(addrs, key=lambda a: not a[1]):
        try:
            c = http.client.HTTPConnection(*split(addr), timeout=3)
            c.request("GET", "/api/ps")
            r = c.getresponse()
            names = [str(m.get("name") or m.get("model")) for m in json.loads(r.read() or b"{}").get("models", [])] if r.status == 200 else []
            c.close()
        except (OSError, ValueError):
            continue
        for n in names:
            if "embed" in n.lower() or n in eng or n in other:
                continue
            (eng if is_engine else other).append(n)
    _loaded_cache.update(t=now, names=eng + other)
    return eng + other


def follow_loaded_ex(body, allowed=None, loaded=None):
    """Si le modèle demandé n'est pas chargé et qu'un autre l'est (autorisé pour la clé), la demande est servie par celui-ci.
    Retourne (corps, modèle demandé, modèle servi) ; inchangé si le modèle demandé est déjà chargé ou si rien ne convient."""
    if not body:
        return body, None, None
    try:
        d = json.loads(body)
    except ValueError:
        return body, None, None
    if not isinstance(d, dict) or not d.get("model"):
        return body, None, None
    asked = str(d["model"])
    loaded = loaded_models() if loaded is None else loaded
    if norm(asked) in {norm(x) for x in loaded}:
        return body, None, None
    cand = [m for m in loaded if allowed is None or norm(m) in allowed]
    if not cand:
        return body, None, None
    d["model"] = cand[0]
    return json.dumps(d, ensure_ascii=False).encode(), asked, cand[0]


def balance_strategy():
    return "warm" if hot_json(BALANCE_FILE, _bal).get("strategy") == "warm" else "spread"


def affinity_enabled():
    return hot_json(BALANCE_FILE, _bal).get("affinity", True) is not False


def reqlog_conf():
    d = hot_json(REQLOG_CONF, _rqc)
    try:
        chars = max(40, min(int(d.get("chars", 120)), 8000))
    except (TypeError, ValueError):
        chars = 120
    return {"prompt_excerpt": d.get("prompt_excerpt") is True, "response_excerpt": d.get("response_excerpt") is True, "chars": chars, "mask": d.get("mask", True) is not False}


RAG_CONF = os.path.join(ETC, "rag.json")   # écrit par la console : modèle d'embeddings, nombre d'extraits, score minimal
RAG_DIR = os.environ.get("OB_RAG", "/var/lib/ollamabuntu/rag")
RAG_PATHS = ("/rag/search", "/rag/ask")
_ragc = {"mtime": None, "data": {}}
_rag_store = {"s": None, "dir": None}


def rag_conf():
    try:
        return rag.config_clean(hot_json(RAG_CONF, _ragc))
    except ValueError:
        return dict(rag.DEFAULTS)


def rag_store():
    if _rag_store["dir"] != RAG_DIR:
        _rag_store.update(s=rag.Store(RAG_DIR), dir=RAG_DIR)
    return _rag_store["s"]


GUARD_CONF = os.path.join(ETC, "agentguard.json")   # écrit par la console : échantillonnage par défaut et anti-boucle des agents
_gdc = {"mtime": None, "data": {}}


def guard_conf():
    try:
        return agentguard.clean_config(hot_json(GUARD_CONF, _gdc))
    except ValueError:
        return agentguard.clean_config({})


CACHE_CONF = os.path.join(ETC, "cache.json")   # écrit par la console : cache de réponses exactes et d'embeddings
CACHE_STATS = os.environ.get("OB_ROUTER_CACHE_STATS", os.path.join(os.path.dirname(USAGE_FILE), "cache-stats.json"))
_cac = {"mtime": None, "data": {}}
_resp_cache, _emb_cache, _prefixes = rcache.Lru(), rcache.Lru(), rcache.Prefixes()
_cache_state = {"purged": 0, "saved_ms": 0, "saved_tokens": 0, "dirty": threading.Event()}


def cache_conf():
    """Réglages des caches, relus à chaud ; applique la taille, la durée et une éventuelle purge demandée par la console."""
    try:
        c = rcache.clean_config(hot_json(CACHE_CONF, _cac))
    except ValueError:
        c = dict(rcache.DEFAULTS)
    _resp_cache.configure(c["max_mb"] * (1 << 20) * 3 // 4, c["ttl"])
    _emb_cache.configure(c["max_mb"] * (1 << 20) // 4, c["ttl"])
    if c["purged"] > _cache_state["purged"]:
        _cache_state["purged"] = c["purged"]
        _resp_cache.clear()
        _emb_cache.clear()
    if not c["responses"] and _resp_cache.size:
        _resp_cache.clear()
    if not c["embeddings"] and _emb_cache.size:
        _emb_cache.clear()
    return c


def cache_stats():
    return {"t": int(time.time()), "responses": _resp_cache.snapshot(), "embeddings": _emb_cache.snapshot(), "saved_ms": _cache_state["saved_ms"],
            "saved_tokens": _cache_state["saved_tokens"], "prefixes": _prefixes.snapshot()}


def cache_writer():
    """Statistiques des caches pour la console (écrites seulement quand elles changent)."""
    last = None
    while True:
        _cache_state["dirty"].wait(timeout=15)
        _cache_state["dirty"].clear()
        snap = cache_stats()
        key = json.dumps({k: v for k, v in snap.items() if k != "t"}, sort_keys=True)
        if key != last:
            last = key
            limits.write_json(CACHE_STATS, snap)
        time.sleep(5)


PRIVACY_CONF = os.path.join(ETC, "privacy.json")   # écrit par la console : catégories masquées, anonymisation, termes interdits
_pvc = {"mtime": None, "data": {}}


def privacy_conf():
    """Réglages de confidentialité, relus à chaud (valeurs invalides : réglages par défaut)."""
    d = hot_json(PRIVACY_CONF, _pvc)
    try:
        return privacy.config_clean(d)
    except ValueError:
        return privacy.default_config()


def last_user_text(path, d):
    """Dernière question de la requête, selon le format de l'API (Ollama, compatible OpenAI, Anthropic)."""
    def flat(c):
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            return " ".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in c
                            if not isinstance(p, dict) or p.get("type") in (None, "text", "input_text"))
        return ""
    if path in ("/api/generate", "/v1/completions"):
        return flat(d.get("prompt"))
    if path in ("/api/embed", "/api/embeddings", "/v1/embeddings"):
        return "(embeddings) " + flat(d.get("input") if d.get("input") is not None else d.get("prompt"))
    msgs = d.get("messages") if d.get("messages") is not None else d.get("input")
    if isinstance(msgs, str):
        return msgs
    if isinstance(msgs, list):
        for m in reversed(msgs):
            if isinstance(m, dict) and m.get("role") == "user":
                return flat(m.get("content"))
            if isinstance(m, str):
                return m
    return ""


def response_text(raw, limit=0):
    """Texte généré par le modèle, reconstitué depuis la réponse (Ollama chat/generate ou API compatible OpenAI, en flux ou non)."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    out, total = [], 0
    def take(d):
        msg = d.get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            return msg["content"]
        if isinstance(d.get("response"), str):
            return d["response"]
        ch = d.get("choices")
        if isinstance(ch, list) and ch and isinstance(ch[0], dict):
            c0 = ch[0]
            delta = c0.get("delta")
            if isinstance(delta, dict) and isinstance(delta.get("content"), str):
                return delta["content"]
            if isinstance(c0.get("message"), dict) and isinstance(c0["message"].get("content"), str):
                return c0["message"]["content"]
            if isinstance(c0.get("text"), str):
                return c0["text"]
        return ""
    for line in text.splitlines():
        line = line[5:].strip() if line.startswith("data:") else line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            piece = take(d)
            if piece:
                out.append(piece)
                total += len(piece)
                if limit and total >= limit:
                    break
    if not out:   # réponse non diffusée en flux : un seul objet JSON
        try:
            d = json.loads(text)
            if isinstance(d, dict):
                return take(d)
        except ValueError:
            pass
    return "".join(out)


def prompt_excerpt(path, body, chars, cats=None, mask=True):
    """Extrait de la demande (seulement si l'administrateur l'a activé) : début de la dernière question, données sensibles masquées
    (mask=False : contenu brut, pour le débogage)."""
    try:
        d = json.loads(body)
    except ValueError:
        return ""
    if not isinstance(d, dict):
        return ""
    return privacy.excerpt_text(last_user_text(path, d), cats if cats is not None else privacy.DEFAULT_ON, chars, mask=mask)
# Taille du contexte choisie par modèle dans la console (relue à chaud)
CTX_FILE = os.path.join(ETC, "model-context.json")
CTX_PATHS = ("/api/generate", "/api/chat", "/api/embed", "/api/embeddings")
_ctx = {"mtime": None, "data": {}}


def model_context():
    try:
        mtime = os.path.getmtime(CTX_FILE)
    except OSError:
        mtime = None
    with _lock:
        if mtime != _ctx["mtime"]:
            try:
                with open(CTX_FILE, encoding="utf-8") as f:
                    _ctx["data"] = {norm(k): int(v) for k, v in json.load(f).get("models", {}).items() if int(v) > 0}
            except (OSError, ValueError, AttributeError, TypeError):
                _ctx["data"] = {}
            _ctx["mtime"] = mtime
        return _ctx["data"]


def with_context(path, body):
    """API native d'Ollama : taille du contexte du modèle ajoutée si la requête n'en précise pas (options.num_ctx)."""
    if path not in CTX_PATHS or not body:
        return body
    ctx = model_context()
    if not ctx:
        return body
    try:
        d = json.loads(body)
    except ValueError:
        return body
    if not isinstance(d, dict) or not ctx.get(norm(str(d.get("model") or ""))):
        return body
    opts = d.get("options") if isinstance(d.get("options"), dict) else {}
    if "num_ctx" in opts:
        return body   # la requête choisit elle-même
    d["options"] = dict(opts, num_ctx=ctx[norm(str(d["model"]))])
    return json.dumps(d).encode()
# Journal des requêtes vers les modèles : métadonnées seulement (jamais les prompts ni les réponses)
REQ_LOG = os.environ.get("OB_ROUTER_REQLOG", "/var/lib/ollamabuntu-router/requests.jsonl")
REQ_LOG_MAX = 5 * 1024 * 1024
_req_lock = threading.Lock()


MIN_EVAL_NS = 20_000_000   # en dessous de 20 ms de génération, le débit n'est pas une mesure


def request_metrics(tail, elapsed, ttft):
    """Compteurs de fin de réponse : Ollama (eval_count/eval_duration) ou API compatible OpenAI (usage)."""
    text = tail.decode("utf-8", "replace")
    cands = [l[5:].strip() if l.startswith("data:") else l.strip() for l in text.splitlines()]
    cands = [c for c in cands if c.startswith("{")] or [text.strip()]
    for c in reversed(cands):
        try:
            d = json.loads(c)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if "eval_count" in d or "prompt_eval_count" in d:
            out, dur = d.get("eval_count"), d.get("eval_duration")
            return {"in_tok": d.get("prompt_eval_count"), "out_tok": out,
                    "tps": round(out / (dur / 1e9), 1) if out and dur and dur >= MIN_EVAL_NS else None,   # durée quasi nulle (moteur sans mesure) : pas de débit plutôt qu'un million de jetons/s
                    "load_ms": round(d.get("load_duration", 0) / 1e6) if d.get("load_duration") else None}
        u = d.get("usage")
        if isinstance(u, dict):
            out = u.get("completion_tokens") or u.get("output_tokens")
            gen = max(elapsed - (ttft or 0), 0.001)
            return {"in_tok": u.get("prompt_tokens") or u.get("input_tokens"), "out_tok": out,
                    "tps": round(out / gen, 1) if out else None, "load_ms": None}
    return {}


def log_request(entry):
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _req_lock:
        try:
            if os.path.exists(REQ_LOG) and os.path.getsize(REQ_LOG) > REQ_LOG_MAX:
                os.replace(REQ_LOG, REQ_LOG + ".1")
            fd = os.open(REQ_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)   # lisible du seul compte du routeur et de root
            try:
                os.fchmod(fd, 0o600)
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
        except OSError:
            pass
_lock = threading.Lock()
_usage = {}
_usage_dirty = threading.Event()


def policy():
    """Politique d'usage de l'IA (ai-policy.json), relue dès qu'elle change. Absente : cloud interdit."""
    try:
        mtime = os.path.getmtime(POLICY_FILE)
    except OSError:
        mtime = None
    with _lock:
        if mtime != _pol["mtime"]:
            try:
                with open(POLICY_FILE, encoding="utf-8") as f:
                    _pol["data"] = json.load(f)
            except (OSError, ValueError):
                _pol["data"] = {}
            _pol["mtime"] = mtime
        return _pol["data"]


def fleet():
    """Serveurs du parc utilisables pour la répartition (écrit par la console principale)."""
    try:
        mtime = os.path.getmtime(FLEET_ROUTES)
    except OSError:
        mtime = None
    with _lock:
        if mtime != _fleet["mtime"]:
            try:
                with open(FLEET_ROUTES, encoding="utf-8") as f:
                    _fleet["data"] = json.load(f)
            except (OSError, ValueError):
                _fleet["data"] = {"servers": [], "local": {}}
            _fleet["mtime"] = mtime
        return _fleet["data"]


def local_models():
    """Modèles installés sur ce serveur (cache de 10 s)."""
    if time.time() - _local_models["t"] > 10:
        try:
            c = http.client.HTTPConnection(*split(MAIN), timeout=5)
            c.request("GET", "/api/tags")
            tags = json.loads(c.getresponse().read() or b"{}").get("models", [])
            c.close()
        except (OSError, ValueError):
            tags = _local_models["tags"]
        exclude = {norm(x) for x in os.environ.get("OB_ROUTER_LOCAL_EXCLUDE", "").split(",") if x}   # essais
        tags = [m for m in tags if norm(m.get("name") or m.get("model")) not in exclude]
        _local_models.update(t=time.time(), tags=tags, names={norm(m.get("name") or m.get("model")) for m in tags})
    return _local_models


def is_cloud_model(name):
    tag = norm(name).rsplit(":", 1)[-1]
    return tag == "cloud" or tag.endswith("-cloud")


def uses_vision(body):
    """Images ou vidéos dans la requête (formats Ollama, OpenAI et Anthropic)."""
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        return False
    if not isinstance(d, dict):
        return False
    if d.get("images"):
        return True
    for m in d.get("messages") or d.get("input") or []:
        if not isinstance(m, dict):
            continue
        if m.get("images") or m.get("videos"):
            return True
        c = m.get("content")
        if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") in ("image_url", "input_image", "image", "video_url", "input_video") for x in c):
            return True
    return False


def uses_tools(body):
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        return False
    return isinstance(d, dict) and bool(d.get("tools") or d.get("functions"))


def publication():
    """Configuration d'accès réseau, relue dès que publication.json change."""
    try:
        mtime = os.path.getmtime(PUB_FILE)
    except OSError:
        mtime = None
    with _lock:
        if mtime != _pub["mtime"]:
            try:
                with open(PUB_FILE, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
            nets = []
            for c in data.get("allow") or []:
                try:
                    nets.append(ipaddress.ip_network(c, strict=False))
                except ValueError:
                    pass
            data["_nets"] = nets
            _pub.update(mtime=mtime, data=data,
                        keys={k["hash"]: k for k in data.get("keys", []) if k.get("hash") and k.get("enabled", True)})
        return _pub["data"], _pub["keys"]


def key_expired(key, today=None):
    """Clé valable jusqu'à la fin du jour d'expiration (AAAA-MM-JJ, heure locale du serveur) ; vide = sans échéance."""
    exp = str(key.get("expires") or "")
    return bool(exp) and (today or time.strftime("%Y-%m-%d")) > exp


def retry_status(status, kind, last):
    """Une réponse d'erreur justifie-t-elle d'essayer le serveur suivant ? Un serveur distant : jeton refusé (401), requête trop grosse (413), saturé ou en panne (429, 502-504),
    toujours ; une erreur interne d'Ollama (500) et les mêmes pannes sur ce serveur : seulement s'il reste un autre candidat (sinon le client voit la vraie erreur)."""
    if kind == "remote" and status in (401, 413, 429, 502, 503, 504):
        return True
    return (not last) and status in (429, 500, 502, 503, 504)


def norm(name):
    """Forme canonique d'un nom de modèle : « llama3.1 » == « llama3.1:latest » ==
    « registry.ollama.ai/library/llama3.1:latest »."""
    n = str(name or "").strip()
    for p in ("registry.ollama.ai/library/", "ollama.com/library/", "library/"):
        if n.startswith(p):
            n = n[len(p):]
    if ":" not in n.split("/")[-1]:
        n += ":latest"
    return n.lower()


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def routes():
    """Table modèle -> instance, relue dès que pools.json ou engines.json change. Retourne (table, instances) : les moteurs llama.cpp
    sont des instances comme les groupes de GPU (même table, même /api/ps)."""
    mtime = (_mtime(POOLS_FILE), _mtime(ENGINES_FILE))
    with _lock:
        if mtime != _routes["mtime"]:
            table, pools = {}, []
            try:
                with open(POOLS_FILE, encoding="utf-8") as f:
                    pools = json.load(f).get("pools", [])
            except (OSError, ValueError):
                pools = []
            for p in pools:
                for m in p.get("models", []):
                    table[norm(m)] = "127.0.0.1:%d" % int(p["port"])
            try:
                with open(ENGINES_FILE, encoding="utf-8") as f:
                    engines = json.load(f).get("engines", [])
            except (OSError, ValueError):
                engines = []
            for e in engines:
                if isinstance(e, dict) and e.get("model") and str(e.get("port", "")).isdigit():
                    table[norm(e["model"])] = "127.0.0.1:%d" % int(e["port"])
                    pools = pools + [{"id": "moteur-" + str(e.get("id")), "port": int(e["port"]), "models": [e["model"]], "engine": True,
                                      "family": "strata" if e.get("source") == "strata" else "llama.cpp"}]
            _routes.update(mtime=mtime, map=table, pools=pools)
        return _routes["map"], _routes["pools"]


CHARS_PER_TOKEN = 3      # estimation prudente (texte français ou anglais)
DEFAULT_OUTPUT = 1024    # place réservée à la réponse quand la requête ne la borne pas
NEED_PATHS = ("/api/generate", "/api/chat", "/v1/chat/completions", "/v1/completions")


def context_need(path, body):
    """Taille de contexte (jetons, estimation) qu'une demande de texte réclame : texte envoyé plus réponse. 0 si on ne peut pas l'estimer."""
    if path not in NEED_PATHS or not body:
        return 0
    try:
        d = json.loads(body)
    except ValueError:
        return 0
    if not isinstance(d, dict):
        return 0

    def chars(v):   # les images ne comptent pas
        if isinstance(v, str):
            return len(v)
        if isinstance(v, list):
            return sum(chars(x) for x in v)
        if isinstance(v, dict):
            return sum(chars(x) for k, x in v.items() if k not in ("images", "image_url", "role", "type"))
        return 0

    text = sum(chars(d.get(k)) for k in ("prompt", "system", "suffix", "messages", "tools"))
    if not text:
        return 0
    opts = d.get("options") if isinstance(d.get("options"), dict) else {}
    out = next((v for v in (opts.get("num_predict"), d.get("max_completion_tokens"), d.get("max_tokens")) if isinstance(v, int) and v > 0), DEFAULT_OUTPUT)
    return text // CHARS_PER_TOKEN + out


def local_context(model):
    """Contexte connu de ce modèle sur ce serveur : celui du moteur qui le sert, sinon celui réglé dans la console ; None si inconnu."""
    try:
        with open(ENGINES_FILE, encoding="utf-8") as f:
            for e in json.load(f).get("engines", []):
                if norm(str(e.get("model") or "")) == model and int(e.get("ctx") or 0) > 0:
                    return int(e["ctx"])
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return model_context().get(model)


def candidate_context(c, model):
    """Contexte du modèle que ce candidat utiliserait ; None s'il ne l'a pas déclaré."""
    use = (c[3] or {}).get("use_model") or model
    if c[0] == "local":
        return local_context(use)
    for m in c[3].get("models", []):
        if norm(m.get("name") or m.get("model")) == use:
            v = (m.get("details") or {}).get("context_length")
            return v if isinstance(v, int) and v > 0 else None
    return None


def fitting_context(out, model, need):
    """Écarte les serveurs dont le contexte est trop petit pour la demande. Si aucun ne suffit, garde ceux qui ont le plus grand."""
    if not need or not out:
        return out
    sizes = [candidate_context(c, model) for c in out]
    fit = [c for c, n in zip(out, sizes) if n is None or n >= need]
    return fit or [c for c, n in zip(out, sizes) if n == max(sizes)]


def engine_models():
    """Noms (normalisés) des modèles confiés à un moteur de ce serveur (llama.cpp, Strata) : ils comptent comme des modèles locaux pour la répartition."""
    return {norm(m) for p in routes()[1] if p.get("engine") for m in p.get("models", [])}


def engine_tags():
    """Modèles des moteurs déclarés (llama.cpp, Strata), au format de /api/tags (un moteur arrêté reste proposé : il démarre à la première demande)."""
    _, pools = routes()
    out = []
    for p in pools:
        if p.get("engine"):
            for m in p.get("models", []):
                out.append({"name": m, "model": m, "modified_at": "1970-01-01T00:00:00Z", "size": 0, "digest": hashlib.sha256(m.encode()).hexdigest(),
                            "details": {"format": "gguf", "family": p.get("family") or "llama.cpp"}})
    return out


def split(addr):
    host, _, port = addr.rpartition(":")
    return host, int(port)


SWAP_WAIT = float(os.environ.get("OB_ROUTER_SWAP_WAIT", "90"))   # attente maximale des requêtes en cours d'un moteur llama.cpp avant de lui reprendre la carte
SWAP_PATHS_EXEMPT = ("/api/embed", "/api/embeddings", "/v1/embeddings")   # petits modèles d'embeddings : ils ne justifient pas d'arrêter un moteur
_swap_lock = threading.Lock()


def _engine_call(port, method, path, timeout=5):
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        c.request(method, path, body=b"{}" if method == "POST" else None, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw or b"{}")
    except (OSError, ValueError, http.client.HTTPException):
        return 0, {}


def yield_card_to_ollama(target, path):
    """Un seul moteur en fonctionnement à la fois : avant d'envoyer une demande à Ollama (ou à un groupe de GPU), un moteur llama.cpp qui tourne
    est arrêté, une fois ses requêtes en cours terminées (attente de SWAP_WAIT secondes au plus ; passé ce délai, rien n'est coupé).
    Sans effet si le réglage « exclusive » d'engines.json est désactivé. Retourne les ports des moteurs arrêtés."""
    if path in SWAP_PATHS_EXEMPT:
        return []
    try:
        with open(ENGINES_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(d, dict) or d.get("exclusive") is False:
        return []
    ports = [int(e["port"]) for e in d.get("engines", []) if isinstance(e, dict) and str(e.get("port", "")).isdigit() and e.get("source") != "strata"]
    if split(target)[1] in ports:
        return []
    stopped = []
    with _swap_lock:   # un seul changement à la fois : les demandes suivantes constatent que la carte est déjà libre
        for port in ports:
            st, s = _engine_call(port, "GET", "/engine/status")
            if st != 200 or s.get("state") not in ("ready", "starting"):
                continue
            t_end = time.time() + SWAP_WAIT
            while s.get("inflight", 0) > 0 and time.time() < t_end:
                time.sleep(1)
                st, s = _engine_call(port, "GET", "/engine/status")
            if s.get("inflight", 0) == 0 and _engine_call(port, "POST", "/engine/stop", timeout=40)[0] == 200:
                stopped.append(port)
    return stopped


class Router(http.server.BaseHTTPRequestHandler):
    server_version = "OllamaBuntu-router"
    sys_version = ""
    protocol_version = "HTTP/1.0"   # réponses délimitées par la fermeture : le flux passe tel quel
    timeout = 3600

    def log_message(self, fmt, *args):
        pass

    def read_body(self):
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            parts, total = [], 0
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    break
                parts.append(self.rfile.read(size))
                self.rfile.readline()
                total += size
                if total > MAX_BODY:
                    raise ValueError("requête trop volumineuse")
            return b"".join(parts)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("requête trop volumineuse")
        return self.rfile.read(n) if n else b""

    def target_for(self, method, path, body):
        if path.startswith(MANAGEMENT) or not body:
            return MAIN
        try:
            data = json.loads(body)
        except ValueError:
            return MAIN
        model = data.get("model") or data.get("name") if isinstance(data, dict) else None
        if not model:
            return MAIN
        table, _ = routes()
        return table.get(norm(model), MAIN)

    def release_inflight(self):
        key = getattr(self, "_inflight_key", None)
        if key:
            self._inflight_key = None
            inflight_add(key, -1)

    def json_reply(self, code, obj, headers=None):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    @staticmethod
    def candidates(model, fl, kid=None, session=None, flex=False, mode=None, ticket=None, need=0):
        """Serveurs capables de répondre, du meilleur au moins bon : celui qui finira la requête le plus tôt (durée mesurée de ce modèle sur ce
        serveur, requêtes déjà en cours, modèle à charger). Une conversation (session) retourne au serveur qui l'a déjà traitée tant qu'il n'est
        pas nettement plus occupé que les autres. mode : remplacement de modèle (strict, overflow : seulement si les serveurs qui ont le modèle
        sont chargés, always). ticket : requête qui peut attendre une place ; retourne alors balancing.WAIT si tous les serveurs à places limitées sont pleins."""
        out = []
        loc = fl.get("local") or {}
        conf = balance_conf()
        mode = (mode or conf["substitute_mode"]) if flex else "strict"
        flex = mode != "strict"
        want = next((m for m in local_models()["tags"] if norm(m.get("name") or m.get("model")) == model), None)
        if model in local_models()["names"] or model in engine_models():   # un modèle servi par un moteur local (llama.cpp, Strata) est aussi un candidat
            out.append(("local", model in {norm(x) for x in loc.get("loaded", [])}, float(loc.get("load") or 0), None))
        elif flex and local_models()["tags"]:
            lsub = auto_substitute(local_models()["tags"], model, None, {norm(x) for x in loc.get("loaded", [])})
            if lsub:
                out.append(("local", lsub in {norm(x) for x in loc.get("loaded", [])}, float(loc.get("load") or 0), {"use_model": lsub}))
        for s in fl.get("servers", []):
            if not s.get("online"):
                continue
            use = remote_use(s, model, flex, want)
            if use:
                out.append(("remote", use in {norm(x) for x in s.get("loaded", [])}, float(s.get("load") or 0), dict(s, use_model=use)))
        out = fitting_context(out, model, need)
        t_now = time.time()
        sound = [c for c in out if c[0] == "local" or not _health.tripped(c[3]["id"], t_now)]
        out = sound or out   # un serveur qui vient d'échouer plusieurs fois est écarté un moment, sauf s'il n'y a pas d'autre choix
        matched = False
        rules = fl.get("rules") or []
        if rules:
            out, matched = limits.apply_rules(out, rules, kid, model)
        if matched and not out:
            return []
        sid = lambda c: "local" if c[0] == "local" else c[3]["id"]
        swapped = lambda c: bool(c[3] and c[3].get("use_model") and c[3]["use_model"] != model)
        slots = conf["slots"]
        with _inflight_lock:
            strategy = balance_strategy()
            turn = _rr.get(model, 0)
            _rr[model] = turn + 1
            busy = lambda c: _inflight.get(sid(c), 0)
            par = lambda c: slots.get(sid(c), 0) or 1
            svcs, _known = _perf.services([(sid(c), (c[3] or {}).get("use_model") or model) for c in out])
            if mode == "overflow" and any(swapped(c) for c in out) and any(not swapped(c) for c in out):
                # le modèle demandé d'abord : un autre modèle ne sert que si les serveurs qui l'ont sont déjà chargés
                wait = min(balancing.queue_delay(svcs[i], busy(c), par(c)) for i, c in enumerate(out) if not swapped(c))
                if wait <= conf["overflow_wait"]:
                    keep = [i for i, c in enumerate(out) if not swapped(c)]
                    out, svcs = [out[i] for i in keep], [svcs[i] for i in keep]
            size = max(len(out), 1)

            def full(c):
                lim = slots.get(sid(c), 0)
                return lim > 0 and busy(c) >= lim

            def score(i, c):
                rank = (i + turn) % size   # à égalité, les serveurs se relaient
                if strategy == "warm":   # modèle déjà en mémoire d'abord, sauf si ce serveur est déjà occupé
                    cst = balancing.cost(svcs[i], busy(c), par(c), 0 if c[1] else COLD_COST, c[2])
                else:
                    cst = balancing.cost(svcs[i], busy(c), par(c))
                return (full(c), round(cst, 1), rank)
            ordered = [c for _, c in sorted(((score(i, c), c) for i, c in enumerate(out)), key=lambda t: t[0])]
            if session and len(ordered) > 1 and affinity_enabled():
                by_id = {sid(c): c for c in ordered}
                new_ids, _hit = _aff.order(session, [sid(c) for c in ordered], {i: _inflight.get(i, 0) for i in by_id})
                ordered = sorted([by_id[i] for i in new_ids], key=full)   # une place pleine reste derrière, même pour l'affinité
            if ticket is not None:   # file centrale : tant qu'aucune place n'est libre (ou qu'une requête mieux classée l'attend), on attend
                now = time.time()
                if any(slots.get(sid(c), 0) for c in ordered):
                    free = [sid(c) for c in ordered if not full(c)]
                    if not free or _waiters.must_yield(ticket, free, now):
                        if not ticket["queued"]:
                            _waiters.register(ticket, [sid(c) for c in ordered])
                        return balancing.WAIT
                if ticket["queued"]:
                    _waiters.drop(ticket)
            if ordered and any(c[0] == "remote" or c[3] for c in ordered):   # choix et réservation d'un seul geste : deux requêtes simultanées ne visent pas le même serveur
                k = sid(ordered[0])
                _inflight[k] = _inflight.get(k, 0) + 1
        return ordered

    def _open(self, cand, method, path, body, headers, model, table):
        """Connexion à un serveur candidat, envoi de la requête, attente des en-têtes de réponse. Retourne (connexion, réponse, étiquette) ;
        lève OSError (ou ssl/http) si le serveur est injoignable, _CertError si son certificat n'est pas celui attendu."""
        kind, _loaded, _load, srv = cand
        conn = None
        try:
            if kind == "local":
                target = table.get(norm(model), MAIN)
                yield_card_to_ollama(target, self.path.split("?")[0])
                conn = http.client.HTTPConnection(*split(target), timeout=STREAM_IDLE)
                lbody = body
                if srv and srv.get("use_model") and srv["use_model"] != norm(model):   # modèle différent choisi automatiquement
                    try:
                        d = json.loads(body)
                        d["model"] = srv["use_model"]
                        lbody = json.dumps(d).encode()
                    except (ValueError, TypeError, AttributeError):
                        lbody = body
                conn.request(method, self.path, body=lbody, headers=dict(headers, **{"Content-Length": str(len(lbody))}))
                return conn, conn.getresponse(), target
            u = urllib.parse.urlsplit(srv["url"])
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE   # certificat autosigné : empreinte épinglée vérifiée ci-dessous
            conn = http.client.HTTPSConnection(u.hostname, u.port or 443, context=ctx, timeout=STREAM_IDLE)
            conn.connect()
            h = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest().upper()
            if ":".join(h[i:i + 2] for i in range(0, 64, 2)) != srv["fingerprint"]:
                raise _CertError(srv["name"])
            rbody = body
            if srv.get("use_model") and srv["use_model"] != norm(model):   # le serveur reçoit son modèle de remplacement
                try:
                    d = json.loads(body)
                    d["model"] = srv["use_model"]
                    rbody = json.dumps(d).encode()
                except (ValueError, TypeError, AttributeError):
                    rbody = body
            conn.request(method, "/api/fleet/ollama" + self.path, body=rbody,
                         headers=dict(headers, **{"Content-Length": str(len(rbody))}, Authorization="Bearer " + srv["token"],
                                      **{"X-OB": "1", "X-OB-From": origin_label(socket.gethostname()), "X-OB-Client": origin_label((self.req_meta or {}).get("client") or "local")}))
            return conn, conn.getresponse(), "serveur:" + srv["name"]
        except BaseException:
            if conn is not None:
                conn.close()
            raise

    @staticmethod
    def _drop(conn, ikey):
        """Abandonne une tentative : coupe la connexion (même si un autre fil attend dessus) et libère la place du serveur."""
        try:
            if conn.sock is not None:
                conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            conn.close()
        except OSError:
            pass
        inflight_add(ikey, -1)

    def _race(self, first, second, last2, method, path, body, headers, model, table):
        """Requête doublée : la première tentative part tout de suite ; si elle n'a rien répondu après `délai`, la même requête part sur le
        serveur suivant et la première réponse valable l'emporte (l'autre connexion est coupée). Retourne (rang gagnant, connexion, réponse, étiquette)
        ou None si les deux ont échoué (échecs déjà notés)."""
        import queue
        q, lock, st = queue.Queue(), threading.Lock(), {"winner": None}

        def run(rank, cand, last):
            ikey = "local" if cand[0] == "local" else cand[3]["id"]
            try:
                conn, resp, label = self._open(cand, method, path, body, headers, model, table)
            except (OSError, ssl.SSLError, http.client.HTTPException) as e:
                with lock:
                    q.put((rank, "err", e, None))
                return
            if retry_status(resp.status, cand[0], last):
                conn.close()
                with lock:
                    q.put((rank, "status", resp.status, None))
                return
            with lock:
                if st["winner"] is not None:   # une autre tentative a déjà gagné : celle-ci se retire
                    self._drop(conn, ikey)
                    return
                q.put((rank, "ok", (conn, resp, label), None))

        cands = [first, second]
        delay = hedge_delay(first, model)
        threading.Thread(target=run, args=(0, first, False), daemon=True).start()
        started, got = 1, 0
        t_end = time.time() + delay
        while got < started or started < 2:
            try:
                rank, kind, val, _ = q.get(timeout=max(0.05, t_end - time.time()) if started < 2 else 3700)
            except queue.Empty:
                if started < 2:   # le premier serveur tarde : on double la requête
                    inflight_add("local" if second[0] == "local" else second[3]["id"], 1)
                    threading.Thread(target=run, args=(1, second, last2), daemon=True).start()
                    started += 1
                    if self.req_meta is not None:
                        self.req_meta["hedged"] = True
                    continue
                break
            got += 1
            c = cands[rank]
            ikey = "local" if c[0] == "local" else c[3]["id"]
            name = "local" if c[0] == "local" else c[3]["name"]
            if kind == "ok":
                with lock:
                    st["winner"] = rank
                    while True:   # une autre réponse arrivée dans l'intervalle : on la ferme
                        try:
                            r2, k2, v2, _ = q.get_nowait()
                        except queue.Empty:
                            break
                        i2 = "local" if cands[r2][0] == "local" else cands[r2][3]["id"]
                        if k2 == "ok":
                            self._drop(v2[0], i2)
                        else:
                            self._lost(cands[r2], k2, v2)
                            inflight_add(i2, -1)
                return (rank,) + val
            if kind == "err" and isinstance(val, _CertError):
                print("répartition : certificat inattendu pour %s, serveur écarté" % name, flush=True)
            else:
                self._lost(c, kind, val)
            inflight_add(ikey, -1)
            if started < 2:   # échec avant le délai : c'est un simple basculement
                inflight_add("local" if second[0] == "local" else second[3]["id"], 1)
                threading.Thread(target=run, args=(1, second, last2), daemon=True).start()
                started += 1
        return None

    def _lost(self, cand, kind, val):
        name = "local" if cand[0] == "local" else cand[3]["name"]
        ikey = "local" if cand[0] == "local" else cand[3]["id"]
        if kind == "status":
            print("répartition : %s a répondu %d, serveur suivant" % (name, val), flush=True)
            self.note_failure(ikey, name, str(val))
        else:
            print("répartition : %s indisponible (%s), serveur suivant" % (name, val), flush=True)
            self.note_failure(ikey, name, "injoignable")

    def balanced(self, method, path, body, cands, model, esc=None, allowed=None):
        """Envoie la requête au premier serveur capable ; en cas d'échec avant le premier octet envoyé au client (connexion refusée, erreur 5xx,
        réponse vide ou coupée), la même requête est rejouée sur le serveur suivant. Les échecs sont mémorisés (disjoncteur) et journalisés.
        Une clé « doubler les requêtes lentes » lance en plus la requête sur le serveur suivant si le premier tarde."""
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() not in ("content-length", "authorization", "x-api-key")}
        headers["Content-Length"] = str(len(body))
        table, _ = routes()
        hedge = (getattr(self, "_key", None) or {}).get("hedge") is True and len(cands) >= 2 and self.req_meta is not None and self.command != "HEAD"
        idx = 0
        while idx < len(cands):
            cand = cands[idx]
            kind, _loaded, _load, srv = cand
            ikey = "local" if kind == "local" else srv["id"]
            name = "local" if kind == "local" else srv["name"]
            last = idx == len(cands) - 1
            if idx:
                inflight_add(ikey, 1)   # le premier choix est déjà réservé par candidates()
            if hedge and idx == 0:
                won = self._race(cand, cands[1], len(cands) == 2, method, path, body, headers, model, table)
                if won is None:
                    idx = 2
                    continue
                idx, conn, resp, label = won
                cand = cands[idx]
                kind, _loaded, _load, srv = cand
                ikey = "local" if kind == "local" else srv["id"]
                name = "local" if kind == "local" else srv["name"]
                last = idx == len(cands) - 1
            else:
                try:
                    conn, resp, label = self._open(cand, method, path, body, headers, model, table)
                except _CertError:
                    print("répartition : certificat inattendu pour %s, serveur écarté" % name, flush=True)
                    inflight_add(ikey, -1)
                    idx += 1
                    continue
                except (OSError, ssl.SSLError, http.client.HTTPException) as e:
                    print("répartition : %s indisponible (%s), serveur suivant" % (name, e), flush=True)
                    self.note_failure(ikey, name, "injoignable")
                    inflight_add(ikey, -1)
                    idx += 1
                    continue
                if retry_status(resp.status, kind, last):
                    print("répartition : %s a répondu %d, serveur suivant" % (name, resp.status), flush=True)
                    self.note_failure(ikey, name, str(resp.status))
                    conn.close()
                    inflight_add(ikey, -1)
                    idx += 1
                    continue
            first, ttft0 = None, None
            if self.req_meta is not None and not last and self.command != "HEAD" and resp.status < 400:
                rsock = resp_sock(resp)   # http.client confie la socket à la réponse après getresponse() ; conn.sock vaut alors None
                try:   # on attend le premier octet avant de répondre au client : tant qu'il n'a rien reçu, on peut encore changer de serveur
                    if rsock is not None:
                        rsock.settimeout(FIRST_BYTE_WAIT)   # délai de bascule : ne pas geler la requête sur un serveur muet
                    first = resp.read1(65536)
                except (socket.timeout, TimeoutError):
                    print("répartition : %s n'a pas répondu en %d s, serveur suivant" % (name, FIRST_BYTE_WAIT), flush=True)
                    self.note_failure(ikey, name, "pas de premier octet en %d s" % FIRST_BYTE_WAIT)
                    try:
                        conn.close()
                    except OSError:
                        pass
                    inflight_add(ikey, -1)
                    idx += 1
                    continue
                except (OSError, http.client.HTTPException) as e:
                    first = b""
                    print("répartition : réponse de %s coupée (%s), serveur suivant" % (name, e), flush=True)
                if not first:
                    self.note_failure(ikey, name, "réponse vide ou coupée")
                    conn.close()
                    inflight_add(ikey, -1)
                    idx += 1
                    continue
                if rsock is not None:
                    rsock.settimeout(STREAM_IDLE)   # premier octet reçu : patience normale pour le reste du flux (générations longues)
                ttft0 = time.time() - self.t0
            if resp.status < 500:
                _health.ok(ikey)
            self._inflight_key = ikey
            self._perf_ctx = (ikey, (srv or {}).get("use_model") or norm(model))
            return self.stream_back(resp, conn, label, first, ttft0)
        if esc:
            done = self._escalate(method, path, body, allowed, esc, "aucun serveur disponible")
            if done is not None:
                return done
        if self.req_meta is not None:
            log_request(dict(self.req_meta, ts=round(self.t0, 3), instance="-", status=503, aborted=False, ms=round((time.time() - self.t0) * 1000), ttft_ms=None,
                             retried=list(self._retried)))
        return self.json_reply(503, {"error": "aucun serveur disponible pour le modèle « %s » (ce serveur et le parc)" % model})

    def note_failure(self, ikey, name, why):
        """Mémorise un échec : serveur écarté un moment après plusieurs échecs, et trace dans le journal de la requête."""
        _health.fail(ikey)
        self._retried.append("%s : %s" % (name, why))

    def _client_gone(self):
        """Le client a-t-il fermé la connexion ? Détection fiable seulement sur une socket en clair (MSG_PEEK impossible en TLS :
        on s'appuie alors sur l'échec d'écriture et le délai d'inactivité)."""
        csock = self.connection
        if csock is None or isinstance(csock, ssl.SSLSocket):
            return False
        try:
            r, _, _ = select.select([csock], [], [], 0)
            if r and not csock.recv(1, socket.MSG_PEEK):
                return True   # EOF en lecture : le client est parti
        except (BlockingIOError, InterruptedError):
            return False
        except OSError:
            return True
        return False

    def stream_back(self, resp, conn, label, first=None, ttft0=None):
        """Relais en flux de la réponse ; pour les requêtes vers les modèles, mesure et journalisation.
        first : premier morceau déjà lu par balanced() (pour pouvoir changer de serveur tant que le client n'a rien reçu)."""
        ttft, tail, aborted = ttft0, b"", False
        rsock = resp_sock(resp)
        store = getattr(self, "_cache_store", None)
        collect = bytearray() if store and resp.status == 200 else None
        rcfg = getattr(self, "_resp_excerpt", None) if self.req_meta is not None and resp.status == 200 and self.command != "HEAD" else None
        rhead = bytearray() if rcfg else None
        rcap = min(256 * 1024, max(8192, rcfg[0] * 16)) if rcfg else 0
        ctype = resp.getheader("Content-Type") or ""
        try:
            self.send_response(resp.status)
            for k, v in resp.getheaders():
                if k.lower() not in HOP and k.lower() != "content-length":
                    self.send_header(k, v)
            self.send_header("X-OllamaBuntu-Instance", label)
            if store:
                self.send_header("X-OllamaBuntu-Cache", "MISS")
            if getattr(self, "_clamped", None):
                self.send_header("X-OllamaBuntu-Clamped", ",".join(self._clamped))
            if getattr(self, "_rag_sources", None):
                self.send_header("X-OllamaBuntu-Sources", self._rag_sources)
            self.end_headers()
            if self.command != "HEAD":
                last = time.time()   # dernier octet reçu d'Ollama
                while True:
                    if first is not None:
                        chunk, first = first, None
                    else:
                        if rsock is not None:
                            rsock.settimeout(2.0)   # on reprend la main toutes les 2 s pour vérifier que le client est toujours là
                        try:
                            chunk = resp.read1(65536)
                        except (socket.timeout, TimeoutError):
                            if self._client_gone():   # client parti : fermer la connexion amont annule la génération Ollama
                                aborted = True
                                break
                            if time.time() - last > STREAM_IDLE:   # Ollama muet trop longtemps : on abandonne
                                aborted = True
                                if self.req_meta is not None:
                                    print("répartition : %s muet %d s en cours de réponse, abandon" % (label, STREAM_IDLE), flush=True)
                                break
                            continue
                        last = time.time()
                    if not chunk:
                        break
                    if ttft is None:
                        ttft = time.time() - self.t0
                    if self.req_meta is not None:
                        tail = (tail + chunk)[-65536:]   # fin de la réponse seulement : compteurs d'Ollama
                    if collect is not None:
                        collect += chunk
                        if len(collect) > store["limit"]:
                            collect = None   # trop volumineuse pour le cache
                    if rhead is not None and len(rhead) < rcap:
                        rhead += chunk   # début de la réponse seulement, pour en tirer un extrait
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            aborted = True   # client parti : la fermeture interrompt aussi la génération en amont
        except (socket.timeout, TimeoutError):
            aborted = True   # Ollama muet au-delà du délai d'inactivité : on abandonne (la fermeture annule la génération)
        finally:
            conn.close()
            self.release_inflight()
            if self.req_meta is not None:
                elapsed = time.time() - getattr(self, "t0", time.time())
                met = request_metrics(tail, elapsed, ttft)
                ctx = getattr(self, "_perf_ctx", None)
                if ctx and resp.status == 200 and not aborted:   # puissance mesurée de ce serveur pour ce modèle
                    _perf.update(ctx[0], ctx[1], ttft, elapsed, met.get("out_tok"))
                if collect is not None and not aborted:
                    self.cache_save(collect, ctype, elapsed, met)
                if rhead is not None and rhead:
                    rtext = response_text(bytes(rhead), limit=rcfg[0] * 4)
                    rex = privacy.excerpt_text(rtext, rcfg[2], rcfg[0], mask=rcfg[1]) if rtext else ""
                    if rex:
                        self.req_meta["response"] = rex
                log_request(dict(self.req_meta, ts=round(self.t0, 3), instance=label, status=resp.status, aborted=aborted,
                                 ms=round(elapsed * 1000), ttft_ms=round(ttft * 1000) if ttft is not None else None,
                                 **({"retried": list(self._retried)} if getattr(self, "_retried", None) else {}), **met))
                if getattr(self, "_kid", None):
                    _tokens.add(self._kid, (met.get("in_tok") or 0) + (met.get("out_tok") or 0))

    def merged_models(self, path, allowed, fl):
        """Liste unifiée : modèles de ce serveur et des serveurs du parc en ligne (filtrée selon la clé)."""
        tags = list(local_models()["tags"])
        seen = {norm(m.get("name") or m.get("model")) for m in tags}
        for m in engine_tags():
            if norm(m["name"]) not in seen:
                seen.add(norm(m["name"]))
                tags.append(m)
        for s in fl.get("servers", []):
            if not s.get("online"):
                continue
            for m in s.get("models", []):
                n = norm(m.get("name") or m.get("model"))
                if n not in seen:
                    seen.add(n)
                    tags.append(m)
        if allowed is not None:
            tags = [m for m in tags if norm(m.get("name") or m.get("model")) in allowed]
        if path == "/v1/models":
            return self.json_reply(200, {"object": "list", "data": [{"id": m.get("name"), "object": "model", "created": 0, "owned_by": "ollamabuntu"} for m in tags]})
        return self.json_reply(200, {"models": tags})

    @staticmethod
    def model_of(path, body):
        if path.startswith("/v1/models/"):
            return urllib.parse.unquote(path[len("/v1/models/"):])
        if not body:
            return None
        try:
            data = json.loads(body)
        except ValueError:
            return None
        if isinstance(data, dict):
            m = data.get("model") or data.get("name") or (data.get("source") if path == "/api/copy" else None)
            return str(m) if m else None
        return None

    def filtered_list(self, path, allowed):
        """/api/tags et /v1/models : modèles d'Ollama + modèles des moteurs llama.cpp, filtrés selon la clé (allowed None = tous)."""
        engines = engine_tags()
        try:
            c = http.client.HTTPConnection(*split(MAIN), timeout=30)
            c.request("GET", path)
            data = json.loads(c.getresponse().read() or b"{}")
            c.close()
        except (OSError, ValueError) as e:
            if not engines:
                return self.json_reply(502, {"error": "instance Ollama injoignable : %s" % e})
            data = {}
        ok = (lambda n: True) if allowed is None else (lambda n: norm(n) in allowed)
        if path == "/v1/models":
            rows = [m for m in data.get("data", []) if ok(m.get("id"))]
            seen = {norm(m.get("id")) for m in rows}
            rows += [{"id": m["name"], "object": "model", "created": 0, "owned_by": m["details"]["family"]} for m in engines if norm(m["name"]) not in seen and ok(m["name"])]
            data = dict(data, object="list", data=rows)
        else:
            rows = [m for m in data.get("models", []) if ok(m.get("name") or m.get("model"))]
            seen = {norm(m.get("name") or m.get("model")) for m in rows}
            rows += [m for m in engines if norm(m["name"]) not in seen and ok(m["name"])]
            data["models"] = rows
        self.json_reply(200, data)

    def merged_ps(self, allowed=None):
        """/api/ps : modèles chargés sur toutes les instances."""
        _, pools = routes()
        models = []
        for addr in [MAIN] + ["127.0.0.1:%d" % int(p["port"]) for p in pools]:
            try:
                c = http.client.HTTPConnection(*split(addr), timeout=5)
                c.request("GET", "/api/ps")
                r = c.getresponse()
                if r.status == 200:
                    models += [m for m in json.loads(r.read() or b"{}").get("models", [])
                               if allowed is None or norm(m.get("name") or m.get("model")) in allowed]
                c.close()
            except (OSError, ValueError):
                continue
        self.json_reply(200, {"models": models})

    def rag_prepare(self, method, path, body, r):
        """Base de documents par l'API. /rag/search : extraits les plus proches (JSON). /rag/ask : la demande est réécrite en conversation
        (/api/chat) avec les extraits comme consigne système, puis suit le chemin habituel (confidentialité, file d'attente, mesures, parc).
        Retourne (chemin, corps) pour poursuivre, ou None quand la réponse a déjà été envoyée."""
        if method != "POST":
            self.deny(405, "méthode non autorisée : utilisez POST")
            return None
        who = "local" if r is None else r[0]
        if r is not None and "inference" not in r[1]:
            self.deny(403, "droit « utilisation des modèles » non accordé à « %s »" % who)
            return None
        try:
            d = json.loads(body or b"{}")
            if not isinstance(d, dict):
                raise ValueError("objet JSON attendu")
        except ValueError:
            self.json_reply(400, {"error": "corps JSON invalide"})
            return None
        allowed = rag.collections_clean((self._key or {}).get("collections")) if r is not None else []
        try:
            colls = rag.collections_clean(d.get("collection") if d.get("collection") is not None else d.get("collections"))
            cfg = rag_conf()
            question = " ".join(str(d.get("question") or d.get("query") or rag.last_question(d.get("messages")) or "").split())[:2000]
            if not question:
                raise ValueError("question vide (champ « question » ou dernier message utilisateur)")
            try:
                k = max(1, min(int(d.get("k") or cfg["top_k"]), 12))
            except (TypeError, ValueError):
                k = cfg["top_k"]
        except ValueError as e:
            self.json_reply(400, {"error": str(e)})
            return None
        if allowed and colls and not set(colls) <= set(allowed):
            self.deny(403, "base de documents non autorisée pour « %s »" % who)
            return None
        try:
            q = rag.embed_query(MAIN, cfg["embed_model"], rag.prefixes(cfg["embed_model"])[1] + question, cpu=cfg["embed_cpu"], timeout=120)
        except ValueError as e:
            self.json_reply(503, {"error": str(e)})
            return None
        hits, stale = rag_store().search(q, colls, k, cfg["min_score"], cfg["embed_model"], allowed or None, question=question, hybrid=cfg["hybrid"], fast=cfg["fast"])
        cits = rag.citations(hits)
        if path == "/rag/search":
            self.json_reply(200, {"sources": cits, "passages": [{"n": i, "text": h["text"]} for i, h in enumerate(hits, 1)], "model": cfg["embed_model"], "stale_documents": stale})
            return None
        model = d.get("model")
        if not isinstance(model, str) or not model:
            self.json_reply(400, {"error": "champ « model » requis (modèle de conversation)"})
            return None
        history = [{"role": m["role"], "content": m["content"]} for m in (d.get("messages") or []) if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
        if not history or history[-1]["role"] != "user":
            history = history + [{"role": "user", "content": question}]
        req = {"model": model, "messages": [{"role": "system", "content": rag.build_system(hits)}] + history, "stream": d.get("stream") is True}
        for opt in ("options", "keep_alive", "think"):
            if opt in d:
                req[opt] = d[opt]
        self._rag_sources = rag.header_value(cits)
        self.path = "/api/chat"
        return "/api/chat", json.dumps(req, ensure_ascii=False).encode()

    def note_prefix(self, path, body):
        if path in rcache.RESPONSE_PATHS and body and len(body) < (2 << 20):
            h = rcache.prefix_hash(path, body)
            if h:
                try:
                    _prefixes.note(json.loads(body).get("model", ""), h)
                    _cache_state["dirty"].set()
                except (ValueError, AttributeError):
                    pass

    def cache_try(self, path, body):
        """Sert la demande depuis un cache si elle y est entière (retourne True : réponse déjà envoyée). Sinon prépare la mémorisation
        de la réponse qui va être relayée. Ne lève jamais d'exception : au pire la demande suit son chemin normal."""
        self._cache_store = None
        try:
            if self.headers.get(rcache.SKIP_HEADER, "").strip().lower() == "skip" or "no-cache" in (self.headers.get("Cache-Control") or "").lower():
                return False
            c = cache_conf()
            if c["responses"] and path in rcache.RESPONSE_PATHS:
                key, _why = rcache.response_key(path, body)
                if key:
                    hit = _resp_cache.get(key)
                    if hit:
                        ctype, raw, meta = hit
                        _cache_state["saved_ms"] += meta.get("ms") or 0
                        _cache_state["saved_tokens"] += meta.get("out_tok") or 0
                        _cache_state["dirty"].set()
                        self.cache_reply(raw, ctype, meta)
                        return True
                    self._cache_store = {"kind": "resp", "key": key, "path": path, "limit": c["max_entry_kb"] * 1024}
            elif c["embeddings"] and path in rcache.EMBED_PATHS:
                parsed = rcache.embed_inputs(path, body)
                if parsed:
                    model, texts, optkey = parsed
                    keys = [rcache.embed_key(model, t, optkey) for t in texts]
                    hit = _emb_cache.get_all(keys)
                    if hit:
                        _cache_state["dirty"].set()
                        raw = json.dumps(rcache.embed_response(path, model, [rcache.unpack(h) for h in hit]), ensure_ascii=False).encode()
                        self.cache_reply(raw, "application/json; charset=utf-8", {})
                        return True
                    self._cache_store = {"kind": "emb", "keys": keys, "path": path, "model": model, "limit": 8 << 20}
        except Exception as e:   # noqa: BLE001 - le cache ne doit jamais empêcher une réponse
            print("cache : %s" % e, flush=True)
            self._cache_store = None
        return False

    def cache_reply(self, raw, ctype, meta):
        aborted = False
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-OllamaBuntu-Cache", "HIT")
            self.send_header("X-OllamaBuntu-Instance", "cache")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            aborted = True
        if self.req_meta is not None:
            ms = round((time.time() - self.t0) * 1000)
            log_request(dict(self.req_meta, ts=round(self.t0, 3), instance="cache", status=200, aborted=aborted, ms=ms, ttft_ms=ms, cached=True,
                             in_tok=meta.get("in_tok"), out_tok=meta.get("out_tok")))

    def cache_save(self, collect, ctype, elapsed, met):
        st = getattr(self, "_cache_store", None)
        if not st or collect is None:
            return
        raw = bytes(collect)
        try:
            if st["kind"] == "resp":
                if rcache.complete(st["path"], raw, ctype or ""):
                    _resp_cache.put(st["key"], (ctype, raw, {"ms": round(elapsed * 1000), "out_tok": met.get("out_tok"), "in_tok": met.get("in_tok")}), len(raw))
            else:
                vs = rcache.embed_vectors(st["path"], raw)
                if vs and len(vs) == len(st["keys"]):
                    for k, v in zip(st["keys"], vs):
                        _emb_cache.put(k, rcache.pack(v), len(v) * 4)
            _cache_state["dirty"].set()
        except Exception as e:   # noqa: BLE001
            print("cache : %s" % e, flush=True)

    def category(self, method, path):
        if path in INFERENCE:
            return "inference"
        if path == "/api/show" or (method in ("GET", "HEAD") and (path in READ_GET or path.startswith("/v1/models/"))):
            return "read"
        return "manage"   # gestion du magasin et tout point d'API inconnu

    def rights(self):
        """None = accès local sans restriction ; sinon (nom, droits, modèles autorisés, id de clé)."""
        try:
            peer = ipaddress.ip_address(self.client_address[0].split("%")[0])
        except ValueError:
            peer = None
        if peer is not None and (peer.is_loopback or (peer.version == 6 and peer.ipv4_mapped and peer.ipv4_mapped.is_loopback)):
            return None
        pub, keys = publication()
        if not self.server.public or not pub.get("enabled"):
            raise PermissionError(403, "accès réseau désactivé")
        if pub["_nets"]:
            p4 = peer.ipv4_mapped if peer is not None and peer.version == 6 and peer.ipv4_mapped else peer
            if p4 is None or not any(p4 in n for n in pub["_nets"] if n.version == p4.version):
                raise PermissionError(403, "adresse %s non autorisée" % self.client_address[0])
        if not pub.get("auth", True):
            a = pub.get("anonymous") or {}
            return ("anonyme", set(a.get("perms") or []), {norm(m) for m in a.get("models") or []}, None, set(a.get("deny") or []))
        auth = self.headers.get("Authorization") or ""
        token = auth[7:].strip() if auth[:7].lower() == "bearer " else (self.headers.get("X-API-Key") or "").strip()
        if not token:
            raise PermissionError(401, "clé d'API requise (en-tête Authorization: Bearer <clé>)")
        digest = hashlib.sha256(token.encode()).hexdigest()
        key = next((k for h, k in keys.items() if hmac.compare_digest(h, digest)), None)
        if not key:
            raise PermissionError(401, "clé d'API invalide ou révoquée")
        if key_expired(key):
            raise PermissionError(401, "clé d'API expirée (le %s)" % key.get("expires"))
        self._key = key
        return (key.get("name", "?"), set(key.get("perms") or []), {norm(m) for m in key.get("models") or []}, key.get("id"), set(key.get("deny") or []))

    def note_usage(self, kid):
        if kid:
            with _lock:
                u = _usage.setdefault(kid, {"count": 0})
                u["count"] += 1
                u["last"] = int(time.time())   # horodatage (secondes), comme le reste de la console
            _usage_dirty.set()

    def deny(self, code, message):
        raw = json.dumps({"error": message}, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if code == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="OllamaBuntu"')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)
        print("accès refusé %s %s %s : %s" % (self.client_address[0], self.command, self.path[:80], message), flush=True)

    def relay(self):
        self._key, self._slot, self._kid, self._slot_prio = None, None, None, None
        try:
            self._relay()
        finally:
            if self._slot:
                _limiter.release(self._slot, self._slot_prio)
                self._slot = None

    def _relay(self):
        self.t0, self.req_meta, self._inflight_key, self._retried, self._cache_store = time.time(), None, None, [], None
        self._perf_ctx = None
        method = self.command
        path = urllib.parse.urlsplit(self.path).path
        try:
            body = self.read_body() if method in ("POST", "PUT", "PATCH", "DELETE") else None
        except ValueError as e:
            return self.json_reply(413, {"error": str(e)})
        # Politique d'usage de l'IA : s'applique à tous les clients, accès local compris
        if not policy().get("cloud", False):
            if path.startswith(CLOUD_PATHS):
                return self.deny(403, "fonctions cloud d'Ollama désactivées (politique d'usage de l'IA de l'appliance)")
            model = self.model_of(path, body)
            if model and is_cloud_model(model):
                return self.deny(403, "modèle cloud « %s » interdit : il s'exécute chez Ollama, hors de ce serveur (politique d'usage de l'IA)" % model)
        try:
            r = self.rights()
        except PermissionError as e:
            return self.deny(*e.args)
        self._rag_sources = None
        if path in RAG_PATHS:   # base de documents : /rag/search répond ici ; /rag/ask devient une conversation ordinaire enrichie
            res = self.rag_prepare(method, path, body, r)
            if res is None:
                return
            path, body = res
        allowed = None
        if path in INFERENCE:   # requêtes mesurées : utilisation des modèles
            self.req_meta = {"client": "local" if r is None else r[0], "ip": self.client_address[0], "path": path,
                             "model": self.model_of(path, body) if body else None}
            if self.req_meta.get("model"):
                _pop.hit(norm(self.req_meta["model"]))
            via = origin_label(self.headers.get("X-OB-Via"))
            if via and self.client_address[0] in ("127.0.0.1", "::1"):   # relayée par la console de ce serveur pour un autre serveur du parc (seule la console locale peut l'annoncer)
                origin = origin_label(self.headers.get("X-OB-Origin"))
                self.req_meta["client"] = ("%s via %s" % (origin, via)) if origin and origin != "local" else "via " + via
                self.req_meta["via"] = via
            self._resp_excerpt = None   # réinitialisé à chaque requête (connexion persistante)
            conf = reqlog_conf()
            if conf["response_excerpt"]:   # capture aussi un extrait de la réponse du modèle (débogage)
                self._resp_excerpt = (conf["chars"], conf["mask"], privacy.active_cats(privacy_conf()))
            if conf["prompt_excerpt"] and body:   # désactivé par défaut : réglage de la console (Activité > Requêtes)
                excerpt = prompt_excerpt(path, body, conf["chars"], privacy.active_cats(privacy_conf()), mask=conf["mask"])
                if excerpt:
                    self.req_meta["prompt"] = excerpt
        followed = False
        if path in FOLLOW_PATHS and body and follow_loaded_enabled():   # « suivre le modèle chargé » : avant les droits de la clé, qui portent sur le modèle servi
            body, f_asked, f_served = follow_loaded_ex(body, (r[2] or None) if r is not None else None)
            if f_served:
                followed = True
                if self.req_meta is not None:
                    self.req_meta["model"], self.req_meta["redirected_from"] = f_served, f_asked
        if r is not None:
            who, perms, models, kid, deny = r
            if "audio" in deny and path.startswith("/v1/audio"):
                return self.deny(403, "audio (synthèse, transcription) non autorisé pour « %s »" % who)
            if "vision" in deny and body and uses_vision(body):
                return self.deny(403, "images et vidéos en entrée non autorisées pour « %s »" % who)
            if "tools" in deny and body and uses_tools(body):
                return self.deny(403, "outils (appels de fonctions) non autorisés pour « %s »" % who)
            cat = self.category(method, path)
            if cat not in perms:
                return self.deny(403, "droit « %s » non accordé à « %s »" % ({"inference": "utilisation des modèles", "read": "consultation", "manage": "gestion des modèles"}[cat], who))
            if models:
                allowed = models
                model = self.model_of(path, body)
                if model is not None and norm(model) not in models:
                    return self.deny(403, "modèle « %s » non autorisé pour « %s »" % (model, who))
            self.note_usage(kid)
            key = self._key or {}
            if path in INFERENCE and kid:
                why = _tokens.exceeded(kid, key.get("quota_day"), key.get("quota_month"))
                if why:
                    return self.deny(429, "%s pour « %s »" % (why, who))
        esc = None
        if path in INFERENCE and body and not followed:   # redirection de modèle (réglage de la console) : après les droits de la clé, qui portent sur le modèle demandé
            body, asked, served, fallback = apply_redirect_ex(body)
            if served and self.req_meta is not None:
                self.req_meta["model"], self.req_meta["redirected_from"] = served, asked
            esc = asked if (served and fallback) else None   # cascade : en cas d'échec du modèle servi, la demande repart avec le modèle demandé
        if path in INFERENCE and body:   # confidentialité : détection, anonymisation, termes interdits (globaux + ceux de la clé)
            pc = privacy_conf()
            kwords = list((self._key or {}).get("words") or []) if r is not None else []
            words = list(pc.get("words") or []) + kwords
            if pc.get("detect", True) or pc.get("anonymize") or words:
                body, pres = privacy.process(body, pc, words)
                if self.req_meta is not None:
                    if pres.cats:
                        self.req_meta["pii"] = sorted(pres.cats)
                    if pres.changed:
                        self.req_meta["masked"] = True
                if pres.hits and pc.get("words_action", "block") == "block":
                    who = "local" if r is None else r[0]
                    if self.req_meta is not None:
                        log_request(dict(self.req_meta, ts=round(self.t0, 3), instance="-", status=403, aborted=False, ms=round((time.time() - self.t0) * 1000),
                                         ttft_ms=None, blocked=True, retried=[]))
                    return self.deny(403, "demande refusée pour « %s » : elle contient un terme interdit par la politique de confidentialité (« %s »)" % (who, pres.hits[0]))
        if path in INFERENCE and body:   # début d'invite (empreinte seulement) puis caches : une réponse en cache ne prend pas de place dans la file
            self.note_prefix(path, body)
            if method == "POST" and self.cache_try(path, body):
                return
        if path in INFERENCE:   # file d'attente : priorité de la clé, plafond de la clé, plafond global (mémoire de la carte graphique)
            if r is not None:
                gk, gwho, gkey = r[3] or "anonyme", r[0], self._key or {}
            else:
                gk, gwho, gkey = "local", "local", {}
            qc = queue_conf()
            ok, why = _limiter.acquire_ex(gk, gkey.get("max_concurrent"), QUEUE_WAIT, prio=gkey.get("priority"), total=qc["max_active"],
                                          info={"who": gwho, "model": (self.req_meta or {}).get("model")}, max_queue=qc["max_queue"], reserve=qc["reserved"])
            if not ok:
                if why == "full":
                    return self.deny(429, "file d'attente pleine (%d requêtes déjà en attente) : réessayez dans un instant" % qc["max_queue"])
                return self.deny(429, "trop de requêtes en cours pour « %s » : attente de %d s dépassée" % (gwho, QUEUE_WAIT))
            if limits.Limiter.gated(gk, gkey.get("max_concurrent"), qc["max_active"]):
                self._slot = gk
                self._slot_prio = limits.priority_of(gkey.get("priority"))
        self._kid = kid if r is not None else None
        body = with_context(path, body)
        if path in agentguard.PATHS and body:   # garde-fou des agents : échantillonnage par défaut, note anti-boucle (désactivés par défaut)
            body, ginfo = agentguard.process(path, body, guard_conf())
            if ginfo and self.req_meta is not None:
                self.req_meta["guard"] = sorted(ginfo)
        self._clamped = []
        if r is not None and self._key and (self._key.get("max_ctx") or self._key.get("max_output")) and path in INFERENCE:
            body, self._clamped = limits.apply_caps(path, body, self._key.get("max_ctx"), self._key.get("max_output"))
        return self._forward(method, path, body, allowed, esc)

    def _escalate(self, method, path, body, allowed, asked, why):
        """Repli d'une règle de cascade : la demande, déjà préparée (confidentialité, contexte), repart une seule fois avec le modèle demandé à l'origine."""
        try:
            d = json.loads(body)
            served = str(d.get("model"))
            d["model"] = asked
            nb = json.dumps(d, ensure_ascii=False).encode()
        except (ValueError, TypeError, AttributeError):
            return None
        print("cascade : « %s » en échec (%s), reprise avec « %s »" % (served, why, asked), flush=True)
        if self.req_meta is not None:   # la réponse vient du modèle demandé : la trace dit seulement que le modèle choisi par la règle a échoué
            self.req_meta.pop("redirected_from", None)
            self.req_meta["model"], self.req_meta["escalated_from"], self.req_meta["escalated"] = asked, served, why
        self._cache_store = None   # une réponse du modèle demandé ne se range pas sous la clé de la demande redirigée
        return self._forward(method, path, nb, allowed, None)

    def _forward(self, method, path, body, allowed, esc=None):
        """Envoi au serveur (ou au parc). esc : modèle d'origine d'une règle de cascade avec repli ; un échec du modèle servi relance la demande avec lui."""
        fl = fleet()
        if fl.get("servers") and method == "GET" and path in ("/api/tags", "/v1/models"):
            return self.merged_models(path, allowed, fl)
        if method == "GET" and path == "/api/ps":
            return self.merged_ps(allowed)
        if method == "GET" and path in ("/api/tags", "/v1/models") and (allowed is not None or engine_tags()):
            return self.filtered_list(path, allowed)
        if fl.get("servers") and body and not path.startswith(MANAGEMENT) and self.category(method, path) in ("inference", "read"):
            model = self.model_of(path, body)
            if model:
                key = getattr(self, "_key", None) or {}
                skey = limits.session_key(self.headers, body, getattr(self, "_kid", None), norm(model))
                tk = _waiters.ticket(key.get("priority"), norm(model))
                waited = time.time()
                try:
                    while True:   # file centrale : si tous les serveurs à places limitées sont pleins, la requête attend ici, pas dans la file d'Ollama
                        cands = self.candidates(norm(model), fleet(), getattr(self, "_kid", None), skey,
                                                flex=not uses_vision(body),   # un modèle choisi automatiquement n'est pas sûr de lire les images
                                                mode=key_substitution(key), ticket=tk, need=context_need(path, body))
                        if cands is not balancing.WAIT:
                            break
                        if time.time() - waited >= QUEUE_WAIT:
                            if self.req_meta is not None:
                                log_request(dict(self.req_meta, ts=round(self.t0, 3), instance="-", status=429, aborted=False, ms=round((time.time() - self.t0) * 1000),
                                                 ttft_ms=None, retried=[], queued_s=round(time.time() - waited, 1)))
                            return self.json_reply(429, {"error": "tous les serveurs du parc sont occupés pour « %s » depuis %d s : réessayez" % (model, QUEUE_WAIT)}, {"Retry-After": "30"})
                        with _slot_cv:
                            _slot_cv.wait(1.0)
                finally:
                    with _inflight_lock:
                        _waiters.drop(tk)
                if time.time() - waited >= 0.05 and self.req_meta is not None:
                    self.req_meta["queued_s"] = round(time.time() - waited, 1)
                if not cands and fl.get("rules"):
                    if esc:
                        done = self._escalate(method, path, body, allowed, esc, "aucun serveur autorisé")
                        if done is not None:
                            return done
                    return self.json_reply(503, {"error": "aucun serveur autorisé par les règles de routage pour « %s »" % model})
                if not cands and esc:   # le modèle servi n'est nulle part (pas installé, pas autorisé) : on reprend avec le modèle demandé
                    done = self._escalate(method, path, body, allowed, esc, "modèle indisponible")
                    if done is not None:
                        return done
                if not cands:   # seul un serveur endormi possède ce modèle : on le signale à la console (qui le réveille) et le client réessaiera
                    sl = sleeping_for(norm(model), fl)
                    if sl is not None:
                        _wake[norm(model)] = time.time()
                        _limiter.dirty.set()
                        if self.req_meta is not None:
                            log_request(dict(self.req_meta, ts=round(self.t0, 3), instance="-", status=503, aborted=False, ms=round((time.time() - self.t0) * 1000),
                                             ttft_ms=None, retried=[], waking=sl.get("name")))
                        return self.json_reply(503, {"error": "le serveur « %s » est en veille : réveil demandé pour le modèle « %s », réessayez dans une minute" % (sl.get("name"), model)},
                                               {"Retry-After": "60"})
                if any(c[0] == "remote" or c[3] for c in cands):
                    return self.balanced(method, path, body, cands, model, esc, allowed)
        target = self.target_for(method, path, body)
        if self.req_meta is not None:   # requête en cours sur ce serveur, comptée dès l'envoi
            inflight_add("local", 1)
            self._inflight_key = "local"
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() not in ("content-length", "authorization", "x-api-key")}
        if body is not None:
            headers["Content-Length"] = str(len(body))
        try:
            if method == "POST":
                yield_card_to_ollama(target, self.path.split("?")[0])
            conn = http.client.HTTPConnection(*split(target), timeout=STREAM_IDLE)
            conn.request(method, self.path, body=body, headers=headers)
            stop = clientwatch.watch(self.connection, conn) if method == "POST" else (lambda: None)   # client parti : la génération en cours est interrompue
            try:
                resp = conn.getresponse()
            finally:
                stop()
        except (OSError, http.client.HTTPException) as e:
            self.release_inflight()
            if esc:
                done = self._escalate(method, path, body, allowed, esc, "injoignable")
                if done is not None:
                    return done
            return self.json_reply(502, {"error": "instance Ollama %s injoignable : %s" % (target, e)})
        if esc and (resp.status == 404 or resp.status >= 500):
            try:
                resp.read()
            except (OSError, http.client.HTTPException):
                pass
            conn.close()
            self.release_inflight()
            done = self._escalate(method, path, body, allowed, esc, "erreur %d" % resp.status)
            if done is not None:
                return done
            return self.json_reply(502, {"error": "le modèle servi a répondu %d" % resp.status})
        if self.req_meta is not None and self.req_meta.get("model"):
            self._perf_ctx = ("local", norm(self.req_meta["model"]))
        return self.stream_back(resp, conn, target)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = relay


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    public = False

    def handle_error(self, request, client_address):
        e = sys.exc_info()[1]
        if isinstance(e, (ssl.SSLError, ConnectionError, socket.timeout, TimeoutError)):
            # HTTP en clair sur le port HTTPS, TLS trop ancien, client parti : une ligne suffit
            print("connexion rejetée %s : %s" % (client_address[0], getattr(e, "reason", None) or type(e).__name__), flush=True)
            return
        super().handle_error(request, client_address)


def split_listen(addr):
    host, _, port = addr.replace("http://", "").rpartition(":")
    return (host or "127.0.0.1").strip("[]"), int(port)


def make_server(host, port, public, tls):
    Server.address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
    httpd = Server((host, port), Router)
    httpd.public = public
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(os.path.join(TLS_DIR, "cert.pem"), os.path.join(TLS_DIR, "key.pem"))
        # poignée de main dans le fil de la requête : un client lent ne bloque pas les autres
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
    return httpd


def usage_writer():
    while True:
        _usage_dirty.wait()
        time.sleep(10)
        _usage_dirty.clear()
        with _lock:
            snap = json.dumps(_usage)
        try:
            os.makedirs(os.path.dirname(USAGE_FILE), exist_ok=True)
            tmp = USAGE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(snap)
            os.replace(tmp, USAGE_FILE)
        except OSError:
            pass


def limits_writer():
    """État de la file d'attente (rapide) et jetons consommés (persistés) pour la console."""
    last = 0.0
    while True:
        _limiter.dirty.wait(timeout=5)
        _limiter.dirty.clear()
        if _tokens.dirty.is_set() or time.time() - last > 5:
            _tokens.dirty.clear()
        limits.write_json(LIMITS_FILE, {"t": int(time.time()), "queue": _limiter.snapshot(), "tokens": _tokens.snapshot(), "waiting": _limiter.waiting_list(),
                                        "active": _limiter.total_running(), "peak": _limiter.peak_waiting(), "waits": _limiter.wait_stats(), "wake": dict(_wake)})
        last = time.time()
        time.sleep(2)


PREWARM_EVERY = float(os.environ.get("OB_ROUTER_PREWARM_EVERY", "60"))
PREWARM_KEEP = os.environ.get("OB_ROUTER_PREWARM_KEEP", "10m")   # durée de conservation en mémoire d'un modèle chargé à l'avance
_prewarmed = {}   # (serveur, modèle) -> heure du dernier préchargement


def prewarm_send(kind, srv, model, table=None):
    """Charge `model` en mémoire sur un serveur (requête /api/generate sans prompt). Retourne True si le serveur a accepté."""
    body = json.dumps({"model": model, "prompt": "", "stream": False, "keep_alive": PREWARM_KEEP}).encode()
    try:
        if kind == "local":
            conn = http.client.HTTPConnection(*split((table or routes()[0]).get(model, MAIN)), timeout=600)
            conn.request("POST", "/api/generate", body=body, headers={"Content-Type": "application/json", "Content-Length": str(len(body))})
        else:
            u = urllib.parse.urlsplit(srv["url"])
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            conn = http.client.HTTPSConnection(u.hostname, u.port or 443, context=ctx, timeout=600)
            conn.connect()
            h = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest().upper()
            if ":".join(h[i:i + 2] for i in range(0, 64, 2)) != srv["fingerprint"]:
                conn.close()
                return False
            conn.request("POST", "/api/fleet/ollama/api/generate", body=body,
                         headers={"Content-Type": "application/json", "Content-Length": str(len(body)), "Authorization": "Bearer " + srv["token"],
                                  "X-OB": "1", "X-OB-From": origin_label(socket.gethostname()), "X-OB-Client": "préchargement"})
        r = conn.getresponse()
        r.read()
        conn.close()
        return r.status == 200
    except (OSError, ssl.SSLError, http.client.HTTPException):
        return False


def prewarm_plan(expected, fl, inflight, now, done):
    """Quels modèles charger où : les modèles attendus (du plus demandé au moins demandé) vont, un par serveur, sur les serveurs
    du parc qui n'ont rien en mémoire et ne servent personne. Un même couple (serveur, modèle) n'est rejoué qu'après 10 minutes.
    Retourne [("local" | "remote", serveur ou None, modèle)]."""
    if not expected:
        return []
    cands = []
    loc = fl.get("local") or {}
    if not loc.get("loaded") and not inflight.get("local", 0):
        cands.append(("local", None, "local", {norm(m.get("name") or m.get("model")) for m in local_models()["tags"]}))
    for sv in fl.get("servers", []):
        if sv.get("online") and sv.get("token") and not sv.get("loaded") and not inflight.get(sv["id"], 0):
            cands.append(("remote", sv, sv["id"], {norm(m.get("name") or m.get("model")) for m in sv.get("models", [])}))
    plan, used = [], set()
    for kind, sv, sid, have in cands:
        for m in expected:
            if m in have and m not in used and now - done.get((sid, m), 0) >= 600:
                plan.append((kind, sv, m))
                used.add(m)
                done[(sid, m)] = now
                break
    return plan


def prewarm_loop():
    while True:
        time.sleep(PREWARM_EVERY)
        try:
            _pop.save()
            if not balance_conf()["prewarm"]:
                continue
            with _inflight_lock:
                inflight = dict(_inflight)
            for kind, sv, model in prewarm_plan(_pop.expected(), fleet(), inflight, time.time(), _prewarmed):
                print("préchargement : %s sur %s" % (model, "ce serveur" if kind == "local" else sv["name"]), flush=True)
                threading.Thread(target=prewarm_send, args=(kind, sv, model), daemon=True).start()
        except Exception as e:   # un incident de préchargement ne doit jamais gêner le routeur
            print("préchargement : %s" % e, flush=True)


def main():
    try:
        with open(USAGE_FILE, encoding="utf-8") as f:
            _usage.update(json.load(f))
    except (OSError, ValueError):
        pass
    try:
        with open(LIMITS_FILE, encoding="utf-8") as f:
            _tokens.load(json.load(f).get("tokens"))
    except (OSError, ValueError):
        pass
    pub, _ = publication()
    lhost, lport = split_listen(LOCAL)
    servers = []
    if pub.get("enabled"):
        port, tls = int(pub.get("port") or 11443), bool(pub.get("tls", True))
        if port == lport and not tls:   # même port : un seul écouteur, le local reste reconnu par son adresse
            servers.append(make_server("0.0.0.0", port, True, False))
        else:
            servers.append(make_server(lhost, lport, False, False))
            servers.append(make_server("0.0.0.0", port, True, tls))
    else:
        servers.append(make_server(lhost, lport, False, False))
    for srv in servers:
        h, p = srv.server_address[:2]
        print("OllamaBuntu : routeur Ollama sur %s:%d (%s%s)" % (h, p, "réseau" if srv.public else "local",
              ", TLS" if isinstance(srv.socket, ssl.SSLSocket) else ""), flush=True)
    threading.Thread(target=usage_writer, daemon=True).start()
    threading.Thread(target=limits_writer, daemon=True).start()
    threading.Thread(target=cache_writer, daemon=True).start()
    threading.Thread(target=prewarm_loop, daemon=True).start()
    for srv in servers[1:]:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    servers[0].serve_forever()


if __name__ == "__main__":
    sys.exit(main())
