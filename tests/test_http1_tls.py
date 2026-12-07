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

    @patch('liutls._http1.ssl.create_default_context')
    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_client_identity_is_loaded_only_for_initial_origin(self, factory, make_context):
        from types import SimpleNamespace
        from unittest.mock import Mock

        first, second = Mock(), Mock()
        factory.side_effect = [first, second]
        for connection, status, headers in [(first, 302, [('Location', 'https://other.test/')]),
                                            (second, 200, [])]:
            connection.sock = None
            connection.getresponse.return_value = SimpleNamespace(
                status=status, reason='', version=11, getheaders=lambda headers=headers: headers,
                read=lambda: b'',
            )
        a, b = Mock(), Mock()
        make_context.side_effect = [a, b]
        with Session(trust_env=False, cert=('identity.pem', 'key.pem')) as client:
            self.assertEqual(client.get('https://fixture.test/').status_code, 200)
        args = a.load_cert_chain.call_args
        self.assertEqual(args.args, ('identity.pem', 'key.pem'))
        self.assertEqual(args.kwargs['password'](), '')
        b.load_cert_chain.assert_not_called()
        self.assertEqual([c.args[0] for c in factory.call_args_list], ['fixture.test', 'other.test'])

    @patch('liutls._http1.ssl.create_default_context')
    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_certificate_load_error_precedes_socket_creation(self, factory, make_context):
        make_context.return_value.load_cert_chain.side_effect = FileNotFoundError('fixture')
        with Session(trust_env=False, cert='identity.pem') as client, self.assertRaises(SSLError):
            client.get('https://fixture.test/')
        factory.assert_not_called()

    @patch('liutls._http1.ssl.create_default_context')
    @patch('liutls._http1.http.client.HTTPSConnection')
    def test_ca_load_failure_preserves_cause_before_socket_creation(self, factory, make_context):
        failure = FileNotFoundError('fixture CA')
        make_context.side_effect = failure
        with Session(trust_env=False, verify='fixture-ca.pem') as client, self.assertRaises(SSLError) as error:
            client.get('https://fixture.test/')
        self.assertIs(error.exception.__cause__, failure)
        make_context.assert_called_once_with(cafile='fixture-ca.pem')
        factory.assert_not_called()
