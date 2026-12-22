"""Strata (moteur d'inférence à cache d'experts) au cœur de l'appliance : profil « Strata d'abord ».

Le paradigme : la carte graphique appartient à Strata, qui sert le modèle Qwen3 par défaut des applications ; Ollama devient une annexe
bornée (processeur seulement, mémoire plafonnée) pour les petits modèles (embeddings de la base de documents, modèles d'appoint).
Le routeur voit Strata comme un moteur de plus (table des moteurs, /etc/ollamabuntu/engines.json) : mêmes clés d'API, même politique,
même journal, mêmes noms de modèles pour Open WebUI et les applications.

Ce module ne contient que des fonctions pures (aucun processus, aucun accès réseau) :
- le PLAN MÉMOIRE : à partir de la mémoire vidéo et de la mémoire système, où vont les poids fixes, le cache de contexte, le cache
  d'experts sur la carte, les experts gardés en mémoire système et ceux lus sur le disque ; ce qui reste aux autres services ;
- les ARGUMENTS de « strata launch » qui appliquent ce plan (options documentées de Strata, et « --set » pour les options du moteur) ;
- les FICHIERS que la console écrit (réglages du service, annexe Ollama) ;
- les SCRIPTS des tâches visibles dans la console (vérification, installation par le compte « strata », préparation, mesure).

Les tailles du catalogue sont des estimations tirées des fichiers publiés (taille du GGUF, géométrie des experts) : le plan est une
prévision, pas une mesure. La mesure (tâche « Mesurer ») tranche.
"""
import json
import re

SCRIPT = "/usr/local/lib/ollamabuntu/strata-phase0.sh"
SERVE = "/usr/local/lib/ollamabuntu/strata-serve.sh"
STATE_DIR = "/var/lib/ollamabuntu/strata"
HOME_DIR = STATE_DIR + "/home"      # Strata s'installe « par utilisateur » : le compte de service « strata » a ce dossier, hors du compte root
DATA_DIR = HOME_DIR + "/models"     # modèles téléchargés par Strata (plusieurs dizaines de Go) ; DOIT rester sous le home du compte : Strata refuse tout dossier sous /var/lib (« system folder ») hors du home de l'utilisateur
BIN = HOME_DIR + "/.local/bin/strata"
USER = "strata"
UNIT = "ollamabuntu-strata.service"
ENV_FILE = "/etc/ollamabuntu/strata.env"                 # arguments du service (écrits par la console, lus par strata-serve.sh)
OLLAMA_ENV = "/etc/ollamabuntu/ollama-strata.env"        # Ollama en annexe : processeur seulement
OLLAMA_DROPIN = "/etc/systemd/system/ollama.service.d/50-strata.conf"
ENGINE_ID = "strata"
ENGINE_PORT = 11690                 # démon compatible Ollama (plage des moteurs 11600-11699)
BACKEND_PORT = 11790                # serveur Strata lui-même, 127.0.0.1 seulement (plage 11700-11799)

KINDS = {"check": "strata-check", "install": "strata-install", "bench": "strata-bench", "plan": "strata-plan", "launch": "strata-launch",
         "status": "strata-status", "stop": "strata-stop", "prepare": "strata-prepare"}
TITLES = {"strata-check": "Strata : vérification de la machine", "strata-install": "Strata : installation", "strata-bench": "Strata : mesure du débit",
          "strata-plan": "Strata : plan de lancement (ce qui manque)", "strata-launch": "Strata : lancement", "strata-status": "Strata : état",
          "strata-stop": "Strata : arrêt", "strata-prepare": "Strata : préparation du modèle (téléchargement)"}
ARGS_RE = re.compile(r"^[A-Za-z0-9 ._=:/@-]{0,200}$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9._=:/@-]{1,120}$")    # un mot d'argument du service : jamais d'espace, de guillemet ni de caractère du shell
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,99}$")
URL_RE = re.compile(r"^http://(?:127\.0\.0\.1|localhost):(\d{2,5})$")

_REPO = r"https://(?:github\.com|raw\.githubusercontent\.com)/Niko1221/Strata/"
# Formes d'installation acceptées, et elles seules (tout enchaînement, redirection ou substitution est refusé) :
#   curl|wget [options] 'adresse du dépôt' [| sh|bash [-s -- options]]
#   curl [options] 'adresse du dépôt' -o fichier && sh|bash fichier        (forme du README de Strata depuis la 0.2)
# Les options sont des drapeaux (-fsSL, -qO-) ou des options longues suivies au plus d'un nombre (--connect-timeout 15, --max-time 120).
INSTALL_RE = re.compile(
    r"^(?:curl|wget)(?: (?:-[A-Za-z]+-?|--[a-z][a-z-]{1,30}(?: \d{1,5})?))* '" + _REPO + r"[A-Za-z0-9._~/%+-]{1,200}'"
    r"(?:(?: -[oO] ?(?P<out>[A-Za-z0-9_][A-Za-z0-9_.-]{0,40}))? && (?:ba)?sh (?P=out)"
    r"|(?: \| (?:ba)?sh(?: -s --(?: [A-Za-z0-9=._-]{1,40}){0,4})?)?)$")
OFFICIAL_INSTALL = ("curl -fsSL --connect-timeout 15 --max-time 120 "
                    "https://github.com/Niko1221/Strata/releases/latest/download/install.sh -o install.sh && sh install.sh")

GIB = 1024 ** 3
MIB = 1024 ** 2

# ------------------------------------------------------------------ catalogue
# Qwen3.6-35B-A3B : 40 couches, 256 experts par couche (10 240 experts), 8 actifs par mot ; un expert = 3 x 2048 x 512 poids.
# experts_gib : tous les experts à cette quantification ; dense_gib : ce qui reste toujours sur la carte (attention, DeltaNet, routeurs,
# experts partagés, tête de sortie) ; kv_kib : cache de contexte par mot et par conversation (10 couches d'attention + bloc MTP, docs/QWEN36.md).
MODELS = {
    "qwen36-q4": {"family": "qwen36", "model": "ud-q4_k_xl", "name": "qwen3.6:35b-a3b", "label": "Qwen3.6-35B-A3B (UD-Q4_K_XL)",
                  "file_gib": 21.3, "experts_gib": 17.5, "dense_gib": 3.0, "kv_kib": 45, "state_gib": 0.07, "mtp_gib": 1.0, "experts": 256, "used": 8, "default": True},
    "qwen36-q6": {"family": "qwen36", "model": "ud-q6_k_xl", "name": "qwen3.6:35b-a3b-q6", "label": "Qwen3.6-35B-A3B (UD-Q6_K_XL)",
                  "file_gib": 30.4, "experts_gib": 24.6, "dense_gib": 4.0, "kv_kib": 45, "state_gib": 0.07, "mtp_gib": 1.0, "experts": 256, "used": 8},
    "qwen36-q8": {"family": "qwen36", "model": "q8_0", "name": "qwen3.6:35b-a3b-q8", "label": "Qwen3.6-35B-A3B (Q8_0)",
                  "file_gib": 35.2, "experts_gib": 31.9, "dense_gib": 3.3, "kv_kib": 45, "state_gib": 0.07, "mtp_gib": 1.0, "experts": 256, "used": 8},
}
DEFAULT_MODEL = "qwen36-q4"

# Réservations fixes (Gio). Sur la carte : réserve du moteur (docs/QWEN36.md, « 0.77 GiB reserve ») et tampons de calcul du découpage
# des invites (2048 mots en mode hybride). En mémoire système : le système et les services de l'appliance, le processus serveur de
# Strata (tampons épinglés), Open WebUI, l'annexe Ollama (plafond imposé par le profil), le lecteur d'images sur processeur.
VRAM_RESERVE_GIB = 0.77
VRAM_COMPUTE_GIB = 0.6
RAM_SYSTEM_GIB = 1.5
RAM_STRATA_HOST_GIB = 1.5
RAM_WEBUI_GIB = 1.0
RAM_VISION_GIB = 1.0
OLLAMA_CAP_GIB = 2.0
HEADROOM_GIB = 3.0                  # marge laissée libre (STRATA_RESIDENT_HEADROOM_GIB ; 4 par défaut chez Strata, sans plafond sur les autres services)
SLOT_SHARE_MAX = 0.35               # au-delà, les conversations parallèles mangent trop de place aux experts (règle de Strata en mode hybride)

CTX_CHOICES = (8192, 16384, 32768, 65536)
VISION_MODES = ("off", "cpu")

# Profils matériels connus : le plan peut être calculé pour eux même quand la machine détectée est différente (« et si ? »).
HW_PRESETS = {
    "rx7800xt-16": {"label": "Radeon RX 7800 XT 16 Go + 16 Go de RAM", "vram_mib": 16368, "ram_mib": 15872, "arch": "gfx1101"},
}

DEFAULT_PROFILE = {"enabled": False, "model": DEFAULT_MODEL, "name": "", "ctx": 32768, "parallel": 1, "vision": "off", "mtp": True, "think": "off",
                   "headroom": HEADROOM_GIB, "ollama_cap": OLLAMA_CAP_GIB, "webui": True, "install_cmd": ""}


def _round(x, step=0.1):
    return round(round(x / step) * step, 2)


def model_info(key):
    if key not in MODELS:
        raise ValueError("modèle Strata inconnu")
    return MODELS[key]


def kv_gib(m, ctx, parallel):
    """Cache de contexte de toutes les conversations ouvertes, plus leur état récurrent (DeltaNet)."""
    return parallel * (ctx * m["kv_kib"] / 1024.0 / 1024.0 + m["state_gib"])


def profile_clean(data, cur=None):
    """Valide les réglages du profil (ValueError sinon) ; les champs absents gardent leur valeur actuelle."""
    out = dict(DEFAULT_PROFILE, **(cur or {}))
    data = data if isinstance(data, dict) else {}
    if "enabled" in data:
        out["enabled"] = bool(data["enabled"])
    if "model" in data:
        model_info(str(data["model"]))
        out["model"] = str(data["model"])
    if "name" in data:
        n = str(data.get("name") or "").strip()
        if n and not MODEL_RE.match(n):
            raise ValueError("nom du modèle présenté aux applications : lettres, chiffres et . _ : / @ -")
        out["name"] = n
    if "ctx" in data:
        try:
            v = int(data["ctx"])
        except (TypeError, ValueError):
            raise ValueError("contexte : 8K, 16K, 32K ou 64K")
        if v not in CTX_CHOICES:
            raise ValueError("contexte : 8K, 16K, 32K ou 64K")
        out["ctx"] = v
    if "parallel" in data:
        try:
            v = int(data["parallel"])
        except (TypeError, ValueError):
            raise ValueError("requêtes simultanées : 1 à 4")
        if not 1 <= v <= 4:
            raise ValueError("requêtes simultanées : 1 à 4")
        out["parallel"] = v
    if "vision" in data:
        if data["vision"] not in VISION_MODES:
            raise ValueError("images : « off » ou « cpu »")
        out["vision"] = data["vision"]
    if "mtp" in data:
        out["mtp"] = bool(data["mtp"])
    if "think" in data:
        if data["think"] not in ("", "off"):
            raise ValueError("raisonnement : « off » ou « selon le modèle »")
        out["think"] = data["think"]
    if "webui" in data:
        out["webui"] = bool(data["webui"])
    for k, lo, hi, label in (("headroom", 1.0, 8.0, "marge de mémoire système : 1 à 8 Go"), ("ollama_cap", 1.0, 8.0, "plafond d'Ollama : 1 à 8 Go")):
        if k in data:
            try:
                v = float(str(data[k]).replace(",", "."))
            except (TypeError, ValueError):
                raise ValueError(label)
            if not lo <= v <= hi:
                raise ValueError(label)
            out[k] = _round(v, 0.5)
    if "install_cmd" in data:
        out["install_cmd"] = install_clean(data["install_cmd"])
    return out


def served_name(profile):
    return profile.get("name") or model_info(profile["model"])["name"]


# ------------------------------------------------------------------ plan mémoire
def plan(vram_mib, ram_mib, profile=None):
    """Répartition prévue de la mémoire vidéo et de la mémoire système pour ce profil.

    vram_mib : mémoire de la carte (la plus grande s'il y en a plusieurs) ; ram_mib : mémoire système totale (MemTotal).
    Mode : « gpu » (tous les experts sur la carte), « resident » (le reste tient en mémoire système), « budget » (les plus utilisés en
    mémoire système, les autres lus sur le disque), « disk » (presque tout sur le disque : lent), « none » (la carte est trop petite)."""
    p = profile_clean({}, profile)
    m = model_info(p["model"])
    vram, ram = max(0.0, float(vram_mib or 0) / 1024.0), max(0.0, float(ram_mib or 0) / 1024.0)
    kv = kv_gib(m, p["ctx"], p["parallel"])
    mtp = m["mtp_gib"] if p["mtp"] else 0.0
    fixed_vram = VRAM_RESERVE_GIB + VRAM_COMPUTE_GIB + m["dense_gib"] + mtp + kv
    room = vram - fixed_vram                      # place laissée au cache d'experts
    exp_vram = max(0.0, min(m["experts_gib"], room))
    rest = m["experts_gib"] - exp_vram
    webui = RAM_WEBUI_GIB if p["webui"] else 0.0
    vision = RAM_VISION_GIB if p["vision"] == "cpu" else 0.0
    others = RAM_SYSTEM_GIB + RAM_STRATA_HOST_GIB + webui + p["ollama_cap"] + vision
    ram_room = max(0.0, ram - others - p["headroom"])
    # Le moteur Qwen3.6 de Strata garde en mémoire système une copie de TOUS les experts dès qu'ils ne tiennent pas tous sur la carte (la carte
    # en garde les plus utilisés) ; il ignore resident-budget-gib (« not an option of this engine », mesuré sur RX 7800 XT 16 Go + 15 Go de RAM :
    # chargement bloqué jusqu'au délai de 10 minutes). Il n'y a donc pas de mode « une partie sur le disque » : la copie tient, ou ce n'est pas viable.
    budget = m["experts_gib"] if rest > 0 else 0.0
    ssd = 0.0
    notes = []
    if vram <= 0:
        mode = "none"
    elif room < 1.0:
        mode = "none"
    elif rest <= 0.01:
        mode = "gpu"
    elif ram_room >= budget:
        mode = "resident"
    else:
        mode = "short"
    tot = m["experts_gib"]
    share = lambda x: round(100.0 * x / tot) if tot else 0
    ssd_pct = share(ssd)
    if mode == "none":
        verdict, text = "bad", "La carte est trop petite pour ce modèle avec ces réglages : réduisez le contexte ou le nombre de requêtes simultanées."
    elif mode == "short":
        manque = budget - ram_room
        verdict, text = "bad", ("Non viable sur cette machine : Strata garde en mémoire système une copie de tous les experts (%s Gio) et il manque environ "
                                "%s Gio de mémoire système (système, Open WebUI, Ollama et marge déduits). Le moteur paginerait depuis le disque et ne "
                                "démarrerait pas dans le délai. Il faut plus de mémoire système, une carte qui contient tout le modèle, ou un autre moteur." % (
                                    fmt(budget), fmt(manque)))
    elif mode == "gpu":
        verdict, text = "ok", "Tout le modèle tient sur la carte."
    else:
        verdict, text = "ok", "Recommandé : les experts les plus utilisés restent sur la carte, une copie de tous les experts est gardée en mémoire système."
    slot_cost = kv if p["parallel"] > 1 else 0.0
    if mode in ("resident", "short") and p["parallel"] > 1 and slot_cost > SLOT_SHARE_MAX * max(room, 0.01):
        notes.append("Les %d conversations simultanées prennent %s Gio de la place des experts (plus de %d %%) : Strata le signale au démarrage ; "
                     "réduisez le contexte ou le nombre de requêtes." % (p["parallel"], fmt(kv), int(SLOT_SHARE_MAX * 100)))
        if verdict == "ok":
            verdict = "warn"
    if mode == "resident":
        notes.append("Les experts sont classés par fréquence d'usage : la carte garde les plus demandés et s'adapte à la conversation, "
                     "si bien que la part des calculs faite sur la carte dépasse nettement sa part des octets.")
    if p["vision"] == "cpu":
        notes.append("Images : lecteur sur processeur (quelques secondes par image, aucune mémoire vidéo, environ 1 Gio de mémoire système).")
    free_ram = ram - others - p["headroom"] - budget
    vram_parts = [("reserve", "Réserve du moteur", VRAM_RESERVE_GIB), ("compute", "Tampons de calcul", VRAM_COMPUTE_GIB),
                  ("dense", "Poids fixes (attention, routeurs)", m["dense_gib"]), ("mtp", "Couche de brouillon (MTP)", mtp),
                  ("kv", "Cache de contexte", kv), ("experts", "Cache d'experts", exp_vram)]
    ram_parts = [("system", "Système et services", RAM_SYSTEM_GIB), ("strata", "Serveur Strata", RAM_STRATA_HOST_GIB),
                 ("webui", "Open WebUI", webui), ("ollama", "Ollama (annexe, plafond)", p["ollama_cap"]), ("vision", "Lecteur d'images", vision),
                 ("experts", "Experts en mémoire système", budget), ("headroom", "Marge", p["headroom"])]
    return {
        "model": p["model"], "label": m["label"], "name": served_name(p), "mode": mode, "verdict": verdict, "verdict_text": text, "notes": notes,
        "vram": {"total": _round(vram, 0.01), "parts": [{"key": k, "label": lb, "gib": _round(v, 0.01)} for k, lb, v in vram_parts if v > 0],
                 "free": _round(max(0.0, vram - fixed_vram - exp_vram), 0.01)},
        "ram": {"total": _round(ram, 0.01), "parts": [{"key": k, "label": lb, "gib": _round(v, 0.01)} for k, lb, v in ram_parts if v > 0],
                "free": _round(max(0.0, free_ram), 0.01), "short": _round(max(0.0, -free_ram), 0.01)},
        "experts": {"total": tot, "vram": _round(exp_vram, 0.01), "ram": _round(budget, 0.01), "disk": _round(ssd, 0.01),
                    "vram_pct": share(exp_vram), "ram_pct": share(budget), "disk_pct": ssd_pct},
        "settings": {"ctx": p["ctx"], "parallel": p["parallel"], "vision": p["vision"], "mtp": p["mtp"],
                     "headroom": p["headroom"], "ollama_cap": p["ollama_cap"], "budget": None},
        "disk_gib": m["file_gib"],
    }


def fmt(x):
    return ("%.1f" % x).replace(".", ",")


# ------------------------------------------------------------------ lancement
def launch_args(profile, the_plan):
    """Arguments de « strata launch » qui appliquent le plan (liste de mots, chacun validé). Strata écoute sur 127.0.0.1 seulement :
    le routeur de l'appliance est la seule porte d'entrée (clés d'API, politique d'usage, journal)."""
    p = profile_clean({}, profile)
    m = model_info(p["model"])
    args = ["launch", "--family", m["family"], "--model", m["model"], "--context", str(p["ctx"]), "--parallel", str(p["parallel"]),
            "--vision", p["vision"], "--mtp", "on" if p["mtp"] else "off", "--access", "local", "--port", str(BACKEND_PORT), "--data-dir", DATA_DIR,
            "--no-tui", "--yes", "--restart",
            "--set", "STRATA_RESIDENT_HEADROOM_GIB=%g" % p["headroom"]]
    for a in args:
        if not TOKEN_RE.match(a):
            raise ValueError("argument de lancement invalide : %r" % a)
    return args


def env_text(profile, the_plan):
    """Contenu de /etc/ollamabuntu/strata.env, lu par le service (strata-serve.sh)."""
    return ("# Profil « Strata d'abord » : écrit par la console d'administration (Performance > Strata). Ne pas modifier à la main.\n"
            "# Plan : %s, mode %s, experts %s Gio sur la carte / %s Gio en mémoire système / %s Gio lus sur le disque\n"
            "STRATA_ARGS=\"%s\"\nSTRATA_DATA_DIR=%s\nSTRATA_PORT=%d\n") % (
        the_plan["label"], the_plan["mode"], fmt(the_plan["experts"]["vram"]), fmt(the_plan["experts"]["ram"]), fmt(the_plan["experts"]["disk"]),
        " ".join(launch_args(profile, the_plan)), DATA_DIR, BACKEND_PORT)


def ollama_env_text():
    """Ollama en annexe du profil : la carte est réservée à Strata. Un identifiant de carte invalide (-1) force le calcul sur le processeur
    (documentation d'Ollama) ; un seul modèle à la fois, une requête à la fois, déchargé vite."""
    return ("# Profil « Strata d'abord » (console > Performance > Strata) : Ollama sert les petits modèles sur le processeur.\n"
            "HIP_VISIBLE_DEVICES=-1\nROCR_VISIBLE_DEVICES=-1\nCUDA_VISIBLE_DEVICES=-1\nGGML_VK_VISIBLE_DEVICES=-1\n"
            "OLLAMA_MAX_LOADED_MODELS=1\nOLLAMA_NUM_PARALLEL=1\nOLLAMA_KEEP_ALIVE=5m\n")


def ollama_dropin_text(profile):
    p = profile_clean({}, profile)
    # Lu après le fichier principal : ces valeurs l'emportent. MemoryMax (et non MemoryHigh) : la limite ne ralentit pas le cache de pages
    # dont Strata a besoin pour lire les experts sur le disque (docs/AMD_HIP.md de Strata).
    return ("# Profil « Strata d'abord » (console > Performance > Strata)\n[Service]\nEnvironmentFile=-%s\nMemoryMax=%dM\n") % (OLLAMA_ENV, int(p["ollama_cap"] * 1024))


def engine_entry(profile, cur=None):
    """Entrée de la table des moteurs : le routeur envoie à Strata les demandes du modèle présenté aux applications."""
    p = profile_clean({}, profile)
    e = dict(cur or {})
    e.update({"id": ENGINE_ID, "source": "strata", "model": served_name(p), "port": ENGINE_PORT, "backend_port": BACKEND_PORT,
              "ctx": p["ctx"], "parallel": p["parallel"], "idle_min": 0, "start_timeout": 900, "unload_ollama": True, "boot": True, "think": p["think"]})
    return e


# ------------------------------------------------------------------ installation et tâches
def _normalize(cmd):
    """Les guillemets autour de l'adresse sont facultatifs dans ce qu'on colle : on les ajoute, puis on valide."""
    cmd = " ".join(str(cmd or "").split())
    return re.sub(r"(?<!')(" + _REPO + r"[^\s'|;&$`<>]+)(?!')", r"'\1'", cmd)


def install_clean(cmd):
    """Commande d'installation validée (ValueError sinon). Vide = non renseignée."""
    cmd = _normalize(cmd)
    if not cmd:
        return ""
    if not INSTALL_RE.match(cmd):
        raise ValueError("commande d'installation : seule une commande « curl » ou « wget » vers un fichier du dépôt Niko1221/Strata sur GitHub est acceptée "
                         "(suivie de « | sh », « | bash » ou de « -o fichier && sh fichier »)")
    return cmd


def bench_clean(url, model, n=3):
    url = str(url or "").strip().rstrip("/")
    mm = URL_RE.match(url)
    if not mm or not 1 <= int(mm.group(1)) <= 65535:
        raise ValueError("adresse de mesure : http://127.0.0.1:port (le moteur doit tourner sur ce serveur)")
    model = str(model or "").strip()
    if not MODEL_RE.match(model):
        raise ValueError("nom de modèle invalide")
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 3
    return url, model, min(max(n, 2), 6)


def args_clean(args):
    """Options de « strata launch » (--family, --model, --data-dir...) : lettres, chiffres et . _ = : / @ - seulement, aucun enchaînement possible."""
    args = " ".join(str(args or "").split())
    if not ARGS_RE.match(args) or any(a in ("--stop", "--status", "--plan", "--open") for a in args.split()):
        raise ValueError("options de lancement : lettres, chiffres et . _ = : / @ - seulement (sans --stop, --status, --plan ni --open, qui ont leur bouton)")
    return args


def _as_strata(body):
    """Script exécuté par le compte de service « strata » (jamais root) : runuser lui donne son dossier personnel et ses groupes (render, video)."""
    return ("id -u %s >/dev/null 2>&1 || { echo '>>> Le compte de service « %s » manque : relancez la mise à jour de l appliance.'; exit 1; }\n"
            "install -d -o %s -g %s -m 0750 %s %s\n"
            "cd %s\n"
            "exec runuser -u %s -- env HOME=%s XDG_DATA_HOME=%s/.local/share PATH=%s/.local/bin:/usr/local/bin:/usr/bin:/bin STRATA_DATA_DIR=%s bash -s <<'STRATA_TASK_EOF'\n"
            "%s\nSTRATA_TASK_EOF\n") % (USER, USER, USER, USER, HOME_DIR, DATA_DIR, HOME_DIR, USER, HOME_DIR, HOME_DIR, HOME_DIR, DATA_DIR, body.rstrip("\n"))


def script(kind, cmd="", url="", model="", n=3, args="", profile=None, the_plan=None):
    """Texte du script de la tâche (shell). Les valeurs sont validées ici."""
    if kind == "check":
        return 'exec bash %s check\n' % SCRIPT
    if kind == "bench":
        url, model, n = bench_clean(url, model, n)
        return "exec bash %s bench '%s' '%s' %d\n" % (SCRIPT, url, model, n)
    if kind == "install":
        cmd = install_clean(cmd)
        if not cmd:
            raise ValueError("renseignez d'abord la commande d'installation de Strata")
        if "STRATA_TASK_EOF" in cmd:
            raise ValueError("commande d'installation invalide")
        return _as_strata(
            "echo '>>> Installation de Strata par le compte de service « strata » (commande du dépôt Niko1221/Strata)'\n"
            "echo '$ %s'\n"
            "set -o pipefail\n"
            "%s || { echo '>>> Échec de l installation (voir ci-dessus).'; exit 1; }\n"
            "echo '>>> Installation terminée. Vérification de la machine :'\n"
            "bash %s check\n" % (cmd.replace("'", ""), cmd, SCRIPT))
    run = 'command -v strata >/dev/null || { echo ">>> Strata n\'est pas installé : lancez d\'abord l\'étape « Installer »."; exit 1; }\n'
    if kind == "prepare":
        if profile is None or the_plan is None:
            raise ValueError("profil manquant")
        a = " ".join(launch_args(profile, the_plan))
        return _as_strata(run +
                          'echo ">>> Préparation : Strata télécharge son moteur pour cette carte et le modèle (plusieurs dizaines de Go), le démarre une fois pour vérifier, puis l\'arrête."\n'
                          "strata launch --plan %s\n"
                          "strata %s || { echo '>>> Échec de la préparation (voir ci-dessus).'; exit 1; }\n"
                          "sleep 3; strata launch --status\n"
                          "strata launch --stop\n"
                          'echo ">>> Modèle prêt. Activez le profil « Strata d\'abord » pour que le service le serve en continu."\n' % (
                              a.replace("launch ", "", 1).replace(" --no-tui --yes --restart", ""), a))
    if kind == "plan":
        return _as_strata(run + "strata launch --plan %s\n" % args_clean(args))
    if kind == "launch":
        return _as_strata(run + 'echo ">>> Lancement de Strata (adresse interne http://127.0.0.1:%d)"\n'
                          "strata launch --no-tui --port %d --access local %s || { echo '>>> Échec du lancement (voir ci-dessus).'; exit 1; }\n"
                          "sleep 3; strata launch --status\n" % (BACKEND_PORT, BACKEND_PORT, args_clean(args)))
    if kind == "status":
        return _as_strata(run + "strata launch --status\n")
    if kind == "stop":
        return _as_strata(run + "strata launch --stop\n")
    raise ValueError("tâche inconnue")


def profile_json(profile):
    return json.dumps(profile_clean({}, profile), ensure_ascii=False, indent=1)
