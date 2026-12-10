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
        "ENDPOINTS": "custom", "SEARCH": "false",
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
