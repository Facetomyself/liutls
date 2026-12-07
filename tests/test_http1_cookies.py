from types import SimpleNamespace
import unittest
from unittest.mock import patch

from liutls import Session


def reply(options, code=200, headers=()):
    return SimpleNamespace(status_code=code, reason='', url=options['url'],
                           http_version='HTTP/1.1', elapsed_ms=0, headers=list(headers), content=b'')


def sent(options):
    return {k.lower(): v for k, v in options['headers'] or ()}.get('cookie')


class Http1CookieTests(unittest.TestCase):
    @patch('liutls._http1.Http1Transport._request_once')
    def test_per_hop_domain_path_and_secure(self, send):
        outbound = []
        def dispatch(**options):
            outbound.append(sent(options))
            index = len(outbound)
            if index == 1:
                return reply(options, 302, [('Location', 'http://example.test/private/end'),
                    ('Set-Cookie', 'scope=v; Path=/private'),
                    ('Set-Cookie', 'safe=s; Secure'),
                    ('Set-Cookie', 'foreign=x; Domain=elsewhere.test')])
            if index == 2:
                return reply(options, 302, [('Location', 'http://sub.example.test/private/end')])
            return reply(options)
        send.side_effect = dispatch
        with Session(trust_env=False, cookies={'configured': 'yes'}) as client:
            response = client.get('http://example.test/start', cookies={'local': 'yes'})
            self.assertEqual(len(response.history), 2)
            self.assertEqual(client.cookies['scope'], 'v')
            self.assertNotIn('foreign', client.cookies)
            client.get('http://example.test/outside')
        self.assertEqual(set(outbound[0].split('; ')), {'configured=yes', 'local=yes'})
        self.assertEqual(set(outbound[1].split('; ')), {'configured=yes', 'local=yes', 'scope=v'})
        self.assertIsNone(outbound[2])
        self.assertEqual(outbound[3], 'configured=yes')

    @patch('liutls._http1.Http1Transport._request_once')
    def test_explicit_header_and_secure_scheme(self, send):
        send.side_effect = lambda **options: reply(options)
        with Session(trust_env=False) as client:
            client.cookies.set('secure', 'yes', domain='example.test', secure=True)
            client.get('http://example.test/')
            client.get('https://example.test/')
            client.get('https://example.test/', headers={'Cookie': 'manual=1'})
            client.get('https://example.test/', headers={'Cookie': None})
        self.assertEqual([sent(call.kwargs) for call in send.call_args_list],
                         [None, 'secure=yes', 'manual=1', None])

    @patch('liutls._http1.Http1Transport._request_once')
    def test_server_removal_reaches_session_and_next_hop(self, send):
        outbound = []

        def dispatch(**options):
            outbound.append(sent(options))
            if len(outbound) == 1:
                return reply(options, headers=[('Set-Cookie', 'sample=value; Path=/scope'),
                                               ('Set-Cookie', 'sample=root; Path=/')])
            if len(outbound) == 2:
                return reply(options, 302, [('Location', '/scope/next'),
                                            ('Set-Cookie', 'sample=gone; Max-Age=0; Path=/scope')])
            return reply(options)

        send.side_effect = dispatch
        with Session(trust_env=False) as client:
            client.get('http://example.test/scope/start')
            self.assertEqual(client.cookies.get('sample', path='/scope'), 'value')
            client.get('http://example.test/scope/remove')
            self.assertIsNone(client.cookies.get('sample', path='/scope'))
            self.assertEqual(client.cookies.get('sample', path='/'), 'root')
            self.assertFalse(client.cookies._dirty)
        self.assertEqual(outbound, [None, 'sample=value; sample=root', 'sample=root'])
