import ast
import json
import pickle
import unittest
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import liutls


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'docs/evidence/baseline.json').read_text())


class PublicContractTests(unittest.TestCase):
    def test_alias_contract_for_all_archives(self):
        for row in MANIFEST['wheels']:
            with self.subTest(wheel=row['path']), ZipFile(ROOT / row['path']) as z:
                tree = ast.parse(z.read('liutls/structures.py'))
                declaration = next(n for n in tree.body if isinstance(n, ast.AnnAssign) and n.target.id == '_STATUS_CODES')
                expected = dict(name='status_codes')
                for status, aliases in ast.literal_eval(declaration.value).items():
                    for alias in aliases:
                        expected[alias] = expected[alias.upper()] = status
                self.assertEqual(vars(liutls.codes), expected)
                self.assertIs(liutls.codes, liutls.structures.codes)

    def test_exception_hierarchy_for_all_archives(self):
        for row in MANIFEST['wheels']:
            with self.subTest(wheel=row['path']), ZipFile(ROOT / row['path']) as z:
                tree = ast.parse(z.read('liutls/exceptions.py'))
                reference = {n.name: [ast.unparse(b) for b in n.bases] for n in tree.body if isinstance(n, ast.ClassDef)}
                observed = {}
                for name in liutls.exceptions.__all__:
                    cls = getattr(liutls.exceptions, name)
                    observed[name] = ['json.JSONDecodeError' if b is json.JSONDecodeError else 'IOError' if b is OSError else b.__name__ for b in cls.__bases__]
                    self.assertIs(getattr(liutls, name), cls)
                self.assertEqual(observed, reference)

    def test_request_and_response_context(self):
        response = SimpleNamespace(request=object())
        exc = liutls.HTTPError('bad', response=response)
        self.assertIs(exc.request, response.request)
        self.assertIs(exc.response, response)
        override = object()
        self.assertIs(liutls.RequestException(response=response, request=override).request, override)

    def test_json_error_coordinates_and_roundtrip(self):
        exc = liutls.JSONDecodeError('invalid', '\nx', 1, request='original')
        self.assertIsInstance(exc, json.JSONDecodeError)
        self.assertIsInstance(exc, liutls.RequestException)
        self.assertEqual((exc.lineno, exc.colno), (2, 1))
        copy = pickle.loads(pickle.dumps(exc))
        self.assertEqual((copy.msg, copy.doc, copy.pos, str(copy)), (exc.msg, exc.doc, exc.pos, str(exc)))
        self.assertIsNone(copy.request)
