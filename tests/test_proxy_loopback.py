"""Opt-in HTTP proxy round trip using two loopback listeners."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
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
