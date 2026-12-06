#!/usr/bin/env python3
"""Recherche et quantifications Hugging Face contre un faux serveur local (aucun accès Internet)."""
import http.server, json, os, sys, threading
sys.dont_write_bytecode = True
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m))
    if not c: sys.exit(1)
LIST = [{"id": "bart/Llama-3.2-3B-GGUF", "downloads": 900, "likes": 3, "tags": ["gguf"]},
        {"id": "x/Llama-3.2-3B-abliterated-GGUF", "downloads": 500, "likes": 1, "tags": ["gguf"]},
        {"id": "y/Llama-3.2-Uncensored-GGUF", "downloads": 100, "likes": 0, "tags": ["gguf"]},
        {"id": "z/gated-Llama", "downloads": 50, "gated": "auto", "tags": []}]
INFO = {"id": "bart/Llama-3.2-3B-GGUF", "tags": ["gguf"], "siblings": [
    {"rfilename": "Llama-3.2-3B-Q4_K_M.gguf", "size": 2000}, {"rfilename": "Llama-3.2-3B-Q8_0.gguf", "size": 3400},
    {"rfilename": "Llama-3.2-3B-IQ3_XS.gguf", "size": 1300}, {"rfilename": "mmproj-F16.gguf", "size": 5}, {"rfilename": "README.md", "size": 1},
    {"rfilename": "big-Q6_K-00001-of-00002.gguf", "size": 10}, {"rfilename": "big-Q6_K-00002-of-00002.gguf", "size": 7}]}
ST = {"id": "Org/Llama-3.2-3B", "tags": ["safetensors"], "siblings": [{"rfilename": "model-00001-of-00002.safetensors", "size": 4000}, {"rfilename": "config.json", "size": 1}]}
SUB = {"id": "uns/Big-GGUF", "tags": ["gguf"], "siblings": [
    {"rfilename": "UD-IQ2_XS/Qwen-UD-IQ2_XS-00002-of-00002.gguf", "size": 90},
    {"rfilename": "UD-IQ2_XS/Qwen-UD-IQ2_XS-00001-of-00002.gguf", "size": 110},
    {"rfilename": "mmproj-F16.gguf", "size": 5}, {"rfilename": "README.md", "size": 1}]}
EMPTY = {"id": "Org/Zzz-Modele", "tags": [], "siblings": [{"rfilename": "README.md", "size": 1}]}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/api/models?"): body, code = LIST, 200
        elif self.path.startswith("/api/models/bart/Llama-3.2-3B-GGUF"): body, code = INFO, 200
        elif self.path.startswith("/api/models/Org/Llama-3.2-3B"): body, code = ST, 200
        elif self.path.startswith("/api/models/uns/Big-GGUF"): body, code = SUB, 200
        elif self.path.startswith("/api/models/Org/Zzz-Modele"): body, code = EMPTY, 200
        else: body, code = {}, 404
        raw = json.dumps(body).encode(); self.send_response(code); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["OB_HF"] = "http://127.0.0.1:%d" % srv.server_port
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu", "admin"))
import server
ids = lambda r: [m["id"] for m in r["models"]]
r = server.hf_search("llama", "standard"); ok(ids(r) == ["bart/Llama-3.2-3B-GGUF"], "standard : versions sans censure et dépôts à accès restreint masqués")
r = server.hf_search("llama", "all"); ok(len(ids(r)) == 3 and [m["uncensored"] for m in r["models"]] == [False, True, True], "toutes : les versions sans censure apparaissent, signalées")
r = server.hf_search("llama", "uncensored"); ok(sorted(ids(r)) == ["x/Llama-3.2-3B-abliterated-GGUF", "y/Llama-3.2-Uncensored-GGUF"], "sans censure seulement")
try: server.hf_search("a;rm -rf", "standard"); ok(False, "recherche invalide refusée")
except ValueError: ok(True, "recherche avec caractères interdits refusée")
f = server.hf_files("bart/Llama-3.2-3B-GGUF"); q = {x["quant"]: x for x in f["quants"]}
ok(sorted(q) == ["IQ3_XS", "Q4_K_M", "Q6_K", "Q8_0"], "quantifications détectées, mmproj et README ignorés")
ok(q["Q6_K"]["size"] == 17 and q["Q6_K"]["files"] == 2, "fichier en plusieurs parties : tailles additionnées")
ok([x["size"] for x in f["quants"]] == sorted(x["size"] for x in f["quants"]), "triées par taille")
for bad in ("../etc/passwd", "a/b/c", "x", ""):
    try: server.hf_files(bad); ok(False, "nom invalide refusé : %r" % bad)
    except ValueError: ok(True, "nom invalide refusé : %r" % bad)
f = server.hf_files("Org/Llama-3.2-3B")
ok(f["quants"] == [] and f["safetensors"] is True and [a["id"] for a in f["alternatives"]] == ["bart/Llama-3.2-3B-GGUF"] and f["alternatives"][0]["downloads"] == 900, "dépôt d'origine (safetensors) sans GGUF : signalé, avec les versions GGUF du même modèle proposées")
f = server.hf_files("Org/Zzz-Modele"); ok(f["quants"] == [] and f["safetensors"] is False and f["alternatives"] == [], "dépôt sans GGUF ni poids reconnus : aucune proposition inventée")
ok("alternatives" not in server.hf_files("bart/Llama-3.2-3B-GGUF"), "dépôt GGUF : pas de proposition")
ok(server.hf_gguf_alternatives("bart/Llama-3.2-3B-GGUF") == [] and server.hf_gguf_alternatives("o/ab") == [], "le dépôt lui-même n'est jamais proposé ; nom trop court : rien")
try: server.hf_files("nobody/none"); ok(False, "dépôt inconnu")
except ValueError as e: ok("introuvable" in str(e), "dépôt inconnu : message clair")

# --- déploiement d'un GGUF découpé (sharded) : liste ordonnée des morceaux + script d'import
si = server.hf_shard_info("bart/Llama-3.2-3B-GGUF", "Q6_K")
ok(si["files"] == ["big-Q6_K-00001-of-00002.gguf", "big-Q6_K-00002-of-00002.gguf"] and si["size"] == 17 and si["sharded"] is True,
   "GGUF découpé : les morceaux sont listés dans l'ordre, taille additionnée")
ok(server.hf_shard_info("bart/Llama-3.2-3B-GGUF", "Q4_K_M")["sharded"] is False, "quantification en un seul fichier : non découpée")
for bad in ("q6_k; rm -rf", "", "LATEST"):
    try: server.hf_shard_info("bart/Llama-3.2-3B-GGUF", bad); ok(False, "quant invalide refusé : %r" % bad)
    except ValueError: ok(True, "quant invalide refusé : %r" % bad)
try: server.hf_shard_info("bart/Llama-3.2-3B-GGUF", "Q3_K_XXL"); ok(False, "quant absent refusé")
except ValueError as e: ok("introuvable" in str(e), "quantification absente du dépôt : message clair")
sc = server.hf_sharded_script(si, "hf.co/bart/Llama-3.2-3B-GGUF:Q6_K")
ok(sc.count("curl -fL") == 2 and "big-Q6_K-00001-of-00002.gguf" in sc and "big-Q6_K-00002-of-00002.gguf" in sc, "script : un téléchargement par morceau")
ok("ollama create 'hf.co/bart/Llama-3.2-3B-GGUF:Q6_K'" in sc and "FROM %s\\n' \"$tmp/big-Q6_K-00001-of-00002.gguf\"" in sc, "script : import via ollama create, FROM le 1er morceau")
ok("espace disque insuffisant" in sc and "resolve/main/" in sc, "script : contrôle d'espace disque et URL Hugging Face")
ok(";" not in sc.split("ollama create")[1].split("\n")[0] and "`" not in sc, "script : nom cible entre apostrophes, pas d'injection")
# noms de fichiers ou cible malveillants refusés
try: server.hf_sharded_script({"repo": "a/b", "quant": "Q4_K_M", "files": ["x; rm -rf /.gguf"], "size": 1, "sharded": False, "mmproj": None}, "a/b:Q4_K_M"); ok(False, "nom de fichier malveillant refusé")
except ValueError: ok(True, "nom de fichier malveillant refusé")
try: server.hf_sharded_script(si, "bad name'; rm"); ok(False, "nom cible malveillant refusé")
except ValueError: ok(True, "nom cible malveillant refusé")
# dépôt qui range la quantification dans un sous-dossier (unsloth) : chemins complets gardés, morceaux ordonnés
su = server.hf_shard_info("uns/Big-GGUF", "IQ2_XS")
ok(su["files"] == ["UD-IQ2_XS/Qwen-UD-IQ2_XS-00001-of-00002.gguf", "UD-IQ2_XS/Qwen-UD-IQ2_XS-00002-of-00002.gguf"] and su["sharded"] is True and su["size"] == 200,
   "quantification en sous-dossier : morceaux trouvés, chemins complets, ordre correct")
ssc = server.hf_sharded_script(su, "hf.co/uns/Big-GGUF:IQ2_XS")
ok("resolve/main/UD-IQ2_XS/Qwen-UD-IQ2_XS-00001-of-00002.gguf" in ssc, "script : l'URL garde le sous-dossier")
ok('-o "$tmp/Qwen-UD-IQ2_XS-00001-of-00002.gguf"' in ssc and '"$tmp/Qwen-UD-IQ2_XS-00001-of-00002.gguf" > "$tmp/Modelfile"' in ssc,
   "script : fichiers à plat dans le dossier temporaire (nom de base), FROM le 1er morceau")

# --- magasin GGUF local pour le moteur llama.cpp : téléchargement direct, SANS ollama create (architectures qu'Ollama ne sait pas importer)
import shutil as _sh, tempfile as _tf
server.GGUF_STORE = _tf.mkdtemp()
ok(server.gguf_slug("unsloth/Qwen3.6-35B-A3B-GGUF", "IQ2_XS", set()) == "qwen3-6-35b-a3b-gguf-iq2-xs", "identifiant local dérivé du dépôt et de la quantification")
ok(server.gguf_slug("a/B", "Q4_K_M", {"b-q4-k-m"}) == "b-q4-k-m-2", "identifiant local : rendu unique")
lsc = server.hf_local_script(su, "q36-iq2-xs")
ok(lsc.count("curl -fL") == 2 and "ollama create" not in lsc and "Modelfile" not in lsc, "script local : un téléchargement par morceau, JAMAIS ollama create (pas de crash d'import)")
ok("resolve/main/UD-IQ2_XS/Qwen-UD-IQ2_XS-00001-of-00002.gguf" in lsc and '-o "$tmp/Qwen-UD-IQ2_XS-00001-of-00002.gguf"' in lsc, "script local : URL avec sous-dossier, fichiers à plat")
ok('mv "$tmp" "$dest"' in lsc and 'dest="$store/q36-iq2-xs"' in lsc and 'rm -rf "$dest"' in lsc, "script local : écriture atomique (dossier temporaire puis renommage)")
ok('"$tmp/meta.json"' in lsc and '"repo": "uns/Big-GGUF"' in lsc and '"quant": "IQ2_XS"' in lsc, "script local : métadonnées écrites (dépôt, quantification)")
ok("espace disque insuffisant" in lsc and "set -e" in lsc, "script local : contrôle d'espace disque")
try: server.hf_local_script(su, "MAJ"); ok(False, "identifiant local invalide refusé")
except ValueError: ok(True, "identifiant local invalide refusé")
try: server.hf_local_script({"repo": "a/b", "quant": "Q4_K_M", "files": ["bad; rm.gguf"], "size": 1, "sharded": False, "mmproj": None}, "x"); ok(False, "nom de fichier malveillant refusé")
except ValueError: ok(True, "nom de fichier local malveillant refusé")
# magasin peuplé à la main (ce que le script produit) : liste, métadonnées, suppression
_md = os.path.join(server.GGUF_STORE, "q36-iq2-xs"); os.makedirs(_md)
for _n in ["M-00001-of-00002.gguf", "M-00002-of-00002.gguf"]: open(os.path.join(_md, _n), "wb").write(b"z" * 50)
json.dump({"repo": "uns/Big-GGUF", "quant": "IQ2_XS", "size": 200, "files": 2, "first": "M-00001-of-00002.gguf", "sharded": True}, open(os.path.join(_md, "meta.json"), "w"))
server.engines_load = lambda: ([], True)   # aucun moteur pour l'instant
lst = server.gguf_local_list()
ok(len(lst) == 1 and lst[0]["slug"] == "q36-iq2-xs" and lst[0]["repo"] == "uns/Big-GGUF" and lst[0]["size"] == 100 and lst[0]["files"] == 2 and lst[0]["ready"] is True and lst[0]["engines"] == [], "magasin listé : taille réelle, prêt, aucun moteur")
server.engines_load = lambda: ([{"id": "m1", "source": "local", "model": "q36-iq2-xs"}], True)
ok(server.gguf_local_list()[0]["engines"] == ["m1"], "GGUF servi par un moteur : signalé dans la liste")
try: server.gguf_local_delete("q36-iq2-xs"); ok(False, "suppression refusée tant qu'un moteur l'utilise")
except ValueError as e: ok("moteur" in str(e), "suppression refusée tant qu'un moteur l'utilise")
server.engines_load = lambda: ([], True)
server.gguf_local_delete("q36-iq2-xs")
ok(not os.path.isdir(_md) and server.gguf_local_list() == [], "suppression : dossier retiré du magasin")
try: server.gguf_local_delete("../etc"); ok(False, "suppression d'un identifiant piégé refusée")
except ValueError: ok(True, "suppression d'un identifiant piégé refusée")
_sh.rmtree(server.GGUF_STORE, ignore_errors=True)
# --- reprise et nouvelles tentatives : erreur DNS passagère (« Could not resolve host ») sur le 2e morceau, puis relance
ok("--retry-all-errors" in lsc and "-C -" in lsc and 'trap' not in lsc and '.part-q36-iq2-xs' in lsc, "script local : toutes les erreurs retentées (DNS compris), reprise « -C - », dossier partiel conservé à l'échec")
ok("--retry-all-errors" in ssc and "-C -" in ssc and 'trap' not in ssc and "/var/tmp/ob-gguf-" in ssc, "script d'import : mêmes garanties de reprise")
import subprocess as _sp, stat as _st
_bin = _tf.mkdtemp(); _cnt = os.path.join(_bin, "calls.log"); _once = os.path.join(_bin, "failed-once")
_shim = os.path.join(_bin, "curl")
open(_shim, "w").write("""#!/bin/bash
out=""; url=""
while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; -*) shift;; *) url="$1"; shift;; esac; done
echo "$url" >> %s
if [[ "$url" == *-00002-of-* && ! -f %s ]]; then touch %s; echo "curl: (6) Could not resolve host: us.aws.cdn.hf.co" >&2; exit 6; fi
printf 'DATA' > "$out"
""" % (_cnt, _once, _once))
os.chmod(_shim, os.stat(_shim).st_mode | _st.S_IEXEC)
server.GGUF_STORE = _tf.mkdtemp()
_script = server.hf_local_script(su, "q36-iq2-xs")
_env = dict(os.environ, PATH=_bin + ":" + os.environ["PATH"])
_r1 = _sp.run(["bash", "-c", _script], capture_output=True, text=True, env=_env)
_part = os.path.join(server.GGUF_STORE, ".part-q36-iq2-xs")
ok(_r1.returncode != 0 and "ERREUR" in _r1.stdout and "Could not resolve host" in _r1.stdout and "autorisez" in _r1.stdout, "échec réseau : arrêt avec un message clair (ERREUR, DNS, quoi autoriser)")
ok(os.path.isfile(os.path.join(_part, "Qwen-UD-IQ2_XS-00001-of-00002.gguf.ok")) and not os.path.isdir(os.path.join(server.GGUF_STORE, "q36-iq2-xs")), "le 1er morceau reçu est conservé, le modèle n'est pas publié à moitié")
_calls1 = len(open(_cnt).read().split())
_r2 = _sp.run(["bash", "-c", _script], capture_output=True, text=True, env=_env)
_calls2 = len(open(_cnt).read().split()) - _calls1
ok(_r2.returncode == 0 and _calls2 == 1 and "déjà reçu" in _r2.stdout, "relance : le 1er morceau n'est pas retéléchargé (1 seule requête), le 2e passe")
_dest = os.path.join(server.GGUF_STORE, "q36-iq2-xs")
ok(sorted(os.listdir(_dest)) == ["Qwen-UD-IQ2_XS-00001-of-00002.gguf", "Qwen-UD-IQ2_XS-00002-of-00002.gguf", "meta.json"] and not os.path.exists(_part), "modèle publié : 2 morceaux + meta.json, plus de marqueurs ni de dossier partiel")
_sh.rmtree(server.GGUF_STORE, ignore_errors=True)

# --- import Ollama qui plante (architecture trop récente) : les fichiers déjà reçus basculent dans le magasin local, sans retéléchargement
ok("|| create_failed=1" in ssc and "mv \"$tmp\" \"$dest\"" in ssc and "GGUF local" in ssc, "script d'import : si ollama create échoue, bascule vers le magasin GGUF local")
if os.path.exists("/usr/local/bin/ollama"):
    ok(True, "ollama présent sur cette machine : exécution de la bascule ignorée")
else:
    server.GGUF_STORE = _tf.mkdtemp(); _mdir = _tf.mkdtemp(); os.makedirs(os.path.join(_mdir, "models")); server.MODELS_DIR = os.path.join(_mdir, "models")
    _scr = server.hf_sharded_script(su, "hf.co/uns/Big-GGUF:IQ2_XS")
    _once2 = os.path.join(_bin, "failed-once")
    if os.path.exists(_once2): os.remove(_once2)
    _r3 = _sp.run(["bash", "-c", _scr], capture_output=True, text=True, env=_env)
    _slug = server.gguf_slug("uns/Big-GGUF", "IQ2_XS", set())
    _d3 = os.path.join(server.GGUF_STORE, _slug)
    # le faux curl échoue une fois sur le 2e morceau : première exécution = échec réseau ; seconde = import, qui échoue (pas d'ollama) -> bascule
    ok(_r3.returncode != 0 and "Could not resolve host" in _r3.stdout, "import : échec réseau sur le 2e morceau d'abord (reprise possible)")
    _r4 = _sp.run(["bash", "-c", _scr], capture_output=True, text=True, env=_env)
    ok(_r4.returncode == 1 and "ERREUR : Ollama n'a pas pu importer" in _r4.stdout and "déjà reçu" in _r4.stdout, "import qui échoue : message clair, morceau déjà reçu non retéléchargé")
    ok(sorted(os.listdir(_d3)) == ["Qwen-UD-IQ2_XS-00001-of-00002.gguf", "Qwen-UD-IQ2_XS-00002-of-00002.gguf", "meta.json"], "fichiers rangés dans le magasin local avec leurs métadonnées")
    server.engines_load = lambda: ([], True)
    ok([g["slug"] for g in server.gguf_local_list()] == [_slug] and server.gguf_local_list()[0]["ready"], "le GGUF apparaît dans la liste, prêt pour « Créer un moteur »")
    _sh.rmtree(server.GGUF_STORE, ignore_errors=True); _sh.rmtree(_mdir, ignore_errors=True)
_sh.rmtree(_bin, ignore_errors=True)
print("%d contrôles réussis" % n)
