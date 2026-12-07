import ast
from dataclasses import fields
from pathlib import Path
import unittest
from zipfile import ZipFile

import liutls
from liutls import Http2Spec, Http3Spec, SafariPreset, SafariProfile, TlsSpec
from liutls.profiles import resolve_impersonate


class ProfileTests(unittest.TestCase):
    def test_exports_and_fields_across_archives(self):
        for path in (Path(__file__).resolve().parents[1] / 'wheels').glob('*.whl'):
            with self.subTest(wheel=path.name), ZipFile(path) as wheel:
                tree = ast.parse(wheel.read('liutls/__init__.py'))
                declaration = next(n for n in tree.body if isinstance(n, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == '__all__' for t in n.targets))
                self.assertEqual(set(liutls.__all__), set(ast.literal_eval(declaration.value)))
                tree = ast.parse(wheel.read('liutls/profiles.py'))
                classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
                for cls in (TlsSpec, Http2Spec, Http3Spec, SafariProfile):
                    expected = [n.target.id for n in classes[cls.__name__].body if isinstance(n, ast.AnnAssign)]
                    self.assertEqual([f.name for f in fields(cls)], expected)

    def test_aliases_and_override_merge(self):
        base = SafariProfile.from_preset(' Safari18_4_IOS ').override(tls=TlsSpec(grease=True, alpn=['h2']))
        profile = base.override(tls=TlsSpec(grease=False), http2=Http2Spec(), header_mode='CORS', user_agent='')
        self.assertEqual(profile.preset, SafariPreset.SAFARI_18_4_IOS.value)
        self.assertEqual(resolve_impersonate(profile), (profile.preset, {
            'tls': {'grease': False, 'alpn': ['h2']}, 'header_mode': 'cors', 'user_agent': '',
        }))
        self.assertTrue(base.tls.grease)
        profile.to_dict()['tls']['alpn'].clear()
        self.assertEqual(profile.tls.alpn, ['h2'])
        self.assertIsNone(SafariProfile().to_overrides_dict())
        with self.assertRaises(ValueError):
            SafariProfile(preset='unknown')
        with self.assertRaises(ValueError):
            SafariProfile(header_mode='unknown')
