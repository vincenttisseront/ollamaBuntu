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


def yaml_text(router="127.0.0.1:11434"):
    """librechat.yaml : un seul point d'accès, le routeur OllamaBuntu (API compatible OpenAI). La liste des modèles est lue à chaque ouverture."""
    return """# LibreChat (géré par la console OllamaBuntu)
version: 1.2.8
cache: true
endpoints:
  custom:
    - name: "OllamaBuntu"
      apiKey: "ollamabuntu"
      baseURL: "http://%s/v1/"
      models:
        default: ["ollamabuntu"]
        fetch: true
      titleConvo: true
      titleModel: "current_model"
      summarize: false
      summaryModel: "current_model"
      modelDisplayLabel: "OllamaBuntu"
""" % router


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
