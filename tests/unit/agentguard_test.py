#!/usr/bin/env python3
"""Garde-fou des agents : échantillonnage par défaut par modèle et note anti-boucle (module pur, routeur de bout en bout, console)."""
import http.client, http.server, json, os, sys, tempfile, threading, time
sys.dont_write_bytecode = True
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
os.environ.update(OB_ETC=ETC, OB_ROUTER_REQLOG=os.path.join(tmp, "requests.jsonl"), OB_ROUTER_USAGE=os.path.join(tmp, "usage.json"),
                  OB_ROUTER_LIMITS=os.path.join(tmp, "limits.json"), OB_ROUTER_CACHE_STATS=os.path.join(tmp, "cache-stats.json"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu"))
import agentguard as G, router
n = 0
def ok(c, m):
    global n; n += 1; print(("[%02d] OK   - " if c else "[%02d] ÉCHEC - ") % n + m, flush=True)
    if not c: sys.exit(1)
def raises(f, *a):
    try: f(*a)
    except ValueError as e: return str(e)
    return None
J = lambda o: json.dumps(o).encode()

# ---------------------------------------------------------------- réglages
c0 = G.clean_config({})
ok(c0["loop"]["enabled"] is False and c0["sampling"]["enabled"] is False and c0["sampling"]["rules"] == [], "par défaut : tout désactivé, aucune règle")
c = G.clean_config({"loop": {"enabled": True, "repeat": 4, "window": 20}, "sampling": {"enabled": True, "rules": [{"model": "Qwen3*", "temperature": 0.6, "top_k": "20", "presence_penalty": 0.5}]}})
ok(c["loop"]["enabled"] and c["loop"]["repeat"] == 4 and c["sampling"]["rules"] == [{"model": "qwen3*", "temperature": 0.6, "top_k": 20, "presence_penalty": 0.5}], "réglages valides : modèle en minuscules, top_k entier")
ok(raises(G.clean_config, {"loop": {"repeat": 1}}) and raises(G.clean_config, {"loop": {"repeat": 60}}) and raises(G.clean_config, {"loop": {"repeat": "x"}}), "répétitions hors 2 à 50 ou illisibles : refusées")
ok(raises(G.clean_config, {"loop": {"repeat": 30, "window": 10}}), "répétitions > fenêtre : refusé")
ok(raises(G.clean_config, {"loop": {"note": "x" * 501}}) and G.clean_config({"loop": {"note": " "}})["loop"]["note"] == G.DEFAULT_NOTE, "note trop longue refusée ; note vide : texte par défaut")
bad = lambda r: raises(G.clean_config, {"sampling": {"rules": r}})
ok(bad([{"model": "a b", "temperature": 1}]) and bad([{"model": "m;rm", "temperature": 1}]) and bad([{"model": "m"}]), "modèle invalide ou règle qui ne règle rien : refusés")
ok(bad([{"model": "m", "temperature": 3}]) and bad([{"model": "m", "top_p": 1.5}]) and bad([{"model": "m", "top_k": 500}]) and bad([{"model": "m", "presence_penalty": 3}]) and bad([{"model": "m", "temperature": "chaud"}]), "valeurs hors bornes ou illisibles : refusées")
ok(bad([{"model": "m", "temperature": 1}, {"model": "M", "top_p": 0.5}]) and bad([{"model": "m%d" % i, "temperature": 1} for i in range(21)]) and bad("x"), "doublon, plus de 20 règles, forme invalide : refusés")
ok(G.clean_config({"sampling": {"rules": [{"model": "m", "temperature": 0, "top_p": ""}]}})["sampling"]["rules"] == [{"model": "m", "temperature": 0.0}], "température 0 gardée (ce n'est pas « absent »), champ vide ignoré")

# ---------------------------------------------------------------- boucles : signatures
def call(name, args, fmt="openai"):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": json.dumps(args) if fmt == "openai" else args}}]}
res = lambda t="ok": {"role": "tool", "content": t}
conv = [{"role": "user", "content": "go"}]
for _ in range(3): conv += [call("grep", {"q": "foo", "path": "."}), res()]
ok(G.repeated(conv, 3, 40) == ("grep", 3), "même appel 3 fois : détecté (nom, nombre)")
ok(G.repeated(conv, 4, 40) is None, "seuil de 4 : pas encore")
ok(G.signatures([call("grep", {"a": 1, "b": 2})]) == G.signatures([{"role": "assistant", "tool_calls": [{"function": {"name": "grep", "arguments": '{ "b": 2,  "a": 1 }'}}]}]), "arguments : ordre des clés et espaces sans effet")
ok(G.signatures([call("grep", {"q": "x"}, "ollama")])[0][1] == G.signatures([call("grep", {"q": "x"})])[0][1], "format Ollama (arguments en objet) et format OpenAI (texte JSON) : même signature")
mix = [{"role": "user", "content": "go"}] + sum(([call("grep", {"q": "foo"}), res(), call("read", {"f": i}), res()] for i in range(3)), []) + [call("grep", {"q": "foo"}), res()]
ok(G.repeated(mix, 3, 40) == ("grep", 4), "appels entrecoupés d'autres appels : la boucle est quand même vue")
ok(G.repeated(mix, 3, 4) is None, "fenêtre trop courte pour revoir les répétitions : pas de boucle")
ok(G.repeated(conv + [call("autre", {}), res()], 3, 40) is None, "le dernier appel est nouveau : pas de boucle (seul le dernier compte)")
ok(G.repeated([{"role": "user", "content": "x"}, {"role": "assistant", "content": "texte"}], 2, 40) is None and G.signatures(None) == [], "sans appel d'outil : rien")

# ---------------------------------------------------------------- boucles : note
conf_l = G.clean_config({"loop": {"enabled": True, "repeat": 3}})
d = {"model": "m", "messages": [dict(x) for x in conv]}
body, info = G.process("/v1/chat/completions", J(d), conf_l)
out = json.loads(body)
ok(info["loop"] == {"tool": "grep", "count": 3} and out["messages"][-1]["content"].startswith("ok\n\n[OllamaBuntu]") and "3 times" in out["messages"][-1]["content"] and "grep" in out["messages"][-1]["content"], "note ajoutée au dernier résultat d'outil (nombre et outil renseignés)")
ok(all(a == b for a, b in zip(out["messages"][:-1], d["messages"][:-1])) and not any(m["role"] == "system" for m in out["messages"]), "le reste de la conversation est intact, aucun message « system » ajouté")
d2 = {"model": "m", "messages": conv[:-1] + [{"role": "tool", "content": [{"type": "text", "text": "ok"}]}]}
out2 = json.loads(G.process("/api/chat", J(d2), conf_l)[0])
ok(isinstance(out2["messages"][-1]["content"], list) and out2["messages"][-1]["content"][-1]["text"].startswith("[OllamaBuntu]"), "résultat d'outil en liste de parties : une partie texte ajoutée")
d3 = {"model": "m", "messages": conv + [{"role": "user", "content": "et alors ?"}]}
ok(G.process("/api/chat", J(d3), conf_l)[1] == {}, "dernier message d'utilisateur (pas un résultat d'outil) : rien")
c_note = G.clean_config({"loop": {"enabled": True, "repeat": 2, "note": "STOP {tool} x{n} {inconnu}"}})
ok(json.loads(G.process("/api/chat", J({"model": "m", "messages": conv[:5] + [res()]}), c_note)[0])["messages"][-1]["content"].endswith("STOP grep x2 {inconnu}"), "note personnalisée : {n} et {tool} remplacés, le reste du texte laissé tel quel")
ok(G.process("/api/chat", J(d), G.clean_config({"loop": {"enabled": False}}))[0] == J(d), "désactivé : corps rendu tel quel")
ok(G.process("/api/tags", J(d), conf_l) == (J(d), {}) and G.process("/api/chat", b"pas du json", conf_l) == (b"pas du json", {}) and G.process("/api/chat", b"[1]", conf_l)[1] == {}, "chemin hors génération, corps illisible ou non objet : intacts")

# ---------------------------------------------------------------- échantillonnage
conf_s = G.clean_config({"sampling": {"enabled": True, "rules": [{"model": "qwen3*", "temperature": 0.6, "top_p": 0.95, "top_k": 20, "presence_penalty": 0.5}, {"model": "*", "temperature": 0.2}]}})
o = json.loads(G.process("/api/chat", J({"model": "Qwen3:14b", "messages": []}), conf_s)[0])
ok(o["options"] == {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "presence_penalty": 0.5}, "API Ollama : réglages dans « options »")
o = json.loads(G.process("/v1/chat/completions", J({"model": "qwen3:14b", "messages": []}), conf_s)[0])
ok(o["temperature"] == 0.6 and o["top_k"] == 20 and o["presence_penalty"] == 0.5 and "options" not in o, "API compatible OpenAI : réglages au premier niveau")
o = json.loads(G.process("/api/chat", J({"model": "qwen3:14b", "options": {"temperature": 1.3, "num_ctx": 4096}}), conf_s)[0])
ok(o["options"]["temperature"] == 1.3 and o["options"]["num_ctx"] == 4096 and o["options"]["top_p"] == 0.95, "ce que la requête précise est respecté (même température) ; le reste est complété")
o = json.loads(G.process("/v1/chat/completions", J({"model": "qwen3:14b", "temperature": 0}), conf_s)[0])
ok(o["temperature"] == 0, "température 0 demandée : jamais remplacée")
o = json.loads(G.process("/api/chat", J({"model": "llama3:8b"}), conf_s)[0])
ok(o["options"] == {"temperature": 0.2}, "première règle qui correspond : « * » sert de repli")
b = J({"model": "qwen3:14b", "options": {"temperature": 1, "top_p": 1, "top_k": 5, "presence_penalty": 0}})
ok(G.process("/api/chat", b, conf_s) == (b, {}), "tout est déjà précisé : corps inchangé")
ok(G.process("/api/chat", J({"model": "x", "options": "bizarre"}), G.clean_config({"sampling": {"enabled": True, "rules": [{"model": "x", "top_p": 0.9}]}}))[1] == {}, "« options » mal formé : on n'y touche pas")
ok(G.process("/api/chat", J({"model": "qwen3"}), G.clean_config({"sampling": {"enabled": False, "rules": [{"model": "*", "temperature": 1}]}}))[1] == {}, "échantillonnage désactivé : rien")

# ---------------------------------------------------------------- routeur de bout en bout
calls = {"bodies": []}
class Hd(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_POST(self):
        calls["bodies"].append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))
        raw = json.dumps({"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 7}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    do_GET = do_POST
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hd); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
router.MAIN = "127.0.0.1:%d" % srv.server_address[1]
router.fleet = lambda: {"servers": []}
router.local_models = lambda: {"names": set(), "tags": []}
Handler = next(v for v in vars(router).values() if isinstance(v, type) and hasattr(v, "candidates"))
Handler.rights = lambda self: None
httpd = router.make_server("127.0.0.1", 0, False, False)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
PORT = httpd.server_address[1]
CONF = os.path.join(ETC, "agentguard.json"); ver = [0]
def setconf(d):
    open(CONF, "w").write(json.dumps(d)); ver[0] += 5; os.utime(CONF, (time.time() + ver[0], time.time() + ver[0]))
def ask(path, d):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
    c.request("POST", path, body=json.dumps(d), headers={"Content-Type": "application/json"})
    r = c.getresponse(); r.read(); c.close(); return r.status
REQ = {"model": "qwen3:14b", "messages": [dict(x) for x in conv]}
ask("/v1/chat/completions", REQ)
ok(calls["bodies"][-1] == REQ, "réglage absent : le modèle reçoit la requête telle quelle")
setconf({"loop": {"enabled": True, "repeat": 3}, "sampling": {"enabled": True, "rules": [{"model": "qwen3*", "temperature": 0.6, "presence_penalty": 0.5}]}})
ask("/v1/chat/completions", REQ)
sent = calls["bodies"][-1]
ok(sent["temperature"] == 0.6 and sent["presence_penalty"] == 0.5 and sent["messages"][-1]["content"].startswith("ok\n\n[OllamaBuntu]"), "garde-fou actif : le modèle reçoit l'échantillonnage et la note anti-boucle")
setconf({"loop": {"repeat": "n'importe quoi"}})
ask("/v1/chat/completions", REQ)
ok(calls["bodies"][-1] == REQ, "fichier de réglages invalide : requête inchangée (jamais d'échec)")
time.sleep(0.5)
lines = [json.loads(l) for l in open(os.path.join(tmp, "requests.jsonl")) if l.strip()]
ok(lines[1].get("guard") == ["loop", "sampling"] and "guard" not in lines[0] and "guard" not in lines[2], "journal des requêtes : champ « guard » seulement quand le garde-fou est intervenu")
print("\nTOUT EST OK (%d vérifications)" % n)
