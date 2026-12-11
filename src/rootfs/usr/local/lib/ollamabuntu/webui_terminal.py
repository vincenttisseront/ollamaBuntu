"""Open Terminal pour Open WebUI : réglages, fichiers d'environnement et connexion d'administration.

Open Terminal (open-webui/open-terminal) donne aux modèles d'Open WebUI un poste de travail Linux : shell, fichiers, Python
(python-pptx, python-docx, openpyxl, pandas...), LibreOffice, pandoc, navigateur sans écran. Le conteneur est lancé par
open-terminal.sh ; Open WebUI s'y connecte par une connexion d'administration (MACHINE_CONNECTIONS) : les requêtes passent par
le serveur d'Open WebUI, la clé ne va jamais dans le navigateur, et l'accès se règle ici (administrateurs ou tous les utilisateurs).

Deux fichiers, écrits par la console (0600) :
  /etc/ollamabuntu/open-terminal.env         réglages du conteneur et sa clé d'API (lu par open-terminal.sh)
  /etc/ollamabuntu/open-webui-terminal.env   MACHINE_CONNECTIONS, passé au conteneur Open WebUI (lu par open-webui.sh)
"""
import json
import re
import secrets

ENV_FILE = "/etc/ollamabuntu/open-terminal.env"
WEBUI_ENV_FILE = "/etc/ollamabuntu/open-webui-terminal.env"
HELPER = "/usr/local/lib/ollamabuntu/open-terminal.sh"
NAME = "ob-terminal"
PORT = 8003
CONNECTION_ID = "ollamabuntu"

NETWORKS = ("packages", "internet", "none")
ACCESS = ("all", "admins")
MEMORY = ("2g", "3g", "4g", "6g", "8g", "12g")
DEFAULT = {"network": "packages", "access": "all", "memory": "4g", "cpus": 2, "uploads": True}
KEY_RE = re.compile(r"^[0-9a-f]{32,128}$")


def parse_env(text):
    out = {}
    for line in (text or "").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def load(text):
    """Réglages lus dans open-terminal.env (valeurs inconnues remplacées par les valeurs par défaut) et clé d'API ("" si absente)."""
    e = parse_env(text)
    conf = dict(DEFAULT)
    if e.get("NETWORK") in NETWORKS:
        conf["network"] = e["NETWORK"]
    if e.get("ACCESS") in ACCESS:
        conf["access"] = e["ACCESS"]
    if e.get("MEMORY") in MEMORY:
        conf["memory"] = e["MEMORY"]
    if re.fullmatch(r"[1-8]", e.get("CPUS", "")):
        conf["cpus"] = int(e["CPUS"])
    if e.get("UPLOADS") in ("0", "1"):
        conf["uploads"] = e["UPLOADS"] == "1"
    key = e.get("API_KEY", "")
    return conf, key if KEY_RE.match(key) else ""


def clean(data, cur=None):
    """Réglages demandés par la console, validés ; les champs absents gardent leur valeur actuelle. ValueError sinon."""
    conf = dict(cur or DEFAULT)
    data = data if isinstance(data, dict) else {}
    if "network" in data:
        if data["network"] not in NETWORKS:
            raise ValueError("Accès réseau inconnu.")
        conf["network"] = data["network"]
    if "access" in data:
        if data["access"] not in ACCESS:
            raise ValueError("Accès inconnu : administrateurs ou tous les utilisateurs.")
        conf["access"] = data["access"]
    if "memory" in data:
        if data["memory"] not in MEMORY:
            raise ValueError("Mémoire inconnue.")
        conf["memory"] = data["memory"]
    if "cpus" in data:
        c = data["cpus"]
        if isinstance(c, bool) or not isinstance(c, (int, str)) or not re.fullmatch(r"[1-8]", str(c)):
            raise ValueError("Processeurs : de 1 à 8.")
        conf["cpus"] = int(c)
    if "uploads" in data:
        conf["uploads"] = bool(data["uploads"])
    return conf


def new_key():
    return secrets.token_hex(32)


def env_text(conf, key):
    if not KEY_RE.match(key or ""):
        raise ValueError("clé d'API invalide")
    return ("# Open Terminal (console OllamaBuntu) : ne pas modifier à la main\n"
            "API_KEY=%s\nNETWORK=%s\nACCESS=%s\nMEMORY=%s\nCPUS=%d\nUPLOADS=%d\n"
            % (key, conf["network"], conf["access"], conf["memory"], conf["cpus"], 1 if conf["uploads"] else 0))


def connection(conf, key, port=PORT):
    """Connexion d'administration vue par Open WebUI. Sans autorisation (access_grants vide), seuls les administrateurs y ont accès."""
    grants = [{"principal_type": "user", "principal_id": "*", "permission": "read"}] if conf["access"] == "all" else []
    cfg = {"access_grants": grants}
    if conf["uploads"]:
        cfg["chat_uploads"] = "filesystem"   # fichiers joints à une conversation : copiés dans l'espace de travail de l'utilisateur
    return {"id": CONNECTION_ID, "name": "OllamaBuntu", "enabled": True, "url": "http://127.0.0.1:%d" % port, "path": "/openapi.json",
            "key": key, "auth_type": "bearer", "config": cfg}


def webui_env_text(conf, key, port=PORT):
    return ("# Open Terminal (console OllamaBuntu) : connexion d'administration d'Open WebUI\n"
            "MACHINE_CONNECTIONS=%s\n" % json.dumps([connection(conf, key, port)], separators=(",", ":"), ensure_ascii=True))


def view(conf):
    """Réglages renvoyés à la console (jamais la clé)."""
    return {k: conf[k] for k in DEFAULT}
