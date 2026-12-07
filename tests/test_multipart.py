from email import policy
from email.parser import BytesParser
from io import BytesIO, StringIO
import unittest

from liutls import InvalidHeader, Request


class MultipartTests(unittest.TestCase):
    def test_payload_with_repeated_fields_and_multiple_files(self):
        text = StringIO('café')
        text.name = '/fixtures/note.txt'
        req = Request('post', 'https://example.test',
                      data=[('tag', ['a', None, 'b'])],
                      files=[('file', text), ('file', ('raw.bin', BytesIO(b'\x00\xff'), 'application/octet-stream', {'X-Part': 'second'})),
                             ('field', (None, b'inline'))],
                      json={'ignored': True}).prepare()
        content_type = req.headers['content-type']
        message = BytesParser(policy=policy.default).parsebytes(
            b'Content-Type: ' + content_type.encode('ascii') + b'\r\n\r\n' + req.body
        )
        parts = list(message.iter_parts())
        self.assertEqual([p.get_param('name', header='content-disposition') for p in parts], ['tag', 'tag', 'file', 'file', 'field'])
        self.assertEqual([p.get_filename() for p in parts], [None, None, 'note.txt', 'raw.bin', None])
        self.assertEqual([p.get_payload(decode=True) for p in parts], [b'a', b'b', 'café'.encode(), b'\x00\xff', b'inline'])
        self.assertEqual(parts[2]['Content-Type'], 'text/plain')
        self.assertEqual(parts[3]['X-Part'], 'second')
        boundary = message.get_boundary().encode('ascii')
        self.assertRegex(boundary, rb'^[0-9a-f]{32}$')
        self.assertTrue(req.body.endswith(b'--' + boundary + b'--\r\n'))

    def test_user_content_type_overrides_generated_header(self):
        req = Request('post', 'https://example.test', files={'file': b'msg'},
                      headers={'content-type': 'custom/type'}).prepare()
        self.assertEqual(req.headers['Content-Type'], 'custom/type')
        self.assertIn(b'filename="file"', req.body)

    def test_invalid_descriptors(self):
        for spec, error in [(('only-name',), ValueError), (object(), TypeError),
                            (('file.txt', b'x', 'text/plain', {'X-Part': 'one\ntwo'}), InvalidHeader)]:
            with self.subTest(error=error), self.assertRaises(error):
                Request('post', 'https://example.test', files={'file': spec}).prepare()
