from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from liutls import InvalidURL, Session, TooManyRedirects


def reply(code, location=None, stream=None):
    return SimpleNamespace(status_code=code, reason='', url='http://origin.test/start',
                           http_version='HTTP/1.1', elapsed_ms=1,
                           headers=[] if location is None else [('Location', location)],
                           content=b'', stream=stream)


class RedirectTests(unittest.TestCase):
    @patch('liutls._http1.Http1Transport._request_once')
    def test_302_keeps_same_origin_credentials_but_drops_entity(self, send):
        send.side_effect = [reply(302, '../end'), reply(200)]
        with Session(trust_env=False, auth=('local', 'fixture')) as client:
            result = client.post('http://origin.test/a/start', json={'x': 1})
        follow = send.call_args.kwargs
        self.assertEqual((follow['method'], follow['url'], follow['body']),
                         ('GET', 'http://origin.test/end', None))
        self.assertEqual([key.lower() for key, value in follow['headers']], ['authorization'])
        self.assertEqual([response.status_code for response in result.history], [302])

    @patch('liutls._http1.Http1Transport._request_once')
    def test_307_keeps_body_and_strips_cross_origin_headers(self, send):
        prior = Mock()
        send.side_effect = [reply(307, 'http://origin.test:8080/next', prior), reply(200)]
        with Session(trust_env=False) as client:
            client.post('http://origin.test/start', data=b'payload', stream=True,
                        headers={'Authorization': 'fixture', 'Cookie': 'x=y',
                                 'Host': 'origin.test', 'X-Test': 'yes'})
        follow = send.call_args.kwargs
        self.assertEqual((follow['method'], follow['body'], follow['headers']),
                         ('POST', b'payload', [('X-Test', 'yes')]))
        prior.close.assert_called_once_with()

    @patch('liutls._http1.Http1Transport._request_once')
    def test_limit_disabled_and_invalid_destination(self, send):
        with Session(trust_env=False, max_redirects=0) as client:
            send.return_value = reply(301, '/next')
            self.assertEqual(client.head('http://origin.test').status_code, 301)
            with self.assertRaises(TooManyRedirects):
                client.get('http://origin.test')
        send.reset_mock()
        with Session(trust_env=False) as client:
            send.return_value = reply(301, 'file:///fixture')
            with self.assertRaises(InvalidURL):
                client.get('http://origin.test')
        send.assert_called_once()
