"""Plugins d'Open WebUI (outils, filtres, pipes, actions) gérés depuis la console.

Un plugin est un fichier Python que l'on colle d'habitude dans « Espace de travail > Outils ». Ici, la console le télécharge depuis GitHub,
le décrit à l'administrateur (type, dépendances, appels sensibles repérés, empreinte), puis l'installe par l'API d'Open WebUI.

Attention : un plugin est du code qui s'exécute DANS le conteneur Open WebUI, avec accès à ses données. La console ne l'installe donc
qu'après une prévisualisation, depuis GitHub uniquement, et l'installation porte sur l'empreinte SHA-256 vue à la prévisualisation.

Le jeton d'API est fabriqué à la demande dans le conteneur (dix minutes, jamais enregistré) : aucun mot de passe n'est nécessaire.
"""
import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.request

MAX_SIZE = 2_000_000
MAX_CANDIDATES = 8
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
REF_RE = re.compile(r"^[A-Za-z0-9_./-]{1,100}$")
ID_RE = re.compile(r"^[a-z_][a-z0-9_]{0,63}$")
SECRET_RE = re.compile(r"key|token|secret|password|passwd", re.I)
KINDS = {"tool": "tools", "function": "functions"}

# Quelques plugins proposés en un clic (la source reste à confirmer à la prévisualisation).
CATALOG = [
    {"title": "Générer des présentations PowerPoint", "source": "https://github.com/ianustec/openwebui-generate-slides", "kind": "tool",
     "description": "Outil : le modèle compose un fichier .pptx natif (python-pptx). Licence MIT, aucun service externe obligatoire."},
]

# Appels qui méritent l'œil de l'administrateur avant d'installer (liste d'information, pas une garantie).
SENSITIVE = [
    ("subprocess", r"\bsubprocess\b"), ("os.system", r"\bos\.(system|popen|exec\w*)\b"), ("eval/exec", r"\b(eval|exec)\s*\("),
    ("__import__", r"__import__\s*\("), ("socket", r"\bsocket\b"), ("suppression de fichiers", r"\b(shutil\.rmtree|os\.remove|os\.unlink)\b"),
    ("accès réseau", r"\b(requests|httpx|aiohttp|urllib)\b"),
]


# ------------------------------------------------------------------ source
def parse_source(source):
    """Adresse GitHub -> (propriétaire, dépôt, branche ou None, chemin ou None). ValueError si ce n'est pas GitHub."""
    s = str(source or "").strip()
    m = (re.match(r"^https://github\.com/([^/\s]+)/([^/\s#?]+?)(?:\.git)?/?$", s)
         or re.match(r"^https://github\.com/([^/\s]+)/([^/\s#?]+)/(?:blob|tree)/([^/\s#?]+)/?(.*)$", s)
         or re.match(r"^https://raw\.githubusercontent\.com/([^/\s]+)/([^/\s#?]+)/([^/\s#?]+)/(.+)$", s))
    if not m:
        raise ValueError("source : une adresse GitHub est attendue (https://github.com/propriétaire/dépôt, ou un fichier de ce dépôt)")
    g = list(m.groups()) + [None, None]
    owner, repo, ref, path = g[0], g[1], g[2], (g[3] or None)
    if not NAME_RE.match(owner) or not NAME_RE.match(repo) or (ref and not REF_RE.match(ref)):
        raise ValueError("source : adresse GitHub invalide")
    if path:
        path = path.strip("/")
        if ".." in path.split("/") or not re.match(r"^[A-Za-z0-9_./ -]{1,200}$", path):
            raise ValueError("source : chemin de fichier invalide")
    return owner, repo, ref, path


def default_fetch(url, timeout=20):
    """Télécharge une ressource GitHub (texte, 2 Mo au plus). RuntimeError si le serveur n'a pas d'accès Internet."""
    if not re.match(r"^https://(github\.com|api\.github\.com|raw\.githubusercontent\.com)/", url):
        raise ValueError("adresse non autorisée")
    req = urllib.request.Request(url, headers={"User-Agent": "OllamaBuntu", "Accept": "application/vnd.github+json, text/plain, */*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(MAX_SIZE + 1)
    except urllib.error.HTTPError as e:
        raise RuntimeError("GitHub a répondu %d pour %s" % (e.code, url))
    except OSError as e:
        raise RuntimeError("GitHub est injoignable depuis le serveur (%s)" % getattr(e, "reason", e))
    if len(raw) > MAX_SIZE:
        raise ValueError("fichier trop gros (%d Mo au plus)" % (MAX_SIZE // 1_000_000))
    return raw.decode("utf-8", "replace")


def analyze(content, filename=""):
    """Décrit un fichier de plugin ; None si ce n'en est pas un."""
    kind = None
    for cls, k in (("Tools", "tool"), ("Pipe", "pipe"), ("Filter", "filter"), ("Action", "action")):
        if re.search(r"^class %s\b" % cls, content, re.M):
            kind = k
            break
    if not kind:
        return None
    meta = {}
    m = re.match(r"""\s*(?:\"\"\"|''')(.*?)(?:\"\"\"|''')""", content, re.S)
    for line in (m.group(1) if m else "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip().lower()
            if re.fullmatch(r"[a-z_]{2,40}", k) and k not in meta:
                meta[k] = v.strip()
    base = re.sub(r"\.py$", "", (filename or "").rsplit("/", 1)[-1])
    ident = re.sub(r"[^a-z0-9_]+", "_", (meta.get("title") or base or "plugin").lower()).strip("_")
    if not ident or not re.match(r"[a-z_]", ident):
        ident = "p_" + ident
    ident = ident[:64].rstrip("_") or "plugin"
    sens = [name for name, rx in SENSITIVE if re.search(rx, content)]
    return {"file": filename, "kind": kind, "family": "tool" if kind == "tool" else "function", "id": ident,
            "title": meta.get("title") or base or ident, "description": meta.get("description", ""), "version": meta.get("version", ""),
            "author": meta.get("author", ""), "license": meta.get("license", ""), "requirements": [r.strip() for r in meta.get("requirements", "").split(",") if r.strip()],
            "size": len(content.encode("utf-8")), "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(), "sensitive": sens}


def resolve(source, fetch=default_fetch):
    """Prévisualisation : liste des plugins trouvés à l'adresse (un fichier, ou les fichiers .py de la racine d'un dépôt)."""
    owner, repo, ref, path = parse_source(source)
    found = []
    if path:
        content = fetch("https://raw.githubusercontent.com/%s/%s/%s/%s" % (owner, repo, ref or "HEAD", path))
        a = analyze(content, path)
        if a:
            found.append(a)
    else:
        url = "https://api.github.com/repos/%s/%s/contents" % (owner, repo) + ("?ref=" + ref if ref else "")
        try:
            listing = json.loads(fetch(url))
        except ValueError:
            raise RuntimeError("réponse inattendue de GitHub")
        if not isinstance(listing, list):
            raise LookupError("dépôt introuvable")
        files = [x for x in listing if isinstance(x, dict) and x.get("type") == "file" and str(x.get("name", "")).endswith(".py")
                 and re.match(r"^https://raw\.githubusercontent\.com/", str(x.get("download_url", "")))]
        for x in files[:MAX_CANDIDATES]:
            a = analyze(fetch(x["download_url"]), x["name"])
            if a:
                found.append(a)
    if not found:
        raise LookupError("aucun plugin Open WebUI trouvé à cette adresse (un fichier Python avec une classe Tools, Pipe, Filter ou Action est attendu)")
    return found


def fetch_content(source, file, sha256, fetch=default_fetch):
    """Retélécharge le fichier choisi et vérifie qu'il est identique à celui qui a été prévisualisé."""
    owner, repo, ref, path = parse_source(source)
    path = path or str(file or "")
    if not re.match(r"^[A-Za-z0-9_./ -]{1,200}$", path) or ".." in path.split("/") or not path.endswith(".py"):
        raise ValueError("fichier invalide")
    content = fetch("https://raw.githubusercontent.com/%s/%s/%s/%s" % (owner, repo, ref or "HEAD", path))
    if hashlib.sha256(content.encode("utf-8")).hexdigest() != str(sha256 or ""):
        raise ValueError("le fichier a changé depuis la prévisualisation : prévisualisez à nouveau avant d'installer")
    return content


# ------------------------------------------------------------------ Open WebUI
MINT_SCRIPT = r"""
import os, sys, sqlite3, datetime
# Open WebUI génère sa clé de signature au démarrage (start.sh) et ne l'exporte que pour son processus principal :
# un « docker exec » ne la voit pas et signerait avec la clé par défaut (jeton refusé : « Invalid token »).
# Source de référence : l'environnement du processus principal ; à défaut le fichier de clé.
src = "env"
if not (os.environ.get("WEBUI_SECRET_KEY") or os.environ.get("WEBUI_JWT_SECRET_KEY")):
    src = "defaut"
    try:
        for kv in open("/proc/1/environ", "rb").read().split(b"\0"):
            k, _, v = kv.decode("utf-8", "replace").partition("=")
            if k in ("WEBUI_SECRET_KEY", "WEBUI_JWT_SECRET_KEY") and v:
                os.environ[k] = v
                src = "processus"
                break
    except OSError:
        pass
    if src == "defaut":
        for kf in (".webui_secret_key", "/app/backend/.webui_secret_key"):
            try:
                key = open(kf).read().strip()
            except OSError:
                continue
            if key:
                os.environ["WEBUI_SECRET_KEY"] = key
                src = "fichier"
                break
con = sqlite3.connect(sys.argv[1], timeout=20)
row = con.execute("SELECT id FROM user WHERE role = 'admin' ORDER BY created_at LIMIT 1").fetchone()
if not row:
    print("ERR absent"); sys.exit(0)
from open_webui.utils.auth import create_token
payload = {"id": row[0]}
# Versions récentes : le jeton doit porter le tampon de session du compte (is_valid_token) ; absent des versions plus anciennes.
try:
    import asyncio
    from open_webui.utils.mfa import get_auth
    stamp = asyncio.run(get_auth(row[0])).session_stamp
    if stamp is not None:
        payload["session_stamp"] = stamp
except Exception:
    pass
print("SRC " + src)
print("TOKEN " + create_token(payload, datetime.timedelta(minutes=10)))
"""

KEY_SOURCE = {"src": ""}


def mint_token(run=subprocess.run):
    try:
        r = run(["docker", "exec", "-w", "/app/backend", "open-webui", "python3", "-c", MINT_SCRIPT, "/app/backend/data/webui.db"],
                capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError("Open WebUI injoignable : %s" % e)
    out = (r.stdout or "").strip().splitlines()
    last = out[-1] if out else ""
    for line in out:
        if line.startswith("SRC "):
            KEY_SOURCE["src"] = line[4:].strip()
    if r.returncode != 0 or not last:
        raise RuntimeError("Open WebUI ne répond pas (conteneur arrêté ?)")
    if last.startswith("ERR"):
        raise LookupError("aucun compte administrateur dans Open WebUI : déployez-le d'abord")
    if not last.startswith("TOKEN "):
        raise RuntimeError("réponse inattendue d'Open WebUI")
    return last[6:]


class Client:
    def __init__(self, base, token_fn=mint_token, timeout=60):
        self.base, self.token_fn, self.timeout, self._token = base.rstrip("/"), token_fn, timeout, None

    def call(self, method, path, body=None, timeout=None):
        if self._token is None:
            self._token = self.token_fn()
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + self._token, "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                raw = r.read()
                status = r.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
        except OSError as e:
            raise RuntimeError("Open WebUI ne répond pas (%s)" % getattr(e, "reason", e))
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = None
        if status >= 400:
            detail = payload.get("detail") if isinstance(payload, dict) else None
            msg = detail if isinstance(detail, str) else "erreur %d" % status
            if status == 401 and KEY_SOURCE["src"]:
                msg += " (clé de signature : %s)" % KEY_SOURCE["src"]
            e = RuntimeError("Open WebUI : %s" % msg)
            e.status = status
            raise e
        return payload


def _desc(x):
    m = x.get("meta") or {}
    man = m.get("manifest") or {}
    return str(m.get("description") or "")[:300], str(man.get("version") or "")[:30]


def list_plugins(cl):
    out = []
    for fam, path in (("tool", "/api/v1/tools/"), ("function", "/api/v1/functions/")):
        for x in cl.call("GET", path) or []:
            if not isinstance(x, dict) or not x.get("id"):
                continue
            d, v = _desc(x)
            out.append({"family": fam, "id": str(x["id"]), "name": str(x.get("name") or x["id"]), "kind": str(x.get("type") or "tool"),
                        "description": d, "version": v, "active": bool(x.get("is_active")) if fam == "function" else None,
                        "global": bool(x.get("is_global")) if fam == "function" else None})
    return sorted(out, key=lambda p: (p["family"], p["name"].lower()))


def _form(a, content):
    return {"id": a["id"], "name": a["title"][:120], "content": content, "meta": {"description": a["description"][:500], "manifest": {}}}


def install(cl, a, content, replace=False):
    """Installe (ou remplace) un plugin. L'installation des dépendances Python peut durer plusieurs minutes."""
    base = "/api/v1/%s" % KINDS[a["family"]]
    try:
        cl.call("POST", base + "/create", _form(a, content), timeout=600)
        return "installed"
    except RuntimeError as e:
        if getattr(e, "status", 0) == 400 and re.search(r"already|taken|registered|exists", str(e), re.I):
            if not replace:
                raise ValueError("« %s » est déjà installé : cochez « Remplacer » pour le mettre à jour" % a["id"])
            cl.call("POST", base + "/id/%s/update" % a["id"], _form(a, content), timeout=600)
            return "updated"
        raise


def _ident(i):
    if not ID_RE.match(str(i or "")):
        raise ValueError("identifiant de plugin invalide")
    return i


def toggle(cl, family, pid, field):
    if family != "function" or field not in ("active", "global"):
        raise ValueError("seules les fonctions (pipes, filtres, actions) s'activent ici ; un outil s'active par modèle ou par conversation dans Open WebUI")
    return cl.call("POST", "/api/v1/functions/id/%s/toggle%s" % (_ident(pid), "/global" if field == "global" else ""))


def delete(cl, family, pid):
    if family not in KINDS:
        raise ValueError("type de plugin inconnu")
    return cl.call("DELETE", "/api/v1/%s/id/%s/delete" % (KINDS[family], _ident(pid)))


def valves(cl, family, pid):
    """Réglages (« valves ») d'un plugin : champs décrits par son schéma, avec leurs valeurs actuelles."""
    if family not in KINDS:
        raise ValueError("type de plugin inconnu")
    base = "/api/v1/%s/id/%s/valves" % (KINDS[family], _ident(pid))
    spec = cl.call("GET", base + "/spec") or {}
    cur = cl.call("GET", base) or {}
    req = set(spec.get("required") or [])
    fields = []
    for key, p in (spec.get("properties") or {}).items():
        t = p.get("type")
        if not t:
            t = next((x.get("type") for x in p.get("anyOf") or [] if x.get("type") and x.get("type") != "null"), "string")
        kind = {"boolean": "bool", "integer": "int", "number": "float"}.get(t, "text")
        if p.get("enum"):
            kind = "enum"
        fields.append({"key": key, "label": p.get("title") or key, "help": p.get("description") or "", "type": kind, "options": p.get("enum") or [],
                       "default": p.get("default"), "value": cur.get(key, p.get("default")), "secret": bool(SECRET_RE.search(key)), "required": key in req})
    return {"fields": fields}


def valves_save(cl, family, pid, values):
    if family not in KINDS or not isinstance(values, dict):
        raise ValueError("réglages invalides")
    cur = valves(cl, family, pid)["fields"]
    allowed = {f["key"]: f for f in cur}
    out = {}
    for k, v in values.items():
        f = allowed.get(k)
        if not f:
            raise ValueError("réglage inconnu : %s" % k)
        if f["type"] == "bool":
            v = bool(v)
        elif f["type"] == "int":
            v = None if v in ("", None) else int(v)
        elif f["type"] == "float":
            v = None if v in ("", None) else float(v)
        elif f["type"] == "enum":
            if v not in f["options"]:
                raise ValueError("%s : choix inconnu" % k)
        else:
            v = str(v if v is not None else "")
            if len(v) > 2000 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", v):
                raise ValueError("%s : 2000 caractères au plus, sans caractère de contrôle" % k)
        out[k] = v
    cl.call("POST", "/api/v1/%s/id/%s/valves/update" % (KINDS[family], _ident(pid)), out)
    return {"ok": True}
