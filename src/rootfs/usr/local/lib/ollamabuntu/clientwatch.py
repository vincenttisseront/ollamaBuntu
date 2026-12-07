"""Surveille le client d'une requête longue : s'il raccroche (délai dépassé, appli fermée), la connexion vers le modèle est coupée.
Sans cela, une réponse non diffusée (stream: false) n'est écrite qu'à la fin : llama-server continue à générer des milliers de jetons pour
personne, et les autres clients attendent derrière (file saturée par des requêtes abandonnées)."""
import select
import socket
import ssl
import threading


def alert_like(data):
    """Octets TLS en attente qui ne sont qu'une alerte de fermeture (close_notify) : un seul petit enregistrement, jamais une vraie requête."""
    return len(data) >= 5 and data[0] in (0x15, 0x17) and data[1] == 3 and int.from_bytes(data[3:5], "big") <= 32 and len(data) == 5 + int.from_bytes(data[3:5], "big")


def watch(client, upstream, interval=1.0):
    """client : socket de la requête (en clair ou TLS) ; upstream : http.client.HTTPConnection vers le modèle. Retourne une fonction stop()."""
    done = threading.Event()

    def gone():
        try:
            if isinstance(client, ssl.SSLSocket):   # on regarde l'octet brut sans toucher à l'état TLS (le fil de la requête écrira la réponse)
                data = socket.socket.recv(client, 64, socket.MSG_PEEK)
                return data == b"" or alert_like(data)
            return client.recv(1, socket.MSG_PEEK) == b""
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
            return False
        except OSError:
            return True

    def run():
        while not done.is_set():
            try:
                r, _, _ = select.select([client], [], [], interval)
            except (OSError, ValueError):
                return
            if done.is_set():
                return
            if r:
                if gone():
                    try:
                        if upstream.sock is not None:
                            upstream.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    try:
                        upstream.close()
                    except OSError:
                        pass
                    return
                done.wait(interval)   # des octets en attente (pas une fermeture) : ne pas tourner à vide

    threading.Thread(target=run, daemon=True, name="clientwatch").start()
    return done.set
