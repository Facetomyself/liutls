from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from liutls import cookiejar_from_dict
from liutls._session_policy import CookieSync, merge_proxy_settings, normalize_timeout, normalize_verify


class SessionPolicyTests(unittest.TestCase):
    @patch('liutls._session_policy.proxy_bypass', return_value=False)
    @patch('liutls._session_policy.getproxies', return_value={'http': 'env', 'https': 'env', 'no': '.example.test'})
    def test_proxy_precedence_and_bypass(self, environment, bypass):
        args = dict(session={'http': 'session'}, request={'https': 'request', 'http': None})
        self.assertEqual(merge_proxy_settings('https://example.test:443/', **args),
                         {'http': 'session', 'https': 'request', 'no': '.example.test'})
        bypass.assert_called_once_with('example.test')
        bypass.return_value = True
        self.assertEqual(merge_proxy_settings('https://example.test', proxy='shorthand', **args),
                         dict.fromkeys(('http', 'https', 'all'), 'shorthand'))
        environment.reset_mock()
        self.assertIsNone(merge_proxy_settings('https://example.test', trust_env=False))
        environment.assert_not_called()

    def test_timeout_and_ca_path(self):
        self.assertEqual(normalize_timeout((0.0001, None)), (1, None))
        self.assertEqual(normalize_timeout(1.25), (1250, 1250))
        for invalid in (True, 0, '1', (1,), float('nan'), float('inf'), (1, float('inf')), 1e308, 10**400):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                normalize_timeout(invalid)
        self.assertEqual(normalize_verify(Path('local.pem')), (True, 'local.pem'))
        self.assertEqual(normalize_verify(False), (False, None))

    def test_cookie_order_dirty_tracking_and_retry(self):
        sync = CookieSync()
        transport = Mock()
        sync.replace({'id': 'replacement'})
        transport.set_cookies.side_effect = RuntimeError('fixture failure')
        with self.assertRaises(RuntimeError):
            sync.flush(transport)
        self.assertTrue(sync.jar._dirty)
        transport.set_cookies.side_effect = None
        transport.reset_mock()
        sync.flush(transport)
        self.assertEqual([c[0] for c in transport.mock_calls], ['clear_cookies', 'set_cookies'])
        self.assertEqual(transport.set_cookies.call_args.args[0][0]['value'], 'replacement')
        transport.reset_mock()
        earlier = SimpleNamespace(cookies=cookiejar_from_dict({'id': 'earlier'}))
        reply = SimpleNamespace(history=[earlier], cookies=cookiejar_from_dict({'id': 'final'}))
        sync.accept_response(reply)
        self.assertEqual(sync.jar['id'], 'final')
        sync.flush(transport)
        self.assertEqual(transport.mock_calls, [])
