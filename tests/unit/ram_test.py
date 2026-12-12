#!/usr/bin/env python3
"""Mémoire système des moteurs : relevé dans /proc (sans lancer de commande) et contrôle « mémoire vive » de la console."""
import os, sys, tempfile
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu", "admin"))
import llamacpp as L, perf
n = 0
def ok(c, m):
    global n; n += 1; print(("[%02d] OK   - " if c else "[%02d] ÉCHEC - ") % n + m, flush=True)
    if not c: sys.exit(1)
root = tempfile.mkdtemp()
def proc(pid, argv, rss_kb):
    d = os.path.join(root, str(pid)); os.makedirs(d)
    open(os.path.join(d, "cmdline"), "wb").write(b"\0".join(a.encode() for a in argv) + b"\0")
    open(os.path.join(d, "status"), "w").write("Name:\tx\nVmPeak:\t1 kB\nVmRSS:\t%d kB\nThreads:\t4\n" % rss_kb)
proc(101, ["/opt/llama/llama-server", "-m", "a.gguf"], 2_000_000)
proc(102, ["/usr/bin/llama-server", "-m", "b.gguf"], 1_000_000)
proc(103, ["/usr/bin/python3", "x.py"], 500_000)
os.makedirs(os.path.join(root, "self")); os.makedirs(os.path.join(root, "104")); open(os.path.join(root, "104", "cmdline"), "wb").write(b"llama-server\0")   # sans status : ignoré
ok(L.rss_of(101, root) == 2_000_000 * 1024 and L.rss_of(999, root) is None and L.rss_of("pas un pid", root) is None and L.rss_of(None, root) is None and L.rss_of(object(), root) is None, "mémoire résidente d'un processus (octets) ; processus absent ou pid invalide : None")
r = L.rss_by_name(("llama-server",), root)
ok(r == {"llama-server": {"count": 2, "bytes": 3_000_000 * 1024}}, "relevé par programme : deux llama-server additionnés, les autres programmes et les dossiers sans status ignorés")
ok(L.rss_by_name(("llama-server",), os.path.join(root, "absent")) == {}, "dossier /proc illisible : relevé vide, pas d'erreur")
base = {"swappiness": 10, "governors": [], "mem_total": 64 << 30, "swap_total": 0, "zram": False}
ids = lambda **kw: {c["id"]: c for c in perf.sys_checks(dict(base, **kw))}
ok("ram_low" not in ids(), "sans relevé de mémoire libre : aucun contrôle ajouté (comportement d'avant)")
c = ids(mem_avail=4 << 30, engines_rss={"llama-server": {"count": 1, "bytes": 41 << 30}})["ram_low"]
ok(c["state"] == "warn" and "4.0 Go libres sur 64" in c["text"] and "41.0 Go résidents" in c["text"] and "cache_ram" in c["text"], "moins de 8 % de mémoire libre : alerte avec ce que prennent les moteurs et les moyens d'en libérer")
c = ids(mem_avail=20 << 30, engines_rss={"llama-server": {"count": 1, "bytes": 30 << 30}})["ram_low"]
ok(c["state"] == "ok" and "20.0 Go libres" in c["text"] and "30.0 Go résidents" in c["text"], "assez de mémoire avec des moteurs : ligne d'information")
ok("ram_low" not in ids(mem_avail=20 << 30, engines_rss={}), "assez de mémoire et aucun moteur : rien à dire")
ok(ids(mem_avail=1 << 30)["ram_low"]["state"] == "warn" and "résidents" not in ids(mem_avail=1 << 30)["ram_low"]["text"], "alerte aussi sans moteur llama.cpp (Ollama seul), sans phrase sur les moteurs")
print("\nTOUT EST OK (%d vérifications)" % n)
