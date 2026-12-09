#!/usr/bin/env python3
"""Moteur « strata » de bout en bout : le démon des moteurs (llama-engine.py) présente au routeur le service Strata, qui tourne hors de lui.
Un faux serveur compatible OpenAI (même /health que Strata : 200 une fois le modèle chargé) joue Strata. Vérifie : aucun processus lancé par
le démon, attente du service, traduction Ollama, nom du modèle retiré vers Strata, Ollama déchargé, arrêt côté démon sans arrêter Strata,
service tombé puis revenu, et la table du routeur (modèle listé avec la famille « strata »)."""
import http.client, http.server, importlib.util, json, os, socket, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
def free_port(lo, hi):
    for p in range(lo, hi):
        s = socket.socket()
        try: s.bind(("127.0.0.1", p)); s.close(); return p
        except OSError: s.close()
    raise SystemExit("aucun port libre")
PORT, BPORT = free_port(11650, 11699), free_port(11750, 11799)
OLL_PORT = free_port(21600, 21699)
LOG = os.path.join(tmp, "fake.log")
os.environ.update(OB_ROUTER_REQLOG=os.path.join(tmp, "requests.jsonl"), OB_ROUTER_USAGE=os.path.join(tmp, "usage.json"), OB_ROUTER_LIMITS=os.path.join(tmp, "limits.json"),
                  OB_ETC=ETC, OB_MODELS=os.path.join(tmp, "models"), OB_OLLAMA_MAIN="127.0.0.1:%d" % OLL_PORT, OB_ENGINE_TICK="0.1", OB_ENGINE_RETRY="0.3",
                  OB_ENGINE_START_TIMEOUT="2", FAKE_LOG=LOG)
spec = importlib.util.spec_from_file_location("llama_engine", os.path.join(LIB, "llama-engine.py")); E = importlib.util.module_from_spec(spec); sys.path.insert(0, LIB); spec.loader.exec_module(E)
import llamacpp as L
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
def log_lines():
    try: return [json.loads(l) for l in open(LOG) if l.strip()]
    except OSError: return []
NAME = "qwen3.6:35b-a3b"
cfg = L.config_clean({"id": "strata", "source": "strata", "model": NAME, "port": PORT, "backend_port": BPORT, "idle_min": 0, "start_timeout": 900, "unload_ollama": True,
                      "spec": "ngram", "extra": "--foo"})
ok(cfg["source"] == "strata" and cfg["spec"] == "" and cfg["extra"] == "", "réglages : source « strata » acceptée ; les options propres à llama-server sont ignorées")
json.dump({"engines": [cfg]}, open(os.path.join(ETC, "engines.json"), "w"))

OLL = {"loaded": ["llama3.2:3b"], "calls": []}
class FakeOllama(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def log_message(self, *a): pass
    def do_GET(self):
        out = {"models": [{"name": x, "model": x} for x in OLL["loaded"]]}
        raw = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"); OLL["calls"].append((self.path, b))
        if self.path == "/api/generate" and b.get("keep_alive") == 0 and b.get("model") in OLL["loaded"]: OLL["loaded"].remove(b["model"])
        raw = json.dumps({"relayed": self.path}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
oll = http.server.ThreadingHTTPServer(("127.0.0.1", OLL_PORT), FakeOllama); threading.Thread(target=oll.serve_forever, daemon=True).start()

E.ENGINE = E.Engine("strata")
srv = E.Server(("127.0.0.1", PORT), E.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
threading.Thread(target=E.ENGINE.watch, daemon=True).start()
def req(method, path, body=None, timeout=60):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers={"Content-Type": "application/json"})
    r = c.getresponse(); raw = r.read(); c.close()
    return r.status, raw
def status(): return json.loads(req("GET", "/engine/status")[1])
def chat(): return req("POST", "/api/chat", {"model": NAME, "messages": [{"role": "user", "content": "salut"}], "stream": False})
def start_strata():
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_llama_server.py"), "--port", str(BPORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    while time.time() - t0 < 10:
        try:
            c = http.client.HTTPConnection("127.0.0.1", BPORT, timeout=1); c.request("GET", "/health"); st = c.getresponse().status; c.close()
            if st == 200: return p
        except OSError: time.sleep(0.05)
    raise SystemExit("faux Strata pas prêt")

# --- service Strata arrêté : erreur claire, aucun processus lancé par le démon
t0 = time.time(); code, raw = chat()
ok(code == 503 and "Strata ne répond pas sur 127.0.0.1:%d" % BPORT in json.loads(raw)["error"] and time.time() - t0 < 6, "service Strata arrêté : 503 explicite (vérifier le service), après le délai d'attente")
ok(not log_lines(), "le démon ne lance aucun processus pour un moteur Strata")
ok(json.loads(req("GET", "/api/version")[1])["version"] == "strata (moteur OllamaBuntu)", "/api/version : moteur Strata")
tags = json.loads(req("GET", "/api/tags")[1])["models"]
ok(tags[0]["name"] == NAME and tags[0]["details"]["family"] == "strata", "/api/tags : le modèle présenté, famille « strata »")

# --- service démarré : réponse traduite, Ollama déchargé d'abord
fake = start_strata()
time.sleep(0.4)   # échec récent : le démon attend OB_ENGINE_RETRY avant une nouvelle tentative
code, raw = chat()
d = json.loads(raw)
ok(code == 200 and d["message"]["content"] == "Bonjour" and d["done"] is True and d["model"] == NAME, "service prêt : /api/chat traduit vers Strata et la réponse vers Ollama, sous le nom présenté")
ok(OLL["loaded"] == [] and any(c[0] == "/api/generate" and c[1] == {"model": "llama3.2:3b", "keep_alive": 0} for c in OLL["calls"]), "avant le premier envoi, les modèles chargés dans Ollama sont déchargés")
st = status()
ok(st["state"] == "ready" and st["pid"] is None and st["binary"] == "strata" and st["args"] == [], "état : prêt, aucun processus fils (Strata est un service à part)")
ok([l["kind"] for l in log_lines()].count("start") == 1, "un seul démarrage du faux Strata : le nôtre")

# --- API compatible OpenAI : le nom de l'appliance est retiré (Strata refuserait un nom de son catalogue qui n'est pas le modèle chargé)
code, raw = req("POST", "/v1/chat/completions", {"model": "qwen3.6-35b-a3b-ud-q6_k_xl", "messages": [{"role": "user", "content": "x"}]})
body = [l for l in log_lines() if l["kind"] == "request"][-1]["body"]
ok(code == 200 and "model" not in body and body["messages"] == [{"role": "user", "content": "x"}], "/v1/chat/completions relayé sans le champ « model »")

# --- arrêt demandé au démon : Strata continue (la carte reste à Strata), la demande suivante repart aussitôt
code, raw = req("POST", "/engine/stop", {})
ok(code == 200 and status()["state"] == "stopped" and fake.poll() is None, "arrêt côté démon : état « arrêté », le service Strata continue")
t0 = time.time(); code, raw = chat()
ok(code == 200 and time.time() - t0 < 2, "demande suivante : prêt aussitôt (Strata répondait déjà)")

# --- Strata tombe : constaté, puis erreur ; revenu : reprise
fake.terminate(); fake.wait(5)
E.ENGINE.proc._t = 0   # contrôle immédiat (sinon toutes les 5 s)
time.sleep(0.3)
code, raw = chat()
ok(code == 503 and "Strata ne répond pas" in json.loads(raw)["error"], "Strata arrêté pendant l'usage : constaté, erreur explicite")
fake = start_strata(); time.sleep(0.4)
code, raw = chat()
ok(code == 200, "Strata revenu : reprise sans redémarrer le démon")
fake.terminate(); fake.wait(5)

# --- table du routeur : le modèle présenté va au démon Strata, listé avec sa famille
sys.argv = ["router.py"]
rspec = importlib.util.spec_from_file_location("router_mod", os.path.join(LIB, "router.py")); R = importlib.util.module_from_spec(rspec); rspec.loader.exec_module(R)
R.ENGINES_FILE = os.path.join(ETC, "engines.json"); R.POOLS_FILE = os.path.join(ETC, "pools.json")
table, pools = R.routes()
ok(table.get(R.norm(NAME)) == "127.0.0.1:%d" % PORT, "routeur : « %s » est envoyé au démon Strata" % NAME)
ok(R.engine_tags()[0]["details"]["family"] == "strata", "routeur : modèle listé avec la famille « strata » (/api/tags, /v1/models)")
print("OK")
