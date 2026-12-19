#!/usr/bin/env python3
"""Banc visuel : la vraie console (server.py, index.html, app.js, app.css) devant un matériel simulé, pour la regarder et la capturer
sans appliance. Machine simulée : Radeon RX 7800 XT 16 Go + 16 Go de mémoire système ; données d'essai synthétiques (aucune donnée réelle),
compte d'essai « admin » créé dans un dossier temporaire (mot de passe : variable OB_BANC_PASSWORD, à définir pour le banc comme pour les captures).

  python3 tools/visuel/banc.py [port] [scenario]     scenario : « avant » (rien de réglé, par défaut) ou « regle » (tout en place)
  node tools/visuel/captures.js <port> <dossier>     captures à 1440 px et à 390 px, thèmes sombre et clair (voir ce fichier)

Le serveur écoute en HTTP sur 127.0.0.1 seulement. Rien n'est modifié sur la machine : aucun service, aucun fichier hors du dossier temporaire."""
import json, math, os, random, sys, tempfile, time
sys.dont_write_bytecode = True
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
SCEN = sys.argv[2] if len(sys.argv) > 2 else "avant"
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
PASSWORD = os.environ.get("OB_BANC_PASSWORD") or sys.exit("définir OB_BANC_PASSWORD (mot de passe du compte d'essai « admin » du banc, créé à chaque lancement)")
tmp = tempfile.mkdtemp(prefix="ob-demo-"); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC); os.makedirs(os.path.join(tmp, "state"))
SHARE = os.path.join(tmp, "share"); os.makedirs(SHARE)
logo = os.path.join(REPO, "src/rootfs/usr/share/ollamabuntu/icon.svg")
if os.path.exists(logo):
    open(os.path.join(SHARE, "icon.svg"), "wb").write(open(logo, "rb").read())
os.environ.update(OB_ETC=ETC, OB_STATE=os.path.join(tmp, "state"), OB_MODELS=os.path.join(tmp, "models"), OB_SHARE=SHARE,
                  OB_ROUTER_REQLOG=os.path.join(tmp, "requests.jsonl"))
LIB = os.path.join(REPO, "src/rootfs/usr/local/lib/ollamabuntu")
sys.path.insert(0, LIB); sys.path.insert(0, os.path.join(LIB, "admin"))
import server, perf  # noqa: E402
GIB = 1024 ** 3
rng = random.SystemRandom()   # le banc n'a pas besoin d'une suite reproductible
server.VERSION = "2026.12.19-1700"
for name in ("AUDIT_FILE", "FIT_FILE", "ENGINES_FILE", "LLAMA_GLOBAL", "CONTEXT_FILE", "STRATA_CONF", "WARMUP_FILE", "ACCEL_FILE"):
    setattr(server, name, os.path.join(ETC, name.lower() + ".json"))
server.pump_queue = lambda: None
server.save_users({"admin": dict(server.hash_password(PASSWORD), role="admin", linux=False, rev="r0", created=1, updated=1)})

# --- matériel
GPUS = [{"pci": "0000:03:00.0", "vendor": "AMD", "name": "AMD Radeon RX 7800 XT", "mem_total": 16368 * 1048576, "mem_used": int(9.6 * GIB), "util": 41.0, "temp": 58.0, "power": 146.0, "power_limit": 263.0}]
server.gpu_metrics = lambda: GPUS
server.gpu_inventory = lambda: [{"description": "AMD Radeon RX 7800 XT", "name": "AMD Radeon RX 7800 XT", "total": "16.0 GiB", "library": "ROCm", "key": "k"}]
server.meminfo = lambda: {"MemTotal": 15872 * 1048576, "MemAvailable": int(8.9 * GIB), "SwapTotal": 4 * GIB}
server.gpu_info = lambda: {"devices": [{"kind": "gpu", "vendor": "AMD", "name": "AMD Radeon RX 7800 XT", "slot": "0000:03:00.0", "driver": "amdgpu", "state": "ok", "dropped": False, "ollama": True, "message": "Carte utilisée par Ollama (ROCm).",
                                       "actions": [], "metrics": GPUS[0]}],
                           "compute": [{"library": "ROCm", "name": "AMD Radeon RX 7800 XT", "total": "16.0 GiB"}], "reboot_required": False, "discovered": True, "vulkan_installed": True, "rocm_installed": True,
                           "nvidia_package": "", "secure_boot": False, "service": {"state": "active"}}
ENV = {"OLLAMA_FLASH_ATTENTION": "1"} if SCEN == "regle" else {}
if SCEN == "regle":
    ENV.update(OLLAMA_KV_CACHE_TYPE="q8_0", OLLAMA_NUM_PARALLEL="2", OLLAMA_KEEP_ALIVE="30m", OLLAMA_MAX_LOADED_MODELS="2")
server.read_env = lambda: dict(ENV)
server.run = lambda cmd, timeout=10, **kw: ("active\n" if cmd[2:3] == ["ollama.service"] else "inactive\n") if cmd[:2] == ["systemctl", "is-active"] else ""
server.ollama_version = lambda: "0.40.15"
server.sys_view = lambda: perf.sys_checks({"swappiness": 60 if SCEN == "avant" else 10, "governors": ["schedutil"] * 12 if SCEN == "avant" else ["performance"] * 12, "mem_total": 15872 * 1048576, "swap_total": 4 * GIB,
                                           "zram": SCEN == "regle", "mem_avail": int(8.9 * GIB), "engines_rss": {}, "webui": {"deployed": True, "limit_mb": 2048 if SCEN == "regle" else None, "rss_mb": 1180},
                                           "gpu_power": [{"card": "0000:03:00.0", "name": "AMD Radeon RX 7800 XT", "level": "auto" if SCEN == "avant" else "high"}],
                                           "rebar": {"checked": True, "enabled": True, "bar_gb": 16, "vram_gb": 16}, "memory": {"dimms": 2, "rated": 3200, "configured": 2133 if SCEN == "avant" else 3200},
                                           "pcie": [{"card": "0000:03:00.0", "name": "AMD Radeon RX 7800 XT", "width": 16, "max_width": 16}]})

# --- modèles
QWEN_MOE = {"general.architecture": "qwen3moe", "general.parameter_count": 30532122624, "qwen3moe.block_count": 48, "qwen3moe.embedding_length": 2048, "qwen3moe.attention.head_count": 32, "qwen3moe.attention.head_count_kv": 4,
            "qwen3moe.attention.key_length": 128, "qwen3moe.attention.value_length": 128, "qwen3moe.context_length": 40960, "qwen3moe.expert_count": 128, "qwen3moe.expert_used_count": 8, "qwen3moe.expert_feed_forward_length": 768}
QWEN14 = {"general.architecture": "qwen3", "general.parameter_count": 14.8e9, "qwen3.block_count": 40, "qwen3.embedding_length": 5120, "qwen3.attention.head_count": 40, "qwen3.attention.head_count_kv": 8,
          "qwen3.attention.key_length": 128, "qwen3.attention.value_length": 128, "qwen3.context_length": 40960}
GEMMA = {"general.architecture": "gemma3", "general.parameter_count": 12e9, "gemma3.block_count": 48, "gemma3.embedding_length": 3840, "gemma3.attention.head_count": 16, "gemma3.attention.head_count_kv": 8,
         "gemma3.attention.key_length": 256, "gemma3.context_length": 131072}
GEMMA27 = dict(GEMMA, **{"general.parameter_count": 27e9, "gemma3.block_count": 62, "gemma3.embedding_length": 5376, "gemma3.attention.head_count": 32, "gemma3.attention.head_count_kv": 16, "gemma3.attention.key_length": 128})
LLAMA3 = {"general.architecture": "llama", "general.parameter_count": 3.2e9, "llama.block_count": 28, "llama.embedding_length": 3072, "llama.attention.head_count": 24, "llama.attention.head_count_kv": 8, "llama.context_length": 131072}
INFO = {"qwen3:30b-a3b": QWEN_MOE, "qwen3:14b": QWEN14, "gemma4:12b": GEMMA, "gemma4:27b": GEMMA27, "llama3.2:3b": LLAMA3}
TAGS = [{"name": "qwen3:14b", "size": int(9.3 * GIB), "digest": "a1", "modified_at": "2026-12-01T10:00:00Z", "details": {"parameter_size": "14.8B", "quantization_level": "Q4_K_M", "family": "qwen3"}},
        {"name": "qwen3:30b-a3b", "size": int(17.3 * GIB), "digest": "a2", "modified_at": "2026-12-02T10:00:00Z", "details": {"parameter_size": "30.5B", "quantization_level": "Q4_K_M", "family": "qwen3moe"}},
        {"name": "gemma4:12b", "size": int(8.1 * GIB), "digest": "a3", "modified_at": "2026-11-20T10:00:00Z", "details": {"parameter_size": "12B", "quantization_level": "Q4_K_M", "family": "gemma3"}},
        {"name": "gemma4:27b", "size": int(15.6 * GIB), "digest": "a5", "modified_at": "2026-11-22T10:00:00Z", "details": {"parameter_size": "27B", "quantization_level": "Q4_K_M", "family": "gemma3"}},
        {"name": "llama3.2:3b", "size": int(2.0 * GIB), "digest": "a4", "modified_at": "2026-11-10T10:00:00Z", "details": {"parameter_size": "3.2B", "quantization_level": "Q4_K_M", "family": "llama"}}]
CAPS = {"qwen3:30b-a3b": ["completion", "tools", "thinking"], "qwen3:14b": ["completion", "tools", "thinking"], "gemma4:12b": ["completion", "vision"],
        "gemma4:27b": ["completion", "vision"], "llama3.2:3b": ["completion", "tools"]}
ENGINE_STATE = {}
# Open WebUI déployé avec le pack de plugins de l'appliance (liste lue d'habitude par l'API d'Open WebUI)
PLUGINS = [{"family": "tool", "id": "generate_slides", "name": "Générer des présentations PowerPoint", "kind": "tool"}, {"family": "tool", "id": "wiki_search_tool", "name": "Wikipédia", "kind": "tool"},
           {"family": "tool", "id": "knowledge_base_manager", "name": "Bases de connaissances", "kind": "tool"},
           {"family": "function", "id": "disable_thinking_ollama_toggle_filter", "name": "Réflexion activable (Qwen3)", "kind": "filter", "active": True, "global": True}]
server.switch_webui = lambda: {"deployed": True, "available": True, "backends": "ollama", "plugins": PLUGINS, "reason": "", "task_model": "llama3.2:3b" if SCEN == "regle" else ""}
server.webui_deployed = lambda: True
server.webui_task_model = lambda: "llama3.2:3b" if SCEN == "regle" else ""
server.webui_status = lambda: {"docker": True, "configured": True, "container": "running", "running": True, "healthy": True, "version": "0.10.2", "latest": "0.10.2", "tls_port": 8443,
                               "admin_email": "admin@exemple.fr", "public_url": "", "image": "ghcr.io/open-webui/open-webui:main", "started": "2026-12-19 08:00:00", "searxng": {"running": True, "healthy": True},
                               "backends": "ollama", "engines": len(server.engines_load()[0]), "task_model": server.webui_task_model(), "task_candidates": server.webui_task_candidates()}
server.llamacpp.find_gguf = lambda models_dir, name, read=None: (os.path.join(tmp, "modele.gguf"), None)   # l'assistant peut créer un moteur sans fichier de modèle réel


def fake_ollama_json(method, path, body=None, timeout=15, addr=None):
    if addr and path.startswith("/engine/"):
        port = int(addr.rsplit(":", 1)[1])
        if path == "/engine/status" and port in ENGINE_STATE:
            return 200, dict(ENGINE_STATE[port])
        raise OSError("refusé")
    if path == "/api/tags":
        return 200, {"models": TAGS}
    if path == "/api/show":
        return 200, {"model_info": INFO.get((body or {}).get("model"), {}), "details": {}, "capabilities": CAPS.get((body or {}).get("model"), ["completion"])}
    if path == "/api/ps":
        return 200, {"models": [{"name": "qwen3:14b", "size": int(10.4 * GIB), "size_vram": int(9.6 * GIB), "expires_at": "2026-12-19T18:00:00Z"}]}
    if path == "/api/version":
        return 200, {"version": "0.40.15"}
    raise OSError("refusé : " + path)


server.ollama_json = fake_ollama_json
if SCEN == "regle":
    json.dump({"exclusive": True, "engines": [{"id": "qwen30", "model": "qwen3:30b-a3b", "port": 11601, "source": "ollama", "n_cpu_moe": 11, "ctx": 8192, "kv": "q8_0", "flash": True, "parallel": 1, "cache_reuse": 256}]},
              open(server.ENGINES_FILE, "w"))
    json.dump({"binary": "/bin/true", "tag": "b6123", "backend": "vulkan", "asset": "llama-b6123-bin-ubuntu-vulkan-x64.zip", "installed": int(time.time()) - 86400}, open(server.LLAMA_GLOBAL, "w"))
    ENGINE_STATE[11601] = {"id": "qwen30", "state": "ready", "pid": 4242, "uptime": 5400, "idle": 40, "inflight": 0, "requests": 212, "failures": 0, "error": "", "start_seconds": 21.4,
                           "spec": {"drafted": 0, "accepted": 0}, "rss": int(6.8 * GIB), "tail": [], "warnings": [], "caps": {}, "args": []}
    json.dump({"boot": ["qwen3:14b"], "times": []}, open(server.WARMUP_FILE, "w"))
    json.dump({"gpu_gbps": 405.0, "ram_gbps": 38.0, "calib": {"gpu_gbps": 371.0, "model": "qwen3:14b", "tps": 39.9, "t": int(time.time()) - 3600}}, open(server.FIT_FILE, "w"))

# --- journal des requêtes : 24 heures d'usage synthétique
NOW = time.time()
ROWS = []


def day_curve(h):   # activité de bureau : creux la nuit, deux pointes
    return max(0.05, math.exp(-((h - 10.5) ** 2) / 6.0) + 0.8 * math.exp(-((h - 15.5) ** 2) / 7.0))


for i in range(24 * 12):
    ts = NOW - 86400 + i * 300 + rng.uniform(0, 280)
    lt = time.localtime(ts)
    if rng.random() > day_curve(lt.tm_hour + lt.tm_min / 60.0) * 0.9:
        continue
    r = rng.random()
    if r < 0.62:
        model, inst, base = "qwen3:14b", "127.0.0.1:11434", 39.0 if SCEN == "regle" else 31.0
    elif r < 0.82:
        model, inst, base = "qwen3:30b-a3b", ("127.0.0.1:11601" if SCEN == "regle" else "127.0.0.1:11434"), (15.5 if SCEN == "regle" else 6.2)
    elif r < 0.95:
        model, inst, base = "gemma4:12b", "127.0.0.1:11434", 47.0
    else:
        model, inst, base = "llama3.2:3b", "127.0.0.1:11434", 96.0
    tps = round(base * rng.uniform(0.9, 1.08), 1)
    out = rng.randint(60, 900)
    ROWS.append({"ts": round(ts, 3), "client": rng.choice(["Scanoria", "DocManagement", "open-webui", "admin"]), "ip": "10.0.0.%d" % rng.randint(10, 40), "path": "/api/chat", "model": model, "instance": inst,
                 "status": 200 if rng.random() > 0.02 else 500, "aborted": False, "ms": int(out / tps * 1000 + 400), "ttft_ms": int(rng.uniform(260, 620) * (2.4 if "30b" in model else 1)),
                 "in_tok": rng.randint(200, 5200), "out_tok": out, "tps": tps})
ROWS.sort(key=lambda r: r["ts"])
server.read_requests = lambda n=5000: ROWS[-n:]
# --- séries du tableau de bord
for i in range(360):
    t = NOW - 3600 + i * 10
    busy = 0.5 + 0.5 * math.sin(i / 23.0) ** 2
    server._metrics["samples"].append({"t": t, "cpu": round(12 + 20 * busy + rng.uniform(-3, 3), 1), "mem": round(41 + 4 * busy, 1),
                                       "gpus": {"0000:03:00.0": {"u": round(25 + 60 * busy + rng.uniform(-6, 6), 1), "m": round(58 + 3 * busy, 1), "t": round(52 + 14 * busy, 1), "p": round(90 + 130 * busy, 1)}},
                                       "req": 1 if rng.random() < 0.25 * busy else 0, "tok": int(380 * busy * rng.random()), "tps": round((39 if SCEN == "regle" else 31) * rng.uniform(0.9, 1.08), 1) if rng.random() < 0.5 else None,
                                       "ttft": int(rng.uniform(280, 600)) if rng.random() < 0.5 else None, "qw": 0, "qa": 1 if busy > 0.8 else 0})
server._metrics["names"]["0000:03:00.0"] = "AMD Radeon RX 7800 XT"
server.metrics_worker = lambda: None
import http.server  # noqa: E402
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), server.Handler)   # le banc n'écoute que sur cette machine
httpd.daemon_threads = True
print("banc visuel sur http://127.0.0.1:%d (scénario %s)" % (httpd.server_address[1], SCEN), flush=True)  # NOSONAR : boucle locale, jamais exposée
httpd.serve_forever()  # NOSONAR : boucle locale
