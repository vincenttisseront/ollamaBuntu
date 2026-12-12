"""Schéma des réglages : chaque réglage est décrit une seule fois (nom, type, défaut, explication, moteur concerné,
courant ou avancé). La console l'affiche avec un seul composant de formulaire, la recherche s'appuie sur « words » (mots français et anglais),
et un test de contrat vérifie que rien ne manque.

Phase 1 : réglages d'un moteur llama.cpp. Les autres écrans migrent ensuite vers ce même schéma.
"""
import llamacpp

D = llamacpp.DEFAULTS

# Au plus six réglages courants par page ; le reste est replié sous « Réglages avancés ».
MAX_COMMON = 6


def _f(key, kind, label, help_, **kw):
    f = {"key": key, "type": kind, "label": label, "help": help_, "default": D.get(key), "advanced": False, "engines": ["llamacpp"], "words": []}
    f.update(kw)
    return f


ENGINE_FIELDS = [
    # ----- courants
    _f("ctx", "int", "Contexte par requête (jetons)",
       "Longueur maximale d'une conversation. Plus haut : plus de mémoire vidéo et un démarrage plus lent.",
       min=512, max=1048576, recommended="8192 à 16384", group="Mémoire et vitesse", words=["contexte", "longueur", "tokens"]),
    _f("parallel", "int", "Requêtes parallèles",
       "Nombre de demandes traitées en même temps. Le contexte est partagé entre elles : 2 places à 16384 donnent 8192 chacune.",
       min=1, max=8, recommended="2", group="Mémoire et vitesse", words=["parallèle", "requêtes en même temps", "slots", "places"]),
    _f("n_cpu_moe", "int", "Couches dont les experts vont en mémoire système",
       "Pour un modèle à experts (MoE) trop gros pour la carte : plus de couches en mémoire système libère de la mémoire vidéo mais ralentit.",
       min=0, max=512, nullable=True, recommended="le plus bas qui tient dans la carte", group="Mémoire et vitesse",
       words=["moe", "experts", "mémoire système", "cpu", "vram"]),
    _f("kv", "enum", "Cache de contexte",
       "Précision de la mémoire des conversations. q8_0 occupe moitié moins que f16 pour une perte à peine visible ; q4_0 encore moins.",
       options=[["f16", "f16 (précis, gros)"], ["q8_0", "q8_0 (recommandé)"], ["q4_0", "q4_0 (compact)"]], recommended="q8_0",
       group="Mémoire et vitesse", words=["kv", "cache", "quantification"]),
    _f("think", "enum", "Réflexion du modèle (raisonnement avant la réponse)",
       "Les modèles « raisonneurs » écrivent des milliers de jetons de réflexion avant de répondre. « Jamais » donne des réponses directes, bien plus rapides.",
       options=[["", "Selon l'application"], ["off", "Jamais (réponses directes, bien plus rapides)"]], recommended="Jamais pour l'extraction et le classement",
       group="Comportement", words=["thinking", "raisonnement", "réflexion", "qwen"]),
    _f("boot", "bool", "Démarrer avec le serveur",
       "Le modèle est chargé dès le démarrage du serveur, sans attendre une première demande.",
       group="Comportement", words=["démarrage", "préchargement", "précharger", "boot"]),
    # ----- avancés
    _f("idle_min", "int", "Arrêt après inactivité (minutes, 0 = jamais)",
       "Le moteur s'arrête seul s'il ne sert plus, ce qui libère la carte pour Ollama.",
       min=0, max=1440, advanced=True, group="Comportement", words=["inactivité", "timeout", "arrêt"]),
    _f("start_timeout", "int", "Délai de démarrage (secondes)",
       "Temps accordé au chargement du modèle avant d'abandonner. À augmenter pour un gros modèle sur disque lent.",
       min=30, max=1800, advanced=True, group="Comportement", words=["délai", "chargement"]),
    _f("unload_ollama", "bool", "Décharger les modèles d'Ollama avant le démarrage",
       "Libère la carte avant de lancer le moteur. À désactiver seulement si les deux tiennent ensemble en mémoire vidéo.",
       advanced=True, group="Comportement", words=["ollama", "décharger", "vram"]),
    _f("flash", "bool", "Flash attention",
       "Calcul d'attention plus économe en mémoire. Nécessaire au cache de contexte quantifié (q8_0, q4_0).",
       advanced=True, group="Mémoire et vitesse", words=["flash", "attention"]),
    _f("threads", "int", "Fils de calcul (0 = automatique)",
       "Nombre de coeurs utilisés pour la partie calculée sur le processeur. 0 laisse llama-server choisir.",
       min=0, max=256, advanced=True, group="Mémoire et vitesse", words=["threads", "coeurs", "cpu"]),
    _f("mlock", "bool", "Verrouiller le modèle en mémoire",
       "Évite que le modèle soit déplacé sur le disque. Demande assez de mémoire libre.",
       advanced=True, group="Mémoire et vitesse", words=["mlock", "swap"]),
    _f("cache_reuse", "int", "Réutilisation du cache d'invites (jetons, 0 = désactivée)",
       "Quand une invite ne diffère d'une précédente que par un passage au milieu, llama-server réutilise ce qu'il a déjà calculé après ce passage.",
       min=0, max=8192, advanced=True, group="Accélération", words=["cache", "invite", "prompt"]),
    _f("cache_ram", "int", "Mémoire du cache d'invites (Mo, vide = réglage de llama-server)",
       "Mémoire système réservée aux invites déjà calculées : elle sert aux conversations laissées en attente. Plus elle est grande, plus il reste de conversations longues à reprendre sans les relire, mais elle s'ajoute à la mémoire déjà occupée par les experts du modèle.",
       min=0, max=262144, nullable=True, advanced=True, group="Accélération", words=["cache", "ram"]),
    _f("spec", "enum", "Décodage spéculatif",
       "Un petit modèle propose plusieurs jetons que le grand modèle vérifie d'un coup : la réponse est la même, souvent plus vite (surtout en code et en reformulation). Pour des agents de codage, qui relisent sans cesse les mêmes fichiers, le mode « motifs répétés » est souvent le plus rentable : il ne demande aucun second modèle.",
       options=[["", "Désactivé"], ["draft", "Avec un modèle brouillon"], ["ngram", "Par motifs répétés (sans second modèle)"]],
       advanced=True, group="Accélération", words=["spéculatif", "draft", "ngram", "mtp"]),
    _f("draft_model", "model", "Modèle brouillon (petit, de la même famille)",
       "Doit partager le vocabulaire du modèle principal et occupe de la mémoire vidéo en plus.",
       advanced=True, group="Accélération", show_if={"spec": ["draft"]}, words=["brouillon", "draft"]),
    _f("draft_max", "int", "Jetons proposés à chaque étape (1 à 64)",
       "Plus haut : plus de gain quand le brouillon a raison, plus de perte sinon.",
       min=1, max=64, advanced=True, group="Accélération", show_if={"spec": ["draft", "ngram"]}, words=["brouillon", "draft"]),
    _f("extra", "text", "Options supplémentaires de llama-server",
       "Ligne de commande ajoutée telle quelle. Réservé aux cas que les réglages ci-dessus ne couvrent pas.",
       advanced=True, group="Avancé", maxlength=300, placeholder="ex. --no-mmap", words=["options", "ligne de commande", "no-mmap"]),
]

SCHEMAS = {"engine": ENGINE_FIELDS}


def schema(scope):
    """Liste des réglages d'une page, dans l'ordre d'affichage (courants d'abord). ValueError si la page n'existe pas."""
    if scope not in SCHEMAS:
        raise ValueError("page de réglages inconnue")
    return [dict(f) for f in SCHEMAS[scope]]


def strings(scope=None):
    """Toutes les phrases françaises du schéma : libellés, explications, choix, valeurs recommandées (pour le catalogue anglais)."""
    out = set()
    for name, fields in SCHEMAS.items():
        if scope and name != scope:
            continue
        for f in fields:
            for k in ("label", "help", "recommended", "group", "placeholder"):
                if f.get(k):
                    out.add(f[k])
            for o in f.get("options", []):
                out.add(o[1])
    # un réglage technique sans espace ni accent (« 2 », « q8_0 ») s'écrit pareil dans les deux langues
    return sorted(x for x in out if not (x.isascii() and " " not in x))
