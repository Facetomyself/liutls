import http.client
import unittest
from unittest.mock import patch

from liutls import ChunkedEncodingError, Session


class ResponseFramingTests(unittest.TestCase):
    @patch('liutls._http1.http.client.HTTPConnection')
    def test_buffered_incomplete_read_preserves_cause(self, factory):
        conn = factory.return_value
        reply = conn.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = [('Content-Length', '10')]
        cause = http.client.IncompleteRead(b'abc', 7)
        reply.read.side_effect = cause
        with Session(trust_env=False) as client, self.assertRaises(ChunkedEncodingError) as error:
            client.get('http://fixture.test')
        self.assertIs(error.exception.__cause__, cause)
        conn.close.assert_called_once_with()

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_streaming_early_eof_reports_error_and_releases(self, factory):
        conn = factory.return_value
        reply = conn.getresponse.return_value
        reply.status, reply.reason, reply.version = 200, 'OK', 11
        reply.getheaders.return_value = [('Content-Length', '10')]
        reply.read1.side_effect = [b'abc', b'']
        reply.length = 7
        with Session(trust_env=False) as client:
            response = client.get('http://fixture.test', stream=True)
            stream = response.iter_content(None)
            self.assertEqual(next(stream), b'abc')
            with self.assertRaises(ChunkedEncodingError) as error:
                next(stream)
            self.assertEqual(error.exception.__cause__.expected, 7)
            self.assertIsNone(response.raw)
        conn.close.assert_called_once_with()
