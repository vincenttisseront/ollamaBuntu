#!/usr/bin/env python3
"""Client parti pendant une requête longue : la connexion vers le modèle est coupée (la génération s'arrête)."""
import os, socket, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "rootfs", "usr", "local", "lib", "ollamabuntu"))
import clientwatch
n = 0
def ok(c, m):
    global n; n += 1; print(("[%02d] OK   - " if c else "[%02d] ÉCHEC - ") % n + m, flush=True)
    if not c: sys.exit(1)
class Up:
    def __init__(self, sock): self.sock, self.closed = sock, False
    def close(self): self.closed = True
# client encore là : rien n'est coupé, et stop() arrête la surveillance
a, b = socket.socketpair(); u1, u2 = socket.socketpair(); up = Up(u1)
stop = clientwatch.watch(a, up, interval=0.1); time.sleep(0.5)
ok(not up.closed, "client présent : connexion vers le modèle intacte")
stop(); b.close(); time.sleep(0.4)
ok(not up.closed, "surveillance arrêtée (réponse reçue) : plus aucune action")
# client qui raccroche
a, b = socket.socketpair(); u1, u2 = socket.socketpair(); up = Up(u1)
clientwatch.watch(a, up, interval=0.1); time.sleep(0.3); b.close()
t = time.time()
while not up.closed and time.time() - t < 3: time.sleep(0.05)
ok(up.closed, "client parti : connexion vers le modèle coupée en %.1f s" % (time.time() - t))
ok(u2.recv(1) == b"", "llama-server voit la fermeture (il annule la génération)")
# octets en attente sans fermeture : pas de coupure
a, b = socket.socketpair(); u1, u2 = socket.socketpair(); up = Up(u1)
clientwatch.watch(a, up, interval=0.1); b.send(b"x"); time.sleep(0.6)
ok(not up.closed, "octets en attente, client toujours là : rien n'est coupé")
ok(clientwatch.alert_like(bytes.fromhex("1703030013") + b"x" * 19) and clientwatch.alert_like(bytes.fromhex("1503030002") + b"\x01\x00"), "alerte TLS de fermeture reconnue (TLS 1.2 et 1.3)")
ok(not clientwatch.alert_like(bytes.fromhex("1703030200") + b"x" * 512) and not clientwatch.alert_like(b"GET / HTTP/1.1\r\n") and not clientwatch.alert_like(b""), "une vraie requête ou du vide n'est pas pris pour une fermeture")
print("\n%d vérifications réussies" % n)
