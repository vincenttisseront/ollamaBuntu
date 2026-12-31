#!/usr/bin/env python3
"""Parc : un serveur dont le modèle est confié à un moteur (Strata, llama.cpp) le déclare au maître, qui peut alors lui répartir des requêtes."""
import os, sys
sys.dont_write_bytecode = True
LIB = os.path.join(os.path.dirname(__file__), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, os.path.join(LIB, "admin")); sys.path.insert(0, LIB)
import server
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m))
    if not c: sys.exit(1)

tags = [{"name": "granite4.2:8b", "model": "granite4.2:8b", "size": 5000}]
engines = [{"id": "strata", "model": "qwen3.6:35b-a3b", "source": "strata", "port": 11600},
           {"id": "l1", "model": "hf.co/unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF:Q4_K_XL", "port": 11601},
           {"id": "dup", "model": "granite4.2:8b", "port": 11602}]
server.status = lambda: {}
server.ollama_json = lambda *a, **k: (200, {"models": [dict(t) for t in tags]}, None)
server.engines_load = lambda: (engines, True)
server.firewall_status = lambda: {"active": True}
server.autoupdates_status = lambda: {"enabled": True}
server.power_nics = lambda: ([], False)
server.power_member_allow = lambda: False
server.member_node = lambda: {}
server.list_jobs = lambda: []
mt = server.fleet_summary()["model_tags"]
names = [m["name"] for m in mt]
ok("qwen3.6:35b-a3b" in names and any("Qwen3-30B" in x for x in names), "les modèles des moteurs (Strata, llama.cpp) sont déclarés au maître")
ok(names.count("granite4.2:8b") == 1, "un modèle déjà listé par Ollama n'est pas doublé")
ok(next(m for m in mt if m["name"] == "qwen3.6:35b-a3b")["details"]["family"] == "strata", "famille Strata indiquée")
engines[0]["ctx"] = 8192
d = next(m for m in server.fleet_summary()["model_tags"] if m["name"] == "qwen3.6:35b-a3b")["details"]
ok(d.get("context_length") == 8192, "le contexte du moteur est déclaré au maître")
engines.clear()
ok([m["name"] for m in server.fleet_summary()["model_tags"]] == ["granite4.2:8b"], "sans moteur : seulement les modèles d'Ollama")
print("\n%d vérifications réussies" % n)
