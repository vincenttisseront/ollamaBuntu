#!/usr/bin/env python3
"""OllamaBuntu - optimisation selon le matériel : le meilleur débit que CE serveur peut donner, et ce qui manque pour l'atteindre.
Fonctions pures (aucun accès disque, réseau ni commande) : testables hors de la console, sans matériel.

L'écran Performance > Optimisation et l'en-tête de chaque écran de moteur (Ollama, llama.cpp, Strata) lisent le même document :
- MATÉRIEL : ce que la machine permet (mémoire vidéo, mémoire système, débits mémoire), et la stratégie qui en découle ;
- MOTEURS : état, rôle et débit mesuré de chacun sur 24 h (d'après le journal des requêtes du routeur) ;
- MODÈLES : le moteur et les réglages qui donnent le meilleur débit à chaque modèle sur cette machine ;
- ACTIONS : la liste classée de ce qui reste à faire, de ce qui est déjà en place, et de ce que le matériel interdit.

Rien n'est inventé ici : chaque action reprend un calcul existant (fit.py, perf.py, strata.py) et renvoie vers l'écran qui l'applique.
Les vitesses sont des ESTIMATIONS tant qu'aucune mesure ne les remplace."""

GIB = 1024 ** 3
WEIGHT = {"fort": 3, "moyen": 2, "faible": 1}
ENGINE_LABEL = {"machine": "Machine", "ollama": "Ollama", "llamacpp": "llama.cpp", "strata": "Strata"}
ORDER_STATE = {"todo": 0, "blocked": 1, "option": 2, "done": 3, "na": 4}
ORDER_IMPACT = {"fort": 0, "moyen": 1, "faible": 2}
# Contrôles de la machine (perf.sys_checks) : poids de chacun sur le débit
CHECK_IMPACT = {"gpu_power": "fort", "mem_channels": "fort", "mem_speed": "fort", "ram_low": "fort", "pcie": "moyen", "governor": "moyen",
                "swappiness": "moyen", "webui_mem": "moyen", "rebar": "faible", "zram": "faible", "swap_big": "faible"}
CHECK_TITLE = {"gpu_power": "Fréquences de la carte graphique", "mem_channels": "Mémoire en double canal", "mem_speed": "Vitesse de la mémoire (XMP / EXPO)",
               "ram_low": "Mémoire système disponible", "pcie": "Lien PCIe de la carte", "governor": "Fréquence du processeur", "swappiness": "Recours au swap",
               "webui_mem": "Plafond de mémoire d'Open WebUI", "rebar": "Resizable BAR", "zram": "Swap compressé (zram)", "swap_big": "Taille du swap"}
MIN_SAMPLES = 3       # requêtes nécessaires pour parler d'un débit mesuré
SLOW_RATIO = 0.7      # un débit mesuré sous 70 % de l'estimation mérite un signalement
MOE_SLACK = 2         # couches d'experts gardées en mémoire système au-delà du calcul : une de plus reste une marge raisonnable


def gio(n):
    """Octets -> « 15,6 » (une décimale, virgule française ; la console écrit « Go » pour 1024^3 octets, comme fmtBytes)."""
    return ("%.1f" % (float(n or 0) / GIB)).replace(".", ",")


def num(v):
    """Nombre court pour un texte : « 52,7 », « 15 »."""
    if v is None:
        return "-"
    f = float(v)
    return ("%d" % f) if abs(f - round(f)) < 0.05 else ("%.1f" % f).replace(".", ",")


def median(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2.0


# ------------------------------------------------------------------ matériel
def gpu_room(vram):
    """Taille de modèle (octets de poids) qui tient entièrement sur la carte avec un contexte courant.
    Même réserve que fit.py (0,9 Gio + 1,5 % des poids, 96 % de la mémoire vidéo utilisable) et 1 Gio de cache de contexte."""
    if not vram:
        return 0
    return max(0, int((vram * 0.96 - 0.9 * GIB - 1.0 * GIB) / 1.015))


def hardware(hw):
    """hw : {vram, gpus: [noms], ram_total, ram_avail, cores, cpu, gpu_theory, gpu_eff, calibrated, ram_eff, ram_measured}.
    Retourne le profil affiché : classe de machine, budget, stratégie en une phrase."""
    vram, ram = int(hw.get("vram") or 0), int(hw.get("ram_total") or 0)
    room = gpu_room(vram)
    spill = int((hw.get("ram_avail") or 0) * 0.85)
    if not vram:
        klass, label = "cpu", "Processeur seul"
        strategy = ("Aucune carte graphique de calcul : tout tourne sur le processeur. Les petits modèles (jusqu'à 4 milliards de paramètres, "
                    "quantification Q4) restent utilisables ; le débit dépend de la vitesse de la mémoire système.")
    else:
        if vram < 10 * GIB:
            klass, label = "gpu-s", "Carte graphique de moins de 10 Go"
        elif vram < 20 * GIB:
            klass, label = "gpu-m", "Carte graphique de 10 à 20 Go"
        else:
            klass, label = "gpu-l", "Carte graphique de 20 Go ou plus"
        strategy = ("Les modèles jusqu'à environ %s Go tiennent entièrement sur la carte : c'est là qu'ils sont les plus rapides. "
                    "Au-delà, seuls les modèles à experts gardent un bon débit, avec leurs experts en mémoire système (moteur llama.cpp) ; "
                    "la mémoire système en accepte environ %s Go." % (gio(room), gio(spill)))
        if ram and ram < vram * 1.5:
            strategy += (" La mémoire système est du même ordre que la mémoire vidéo : c'est elle qui limite les gros modèles à experts, "
                         "et un moteur qui garde une copie complète des experts (Strata) peut ne pas y tenir : son plan mémoire le dit.")
    return {"class": klass, "label": label, "strategy": strategy, "gpus": [g for g in hw.get("gpus") or [] if g], "vram": vram, "ram_total": ram,
            "ram_avail": int(hw.get("ram_avail") or 0), "cores": hw.get("cores"), "cpu": hw.get("cpu") or "", "gpu_room": room, "ram_room": spill,
            "gpu_gbps": hw.get("gpu_eff"), "gpu_theory": hw.get("gpu_theory"), "calibrated": bool(hw.get("calibrated")),
            "ram_gbps": hw.get("ram_eff"), "ram_measured": bool(hw.get("ram_measured"))}


# ------------------------------------------------------------------ débit mesuré par moteur
def engine_of(instance, ports):
    """Moteur qui a servi une requête, d'après l'adresse notée par le routeur. ports : {"127.0.0.1:11601": "llamacpp"}.
    None : réponse du cache, requête refusée, ou servie par un autre serveur du parc."""
    i = str(instance or "")
    if i in ("", "-", "cache") or i.startswith("serveur:"):
        return None
    return ports.get(i, "ollama")


def engine_stats(rows, now, ports, span=86400, norm=lambda m: m):
    """Statistiques par moteur sur `span` secondes : requêtes, erreurs, jetons produits, médianes (jetons/s, délai du premier jeton),
    modèles les plus demandés, et 24 tranches pour la courbe."""
    since, step = now - span, span / 24.0
    out = {k: {"requests": 0, "errors": 0, "out_tok": 0, "_tps": [], "_ttft": [], "_models": {}, "_hours": [[] for _ in range(24)], "_count": [0] * 24}
           for k in ("ollama", "llamacpp", "strata")}
    for r in rows:
        ts = r.get("ts") or 0
        if ts < since or ts > now:
            continue
        eng = engine_of(r.get("instance"), ports)
        if eng not in out:
            continue
        o = out[eng]
        ok = r.get("status") == 200
        o["requests"] += 1
        o["errors"] += 0 if ok else 1
        b = min(23, max(0, int((ts - since) // step)))
        o["_count"][b] += 1
        m = o["_models"].setdefault(norm(r.get("model")) if r.get("model") else "?", {"count": 0, "_tps": []})
        m["count"] += 1
        if not ok:
            continue
        o["out_tok"] += r.get("out_tok") or 0
        if r.get("tps"):
            o["_tps"].append(r["tps"])
            o["_hours"][b].append(r["tps"])
            m["_tps"].append(r["tps"])
        if r.get("ttft_ms") is not None:
            o["_ttft"].append(r["ttft_ms"])
    res = {}
    for k, o in out.items():
        tps = median(o["_tps"])
        ttft = median(o["_ttft"])
        res[k] = {"requests": o["requests"], "errors": o["errors"], "out_tok": o["out_tok"],
                  "tps": round(tps, 1) if tps is not None else None, "ttft_ms": int(round(ttft)) if ttft is not None else None, "samples": len(o["_tps"]),
                  "models": [{"name": n, "count": m["count"], "tps": round(median(m["_tps"]), 1) if m["_tps"] else None}
                             for n, m in sorted(o["_models"].items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:5]],
                  "hours": [{"t": int(since + i * step), "n": o["_count"][i], "tps": round(median(h), 1) if h else None} for i, h in enumerate(o["_hours"])]}
    return res


# ------------------------------------------------------------------ modèles : le meilleur moteur pour chacun
def routes(models, engines, norm=lambda m: m):
    """models : lignes de l'ajustement (fit_row, avec current_fits, tps_current, tps_overflow). engines : moteurs déclarés (avec status).
    Retourne, par modèle : le moteur et les réglages les plus rapides sur cette machine, l'état, et l'écart mesuré / estimé."""
    out = []
    for m in models:
        v = m.get("verdict")
        r = {"name": m["name"], "weights": m.get("weights"), "moe": bool(m.get("moe")), "tps": m.get("tps"), "measured": m.get("measured"), "go": "#optimize/fit"}
        if v == "gpu":
            r.update(engine="ollama", state="ok", where="Entièrement sur la carte")
        elif v == "ajuste":
            fits = m.get("current_fits")
            r.update(engine="ollama", state="ok" if fits else "todo",
                     where="Sur la carte avec un contexte de %s jetons et le cache en %s" % (m.get("ctx"), m.get("kv")))
        elif v == "moe":
            has = bool(m.get("engine"))
            r.update(engine="llamacpp", state="ok" if has else "todo", go="#llamacpp/engine",
                     where="Experts de %s couche(s) en mémoire système, le reste sur la carte" % m.get("n_cpu_moe"))
        elif v == "couches":
            r.update(engine="ollama", state="limit", where="Déborde par couches sur le processeur : ralenti")
        elif v == "trop":
            r.update(engine=None, state="limit", where="Ne tient pas dans la mémoire de ce serveur")
        elif v == "sans-gpu":
            r.update(engine="ollama", state="limit", where="Sur le processeur")
        else:
            r.update(engine="ollama", state="unknown", where="Forme du modèle inconnue")
        est, got = r["tps"], r["measured"]
        r["gap_pct"] = int(round(100.0 * (got - est) / est)) if est and got else None
        if r["state"] == "ok" and r["gap_pct"] is not None and got < est * SLOW_RATIO:
            r["state"] = "slow"
        out.append(r)
    known = {norm(m["name"]) for m in models}
    for e in engines:   # modèles servis seulement par un moteur (GGUF local, Strata) : absents de la liste d'Ollama
        if norm(e.get("model") or "") in known or not e.get("model"):
            continue
        strata_ = e.get("source") == "strata"
        st = (e.get("status") or {}).get("state")
        out.append({"name": e["model"], "weights": None, "moe": True, "tps": None, "measured": None, "gap_pct": None,
                    "engine": "strata" if strata_ else "llamacpp", "state": "limit" if (e.get("status") or {}).get("error") else "ok",
                    "where": "Servi par Strata" if strata_ else "GGUF local du moteur", "go": "#strata/overview" if strata_ else "#llamacpp/engine", "engine_state": st})
    return out


# ------------------------------------------------------------------ actions
def _a(aid, engine, impact, state, title, text, go="", gain=None, fix=""):
    return {"id": aid, "engine": engine, "impact": impact, "state": state, "title": title, "text": text, "go": go, "gain": gain, "fix": fix}


def _gain(a, b):
    """Gain estimé : {from, to, pct} en jetons/s, ou None si l'une des deux valeurs manque."""
    if not a or not b or b <= a:
        return None
    return {"from": round(a, 1), "to": round(b, 1), "pct": int(round(100.0 * (b - a) / a))}


def machine_actions(c):
    out = []
    for ch in c.get("checks") or []:
        key = str(ch.get("id") or "").split(":")[0]
        impact = CHECK_IMPACT.get(key, "faible")
        state = {"ok": "done", "warn": "todo", "info": "option"}.get(ch.get("state"), "option")
        out.append(_a("check:" + str(ch.get("id")), "machine", impact, state, CHECK_TITLE.get(key, "Contrôle de la machine"), ch.get("text") or "",
                      go="#perf/tune", fix=ch.get("fix") or ""))
    hw = c.get("hw") or {}
    if hw.get("vram"):
        overflow = any(m.get("verdict") in ("moe", "couches") for m in c.get("models") or [])
        if hw.get("calibrated"):
            out.append(_a("calib:gpu", "machine", "faible", "done", "Vitesse de la carte calibrée",
                          "Les estimations de débit reposent sur une mesure faite sur cette carte.", go="#optimize/calib"))
        else:
            out.append(_a("calib:gpu", "machine", "faible", "todo", "Calibrer la vitesse de la carte",
                          "Les estimations de débit viennent du débit théorique de la carte. Une mesure sur un modèle qui tient en mémoire vidéo les rend fiables.",
                          go="#optimize/calib"))
        if overflow:
            if hw.get("ram_measured"):
                out.append(_a("calib:ram", "machine", "faible", "done", "Débit de la mémoire système mesuré",
                              "Le débit des modèles dont une part reste en mémoire système est estimé d'après une mesure.", go="#optimize/calib"))
            else:
                out.append(_a("calib:ram", "machine", "moyen", "todo", "Mesurer le débit de la mémoire système",
                              "Un modèle garde une part de ses poids en mémoire système : son débit dépend de celui de la mémoire, estimé ici par défaut. La mesure prend deux secondes.",
                              go="#optimize/calib"))
    w = c.get("webui") or {}
    if w.get("deployed"):   # Open WebUI demande aussi au modèle les titres, étiquettes et suggestions : autant de requêtes prises au modèle principal
        if w.get("task_model"):
            out.append(_a("webui:tasks", "machine", "moyen", "done", "Tâches de fond d'Open WebUI confiées à %s" % w["task_model"],
                          "Titres, étiquettes et suggestions de suite n'occupent plus le modèle des conversations.", go="#webui/engines"))
        elif w.get("candidates"):
            out.append(_a("webui:tasks", "machine", "moyen", "todo", "Confier les tâches de fond d'Open WebUI à un petit modèle",
                          "Après chaque réponse, Open WebUI redemande au même modèle un titre, des étiquettes et des suggestions de suite : ces demandes retardent le message suivant, "
                          "surtout avec une seule requête à la fois ou des experts en mémoire système. %s convient." % w["candidates"][0], go="#webui/engines"))
        else:
            out.append(_a("webui:tasks", "machine", "faible", "option", "Installer un petit modèle pour les tâches de fond d'Open WebUI",
                          "Open WebUI demande au modèle des conversations les titres, étiquettes et suggestions de suite. Un modèle de moins de 6 Go, installé puis choisi dans "
                          "Open WebUI > Moteurs et tâches, lui épargne ces demandes.", go="#models/add"))
    return out


def ollama_actions(c):
    out, env = [], c.get("env") or {}
    st = c.get("settings") or {}
    strata_on = bool((c.get("strata") or {}).get("enabled"))
    if strata_on:
        out.append(_a("ollama:annexe", "ollama", "faible", "done", "Ollama en annexe sur le processeur",
                      "Le profil « Strata d'abord » réserve la carte à Strata : Ollama sert les petits modèles (embeddings, modèles d'appoint) sur le processeur.",
                      go="#strata/overview"))
        return out
    if str(env.get("OLLAMA_FLASH_ATTENTION") or "") == "1":
        out.append(_a("ollama:flash", "ollama", "moyen", "done", "Flash attention active", "Calcul de l'attention plus rapide et moins gourmand en mémoire vidéo.", go="#ollama/profiles"))
    else:
        out.append(_a("ollama:flash", "ollama", "moyen", "todo", "Activer la flash attention",
                      "Elle accélère le calcul de l'attention, réduit la mémoire vidéo utilisée et permet le cache de contexte quantifié. Tous les profils de performance l'activent.",
                      go="#ollama/profiles"))
    kv = c.get("kv") or {}
    items = kv.get("items") or []
    if items:
        for it in items:
            out.append(_a("ollama:kv:" + str(it.get("model")), "ollama", "fort", "todo", "Cache de contexte en %s pour %s" % (it.get("kv"), it.get("model")),
                          it.get("text") or "", go="#ollama/kv", gain=_gain(it.get("tps_now"), it.get("tps_after"))))
    elif (kv.get("current") or st.get("kv") or "f16") != "f16":
        out.append(_a("ollama:kv", "ollama", "moyen", "done", "Cache de contexte quantifié (%s)" % (kv.get("current") or st.get("kv")),
                      "Le cache de contexte prend environ deux fois moins de mémoire vidéo qu'en pleine précision.", go="#ollama/kv"))
    else:
        out.append(_a("ollama:kv", "ollama", "faible", "na", "Cache de contexte en pleine précision",
                      "Aucun modèle installé ne déborde à cause du cache de contexte : le quantifier n'apporterait rien ici.", go="#ollama/kv"))
    for m in c.get("models") or []:
        v = m.get("verdict")
        if v == "ajuste" and m.get("current_fits") is False and not any(it.get("model") == m["name"] for it in items):
            out.append(_a("ollama:ctx:" + m["name"], "ollama", "fort", "todo", "Faire tenir %s sur la carte" % m["name"],
                          "Avec les réglages actuels, %s déborde sur le processeur. Avec un contexte de %s jetons et le cache en %s, il tient en mémoire vidéo." %
                          (m["name"], m.get("ctx"), m.get("kv")), go="#optimize/fit", gain=_gain(m.get("tps_current"), m.get("tps"))))
        elif v == "couches":
            out.append(_a("ollama:quant:" + m["name"], "ollama", "moyen", "blocked", "%s déborde par couches" % m["name"],
                          "%s n'est pas un modèle à experts et dépasse la mémoire vidéo : aucun réglage ne le rend rapide ici. "
                          "Une quantification plus légère ou un modèle plus petit tiendrait sur la carte." % m["name"], go="#models/installed"))
        elif v == "trop":
            out.append(_a("ollama:trop:" + m["name"], "ollama", "faible", "blocked", "%s ne tient pas sur ce serveur" % m["name"],
                          "Même avec la mémoire système, %s ne tient pas : il occupe du disque sans pouvoir servir." % m["name"], go="#models/disk"))
    par = c.get("parallel") or {}
    adv = par.get("advice")
    if adv and adv.get("to") and adv.get("to") != par.get("parallel"):
        out.append(_a("ollama:parallel", "ollama", "moyen", "todo", "Parallélisme : passer à %s requête(s)" % adv["to"], adv.get("text") or "", go="#ollama/parallel"))
    elif (par.get("profile") or {}).get("requests"):
        out.append(_a("ollama:parallel", "ollama", "moyen", "done", "Parallélisme adapté à l'usage",
                      "D'après les requêtes des dernières 24 heures, %s requête(s) en parallèle conviennent." % (par.get("parallel") or 1), go="#ollama/parallel"))
    warm = c.get("warmup") or {}
    if warm.get("boot") or warm.get("times") or c.get("predict"):
        out.append(_a("ollama:warm", "ollama", "moyen", "done", "Modèles préchargés",
                      "Le premier utilisateur n'attend pas le chargement du modèle en mémoire vidéo.", go="#ollama/warmup"))
    elif c.get("models"):
        out.append(_a("ollama:warm", "ollama", "moyen", "todo", "Précharger le modèle principal",
                      "Sans préchauffage, la première demande après un démarrage ou une pause attend le chargement du modèle (plusieurs secondes, davantage pour un gros modèle).",
                      go="#ollama/warmup"))
    if c.get("profile"):
        out.append(_a("ollama:profile", "ollama", "faible", "done", "Profil de performance appliqué", "Les réglages d'Ollama suivent un profil cohérent.", go="#ollama/profiles"))
    else:
        out.append(_a("ollama:profile", "ollama", "faible", "option", "Choisir un profil de performance",
                      "Les réglages d'Ollama ne correspondent à aucun profil : « Latence minimale » pour un ou deux utilisateurs, « Équilibré » au-delà.", go="#ollama/profiles"))
    return out


def llamacpp_actions(c):
    out = []
    ll = c.get("llama") or {}
    engines = [e for e in c.get("engines") or [] if e.get("source") != "strata"]
    cands = [m for m in c.get("models") or [] if m.get("verdict") == "moe" and not m.get("engine")]
    strata_on = bool((c.get("strata") or {}).get("enabled"))
    if not c.get("hw", {}).get("vram"):
        return [_a("llama:nogpu", "llamacpp", "faible", "na", "Moteur llama.cpp sans objet",
                   "Sans carte graphique, placer les experts en mémoire système n'apporte rien : Ollama sert déjà tout sur le processeur.", go="#llamacpp/engine")]
    if not ll.get("installed"):
        if cands:
            out.append(_a("llama:install", "llamacpp", "fort", "todo", "Installer le moteur llama.cpp",
                          "%d modèle(s) à experts dépassent la mémoire vidéo. Ollama les fait déborder par couches entières ; le moteur llama.cpp ne sort que les experts, ce qui garde un bon débit." % len(cands),
                          go="#llamacpp/program"))
        else:
            out.append(_a("llama:install", "llamacpp", "faible", "na", "Moteur llama.cpp non nécessaire",
                          "Aucun modèle à experts installé ne dépasse la mémoire vidéo : Ollama suffit.", go="#llamacpp/program"))
    else:
        out.append(_a("llama:install", "llamacpp", "moyen", "done", "Moteur llama.cpp installé", "Programme %s (%s)." % (ll.get("tag") or "-", ll.get("backend") or "-"), go="#llamacpp/program"))
    for m in cands:
        out.append(_a("llama:create:" + m["name"], "llamacpp", "fort", "blocked" if strata_on else "todo", "Créer un moteur pour %s" % m["name"],
                      ("La carte est réservée à Strata : un moteur llama.cpp manquerait de mémoire vidéo." if strata_on else
                       "%s dépasse la mémoire vidéo. Avec les experts de %s couche(s) en mémoire système et le reste sur la carte, il garde un bon débit." %
                       (m["name"], m.get("n_cpu_moe"))), go="#llamacpp/engine", gain=_gain(m.get("tps_overflow"), m.get("tps"))))
    for e in engines:
        st = e.get("status") or {}
        eid, model = str(e.get("id")), str(e.get("model") or "")
        if st.get("error"):
            out.append(_a("llama:err:" + eid, "llamacpp", "fort", "todo", "Le moteur « %s » est en échec" % eid, str(st.get("error")), go="#llamacpp/engine"))
            continue
        want = e.get("want_moe")       # calculé pour le contexte, le cache et le parallélisme de CE moteur
        have = e.get("n_cpu_moe")
        if want is not None and have is not None and have >= want + MOE_SLACK:
            out.append(_a("llama:moe:" + eid, "llamacpp", "moyen", "todo", "Remettre des experts sur la carte (%s)" % eid,
                          "Le moteur garde les experts de %s couche(s) en mémoire système alors que %s suffisent : chaque couche rendue à la carte accélère la génération." % (have, want),
                          go="#llamacpp/engine"))
        elif want is not None and have is not None and have < want:
            out.append(_a("llama:moe:" + eid, "llamacpp", "fort", "todo", "Risque de saturation de la mémoire vidéo (%s)" % eid,
                          "Le moteur garde les experts de %s couche(s) en mémoire système ; le calcul en demande %s pour tenir sur la carte avec ce contexte." % (have, want),
                          go="#llamacpp/engine"))
        else:
            out.append(_a("llama:moe:" + eid, "llamacpp", "moyen", "done", "Moteur « %s » réglé pour cette carte" % eid,
                          "%s : contexte %s, cache %s." % (model, e.get("ctx"), e.get("kv")), go="#llamacpp/engine"))
        if not e.get("flash", True):
            out.append(_a("llama:flash:" + eid, "llamacpp", "moyen", "todo", "Activer la flash attention (%s)" % eid,
                          "Sans elle, l'attention est plus lente et le cache de contexte ne peut pas être quantifié.", go="#llamacpp/engine"))
        if not e.get("cache_reuse"):
            out.append(_a("llama:reuse:" + eid, "llamacpp", "faible", "option", "Réutiliser les débuts d'invite (%s)" % eid,
                          "Les débuts d'invite déjà calculés (consignes, outils) sont repris au lieu d'être relus : le premier jeton arrive plus vite dans une conversation longue.",
                          go="#llamacpp/engine"))
    return out


def strata_actions(c):
    s = c.get("strata") or {}
    plan = s.get("plan")
    if not c.get("hw", {}).get("vram") or not plan:
        return [_a("strata:nogpu", "strata", "faible", "na", "Strata demande une carte graphique", "Aucune carte graphique de calcul n'est détectée sur ce serveur.", go="#strata/overview")]
    if plan.get("verdict") == "bad":
        return [_a("strata:viable", "strata", "fort", "blocked", "Strata n'est pas viable sur cette machine", plan.get("verdict_text") or "",
                   go="#strata/overview"),
                _a("strata:alt", "strata", "moyen", "option", "Servir le même modèle avec le moteur llama.cpp",
                   "Le moteur llama.cpp ne garde en mémoire système que les experts qui ne tiennent pas sur la carte, sans copie complète : il fonctionne avec la mémoire de ce serveur.",
                   go="#llamacpp/engine")]
    out = [_a("strata:viable", "strata", "fort", "done", "Strata est viable sur cette machine", plan.get("verdict_text") or "", go="#strata/overview")]
    if not s.get("installed"):
        out.append(_a("strata:install", "strata", "moyen", "todo", "Installer Strata",
                      "Le plan mémoire tient. Le gain face au moteur llama.cpp n'est pas mesuré sur cette carte : la tâche « Mesurer le débit » tranche après installation.",
                      go="#strata/setup"))
    elif not s.get("enabled"):
        out.append(_a("strata:enable", "strata", "moyen", "todo", "Activer le profil « Strata d'abord »",
                      "Strata est installé. Le profil lui réserve la carte et passe Ollama en annexe sur le processeur.", go="#strata/overview"))
    elif s.get("health"):
        out.append(_a("strata:enable", "strata", "moyen", "done", "Profil « Strata d'abord » actif", "Strata sert %s." % (s.get("name") or "-"), go="#strata/overview"))
    else:
        out.append(_a("strata:health", "strata", "fort", "todo", "Le service Strata ne répond pas",
                      "Le profil est actif mais Strata ne sert pas encore : chargement en cours (une à trois minutes) ou échec. Le journal du service le dit.", go="#strata/overview"))
    return out


def actions(c):
    out = machine_actions(c) + ollama_actions(c) + llamacpp_actions(c) + strata_actions(c)
    out.sort(key=lambda a: (ORDER_STATE.get(a["state"], 9), ORDER_IMPACT.get(a["impact"], 9), a["engine"], a["id"]))
    return out


def score(acts):
    """Part de ce qui compte déjà en place : 100 quand plus rien n'est à faire. Les options, les sans-objet et les limites du matériel ne comptent pas."""
    done = sum(WEIGHT[a["impact"]] for a in acts if a["state"] == "done")
    todo = sum(WEIGHT[a["impact"]] for a in acts if a["state"] == "todo")
    n = {k: sum(1 for a in acts if a["state"] == k) for k in ("todo", "done", "option", "blocked", "na")}
    return dict(n, score=int(round(100.0 * done / (done + todo))) if done + todo else 100)


# ------------------------------------------------------------------ moteurs
def engine_cards(c, stats, acts):
    """État et rôle de chaque moteur, pour l'en-tête de son écran et pour le tableau de bord."""
    s = c.get("strata") or {}
    ll = c.get("llama") or {}
    ol = c.get("ollama") or {}
    strata_on = bool(s.get("enabled"))
    lengines = [e for e in c.get("engines") or [] if e.get("source") != "strata"]
    plan = s.get("plan")
    todo = lambda k: sum(1 for a in acts if a["engine"] == k and a["state"] == "todo")
    cards = []
    # Ollama
    if ol.get("service") != "active":
        st, kind = "Service arrêté", "err"
    elif strata_on:
        st, kind = "Annexe sur le processeur", "info"
    else:
        st, kind = "En service", "ok"
    cards.append({"id": "ollama", "label": "Ollama", "state": st, "kind": kind, "version": ol.get("version") or "",
                  "role": ("Petits modèles sur le processeur : la carte est réservée à Strata." if strata_on else
                           "Moteur principal : sert tout modèle qui tient sur la carte, et fait déborder les autres par couches."),
                  "loaded": [{"name": m.get("name"), "vram": m.get("size_vram") or 0, "size": m.get("size") or 0} for m in ol.get("running") or []],
                  "go": "#ollama/overview"})
    # llama.cpp
    errs = [e for e in lengines if (e.get("status") or {}).get("error")]
    ready = [e for e in lengines if (e.get("status") or {}).get("state") == "ready"]
    if not ll.get("installed"):
        st, kind = "Non installé", ""
    elif errs:
        st, kind = "%d moteur(s) en échec" % len(errs), "err"
    elif not lengines:
        st, kind = "Installé, aucun moteur", "info"
    else:
        st, kind = "%d moteur(s), %d chargé(s)" % (len(lengines), len(ready)), "ok"
    cards.append({"id": "llamacpp", "label": "llama.cpp", "state": st, "kind": kind, "version": ll.get("tag") or "",
                  "role": "Modèles à experts plus gros que la carte : les experts vont en mémoire système, le reste sur la carte.",
                  "loaded": [{"name": e.get("model"), "vram": 0, "size": (e.get("status") or {}).get("rss") or 0} for e in ready],
                  "go": "#llamacpp/overview"})
    # Strata
    if not plan:
        st, kind = "Sans carte graphique", ""
    elif plan.get("verdict") == "bad":
        st, kind = "Non viable sur cette machine", "warn"
    elif strata_on and s.get("health"):
        st, kind = "En service", "ok"
    elif strata_on:
        st, kind = "Ne répond pas", "err"
    elif s.get("installed"):
        st, kind = "Installé, profil inactif", "info"
    else:
        st, kind = "Non installé", ""
    cards.append({"id": "strata", "label": "Strata", "state": st, "kind": kind, "version": "",
                  "role": "Cache d'experts : les experts les plus utilisés restent sur la carte, une copie de tous les experts en mémoire système.",
                  "loaded": [{"name": s.get("name"), "vram": 0, "size": 0}] if strata_on and s.get("health") else [], "go": "#strata/overview"})
    for cd in cards:
        cd["stats"] = stats.get(cd["id"]) or {}
        cd["todo"] = todo(cd["id"])
        cd["actions"] = [a for a in acts if a["engine"] == cd["id"]]
    return cards


def headline(rts, stats):
    """Le modèle le plus demandé sur 24 h : débit mesuré face au meilleur débit estimé pour cette machine."""
    top = None
    for k in ("ollama", "llamacpp", "strata"):
        for m in (stats.get(k) or {}).get("models") or []:
            if m["name"] != "?" and (top is None or m["count"] > top["count"]):
                top = dict(m, engine=k)
    if top is None:
        return None
    r = next((x for x in rts if x["name"] == top["name"] or x["name"].split(":")[0] == top["name"]), None)
    est = r.get("tps") if r else None
    got = top.get("tps")
    pct = int(round(100.0 * got / est)) if est and got else None
    stale = pct is not None and pct > 300   # débit mesuré bien au-dessus de l'estimation : la mesure date d'une autre configuration (carte réservée à un autre moteur depuis)
    return {"model": top["name"], "engine": top["engine"], "requests": top["count"], "measured": got, "estimated": est,
            "pct": None if stale else pct, "stale": stale, "best_engine": r.get("engine") if r else None}


def build(c, now, norm=lambda m: m):
    """Document complet. c : contexte rassemblé par la console (voir server.optimize_context)."""
    ports = {}
    for e in c.get("engines") or []:
        if str(e.get("port", "")).isdigit():
            ports["127.0.0.1:%d" % int(e["port"])] = "strata" if e.get("source") == "strata" else "llamacpp"
    stats = engine_stats(c.get("rows") or [], now, ports, norm=norm)
    acts = actions(c)
    rts = routes(c.get("models") or [], c.get("engines") or [], norm=norm)
    return {"t": int(now), "hardware": hardware(c.get("hw") or {}), "engines": engine_cards(c, stats, acts), "routes": rts, "actions": acts,
            "score": score(acts), "headline": headline(rts, stats), "live": c.get("live") or {}}
