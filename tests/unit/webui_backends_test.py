#!/usr/bin/env python3
"""Open WebUI : choix des moteurs d'inférence (Ollama, llama.cpp, les deux) et /api/tags du moteur."""
import os, sys, tempfile, json
sys.dont_write_bytecode = True
LIB = os.path.join(os.path.dirname(__file__), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, os.path.join(LIB, "admin"))
import server
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m))
    if not c: sys.exit(1)
def raises(f, *a):
    try: f(*a); return False
    except ValueError: return True
tmp = tempfile.mkdtemp()
server.WEBUI_BACKENDS_FILE = os.path.join(tmp, "open-webui-backends.env")
server.WEBUI_ENV = os.path.join(tmp, "open-webui.env")
server.WEBUI_URL_FILE = os.path.join(tmp, "open-webui-url.env")
server.shutil.which = lambda *_: None
server.cached = lambda k, t, f: None
engs = []
server.engines_load = lambda: (list(engs), True)
jobs = []
server.webui_deployed = lambda: True
server.start_job = lambda name, *a, **k: jobs.append(name) or "job1"

ok(server.webui_backends_mode() == "ollama" and server.webui_status()["backends"] == "ollama", "par défaut : Ollama seul, aucun fichier")
ok(raises(server.webui_set_backends, "n'importe quoi"), "choix inconnu refusé")
ok(raises(server.webui_set_backends, "llama"), "llama.cpp sans moteur créé : refusé")
engs[:] = [{"id": "a", "port": 11600, "model": "qwen4"}, {"id": "b", "port": 11601, "model": "autre"}]
ok(server.webui_set_backends("both") is True, "« les deux » : fichier écrit")
t = open(server.WEBUI_BACKENDS_FILE).read()
ok("OB_BACKENDS=both" in t and "OLLAMA_BASE_URLS=http://127.0.0.1:11434;http://127.0.0.1:11600;http://127.0.0.1:11601" in t, "les deux : Ollama puis chaque moteur → %s" % t.splitlines()[-1])
ok(server.webui_set_backends("both") is False, "même choix : rien à réappliquer")
server.webui_set_backends("llama")
t = open(server.WEBUI_BACKENDS_FILE).read()
ok("11434" not in t and "11600;http://127.0.0.1:11601" in t, "llama.cpp seul : Ollama absent de la liste")
ok(server.webui_status()["backends"] == "llama" and server.webui_status()["engines"] == 2, "état exposé à la console")
engs.append({"id": "c", "port": 11602, "model": "x"})
ok(server.webui_backends_sync() is True and "11602" in open(server.WEBUI_BACKENDS_FILE).read() and jobs == ["webui-apply-url"], "nouveau moteur : liste mise à jour et Open WebUI recréé")
engs.clear()
ok(server.webui_backends_sync() is True and server.webui_backends_mode() == "ollama" and not os.path.exists(server.WEBUI_BACKENDS_FILE), "plus aucun moteur : retour à Ollama seul")
ok(server.webui_backends_sync() is False, "mode Ollama : rien à synchroniser")

# mesure de débit : l'adresse d'un modèle servi par un moteur llama.cpp est celle de son moteur
engs[:] = [{"id": "a", "port": 11600, "model": "qwen4-q"}]
ok(server.bench_addr("qwen4-q") == "127.0.0.1:11600" and server.bench_addr("qwen4-q:latest") == "127.0.0.1:11600", "mesure de débit : modèle d'un moteur → adresse du moteur")

# démon de moteur : /api/tags liste son propre modèle
sys.path.insert(0, LIB)
import importlib.util
spec = importlib.util.spec_from_file_location("llama_engine", os.path.join(LIB, "llama-engine.py"))
eng = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(eng)
except SystemExit:
    pass
H = eng.Handler if hasattr(eng, "Handler") else None
if H is not None:
    class FakeEngine:
        def cfg(self): return {"model": "qwen4-q", "source": "ollama"}
    eng.ENGINE = FakeEngine()
    d = H.tags(object.__new__(H))
    ok(d["models"][0]["name"] == "qwen4-q" and d["models"][0]["details"]["format"] == "gguf", "/api/tags du moteur : son modèle")
print("\n%d vérifications réussies" % n)
