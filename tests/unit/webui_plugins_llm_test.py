#!/usr/bin/env python3
"""Console : recherche de plugins par le modèle du serveur (choix du modèle, appel /api/chat, route, journal)."""
import json, os, sys, tempfile
sys.dont_write_bytecode = True
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
os.environ.update(OB_ETC=ETC, OB_STATE=os.path.join(tmp, "state"), OB_MODELS=os.path.join(tmp, "models"))
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, LIB); sys.path.insert(0, os.path.join(LIB, "admin"))
import server, webui_plugins as W
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
def raises(exc, f, *a):
    try: f(*a)
    except exc as e: return str(e)
    return None

TAGS = {"models": [{"name": "nomic-embed-text:latest"}, {"name": "llama3:8b"}, {"name": "hf.co/unsloth/Qwen3-14B-GGUF:Q4_K_M"}, {"name": "mistral:7b"}]}
SENT = []
REPLY = {"code": 200, "body": {"message": {"content": '{"keywords": ["web summary"]}'}}}
def fake_ollama(method, path, body=None, timeout=15, addr=None):
    if path == "/api/tags": return 200, TAGS
    SENT.append((path, body, timeout, addr)); return REPLY["code"], REPLY["body"]
server.ollama_json = fake_ollama
LOADED = set()
server.loaded_models = lambda: set(LOADED)

ok(server.plugin_model() == "hf.co/unsloth/Qwen3-14B-GGUF:Q4_K_M", "modèle : à défaut de modèle chargé, un Qwen3 ; les modèles d'embedding sont exclus")
LOADED.add("mistral:7b")
ok(server.plugin_model() == "mistral:7b", "modèle : un modèle déjà chargé est préféré (pas de rechargement en mémoire vidéo)")
ok(server.plugin_model("llama3:8b") == "llama3:8b" and raises(ValueError, server.plugin_model, "nomic-embed-text:latest") is not None and raises(ValueError, server.plugin_model, "inconnu") is not None, "modèle demandé : accepté s'il est installé, embedding et inconnu refusés")
TAGS["models"] = [{"name": "nomic-embed-text:latest"}]
ok("Aucun modèle de discussion" in (raises(LookupError, server.plugin_model) or ""), "aucun modèle de discussion : message clair")
TAGS["models"] = [{"name": "mistral:7b"}]

out = server.plugin_llm("mistral:7b")("prompt")
path, body, timeout, addr = SENT[-1]
ok(out == '{"keywords": ["web summary"]}' and path == "/api/chat" and body["stream"] is False and body["format"] == "json" and body["think"] is False and body["options"]["temperature"] == 0, "appel : /api/chat sans diffusion, JSON demandé, sans réflexion, déterministe")
ok(addr == server.OLLAMA_ADDR and body["messages"] == [{"role": "user", "content": "prompt"}], "appel : par le routeur, un seul message utilisateur")
REPLY.update(code=500, body={"error": "model failed to load"})
ok("refusé" in (raises(RuntimeError, server.plugin_llm("mistral:7b"), "p") or ""), "erreur d'Ollama : remontée en clair")
server.ollama_json = lambda *a, **k: (_ for _ in ()).throw(OSError("connexion refusée")) if a[1] != "/api/tags" else (200, TAGS)
ok("n'a pas répondu" in (raises(RuntimeError, server.plugin_llm("mistral:7b"), "p") or ""), "Ollama arrêté : message clair")
server.ollama_json = fake_ollama; REPLY.update(code=200)

# route : le faux modèle répond aux deux étapes, le faux GitHub fournit un dépôt
PLUGIN = '"""\ntitle: Web Summary\ndescription: Summarizes a web page\n"""\nclass Tools:\n    pass\n'
def gh(url, timeout=20):
    if "/search/repositories" in url: return json.dumps({"items": [{"full_name": "a/web-summary", "stargazers_count": 7, "description": "d"}]})
    if url == "https://api.github.com/repos/a/web-summary/contents": return json.dumps([{"type": "file", "name": "ws.py", "download_url": "https://raw.githubusercontent.com/a/web-summary/main/ws.py"}])
    if url.endswith("/ws.py"): return PLUGIN
    raise RuntimeError(url)
orig = W.suggest
W.suggest = lambda need, llm: orig(need, llm, gh)
def chat(path, body, timeout=15, addr=None, **kw):
    if path == "/api/tags": return 200, TAGS
    prompt = body["messages"][0]["content"]
    c = '{"keywords": ["web summary"]}' if "search phrases" in prompt else '{"results": [{"i": 1, "score": 8, "why": "Résume les pages web."}]}'
    return 200, {"message": {"content": c}}
server.ollama_json = lambda method, path, body=None, timeout=15, addr=None: chat(path, body)
code, res = server.webui_plugins_post("/api/webui/plugins/suggest", {"need": "résumer des pages web"}, "admin")
ok(code == 200 and res["model"] == "mistral:7b" and res["results"][0]["source"] == "https://github.com/a/web-summary" and res["results"][0]["score"] == 8, "route : propositions avec le modèle utilisé")
code, res = server.webui_plugins_post("/api/webui/plugins/suggest", {"need": "a"}, "admin")
ok(code == 400 and "besoin" in res["error"], "route : besoin trop court = 400")
code, res = server.webui_plugins_post("/api/webui/plugins/suggest", {"need": "résumer des pages web", "model": "inconnu"}, "admin")
ok(code == 400, "route : modèle inconnu = 400")
server.ollama_json = lambda *a, **k: (_ for _ in ()).throw(OSError("x")) if a[1] != "/api/tags" else (200, TAGS)
code, res = server.webui_plugins_post("/api/webui/plugins/suggest", {"need": "résumer des pages web"}, "admin")
ok(code == 502, "route : modèle injoignable = 502")
print("OK")
