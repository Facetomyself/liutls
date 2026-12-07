import unittest
from unittest.mock import patch

from liutls import ConnectionError, ProxyError, Session


class HttpProxyTests(unittest.TestCase):
    @patch('liutls._http1.http.client.HTTPConnection')
    def test_absolute_target_and_proxy_peer(self, factory):
        connection = factory.return_value
        reply = connection.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = []
        reply.read.return_value = b'proxied'
        with Session(trust_env=False, proxies={'all': 'http://fallback.test',
                                               'http': 'http://proxy.test:8080'}) as client:
            response = client.get('http://origin.test:8081/path?key=value#fragment', timeout=2)
        self.assertEqual(response.content, b'proxied')
        factory.assert_called_once_with('proxy.test', port=8080, timeout=2)
        connection.request.assert_called_once_with('GET', 'http://origin.test:8081/path?key=value',
                                                   body=None, headers={})

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_proxy_failure_has_no_direct_fallback(self, factory):
        factory.return_value.connect.side_effect = OSError('fixture')
        with Session(trust_env=False, proxy='http://proxy.test') as client:
            with self.assertRaises(ConnectionError):
                client.get('http://origin.test/')
        factory.assert_called_once_with('proxy.test', port=None, timeout=None)

    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_https_proxy_route_fails_before_connecting(self, factory):
        with Session(trust_env=False, proxy='http://proxy.test') as client:
            with self.assertRaises(ProxyError):
                client.get('https://origin.test/')
        factory.assert_not_called()
