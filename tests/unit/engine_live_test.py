#!/usr/bin/env python3
"""Vue en direct : le démon compte les jetons d'un flux sans conserver de texte."""
import importlib.util
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu")
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("le", os.path.join(ROOT, "llama-engine.py"))
le = importlib.util.module_from_spec(spec)
spec.loader.exec_module(le)
N = [0]


def ok(cond, label):
    N[0] += 1
    print("[%02d] %s - %s" % (N[0], "OK  " if cond else "FAIL", label))
    if not cond:
        sys.exit(1)


e = le.Engine("x")
rec = e.live_new(b"x" * 2048)
e.live_feed(rec, b'data: {"choices":[{"delta":{"role":"assistant","content":null}}]}')
ok(rec["tokens"] == 0, "fragment vide non compté")
e.live_feed(rec, b'data: {"choices":[{"delta":{"reasoning_content":"hm"}}]}')
ok(rec["phase"] == "thinking" and rec["thinking"] == 1, "réflexion comptée à part")
e.live_feed(rec, b'data: {"choices":[{"delta":{"content":"secret"}}]}')
ok(rec["phase"] == "writing" and rec["tokens"] == 2, "rédaction")
ok("secret" not in str(rec), "aucun texte conservé")
e.live_end(rec)
ok(not e.live and e.recent[0]["tokens"] == 2, "demande terminée conservée dans les récentes")
print("\n%d vérifications réussies" % N[0])
