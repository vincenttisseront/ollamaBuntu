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
ok(L.tag_version("ghcr.io/danny-avila/librechat-dev:latest") == "latest" and L.tag_version("x:5000/img") == "latest" and L.tag_version("a/b:v0.8.1") == "v0.8.1", "version : étiquette de l'image")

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
# --- SSO OpenID Connect (Keycloak du bastion, mode « OIDC délégué à l'application »)
server.LIBRECHAT_SSO = os.path.join(ETC, "librechat-sso.json")
env0 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(env0["SCHEDULES_SINGLE_PROCESS"] == "true" and env0["TRUST_PROXY"] == "0" and "OPENID_ISSUER" not in env0 and env0["ALLOW_SOCIAL_LOGIN"] == "false", "sans SSO : un seul processus déclaré, aucune variable OPENID_*, connexion sociale fermée")
good = {"enabled": True, "issuer": "https://kc.exemple.fr/realms/portail/", "client_id": "librechat", "client_secret": "s3cret-valeur", "proxy_hops": 1}
ok(raises(ValueError, L.sso_clean, dict(good, issuer="http://kc.exemple.fr/realms/x")) and raises(ValueError, L.sso_clean, dict(good, client_secret="court"))
   and raises(ValueError, L.sso_clean, dict(good, client_id="a b")) and raises(ValueError, L.sso_clean, dict(good, proxy_hops=5)) and raises(ValueError, L.sso_clean, dict(good, client_secret="a b c d e f g h")),
   "SSO : émetteur non HTTPS, secret court ou avec espace, identifiant invalide, trop de proxys : refusés")
c = L.sso_clean(good)
ok(c["issuer"] == "https://kc.exemple.fr/realms/portail" and c["password_login"] is True, "SSO : « / » final retiré, connexion par mot de passe gardée par défaut")
ok(L.sso_clean({"auto_redirect": True}, c)["password_login"] is False and L.sso_clean({"client_secret": ""}, c)["client_secret"] == "s3cret-valeur", "SSO : redirection automatique ferme le mot de passe ; secret vide = secret gardé")
ok(L.sso_env({"enabled": False, "proxy_hops": 1}) == {"TRUST_PROXY": "1"}, "SSO désactivé : seulement le nombre de proxys")
e = L.sso_env(dict(c, auto_redirect=True, password_login=False))
ok(e["OPENID_ISSUER"] == c["issuer"] and e["OPENID_CALLBACK_URL"] == "/oauth/openid/callback" and e["ALLOW_SOCIAL_LOGIN"] == "true" and e["ALLOW_EMAIL_LOGIN"] == "false" and e["OPENID_AUTO_REDIRECT"] == "true" and e["TRUST_PROXY"] == "1",
   "SSO actif : variables OPENID_*, connexion sociale ouverte, e-mail fermé, redirection automatique")
JOBS.clear()
job = server.librechat_sso_save(good)
env1 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(job == "job-librechat-apply" and env1["OPENID_CLIENT_SECRET"] == "s3cret-valeur" and env1["TRUST_PROXY"] == "1" and env1["ALLOW_EMAIL_LOGIN"] == "true" and {k: env1[k] for k in L.SECRET_KEYS} == {k: env0[k] for k in L.SECRET_KEYS},
   "enregistrement : env réécrit avec le SSO, secrets de l'application conservés, tâche « appliquer » lancée")
ok(oct(os.stat(server.LIBRECHAT_SSO).st_mode & 0o777) == "0o600", "réglages SSO : fichier 0600")
v = server.librechat_sso_view()
ok("client_secret" not in json.dumps(v) and v["secret_set"] is True and v["redirect_uri"] == "https://ia.entreprise.com/oauth/openid/callback" and v["entry_url"].endswith("/oauth/openid"), "écran : jamais le secret, adresses à déclarer dans Keycloak et le bastion")
ok(server.librechat_status()["sso"]["enabled"] is True and "/api/librechat/sso" in server.ADMIN_GET, "état et route déclarés")
server.librechat_sso_save({"enabled": False})
env2 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok("OPENID_ISSUER" not in env2 and env2["ALLOW_SOCIAL_LOGIN"] == "false" and env2["ALLOW_EMAIL_LOGIN"] == "true", "SSO désactivé : variables retirées, connexion par e-mail rétablie")
# comptes : mongosh dans le conteneur MongoDB
ev = L.account_eval("Vincent.T@ar-systems.fr", "delete-local")
ok('"vincent.t@ar-systems.fr"' in ev and "provider:'local'" in ev and "deleteOne" in ev, "comptes : suppression limitée aux comptes locaux, e-mail en minuscules")
ok("role:'ADMIN'" in L.account_eval("a@b.fr", "admin") and "role:'USER'" in L.account_eval("a@b.fr", "user"), "comptes : rôle ADMIN / USER")
for bad in ("a@b.fr'});db.dropDatabase();//", "x y@b.fr", "pas-un-mail", ""):
    ok(raises(ValueError, L.account_eval, bad, "admin") is not None, "comptes : e-mail refusé %r" % bad[:20])
ok(raises(ValueError, L.account_eval, "a@b.fr", "root") is not None, "comptes : action inconnue refusée")
CALLS = []
class R:
    def __init__(s, rc, out="", err=""): s.returncode, s.stdout, s.stderr = rc, out, err
RES = [R(0, '{"found":1,"changed":1}\n')]
server.subprocess.run = lambda cmd, **k: CALLS.append(cmd) or RES[0]
server.librechat_account("a@b.fr", "admin")
ok(CALLS[0][:5] == ["docker", "exec", "librechat-mongodb", "mongosh", "--quiet"] and "LibreChat" in CALLS[0], "comptes : mongosh exécuté dans le conteneur MongoDB, sans shell")
RES[0] = R(0, '{"found":0,"changed":0}\n')
ok("Aucun compte" in (raises(LookupError, server.librechat_account, "a@b.fr", "admin") or ""), "comptes : compte inconnu = LookupError")
RES[0] = R(0, '{"found":1,"changed":0}\n')
ok("pas un compte local" in (raises(LookupError, server.librechat_account, "a@b.fr", "delete-local") or ""), "comptes : suppression refusée si le compte n'est pas local")
RES[0] = R(1, "", "MongoNetworkError")
ok("MongoDB" in (raises(RuntimeError, server.librechat_account, "a@b.fr", "admin") or ""), "comptes : erreur MongoDB remontée")
# fichiers : types, RAG, exécution de code
fc = L.files_clean({"max_mb": 250, "rag": True, "code_url": "http://127.0.0.1:8002/", "code_key": "secret-key"})
ok(fc == {"max_mb": 250, "rag": True, "code_local": False, "code_url": "http://127.0.0.1:8002", "code_key": "secret-key"}, "fichiers : réglages validés, adresse sans « / » final")
ok(L.files_clean({"code_key": ""}, fc)["code_key"] == "secret-key" and L.files_clean({"code_url": ""}, fc)["code_key"] == "", "fichiers : clé vide gardée ; sans adresse, la clé est effacée")
ok(all(raises(ValueError, L.files_clean, d) is not None for d in ({"max_mb": 0}, {"max_mb": "x"}, {"max_mb": 99999}, {"code_url": "ftp://x"}, {"code_url": "http://a\nb"}, {"code_url": "http://a", "code_key": "a b"})), "fichiers : valeurs invalides refusées")
fe = L.files_env(fc)
ok(fe == {"RAG_API_URL": "http://127.0.0.1:8001", "LIBRECHAT_CODE_BASEURL": "http://127.0.0.1:8002", "LIBRECHAT_CODE_API_KEY": "secret-key", "ENDPOINTS": "custom,agents"} and L.files_env({}) == {}, "fichiers : variables LibreChat seulement si activé")
yy = L.yaml_text(max_mb=250)
ok("supportedMimeTypes: [\".*\"]" in yy and "fileSizeLimit: 250" in yy and "serverFileSizeLimit: 250" in yy, "yaml : tous les types, taille réglée")
rt = L.parse_env(L.rag_env_text("a" * 48, "b" * 64))
ok(rt["RAG_HOST"] == "127.0.0.1" and rt["EMBEDDINGS_PROVIDER"] == "ollama" and rt["OLLAMA_BASE_URL"] == "http://127.0.0.1:11434" and rt["DB_PORT"] == "5433" and rt["JWT_SECRET"] == "b" * 64, "RAG : local seulement, Ollama pour les vecteurs, même JWT que LibreChat")
ok(raises(ValueError, L.rag_env_text, "court", "b" * 64) is not None, "RAG : secret invalide refusé")
L.RAG_ENV_FILE = os.path.join(ETC, "librechat-rag.env"); server.LIBRECHAT_FILES = os.path.join(ETC, "librechat-files.json")
server.LIBRECHAT_ENV = L.ENV_FILE
JOBS.clear()
sec1 = {k: v for k, v in L.parse_env(open(server.LIBRECHAT_ENV).read()).items() if k in L.SECRET_KEYS}
server.librechat_files_save({"max_mb": 300, "rag": True, "code_url": "http://127.0.0.1:8002", "code_key": "kkkk"})
ev2 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(JOBS == ["librechat-apply"] and ev2["RAG_API_URL"] == "http://127.0.0.1:8001" and ev2["LIBRECHAT_CODE_BASEURL"] == "http://127.0.0.1:8002" and ev2["JWT_SECRET"] == sec1["JWT_SECRET"], "enregistrement : environnement LibreChat mis à jour, secrets conservés, tâche lancée")
ok(os.path.exists(L.RAG_ENV_FILE) and oct(os.stat(L.RAG_ENV_FILE).st_mode & 0o777) == "0o600" and L.parse_env(open(L.RAG_ENV_FILE).read())["JWT_SECRET"] == sec1["JWT_SECRET"], "enregistrement : environnement RAG en 0600, JWT partagé")
pw1 = L.parse_env(open(L.RAG_ENV_FILE).read())["POSTGRES_PASSWORD"]
server.librechat_files_save({"max_mb": 300})
ok(L.parse_env(open(L.RAG_ENV_FILE).read())["POSTGRES_PASSWORD"] == pw1 and "fileSizeLimit: 300" in open(os.path.join(L.DIR, "librechat.yaml")).read(), "enregistrement : mot de passe de la base conservé, taille écrite")
server.librechat_files_save({"rag": False})
ok(not os.path.exists(L.RAG_ENV_FILE) and "RAG_API_URL" not in L.parse_env(open(server.LIBRECHAT_ENV).read()), "RAG désactivé : environnement retiré")
v = server.librechat_files_view()
ok(v["code_key_set"] is True and "code_key" not in v and v["code_url"] == "http://127.0.0.1:8002", "vue : la clé n'est jamais renvoyée")
os.remove(server.LIBRECHAT_ENV)
ok("pas déployé" in (raises(LookupError, server.librechat_files_save, {}) or ""), "enregistrement : refusé si LibreChat absent")
open(server.LIBRECHAT_ENV, "w").write("X=1\n")
# service d'exécution de code local
cs = L.code_secrets()
ct = L.parse_env(L.code_env_text(cs))
ok(set(ct) == set(L.CODE_KEYS) and ct["S3_ACCESS_KEY"].startswith("GK") and len(ct["API_KEY"]) == 48, "code : secrets générés (clé d'API hexadécimale, clé S3 au format Garage)")
ok(raises(ValueError, L.code_env_text, dict(cs, API_KEY="a b")) is not None and raises(ValueError, L.code_env_text, {}) is not None, "code : secret invalide refusé")
fe = L.files_env(L.files_clean({"code_local": True}), "k" * 8)
ok(fe["LIBRECHAT_CODE_BASEURL"] == "http://kkkkkkkk@127.0.0.1:8002" and fe["ENDPOINTS"] == "custom,agents" and "LIBRECHAT_CODE_API_KEY" in fe, "code local : clé dans l'adresse (authentification Basic), sans /v1, agents activés")
ok(L.files_env(L.files_clean({"code_local": True}), None) == {} and "ENDPOINTS" not in L.files_env(L.files_clean({"rag": True})), "code : sans service, rien ; les agents ne s'activent que pour le code")
ok(L.files_clean({"code_local": True, "code_url": "http://x:1", "code_key": "abc"})["code_url"] == "", "code : le service local remplace l'adresse saisie")
L.CODE_ENV_FILE = os.path.join(ETC, "codeinterp.env")
server.LIBRECHAT_FILES = os.path.join(ETC, "librechat-files.json"); L.RAG_ENV_FILE = os.path.join(ETC, "librechat-rag.env")
open(server.LIBRECHAT_ENV, "w").write(L.env_text(L.new_secrets(), "https://a.fr", False))
ok(not server.codeinterp_deployed(), "code : non déployé au départ")
JOBS.clear()
server.codeinterp_deploy()
ev3 = L.parse_env(open(server.LIBRECHAT_ENV).read()); ck = L.parse_env(open(L.CODE_ENV_FILE).read())["API_KEY"]
ok(JOBS == ["codeinterp-install"] and ev3["LIBRECHAT_CODE_BASEURL"] == "http://%s@127.0.0.1:8002" % ck and ev3["ENDPOINTS"] == "custom,agents", "déploiement : service relié à LibreChat, tâche lancée")
ok(oct(os.stat(L.CODE_ENV_FILE).st_mode & 0o777) == "0o600", "déploiement : secrets en 0600")
server.codeinterp_deploy()
ok(L.parse_env(open(L.CODE_ENV_FILE).read())["API_KEY"] == ck, "redéploiement : les secrets sont conservés")
ok(server.librechat_files_view()["code_local"] is True and "API_KEY" not in json.dumps(server.librechat_files_view()), "vue : service local indiqué, aucune clé")
server.librechat_files_save({"code_url": "http://ext:9000", "code_key": "extkey"})
ev3 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok(ev3["LIBRECHAT_CODE_BASEURL"] == "http://ext:9000" and not server.librechat_files_load()["code_local"], "adresse saisie : remplace le service local")
server.codeinterp_deploy()
server.codeinterp_unlink()
ev3 = L.parse_env(open(server.LIBRECHAT_ENV).read())
ok("LIBRECHAT_CODE_BASEURL" not in ev3 and ev3["ENDPOINTS"] == "custom" and os.path.exists(L.CODE_ENV_FILE) and not server.librechat_files_load()["code_local"], "détachement : LibreChat n'est plus relié, fichier du service intact jusqu'à la tâche")
ok(all(k in server.JOBS and "codeinterp.sh" in server.JOBS[k][1] for k in ("codeinterp-install", "codeinterp-update", "codeinterp-remove", "codeinterp-purge")) and "librechat.sh apply" in server.JOBS["codeinterp-install"][1], "tâches déclarées ; LibreChat est recréé après l'installation")
os.remove(L.CODE_ENV_FILE)
# assistants prêts à l'emploi
T = L.ASSISTANT_TEMPLATES
ac = L.assistants_clean({"enforce": True, "list": [dict(T[0], model="qwen3:14b", default=True), dict(T[1], model="qwen3:14b", default=True), dict(T[2], model="qwen3:14b"), {"label": "Assistant général", "model": "qwen3:14b"}]})
names = [x["name"] for x in ac["list"]]
ok(len(set(names)) == 4 and names[0] == "assistant-general" and names[3] == "assistant-general-2", "assistants : identifiants uniques créés depuis le nom")
ok([x["default"] for x in ac["list"]] == [True, False, False, False] and ac["enforce"] is True, "assistants : un seul par défaut (le premier coché)")
for bad in ({"list": [{"label": "", "model": "m"}]}, {"list": [{"label": "A", "model": ""}]}, {"list": [{"label": "A", "model": "x y"}]}, {"list": ["x"]}, {"list": [{"label": "A", "model": "m"}] * 21}):
    ok(raises(ValueError, L.assistants_clean, bad) is not None, "assistants : refusé %r" % str(bad)[:40])
yy = L.yaml_text(assistants=ac, caps={"code": True, "rag": False})
ok("modelSpecs:" in yy and "enforce: true" in yy and "executeCode: true" in yy and "fileSearch" not in yy and yy.count("hideBadgeRow: true") == 4, "yaml : outils activés seulement si leur service existe, pas d'interrupteur pour l'utilisateur")
ok('endpoint: "OllamaBuntu"' in yy and 'model: "qwen3:14b"' in yy and yy.count("default: true") == 1, "yaml : point d'accès OllamaBuntu, un assistant par défaut")
yy2 = L.yaml_text(assistants=ac, caps={"code": False, "rag": True})
ok("executeCode" not in yy2 and "fileSearch: true" in yy2, "yaml : recherche dans les documents si activée")
evil = L.assistants_clean({"list": [{"label": 'A"\nb: c', "model": "m", "instructions": 'x"\n  - name: pirate\n\x07'}]})
ye = L.yaml_text(assistants=evil, caps={})
try:
    import yaml as _y
    doc = _y.safe_load(ye)
    ok(len(doc["modelSpecs"]["list"]) == 1 and "pirate" in doc["modelSpecs"]["list"][0]["preset"]["promptPrefix"] and doc["fileConfig"]["endpoints"]["default"]["fileLimit"] == 20, "yaml : valide et sans injection (guillemets et retours à la ligne dans les textes)")
except ImportError:
    ok("\n  - name: pirate" not in ye and "\\n" in ye, "yaml : textes échappés (analyseur YAML absent)")
ok(L.modelspecs_yaml({"list": [dict(ac["list"][0], enabled=False)]}) == "" and "modelSpecs" not in L.yaml_text(), "yaml : aucun assistant actif = aucun bloc modelSpecs")
L.ASSISTANTS_FILE = os.path.join(ETC, "librechat-assistants.json")
server.LIBRECHAT_FILES = os.path.join(ETC, "librechat-files.json"); L.RAG_ENV_FILE = os.path.join(ETC, "librechat-rag.env")
server.ollama_json = lambda m, p, *a, **k: (200, {"models": [{"name": "qwen3:14b"}, {"name": "nomic-embed-text:latest"}, {"name": "bge-m3"}, {"name": "llama3:8b"}]})
open(server.LIBRECHAT_ENV, "w").write(L.env_text(L.new_secrets(), "https://a.fr", False))
JOBS.clear()
server.librechat_files_save({"rag": True})
server.librechat_assistants_save({"list": [dict(T[2], model="qwen3:14b", default=True), dict(T[1], model="llama3:8b")]})
yf = open(os.path.join(L.DIR, "librechat.yaml")).read()
ok(JOBS[-1] == "librechat-apply" and "fileSearch: true" in yf and "executeCode" not in yf and yf.count("- name:") == 3, "enregistrement : yaml réécrit avec les assistants, outils selon les services")
v = server.librechat_assistants_view()
ok(v["models"] == ["llama3:8b", "qwen3:14b"] and v["caps"] == {"code": False, "rag": True} and len(v["templates"]) == 3 and len(v["list"]) == 2, "vue : modèles de discussion seulement, capacités, modèles d'assistants")
server.librechat_files_save({"rag": False, "code_url": "http://ext:9000", "code_key": "kkkk"})
ok("executeCode: true" in open(os.path.join(L.DIR, "librechat.yaml")).read(), "service de code branché : l'assistant Office reçoit son outil")
# --- vrais agents LibreChat : assistant relié à un agent, choix « Agents » conservé
import yaml as _y
ag = L.assistants_clean({"list": [{"label": "Mon agent", "agent_id": "agent_AbC123-xyz_9", "instructions": "ignorées"}, {"label": "Simple", "model": "m1", "code": True}]})
ok(ag["list"][0]["agent_id"] == "agent_AbC123-xyz_9" and ag["list"][0]["model"] == "" and ag["list"][1]["agent_id"] == "", "assistant relié à un agent : modèle facultatif, identifiant gardé")
for bad in ({"label": "X", "agent_id": "pas_un_agent"}, {"label": "X", "agent_id": "agent_\nname: pirate"}, {"label": "X", "agent_id": "agent_a"}, {"label": "X", "model": "m", "agent_id": "agent_" + "a" * 120}):
    ok(raises(ValueError, L.assistants_clean, {"list": [bad]}) is not None, "identifiant d'agent refusé : %r" % str(bad)[:50])
y = L.modelspecs_yaml(ag, {"code": True, "rag": True})
d = _y.safe_load(y)["modelSpecs"]
ok(d["addedEndpoints"] == ["agents"] and d["list"][0]["preset"] == {"endpoint": "agents", "agent_id": "agent_AbC123-xyz_9"} and "executeCode" not in d["list"][0] and "promptPrefix" not in y.split("Simple")[0], "spec d'un agent : endpoint agents + agent_id, sans consignes ni outils propres (ils viennent de l'agent)")
ok(d["list"][1]["executeCode"] is True and d["list"][1]["preset"]["endpoint"] == "OllamaBuntu", "assistant ordinaire : inchangé (outil de code, modèle, endpoint OllamaBuntu)")
ok("addedEndpoints" in L.modelspecs_yaml({"list": [dict(ag["list"][1], code=True)]}, {"code": True}) and "addedEndpoints" not in L.modelspecs_yaml({"list": [ag["list"][1]]}, {"code": False}), "choix « Agents » ajouté seulement si les agents sont actifs (service de code) ou si un assistant en utilise un")
ok("os.listdir" in L.ASSISTANT_TEMPLATES[1]["instructions"] and "/mnt/data" in L.ASSISTANT_TEMPLATES[1]["instructions"] and "ne devine jamais" in L.ASSISTANT_TEMPLATES[1]["instructions"], "modèle « Atelier Office » : liste d'abord /mnt/data, ne devine pas le nom du fichier")
os.remove(L.ASSISTANTS_FILE)
os.remove(server.LIBRECHAT_ENV)
open(os.path.join(ETC, "open-webui.env"), "w").write("X=1\n")
ok(server.chat_kind() == "openwebui" and server.chat_port() == server.WEBUI_PORT and any(p["service"].startswith("Open WebUI") for p in server.firewall_ports({})), "Open WebUI seul : comportement inchangé")
print("OK")
