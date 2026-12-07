"""Opt-in HTTP framing checks against a fixed loopback fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread
import unittest

from liutls import ChunkedEncodingError, Session


class FramingHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def do_GET(self):
        self.close_connection = True
        self.send_response(200)
        self.send_header('Connection', 'close')
        if self.path == '/short-length':
            self.send_header('Content-Length', '10')
            body = b'abc'
        else:
            self.send_header('Transfer-Encoding', 'chunked')
            body = b'3\r\nabc\r\n'
            if self.path == '/complete':
                body += b'0\r\n\r\n'
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('LIUTLS_LOOPBACK') == '1', 'set LIUTLS_LOOPBACK=1')
class FramingLoopbackTests(unittest.TestCase):
    def test_truncated_and_complete_framing(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), FramingHandler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with Session(trust_env=False) as client:
                    for path in ('/short-length', '/short-chunked'):
                        with self.subTest(path=path, mode='buffered'):
                            with self.assertRaises(ChunkedEncodingError):
                                client.get(base + path, timeout=2)
                        with self.subTest(path=path, mode='streaming'):
                            with client.get(base + path, timeout=2, stream=True) as response:
                                iterator = response.iter_content(None)
                                self.assertEqual(next(iterator), b'abc')
                                with self.assertRaises(ChunkedEncodingError):
                                    next(iterator)
                                self.assertIsNone(response.raw)
                    for stream in (False, True):
                        with client.get(base + '/complete', timeout=2, stream=stream) as response:
                            self.assertEqual(response.content, b'abc')
            finally:
                server.shutdown()
                worker.join(timeout=3)
