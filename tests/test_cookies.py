from types import SimpleNamespace
import unittest

from liutls import CookieConflictError, RequestsCookieJar, Response, cookiejar_from_dict, create_cookie
from liutls.cookies import cookie_to_core_dict, core_cookie_to_stdlib, merge_cookies


class CookieTests(unittest.TestCase):
    def test_scope_conflict_and_deletion(self):
        jar = RequestsCookieJar()
        jar.set('id', 'a', domain='example.test')
        jar.set('id', 'b', domain='example.test', path='/private')
        jar.set('id', 'c', domain='other.test')
        self.assertIn('id', jar)
        self.assertTrue(jar.multiple_domains())
        with self.assertRaises(CookieConflictError):
            jar.get('id', domain='example.test')
        self.assertEqual(jar.get('id', domain='example.test', path='/'), 'a')
        jar.set('id', None, domain='example.test')
        self.assertEqual(jar['id'], 'c')
        self.assertTrue(jar._cleared)
        self.assertFalse(jar.multiple_domains())

    def test_copy_merge_and_overwrite(self):
        src = cookiejar_from_dict({'id': 'original'})
        dest = src.copy()
        self.assertFalse(dest._dirty)
        cookiejar_from_dict({'id': 'ignored'}, dest, overwrite=False)
        self.assertEqual(dest['id'], 'original')
        merge_cookies(dest, cookiejar_from_dict({'id': 'replacement'}))
        self.assertEqual(dest['id'], 'replacement')
        self.assertEqual(src['id'], 'original')

    def test_core_round_trip(self):
        fields = dict(name='id', value='local', domain='.example.test', path='/area',
                      secure=True, http_only=True, expires=2000000000, same_site='Lax')
        for model in (fields, SimpleNamespace(**fields)):
            with self.subTest(model=model):
                cookie = core_cookie_to_stdlib(model)
                self.assertFalse(cookie.discard)
                self.assertTrue(cookie.domain_initial_dot)
                self.assertEqual(cookie_to_core_dict(cookie), fields)
        self.assertTrue(cookie_to_core_dict(create_cookie('default', None))['http_only'])

    def test_response_cookies_start_clean(self):
        core = SimpleNamespace(status_code=200, reason='', url='https://example.test/',
                               http_version='HTTP/1.1', elapsed_ms=0, headers=[],
                               cookies=[dict(name='id', value='local')])
        response = Response.from_core(core)
        self.assertEqual(response.cookies['id'], 'local')
        self.assertFalse(response.cookies._dirty)
        response.cookies['another'] = 'value'
        self.assertTrue(response.cookies._dirty)
