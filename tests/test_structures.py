import unittest

from liutls import CaseInsensitiveDict, LookupDict


class StructureTests(unittest.TestCase):
    def test_case_and_order(self):
        h = CaseInsensitiveDict([('Foo', 1), ('bar', 2)], foo=3)
        self.assertEqual(list(h.items()), [('foo', 3), ('bar', 2)])
        h['FOO'] = 4
        self.assertEqual(list(h), ['FOO', 'bar'])
        self.assertEqual(h['fOo'], 4)
        del h['Foo']
        self.assertEqual(list(h.lower_items()), [('bar', 2)])

    def test_copy_equality_and_repr(self):
        h = CaseInsensitiveDict({'X': [1]})
        clone = h.copy()
        self.assertEqual(clone, {'x': [1]})
        self.assertIs(h['X'], clone['X'])
        clone['X'] = [2]
        self.assertNotEqual(clone, h)
        self.assertEqual(repr(h), "{'X': [1]}")
        self.assertIs(h.__eq__(123), NotImplemented)

    def test_lookup_distinguishes_items_and_attributes(self):
        statuses = LookupDict('statuses')
        statuses['ok'] = 500
        self.assertIn('ok', statuses)
        self.assertIsNone(statuses['ok'])
        statuses.ok = 200
        self.assertEqual(statuses['ok'], 200)
        self.assertEqual(statuses.get('missing', 404), 404)
        self.assertEqual(repr(statuses), "<lookup 'statuses'>")
