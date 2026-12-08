#!/usr/bin/env python3
"""Contrat du schéma des réglages : chaque réglage est décrit, valide côté serveur, traduit, et la page reste lisible."""
import json, os, sys
sys.dont_write_bytecode = True
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
LIB = os.path.join(ROOT, "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, LIB)
import llamacpp, settings_schema as S
n = 0
def ok(c, m):
    global n; n += 1; print(("[%02d] OK   - " if c else "[%02d] ÉCHEC - ") % n + m, flush=True)
    if not c: sys.exit(1)
F = S.schema("engine")
keys = [f["key"] for f in F]
ok(len(keys) == len(set(keys)), "une seule description par réglage (%d réglages)" % len(keys))
ok(all(f.get("label") and f.get("help") for f in F), "chaque réglage a un libellé et une phrase d'explication")
ok(all(f["key"] in llamacpp.DEFAULTS for f in F), "chaque réglage existe dans la configuration du moteur")
ok(all(f["default"] == llamacpp.DEFAULTS[f["key"]] for f in F), "le défaut affiché est celui du serveur (une seule source)")
ok(all(f["type"] in ("int", "bool", "enum", "text", "model") for f in F), "types connus")
ok(all(f["type"] != "enum" or f.get("options") for f in F), "chaque liste a ses choix")
ok(all(f["type"] != "int" or ("min" in f and "max" in f) for f in F), "chaque nombre a ses bornes")
ok(all(f["words"] for f in F), "chaque réglage a des mots de recherche")
common = [f for f in F if not f["advanced"]]
ok(1 <= len(common) <= S.MAX_COMMON, "au plus %d réglages courants (%d)" % (S.MAX_COMMON, len(common)))
# le serveur accepte les bornes déclarées et refuse ce qui est au-delà
base = {"id": "t", "model": "m"}
for f in F:
    if f["type"] != "int": continue
    for v in (f["min"], f["max"]):
        out = llamacpp.config_clean(dict(base, **{f["key"]: v}))
        ok(out[f["key"]] == v, "%s : borne %s acceptée" % (f["key"], v))
    try: llamacpp.config_clean(dict(base, **{f["key"]: f["max"] + 1})); bad = False
    except ValueError: bad = True
    ok(bad, "%s : au-delà de %s refusé" % (f["key"], f["max"]))
for f in F:
    if f["type"] == "enum":
        for v, _ in f["options"]:
            extra = {"draft_model": "petit"} if f["key"] == "spec" else {}   # « brouillon » exige un modèle brouillon
            ok(llamacpp.config_clean(dict(base, **extra, **{f["key"]: v}))[f["key"]] == v, "%s : choix %r accepté" % (f["key"], v))
# chaque phrase du schéma a sa traduction anglaise
en = json.load(open(os.path.join(LIB, "admin", "web", "i18n", "en.json"), encoding="utf-8"))["exact"]
norm = lambda s: " ".join(s.split())
missing = [s for s in S.strings("engine") if norm(s) not in en and norm(s) + " " not in en]
ok(not missing, "phrases traduites en anglais (manque : %s)" % ", ".join(missing[:5]))
try: S.schema("inconnue"); bad = False
except ValueError: bad = True
ok(bad, "page inconnue refusée")
print("OK")
