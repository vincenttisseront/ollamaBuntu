#!/usr/bin/env python3
"""LibreChat : configuration (module pur) et intégration console (déploiement, adresse commune, exclusion avec Open WebUI, relais)."""
import json, os, re, sys, tempfile
sys.dont_write_bytecode = True
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
os.environ.update(OB_ETC=ETC, OB_STATE=os.path.join(tmp, "state"), OB_MODELS=os.path.join(tmp, "models"))
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, LIB); sys.path.insert(0, os.path.join(LIB, "admin"))
import librechat as L, server
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
def raises(exc, f, *a, **k):
    try: f(*a, **k)
    except exc as e: return str(e)
    return None

# --- module pur
sec = L.new_secrets()
ok(len(sec["CREDS_KEY"]) == 64 and len(sec["CREDS_IV"]) == 32 and all(re.fullmatch(r"[0-9a-f]+", v) for v in sec.values()), "secrets : CREDS_KEY 64 hex, CREDS_IV 32 hex")
ok(L.new_secrets()["JWT_SECRET"] != sec["JWT_SECRET"], "secrets : différents à chaque appel")
txt = L.env_text(sec, "https://ia.exemple.fr", True)
env = L.parse_env(txt)
ok(env["DOMAIN_CLIENT"] == env["DOMAIN_SERVER"] == "https://ia.exemple.fr" and env["HOST"] == "127.0.0.1" and env["PORT"] == "3080", "env : adresse publique, écoute locale seulement")
ok(env["ALLOW_REGISTRATION"] == "true" and L.parse_env(L.env_text(sec, "https://a.fr", False))["ALLOW_REGISTRATION"] == "false", "env : inscription ouverte seulement à la demande")
ok(env["MONGO_URI"] == "mongodb://127.0.0.1:27017/LibreChat" and env["ENDPOINTS"] == "custom", "env : MongoDB local, point d'accès personnalisé")
ok(env["CREDS_KEY"] == sec["CREDS_KEY"] and L.parse_env(L.env_text(sec, "https://a.fr", False, {"SEARCH": "true"}))["SEARCH"] == "true", "env : secrets repris, variables supplémentaires prioritaires")
ok(raises(ValueError, L.env_text, {}, "https://a.fr", True) is not None, "env : secret absent refusé")
for bad in ("javascript:x", "https://a.fr/\nX=1", 'https://a"b', ""):
    ok(raises(ValueError, L.env_text, sec, bad, True) is not None, "env : adresse refusée %r" % bad)
y = L.yaml_text()
ok("baseURL: \"http://127.0.0.1:11434/v1/\"" in y and "fetch: true" in y and "OllamaBuntu" in y, "yaml : routeur OllamaBuntu, liste des modèles lue à l'ouverture")
a = L.admin_env_text("a@b.fr", "Jean Dupont", "motdepasse1")
ok(L.parse_env(a) == {"ADMIN_EMAIL": "a@b.fr", "ADMIN_NAME": "Jean Dupont", "ADMIN_PASSWORD": "motdepasse1"}, "compte administrateur : trois variables")
ok(raises(ValueError, L.admin_env_text, "pas-un-mail", "x", "motdepasse1") and raises(ValueError, L.admin_env_text, "a@b.fr", "x", "court") and raises(ValueError, L.admin_env_text, "a@b.fr", "x", "mot\nde passe"), "compte administrateur : e-mail et mot de passe contrôlés")
ok(L.tag_version("registry.librechat.ai/danny-avila/librechat-dev:latest") == "latest" and L.tag_version("x:5000/img") == "latest" and L.tag_version("a/b:v0.8.1") == "v0.8.1", "version : étiquette de l'image")

# --- console
server.LIBRECHAT_ENV = os.path.join(ETC, "librechat.env")
L.ENV_FILE = server.LIBRECHAT_ENV; L.ADMIN_FILE = os.path.join(ETC, "librechat-admin.env"); L.DIR = os.path.join(tmp, "lc")
server.local_ips = lambda: [{"iface": "eth0", "family": "inet", "addr": "10.0.0.5/24"}]
server.engines_load = lambda: ([], None)
JOBS = []
server.start_job = lambda kind, script=None: JOBS.append(kind) or "job-" + kind
ok(not server.librechat_deployed() and server.chat_kind() is None and server.chat_port() == server.WEBUI_PORT, "avant déploiement : aucune interface, port d'Open WebUI")
server.librechat_configure("admin@exemple.fr", "motdepasse1", "Admin")
env = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(server.librechat_deployed() and server.chat_kind() == "librechat" and server.chat_port() == 3080, "déploiement : env écrit, relais vers le port 3080")
ok(env["DOMAIN_CLIENT"] == "https://10.0.0.5:8443" and env["ALLOW_REGISTRATION"] == "true", "déploiement : adresse par défaut = serveur:8443, inscription ouverte le temps de créer l'administrateur")
ok(oct(os.stat(server.LIBRECHAT_ENV).st_mode & 0o777) == "0o600" and oct(os.stat(L.ADMIN_FILE).st_mode & 0o777) == "0o600", "fichiers de secrets : 0600")
ok(os.path.exists(os.path.join(L.DIR, "librechat.yaml")), "librechat.yaml écrit")
sec1 = {k: env[k] for k in L.SECRET_KEYS}
server.webui_set_url("https://ia.entreprise.com")
server.librechat_write_env(registration=False)
env = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(env["DOMAIN_CLIENT"] == "https://ia.entreprise.com" and {k: env[k] for k in L.SECRET_KEYS} == sec1 and env["ALLOW_REGISTRATION"] == "false", "adresse commune : reprise, secrets conservés")
ok("Open WebUI est déjà déployé" not in (raises(ValueError, server.librechat_configure, "a@b.fr", "motdepasse1", "x") or ""), "second déploiement de LibreChat : pas bloqué par Open WebUI")
open(os.path.join(ETC, "open-webui.env"), "w").write("X=1\n")
ok("Open WebUI est déjà déployé" in (raises(ValueError, server.librechat_configure, "a@b.fr", "motdepasse1", "x") or ""), "Open WebUI présent : LibreChat refusé")
os.remove(os.path.join(ETC, "open-webui.env"))
ok(any(p["port"] == 8443 and p["service"].startswith("LibreChat") for p in server.firewall_ports({})), "pare-feu : 8443 ouvert au nom de LibreChat")
ok(server.webui_proxy_allowed("203.0.113.9") is True, "relais : aucune restriction d'en-tête pour LibreChat")
st = server.librechat_status()
ok(st["configured"] and st["origin"] == "https://ia.entreprise.com" and st["public_url"] == "https://ia.entreprise.com", "état : configuré, adresse publique")
ok(all(k in server.JOBS for k in ("librechat-install", "librechat-apply", "librechat-update", "librechat-remove", "librechat-purge")) and "/api/librechat" in server.ADMIN_GET, "tâches et route déclarées")
ok(all("librechat.sh" in server.JOBS[k][1] for k in ("librechat-install", "librechat-apply", "librechat-update", "librechat-remove", "librechat-purge")), "tâches : script librechat.sh")
os.remove(server.LIBRECHAT_ENV)
open(os.path.join(ETC, "open-webui.env"), "w").write("X=1\n")
ok(server.chat_kind() == "openwebui" and server.chat_port() == server.WEBUI_PORT and any(p["service"].startswith("Open WebUI") for p in server.firewall_ports({})), "Open WebUI seul : comportement inchangé")
print("OK")
