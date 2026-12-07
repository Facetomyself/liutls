import unittest
from unittest.mock import patch

from liutls import ConnectionError, Session


class Http2CapabilityTests(unittest.TestCase):
    def test_h2_selects_transport_and_reports_proxy_gap(self):
        with Session(http_version='h2', trust_env=False) as client:
            self.assertEqual(type(client._core).__name__, 'Http2Transport')
            with self.assertRaises(ConnectionError):
                client.get('https://example.test', proxy='http://proxy.test')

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
