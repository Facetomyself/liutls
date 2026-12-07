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
    def test_unsupported_https_proxy_fails_before_connecting(self, factory):
        with Session(trust_env=False, proxy='https://proxy.test') as client:
            with self.assertRaises(ProxyError):
                client.get('https://origin.test/')
        factory.assert_not_called()

    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_https_uses_connect_and_origin_form(self, factory):
        connection = factory.return_value
        connection.sock = None
        reply = connection.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = []
        reply.read.return_value = b'tunneled'
        with Session(trust_env=False, proxy='http://proxy.test') as client:
            result = client.get('https://origin.test:8443/path?a=b#local',
                                headers={'Proxy-Authorization': 'fixture', 'X-Test': 'origin'})
        self.assertEqual(result.content, b'tunneled')
        self.assertEqual(factory.call_args.args, ('proxy.test',))
        self.assertEqual(factory.call_args.kwargs['port'], 80)
        connection.set_tunnel.assert_called_once_with('origin.test', port=8443,
                                                       headers={'Proxy-Authorization': 'fixture'})
        connection.request.assert_called_once_with('GET', '/path?a=b', body=None,
                                                   headers={'X-Test': 'origin'})

    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_connect_failure_skips_origin_request(self, factory):
        connection = factory.return_value
        connection.connect.side_effect = OSError('fixture tunnel failure')
        with Session(trust_env=False, proxy='http://proxy.test') as client, self.assertRaises(ConnectionError):
            client.get('https://origin.test/')
        factory.assert_called_once()
        connection.request.assert_not_called()
        connection.close.assert_called_once_with()


    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_invalid_proxy_authorization_fails_before_connection_creation(self, factory):
        with Session(trust_env=False, proxy='http://proxy.test') as client:
            for value in ('fixture\r\n', 'fixture\x00', 'é'):
                with self.subTest(value=value), self.assertRaises(ProxyError):
                    client.get('https://origin.test/', headers={'proxy-authorization': value})
        factory.assert_not_called()
