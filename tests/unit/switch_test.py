#!/usr/bin/env python3
"""Assistant de bascule (Performance > Assistant de bascule) : besoin, débit en parallèle, évaluation d'Ollama, llama.cpp, Strata et vLLM,
limites, effets sur Open WebUI, moteur conseillé ; puis la console (catalogue, comparaison, bascule appliquée, refus, droits) et le
modèle des tâches de fond d'Open WebUI, sur la machine cible simulée : Radeon RX 7800 XT 16 Go + 16 Go de mémoire système."""
import http.client, json, os, sys, tempfile, threading, time
sys.dont_write_bytecode = True
tmp = tempfile.mkdtemp(); ETC = os.path.join(tmp, "etc"); os.makedirs(ETC)
os.environ.update(OB_ETC=ETC, OB_STATE=os.path.join(tmp, "state"), OB_MODELS=os.path.join(tmp, "models"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import switch_cases as C
from switch_cases import W, fit, GIB, NOW
n = 0
def ok(c, m):
    global n; n += 1; print("[%02d] %s - %s" % (n, "OK  " if c else "ÉCHEC", m), flush=True)
    if not c: sys.exit(1)
def raises(fn):
    try: fn()
    except ValueError: return True
    return False
opt = lambda ev, tech: next(o for o in ev["options"] if o["tech"] == tech)
texts = lambda items: " | ".join(x["text"] for x in items)
levels = lambda o, lv: [l for l in o["limits"] if l["level"] == lv]

# ---------------------------------------------------------------- besoin
nd = W.need_clean({})
ok(nd == {"usage": "chat", "ctx": 8192, "parallel": 1, "tools": False, "images": False, "docs": False}, "besoin par défaut : conversation, 8192 jetons, une requête")
ok(W.need_clean({"usage": "agent"})["ctx"] == 32768 and W.need_clean({"usage": "agent"})["tools"] and W.need_clean({"usage": "api"})["parallel"] == 4 and W.need_clean({"usage": "docs"})["docs"], "chaque usage apporte son contexte, son parallélisme et ses besoins")
ok(W.need_clean({"usage": "chat", "ctx": "16384", "parallel": "3", "tools": "1", "images": "0", "docs": True}) == {"usage": "chat", "ctx": 16384, "parallel": 3, "tools": True, "images": False, "docs": True}, "valeurs de l'écran (texte) acceptées")
ok(raises(lambda: W.need_clean({"usage": "jeu"})) and raises(lambda: W.need_clean({"ctx": 5000})) and raises(lambda: W.need_clean({"parallel": 9})) and raises(lambda: W.need_clean({"parallel": "x"})), "usage, contexte ou parallélisme hors liste : refusés")
ok([u["id"] for u in W.usages()] == ["chat", "agent", "docs", "api"] and all(u["label"] and u["text"] for u in W.usages()), "catalogue des usages dans l'ordre de l'écran")
ok(W.vendor(["AMD Radeon RX 7800 XT"]) == "amd" and W.vendor(["NVIDIA GeForce RTX 4090"]) == "nvidia" and W.vendor(["Intel Arc A770"]) == "intel" and W.vendor([]) == "", "fabricant de la carte d'après son nom")
ok(W.load_seconds(17.3 * GIB) == 19 and W.load_seconds(0) == 1, "chargement à froid : taille du fichier à 1 Go/s")

# ---------------------------------------------------------------- débit en parallèle
hw = fit.resolve_hw(C.RX7800, {})
one = fit.scenario(C.DENSE, hw, 8192, "q8_0", 1); four = fit.scenario(C.DENSE, hw, 8192, "q8_0", 4)
t1, t4 = fit.throughput(C.DENSE, one, hw), fit.throughput(C.DENSE, four, hw)
ok(t1 == {"n": 1, "each": one["tps"], "total": one["tps"]}, "une requête : le débit du scénario, inchangé")
ok(t4["n"] == 4 and t4["each"] < t1["each"] and t1["each"] * 2 < t4["total"] < t1["each"] * 4 and abs(t4["total"] - 4 * t4["each"]) < 0.5, "quatre requêtes : chacune ralentit, le cumul dépasse deux fois une seule sans atteindre quatre")
moe4 = fit.scenario(C.MOE, hw, 8192, "q8_0", 4, "moe", n_cpu_moe=14); moe1 = fit.scenario(C.MOE, hw, 8192, "q8_0", 1, "moe", n_cpu_moe=14)
ok(fit.throughput(C.MOE, moe4, hw)["total"] / fit.throughput(C.MOE, moe1, hw)["each"] < t4["total"] / t1["each"], "experts en mémoire système : le parallélisme rapporte moins (chaque requête lit ses propres experts)")
lay = fit.scenario(C.BIG, hw, 8192, "q8_0", 2, "layers", gpu_frac=0.8)
ok(fit.throughput(C.BIG, lay, hw)["each"] is not None and fit.throughput(C.DENSE, dict(four, tps=None), hw) == {"n": 4, "each": None, "total": None}, "débordement par couches chiffré ; débit inconnu : rien d'inventé")
ok(fit.throughput(C.DENSE, four, hw, loss=0.05)["total"] > t4["total"], "moins de perte par requête (lots continus) : cumul plus élevé")

# ---------------------------------------------------------------- journal : mesures par moteur, alternance
ports = W.ports_of([C.ENGINE, {"id": "strata", "source": "strata", "port": 11690}, {"id": "x"}])
ok(ports == {"127.0.0.1:11601": "llamacpp", "127.0.0.1:11690": "strata"}, "adresses des moteurs")
got = W.measured(C.TRAFFIC, NOW, ports, "qwen3:30b-a3b")
ok(got == {"ollama": {"tps": 6.2, "n": 12, "ttft_ms": 500}}, "débit mesuré par moteur pour ce modèle (médiane, 3 réponses au moins)")
ok(W.measured(C.TRAFFIC[:4], NOW, ports, "qwen3:30b-a3b") == {} and W.measured(C.TRAFFIC, NOW + 9 * 86400, ports, "qwen3:30b-a3b") == {}, "trop peu de réponses, ou trop anciennes : pas de mesure")
alt = W.alternation(C.TRAFFIC, NOW, "qwen3:30b-a3b")
ok(alt["requests"] == 18 and alt["others"] == 6 and alt["share"] == 33 and alt["names"] == ["qwen3:14b"] and alt["switches_day"] > 1, "alternance : un tiers des demandes pour un autre modèle, embeddings ignorés")
ok(W.alternation([], NOW, "x") == {"requests": 0, "others": 0, "share": 0, "switches_day": 0.0, "names": []}, "journal vide : aucune alternance")

# ---------------------------------------------------------------- machine cible : modèle à experts, conversation
ev = W.evaluate(C.ctx(C.MOE, {"usage": "chat"}, rows=C.TRAFFIC), NOW)
o, l, s, v = (opt(ev, t) for t in W.TECHS)
ok([x["tech"] for x in ev["options"]] == list(W.TECHS) and ev["current"] == "ollama" and ev["recommended"] == "llamacpp" and l["recommended"] and not o["recommended"], "quatre moteurs comparés ; Ollama en place, llama.cpp conseillé")
ok(o["state"] == "warn" and "couches sur la carte" in o["where"] and o["first"] == "lente" and o["memory"]["ram"] > 0 and o["apply"], "Ollama : déborde par couches, possible mais avec réserves")
ok(l["state"] == "ok" and l["settings"]["n_cpu_moe"] > 0 and l["settings"]["kv"] == "q8_0" and l["perf"]["each"] > o["perf"]["each"] and l["memory"]["vram"] <= 16 * GIB * fit.VRAM_USABLE, "llama.cpp : experts en mémoire système, plus rapide qu'Ollama, tient sur la carte")
ok(ev["gain_pct"] == round(100 * (l["perf"]["each"] - o["perf"]["each"]) / o["perf"]["each"]) and "% de débit en plus que Ollama" in ev["summary"], "gain annoncé = écart des deux estimations")
ok(l["prereq"] and not l["apply"] and l["steps"] and "Créer un moteur llama.cpp pour qwen3:30b-a3b" in l["steps"][0], "programme llama.cpp absent : préalable affiché, bascule non applicable telle quelle")
ok("33 % des demandes de la semaine visent d'autres modèles (qwen3:14b)" in texts(levels(l, "warn")) and "chargement d'environ 19 s" in texts(l["limits"]), "limite chiffrée : alternance avec les autres modèles et prix du chargement")
ok(l["settings"]["idle_min"] == 15 and not l["settings"]["boot"] and l["settings"]["cache_reuse"] == 256 and l["settings"]["mlock"] and any("S'arrête après 15 minutes" in t for t in l["tuning"]), "réglages du moteur : arrêt après inactivité (carte partagée), cache d'invites réutilisé, experts verrouillés")
ok(s["state"] == "bad" and not s["viable"] and "11,0 Gio de mémoire système" in texts(levels(s, "bad")) and s["perf"]["each"] is None and not s["apply"], "Strata : non viable avec 16 Go de mémoire système, aucun débit annoncé")
ok(v["integrated"] is False and not v["apply"] and not v["viable"] and "sans débordement" in texts(levels(v, "bad")) and "Carte AMD" in texts(v["limits"]) and "seconde copie" in texts(v["limits"]), "vLLM : non intégré, le modèle ne tient pas entier sur la carte, carte AMD et format des poids signalés")
ok(any("n'est pas calibrée" in x for x in ev["notes"]) and any("débit mesuré (6,2 jetons/s) est loin de l'estimation" in x for x in ev["notes"]), "notes : carte non calibrée, mesure loin de l'estimation")
ok(o["measured"] == {"tps": 6.2, "n": 12, "ttft_ms": 500} and l["measured"] is None, "mesure affichée pour le moteur qui a servi le modèle")

# ---------------------------------------------------------------- Open WebUI : plugins et tâches de fond
wu = {x["name"]: x for x in l["webui"]}
ok(wu["Liste des modèles"]["state"] == "ok" and wu["Outils"]["state"] == "ok" and "2 outil(s) installé(s)" in wu["Outils"]["text"], "llama.cpp : le modèle garde son nom, les outils passent par la traduction du moteur")
ok(wu["Assistant PowerPoint"]["state"] == "info" and "au moins 16384" in wu["Assistant PowerPoint"]["text"], "assistant PowerPoint : contexte de 8192 trop court (simple note tant que les outils ne sont pas demandés)")
ok(wu["Tâches de fond"]["state"] == "warn" and wu["Tâches de fond"].get("go") == "#webui/engines" and wu["Bouton « réflexion »"]["state"] == "ok", "tâches de fond : gênantes avec une requête à la fois et des experts en mémoire système")
ag = W.evaluate(C.cases()["moe_agent_ready"], NOW); la = opt(ag, "llamacpp"); wa = {x["name"]: x for x in la["webui"]}
ok(la["apply"] and not la["prereq"] and wa["Assistant PowerPoint"]["state"] == "ok" and "32768" in wa["Assistant PowerPoint"]["text"], "usage agents, programme installé : bascule applicable, contexte suffisant pour l'assistant PowerPoint")
ok(any("« raw », « suffix », « context »" in x["text"] for x in la["limits"]), "usage agents : le refus du mode brut est rappelé")
en = W.evaluate(C.cases()["moe_engine"], NOW); le, oe = opt(en, "llamacpp"), opt(en, "ollama")
ok(en["current"] == "llamacpp" and le["current"] and le["measured"]["tps"] == 21.0 and "Modifier le moteur « qwen30 »" in le["steps"][0] and le["settings"]["boot"] and le["settings"]["idle_min"] == 0, "moteur existant : modification proposée ; seul modèle demandé, il reste chargé")
ok("Supprimer le moteur llama.cpp « qwen30 »" in oe["steps"][0] and {x["name"]: x for x in oe["webui"]}["Liste des modèles"]["state"] == "warn", "retour à Ollama : le moteur est supprimé ; Open WebUI réglé sur « llama.cpp seulement » signalé")
ok("confiés à llama3.2:3b" in {x["name"]: x for x in le["webui"]}["Tâches de fond"]["text"] and {x["name"]: x for x in le["webui"]}["Tâches de fond"]["state"] == "ok", "modèle de tâches de fond déjà choisi : plus d'attente")
same = W.evaluate(C.ctx(C.MOE, {"usage": "chat"}, engines=[dict(C.ENGINE, **le["settings"])], llama={"installed": True, "caps": {}}, rows=C.rows([("qwen3:30b-a3b", "127.0.0.1:11601", 21.0, 8)])), NOW)
ok(not opt(same, "llamacpp")["steps"] and not opt(same, "llamacpp")["apply"] and "rien à changer" in same["summary"], "moteur déjà réglé pour ce besoin : rien à changer")

# ---------------------------------------------------------------- besoins non couverts
di = W.evaluate(C.cases()["moe_docs_images"], NOW); ld = opt(di, "llamacpp")
ok(ld["state"] == "bad" and "ne lit pas les images" in texts(levels(ld, "bad")) and "ne sait pas placer les experts" in texts(levels(ld, "bad")) and "--jinja" not in texts(ld["limits"]), "images demandées et llama-server trop ancien : llama.cpp écarté")
ok(any("ne lit pas les images, quel que soit le moteur" in x for x in di["notes"]) and "embeddings restent servis par Ollama" in texts(ld["limits"]) and "au plus 4 requêtes simultanées" in texts(opt(di, "strata")["limits"]), "modèle sans vision signalé ; embeddings et plafond de Strata rappelés")
ok({x["name"]: x for x in opt(di, "ollama")["webui"]}["Tâches de fond"]["state"] == "ok", "six requêtes simultanées : les tâches de fond passent en parallèle")
dc = W.evaluate(C.cases()["dense_chat"], NOW)
ok(dc["recommended"] == "ollama" and opt(dc, "llamacpp")["gainless"] and not opt(dc, "ollama")["steps"] and "rien à changer" in dc["summary"] and opt(dc, "vllm")["would"] == "warn", "modèle dense qui tient sur la carte : Ollama reste conseillé, llama.cpp sans gain, vLLM sans intérêt pour une requête")
da = W.evaluate(C.cases()["dense_api"], NOW); oa = opt(da, "ollama")
ok(oa["settings"]["kv"] == "q8_0" and oa["perf"]["n"] == 4 and oa["perf"]["total"] > oa["perf"]["each"] and any("de 1 à 4 requête(s)" in x for x in oa["steps"]) and not any("cache de contexte d'Ollama de" in x for x in oa["steps"]),
   "applications : quatre requêtes, débit cumulé ; le cache déjà en q8_0 n'est pas ramené en arrière")
ok("image jointe est refusée" in texts(opt(da, "llamacpp")["limits"]) and "communs à tous les modèles d'Ollama" in texts(oa["limits"]), "modèle de vision : perte des images avec llama.cpp ; réglages communs d'Ollama rappelés")
big = W.evaluate(C.cases()["dense_big"], NOW)
ok(big["recommended"] is None and "Aucun moteur ne couvre" in big["summary"] and opt(big, "llamacpp")["state"] == "bad" and not opt(big, "llamacpp")["viable"] and "n'a pas pu être lue (Le conteneur Open WebUI est arrêté)" in texts(opt(big, "ollama")["webui"]),
   "modèle dense trop gros pour ce contexte : aucun moteur conseillé ; plugins illisibles signalés")
sm = W.evaluate(C.cases()["small_ctx"], NOW)
ok(sm["need"]["ctx"] == 8192 and any("au plus 8192 jetons" in x for x in sm["notes"]) and opt(sm, "ollama")["webui"][0]["text"].startswith("Open WebUI n'est pas déployé"), "contexte ramené au maximum du modèle ; Open WebUI absent : rien à vérifier")
cp = W.evaluate(C.cases()["cpu_only"], NOW)
ok(opt(cp, "ollama")["where"] == "Sur le processeur, sans carte graphique" and opt(cp, "llamacpp")["state"] == "na" and opt(cp, "strata")["state"] == "na" and "demande une carte graphique" in texts(opt(cp, "vllm")["limits"]), "sans carte graphique : seul Ollama sert, sur le processeur")
nv = W.evaluate(C.cases()["nvidia_api"], NOW); vv = opt(nv, "vllm")
ok(vv["would"] == "ok" and vv["perf"]["total"] > opt(nv, "ollama")["perf"]["total"] and "Carte AMD" not in texts(vv["limits"]) and not vv["apply"] and nv["recommended"] == "ollama", "carte NVIDIA, quatre requêtes : vLLM à envisager (lots), mais jamais conseillé d'office")

# ---------------------------------------------------------------- Strata viable (32 Go)
sr = W.evaluate(C.cases()["strata_ready"], NOW); st = opt(sr, "strata")
ok(st["viable"] and st["state"] == "warn" and st["other_model"] and st["perf"]["low"] and st["perf"]["high"] > st["perf"]["low"] and st["apply"] and sr["recommended"] != "strata", "Strata viable : fourchette de débit, applicable, mais jamais conseillé d'office quand il change de modèle")
ok("qui répondra sous le nom « qwen3.6:35b-a3b », pas qwen3:30b-a3b" in texts(st["limits"]) and "(qwen3:14b) y deviennent très lents" in texts(st["limits"]) and "Images : lecteur sur processeur" in texts(st["limits"]) and st["settings"]["vision"] == "cpu",
   "Strata : autre modèle, Ollama en annexe, images sur le processeur")
ws = {x["name"]: x for x in st["webui"]}
ok(ws["Liste des modèles"]["state"] == "warn" and ws["Outils"]["state"] == "warn" and "à rebâtir" in ws["Assistant PowerPoint"]["text"] and ws["Bouton « réflexion »"]["state"] == "warn", "Strata et Open WebUI : nouveau nom, outils et filtre non vérifiés, assistant à rebâtir")
so = W.evaluate(C.cases()["strata_on"], NOW)
ok(so["recommended"] is None and "La carte est réservée à Strata" in so["summary"] and not opt(so, "ollama")["apply"] and opt(so, "ollama")["limits"][0]["go"] == "#strata/profile" and not opt(so, "llamacpp")["apply"] and not opt(so, "strata")["steps"],
   "profil Strata actif : Ollama et llama.cpp bloqués avec le lien vers le profil ; Strata déjà réglé")
ss = W.evaluate(C.cases()["strata_serving"], NOW); s2 = opt(ss, "strata")
ok(ss["current"] == "strata" and s2["current"] and s2["settings"]["ctx"] == 8192 and "8192 sera utilisé" in texts(s2["limits"]) and s2["measured"]["tps"] == 24.0 and s2["apply"] and not s2["other_model"] and ss["recommended"] == "strata",
   "modèle servi par Strata : contexte porté au minimum de Strata, mesure du moteur, réglages à ajuster")
lo, hi = W.strata_speed(W.strata.model_info("qwen36-q4"), W.strata.plan(16368, 31744, {"ctx": 32768}), hw)
ok(lo and hi and lo < hi and W.strata_speed(W.strata.model_info("qwen36-q4"), W.strata.plan(16368, 31744, {}), dict(hw, gpu_eff=None)) == (None, None), "fourchette de Strata : du partage par octets au tout sur la carte ; carte inconnue : rien")
ok(W.strata_ctx(4096) == 8192 and W.strata_ctx(16384) == 16384 and W.strata_ctx(65536) == 65536, "contexte de Strata : le choix immédiatement au-dessus")

ok(open(C.FIXTURE, encoding="utf-8").read() == C.fixture_text(), "switch_cases.json (lu par l'essai de la console) est à jour ; sinon : python3 tests/unit/switch_cases.py")

# ---------------------------------------------------------------- la console : contexte, routes, bascule
import server
os.makedirs(os.path.join(tmp, "state"), exist_ok=True)
for name in ("AUDIT_FILE", "FIT_FILE", "ENGINES_FILE", "LLAMA_GLOBAL", "CONTEXT_FILE", "STRATA_CONF", "WARMUP_FILE", "ACCEL_FILE"):
    setattr(server, name, os.path.join(ETC, name.lower() + ".json"))
server.WEBUI_TASKS_FILE = os.path.join(ETC, "open-webui-tasks.env"); server.WEBUI_BACKENDS_FILE = os.path.join(ETC, "open-webui-backends.env")
server.save_users({"admin": dict(server.hash_password("Secret-123"), role="admin", linux=False, rev="r0", created=1, updated=1),
                   "jean": dict(server.hash_password("Secret-456"), role="utilisateur", linux=False, rev="r1", created=1, updated=1)})
server.gpu_inventory = lambda: [{"description": "AMD Radeon RX 7800 XT", "total": "16.0 GiB", "library": "ROCm", "key": "k"}]
server.gpu_metrics = lambda: [{"pci": "0000:03:00.0", "vendor": "AMD", "name": "AMD Radeon RX 7800 XT", "mem_total": 16368 * 1048576, "mem_used": 9 * GIB}]
server.meminfo = lambda: {"MemTotal": 15872 * 1048576, "MemAvailable": int(13.5 * GIB)}
ENV, RUNS, JOBS = {}, [], []
server.read_env = lambda: dict(ENV)
server.update_env = lambda changes, restart=True: ENV.update(changes)
server.run = lambda cmd, timeout=10, **kw: RUNS.append(cmd) or ("inactive\n" if cmd[:2] == ["systemctl", "is-active"] else "")
server.start_job = lambda kind, script=None: JOBS.append(kind) or "job-1"
server.webui_deployed = lambda: True
server.cached = lambda key, ttl, fn: fn()
server.webui_plugin_client = lambda: "client"
server.webui_plugins.list_plugins = lambda cl: list(C.PLUGINS)
server.llamacpp.find_gguf = lambda models_dir, name, read=None: (os.path.join(tmp, "m.gguf"), None)
QWEN = {"general.architecture": "qwen3moe", "general.parameter_count": 30532122624, "qwen3moe.block_count": 48, "qwen3moe.embedding_length": 2048, "qwen3moe.attention.head_count": 32, "qwen3moe.attention.head_count_kv": 4,
        "qwen3moe.attention.key_length": 128, "qwen3moe.attention.value_length": 128, "qwen3moe.context_length": 40960, "qwen3moe.expert_count": 128, "qwen3moe.expert_used_count": 8, "qwen3moe.expert_feed_forward_length": 768}
LL = {"general.architecture": "llama", "general.parameter_count": 3.2e9, "llama.block_count": 28, "llama.embedding_length": 3072, "llama.attention.head_count": 24, "llama.attention.head_count_kv": 8, "llama.context_length": 131072}
TAGS = [{"name": "qwen3:30b-a3b", "size": int(17.3 * GIB), "digest": "q"}, {"name": "llama3.2:3b", "size": 2 * GIB, "digest": "l"}, {"name": "nomic-embed-text", "size": GIB // 4, "digest": "e"}]
def fake_ollama_json(method, path, body=None, timeout=15, addr=None):
    if path == "/api/tags": return 200, {"models": TAGS}
    if path == "/api/show": return 200, {"model_info": {"qwen3:30b-a3b": QWEN, "llama3.2:3b": LL}.get(body["model"], {}), "capabilities": ["completion", "tools", "thinking"] if body["model"].startswith("qwen") else ["completion"]}
    raise OSError("refusé : " + path)
server.ollama_json = fake_ollama_json
T = time.time()
server.read_requests = lambda n=5000: [dict(r, ts=T - 600 + i) for i, r in enumerate(C.TRAFFIC)]

cat = server.switch_view({})
ok([m["name"] for m in cat["models"]] == ["qwen3:30b-a3b", "llama3.2:3b"] and cat["default"] == "qwen3:30b-a3b" and cat["models"][0]["requests"] == 12 and len(cat["usages"]) == 4 and cat["max_parallel"] == 8,
   "catalogue : modèles de conversation installés (embeddings écartés), le plus demandé d'abord")
c = server.switch_context("qwen3:30b-a3b", W.need_clean({}))
ok(c["shape"]["moe"] and c["caps"] == ["completion", "tools", "thinking"] and c["hwr"]["vram"] > 15 * GIB and c["webui"]["deployed"] and len(c["webui"]["plugins"]) == 3 and c["strata"]["hw"]["vram_mib"] == 16368 and not c["llama"]["installed"],
   "contexte rassemblé : forme et capacités du modèle, matériel, plugins d'Open WebUI, Strata")
ok(raises(lambda: server.switch_context("absent:1b", W.need_clean({}))) and raises(lambda: server.switch_context("../x", W.need_clean({}))), "modèle absent ou nom invalide : refusé")
ev = server.switch_view({"model": ["qwen3:30b-a3b"], "usage": ["agent"]})
ok(ev["recommended"] == "llamacpp" and ev["need"]["ctx"] == 32768 and opt(ev, "llamacpp")["prereq"], "comparaison par la route : llama.cpp conseillé, programme à installer d'abord")
ok(raises(lambda: server.switch_apply({"model": "qwen3:30b-a3b", "tech": "llamacpp", "need": {"usage": "agent"}}, "admin")) and raises(lambda: server.switch_apply({"model": "qwen3:30b-a3b", "tech": "vllm"}, "admin"))
   and raises(lambda: server.switch_apply({"model": "qwen3:30b-a3b", "tech": "strata", "need": {}}, "admin")) and not os.path.exists(server.ENGINES_FILE),
   "bascule refusée : préalable manquant (llama.cpp), moteur non intégré (vLLM), non viable (Strata) ; rien n'est écrit")
json.dump({"binary": sys.executable, "tag": "b1", "backend": "vulkan"}, open(server.LLAMA_GLOBAL, "w"))
res = server.switch_apply({"model": "qwen3:30b-a3b", "tech": "llamacpp", "need": {"usage": "agent"}, "settings": {"n_cpu_moe": 0, "ctx": 512}}, "admin")
eng = json.load(open(server.ENGINES_FILE))["engines"][0]
want = opt(ev, "llamacpp")["settings"]
ok(res["ok"] and res["tech"] == "llamacpp" and res["bench"] == "qwen3:30b-a3b" and eng["model"] == "qwen3:30b-a3b" and all(eng[k] == v for k, v in want.items()) and eng["ctx"] == 32768 and eng["n_cpu_moe"] > 0,
   "bascule vers llama.cpp : moteur créé avec les réglages calculés par le serveur (ceux envoyés par l'écran sont ignorés)")
ok(any(cmd[:3] == ["systemctl", "enable", "--now"] for cmd in RUNS) and res["done"] and res["go"] == "#llamacpp/engine", "service du moteur activé ; étapes faites et écran du moteur renvoyés")
ev2 = server.switch_view({"model": "qwen3:30b-a3b", "usage": "agent"})
ok(ev2["current"] == "llamacpp" and not opt(ev2, "llamacpp")["steps"] and raises(lambda: server.switch_apply({"model": "qwen3:30b-a3b", "tech": "llamacpp", "need": {"usage": "agent"}}, "admin")), "après la bascule : llama.cpp en place, rien à refaire")
res = server.switch_apply({"model": "qwen3:30b-a3b", "tech": "ollama", "need": {"usage": "chat", "parallel": 2}}, "admin")
ok(res["ok"] and json.load(open(server.ENGINES_FILE))["engines"] == [] and json.load(open(server.CONTEXT_FILE))["models"]["qwen3:30b-a3b"] == 8192 and ENV.get("OLLAMA_NUM_PARALLEL") == "2" and ENV.get("OLLAMA_KV_CACHE_TYPE") == "q8_0" and ENV.get("OLLAMA_FLASH_ATTENTION") == "1",
   "retour à Ollama : moteur supprimé, contexte du modèle fixé, parallélisme et cache d'Ollama réglés (flash attention activée avec le cache quantifié)")

# ---------------------------------------------------------------- tâches de fond d'Open WebUI
ok(server.webui_task_model() == "" and [x["name"] for x in server.webui_task_candidates()] == ["llama3.2:3b"], "tâches de fond : aucun modèle au départ ; seuls les petits modèles de conversation sont proposés")
ok(raises(lambda: server.webui_set_task_model("qwen3:30b-a3b")) and raises(lambda: server.webui_set_task_model("a b")) and server.webui_set_task_model("") is False, "gros modèle ou nom invalide refusé ; rien à retirer : inchangé")
ok(server.webui_set_task_model("llama3.2:3b") is True and "TASK_MODEL=llama3.2:3b" in open(server.WEBUI_TASKS_FILE).read() and server.webui_task_model() == "llama3.2:3b" and server.webui_set_task_model("llama3.2:3b") is False,
   "modèle des tâches de fond enregistré (TASK_MODEL) ; le même une seconde fois : inchangé")
ok(server.switch_webui()["task_model"] == "llama3.2:3b" and "confiés à llama3.2:3b" in texts(opt(server.switch_view({"model": "qwen3:30b-a3b"}), "ollama")["webui"]), "l'assistant en tient compte")
ok(server.webui_set_task_model("") is True and not os.path.exists(server.WEBUI_TASKS_FILE), "retour au modèle de la conversation : fichier retiré")

# ---------------------------------------------------------------- routes HTTP et droits
httpd = server.make_server(0, server.Handler); port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
def req(method, path, cookie="", body=None):
    cn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    hd = {"X-OB": "1", "Content-Type": "application/json"}
    if cookie: hd["Cookie"] = cookie
    try:
        cn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=hd)
        r = cn.getresponse(); out = r.read(); cookies = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
    finally: cn.close()
    try: return r.status, cookies, json.loads(out or b"{}")
    except ValueError: return r.status, cookies, {}
def login(u, p):
    _, ck, _ = req("POST", "/api/login", body={"user": u, "password": p}); return next(x.split(";")[0] for x in ck if x.startswith("ob_session="))
adm, usr = login("admin", "Secret-123"), login("jean", "Secret-456")
stt, _, d = req("GET", "/api/switch", adm)
ok(stt == 200 and d["default"] == "qwen3:30b-a3b", "GET /api/switch : catalogue")
stt, _, d = req("GET", "/api/switch?model=qwen3:30b-a3b&usage=api&ctx=8192&parallel=4&tools=0&images=0&docs=0", adm)
ok(stt == 200 and d["need"]["parallel"] == 4 and len(d["options"]) == 4 and d["options"][0]["perf"]["n"] == 4, "GET /api/switch?model=... : comparaison pour le besoin demandé")
ok(req("GET", "/api/switch?model=qwen3:30b-a3b&usage=jeu", adm)[0] == 400 and req("GET", "/api/switch?model=absent", adm)[0] == 400, "besoin ou modèle invalide : 400")
ok(req("GET", "/api/switch", usr)[0] == 403 and req("GET", "/api/switch")[0] == 401 and req("POST", "/api/switch/apply", usr, {"model": "qwen3:30b-a3b", "tech": "ollama"})[0] == 403, "utilisateur simple : 403 ; sans session : 401")
stt, _, d = req("POST", "/api/switch/apply", adm, {"model": "qwen3:30b-a3b", "tech": "llamacpp", "need": {"usage": "chat"}})
ok(stt == 200 and d["ok"] and len(json.load(open(server.ENGINES_FILE))["engines"]) == 1, "POST /api/switch/apply : moteur créé")
stt, _, d = req("POST", "/api/switch/apply", adm, {"model": "qwen3:30b-a3b", "tech": "strata", "need": {"usage": "chat"}})
ok(stt == 400 and "Non viable" in d["error"], "POST /api/switch/apply vers Strata sur 16 Go : 400 avec la raison")
stt, _, d = req("POST", "/api/webui/tasks", adm, {"model": "llama3.2:3b"})
ok(stt == 200 and d["model"] == "llama3.2:3b" and d["job"] == "job-1" and JOBS[-1] == "webui-apply-url", "POST /api/webui/tasks : enregistré, Open WebUI recréé")
ok(req("POST", "/api/webui/tasks", adm, {"model": "qwen3:30b-a3b"})[0] == 400 and req("POST", "/api/webui/tasks", usr, {"model": ""})[0] == 403, "tâches de fond : gros modèle 400, utilisateur simple 403")
print("\n%d vérifications réussies" % n)
