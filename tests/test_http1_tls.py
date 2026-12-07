import ssl
import unittest
from unittest.mock import patch

from liutls import Session, SSLError, TlsInfo


class Http1TlsTests(unittest.TestCase):
    @patch('liutls._http1.ssl.create_default_context')
    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_ca_configuration_and_negotiated_metadata(self, factory, make_context):
        connection = factory.return_value
        sock = connection.sock
        sock.version.return_value = 'TLSv1.3'
        sock.cipher.return_value = ('TLS_AES_128_GCM_SHA256', 'TLSv1.3', 128)
        sock.selected_alpn_protocol.return_value = 'http/1.1'
        sock.session_reused = False
        sock.getpeercert.return_value = {'subject': ((('commonName', 'fixture.test'),),)}
        raw = connection.getresponse.return_value
        raw.status, raw.reason, raw.version = 200, 'OK', 11
        raw.getheaders.return_value = []
        raw.read.return_value = b'ok'
        with Session(trust_env=False, verify='fixture.pem') as client:
            response = client.get('https://fixture.test:4443/')
        make_context.assert_called_once_with(cafile='fixture.pem')
        make_context.return_value.set_alpn_protocols.assert_called_once_with(['http/1.1'])
        factory.assert_called_once_with('fixture.test', context=make_context.return_value, port=4443, timeout=None)
        self.assertEqual(response.tls_info, TlsInfo(version='TLSv1.3', cipher='TLS_AES_128_GCM_SHA256',
                                                     alpn='http/1.1', peer_cert_subject='commonName=fixture.test'))

    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_failed_handshake_reports_ssl_error_and_releases_connection(self, factory):
        connection = factory.return_value
        connection.connect.side_effect = ssl.SSLCertVerificationError('fixture')
        with Session(trust_env=False) as client, self.assertRaises(SSLError):
            client.get('https://fixture.test/')
        connection.request.assert_not_called()
        connection.close.assert_called_once_with()
