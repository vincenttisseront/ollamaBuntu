"""Strata (moteur d'inférence à cache d'experts) : phase 0, test de faisabilité lancé depuis la console.

Trois tâches, visibles dans les journaux de la console : vérification de la machine, installation (commande du dépôt de Strata),
mesure du débit. Rien n'est installé ni lancé sans clic d'un administrateur, et jamais au démarrage.
"""
import re

SCRIPT = "/usr/local/lib/ollamabuntu/strata-phase0.sh"
STATE_DIR = "/var/lib/ollamabuntu/strata"
HOME_DIR = STATE_DIR + "/home"      # Strata s'installe « par utilisateur » : on lui donne un dossier à lui, supprimable, hors du compte root
BIN = HOME_DIR + "/.local/bin/strata"
KINDS = {"check": "strata-check", "install": "strata-install", "bench": "strata-bench", "plan": "strata-plan", "launch": "strata-launch", "status": "strata-status", "stop": "strata-stop"}
TITLES = {"strata-check": "Strata : vérification de la machine", "strata-install": "Strata : installation", "strata-bench": "Strata : mesure du débit",
          "strata-plan": "Strata : plan de lancement (ce qui manque)", "strata-launch": "Strata : lancement", "strata-status": "Strata : état", "strata-stop": "Strata : arrêt"}
ARGS_RE = re.compile(r"^[A-Za-z0-9 ._=:/@-]{0,200}$")

# Une seule forme de commande d'installation est acceptée : télécharger l'installateur publié par le dépôt de Strata
# (et, éventuellement, le passer à sh ou bash). Aucun enchaînement, aucune redirection, aucune substitution.
INSTALL_RE = re.compile(
    r"^(?:curl|wget)(?: -[A-Za-z]+-?)*(?: -[oO] ?[\w./-]+)? 'https://(?:github\.com|raw\.githubusercontent\.com)/Niko1221/Strata/[A-Za-z0-9._~/%+-]{1,200}'"
    r"(?: \| (?:sudo )?(?:ba)?sh(?: -s --(?: [A-Za-z0-9=._-]{1,40}){0,4})?)?$")
URL_RE = re.compile(r"^http://(?:127\.0\.0\.1|localhost):(\d{2,5})$")
MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,99}$")


def _normalize(cmd):
    """Les guillemets autour de l'adresse sont facultatifs dans ce qu'on colle : on les ajoute, puis on valide."""
    cmd = " ".join(str(cmd or "").split())
    return re.sub(r"(?<!')(https://(?:github\.com|raw\.githubusercontent\.com)/Niko1221/Strata/[^\s'|;&$`<>]+)(?!')", r"'\1'", cmd)


def install_clean(cmd):
    """Commande d'installation validée (ValueError sinon). Vide = non renseignée."""
    cmd = _normalize(cmd)
    if not cmd:
        return ""
    if not INSTALL_RE.match(cmd):
        raise ValueError("commande d'installation : seule une commande « curl » ou « wget » vers un fichier du dépôt Niko1221/Strata sur GitHub est acceptée "
                         "(éventuellement suivie de « | sh » ou « | bash »)")
    return cmd


def bench_clean(url, model, n=3):
    url = str(url or "").strip().rstrip("/")
    m = URL_RE.match(url)
    if not m or not 1 <= int(m.group(1)) <= 65535:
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


def _env():
    return "export HOME=%s XDG_DATA_HOME=%s/.local/share PATH=%s/.local/bin:$PATH\nmkdir -p $HOME && cd $HOME\n" % (HOME_DIR, HOME_DIR, HOME_DIR)


def script(kind, cmd="", url="", model="", n=3, args=""):
    """Texte du script de la tâche (shell). Les valeurs sont déjà validées."""
    if kind == "check":
        return 'exec bash %s check\n' % SCRIPT
    if kind == "bench":
        url, model, n = bench_clean(url, model, n)
        return "exec bash %s bench '%s' '%s' %d\n" % (SCRIPT, url, model, n)
    if kind == "install":
        cmd = install_clean(cmd)
        if not cmd:
            raise ValueError("renseignez d'abord la commande d'installation de Strata")
        return ("mkdir -p %s && cd %s\n"
                "export HOME=%s XDG_DATA_HOME=%s/.local/share PATH=%s/.local/bin:$PATH\n"
                "echo '>>> Installation de Strata (commande du dépôt Niko1221/Strata)'\n"
                "echo '$ %s'\n"
                "set -o pipefail\n"
                "%s || { echo '>>> Échec de l installation (voir ci-dessus).'; exit 1; }\n"
                "echo '>>> Installation terminée. Vérification de la machine :'\n"
                "bash %s check\n") % (HOME_DIR, HOME_DIR, HOME_DIR, HOME_DIR, HOME_DIR, cmd.replace("'", ""), cmd, SCRIPT)
    run = _env() + 'command -v strata >/dev/null || { echo ">>> Strata n\'est pas installé : lancez d\'abord l\'étape 2."; exit 1; }\n'
    if kind == "plan":
        return run + "strata launch --plan %s\n" % args_clean(args)
    if kind == "launch":
        return (run + 'echo ">>> Lancement de Strata (le serveur reste actif ensuite, adresse http://127.0.0.1:8080)"\n'
                "strata launch --no-tui %s || { echo '>>> Échec du lancement (voir ci-dessus).'; exit 1; }\n"
                "sleep 3; strata launch --status\n") % args_clean(args)
    if kind == "status":
        return run + "strata launch --status\n"
    if kind == "stop":
        return run + "strata launch --stop\n"
    raise ValueError("tâche inconnue")
