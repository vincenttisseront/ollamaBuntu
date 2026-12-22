#!/usr/bin/env python3
"""Optimisation selon le matériel (Performance > Optimisation) : profil de la machine, débit mesuré par moteur, meilleur moteur par modèle,
actions classées et score ; puis la console (contexte rassemblé, route HTTP, droits, cache) sur la machine cible simulée :
Radeon RX 7800 XT 16 Go + 16 Go de mémoire système."""
import http.client, json, os, sys, tempfile, threading, time
sys.dont_write_bytecode = True
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
os.environ.update(OB_ETC=ETC, OB_STATE=os.path.join(tmp, "state"), OB_MODELS=os.path.join(tmp, "models"))
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, LIB); sys.path.insert(0, os.path.join(LIB, "admin"))
import optimize as O
GIB = O.GIB
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
NOW = 1_800_000_000.0

# ---------------------------------------------------------------- matériel
h = O.hardware({"vram": 16 * GIB, "gpus": ["AMD Radeon RX 7800 XT"], "ram_total": int(15.4 * GIB), "ram_avail": int(13.8 * GIB), "cores": 12, "cpu": "Ryzen", "gpu_eff": 405.6, "ram_eff": 18.0})
ok(h["class"] == "gpu-m" and h["label"] == "Carte graphique de 10 à 20 Go" and 13 * GIB < h["gpu_room"] < 14 * GIB, "16 Go de mémoire vidéo : classe moyenne, environ 13 Gio de modèle entièrement sur la carte")
ok("mémoire système est du même ordre" in h["strategy"] and "13," in h["strategy"] and "11,7" in h["strategy"], "stratégie : la mémoire système limite les gros modèles à experts (chiffres de la machine)")
ok(O.hardware({"vram": 0, "ram_total": 32 * GIB})["class"] == "cpu" and "processeur" in O.hardware({})["strategy"], "sans carte : tout sur le processeur")
ok(O.hardware({"vram": 8 * GIB, "ram_total": 64 * GIB})["class"] == "gpu-s" and O.hardware({"vram": 24 * GIB, "ram_total": 64 * GIB})["class"] == "gpu-l", "classes petite et grande carte")
ok("même ordre" not in O.hardware({"vram": 16 * GIB, "ram_total": 64 * GIB, "ram_avail": 60 * GIB})["strategy"], "64 Go de mémoire système : pas de mise en garde")
ok(O.gpu_room(0) == 0 and O.gio(int(15.6 * GIB)) == "15,6" and O.num(52.7) == "52,7" and O.num(15.0) == "15" and O.num(None) == "-", "formats des nombres")

# ---------------------------------------------------------------- moteur d'une requête, statistiques
PORTS = {"127.0.0.1:11601": "llamacpp", "127.0.0.1:11690": "strata"}
ok(O.engine_of("127.0.0.1:11434", PORTS) == "ollama" and O.engine_of("127.0.0.1:11601", PORTS) == "llamacpp" and O.engine_of("127.0.0.1:11690", PORTS) == "strata", "adresse notée par le routeur -> moteur")
ok(O.engine_of("cache", PORTS) is None and O.engine_of("-", PORTS) is None and O.engine_of("serveur:b", PORTS) is None and O.engine_of(None, PORTS) is None, "cache, refus et autre serveur : aucun moteur local")
def rq(model, inst, tps, dt=60, status=200, ttft=300, tok=100):
    return {"model": model, "instance": inst, "ts": NOW - dt, "tps": tps, "status": status, "ttft_ms": ttft, "out_tok": tok}
ROWS = [rq("gemma4:12b", "127.0.0.1:11434", 50), rq("gemma4:12b", "127.0.0.1:11434", 54), rq("gemma4:12b", "127.0.0.1:11434", 52, ttft=500),
        rq("gemma4:12b", "127.0.0.1:11434", None, status=500), rq("qwen3:30b-a3b", "127.0.0.1:11601", 15.5, ttft=900), rq("qwen3:30b-a3b", "127.0.0.1:11601", 14.5, ttft=1100),
        rq("x", "cache", 999), rq("y", "serveur:b", 80), rq("vieux", "127.0.0.1:11434", 5, dt=90000)]
S = O.engine_stats(ROWS, NOW, PORTS)
ok(S["ollama"]["requests"] == 4 and S["ollama"]["errors"] == 1 and S["ollama"]["tps"] == 52 and S["ollama"]["ttft_ms"] == 300 and S["ollama"]["out_tok"] == 300, "Ollama : 4 requêtes dont 1 erreur, médiane 52 jetons/s")
ok(S["llamacpp"]["requests"] == 2 and S["llamacpp"]["tps"] == 15.0 and S["llamacpp"]["ttft_ms"] == 1000 and S["strata"]["requests"] == 0 and S["strata"]["tps"] is None, "llama.cpp : médiane de deux mesures ; Strata : rien")
ok(S["ollama"]["models"] == [{"name": "gemma4:12b", "count": 4, "tps": 52}] and len(S["ollama"]["hours"]) == 24 and S["ollama"]["hours"][23]["n"] == 4 and S["ollama"]["hours"][0]["tps"] is None,
   "modèles les plus demandés et 24 tranches (cache, autre serveur et requêtes de plus de 24 h exclus)")
ok(O.median([]) is None and O.median([3, 1, 2]) == 2 and O.median([1, 3]) == 2.0, "médiane")

# ---------------------------------------------------------------- meilleur moteur par modèle
MODELS = [
    {"name": "gemma4:12b", "weights": int(8.1 * GIB), "moe": False, "verdict": "gpu", "ctx": 8192, "kv": "f16", "tps": 50.0, "measured": 52.0, "engine": False, "current_fits": True},
    {"name": "gemma4:27b", "weights": int(15 * GIB), "moe": False, "verdict": "ajuste", "ctx": 4096, "kv": "q8_0", "tps": 26.0, "tps_current": 4.0, "measured": None, "engine": False, "current_fits": False},
    {"name": "qwen3:30b-a3b", "weights": int(17.3 * GIB), "moe": True, "verdict": "moe", "ctx": 8192, "kv": "q8_0", "tps": 21.0, "tps_overflow": 9.0, "n_cpu_moe": 12, "measured": None, "engine": False},
    {"name": "dense30:latest", "weights": int(22 * GIB), "moe": False, "verdict": "couches", "tps": 3.0, "measured": None, "engine": False},
    {"name": "geant:70b", "weights": int(40 * GIB), "moe": False, "verdict": "trop", "tps": None, "measured": None, "engine": False},
]
R = {r["name"]: r for r in O.routes(MODELS, [])}
ok(R["gemma4:12b"]["engine"] == "ollama" and R["gemma4:12b"]["state"] == "ok" and R["gemma4:12b"]["gap_pct"] == 4, "tient sur la carte : Ollama, écart mesuré / estimé +4 %")
ok(R["gemma4:27b"]["state"] == "todo" and "4096" in R["gemma4:27b"]["where"] and "q8_0" in R["gemma4:27b"]["where"], "tient avec un réglage non appliqué : à faire")
ok(R["qwen3:30b-a3b"]["engine"] == "llamacpp" and R["qwen3:30b-a3b"]["state"] == "todo" and R["qwen3:30b-a3b"]["go"] == "#llamacpp/engine", "modèle à experts trop gros sans moteur : llama.cpp, à faire")
ok(R["dense30:latest"]["state"] == "limit" and R["geant:70b"]["engine"] is None and R["geant:70b"]["state"] == "limit", "débordement par couches et modèle trop gros : limites du matériel")
slow = O.routes([dict(MODELS[0], measured=30.0)], [])[0]
ok(slow["state"] == "slow" and slow["gap_pct"] == -40, "débit mesuré à 60 % de l'estimation : signalé")
ENG = [{"id": "qwen", "model": "qwen3:30b-a3b", "port": 11601, "source": "ollama", "n_cpu_moe": 12, "want_moe": 12, "ctx": 8192, "kv": "q8_0", "flash": True, "cache_reuse": 256, "status": {"state": "ready", "error": "", "rss": 7 * GIB}},
       {"id": "strata", "model": "qwen3.6:35b-a3b", "port": 11690, "source": "strata", "status": {"state": "ready", "error": ""}}]
R2 = {r["name"]: r for r in O.routes([dict(MODELS[2], engine=True)], ENG)}
ok(R2["qwen3:30b-a3b"]["state"] == "ok" and R2["qwen3.6:35b-a3b"]["engine"] == "strata" and R2["qwen3.6:35b-a3b"]["go"] == "#strata/overview", "moteur créé : en place ; modèle servi par Strata ajouté à la liste")

# ---------------------------------------------------------------- actions : machine cible, rien de réglé
BAD_PLAN = {"verdict": "bad", "mode": "short", "verdict_text": "Non viable sur cette machine : Strata garde en mémoire système une copie de tous les experts (17,5 Gio) et il manque environ 9,1 Gio de mémoire système."}
CHECKS = [{"id": "gpu_power:0000:03:00.0", "state": "info", "fix": "amd_power", "text": "La carte gère ses fréquences automatiquement."},
          {"id": "mem_channels", "state": "warn", "fix": "", "text": "Une seule barrette de mémoire."}, {"id": "governor", "state": "ok", "fix": "", "text": "Fréquence du processeur : performance."},
          {"id": "swappiness", "state": "warn", "fix": "swappiness", "text": "vm.swappiness vaut 60."}]
C = {"hw": {"vram": 16 * GIB, "gpus": ["AMD Radeon RX 7800 XT"], "ram_total": int(15.4 * GIB), "ram_avail": int(13.8 * GIB), "calibrated": False, "ram_measured": False},
     "settings": {"ctx": 8192, "parallel": 1, "kv": "f16"}, "env": {}, "models": MODELS, "engines": [], "llama": {"installed": False},
     "strata": {"installed": False, "enabled": False, "plan": BAD_PLAN, "health": False, "name": "qwen3.6:35b-a3b"}, "ollama": {"service": "active", "version": "0.40.15", "running": []},
     "checks": CHECKS, "kv": {"current": "f16", "items": [{"model": "gemma4:27b", "kv": "q8_0", "ctx": 4096, "tps_now": 4.0, "tps_after": 26.0, "text": "gemma4:27b déborde ; en q8_0 il tient."}]},
     "parallel": {"parallel": 1, "profile": {"requests": 80}, "advice": {"to": 2, "text": "40 % des demandes se chevauchent."}}, "warmup": {"boot": [], "times": []}, "predict": False, "profile": "", "rows": ROWS}
A = {a["id"]: a for a in O.actions(C)}
ok(A["check:mem_channels"]["state"] == "todo" and A["check:mem_channels"]["impact"] == "fort" and A["check:mem_channels"]["title"] == "Mémoire en double canal" and A["check:governor"]["state"] == "done",
   "contrôles de la machine : avertissement = à faire (poids fort), contrôle bon = en place")
ok(A["check:gpu_power:0000:03:00.0"]["state"] == "option" and A["check:gpu_power:0000:03:00.0"]["fix"] == "amd_power" and A["check:swappiness"]["fix"] == "swappiness" and A["check:swappiness"]["go"] == "#perf/tune",
   "information = option ; la correction en un clic est transmise")
ok(A["calib:gpu"]["state"] == "todo" and A["calib:ram"]["state"] == "todo" and A["calib:ram"]["impact"] == "moyen", "calibrage : carte et mémoire système à mesurer (un modèle déborde)")
ok(A["ollama:flash"]["state"] == "todo" and A["ollama:kv:gemma4:27b"]["state"] == "todo" and A["ollama:kv:gemma4:27b"]["gain"] == {"from": 4.0, "to": 26.0, "pct": 550} and "ollama:ctx:gemma4:27b" not in A,
   "Ollama : flash attention et cache de contexte quantifié (gain chiffré, sans doublon avec le contexte)")
ok(A["ollama:quant:dense30:latest"]["state"] == "blocked" and A["ollama:trop:geant:70b"]["state"] == "blocked" and A["ollama:parallel"]["state"] == "todo" and A["ollama:parallel"]["title"] == "Parallélisme : passer à 2 requête(s)",
   "Ollama : limites du matériel signalées, parallélisme conseillé")
ok(A["ollama:warm"]["state"] == "todo" and A["ollama:profile"]["state"] == "option", "Ollama : préchauffage à faire, profil en option")
ok(A["llama:install"]["state"] == "todo" and A["llama:install"]["impact"] == "fort" and A["llama:create:qwen3:30b-a3b"]["gain"] == {"from": 9.0, "to": 21.0, "pct": 133},
   "llama.cpp : à installer, moteur à créer pour le modèle à experts (gain face au débordement par couches)")
ok(A["strata:viable"]["state"] == "blocked" and "17,5 Gio" in A["strata:viable"]["text"] and A["strata:alt"]["state"] == "option" and A["strata:alt"]["go"] == "#llamacpp/engine" and "strata:install" not in A,
   "Strata sur 16 Go de mémoire système : non viable, dit clairement, avec l'alternative llama.cpp")
L = O.actions(C)
ok(L[0]["state"] == "todo" and L[0]["impact"] == "fort" and [a["state"] for a in L] == sorted([a["state"] for a in L], key=lambda s: O.ORDER_STATE[s]), "classement : à faire d'abord, poids fort en tête")
sc = O.score(L)
ok(sc["todo"] == 10 and sc["done"] == 1 and sc["blocked"] == 3 and sc["option"] == 3 and sc["score"] == 8, "score : 2 points en place sur 26 (options et limites du matériel hors compte)")

# ---------------------------------------------------------------- actions : tout réglé
C2 = dict(C, env={"OLLAMA_FLASH_ATTENTION": "1"}, llama={"installed": True, "tag": "b6000", "backend": "vulkan"}, engines=ENG[:1],
          models=[MODELS[0], dict(MODELS[1], current_fits=True), dict(MODELS[2], engine=True)], kv={"current": "q8_0", "items": []},
          parallel={"parallel": 2, "profile": {"requests": 80}, "advice": None}, warmup={"boot": ["gemma4:12b"], "times": []}, profile="equilibre",
          checks=[dict(c, state="ok") for c in CHECKS], hw=dict(C["hw"], calibrated=True, ram_measured=True))
A2 = {a["id"]: a for a in O.actions(C2)}
ok(all(A2[k]["state"] == "done" for k in ("ollama:flash", "ollama:kv", "ollama:parallel", "ollama:warm", "ollama:profile", "llama:install", "llama:moe:qwen", "calib:gpu", "calib:ram")),
   "tout en place : flash attention, cache quantifié, parallélisme, préchauffage, profil, moteur réglé, calibrages")
ok(O.score(O.actions(C2))["score"] == 100 and O.score(O.actions(C2))["todo"] == 0 and O.score([])["score"] == 100, "score 100 quand plus rien n'est à faire")
A3 = {a["id"]: a for a in O.actions(dict(C2, engines=[dict(ENG[0], n_cpu_moe=20, flash=False, cache_reuse=0)]))}
ok(A3["llama:moe:qwen"]["state"] == "todo" and "20" in A3["llama:moe:qwen"]["text"] and A3["llama:flash:qwen"]["state"] == "todo" and A3["llama:reuse:qwen"]["state"] == "option",
   "moteur trop prudent : experts à remettre sur la carte, flash attention, réutilisation des invites en option")
A4 = {a["id"]: a for a in O.actions(dict(C2, engines=[dict(ENG[0], n_cpu_moe=4)]))}
ok(A4["llama:moe:qwen"]["impact"] == "fort" and "saturation" in A4["llama:moe:qwen"]["title"], "moteur trop ambitieux : risque de saturation de la mémoire vidéo")
slack = lambda **k: {a["id"]: a for a in O.actions(dict(C2, engines=[dict(ENG[0], **k)]))}["llama:moe:qwen"]["state"]
ok(slack(n_cpu_moe=13) == "done" and slack(n_cpu_moe=14) == "todo" and slack(want_moe=None, n_cpu_moe=30) == "done", "une couche de marge est tolérée ; sans calcul possible (GGUF local), aucun reproche")
A5 = {a["id"]: a for a in O.actions(dict(C2, engines=[dict(ENG[0], status={"state": "failed", "error": "mémoire vidéo insuffisante"})]))}
ok(A5["llama:err:qwen"]["state"] == "todo" and A5["llama:err:qwen"]["text"] == "mémoire vidéo insuffisante", "moteur en échec : en tête, avec son message")

# ---------------------------------------------------------------- Open WebUI : tâches de fond
wa = lambda w: next((a for a in O.machine_actions(dict(C, webui=w)) if a["id"] == "webui:tasks"), None)
ok(wa({"deployed": False}) is None and wa(None) is None, "Open WebUI absent : aucune action sur ses tâches de fond")
ok(wa({"deployed": True, "task_model": "", "candidates": ["llama3.2:3b"]})["state"] == "todo" and "llama3.2:3b convient" in wa({"deployed": True, "task_model": "", "candidates": ["llama3.2:3b"]})["text"]
   and wa({"deployed": True, "task_model": "", "candidates": ["llama3.2:3b"]})["go"] == "#webui/engines", "tâches de fond sur le modèle principal : à confier à un petit modèle installé")
ok(wa({"deployed": True, "task_model": "llama3.2:3b", "candidates": []})["state"] == "done" and wa({"deployed": True, "task_model": "", "candidates": []})["state"] == "option"
   and wa({"deployed": True, "task_model": "", "candidates": []})["go"] == "#models/add", "déjà confiées : en place ; aucun petit modèle : en option, avec le lien pour en installer un")
# ---------------------------------------------------------------- Strata viable (32 Go) : installer, activer, en service
OK_PLAN = {"verdict": "ok", "mode": "resident", "verdict_text": "Recommandé : les experts les plus utilisés restent sur la carte."}
st = lambda **k: dict(C2, strata=dict({"installed": False, "enabled": False, "plan": OK_PLAN, "health": False, "name": "qwen3.6:35b-a3b"}, **k))
ids = lambda c: {a["id"]: a["state"] for a in O.actions(c)}
ok(ids(st())["strata:viable"] == "done" and ids(st())["strata:install"] == "todo" and "pas mesuré" in {a["id"]: a for a in O.actions(st())}["strata:install"]["text"], "plan viable : installer (gain non mesuré, dit tel quel)")
ok(ids(st(installed=True))["strata:enable"] == "todo" and ids(st(installed=True, enabled=True, health=True))["strata:enable"] == "done" and ids(st(installed=True, enabled=True))["strata:health"] == "todo",
   "installé : activer ; actif et sain : en place ; actif sans réponse : à faire")
on = {a["id"]: a for a in O.actions(dict(st(installed=True, enabled=True, health=True), models=MODELS, engines=[]))}
ok(on["ollama:annexe"]["state"] == "done" and "ollama:flash" not in on and on["llama:create:qwen3:30b-a3b"]["state"] == "blocked", "Strata actif : Ollama en annexe, un moteur llama.cpp manquerait de mémoire vidéo")
ok(ids(dict(C2, hw={"vram": 0}, strata={"plan": None}))["strata:nogpu"] == "na" and ids(dict(C2, hw={"vram": 0}, strata={"plan": None}))["llama:nogpu"] == "na", "sans carte : Strata et llama.cpp sans objet")

# ---------------------------------------------------------------- document complet
D = O.build(dict(C, engines=ENG, live={"gpus": []}), NOW)
E = {e["id"]: e for e in D["engines"]}
ok([e["id"] for e in D["engines"]] == ["ollama", "llamacpp", "strata"] and E["ollama"]["state"] == "En service" and E["ollama"]["kind"] == "ok" and E["ollama"]["stats"]["requests"] == 4, "trois moteurs, Ollama en service avec ses 4 requêtes")
ok(E["llamacpp"]["state"] == "Non installé" and E["llamacpp"]["stats"]["tps"] == 15.0 and E["strata"]["state"] == "Non viable sur cette machine" and E["strata"]["kind"] == "warn", "llama.cpp non installé, Strata non viable")
ok(E["ollama"]["todo"] == len([a for a in D["actions"] if a["engine"] == "ollama" and a["state"] == "todo"]) and all(a["engine"] == "strata" for a in E["strata"]["actions"]), "chaque moteur porte ses propres actions")
ok(D["headline"] == {"model": "gemma4:12b", "engine": "ollama", "requests": 4, "measured": 52, "estimated": 50.0, "pct": 104, "stale": False, "best_engine": "ollama"}, "modèle le plus demandé : 52 jetons/s mesurés pour 50 estimés")
H2 = O.headline([{"name": "granite4.2:8b", "tps": 1.7, "engine": "ollama"}], {"ollama": {"models": [{"name": "granite4.2:8b", "count": 3724, "tps": 50.9}]}})
ok(H2["stale"] is True and H2["pct"] is None and H2["measured"] == 50.9, "débit mesuré 30 fois au-dessus de l'estimation (mesure d'avant un changement de moteur) : pas de pourcentage trompeur")
ok(D["hardware"]["class"] == "gpu-m" and D["score"]["score"] == O.score(D["actions"])["score"] and D["t"] == int(NOW) and O.build({}, NOW)["headline"] is None, "document : matériel, score, horodatage ; vide sans erreur")
E2 = {e["id"]: e for e in O.build(dict(C2, llama={"installed": True, "tag": "b6000"}), NOW)["engines"]}
ok(E2["llamacpp"]["state"] == "1 moteur(s), 1 chargé(s)" and E2["llamacpp"]["loaded"][0]["size"] == 7 * GIB and E2["llamacpp"]["version"] == "b6000", "llama.cpp installé : un moteur chargé, mémoire résidente")
E3 = {e["id"]: e for e in O.build(dict(st(installed=True, enabled=True, health=True), ollama={"service": "active"}), NOW)["engines"]}
ok(E3["ollama"]["state"] == "Annexe sur le processeur" and E3["strata"]["state"] == "En service" and E3["strata"]["loaded"][0]["name"] == "qwen3.6:35b-a3b", "Strata d'abord : Ollama en annexe, Strata en service")
ok({e["id"]: e for e in O.build(dict(C, ollama={"service": "failed"}), NOW)["engines"]}["ollama"]["kind"] == "err", "Ollama arrêté : signalé")

# ================================================================ console : contexte, route HTTP, droits, cache
import server
os.makedirs(os.path.join(tmp, "state"), exist_ok=True)
server.AUDIT_FILE = os.path.join(tmp, "audit.jsonl")
server.FIT_FILE = os.path.join(ETC, "fit.json"); server.ENGINES_FILE = os.path.join(ETC, "engines.json"); server.LLAMA_GLOBAL = os.path.join(ETC, "llama.json")
server.CONTEXT_FILE = os.path.join(ETC, "model-context.json"); server.STRATA_CONF = os.path.join(ETC, "strata.json"); server.WARMUP_FILE = os.path.join(ETC, "warmup.json")
server.ACCEL_FILE = os.path.join(ETC, "perf2.json")
server.save_users({"admin": dict(server.hash_password("Secret-123"), role="admin", linux=False, rev="r0", created=1, updated=1),
                   "jean": dict(server.hash_password("Secret-456"), role="utilisateur", linux=False, rev="r1", created=1, updated=1)})
server.gpu_inventory = lambda: [{"description": "AMD Radeon RX 7800 XT", "total": "16.0 GiB", "library": "ROCm", "key": "k"}]
GPUS = [{"pci": "0000:03:00.0", "vendor": "AMD", "name": "AMD Radeon RX 7800 XT", "mem_total": 16368 * 1048576, "mem_used": 9 * GIB, "util": 40, "temp": 61, "power": 180}]
server.gpu_metrics = lambda: GPUS
server.meminfo = lambda: {"MemTotal": 15872 * 1048576, "MemAvailable": int(13.8 * GIB)}
ENV = {}
server.read_env = lambda: dict(ENV)
server.run = lambda cmd, timeout=10, **kw: "active\n" if cmd[:2] == ["systemctl", "is-active"] and cmd[2] == "ollama.service" else "inactive\n" if cmd[:2] == ["systemctl", "is-active"] else ""
server.sys_view = lambda: [{"id": "mem_channels", "state": "warn", "fix": "", "text": "Une seule barrette de mémoire."}]
server.ollama_version = lambda: "0.40.15"
QWEN = {"general.architecture": "qwen3moe", "general.parameter_count": 30532122624, "qwen3moe.block_count": 48, "qwen3moe.embedding_length": 2048, "qwen3moe.attention.head_count": 32, "qwen3moe.attention.head_count_kv": 4,
        "qwen3moe.attention.key_length": 128, "qwen3moe.attention.value_length": 128, "qwen3moe.context_length": 40960, "qwen3moe.expert_count": 128, "qwen3moe.expert_used_count": 8, "qwen3moe.expert_feed_forward_length": 768}
GEMMA = {"general.architecture": "gemma3", "general.parameter_count": 12e9, "gemma3.block_count": 48, "gemma3.embedding_length": 3840, "gemma3.attention.head_count": 16, "gemma3.attention.head_count_kv": 8, "gemma3.attention.key_length": 256, "gemma3.context_length": 131072}
INFO = {"gemma4:12b": GEMMA, "qwen3:30b-a3b": QWEN}
TAGS = [{"name": "gemma4:12b", "size": int(8.1 * GIB), "digest": "g"}, {"name": "qwen3:30b-a3b", "size": int(17.3 * GIB), "digest": "q"}]
N_TAGS = {"n": 0}
def fake_ollama_json(method, path, body=None, timeout=15, addr=None):
    if path == "/api/tags": N_TAGS["n"] += 1; return 200, {"models": TAGS}
    if path == "/api/show": return 200, {"model_info": INFO.get(body["model"], {})}
    if path == "/api/ps": return 200, {"models": [{"name": "gemma4:12b", "size": int(9 * GIB), "size_vram": int(9 * GIB)}]}
    raise OSError("refusé : " + path)
server.ollama_json = fake_ollama_json
T = time.time()
server.read_requests = lambda n=5000: [dict(r, ts=T - 60) for r in ROWS[:6]]

ctx = server.optimize_context()
ok(ctx["hw"]["vram"] == 16 * GIB and ctx["hw"]["cores"] == os.cpu_count() and ctx["ollama"]["service"] == "active" and ctx["ollama"]["running"][0]["name"] == "gemma4:12b", "contexte : matériel, service Ollama, modèle chargé")
ok({m["name"]: m["verdict"] for m in ctx["models"]} == {"gemma4:12b": "gpu", "qwen3:30b-a3b": "moe"} and ctx["strata"]["plan"]["verdict"] == "bad" and ctx["llama"]["installed"] is False,
   "contexte : verdicts de l'ajustement, plan Strata de la machine, moteur llama.cpp absent")
q = next(m for m in ctx["models"] if m["name"] == "qwen3:30b-a3b")
ok(q["tps"] and q["tps_overflow"] and q["tps"] > q["tps_overflow"] and q["n_cpu_moe"] > 0, "ligne d'ajustement : débit avec experts en mémoire système supérieur au débordement par couches")
d = server.optimize_view(0)
ids = {a["id"]: a for a in d["actions"]}
ok(ids["llama:install"]["state"] == "todo" and ids["llama:create:qwen3:30b-a3b"]["gain"]["to"] == q["tps"] and ids["strata:viable"]["state"] == "blocked" and ids["check:mem_channels"]["state"] == "todo",
   "machine cible : installer llama.cpp, créer le moteur de Qwen3, Strata non viable, mémoire en canal simple")
ok(d["engines"][0]["stats"]["requests"] == 6 and d["engines"][1]["stats"]["requests"] == 0 and d["engines"][0]["loaded"][0]["vram"] == int(9 * GIB) and d["live"]["gpus"][0]["temp"] == 61 and d["headline"]["model"] == "gemma4:12b",
   "moteurs : statistiques du journal (aucun moteur déclaré : tout est compté pour Ollama), modèle chargé, mesures de la carte en direct")
n0 = N_TAGS["n"]; server.optimize_view(15); same = N_TAGS["n"] == n0; server.optimize_view(0)
ok(same and N_TAGS["n"] > n0, "document gardé 15 secondes, recalculé à la demande")
json.dump({"exclusive": True, "engines": [{"id": "qwen", "model": "qwen3:30b-a3b", "port": 11601, "source": "ollama", "n_cpu_moe": q["n_cpu_moe"], "ctx": 8192, "kv": "q8_0", "flash": True}]}, open(server.ENGINES_FILE, "w"))
ok(server.optimize_context()["engines"][0]["want_moe"] == q["n_cpu_moe"] and server.engine_want_moe({"model": "gemma4:12b"}) is None and server.engine_want_moe({"model": "x", "source": "local"}) is None,
   "couches d'experts calculées pour les réglages du moteur lui-même ; rien pour un modèle dense ou un GGUF local")
ids = {a["id"]: a for a in server.optimize_view(0)["actions"]}
dd = server.optimize_view(0)
ok("llama:create:qwen3:30b-a3b" not in ids and ids["llama:moe:qwen"]["state"] == "done" and dd["engines"][0]["stats"]["requests"] == 4 and dd["engines"][1]["stats"]["requests"] == 2,
   "moteur déclaré avec les réglages calculés : l'action disparaît, le moteur est en place, ses 2 requêtes lui sont attribuées")

httpd = server.make_server(0, server.Handler); port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
def req(method, path, cookie="", body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    hd = {"X-OB": "1", "Content-Type": "application/json"}
    if cookie: hd["Cookie"] = cookie
    try:
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=hd)
        r = c.getresponse(); out = r.read(); cookies = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
    finally: c.close()
    try: return r.status, cookies, json.loads(out or b"{}")
    except ValueError: return r.status, cookies, {}
def login(u, p):
    _, ck, _ = req("POST", "/api/login", body={"user": u, "password": p}); return next(c.split(";")[0] for c in ck if c.startswith("ob_session="))
adm, usr = login("admin", "Secret-123"), login("jean", "Secret-456")
stt, _, d = req("GET", "/api/optimize?refresh=1", adm)
ok(stt == 200 and d["hardware"]["class"] == "gpu-m" and len(d["engines"]) == 3 and isinstance(d["score"]["score"], int) and d["routes"][0]["name"] == "gemma4:12b", "GET /api/optimize (administrateur)")
ok(req("GET", "/api/optimize", usr)[0] == 403 and req("GET", "/api/optimize")[0] == 401, "utilisateur simple : 403 ; sans session : 401")
print("\n%d vérifications réussies" % n)
