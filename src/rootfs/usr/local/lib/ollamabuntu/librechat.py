"""LibreChat : seconde interface de chat possible, à la place d'Open WebUI (une seule des deux à la fois).

LibreChat tourne en deux conteneurs Docker en réseau hôte, publiés seulement sur 127.0.0.1 : l'application (port 3080) et MongoDB (port 27017).
La console OllamaBuntu la publie en HTTPS sur le même port que Open WebUI (8443), avec la même adresse publique.
Ses modèles viennent du routeur OllamaBuntu (127.0.0.1:11434, API compatible OpenAI) : Ollama et moteurs llama.cpp confondus.

Ce module ne fait que fabriquer la configuration (fichier d'environnement, librechat.yaml, secrets) : il n'exécute rien.
"""
import re
import secrets

PORT = 3080
MONGO_PORT = 27017
API_NAME = "librechat"
DB_NAME = "librechat-mongodb"
DIR = "/var/lib/ollamabuntu/librechat"
ENV_FILE = "/etc/ollamabuntu/librechat.env"
ADMIN_FILE = "/etc/ollamabuntu/librechat-admin.env"
URL_FILE = "/etc/ollamabuntu/librechat-url.env"
SECRET_KEYS = ("CREDS_KEY", "CREDS_IV", "JWT_SECRET", "JWT_REFRESH_SECRET", "OPENID_SESSION_SECRET")


def new_secrets():
    """Secrets propres à ce serveur : CREDS_KEY = 32 octets et CREDS_IV = 16 octets en hexadécimal (exigés par LibreChat), le reste aléatoire."""
    return {"CREDS_KEY": secrets.token_hex(32), "CREDS_IV": secrets.token_hex(16), "JWT_SECRET": secrets.token_hex(32),
            "JWT_REFRESH_SECRET": secrets.token_hex(32), "OPENID_SESSION_SECRET": secrets.token_hex(32)}


def parse_env(text):
    """Lignes CLE=valeur d'un fichier d'environnement (commentaires ignorés)."""
    out = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def public_origin(public_url, host, tls_port):
    """Origine publique (sans « / » final) : l'adresse déclarée à la console, sinon https://<serveur>:<port TLS>."""
    return (public_url or "").rstrip("/") or "https://%s:%d" % (host, tls_port)


def env_text(sec, origin, registration, extra=None):
    """Fichier d'environnement de l'application. registration : inscription ouverte (le temps de créer l'administrateur).
    extra : variables supplémentaires (SSO, recherche...) ajoutées en dernier, elles l'emportent."""
    for k in SECRET_KEYS:
        if not re.fullmatch(r"[0-9a-f]{32,64}", str(sec.get(k, ""))):
            raise ValueError("secret %s absent ou invalide" % k)
    if not re.fullmatch(r"https?://[^\s#\"'$`\\]+", origin or ""):
        raise ValueError("adresse publique invalide")
    base = {
        "HOST": "127.0.0.1", "PORT": str(PORT), "NO_INDEX": "true", "TRUST_PROXY": "0",
        "DOMAIN_CLIENT": origin, "DOMAIN_SERVER": origin,
        "MONGO_URI": "mongodb://127.0.0.1:%d/LibreChat" % MONGO_PORT,
        "ENDPOINTS": "custom", "SEARCH": "false", "SCHEDULES_SINGLE_PROCESS": "true", "SCHEDULES_SINGLE_PROCESS": "true",   # un seul processus : sans cela les planifications sont refusées (503)
       
        "ALLOW_EMAIL_LOGIN": "true", "ALLOW_REGISTRATION": "true" if registration else "false",
        "ALLOW_SOCIAL_LOGIN": "false", "ALLOW_SOCIAL_REGISTRATION": "false",
        "ALLOW_PASSWORD_RESET": "false", "ALLOW_UNVERIFIED_EMAIL_LOGIN": "true",
    }
    base.update({k: sec[k] for k in SECRET_KEYS})
    base.update(extra or {})
    lines = ["# LibreChat (géré par la console OllamaBuntu : ne pas modifier à la main)"]
    for k, v in base.items():
        if "\n" in str(v) or "\r" in str(v):
            raise ValueError("valeur invalide pour %s" % k)
        lines.append("%s=%s" % (k, v))
    return "\n".join(lines) + "\n"


def yaml_text(router="127.0.0.1:11434", max_mb=100, assistants=None, caps=None):
    """librechat.yaml : un seul point d'accès, le routeur OllamaBuntu (API compatible OpenAI). La liste des modèles est lue à chaque ouverture."""
    return """# LibreChat (géré par la console OllamaBuntu)
version: 1.3.19
cache: true
endpoints:
  custom:
    - name: "OllamaBuntu"
      apiKey: "ollamabuntu"
      baseURL: "http://%(r)s/v1/"
      models:
        default: ["ollamabuntu"]
        fetch: true
      titleConvo: true
      titleModel: "current_model"
      summarize: false
      summaryModel: "current_model"
      modelDisplayLabel: "OllamaBuntu"
# Fichiers : tous les types acceptés (le texte est extrait quand c'est possible), tailles réglables dans la console.
fileConfig:
  endpoints:
    default:
      fileLimit: 20
      fileSizeLimit: %(mb)d
      totalSizeLimit: %(tot)d
      supportedMimeTypes: [".*"]
  serverFileSizeLimit: %(mb)d
  avatarSizeLimit: 4
""" % {"r": router, "mb": int(max_mb), "tot": int(max_mb) * 5} + modelspecs_yaml(assistants, caps)


def admin_env_text(email, name, password):
    """Compte administrateur à créer au premier démarrage (fichier 0600, supprimé dès que le compte existe)."""
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email or "") or len(email) > 254:
        raise ValueError("Adresse e-mail de l'administrateur LibreChat invalide.")
    if len(password or "") < 8 or any(ord(c) < 32 for c in password):
        raise ValueError("Mot de passe LibreChat refusé (8 caractères minimum).")
    name = re.sub(r"[^\w .'-]", "", name or "Administrateur")[:60] or "Administrateur"
    return "ADMIN_EMAIL=%s\nADMIN_NAME=%s\nADMIN_PASSWORD=%s\n" % (email, name, password)


def tag_version(image):
    """Version affichée : l'étiquette de l'image (latest, v0.8.x...)."""
    return str(image or "").rsplit(":", 1)[-1] if ":" in str(image or "").rsplit("/", 1)[-1] else "latest"


# ---------------------------------------------------------------- SSO (OpenID Connect, ex. Keycloak du bastion)
# LibreChat ne lit aucun en-tête d'identité de confiance : il ouvre sa propre session OpenID Connect sur le même fournisseur que le bastion
# (mode « OIDC délégué à l'application »). Réglages gardés dans librechat-sso.json (0600) et traduits en variables OPENID_* à chaque application.
SSO_DEFAULT = {"enabled": False, "issuer": "", "client_id": "librechat", "client_secret": "", "auto_redirect": False, "password_login": True, "proxy_hops": 0}


def sso_clean(data, cur=None):
    """Réglages SSO validés. Le secret absent ou vide garde le secret enregistré. Lève ValueError si l'activation est impossible."""
    cur = dict(SSO_DEFAULT, **(cur or {}))
    data = data or {}
    out = {
        "enabled": bool(data.get("enabled", cur["enabled"])),
        "issuer": str(data.get("issuer", cur["issuer"]) or "").strip().rstrip("/"),
        "client_id": str(data.get("client_id", cur["client_id"]) or "").strip(),
        "client_secret": str(data.get("client_secret") or "").strip() or cur["client_secret"],
        "auto_redirect": bool(data.get("auto_redirect", cur["auto_redirect"])),
        "password_login": bool(data.get("password_login", cur["password_login"])),
    }
    try:
        out["proxy_hops"] = int(data.get("proxy_hops", cur["proxy_hops"]))
    except (TypeError, ValueError):
        raise ValueError("nombre de proxys invalide")
    if not 0 <= out["proxy_hops"] <= 2:
        raise ValueError("nombre de proxys : 0, 1 ou 2")
    if out["auto_redirect"]:
        out["password_login"] = False   # la redirection automatique n'a de sens que si OpenID est le seul moyen de connexion
    if out["enabled"]:
        if not re.fullmatch(r"https://[^\s#\"'$`\\]+", out["issuer"]):
            raise ValueError("adresse de l'émetteur : https://<keycloak>/realms/<realm>")
        if not re.fullmatch(r"[\w.@:-]{1,128}", out["client_id"]):
            raise ValueError("identifiant du client invalide")
        if not re.fullmatch(r"[\x21-\x7e]{8,256}", out["client_secret"]):
            raise ValueError("secret du client absent ou invalide (8 à 256 caractères visibles, sans espace)")
    return out


def sso_env(conf):
    """Variables d'environnement LibreChat pour ces réglages (vide si le SSO est désactivé, sauf le nombre de proxys)."""
    conf = dict(SSO_DEFAULT, **(conf or {}))
    out = {"TRUST_PROXY": str(conf["proxy_hops"])}
    if not conf["enabled"]:
        return out
    out.update({
        "OPENID_ISSUER": conf["issuer"], "OPENID_CLIENT_ID": conf["client_id"], "OPENID_CLIENT_SECRET": conf["client_secret"],
        "OPENID_CALLBACK_URL": "/oauth/openid/callback", "OPENID_SCOPE": "openid profile email", "OPENID_BUTTON_LABEL": "Connexion SSO",
        "ALLOW_SOCIAL_LOGIN": "true", "ALLOW_SOCIAL_REGISTRATION": "true",   # le compte est créé à la première connexion SSO
        "ALLOW_EMAIL_LOGIN": "true" if conf["password_login"] else "false",
    })
    if conf["auto_redirect"]:
        out["OPENID_AUTO_REDIRECT"] = "true"
    return out


# ---------------------------------------------------------------- comptes (via mongosh dans le conteneur MongoDB)
ACCOUNT_ACTIONS = ("admin", "user", "delete-local")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")


def account_eval(email, action):
    """Expression mongosh : promouvoir (admin) ou rétrograder (user) un compte, ou supprimer un compte LOCAL (celui qui bloque une connexion SSO
    de même e-mail). Renvoie un JSON {"found": n, "changed": n}. L'e-mail est validé puis inséré en JSON : aucune injection possible."""
    import json
    email = str(email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise ValueError("Adresse e-mail invalide.")
    if action not in ACCOUNT_ACTIONS:
        raise ValueError("Action inconnue.")
    e = json.dumps(email)
    if action == "delete-local":
        body = "var f=db.users.countDocuments({email:%s}); var r=db.users.deleteOne({email:%s,provider:'local'}); print(JSON.stringify({found:f,changed:r.deletedCount}));" % (e, e)
    else:
        role = "ADMIN" if action == "admin" else "USER"
        body = "var f=db.users.countDocuments({email:%s}); var r=db.users.updateOne({email:%s},{$set:{role:'%s'}}); print(JSON.stringify({found:f,changed:r.modifiedCount}));" % (e, e, role)
    return body


# ---------------------------------------------------------------- fichiers : types acceptés, recherche dans les documents (RAG), exécution de code
RAG_PORT = 8001           # API RAG (lecture, découpage, vecteurs)
VECTOR_PORT = 5433        # PostgreSQL + pgvector, local
RAG_NAME = "librechat-rag"
VECTOR_NAME = "librechat-vectordb"
RAG_ENV_FILE = "/etc/ollamabuntu/librechat-rag.env"
EMBED_MODEL = "nomic-embed-text"
FILES_DEFAULT = {"max_mb": 100, "rag": False, "code_local": False, "code_url": "", "code_key": ""}


def files_clean(data, cur=None):
    """Réglages de fichiers validés. La clé vide garde la clé enregistrée ; une adresse d'exécution vide désactive la fonction."""
    cur = dict(FILES_DEFAULT, **(cur or {}))
    data = data or {}
    try:
        mb = int(data.get("max_mb", cur["max_mb"]))
    except (TypeError, ValueError):
        raise ValueError("taille maximale invalide")
    if not 1 <= mb <= 2000:
        raise ValueError("taille maximale : 1 à 2000 Mo")
    url = str(data.get("code_url", cur["code_url"]) or "").strip().rstrip("/")
    if url and not re.fullmatch(r"https?://[^\s#\"'$`\\]+", url):
        raise ValueError("adresse du service d'exécution de code : http(s)://hôte:port")
    key = str(data.get("code_key") or "").strip() or cur["code_key"]
    if not url:
        key = ""
    if key and not re.fullmatch(r"[\x21-\x7e]{1,256}", key):
        raise ValueError("clé du service d'exécution de code invalide")
    local = bool(data.get("code_local", cur["code_local"]))
    if local:   # le service local du serveur remplace une adresse saisie à la main
        url, key = "", ""
    return {"max_mb": mb, "rag": bool(data.get("rag", cur["rag"])), "code_local": local, "code_url": url, "code_key": key}


def files_env(conf, local_code_key=None):
    """Variables LibreChat pour ces réglages. local_code_key : clé du service d'exécution de code déployé par la console (None s'il n'existe pas).
    Le code s'exécute par les agents de LibreChat : le point d'accès « agents » est activé en même temps. LibreChat n'envoie plus d'en-tête
    x-api-key : la clé est donnée comme identifiant de l'adresse (http://clé@hôte), que LibreChat transforme en authentification HTTP Basic,
    ce que le service accepte. L'adresse est sans /v1 (le service répond sur /exec et /upload)."""
    conf = dict(FILES_DEFAULT, **(conf or {}))
    out = {}
    if conf["rag"]:
        out["RAG_API_URL"] = "http://127.0.0.1:%d" % RAG_PORT
    if conf["code_local"] and local_code_key:
        out["LIBRECHAT_CODE_BASEURL"] = "http://%s@127.0.0.1:%d" % (local_code_key, CODE_PORT)
        out["LIBRECHAT_CODE_API_KEY"] = local_code_key
    elif conf["code_url"]:
        out["LIBRECHAT_CODE_BASEURL"] = conf["code_url"]
        if conf["code_key"]:
            out["LIBRECHAT_CODE_API_KEY"] = conf["code_key"]
    if "LIBRECHAT_CODE_BASEURL" in out:
        out["ENDPOINTS"] = "custom,agents"
    return out


def rag_env_text(pg_password, jwt_secret):
    """Environnement du conteneur API RAG (lecture par Ollama, nomic-embed-text) et de sa base pgvector : tout reste sur ce serveur."""
    if not re.fullmatch(r"[0-9a-f]{32,64}", str(pg_password or "")) or not re.fullmatch(r"[0-9a-f]{32,64}", str(jwt_secret or "")):
        raise ValueError("secret RAG invalide")
    return "\n".join(["# API RAG de LibreChat (géré par la console OllamaBuntu)", "RAG_HOST=127.0.0.1", "RAG_PORT=%d" % RAG_PORT,
                      "VECTOR_DB_TYPE=pgvector", "DB_HOST=127.0.0.1", "DB_PORT=%d" % VECTOR_PORT, "POSTGRES_DB=librechat_rag",
                      "POSTGRES_USER=librechat", "POSTGRES_PASSWORD=" + pg_password, "EMBEDDINGS_PROVIDER=ollama",
                      "OLLAMA_BASE_URL=http://127.0.0.1:11434", "EMBEDDINGS_MODEL=" + EMBED_MODEL, "JWT_SECRET=" + jwt_secret]) + "\n"


# ---------------------------------------------------------------- service d'exécution de code déployé par la console (LibreCodeInterpreter)
CODE_PORT = 8002
CODE_ENV_FILE = "/etc/ollamabuntu/codeinterp.env"
CODE_API_NAME = "ob-code-api"
CODE_KEYS = ("API_KEY", "MASTER_API_KEY", "REDIS_PASSWORD", "S3_ACCESS_KEY", "S3_SECRET_KEY", "GARAGE_RPC_SECRET")


def code_secrets():
    """Secrets du service : clés d'API en hexadécimal (sans caractère spécial : elles vont dans une adresse), clé S3 au format Garage (GK + 24 hex)."""
    return {"API_KEY": secrets.token_hex(24), "MASTER_API_KEY": secrets.token_hex(24), "REDIS_PASSWORD": secrets.token_hex(24),
            "S3_ACCESS_KEY": "GK" + secrets.token_hex(12), "S3_SECRET_KEY": secrets.token_hex(32), "GARAGE_RPC_SECRET": secrets.token_hex(32)}


def code_env_text(sec):
    for k in CODE_KEYS:
        if not re.fullmatch(r"[0-9a-zA-Z]{24,64}", str(sec.get(k, ""))):
            raise ValueError("secret %s absent ou invalide" % k)
    return "# Service d'exécution de code (géré par la console OllamaBuntu)\n" + "".join("%s=%s\n" % (k, sec[k]) for k in CODE_KEYS)


# ---------------------------------------------------------------- assistants prêts à l'emploi (« model specs » de LibreChat)
# Un assistant = un modèle + des consignes + des outils activés d'avance (code, recherche dans les documents). LibreChat l'affiche dans son
# menu de modèles ; l'assistant par défaut est sélectionné à l'ouverture, sans réglage ni création d'agent côté utilisateur. Tout est dans
# librechat.yaml : pas de base de données à toucher.
ASSISTANTS_FILE = "/etc/ollamabuntu/librechat-assistants.json"
ENDPOINT_NAME = "OllamaBuntu"
MAX_ASSISTANTS = 20
ASSISTANT_TEMPLATES = [
    {"label": "Assistant général", "description": "Répond aux questions du quotidien, rédige et reformule.",
     "instructions": "Tu es l'assistant de l'entreprise. Réponds en français, de façon claire et concise. Si une information te manque ou si tu n'es pas sûr, dis-le au lieu d'inventer.",
     "code": False, "rag": False, "starters": ["Reformule ce texte de façon plus claire", "Rédige un e-mail professionnel"]},
    {"label": "Atelier Office", "description": "Modifie un fichier PowerPoint, Excel ou Word déposé et le renvoie.",
     "instructions": "Tu modifies des fichiers Office (pptx, xlsx, docx) avec l'outil d'exécution de code et les bibliothèques python-pptx, openpyxl et python-docx. Quand un fichier est joint, tu DOIS l'ouvrir avec l'outil de code : ne réponds jamais que tu ne peux pas le modifier. Procédure : 0) liste d'abord le dossier /mnt/data avec os.listdir pour trouver le nom exact du fichier joint (ne devine jamais son nom) ; 1) ouvre ce fichier et liste son contenu réel (diapositives, feuilles, paragraphes) ; 2) si le fichier est vide ou illisible, dis-le et arrête-toi, ne produis jamais un fichier vide ; 3) applique la modification demandée en conservant la mise en forme existante ; 4) enregistre le résultat dans un NOUVEAU fichier de /mnt/data, avec un nom explicite, et annonce ce nom ; 5) relis le fichier produit pour vérifier qu'il contient bien le contenu attendu avant de répondre.",
     "code": True, "rag": False, "starters": ["Améliore le rendu de cette présentation", "Corrige les fautes et harmonise ce document"]},
    {"label": "Analyste de documents", "description": "Répond en s'appuyant sur les documents déposés, avec leurs sources.",
     "instructions": "Tu réponds uniquement à partir des documents fournis. Cite le document et le passage utilisés. Si la réponse n'y figure pas, dis-le clairement.",
     "code": False, "rag": True, "starters": ["Résume ce document", "Quelles sont les échéances mentionnées ?"]},
]


def _text(v, n):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(v or "")).strip()[:n]


def _slug(label, used):
    import unicodedata
    base = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()).strip("-")[:30] or "assistant"
    name, i = base, 2
    while name in used:
        name, i = "%s-%d" % (base, i), i + 1
    return name


def assistants_clean(data, cur=None):
    """Assistants validés : {"enforce": bool, "list": [...]}. Au plus un assistant par défaut (le premier coché). Lève ValueError si invalide."""
    data = data if isinstance(data, dict) else {}
    items = data.get("list", (cur or {}).get("list", []))
    if not isinstance(items, list) or len(items) > MAX_ASSISTANTS:
        raise ValueError("au plus %d assistants" % MAX_ASSISTANTS)
    out, used, has_default = [], set(), False
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("assistant invalide")
        label = _text(it.get("label"), 60)
        if not label:
            raise ValueError("chaque assistant doit avoir un nom")
        agent_id = _text(it.get("agent_id"), 100)
        if agent_id and not re.fullmatch(r"agent_[A-Za-z0-9_-]{4,90}", agent_id):
            raise ValueError("assistant « %s » : identifiant d'agent invalide (il commence par agent_)" % label)
        model = _text(it.get("model"), 200)
        if not agent_id and not re.fullmatch(r"[\w.:/@+-]{1,200}", model):
            raise ValueError("assistant « %s » : choisissez un modèle" % label)
        if model and not re.fullmatch(r"[\w.:/@+-]{1,200}", model):
            raise ValueError("assistant « %s » : modèle invalide" % label)
        name = str(it.get("name") or "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name) or name in used:
            name = _slug(label, used)
        used.add(name)
        starters = [_text(x, 120) for x in (it.get("starters") or []) if _text(x, 120)][:4]
        default = bool(it.get("default")) and not has_default and bool(it.get("enabled", True))
        has_default = has_default or default
        out.append({"name": name, "label": label, "description": _text(it.get("description"), 200), "instructions": _text(it.get("instructions"), 4000),
                    "model": model, "agent_id": agent_id, "code": bool(it.get("code")), "rag": bool(it.get("rag")), "starters": starters,
                    "default": default, "enabled": bool(it.get("enabled", True))})
    return {"enforce": bool(data.get("enforce", (cur or {}).get("enforce", False))), "list": out}


def modelspecs_yaml(conf, caps=None):
    """Bloc modelSpecs de librechat.yaml. caps : {"code": bool, "rag": bool} : un outil n'est activé que si son service existe.
    Chaînes écrites en JSON (valide en YAML) : aucun caractère ne peut casser le fichier."""
    import json
    conf = conf or {}
    caps = caps or {}
    specs = [a for a in conf.get("list", []) if a.get("enabled", True)]
    if not specs:
        return ""
    q = lambda v: json.dumps(v, ensure_ascii=False)
    lines = ["# Assistants prêts à l'emploi (gérés par la console OllamaBuntu)", "modelSpecs:"]
    if caps.get("code") or any(a.get("agent_id") for a in specs):
        lines.append('  addedEndpoints: ["agents"]')   # sans cette ligne, la liste d'assistants masque le choix « Agents » : les agents créés à la main ne seraient plus accessibles
    lines += ["  enforce: %s" % ("true" if conf.get("enforce") else "false"), "  prioritize: true", "  list:"]
    for a in specs:
        lines += ["    - name: %s" % q(a["name"]), "      label: %s" % q(a["label"])]
        if a.get("description"):
            lines.append("      description: %s" % q(a["description"]))
        if a.get("default"):
            lines.append("      default: true")
        lines.append("      hideBadgeRow: true")   # l'utilisateur n'a aucun interrupteur d'outil à régler
        if a.get("starters"):
            lines.append("      conversation_starters: [%s]" % ", ".join(q(x) for x in a["starters"]))
        if a.get("agent_id"):   # vrai agent LibreChat (créé dans LibreChat) : ses consignes, son modèle et ses outils viennent de l'agent
            lines += ["      preset:", "        endpoint: \"agents\"", "        agent_id: %s" % q(a["agent_id"])]
            continue
        if a.get("code") and caps.get("code"):
            lines.append("      executeCode: true")
        if a.get("rag") and caps.get("rag"):
            lines.append("      fileSearch: true")
        lines += ["      preset:", "        endpoint: %s" % q(ENDPOINT_NAME), "        model: %s" % q(a["model"])]
        if a.get("instructions"):
            lines.append("        promptPrefix: %s" % q(a["instructions"]))
    return "\n".join(lines) + "\n"
