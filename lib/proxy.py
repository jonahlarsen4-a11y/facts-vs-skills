"""Loopback CONNECT proxy for one Claude session. Never log headers or payloads."""
import contextlib
import json
import select
import socket
import socketserver
import threading

HOSTS = frozenset({"api.anthropic.com"})


class Tunnel(socketserver.StreamRequestHandler):
    timeout = 15
    rbufsize = 0

    def handle(self):
        try:
            fields = self.rfile.readline(4096).decode("ascii", "replace").split()
            method, target, version = fields if len(fields) == 3 else ("?", "", "")
            host, _, port = target.lower().partition(":")
            allowed = (method == "CONNECT" and host in HOSTS and port == "443"
                       and version in ("HTTP/1.0", "HTTP/1.1"))
            with self.server.lock, self.server.log.open("a") as out:
                print(json.dumps(dict(allowed=allowed, method=method,
                                      target=target.split("?")[0][:256])), file=out)
            if not allowed:
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
                return
            for _ in range(100):
                if self.rfile.readline(8192) == b"\r\n":
                    break
            else:
                return
            with socket.create_connection((host, 443), timeout=15) as upstream:
                self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                peers = {self.connection: upstream, upstream: self.connection}
                while not self.server.stopped.is_set():
                    for source in select.select(list(peers), [], [], 0.5)[0]:
                        data = source.recv(65536)
                        if not data:
                            return
                        peers[source].sendall(data)
        except OSError:
            return


@contextlib.contextmanager
def proxy(log):
    log.touch()
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Tunnel) as server:
        server.daemon_threads = True
        server.log, server.lock, server.stopped = log, threading.Lock(), threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.stopped.set()
            server.shutdown()
            thread.join()
