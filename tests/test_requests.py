import ast
from io import StringIO
from pathlib import Path
import unittest
from zipfile import ZipFile

from liutls import InvalidSchema, InvalidURL, MissingSchema, PreparedRequest, Request, URLRequired


class RequestTests(unittest.TestCase):
    def test_http_url_query_and_fragment(self):
        req = Request('get', b' HTTPS://example.test?old=1#section', params=[('x', ['a b', None, 'c']), ('x', 'd')]).prepare()
        self.assertEqual(req.method, 'GET')
        self.assertEqual(req.url, 'https://example.test/?old=1&x=a+b&x=c&x=d#section')
        self.assertEqual(req.path_url, '/?old=1&x=a+b&x=c&x=d')

    def test_url_validation(self):
        for url, error in [(None, URLRequired), ('example.test', MissingSchema), ('ftp://example.test', InvalidSchema), ('https:/missing', InvalidURL)]:
            with self.subTest(url=url), self.assertRaises(error):
                Request('get', url).prepare()

    def test_json_form_readable_and_raw_bodies(self):
        cases = [({'json': {'x': 1}}, b'{"x": 1}', 'application/json'),
                 ({'data': {'x': [1, 2]}, 'json': {}}, b'x=1&x=2', 'application/x-www-form-urlencoded'),
                 ({'data': StringIO('é')}, b'\xc3\xa9', None),
                 ({'data': b''}, b'', None)]
        for options, body, content_type in cases:
            with self.subTest(options=options):
                req = Request('POST', 'https://example.test', **options).prepare()
                self.assertEqual(req.body, body)
                self.assertEqual(req.headers.get('Content-Type'), content_type)

    def test_headers_basic_auth_and_copy(self):
        hook = lambda response: response
        req = Request('get', 'https://example.test', headers={b'X-Text': b'\xff', 'content-type': None}, auth=('u', 'p'), hooks={'response': [hook, 1]}, json={}).prepare()
        self.assertEqual(req.headers['x-text'], 'ÿ')
        self.assertIsNone(req.headers['Content-Type'])
        self.assertEqual(req.headers['Authorization'], 'Basic dTpw')
        clone = req.copy()
        clone.headers['X-Text'] = 'new'
        clone.hooks['response'].clear()
        self.assertEqual(req.headers['x-text'], 'ÿ')
        self.assertEqual(req.hooks['response'], [hook])

    def test_public_method_names_match_pinned_wrapper(self):
        for wheel in sorted((Path(__file__).resolve().parents[1] / 'wheels').glob('*.whl')):
            with self.subTest(wheel=wheel.name), ZipFile(wheel) as z:
                tree = ast.parse(z.read('liutls/models.py'))
                for cls in (Request, PreparedRequest):
                    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls.__name__)
                    public = {n.name for n in node.body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_')}
                    self.assertEqual({n for n in vars(cls) if not n.startswith('_')}, public)
