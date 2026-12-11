#!/usr/bin/env python3
"""Open Terminal pour Open WebUI : réglages, connexion d'administration, script de déploiement (faux docker), routes de la console."""
import json, os, re, subprocess, sys, tempfile
sys.dont_write_bytecode = True
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
LIB = os.path.join(ROOT, "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
tmp = tempfile.mkdtemp()
os.environ["OB_TERMINAL_ENV"] = os.path.join(tmp, "open-terminal.env")
os.environ["OB_WEBUI_TERMINAL_ENV"] = os.path.join(tmp, "open-webui-terminal.env")
sys.path.insert(0, os.path.join(LIB, "admin"))
sys.path.insert(0, LIB)
import webui_terminal as T
import server
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
def raises(exc, f, *a, **k):
    try: f(*a, **k)
    except exc as e: return str(e)
    return None

# ---- réglages
conf, key = T.load("")
ok(conf == T.DEFAULT and key == "", "sans fichier : réglages par défaut, pas de clé")
conf, key = T.load("API_KEY=%s\nNETWORK=internet\nACCESS=admins\nMEMORY=8g\nCPUS=4\nUPLOADS=0\n" % ("a" * 64))
ok(conf == {"network": "internet", "access": "admins", "memory": "8g", "cpus": 4, "uploads": False} and key == "a" * 64, "fichier relu")
conf, key = T.load("API_KEY=pas-une-cle\nNETWORK=partout\nMEMORY=99g\nCPUS=0\n")
ok(conf == T.DEFAULT and key == "", "valeurs inconnues : remplacées par les valeurs par défaut, clé invalide ignorée")
for bad in ({"network": "tout"}, {"access": "root"}, {"memory": "1t"}, {"cpus": 0}, {"cpus": 9}, {"cpus": True}, {"cpus": "2; rm"}):
    ok(raises(ValueError, T.clean, bad) is not None, "réglage refusé : %s" % bad)
c = T.clean({"network": "none", "cpus": "3"}, dict(T.DEFAULT, memory="6g"))
ok(c == {"network": "none", "access": "all", "memory": "6g", "cpus": 3, "uploads": True}, "champs absents : valeur actuelle conservée")
k = T.new_key()
ok(re.fullmatch(r"[0-9a-f]{64}", k) and T.new_key() != k, "clé d'API aléatoire")
txt = T.env_text(c, k)
ok(T.load(txt) == (c, k), "fichier du conteneur : relu à l'identique")
ok(raises(ValueError, T.env_text, c, "x\nNETWORK=internet") is not None, "clé piégée (saut de ligne) refusée")
cn = T.connection(T.DEFAULT, k)
ok(cn["url"] == "http://127.0.0.1:8003" and cn["key"] == k and cn["auth_type"] == "bearer" and cn["id"] == "ollamabuntu", "connexion : adresse locale, clé, type")
ok(cn["config"]["access_grants"] == [{"principal_type": "user", "principal_id": "*", "permission": "read"}] and cn["config"]["chat_uploads"] == "filesystem", "tous les utilisateurs ; fichiers joints copiés dans l'espace de travail")
cn = T.connection(dict(T.DEFAULT, access="admins", uploads=False), k)
ok(cn["config"] == {"access_grants": []}, "administrateurs seulement : aucune autorisation (Open WebUI réserve alors la connexion aux administrateurs)")
line = T.webui_env_text(T.DEFAULT, k).splitlines()[-1]
ok(line.startswith("MACHINE_CONNECTIONS=") and json.loads(line.split("=", 1)[1])[0]["key"] == k and "\n" not in line, "Open WebUI : une ligne MACHINE_CONNECTIONS en JSON")
ok("key" not in json.dumps(T.view(T.DEFAULT)) and set(T.view(T.DEFAULT)) == set(T.DEFAULT), "vue de la console : jamais la clé")

# ---- script : faux docker, faux curl
bindir, state, log = os.path.join(tmp, "bin"), os.path.join(tmp, "state"), os.path.join(tmp, "docker.log")
os.makedirs(bindir); os.makedirs(state)
def fake(name, body):
    p = os.path.join(bindir, name); open(p, "w").write("#!/bin/bash\n" + body); os.chmod(p, 0o755)
fake("docker", r'''
echo "docker $*" >> "$FAKE_LOG"
S="$FAKE_STATE"
case "$1" in
  inspect) exit 1 ;;
  run) for a in "$@"; do [[ $a == --name ]] && grab=1 && continue; [[ -n ${grab:-} ]] && { echo running > "$S/$a"; grab=; }; done ;;
  rm) for a in "$@"; do [[ $a != rm && $a != -f ]] && rm -f "$S/$a"; done ;;
  logs) echo "journal factice" ;;
esac
exit 0''')
fake("curl", 'echo "curl $*" >> "$FAKE_LOG"; [[ -n ${FAKE_CURL_FAIL:-} ]] && exit 22; exit 0')
fake("systemctl", "exit 0")
fake("sleep", "exit 0")
def prep(name):
    sh = open(os.path.join(LIB, name), encoding="utf-8").read()
    sh = re.sub(r"^export PATH=.*$", "export PATH=%s:/usr/bin:/bin" % bindir, sh, count=1, flags=re.M)
    p = os.path.join(tmp, name); open(p, "w").write(sh); return p
script = prep("open-terminal.sh")
envf, tdir = os.environ["OB_TERMINAL_ENV"], os.path.join(tmp, "term")
E = dict(os.environ, FAKE_LOG=log, FAKE_STATE=state, OB_TERMINAL_DIR=tdir, OB_TERMINAL_MIN_FREE_KB="0")
def sh_run(*args, **kw):
    open(log, "w").close()
    r = subprocess.run(["/bin/bash", script] + list(args), env=dict(E, **kw), capture_output=True, text=True, timeout=60)
    return r, open(log).read()
def the_run(l): return [x for x in l.splitlines() if x.startswith("docker run")][0]

r, _ = sh_run("install")
ok(r.returncode != 0 and "configuration absente" in r.stdout, "sans configuration : refus clair")
open(envf, "w").write(T.env_text(T.DEFAULT, k))
r, l = sh_run("install")
ok(r.returncode == 0, "install : terminé sans erreur : " + (r.stderr or r.stdout)[-300:])
rl = the_run(l)
ok("-p 127.0.0.1:8003:8000" in rl and "--network ob-term" in rl and "--network host" not in rl, "publié seulement sur 127.0.0.1, réseau Docker privé (pas le réseau de l'hôte)")
ok("--memory 4g --memory-swap 4g --cpus 2" in rl and "--pids-limit" in rl and "--restart always" in rl, "plafonds de mémoire, processeurs et processus ; redémarrage automatique")
ok("OPEN_TERMINAL_MULTI_USER=true" in rl and "OPEN_TERMINAL_API_KEY=" + k in rl and "OPEN_TERMINAL_ENABLE_AGENTS=false" in rl, "un compte par utilisateur, clé, agents de code tiers désactivés")
ok("--cap-add NET_ADMIN" in rl and "OPEN_TERMINAL_ALLOWED_DOMAINS=pypi.org," in rl and "github.com" in rl, "réseau par défaut : liste blanche (dépôts de paquets, GitHub) appliquée dans le conteneur")
ok("--privileged" not in rl and "docker.sock" not in rl and "SYS_ADMIN" not in rl, "ni mode privilégié, ni socket Docker, ni SYS_ADMIN")
ok("-v %s/home:/home" % tdir in rl and os.path.isdir(os.path.join(tdir, "home")), "espaces de travail persistants")
ok("docker pull ghcr.io/open-webui/open-terminal:latest" in l and "curl -fsS http://127.0.0.1:8003/health" in l, "image officielle téléchargée ; attente de /health")
open(envf, "w").write(T.env_text(dict(T.DEFAULT, network="none", memory="8g", cpus=3), k))
r, l = sh_run("apply"); rl = the_run(l)
ok(r.returncode == 0 and "--cap-add NET_ADMIN" in rl and re.search(r"OPEN_TERMINAL_ALLOWED_DOMAINS= ", rl) and "--memory 8g" in rl and "--cpus 3" in rl and "docker pull" not in l, "apply : aucune sortie réseau, nouveaux plafonds, sans retélécharger")
open(envf, "w").write(T.env_text(dict(T.DEFAULT, network="internet"), k))
r, l = sh_run("apply"); rl = the_run(l)
ok("NET_ADMIN" not in rl and "ALLOWED_DOMAINS" not in rl, "Internet complet : pas de filtrage")
open(envf, "w").write("API_KEY=x\n")
r, l = sh_run("apply")
ok(r.returncode != 0 and "clé d'API" in r.stdout and "docker run" not in l, "clé invalide : rien n'est lancé")
open(envf, "w").write(T.env_text(T.DEFAULT, k))
r, l = sh_run("apply", FAKE_CURL_FAIL="1")
ok(r.returncode != 0 and "ne répond pas" in r.stdout and "docker logs" in l, "service muet : échec et journal affiché")
r, l = sh_run("remove")
ok(r.returncode == 0 and "docker rm -f ob-terminal" in l and os.path.isdir(os.path.join(tdir, "home")) and os.path.exists(envf), "remove : conteneur supprimé, fichiers et réglages gardés")
r, l = sh_run("purge")
ok(r.returncode == 0 and not os.path.exists(tdir) and not os.path.exists(envf), "purge : espaces de travail et réglages supprimés")
ok(sh_run("nimporte")[0].returncode == 2, "action inconnue : usage")

# ---- Open WebUI : la connexion est passée au conteneur quand elle existe
wscript = prep("open-webui.sh")
wenv, tenv = os.path.join(tmp, "open-webui.env"), os.environ["OB_WEBUI_TERMINAL_ENV"]
open(wenv, "w").write("WEBUI_ADMIN_EMAIL=a@x.fr\n")
WE = dict(E, OB_WEBUI_ENV=wenv, OB_SEARXNG_DIR=os.path.join(tmp, "searx"), OB_WEBUI_SEARCH_ENV=os.path.join(tmp, "search.env"), OB_WEBUI_MIN_FREE_KB="0")
def w_run(*args):
    open(log, "w").close()
    r = subprocess.run(["/bin/bash", wscript] + list(args), env=WE, capture_output=True, text=True, timeout=60)
    return r, [x for x in open(log).read().splitlines() if x.startswith("docker run") and "--name open-webui" in x]
r, runs = w_run("apply-terminal")
ok(r.returncode == 0 and runs and "--env-file " + tenv not in runs[0], "apply-terminal sans connexion : Open WebUI recréé sans elle")
open(tenv, "w").write(T.webui_env_text(T.DEFAULT, k))
r, runs = w_run("apply-terminal")
ok(r.returncode == 0 and "--env-file " + tenv in runs[0], "apply-terminal : connexion transmise à Open WebUI")
r, runs = w_run("apply-url")
ok("--env-file " + tenv in runs[0], "toute recréation d'Open WebUI garde la connexion")

# ---- console
server.ETC = tmp
jobs = []
server.start_job = lambda kind, script=None: jobs.append(kind) or "job-" + kind
server.run = lambda cmd, timeout=10, **kw: ""
for f in (envf, tenv, wenv):
    if os.path.exists(f): os.remove(f)
v = server.terminal_view()
ok(not v["deployed"] and not v["available"] and "Open WebUI" in v["reason"] and v["memory_options"] == list(T.MEMORY), "Open WebUI absent : déploiement indisponible, raison donnée")
ok(raises(LookupError, server.terminal_save, {}, True) is not None and not jobs, "déploiement refusé sans Open WebUI")
ok(raises(LookupError, server.terminal_save, {}) is not None, "réglage refusé avant déploiement")
open(wenv, "w").write("WEBUI_ADMIN_EMAIL=a@x.fr\n")
ok(server.terminal_save({"network": "packages", "access": "admins", "memory": "3g", "cpus": 1}, True) == "job-terminal-install" and jobs == ["terminal-install"], "déploiement : tâche lancée")
conf, key1 = T.load(open(envf).read())
ok(conf["access"] == "admins" and conf["memory"] == "3g" and re.fullmatch(r"[0-9a-f]{64}", key1) and oct(os.stat(envf).st_mode & 0o777) == "0o600" and oct(os.stat(tenv).st_mode & 0o777) == "0o600", "réglages et clé écrits, fichiers en 0600")
ok(json.loads(open(tenv).read().splitlines()[-1].split("=", 1)[1])[0]["key"] == key1, "même clé des deux côtés")
ok(server.terminal_save({"access": "all"}) == "job-terminal-apply" and T.load(open(envf).read())[1] == key1 and T.load(open(envf).read())[0]["memory"] == "3g", "réglage : clé conservée, autres champs gardés, tâche d'application")
ok(raises(ValueError, server.terminal_save, {"network": "x"}) is not None and len(jobs) == 2, "réglage invalide : rien n'est lancé")
v = server.terminal_view()
ok(v["deployed"] and v["available"] and v["config"]["access"] == "all" and key1 not in json.dumps(v), "vue : déployé, jamais la clé")
server.terminal_unlink()
ok(not os.path.exists(tenv) and os.path.exists(envf), "avant suppression : Open WebUI détaché, réglages gardés")
ok("/api/webui/terminal" in server.ADMIN_GET and all(k in server.JOBS for k in ("terminal-install", "terminal-apply", "terminal-update", "terminal-remove", "terminal-purge")), "route réservée aux administrateurs ; tâches déclarées")
ok(all("open-webui.sh apply-terminal" in server.JOBS[k][1] for k in ("terminal-install", "terminal-apply", "terminal-remove", "terminal-purge")), "chaque changement recrée Open WebUI avec (ou sans) la connexion")
open(os.path.join(tmp, "librechat.env"), "w").write("x=1\n")
ok("LibreChat" in (raises(ValueError, server.terminal_save, {}, True) or "") and not server.terminal_view()["available"], "LibreChat déployé : Open Terminal indisponible")
print("OK")
