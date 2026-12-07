import ast
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from liutls import Session
from liutls._session_policy import normalize_http_version
from test_sessions import reply


class HttpVersionTests(unittest.TestCase):
    def test_alias_map_matches_every_pinned_archive(self):
        root = Path(__file__).resolve().parents[1]
        for wheel in sorted((root / 'wheels').glob('*.whl')):
            with self.subTest(wheel=wheel.name), ZipFile(wheel) as archive:
                tree = ast.parse(archive.read('liutls/sessions.py'))
                entry = next(node for node in tree.body if isinstance(node, ast.AnnAssign)
                             and isinstance(node.target, ast.Name) and node.target.id == '_HTTP_VERSION_MAP')
                aliases = ast.literal_eval(entry.value)
                for alias, canonical in aliases.items():
                    self.assertEqual(normalize_http_version(f' {alias.upper()} '), canonical)

    def test_constructor_and_request_override(self):
        transport = Mock()
        transport.request_sync.return_value = reply()
        with Session(http_version='HTTP/2', _core_session=transport, trust_env=False) as client:
            client.get('https://example.test/', http_version='http/1')
            client.get('https://example.test/')
            self.assertEqual([call.kwargs['http_version'] for call in transport.request_sync.call_args_list], ['h1', 'h2'])
            with self.assertRaises(ValueError):
                client.get('https://example.test/', http_version='http/4')
            self.assertEqual(transport.request_sync.call_count, 2)
        with self.assertRaises(ValueError):
            Session(http_version='')

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_valid_higher_modes_fail_before_connection(self, connect):
        with Session(trust_env=False) as client:
            for version in ('2', 'http/3', 'HTTP/3_ONLY'):
                with self.subTest(version=version), self.assertRaises(NotImplementedError):
                    client.get('http://example.test/', http_version=version)
        connect.assert_not_called()
