#!/usr/bin/env python3
"""OllamaBuntu - assistant de bascule : ce que chaque moteur donnerait ICI, pour CE besoin, avant de changer quoi que ce soit.

Pour un modèle et un usage (conversation, agents, documents, applications), compare Ollama, llama.cpp, Strata et vLLM :
débit estimé (par requête et cumulé), mémoire prise, temps de chargement, limites, effets sur Open WebUI et ses plugins, réglages
retenus et étapes de la bascule. Fonctions pures (aucun accès disque, réseau ni commande) : la console rassemble le contexte
(server.switch_context) et applique le choix (server.switch_apply), toujours d'après une évaluation refaite côté serveur.

Les débits viennent de fit.py (la génération est bornée par la bande passante mémoire) : ce sont des ESTIMATIONS, affichées à côté de
la mesure du journal des requêtes dès que le moteur a déjà servi ce modèle. vLLM n'est pas intégré à l'appliance : sa fiche dit
seulement s'il vaudrait la peine de l'ajouter sur ce matériel et pour ce besoin."""
import re

import fit
import optimize
import strata

GIB = fit.GIB
TECHS = ("ollama", "llamacpp", "strata", "vllm")
LABEL = {"ollama": "Ollama", "llamacpp": "llama.cpp", "strata": "Strata", "vllm": "vLLM"}
CTX_CHOICES = (4096, 8192, 16384, 32768, 65536)
MAX_PARALLEL = 8
# Usages proposés : contexte et parallélisme de départ, besoins cochés. « prompt » : taille courante d'une invite (jetons), pour le texte.
USAGES = {
    "chat": {"label": "Conversation", "text": "Une ou deux personnes discutent dans Open WebUI ou le Chat de la console.",
             "ctx": 8192, "parallel": 1, "tools": False, "images": False, "docs": False},
    "agent": {"label": "Développement et agents", "text": "Outils, longues consignes et gros fichiers : le contexte compte plus que le nombre de personnes.",
              "ctx": 32768, "parallel": 1, "tools": True, "images": False, "docs": False},
    "docs": {"label": "Documents", "text": "Questions sur une base de documents : des extraits sont ajoutés à chaque demande.",
             "ctx": 16384, "parallel": 1, "tools": False, "images": False, "docs": True},
    "api": {"label": "Applications", "text": "Plusieurs applications appellent le serveur en même temps avec leurs clés d'API.",
            "ctx": 8192, "parallel": 4, "tools": False, "images": False, "docs": False},
}
USAGE_ORDER = ("chat", "agent", "docs", "api")
LOAD_GBPS = 1.0              # lecture du fichier au chargement quand rien n'est mesuré (SSD NVMe, valeur prudente)
SLOW_TPS = 4.0               # sous ce débit, une conversation n'est plus utilisable (« très lente » de fit.speed_label)
SLIDES_CTX = 16384           # contexte demandé par l'assistant PowerPoint pour reprendre un .pptx joint
SLIDES_TOOL = "generate_slides"
CACHE_REUSE = 256            # --cache-reuse : jetons d'invite identiques repris au lieu d'être relus (consignes, outils d'Open WebUI)
KEEP_SHARE = 10              # sous cette part (%) de demandes pour d'autres modèles, le moteur reste chargé en permanence
IDLE_MIN = 15
MLOCK_MARGIN = 2 * GIB       # mémoire système à garder libre pour verrouiller les experts en mémoire
EMBED_ROOM = 1 * GIB         # mémoire vidéo qu'il faut à côté d'un moteur pour un modèle d'embeddings
VLLM_GPU_SHARE = 0.90        # vLLM réserve par défaut 90 % de la mémoire vidéo pour lui seul (gpu_memory_utilization)
VLLM_OVERHEAD = 1.10
VLLM_BATCH_LOSS = 0.05       # lots continus : presque tout le gain du parallélisme est gardé
VLLM_MIN_PARALLEL = 4        # en dessous, vLLM n'apporte rien par rapport à un moteur GGUF
EMBED_PATHS = ("/api/embed", "/api/embeddings", "/v1/embeddings")
ORDER = {"ollama": 0, "llamacpp": 1, "strata": 2, "vllm": 3}
TIE = 0.05                   # à moins de 5 % d'écart de débit, on garde le moteur le plus simple

gio, num = optimize.gio, optimize.num


# ------------------------------------------------------------------ besoin
def need_clean(data):
    """Besoin validé (ValueError sinon). Les champs absents prennent les valeurs de l'usage choisi."""
    data = data if isinstance(data, dict) else {}
    usage = str(data.get("usage") or "chat")
    if usage not in USAGES:
        raise ValueError("usage inconnu")
    u = USAGES[usage]

    def integer(k, default):
        v = data.get(k)
        if v in (None, ""):
            return default
        try:
            return int(v)
        except (TypeError, ValueError):
            return None
    ctx = integer("ctx", u["ctx"])
    if ctx not in CTX_CHOICES:
        raise ValueError("contexte : 4096, 8192, 16384, 32768 ou 65536 jetons")
    par = integer("parallel", u["parallel"])
    if par is None or not 1 <= par <= MAX_PARALLEL:
        raise ValueError("requêtes simultanées : 1 à %d" % MAX_PARALLEL)

    def flag(k):
        v = data.get(k)
        if v in (None, ""):
            return u[k]
        return v is True or str(v).lower() in ("1", "true", "on", "oui")
    return {"usage": usage, "ctx": ctx, "parallel": par, "tools": flag("tools"), "images": flag("images"), "docs": flag("docs")}


def usages():
    return [{"id": k, "label": USAGES[k]["label"], "text": USAGES[k]["text"], "ctx": USAGES[k]["ctx"], "parallel": USAGES[k]["parallel"],
             "tools": USAGES[k]["tools"], "images": USAGES[k]["images"], "docs": USAGES[k]["docs"]} for k in USAGE_ORDER]


# ------------------------------------------------------------------ outils
def vendor(gpus):
    """Fabricant de la carte de calcul d'après son nom : « nvidia », « amd », « intel » ou ''."""
    t = " ".join(str(g or "") for g in gpus or ()).lower()
    if re.search(r"nvidia|geforce|\brtx\b|\bgtx\b|quadro|tesla", t):
        return "nvidia"
    if re.search(r"\bamd\b|radeon|\brx\s*\d|instinct|\bmi\d{3}", t):
        return "amd"
    if re.search(r"intel|\barc\b", t):
        return "intel"
    return ""


def load_seconds(nbytes, gbps=LOAD_GBPS):
    return max(1, int(round(float(nbytes or 0) / (gbps * 1e9))))


def ports_of(engines):
    out = {}
    for e in engines or []:
        if str(e.get("port", "")).isdigit():
            out["127.0.0.1:%d" % int(e["port"])] = "strata" if e.get("source") == "strata" else "llamacpp"
    return out


def measured(rows, now, ports, model, norm=lambda m: m, span=7 * 86400):
    """Ce que chaque moteur a réellement donné pour ce modèle sur sept jours : {moteur: {"tps", "n", "ttft_ms"}} (3 réponses au moins)."""
    want, acc = norm(model), {}
    for r in rows or []:
        if r.get("status") != 200 or not r.get("model") or norm(r.get("model")) != want or not 0 <= now - float(r.get("ts") or 0) <= span:
            continue
        eng = optimize.engine_of(r.get("instance"), ports)
        if eng is None or not r.get("tps") or (r.get("out_tok") or 0) < 30:
            continue
        a = acc.setdefault(eng, {"tps": [], "ttft": []})
        a["tps"].append(r["tps"])
        if r.get("ttft_ms") is not None:
            a["ttft"].append(r["ttft_ms"])
    out = {}
    for eng, a in acc.items():
        if len(a["tps"]) >= optimize.MIN_SAMPLES:
            t = optimize.median(a["ttft"])
            out[eng] = {"tps": round(optimize.median(a["tps"]), 1), "n": len(a["tps"]), "ttft_ms": int(round(t)) if t is not None else None}
    return out


def alternation(rows, now, model, norm=lambda m: m, span=7 * 86400):
    """Les autres modèles de conversation demandés sur sept jours : part des demandes, changements de modèle par jour, noms les plus fréquents.
    Un moteur qui tient seul la carte paie un chargement à chaque changement : c'est ce que ce chiffre annonce."""
    want, seq = norm(model), []
    for r in sorted((r for r in rows or [] if r.get("model") and 0 <= now - float(r.get("ts") or 0) <= span), key=lambda r: r.get("ts") or 0):
        name = norm(r.get("model"))
        if r.get("path") in EMBED_PATHS or "embed" in str(name).lower():
            continue
        seq.append(name)
    others, counts, switches = 0, {}, 0
    for i, name in enumerate(seq):
        if name != want:
            others += 1
            counts[name] = counts.get(name, 0) + 1
        if i and (name == want) != (seq[i - 1] == want):
            switches += 1
    return {"requests": len(seq), "others": others, "share": int(round(100.0 * others / len(seq))) if seq else 0,
            "switches_day": round(switches / (span / 86400.0), 1), "names": [n for n, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]}


def first_fit(shape, hw, ctx, par, kvs=fit.KV_ORDER):
    """Premier cache de contexte (du plus précis au plus compact) avec lequel le modèle tient entièrement sur la carte, ou None."""
    for kv in kvs:
        if kv != "f16" and not shape.get("kv_elems"):
            continue
        sc = fit.scenario(shape, hw, ctx, kv, par)
        if sc["fits_vram"]:
            return sc
    return None


def _lim(level, text, go=""):
    return {"level": level, "text": text, "go": go}


def _perf(shape, sc, hw, loss=fit.BATCH_LOSS):
    if sc is None:
        return {"each": None, "total": None, "n": 1, "label": fit.speed_label(None)}
    th = fit.throughput(shape, sc, hw, loss)
    return {"each": th["each"], "total": th["total"], "n": th["n"], "label": fit.speed_label(th["each"])}


def _mem(sc, hw):
    return {"vram": sc["vram"] if sc else 0, "vram_total": hw["vram"], "ram": sc["ram"] if sc else 0, "ram_avail": hw["ram_avail"]}


def _option(tech, **kw):
    o = {"tech": tech, "label": LABEL[tech], "state": "na", "viable": False, "current": False, "recommended": False, "where": "", "settings": {},
         "tuning": [], "perf": {"each": None, "total": None, "n": 1, "label": fit.speed_label(None)}, "memory": None, "load_s": None,
         "first": "", "limits": [], "webui": [], "steps": [], "prereq": [], "apply": False, "go": "", "measured": None, "integrated": True, "would": "", "gainless": False, "other_model": False}
    o.update(kw)
    return o


def current_tech(c, norm=lambda m: m):
    """Moteur qui sert ce modèle aujourd'hui, et son entrée dans la table des moteurs (None pour Ollama)."""
    want = norm(c["shape"]["name"])
    for e in c.get("engines") or []:
        if norm(e.get("model") or "") == want:
            return ("strata" if e.get("source") == "strata" else "llamacpp"), e
    return "ollama", None


# ------------------------------------------------------------------ Ollama
def eval_ollama(c, alt, cur, engine):
    shape, hw, need = c["shape"], c["hwr"], c["need"]
    st = c.get("settings") or {}
    strata_on = bool((c.get("strata") or {}).get("enabled"))
    o = _option("ollama", go="#ollama/context")
    ctx, par = need["ctx"], need["parallel"]
    if strata_on or not hw["vram"]:
        sc = fit.scenario(shape, dict(hw, vram=0), ctx, "f16", par, "layers", gpu_frac=0.0)
        o["where"] = "Sur le processeur, sans carte graphique"
        o["state"] = "bad" if not sc["fits_ram"] else "warn"
        o["first"] = "lente"
        if strata_on:
            o["limits"].append(_lim("bad", "La carte est réservée à Strata (profil « Strata d'abord ») : Ollama ne sert plus que sur le processeur. "
                                           "Désactivez d'abord le profil pour rendre la carte à Ollama.", "#strata/profile"))
            o["state"] = "bad"
    else:
        kv_set = st.get("kv") if st.get("kv") in fit.KV_ORDER else "f16"   # le cache déjà en place d'abord : on ne revient pas en arrière sans raison
        sc = first_fit(shape, hw, ctx, par, kvs=(kv_set,) + tuple(k for k in fit.KV_ORDER if k != kv_set))
        if sc is not None:
            o["where"] = "Entièrement sur la carte"
            o["state"], o["first"] = "ok", "rapide"
            if sc["kv"] == "q4_0":
                o["limits"].append(_lim("warn", "Le modèle ne tient qu'avec le cache de contexte en q4_0 : la perte de qualité devient perceptible sur les longues conversations."))
        else:
            kv = "q8_0" if shape.get("kv_elems") else "f16"
            sc = fit.scenario(shape, hw, ctx, kv, par, "layers", gpu_frac=fit.solve_layers(shape, hw, ctx, kv, par))
            o["first"] = "lente"
            if not sc["fits_ram"]:
                o["state"], o["where"] = "bad", "Ne tient pas dans la mémoire de ce serveur"
                o["limits"].append(_lim("bad", "Même en débordant sur la mémoire système, le modèle ne tient pas avec ce contexte."))
            else:
                o["state"] = "warn"
                o["where"] = "%d %% des couches sur la carte, le reste sur le processeur" % round(sc["gpu_frac"] * 100)
                o["limits"].append(_lim("warn", "Ollama fait déborder des couches entières : chaque jeton relit cette part à la vitesse de la mémoire système, bien plus lente que la carte."))
                if shape.get("moe"):
                    o["limits"].append(_lim("info", "Ollama ne sait pas laisser seulement les experts en mémoire système : c'est ce que fait le moteur llama.cpp."))
            for smaller in fit.ctx_ladder(ctx // 2, shape.get("max_ctx")) if ctx > fit.MIN_CTX else ():
                if first_fit(shape, hw, smaller, par) is not None:
                    o["limits"].append(_lim("info", "Avec un contexte de %d jetons, le modèle tiendrait entièrement sur la carte." % smaller))
                    break
    o["settings"] = {"ctx": ctx, "kv": sc["kv"], "parallel": par}
    o["perf"], o["memory"], o["load_s"] = _perf(shape, sc, hw), _mem(sc, hw), load_seconds(shape["weights"])
    o["viable"] = o["state"] in ("ok", "warn")
    cur_ctx = (c.get("ctx_model") or st.get("ctx"))
    kv_now, par_now = st.get("kv") or "f16", int(st.get("parallel") or 1)
    restart = []
    if engine is not None and cur == "llamacpp":
        o["steps"].append("Supprimer le moteur llama.cpp « %s » : le routeur renvoie alors ce modèle à Ollama." % engine.get("id"))
    if cur_ctx != ctx or cur != "ollama":
        o["steps"].append("Fixer le contexte de %s à %d jetons." % (shape["name"], ctx))
    if sc["kv"] != kv_now and not strata_on and hw["vram"]:
        o["steps"].append("Passer le cache de contexte d'Ollama de %s à %s." % (kv_now, sc["kv"]))
        restart.append("cache")
    if par != par_now:
        o["steps"].append("Passer Ollama de %d à %d requête(s) simultanée(s)." % (par_now, par))
        restart.append("parallel")
    if restart:
        o["limits"].append(_lim("info", "Le cache de contexte et le nombre de requêtes simultanées sont communs à tous les modèles d'Ollama : "
                                        "Ollama redémarre pour les appliquer et décharge les modèles en mémoire."))
    if cur == "strata":
        o["steps"] = []   # la bascule passe par la désactivation du profil (voir la limite ci-dessus)
    o["current"] = cur == "ollama"
    o["apply"] = bool(o["viable"] and o["steps"] and not strata_on)
    o["tuning"] = ["Contexte de %d jetons pour ce modèle seulement." % ctx,
                   "Cache de contexte %s et %d requête(s) simultanée(s) : réglages communs à tous les modèles d'Ollama." % (sc["kv"], par)]
    return o


# ------------------------------------------------------------------ llama.cpp
def eval_llamacpp(c, alt, cur, engine):
    shape, hw, need = c["shape"], c["hwr"], c["need"]
    ll = c.get("llama") or {}
    caps = ll.get("caps") or {}
    strata_on = bool((c.get("strata") or {}).get("enabled"))
    o = _option("llamacpp", go="#llamacpp/engine")
    ctx, par = need["ctx"], need["parallel"]
    if not hw["vram"]:
        o["where"] = "Sans objet sans carte graphique"
        o["limits"].append(_lim("bad", "Sans carte graphique, placer les experts en mémoire système n'apporte rien : Ollama sert déjà tout sur le processeur."))
        return o
    kv = "q8_0" if shape.get("kv_elems") else "f16"
    sc = fit.scenario(shape, hw, ctx, kv, par)
    n, useful = 0, True
    if sc["fits_vram"]:
        o["where"], o["state"], o["first"] = "Entièrement sur la carte", "ok", "rapide"
        if first_fit(shape, hw, ctx, par) is not None:
            o["gainless"] = True
            o["limits"].append(_lim("info", "Le modèle tient déjà sur la carte avec Ollama : le moteur llama.cpp n'ajoute pas de débit, seulement ses réglages propres "
                                            "(cache de contexte par moteur, réutilisation des débuts d'invite)."))
    elif shape.get("moe") and shape.get("expert_bytes"):
        n = fit.solve_moe(shape, hw, ctx, kv, par)
        lm = shape.get("moe_layers") or shape.get("layers") or 0
        if n is None:
            sc, o["state"], o["where"] = None, "bad", "Ne tient pas sur la carte, même sans les experts"
            o["limits"].append(_lim("bad", "Même avec tous les experts en mémoire système, l'attention et le cache de contexte ne tiennent pas sur la carte avec ce contexte."))
        else:
            sc = fit.scenario(shape, hw, ctx, kv, par, "moe", n_cpu_moe=n)
            o["where"] = "Experts de %d couche(s) sur %d en mémoire système, le reste sur la carte" % (n, lm)
            if not sc["fits_ram"]:
                o["state"] = "bad"
                o["limits"].append(_lim("bad", "Il faut %s Go de mémoire système pour les experts ; ce serveur en a %s de disponibles." %
                                        (gio(sc["ram"]), gio(hw["ram_avail"] * fit.RAM_USABLE))))
            else:
                o["state"], o["first"] = "ok", "ralentie"
                o["limits"].append(_lim("warn", "La lecture d'une longue invite est plus lente que la génération quand des experts sont en mémoire système : "
                                                "le premier jeton d'un gros document ou d'une longue consigne se fait attendre."))
    else:
        useful = False
        sc = fit.scenario(shape, hw, ctx, kv, par, "layers", gpu_frac=fit.solve_layers(shape, hw, ctx, kv, par))
        o["state"], o["first"] = ("warn" if sc["fits_ram"] else "bad"), "lente"
        o["where"] = "%d %% des couches sur la carte, le reste sur le processeur" % round(sc["gpu_frac"] * 100)
        o["limits"].append(_lim("warn", "Ce modèle n'est pas à experts : llama.cpp le ferait déborder par couches, comme Ollama, sans gain de débit."))
    if sc is not None:
        o["perf"], o["memory"] = _perf(shape, sc, hw), _mem(sc, hw)
        if o["state"] == "ok" and o["perf"]["each"] is not None and o["perf"]["each"] < SLOW_TPS:
            o["state"] = "warn"
    o["load_s"] = load_seconds(shape["weights"])
    # --- limites propres aux moteurs de l'appliance
    if strata_on:
        o["limits"].append(_lim("bad", "La carte est réservée à Strata (profil « Strata d'abord ») : un moteur llama.cpp manquerait de mémoire vidéo. "
                                       "Désactivez d'abord le profil.", "#strata/profile"))
        o["state"] = "bad"
    if need["images"]:
        o["limits"].append(_lim("bad", "Un moteur llama.cpp de l'appliance ne lit pas les images (réponse 400) : ce besoin n'est pas couvert."))
        if o["state"] in ("ok", "warn"):
            o["state"] = "bad"
    elif "vision" in (c.get("caps") or ()):
        o["limits"].append(_lim("warn", "Ce modèle lit les images avec Ollama ; servi par un moteur llama.cpp, une image jointe est refusée (réponse 400)."))
    if need["usage"] in ("agent", "api"):
        o["limits"].append(_lim("info", "Les demandes en mode brut (« raw », « suffix », « context ») sont refusées par un moteur : certaines extensions de complétion de code s'en servent."))
    load = o["load_s"]
    if alt["others"]:
        o["limits"].append(_lim("warn", "Un seul moteur occupe la carte à la fois : %d %% des demandes de la semaine visent d'autres modèles (%s), soit environ %s changement(s) par jour, "
                                        "chacun au prix d'un chargement d'environ %d s." % (alt["share"], ", ".join(alt["names"]), num(alt["switches_day"]), load)))
    else:
        o["limits"].append(_lim("info", "Un seul moteur occupe la carte à la fois : alterner avec un modèle d'Ollama coûte un chargement d'environ %d s à chaque changement." % load))
    if need["docs"] and sc is not None:
        room = max(0, hw["vram"] * fit.VRAM_USABLE - sc["vram"])
        if room < EMBED_ROOM:
            o["limits"].append(_lim("warn", "Les embeddings restent servis par Ollama : il ne reste que %s Go de mémoire vidéo à côté du moteur, "
                                            "l'indexation d'un gros lot de documents passera par le processeur." % gio(room)))
        else:
            o["limits"].append(_lim("info", "Les embeddings restent servis par Ollama, à côté du moteur (%s Go de mémoire vidéo libres)." % gio(room)))
    if ll.get("installed"):
        if n and not caps.get("n_cpu_moe", True) and not caps.get("override_tensor", True):
            o["limits"].append(_lim("bad", "La version installée de llama-server ne sait pas placer les experts en mémoire système : mettez-la à jour.", "#llamacpp/program"))
            o["state"] = "bad"
        if need["tools"] and caps and not caps.get("jinja", True):
            o["limits"].append(_lim("warn", "La version installée de llama-server n'a pas l'option --jinja : l'appel d'outils ne fonctionnera pas.", "#llamacpp/program"))
    else:
        o["prereq"].append({"text": "Installer le programme llama.cpp (Performance > llama.cpp > Programme).", "go": "#llamacpp/program"})
    o["viable"] = o["state"] in ("ok", "warn") and useful
    # --- réglages retenus pour ce matériel et cet usage
    keep = alt["share"] < KEEP_SHARE
    mlock = bool(n and sc is not None and sc["ram"] + MLOCK_MARGIN <= hw["ram_avail"] * fit.RAM_USABLE)
    o["settings"] = {"ctx": ctx, "kv": kv, "parallel": par, "n_cpu_moe": n or 0, "cache_reuse": CACHE_REUSE, "idle_min": 0 if keep else IDLE_MIN, "boot": keep, "mlock": mlock}
    o["tuning"] = ["Cache de contexte %s propre à ce moteur : les autres modèles ne changent pas." % kv,
                   "Réutilisation des débuts d'invite (%d jetons) : les consignes et les outils d'Open WebUI ne sont pas relus à chaque message." % CACHE_REUSE]
    if mlock:
        o["tuning"].append("Experts verrouillés en mémoire système : ils ne sont jamais déplacés vers le disque.")
    if keep:
        o["tuning"].append("Démarre avec le serveur et reste chargé : ce modèle reçoit l'essentiel des demandes, personne n'attend un chargement.")
    else:
        o["tuning"].append("S'arrête après %d minutes sans demande pour rendre la carte aux autres modèles ; la demande suivante attend le chargement (environ %d s)." % (IDLE_MIN, load))
    same = engine is not None and cur == "llamacpp" and all(engine.get(k) == v for k, v in o["settings"].items() if k != "n_cpu_moe") \
        and int(engine.get("n_cpu_moe") or 0) == o["settings"]["n_cpu_moe"]
    desc = "contexte %d, cache %s, %d requête(s) simultanée(s)" % (ctx, kv, par) + (", experts de %d couche(s) en mémoire système" % n if n else "")
    if o["viable"] and not same:
        if engine is not None and cur == "llamacpp":
            o["steps"].append("Modifier le moteur « %s » : %s." % (engine.get("id"), desc))
        else:
            o["steps"].append("Créer un moteur llama.cpp pour %s : %s." % (shape["name"], desc))
        o["steps"].append("Le routeur lui envoie les demandes de ce modèle : les applications gardent la même adresse et le même nom.")
    o["current"] = cur == "llamacpp"
    o["apply"] = bool(o["viable"] and o["steps"] and not o["prereq"] and cur != "strata")
    return o


# ------------------------------------------------------------------ Strata
def strata_ctx(ctx):
    return next((x for x in strata.CTX_CHOICES if x >= ctx), strata.CTX_CHOICES[-1])


def strata_speed(m, plan, hw):
    """Fourchette de débit de Strata (bas, haut), ou (None, None). Haut : tout expert demandé est sur la carte. Bas : les experts sont pris
    sur la carte en proportion des octets qu'elle garde. Le classement par fréquence d'usage place le débit réel entre les deux."""
    if not hw.get("gpu_eff") or not m.get("experts") or not m.get("used"):
        return None, None
    frac = m["used"] / float(m["experts"])
    eb, on_gpu = m["experts_gib"] * GIB, plan["experts"]["vram"] * GIB
    kv = next((p["gib"] for p in plan["vram"]["parts"] if p["key"] == "kv"), 0.0) * GIB * fit.KV_FILL
    dense = sum(p["gib"] for p in plan["vram"]["parts"] if p["key"] in ("dense", "mtp")) * GIB
    high = fit.tps(dense + eb * frac + kv, 0, hw)
    low = fit.tps(dense + on_gpu * frac + kv, max(0.0, eb - on_gpu) * frac, hw)
    return low, high


def eval_strata(c, alt, cur, engine, norm=lambda m: m):
    shape, hw, need = c["shape"], c["hwr"], c["need"]
    s = c.get("strata") or {}
    shw = s.get("hw") or {}
    o = _option("strata", go="#strata/profile")
    if not hw["vram"] or not shw.get("vram_mib"):
        o["where"] = "Sans objet sans carte graphique"
        o["limits"].append(_lim("bad", "Strata demande une carte graphique de calcul."))
        return o
    ctx, par = strata_ctx(need["ctx"]), min(need["parallel"], 4)
    prof = dict(s.get("profile") or {}, ctx=ctx, parallel=par, vision="cpu" if need["images"] else "off")
    prof.pop("enabled", None)
    plan = strata.plan(shw["vram_mib"], shw["ram_mib"], prof)
    m = strata.model_info(plan["model"])
    served = plan["name"]
    ok = plan["verdict"] != "bad"
    o["state"] = "ok" if plan["verdict"] == "ok" else "warn" if ok else "bad"
    o["where"] = {"gpu": "Tout le modèle de Strata sur la carte", "resident": "Experts les plus utilisés sur la carte, copie de tous les experts en mémoire système"}.get(
        plan["mode"], "Non viable sur cette machine")
    o["first"] = "rapide" if plan["mode"] == "gpu" else "ralentie" if ok else ""
    if not ok:
        o["limits"].append(_lim("bad", plan["verdict_text"]))
    if norm(served) != norm(shape["name"]):
        o["other_model"] = True   # jamais conseillé d'office : changer de moteur ne doit pas changer de modèle sans que ce soit choisi
        if o["state"] == "ok":
            o["state"] = "warn"
        o["limits"].append(_lim("warn", "Strata ne sert que les modèles de son catalogue : c'est %s (%s Go à télécharger) qui répondra sous le nom « %s », pas %s." %
                                (m["label"], num(m["file_gib"]), served, shape["name"])))
    cap = plan["settings"]["ollama_cap"]
    if alt["others"]:
        o["limits"].append(_lim("warn", "Ollama passe en annexe sur le processeur (mémoire plafonnée à %s Go) : les autres modèles demandés cette semaine (%s) y deviennent très lents "
                                        "ou ne tiennent plus." % (num(cap), ", ".join(alt["names"]))))
    else:
        o["limits"].append(_lim("warn", "Ollama passe en annexe sur le processeur (mémoire plafonnée à %s Go) : il ne sert plus que de petits modèles, lentement." % num(cap)))
    if need["docs"]:
        o["limits"].append(_lim("warn", "Les embeddings de la base de documents sont calculés sur le processeur : l'indexation d'un gros lot est nettement plus lente."))
    if need["parallel"] > 4:
        o["limits"].append(_lim("warn", "Strata accepte au plus 4 requêtes simultanées ; le besoin en demande %d." % need["parallel"]))
    if ctx != need["ctx"]:
        o["limits"].append(_lim("info", "Strata propose des contextes de 8192 à 65536 jetons : %d sera utilisé." % ctx))
    if need["images"]:
        o["limits"].append(_lim("info", "Images : lecteur sur processeur, quelques secondes par image et environ 1 Go de mémoire système."))
    if any(e.get("source") != "strata" for e in c.get("engines") or []):
        o["limits"].append(_lim("info", "Les moteurs llama.cpp déjà créés ne peuvent pas tourner pendant que Strata tient la carte."))
    o["limits"].append(_lim("info", "Débit non mesuré sur cette carte : la fourchette ci-dessus encadre le résultat, la tâche « Mesurer le débit » de l'écran Strata tranche."))
    low, high = strata_speed(m, plan, hw) if ok else (None, None)
    o["perf"] = {"each": low, "total": low, "n": par, "low": low, "high": high, "label": fit.speed_label(low)}
    used_vram = sum(p["gib"] for p in plan["vram"]["parts"]) * GIB
    o["memory"] = {"vram": int(used_vram), "vram_total": hw["vram"], "ram": int(plan["experts"]["ram"] * GIB), "ram_avail": hw["ram_avail"]}
    o["load_s"] = load_seconds(m["file_gib"] * GIB)
    o["settings"] = {"ctx": ctx, "parallel": par, "vision": prof["vision"], "model": plan["model"], "name": served}
    o["tuning"] = ["Contexte de %d jetons et %d requête(s) simultanée(s) : le cache d'experts de la carte reçoit le reste de la mémoire vidéo." % (ctx, par),
                   "Ollama gardé en annexe sur le processeur pour les embeddings et les petits modèles."]
    o["viable"] = ok
    on = bool(s.get("enabled"))
    p0 = s.get("profile") or {}
    same = on and p0.get("ctx") == ctx and p0.get("parallel") == par and (p0.get("vision") or "off") == prof["vision"]
    if not s.get("installed"):
        o["prereq"].append({"text": "Installer Strata, puis préparer le modèle (Performance > Strata > Installation et mesure).", "go": "#strata/setup"})
    if ok and not same:
        o["steps"] = ["Activer le profil « Strata d'abord » : contexte %d, %d requête(s) simultanée(s)." % (ctx, par),
                      "Réserver la carte à Strata et passer Ollama sur le processeur (Ollama redémarre).",
                      "Déclarer Strata au routeur sous le nom « %s »." % served]
    o["current"] = cur == "strata"
    o["apply"] = bool(ok and o["steps"] and not o["prereq"])
    return o


# ------------------------------------------------------------------ vLLM
def eval_vllm(c):
    shape, hw, need = c["shape"], c["hwr"], c["need"]
    o = _option("vllm", integrated=False, would="bad")
    o["limits"].append(_lim("info", "vLLM n'est pas intégré à l'appliance : cette fiche dit seulement s'il vaudrait la peine de l'ajouter pour ce besoin."))
    if not hw["vram"]:
        o["where"] = "Sans objet sans carte graphique"
        o["limits"].append(_lim("bad", "vLLM demande une carte graphique : il ne déborde pas sur le processeur."))
        return o
    v = vendor(c.get("hw", {}).get("gpus"))
    sc = fit.scenario(shape, hw, need["ctx"], "f16", need["parallel"])
    want = shape["weights"] * VLLM_OVERHEAD + sc["kv_bytes"]
    budget = hw["vram"] * VLLM_GPU_SHARE
    fits = want <= budget
    if not fits:
        o["where"] = "Sans objet ici : le modèle ne tient pas entièrement sur la carte"
        o["limits"].append(_lim("bad", "vLLM garde tout le modèle sur la carte, sans débordement vers la mémoire système ni placement des experts : il lui faudrait %s Go, "
                                       "la carte lui en offre %s." % (gio(want), gio(budget))))
    else:
        o["perf"] = _perf(shape, sc, hw, VLLM_BATCH_LOSS)
        o["memory"] = {"vram": int(budget), "vram_total": hw["vram"], "ram": 0, "ram_avail": hw["ram_avail"]}
        if need["parallel"] < VLLM_MIN_PARALLEL:
            o["where"], o["would"] = "Sans intérêt pour ce besoin : aucun gain pour une ou deux requêtes à la fois", "warn"
        elif v == "nvidia":
            o["where"], o["would"] = "À envisager : son traitement par lots sert ce besoin", "ok"
        else:
            o["where"], o["would"] = "Incertain sur cette carte", "warn"
    if v == "amd":
        o["limits"].append(_lim("warn", "Carte AMD : vLLM publie des images ROCm, validées surtout sur les cartes de centre de données (Instinct) ; "
                                        "une Radeon grand public n'est pas garantie."))
    elif v != "nvidia":
        o["limits"].append(_lim("warn", "Carte non reconnue comme NVIDIA ou AMD : vLLM ne la prendra sans doute pas en charge."))
    o["limits"].append(_lim("warn", "vLLM lit les poids au format Hugging Face (safetensors, AWQ, GPTQ) ; le GGUF d'Ollama n'y est qu'expérimental : "
                                    "il faudrait télécharger une seconde copie du modèle."))
    o["limits"].append(_lim("warn", "vLLM réserve la mémoire vidéo pour lui seul (90 % par défaut) : Ollama et les moteurs llama.cpp ne pourraient plus partager la carte."))
    o["limits"].append(_lim("info", "Son intérêt : regrouper de nombreuses requêtes simultanées en lots. Pour une ou deux personnes, il n'apporte pas de débit par requête."))
    return o


# ------------------------------------------------------------------ Open WebUI
def _names(items, limit=4):
    names = [str(p.get("name") or p.get("id")) for p in items]
    return ", ".join(names[:limit]) + (" et %d autre(s)" % (len(names) - limit) if len(names) > limit else "")


def webui_effects(tech, opt, c):
    """Ce que la bascule change dans Open WebUI : visibilité du modèle, outils, assistant PowerPoint, filtre de réflexion, tâches de fond.
    Chaque ligne : {"state": ok | warn | bad | info, "name", "text"}."""
    w = c.get("webui") or {}
    need, caps, shape = c["need"], c.get("caps"), c["shape"]
    if not w.get("deployed"):
        return [{"state": "info", "name": "Open WebUI", "text": "Open WebUI n'est pas déployé sur ce serveur : rien à vérifier de ce côté."}]
    out = []
    add = lambda state, name, text: out.append({"state": state, "name": name, "text": text})
    mode = w.get("backends") or "ollama"
    settings = opt.get("settings") or {}
    # --- le modèle dans la liste d'Open WebUI
    if tech == "ollama":
        if mode == "llama":
            add("warn", "Liste des modèles", "Open WebUI est réglé sur « llama.cpp seulement » : ce modèle n'y apparaîtra plus tant que vous ne repassez pas à "
                                             "« Ollama et llama.cpp » (Open WebUI > Moteurs et tâches).")
        else:
            add("ok", "Liste des modèles", "Le modèle reste proposé sous le même nom ; les conversations existantes continuent.")
    elif tech == "llamacpp":
        add("ok", "Liste des modèles", "Le modèle garde son nom : Open WebUI passe par le routeur, qui l'envoie au moteur. Les conversations existantes continuent.")
    elif tech == "strata":
        if settings.get("name") and settings["name"] != shape["name"]:
            add("warn", "Liste des modèles", "Strata apparaît sous le nom « %s » : c'est un autre modèle dans la liste, à choisir dans chaque conversation "
                                             "(ou à définir comme modèle par défaut)." % settings["name"])
        else:
            add("ok", "Liste des modèles", "Le modèle garde son nom dans la liste.")
    # --- plugins
    if not w.get("available"):
        add("info", "Plugins", "La liste des plugins n'a pas pu être lue (%s) : leurs effets ne sont pas vérifiés." % (w.get("reason") or "Open WebUI ne répond pas"))
    plugins = w.get("plugins") or []
    tools = [p for p in plugins if p.get("family") == "tool"]
    tools_cap = None if caps is None else ("tools" in caps)
    if tools or need["tools"]:
        what = ("%d outil(s) installé(s) (%s)" % (len(tools), _names(tools))) if tools else "Outils"
        if tech == "strata":
            add("warn", "Outils", "%s : l'appel d'outils passe par la même traduction que llama.cpp mais n'a pas été vérifié avec Strata ; essayez un outil simple avant de compter dessus." % what)
        elif tools_cap is False:
            add("bad", "Outils", "%s : ce modèle n'annonce pas l'appel d'outils, Open WebUI ne pourra pas les appeler en mode natif." % what)
        elif tech == "llamacpp" and (c.get("llama") or {}).get("installed") and not ((c.get("llama") or {}).get("caps") or {}).get("jinja", True):
            add("bad", "Outils", "%s : la version installée de llama-server n'a pas l'option --jinja, les appels d'outils ne seront pas compris." % what)
        elif tech == "llamacpp":
            add("ok", "Outils", "%s : le moteur traduit les appels d'outils natifs avec le gabarit du modèle." % what)
        else:
            add("ok", "Outils", "%s : appel d'outils natif pris en charge par Ollama pour ce modèle." % what)
    if any(p.get("id") == SLIDES_TOOL for p in tools):
        ctx = int(settings.get("ctx") or need["ctx"])
        if ctx < SLIDES_CTX:
            add("warn" if need["tools"] else "info", "Assistant PowerPoint", "Avec %d jetons de contexte, un fichier .pptx joint volumineux ne passera pas : l'assistant en demande au moins %d." % (ctx, SLIDES_CTX))
        elif tech == "strata":
            add("warn", "Assistant PowerPoint", "Contexte suffisant (%d jetons), mais l'assistant est à rebâtir sur le modèle de Strata (Open WebUI > Plugins > Assistant PowerPoint)." % ctx)
        else:
            add("ok", "Assistant PowerPoint", "Contexte suffisant (%d jetons) pour reprendre un fichier .pptx joint." % ctx)
    think = next((p for p in plugins if p.get("family") == "function" and re.search(r"think|r[ée]flexion", "%s %s" % (p.get("id"), p.get("name")), re.I)), None)
    if think is not None:
        if tech == "strata":
            add("warn", "Bouton « réflexion »", "Le filtre qui coupe la réflexion n'a pas été vérifié avec Strata.")
        elif caps is not None and "thinking" not in caps:
            add("info", "Bouton « réflexion »", "Sans effet ici : ce modèle ne raisonne pas avant de répondre.")
        elif tech == "llamacpp":
            add("ok", "Bouton « réflexion »", "Le filtre agit aussi sur le moteur : la consigne est traduite pour llama-server.")
        else:
            add("ok", "Bouton « réflexion »", "Le filtre coupe la réflexion du modèle, comme aujourd'hui.")
    # --- tâches de fond : titres, étiquettes, suggestions
    par = int(settings.get("parallel") or need["parallel"])
    slow = opt.get("first") in ("ralentie", "lente")
    task = str(w.get("task_model") or "")
    served = settings.get("name") or shape["name"]
    if task and task != served:
        add("ok", "Tâches de fond", "Titres, étiquettes et suggestions de suite sont confiés à %s : ils n'occupent plus le modèle des conversations." % task)
    elif par >= 2:
        add("ok", "Tâches de fond", "Titres, étiquettes et suggestions de suite passent en parallèle de vos messages (%d requêtes simultanées)." % par)
    else:
        add("warn" if slow else "info", "Tâches de fond",
            "Open WebUI demande aussi au modèle les titres, les étiquettes et les suggestions de suite : avec une seule requête à la fois, elles passent avant ou après votre message. "
            "Un petit modèle dédié à ces tâches (Open WebUI > Moteurs et tâches) évite cette attente.")
        out[-1]["go"] = "#webui/engines"
    return out


# ------------------------------------------------------------------ évaluation complète
def _value(o, need):
    p = o["perf"]
    v = p.get("total") if need["parallel"] > 1 else p.get("each")
    return float(v or 0.0)


def recommend(options, need):
    """Moteur conseillé : le meilleur débit parmi ceux qui couvrent le besoin ; à moins de 5 % d'écart, le plus simple. None si aucun."""
    cands = [o for o in options if o["viable"] and o["tech"] != "vllm" and not o.get("other_model") and not any(l["level"] == "bad" for l in o["limits"])]
    if not cands:
        return None
    if any(not o.get("gainless") for o in cands):   # un moteur qui n'ajoute que ses réglages ne passe pas devant celui qui sert déjà tout sur la carte
        cands = [o for o in cands if not o.get("gainless")]
    best = max(_value(o, need) for o in cands)
    near = [o for o in cands if _value(o, need) >= best * (1 - TIE)]
    return min(near, key=lambda o: ORDER[o["tech"]])["tech"]


def evaluate(c, now, norm=lambda m: m):
    """Comparaison complète. c : contexte rassemblé par la console (voir server.switch_context) ; c["need"] est déjà validé."""
    shape, need = c["shape"], dict(c["need"])
    notes = []
    mx = shape.get("max_ctx")
    if isinstance(mx, int) and 0 < mx < need["ctx"]:
        fitting = [x for x in CTX_CHOICES if x <= mx] or [CTX_CHOICES[0]]
        need["ctx"] = fitting[-1]
        notes.append("Ce modèle accepte au plus %d jetons de contexte : la comparaison est faite avec %d." % (mx, need["ctx"]))
    c = dict(c, need=need)
    caps = c.get("caps")
    if need["images"] and caps is not None and "vision" not in caps:
        notes.append("Ce modèle ne lit pas les images, quel que soit le moteur : choisissez un modèle de vision pour ce besoin.")
    if need["tools"] and caps is not None and "tools" not in caps:
        notes.append("Ce modèle n'annonce pas l'appel d'outils : les outils d'Open WebUI et des agents ne fonctionneront pas en mode natif.")
    if not c["hwr"].get("calibrated") and c["hwr"].get("vram"):
        notes.append("La carte n'est pas calibrée : les débits reposent sur sa bande passante théorique et sont optimistes (Optimisation > Calibrage).")
    ports = ports_of(c.get("engines"))
    alt = alternation(c.get("rows"), now, shape["name"], norm)
    cur, engine = current_tech(c, norm)
    got = measured(c.get("rows"), now, ports, shape["name"], norm)
    options = [eval_ollama(c, alt, cur, engine), eval_llamacpp(c, alt, cur, engine), eval_strata(c, alt, cur, engine, norm), eval_vllm(c)]
    for o in options:
        o["measured"] = got.get(o["tech"])
        o["webui"] = webui_effects(o["tech"], o, c) if o["tech"] != "vllm" else []
    rec = recommend(options, need)
    by = {o["tech"]: o for o in options}
    seen, est = by[cur]["measured"], by[cur]["perf"].get("each")
    if seen and est and need["parallel"] == 1 and seen["tps"] < optimize.SLOW_RATIO * est:
        notes.append("Avec %s, le débit mesuré (%s jetons/s) est loin de l'estimation (%s) : mesurez la mémoire du serveur et calibrez la carte avant de vous fier aux chiffres "
                     "(Optimisation > Calibrage)." % (LABEL[cur], num(seen["tps"]), num(est)))
    if rec:
        by[rec]["recommended"] = True
    gain = None
    if rec and rec != cur:
        a, b = _value(by[cur], need), _value(by[rec], need)
        if a > 0 and b > 0:
            gain = int(round(100.0 * (b - a) / a))
    if rec is None and cur != "strata" and (c.get("strata") or {}).get("enabled"):
        summary = "La carte est réservée à Strata : ce modèle ne peut être servi que sur le processeur. Désactivez le profil « Strata d'abord » pour comparer les autres moteurs."
    elif rec is None:
        summary = "Aucun moteur ne couvre ce besoin avec ce modèle sur ce serveur : réduisez le contexte ou choisissez un modèle plus léger."
    elif rec == cur and not by[rec]["steps"]:
        summary = "%s sert déjà ce modèle avec les réglages qui conviennent à ce besoin : rien à changer." % LABEL[rec]
    elif rec == cur:
        summary = "%s reste le bon moteur pour ce besoin ; ses réglages sont à ajuster." % LABEL[rec]
    elif gain is not None and gain > 0:
        summary = "%s donnerait environ %d %% de débit en plus que %s pour ce besoin." % (LABEL[rec], gain, LABEL[cur])
    else:
        summary = "%s est le moteur qui couvre le mieux ce besoin." % LABEL[rec]
    return {"t": int(now), "model": shape["name"], "weights": shape["weights"], "moe": bool(shape.get("moe")), "need": need, "usage": USAGES[need["usage"]]["label"],
            "notes": notes, "options": options, "recommended": rec, "current": cur, "gain_pct": gain, "summary": summary,
            "traffic": alt, "hw": {"vram": c["hwr"]["vram"], "ram_avail": c["hwr"]["ram_avail"], "gpus": list(c.get("hw", {}).get("gpus") or []),
                                   "calibrated": bool(c["hwr"].get("calibrated"))}}
