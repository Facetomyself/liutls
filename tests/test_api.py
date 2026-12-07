from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import liutls
from liutls import Response, api


class ApiTests(unittest.TestCase):
    @patch('liutls.api.Session')
    def test_buffered_ownership_and_option_routing(self, factory):
        session = factory.return_value
        session.__enter__.return_value = session
        session.request.return_value = Response()
        self.assertIs(liutls.head('https://example.test', trust_env=False, verify=True, max_redirects=4), session.request.return_value)
        factory.assert_called_once_with(trust_env=False, verify=True, max_redirects=4)
        session.request.assert_called_once_with(method='HEAD', url='https://example.test', allow_redirects=False, verify=True)
        session.__exit__.assert_called_once_with(None, None, None)

    @patch('liutls.api.Session')
    def test_streaming_close_preserves_prior_callback(self, factory):
        session = factory.return_value
        closed = Mock()
        response = Response.from_core(SimpleNamespace(status_code=200, reason='', url='https://example.test',
                                      http_version='HTTP/1.1', elapsed_ms=0, headers=[]), close_callback=closed)
        session.request.return_value = response
        self.assertIs(liutls.get('https://example.test', stream=True), response)
        session.close.assert_not_called()
        response.close()
        response.close()
        closed.assert_called_once_with()
        session.close.assert_called_once_with()

    @patch('liutls.api.Session')
    def test_stream_setup_failure_closes_session(self, factory):
        session = factory.return_value
        failure = RuntimeError('fixture failure')
        session.request.side_effect = failure
        with self.assertRaises(RuntimeError) as error:
            api.request('GET', 'https://example.test', stream=True)
        self.assertIs(error.exception, failure)
        session.close.assert_called_once_with()

    @patch('liutls.api.request')
    def test_helpers_dispatch_method_and_payload(self, dispatch):
        calls = [('get', dict(params={'page': 2}), dict(params={'page': 2}, allow_redirects=True)),
                 ('head', dict(allow_redirects=True), dict(allow_redirects=True)),
                 ('options', {}, dict(allow_redirects=True)),
                 ('post', dict(json={'ok': 1}), dict(json={'ok': 1}, data=None)),
                 ('put', dict(data=b'x'), dict(data=b'x')),
                 ('patch', {}, dict(data=None)), ('delete', {}, {})]
        for verb, args, expected in calls:
            with self.subTest(verb=verb):
                dispatch.reset_mock()
                getattr(liutls, verb)('https://example.test', **args)
                dispatch.assert_called_once_with(verb.upper(), 'https://example.test', **expected)
