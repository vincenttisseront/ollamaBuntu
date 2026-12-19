#!/usr/bin/env python3
"""Cas d'essai de l'assistant de bascule, partagés par switch_test.py et switch_ui_test.js : modèles, matériel, contexte.
Lancé seul, écrit switch_cases.json : les évaluations réelles de switch.py, que l'essai de la console affiche en français et en anglais
(tout texte produit par le serveur doit avoir sa traduction). À relancer après tout changement de switch.py, fit.py ou strata.py :
  python3 tests/unit/switch_cases.py"""
import json, os, sys
sys.dont_write_bytecode = True
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, LIB); sys.path.insert(0, os.path.join(LIB, "admin"))
import fit, switch as W  # noqa: E402
GIB = W.GIB
NOW = 1_800_000_000.0


def shape(name, gib, moe=False, layers=48, emb=2048, heads=32, kvh=4, ctx=40960, experts=128, used=8, eff=768, params=30.5e9):
    a = "qwen3moe" if moe else "qwen3"
    info = {"general.architecture": a, "general.parameter_count": params, a + ".block_count": layers, a + ".attention.head_count": heads, a + ".attention.head_count_kv": kvh,
            a + ".embedding_length": emb, a + ".context_length": ctx, a + ".attention.key_length": 128, a + ".attention.value_length": 128}
    if moe:
        info.update({a + ".expert_count": experts, a + ".expert_used_count": used, a + ".expert_feed_forward_length": eff})
    return fit.model_from_show(name, int(gib * GIB), info)


MOE = shape("qwen3:30b-a3b", 17.3, True)
DENSE = shape("qwen3:14b", 9.3, layers=40, emb=5120, heads=40, kvh=8, params=14.8e9)
BIG = shape("gemma4:27b", 15.6, layers=62, emb=5376, heads=32, kvh=16, params=27e9, ctx=131072)
HUGE = shape("geant:70b", 40.0, layers=80, emb=8192, heads=64, kvh=8, params=70e9)
SMALLCTX = shape("petit:8k", 4.0, layers=28, emb=3072, heads=24, kvh=8, params=3.2e9, ctx=8192)
RX7800 = {"vram": 16 * GIB, "gpus": ["AMD Radeon RX 7800 XT"], "ram_total": int(15.5 * GIB), "ram_avail": int(13.5 * GIB)}
RX7800_32 = dict(RX7800, ram_total=int(31 * GIB), ram_avail=int(28 * GIB))
RTX4090 = {"vram": 24 * GIB, "gpus": ["NVIDIA GeForce RTX 4090"], "ram_total": 64 * GIB, "ram_avail": 58 * GIB}
CPU = {"vram": 0, "gpus": [], "ram_total": 32 * GIB, "ram_avail": 28 * GIB}
PLUGINS = [{"family": "tool", "id": "generate_slides", "name": "Générer des présentations PowerPoint"}, {"family": "tool", "id": "wiki_search_tool", "name": "Wikipédia"},
           {"family": "function", "id": "disable_thinking_ollama_toggle_filter", "name": "Réflexion activable (Qwen3)", "kind": "filter"}]


def rows(spec, now=NOW):
    """spec : [(modèle, adresse, débit, nombre)] -> lignes du journal réparties sur les six dernières heures, entrelacées."""
    out, i = [], 0
    for step in range(max(n for _, _, _, n in spec)):
        for model, inst, tps, n in spec:
            if step < n:
                i += 1
                out.append({"ts": now - 21600 + i * 60, "model": model, "instance": inst, "path": "/api/chat", "status": 200, "tps": tps, "out_tok": 200, "in_tok": 900, "ttft_ms": 500})
    return out


def ctx(model=MOE, need=None, hw=RX7800, **kw):
    c = {"hw": hw, "hwr": fit.resolve_hw(hw, kw.pop("conf", {})), "need": W.need_clean(need or {}), "shape": model, "caps": ["completion", "tools", "thinking"],
         "settings": {"ctx": 8192, "kv": "f16", "parallel": 1}, "ctx_model": None, "engines": [], "llama": {"installed": False, "caps": {}},
         "strata": {"installed": False, "enabled": False, "profile": {}, "hw": {"vram_mib": int(hw["vram"] / 1048576), "ram_mib": int(hw["ram_total"] / 1048576)}},
         "webui": {"deployed": True, "available": True, "backends": "ollama", "plugins": PLUGINS, "reason": "", "task_model": ""}, "rows": []}
    c.update(kw)
    return c


ENGINE = {"id": "qwen30", "model": "qwen3:30b-a3b", "port": 11601, "source": "ollama", "n_cpu_moe": 11, "ctx": 8192, "kv": "q8_0", "parallel": 1, "cache_reuse": 0, "idle_min": 15, "boot": False, "mlock": False}
TRAFFIC = rows([("qwen3:30b-a3b", "127.0.0.1:11434", 6.2, 12), ("qwen3:14b", "127.0.0.1:11434", 38.0, 6), ("nomic-embed-text", "127.0.0.1:11434", None, 4)])


def cases():
    """Évaluations variées : chaque texte que l'assistant peut afficher y passe au moins une fois."""
    strata32 = {"installed": True, "enabled": False, "profile": {}, "hw": {"vram_mib": 16368, "ram_mib": 31744}}
    strata_on = {"installed": True, "enabled": True, "profile": {"enabled": True, "ctx": 32768, "parallel": 1, "vision": "off"}, "hw": {"vram_mib": 16368, "ram_mib": 31744}}
    strata_engine = {"id": "strata", "source": "strata", "model": "qwen3.6:35b-a3b", "port": 11690}
    out = {
        "moe_chat": ctx(MOE, {"usage": "chat"}, rows=TRAFFIC),
        "moe_agent_ready": ctx(MOE, {"usage": "agent"}, llama={"installed": True, "caps": {"n_cpu_moe": True, "jinja": True}}, rows=TRAFFIC),
        "moe_engine": ctx(MOE, {"usage": "chat"}, engines=[dict(ENGINE)], llama={"installed": True, "caps": {}},
                          rows=rows([("qwen3:30b-a3b", "127.0.0.1:11601", 21.0, 8)]), webui={"deployed": True, "available": True, "backends": "llama", "plugins": PLUGINS, "reason": "", "task_model": "llama3.2:3b"}),
        "moe_docs_images": ctx(MOE, {"usage": "docs", "images": "1", "parallel": "6"}, caps=["completion"], llama={"installed": True, "caps": {"n_cpu_moe": False, "override_tensor": False, "jinja": False}}),
        "dense_chat": ctx(DENSE, {"usage": "chat"}),
        "dense_api": ctx(DENSE, {"usage": "api"}, settings={"ctx": 8192, "kv": "q8_0", "parallel": 1}, caps=["completion", "vision"]),
        "dense_big": ctx(BIG, {"usage": "agent", "ctx": "65536"}, caps=None, webui={"deployed": True, "available": False, "backends": "ollama", "plugins": [], "reason": "Le conteneur Open WebUI est arrêté", "task_model": ""}),
        "huge": ctx(HUGE, {"usage": "chat"}),
        "small_ctx": ctx(SMALLCTX, {"usage": "agent"}, webui={"deployed": False}),
        "cpu_only": ctx(DENSE, {"usage": "chat"}, hw=CPU),
        "nvidia_api": ctx(DENSE, {"usage": "api"}, hw=RTX4090, conf={"calib": {"gpu_gbps": 650.0}}),
        "strata_ready": ctx(MOE, {"usage": "agent", "images": "1"}, hw=RX7800_32, strata=strata32, engines=[dict(ENGINE)], llama={"installed": True, "caps": {}}, rows=TRAFFIC),
        "strata_on": ctx(MOE, {"usage": "agent"}, hw=RX7800_32, strata=strata_on, engines=[strata_engine]),
        "strata_serving": ctx(shape("qwen3.6:35b-a3b", 21.3, True, layers=40, experts=256), {"usage": "docs", "ctx": "4096", "parallel": "2"}, hw=RX7800_32, strata=strata_on, engines=[strata_engine],
                              rows=rows([("qwen3.6:35b-a3b", "127.0.0.1:11690", 24.0, 5)])),
    }
    return out


def evaluations():
    return {k: W.evaluate(c, NOW) for k, c in cases().items()}


FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "switch_cases.json")


def fixture_text():
    return json.dumps({"usages": W.usages(), "ctx_choices": list(W.CTX_CHOICES), "max_parallel": W.MAX_PARALLEL, "cases": evaluations()}, ensure_ascii=False, indent=0, sort_keys=True) + "\n"


if __name__ == "__main__":   # régénère le fichier lu par switch_ui_test.js ; switch_test.py échoue s'il n'est plus à jour
    open(FIXTURE, "w", encoding="utf-8").write(fixture_text())
    print("écrit : %s" % FIXTURE)
