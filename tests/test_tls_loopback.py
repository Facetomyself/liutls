"""Opt-in HTTPS regression using a certificate generated for each run."""
import os
from pathlib import Path
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import BaseHTTPRequestHandler, HTTPServer
import unittest

from liutls import ConnectionError, Session, SSLError


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'ok')

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('LIUTLS_LOOPBACK') == '1', 'set LIUTLS_LOOPBACK=1')
class TlsLoopbackTests(unittest.TestCase):
    def test_mutual_tls_requires_client_identity(self):
        openssl = shutil.which('openssl')
        self.assertIsNotNone(openssl)
        with TemporaryDirectory(prefix='liutls-mtls-') as directory:
            root = Path(directory)
            server_cert, server_key = root / 'server.pem', root / 'server.key'
            client_cert, client_key = root / 'client.pem', root / 'client.key'
            for name, cert, key, extension in (
                ('server', server_cert, server_key, 'subjectAltName=IP:127.0.0.1'),
                ('client', client_cert, client_key, 'extendedKeyUsage=clientAuth'),
            ):
                subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                                '-days', '1', '-subj', f'/CN=liutls-{name}', '-addext', extension,
                                '-keyout', str(key), '-out', str(cert)],
                               capture_output=True, check=True, timeout=15)

            subjects = []
            redirected_subjects = []

            class RedirectTarget(Handler):
                def do_GET(self):
                    redirected_subjects.append(self.connection.getpeercert())
                    super().do_GET()

            class MutualTlsHandler(Handler):
                def do_GET(self):
                    subjects.append(self.connection.getpeercert()['subject'])
                    if self.path == '/redirect':
                        self.send_response(302)
                        self.send_header('Location', f'https://127.0.0.1:{target.server_port}/')
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                    else:
                        super().do_GET()

            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(server_cert, server_key)
            context.load_verify_locations(cafile=client_cert)
            context.verify_mode = ssl.CERT_REQUIRED
            target_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            target_context.load_cert_chain(server_cert, server_key)
            target_context.load_verify_locations(cafile=client_cert)
            target_context.verify_mode = ssl.CERT_OPTIONAL
            with HTTPServer(('127.0.0.1', 0), MutualTlsHandler) as server, HTTPServer(('127.0.0.1', 0), RedirectTarget) as target:
                server.socket = context.wrap_socket(server.socket, server_side=True)
                target.socket = target_context.wrap_socket(target.socket, server_side=True)
                workers = [Thread(target=item.serve_forever, daemon=True) for item in (server, target)]
                for worker in workers:
                    worker.start()
                try:
                    url = f'https://127.0.0.1:{server.server_port}/'
                    with Session(trust_env=False, verify=server_cert) as client:
                        # TLS 1.3 peer alerts can surface as a TCP reset on write.
                        with self.assertRaises(ConnectionError) as failure:
                            client.get(url, timeout=2)
                        self.assertIsInstance(failure.exception.__cause__,
                                              (ssl.SSLError, ConnectionResetError))
                        self.assertEqual(subjects, [])
                        self.assertEqual(client.get(url, cert=(client_cert, client_key), timeout=2).content, b'ok')
                        subject = ((('commonName', 'liutls-client'),),)
                        self.assertEqual(subjects, [subject])
                        result = client.get(url + 'redirect', cert=(client_cert, client_key), timeout=2)
                        self.assertEqual((result.status_code, result.content), (200, b'ok'))
                        self.assertEqual([hop.status_code for hop in result.history], [302])
                        self.assertEqual(result.url, f'https://127.0.0.1:{target.server_port}/')
                        self.assertEqual(subjects, [subject, subject])
                        self.assertEqual(redirected_subjects, [None])
                finally:
                    for item in (server, target):
                        item.shutdown()
                    for worker in workers:
                        worker.join(timeout=3)

    def test_trust_identity_and_negotiated_alpn(self):
        openssl = shutil.which('openssl')
        self.assertIsNotNone(openssl, 'OpenSSL CLI is required for the loopback suite')
        with TemporaryDirectory(prefix='liutls-loopback-') as directory:
            root = Path(directory)
            certificate, key = root / 'cert.pem', root / 'key.pem'
            subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                            '-days', '1', '-subj', '/CN=liutls-loopback',
                            '-addext', 'subjectAltName=IP:127.0.0.1',
                            '-keyout', str(key), '-out', str(certificate)],
                           capture_output=True, check=True, timeout=15)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate, key)
            context.set_alpn_protocols(['http/1.1'])
            with HTTPServer(('127.0.0.1', 0), Handler) as server:
                server.socket = context.wrap_socket(server.socket, server_side=True)
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    url = f'https://127.0.0.1:{server.server_port}/'
                    with Session(trust_env=False) as client:
                        with self.assertRaises(SSLError):
                            client.get(url, timeout=2)
                        response = client.get(url, timeout=2, verify=certificate)
                        self.assertEqual(response.content, b'ok')
                        self.assertEqual(response.tls_info.alpn, 'http/1.1')
                        self.assertIn(response.tls_info.version, {'TLSv1.2', 'TLSv1.3'})
                        self.assertTrue(response.tls_info.cipher)
                        self.assertIn('liutls-loopback', response.tls_info.peer_cert_subject)
                        with self.assertRaises(SSLError) as failure:
                            client.get(url.replace('127.0.0.1', 'localhost'), timeout=2, verify=certificate)
                        self.assertIsInstance(failure.exception.__cause__, ssl.SSLCertVerificationError)
                finally:
                    server.shutdown()
                    worker.join(timeout=3)
