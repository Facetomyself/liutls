import unittest
from unittest.mock import patch

from liutls import AsyncSession, ProxyError, ReadTimeout, Session


class Http1Tests(unittest.TestCase):
    @patch('liutls._http1.http.client.HTTPConnection')
    def test_direct_request_and_stream_ownership(self, factory):
        connection = factory.return_value
        reply = connection.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = [('X-Local', 'fixture')]
        reply.read1.side_effect = [b'abcdef', b'']
        with Session(trust_env=False) as client:
            response = client.post('http://example.test:8080/p?x=1#f', data=b'data', stream=True, timeout=(1, 2))
            factory.assert_called_once_with('example.test', port=8080, timeout=1)
            connection.sock.settimeout.assert_called_once_with(2)
            connection.request.assert_called_once_with('POST', '/p?x=1', body=b'data', headers={})
            self.assertEqual(list(response.iter_content(3)), [b'abc', b'def'])
            self.assertEqual(response.headers['x-local'], 'fixture')
            connection.close.assert_called_once_with()

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_proxy_settings_prevent_direct_connection(self, factory):
        with Session(trust_env=False, proxy='socks5://proxy.test:8080') as client:
            with self.assertRaises(ProxyError):
                client.get('http://example.test')
        factory.assert_not_called()

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_read_timeout_maps_and_closes(self, factory):
        connection = factory.return_value
        connection.getresponse.side_effect = TimeoutError('fixture')
        with Session(trust_env=False) as client, self.assertRaises(ReadTimeout):
            client.get('http://example.test')
        connection.close.assert_called_once_with()


class AsyncHttp1Tests(unittest.IsolatedAsyncioTestCase):
    @patch('liutls._http1.http.client.HTTPConnection')
    async def test_async_buffered_dispatch(self, factory):
        reply = factory.return_value.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = []
        reply.read.return_value = b'async fixture'
        async with AsyncSession(trust_env=False) as client:
            self.assertEqual((await client.get('http://example.test')).content, b'async fixture')
        factory.return_value.close.assert_called_once_with()
