import unittest
from unittest.mock import patch

from liutls import ConnectionError, Session


class Http2CapabilityTests(unittest.TestCase):
    def test_h2_selects_transport_and_reports_proxy_gap(self):
        with Session(http_version='h2', trust_env=False) as client:
            self.assertEqual(type(client._core).__name__, 'Http2Transport')
            with self.assertRaises(ConnectionError):
                client.get('https://example.test', proxy='http://proxy.test')
            with self.assertRaises(ConnectionError):
                client.get('https://example.test', proxies={'https': 'http://proxy.test'})

    @patch('liutls._http2.H2Connection', None)
    def test_missing_optional_h2_dependency_is_explicit(self):
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaises(ImportError):
                client.get('https://example.test')

    @patch('liutls._http2.H2Connection', None)
    def test_stream_contract_remains_explicit_without_dependency(self):
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaises(ImportError):
                client.get('https://example.test', stream=True)

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_alpn_mismatch_fails_before_h2_preface(self, create, context_factory):
        raw = create.return_value; wrapped = context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value = 'http/1.1'
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaisesRegex(Exception, 'ALPN'):
                client.get('https://example.test')
        raw.close.assert_called_once_with()

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_read_timeout_maps_to_public_error(self, create, context_factory):
        from socket import timeout
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'; wrapped.recv.side_effect=timeout('fixture')
        with Session(http_version='h2',trust_env=False) as client:
            with self.assertRaises(Exception) as error: client.get('https://example.test')
        self.assertIn('timeout', type(error.exception).__name__.lower()); raw.close.assert_called_once_with()
