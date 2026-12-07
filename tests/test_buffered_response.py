import asyncio
from dataclasses import FrozenInstanceError
from datetime import timedelta
from types import SimpleNamespace
import unittest

from liutls import HTTPError, JSONDecodeError, Request, Response, TlsInfo


def core(**overrides):
    defaults = dict(status_code=200, reason='', url='https://example.test/root/old',
                    http_version='HTTP/2', headers=[], content=b'', elapsed_ms=2.5)
    return SimpleNamespace(**(defaults | overrides))


class BufferedResponseTests(unittest.TestCase):
    def test_metadata_duplicate_headers_redirect_and_history(self):
        history = core(status_code=301, headers=[('Location', 'earlier')])
        prepared = Request('post', 'https://example.test/root/old').prepare()
        response = Response.from_core(core(status_code=308, headers=[('Location', '../new'), ('X-V', 'a'), ('x-v', 'b')], history=[history], tls_info=SimpleNamespace(alpn='h2', resumed=1)), prepared)
        self.assertEqual(response.elapsed, timedelta(milliseconds=2.5))
        self.assertTrue(response.is_permanent_redirect)
        self.assertTrue(response)
        self.assertEqual(response.headers['X-V'], 'a, b')
        self.assertEqual(response.raw_headers[1:], [('X-V', 'a'), ('x-v', 'b')])
        self.assertEqual((response.next.method, response.next.url), ('POST', 'https://example.test/new'))
        self.assertEqual(response.history[0].status_code, 301)
        self.assertEqual(response.tls_info, TlsInfo(alpn='h2', resumed=True))
        with self.assertRaises(FrozenInstanceError):
            response.tls_info.resumed = False

    def test_body_encoding_and_json_variants(self):
        for encoding in ('utf-8-sig', 'utf-16-be', 'utf-16-le', 'utf-32', 'utf-32-be'):
            with self.subTest(encoding=encoding):
                self.assertEqual(Response.from_core(core(content='{"x":"é"}'.encode(encoding))).json(), {'x': 'é'})
        response = Response.from_core(core(content=b'caf\xe9', headers=[('Content-Type', 'text/plain')]))
        self.assertEqual(response.encoding, 'ISO-8859-1')
        self.assertEqual(response.text, 'café')
        self.assertEqual(asyncio.run(response.aread()), b'caf\xe9')

    def test_error_context_and_links(self):
        request = Request('GET', 'https://example.test').prepare()
        response = Response.from_core(core(status_code=404, content=b'bad JSON', headers=[('Link', '<https://example.test/next>; rel="next"')]), request)
        self.assertEqual(response.links['next']['url'], 'https://example.test/next')
        self.assertFalse(response)
        with self.assertRaises(HTTPError) as error:
            response.raise_for_status()
        self.assertIs(error.exception.request, request)
        with self.assertRaises(JSONDecodeError) as error:
            response.json()
        self.assertIs(error.exception.response, response)

    def test_close_callback_runs_once(self):
        calls = []
        with Response.from_core(core(), close_callback=lambda: calls.append('closed')) as response:
            self.assertEqual(response.content, b'')
        response.close()
        self.assertEqual(calls, ['closed'])
