#!/usr/bin/env python3
"""OllamaBuntu - garde-fou des agents : échantillonnage par défaut par modèle et détection des boucles d'appels d'outils.

Constat sur le terrain (agents de codage branchés sur un modèle local) : de temps en temps le modèle relance en rond les mêmes lectures ou recherches
(des centaines d'étapes sur une seule tâche). Deux protections, toutes deux désactivées par défaut et réglées depuis la console :
  - échantillonnage : température, top_p, top_k, presence_penalty appliqués seulement quand la requête ne les précise pas (le client garde la main) ;
  - boucle : si le DERNIER appel d'outil du modèle a déjà été fait N fois avec les mêmes arguments dans la fenêtre récente, une note est ajoutée au
    dernier résultat d'outil (jamais un message « system » au milieu de la conversation : certains modèles refusent ou ignorent ce rôle ailleurs qu'au début).
Fonctions pures : ni réseau ni disque. Bibliothèque standard uniquement."""
import fnmatch
import json
import re

PATHS = ("/api/chat", "/api/generate", "/v1/chat/completions", "/v1/completions")
NATIVE_PATHS = ("/api/chat", "/api/generate")          # réglages dans « options »
SAMPLING = {"temperature": (float, 0.0, 2.0), "top_p": (float, 0.0, 1.0), "top_k": (int, 0, 200), "presence_penalty": (float, -2.0, 2.0)}
PATTERN_RE = re.compile(r"^[A-Za-z0-9._:/@+*?-]{1,200}$")
MAX_RULES = 20
NOTE_MAX = 500
DEFAULT_NOTE = ("[OllamaBuntu] You have already made this exact tool call {n} times in this conversation (tool: {tool}). Repeating it will not give a "
                "different result. Use the results you already have, try a different approach, or answer the user.")
DEFAULTS = {"loop": {"enabled": False, "repeat": 3, "window": 40, "note": DEFAULT_NOTE}, "sampling": {"enabled": False, "rules": []}}
# Valeurs de départ proposées dans la console (jamais appliquées sans action de l'administrateur) : celles que les auteurs des modèles Qwen
# recommandent pour le mode réflexion, avec une légère pénalité de présence contre les répétitions.
PROFILES = {"agent": {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "presence_penalty": 0.5}}


def clean_config(d):
    """Réglages validés (ValueError avec un message lisible)."""
    d = d if isinstance(d, dict) else {}
    out = json.loads(json.dumps(DEFAULTS))
    lp = d.get("loop")
    if isinstance(lp, dict):
        if "enabled" in lp:
            out["loop"]["enabled"] = lp["enabled"] is True
        for k, lo, hi, label in (("repeat", 2, 50, "nombre de répétitions : 2 à 50"), ("window", 4, 400, "fenêtre d'appels examinés : 4 à 400")):
            if k in lp:
                try:
                    v = int(lp[k])
                except (TypeError, ValueError):
                    raise ValueError("valeur invalide : " + label)
                if not lo <= v <= hi:
                    raise ValueError("hors limites : " + label)
                out["loop"][k] = v
        if out["loop"]["repeat"] > out["loop"]["window"]:
            raise ValueError("le nombre de répétitions ne peut pas dépasser la fenêtre d'appels examinés")
        if "note" in lp:
            note = str(lp["note"] or "").strip()
            if len(note) > NOTE_MAX:
                raise ValueError("note trop longue (%d caractères au plus)" % NOTE_MAX)
            out["loop"]["note"] = note or DEFAULT_NOTE
    sp = d.get("sampling")
    if isinstance(sp, dict):
        if "enabled" in sp:
            out["sampling"]["enabled"] = sp["enabled"] is True
        rules = sp.get("rules")
        if rules is not None:
            if not isinstance(rules, list):
                raise ValueError("règles d'échantillonnage invalides")
            if len(rules) > MAX_RULES:
                raise ValueError("%d règles au plus" % MAX_RULES)
            clean, seen = [], set()
            for r in rules:
                if not isinstance(r, dict):
                    raise ValueError("règle d'échantillonnage invalide")
                pat = str(r.get("model") or "").strip().lower()
                if not PATTERN_RE.match(pat):
                    raise ValueError("modèle invalide dans une règle (lettres, chiffres, « . _ : / @ + - » et jokers * ?) : « %s »" % pat[:40])
                if pat in seen:
                    raise ValueError("deux règles pour « %s »" % pat)
                seen.add(pat)
                item = {"model": pat}
                for k, (typ, lo, hi) in SAMPLING.items():
                    v = r.get(k)
                    if v is None or v == "":
                        continue
                    try:
                        v = typ(float(v)) if typ is int else float(v)
                    except (TypeError, ValueError):
                        raise ValueError("valeur invalide pour %s (règle « %s »)" % (k, pat))
                    if not lo <= v <= hi:
                        raise ValueError("%s hors limites (%s à %s) dans la règle « %s »" % (k, lo, hi, pat))
                    item[k] = v
                if len(item) == 1:
                    raise ValueError("la règle « %s » ne règle rien" % pat)
                clean.append(item)
            out["sampling"]["rules"] = clean
    return out


# ------------------------------------------------------------------ boucles d'appels d'outils
def _canon_args(a):
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            return a.strip()
    try:
        return json.dumps(a, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return str(a)


def signatures(messages):
    """Appels d'outils faits par le modèle, dans l'ordre : [(nom, signature)]. Formats OpenAI (arguments en texte JSON) et Ollama (arguments en objet)."""
    out = []
    for m in messages or []:
        if not isinstance(m, dict) or m.get("role") != "assistant":
            continue
        for c in m.get("tool_calls") or []:
            f = c.get("function") if isinstance(c, dict) and isinstance(c.get("function"), dict) else None
            if f and f.get("name"):
                out.append((str(f["name"]), str(f["name"]) + "\x00" + _canon_args(f.get("arguments"))))
    return out


def repeated(messages, repeat, window):
    """(outil, nombre) si le dernier appel d'outil du modèle a déjà été fait au moins `repeat` fois (lui compris) dans les `window` derniers appels."""
    sigs = signatures(messages)[-window:]
    if len(sigs) < repeat:
        return None
    name, last = sigs[-1]
    n = sum(1 for _, s in sigs if s == last)
    return (name, n) if n >= repeat else None


def _append_note(msg, note):
    c = msg.get("content")
    if isinstance(c, str):
        msg["content"] = c + "\n\n" + note
    elif isinstance(c, list):
        msg["content"] = list(c) + [{"type": "text", "text": note}]
    elif c is None:
        msg["content"] = note
    else:
        return False
    return True


def loop_guard(d, conf):
    """Ajoute la note au dernier résultat d'outil si le modèle tourne en rond. Retourne {"tool", "count"} ou None. Modifie `d` en place."""
    msgs = d.get("messages")
    if not isinstance(msgs, list) or not msgs or not isinstance(msgs[-1], dict) or msgs[-1].get("role") != "tool":
        return None
    hit = repeated(msgs, conf["repeat"], conf["window"])
    if not hit:
        return None
    msgs[-1] = dict(msgs[-1])
    note = (conf.get("note") or DEFAULT_NOTE).replace("{n}", str(hit[1])).replace("{tool}", hit[0][:60])
    if not _append_note(msgs[-1], note):
        return None
    return {"tool": hit[0][:60], "count": hit[1]}


# ------------------------------------------------------------------ échantillonnage par défaut
def rule_for(model, rules):
    m = str(model or "").strip().lower()
    for r in rules or []:
        if fnmatch.fnmatchcase(m, r["model"]):
            return r
    return None


def apply_sampling(path, d, rules):
    """Complète les réglages d'échantillonnage absents de la requête. Retourne la liste des réglages ajoutés. Modifie `d` en place."""
    r = rule_for(d.get("model"), rules)
    if not r:
        return []
    native = path in NATIVE_PATHS
    if native:
        opts = d.get("options")
        if opts is None:
            opts = d["options"] = {}
        if not isinstance(opts, dict):
            return []
        target = opts
    else:
        target = d
    added = []
    for k in SAMPLING:
        if k in r and target.get(k) is None:
            target[k] = r[k]
            added.append(k)
    return added


def process(path, body, conf):
    """Applique le garde-fou à un corps de requête (octets). Retourne (corps, infos) ; sans changement : le même objet corps et {}."""
    if path not in PATHS or not body:
        return body, {}
    lp, sp = conf.get("loop") or {}, conf.get("sampling") or {}
    if not (lp.get("enabled") or (sp.get("enabled") and sp.get("rules"))):
        return body, {}
    try:
        d = json.loads(body)
    except ValueError:
        return body, {}
    if not isinstance(d, dict):
        return body, {}
    info = {}
    if sp.get("enabled") and sp.get("rules"):
        added = apply_sampling(path, d, sp["rules"])
        if added:
            info["sampling"] = added
    if lp.get("enabled"):
        hit = loop_guard(d, lp)
        if hit:
            info["loop"] = hit
    if not info:
        return body, {}
    return json.dumps(d, ensure_ascii=False).encode(), info
