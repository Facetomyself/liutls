"""Opt-in HTTP proxy round trip using two loopback listeners."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import select
import shutil
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import urlsplit

from liutls import Session


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        self.send_response(status)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(os.environ.get('LIUTLS_LOOPBACK') == '1', 'set LIUTLS_LOOPBACK=1')
class ProxyLoopbackTests(unittest.TestCase):
    def test_forward_proxy_uses_absolute_form_and_reaches_origin(self):
        received = []
        forwarded = []

        class Origin(QuietHandler):
            def do_GET(self):
                received.append((self.path, self.headers.get('X-Loopback-Relay')))
                self.reply(200, b'origin response')

        class Proxy(QuietHandler):
            def do_GET(self):
                forwarded.append((self.path, self.headers.get('Host')))
                target = urlsplit(self.path)
                if (target.scheme, target.netloc) != ('http', authority):
                    self.reply(400, b'unexpected destination')
                    return
                peer = HTTPConnection('127.0.0.1', origin.server_port, timeout=2)
                try:
                    peer.request('GET', target.path + '?' + target.query,
                                 headers={'X-Loopback-Relay': 'fixture'})
                    upstream = peer.getresponse()
                    self.reply(upstream.status, upstream.read())
                finally:
                    peer.close()

        with HTTPServer(('127.0.0.1', 0), Origin) as origin, HTTPServer(('127.0.0.1', 0), Proxy) as proxy:
            authority = f'127.0.0.1:{origin.server_port}'
            workers = [Thread(target=server.serve_forever, daemon=True) for server in (origin, proxy)]
            for worker in workers:
                worker.start()
            try:
                target = f'http://{authority}/example?q=one'
                with Session(proxy=f'http://127.0.0.1:{proxy.server_port}', trust_env=False) as client:
                    response = client.get(target + '#local-fragment', timeout=2)
                self.assertEqual((response.status_code, response.content), (200, b'origin response'))
                self.assertEqual(forwarded, [(target, authority)])
                self.assertEqual(received, [('/example?q=one', 'fixture')])
            finally:
                for server in (origin, proxy):
                    server.shutdown()
                for worker in workers:
                    worker.join(timeout=3)

    def test_connect_preserves_origin_tls_and_fails_closed(self):
        from liutls import ConnectionError, SSLError

        with TemporaryDirectory() as tmp:
            cert, key = Path(tmp) / 'cert.pem', Path(tmp) / 'key.pem'
            openssl = shutil.which('openssl')
            self.assertIsNotNone(openssl)
            subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                            '-days', '1', '-subj', '/CN=connect-fixture',
                            '-addext', 'subjectAltName=IP:127.0.0.1',
                            '-keyout', str(key), '-out', str(cert)],
                           capture_output=True, check=True, timeout=15)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            context.set_alpn_protocols(['http/1.1'])
            seen, tunnels = [], []

            class Origin(QuietHandler):
                def do_GET(self):
                    seen.append((self.path, self.headers.get('Proxy-Authorization')))
                    self.reply(200, b'tunnel fixture')

            class Proxy(QuietHandler):
                def do_CONNECT(self):
                    tunnels.append((self.path, self.headers.get('Proxy-Authorization')))
                    if self.path != authority or len(tunnels) == 3:
                        self.send_error(403)
                        return
                    with socket.create_connection(('127.0.0.1', origin.server_port), timeout=2) as upstream:
                        self.send_response_only(200)
                        self.end_headers()
                        peers = {self.connection: upstream, upstream: self.connection}
                        while True:
                            ready, _, _ = select.select(list(peers), [], [], 2)
                            if not ready:
                                return
                            for source in ready:
                                try:
                                    data = source.recv(65536)
                                    if not data:
                                        return
                                    peers[source].sendall(data)
                                except (ConnectionResetError, BrokenPipeError):
                                    # A failed TLS handshake can close either side of the fixture tunnel.
                                    return

            with HTTPServer(('127.0.0.1', 0), Origin) as origin, HTTPServer(('127.0.0.1', 0), Proxy) as proxy:
                origin.socket = context.wrap_socket(origin.socket, server_side=True)
                authority = f'127.0.0.1:{origin.server_port}'
                workers = [Thread(target=s.serve_forever, daemon=True) for s in (origin, proxy)]
                for worker in workers:
                    worker.start()
                try:
                    url = f'https://{authority}/origin?q=1'
                    with Session(proxy=f'http://127.0.0.1:{proxy.server_port}', trust_env=False) as client:
                        response = client.get(url, verify=cert, timeout=3,
                                              headers={'Proxy-Authorization': 'fixture'})
                        self.assertEqual(response.content, b'tunnel fixture')
                        self.assertEqual(response.tls_info.alpn, 'http/1.1')
                        with self.assertRaises(SSLError):
                            client.get(url, timeout=3)
                        with self.assertRaises(ConnectionError):
                            client.get(url, verify=cert, timeout=3)
                    self.assertEqual(tunnels, [(authority, 'fixture'), (authority, None), (authority, None)])
                    self.assertEqual(seen, [('/origin?q=1', None)])
                finally:
                    for server in (origin, proxy):
                        server.shutdown()
                    for worker in workers:
                        worker.join(timeout=3)
