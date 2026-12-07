import unittest
from unittest.mock import patch

from liutls import Session


class Http3CapabilityTests(unittest.TestCase):
    def test_h3_selects_explicit_transport_boundary(self):
        with Session(http_version='h3', trust_env=False) as client:
            self.assertEqual(type(client._core).__name__, 'Http3Transport')
            with self.assertRaises(NotImplementedError):
                client.get('https://example.test')

    @patch('liutls._http3.aioquic', None)
    def test_missing_optional_quic_dependency_is_explicit(self):
        with Session(http_version='h3_only', trust_env=False) as client:
            with self.assertRaises(ImportError):
                client.get('https://example.test')
