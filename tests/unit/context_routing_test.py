#!/usr/bin/env python3
"""Répartition : une demande n'est pas envoyée à un serveur dont le contexte est trop petit."""
import os, sys, json, shutil
sys.dont_write_bytecode = True
ETC = "/tmp/rta-ctx-etc"; shutil.rmtree(ETC, ignore_errors=True); os.makedirs(ETC); os.environ["OB_ETC"] = ETC
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu"))
import router
H = next(v for v in vars(router).values() if isinstance(v, type) and hasattr(v, "candidates")); n = 0
def ok(c, m):
    global n; n += 1; print(("[%02d] OK   - " if c else "[%02d] ÉCHEC - ") % n + m, flush=True)
    if not c: sys.exit(1)
M = "gros:30b"
json.dump({"engines": [{"id": "l1", "model": M, "port": 11600, "ctx": 24576}]}, open(os.path.join(ETC, "engines.json"), "w"))
router.local_models = lambda: {"names": {router.norm(M)}, "tags": []}
def srv(i, ctx):
    d = {"context_length": ctx} if ctx else {}
    return {"id": "s%d" % i, "name": "S%d" % i, "online": True, "models": [{"name": "autre:35b", "details": d}], "model_map": {"*": "autre:35b"},
            "loaded": [], "load": 0.0, "url": "", "fingerprint": "", "token": ""}
def who(need, servers):
    router._inflight.clear()
    return sorted("local" if c[0] == "local" else c[3]["id"] for c in H.candidates(router.norm(M), {"local": {"load": 0.0, "loaded": []}, "servers": servers}, need=need))
fl = [srv(1, 8192), srv(2, 32768)]
ok(who(2000, fl) == ["local", "s1", "s2"], "demande courte : tous les serveurs")
ok(who(12000, fl) == ["local", "s2"], "demande de 12 000 jetons : le serveur à 8 192 est écarté")
ok(who(28000, fl) == ["s2"], "plus grande que le contexte local : seul le serveur assez grand")
ok(who(90000, fl) == ["s2"], "trop grande pour tous : le plus grand contexte")
ok(who(12000, [srv(1, None)]) == ["local", "s1"], "contexte non déclaré : le serveur reste candidat")
body = json.dumps({"model": M, "messages": [{"role": "user", "content": "x" * 18000, "images": ["y" * 90000]}], "options": {"num_predict": 500}}).encode()
ok(router.context_need("/api/chat", body) == 6500, "besoin estimé : texte / 3 + réponse, images exclues")
ok(router.context_need("/api/embed", body) == 0 and router.context_need("/api/chat", b'{"model":"m","messages":[]}') == 0, "embeddings et requête de chargement : pas de filtre")
print("\n%d vérifications réussies" % n)
