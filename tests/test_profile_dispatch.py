import unittest
from unittest.mock import AsyncMock, Mock, patch

from liutls import AsyncSession, SafariProfile, Session, TlsSpec
from test_sessions import reply


class ProfileDispatchTests(unittest.TestCase):
    def test_canonical_default_and_request_override(self):
        transport = Mock()
        transport.request_sync.return_value = reply()
        profile = SafariProfile.from_preset('safari26').override(tls=TlsSpec(grease=False))
        with Session(impersonate=profile, trust_env=False, _core_session=transport) as client:
            client.get('https://example.test')
            client.get('https://example.test', impersonate=' Safari ')
        first, second = [c.kwargs for c in transport.request_sync.call_args_list]
        self.assertEqual((first['impersonate'], first['profile_overrides']),
                         ('safari_26_macos', {'tls': {'grease': False}}))
        self.assertEqual((second['impersonate'], second['profile_overrides']),
                         ('safari_18_4_macos', None))

    @patch('liutls._http1.http.client.HTTPConnection')
    def test_default_adapter_rejects_custom_profiles_before_socket_creation(self, factory):
        with Session(trust_env=False) as client:
            for profile in ('safari26', SafariProfile().override(header_mode='cors')):
                with self.subTest(profile=profile), self.assertRaises(NotImplementedError):
                    client.get('http://example.test', impersonate=profile)
        factory.assert_not_called()


class AsyncProfileDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_delivers_profile_as_data(self):
        transport = Mock(request_async=AsyncMock(return_value=reply()))
        profile = SafariProfile().override(user_agent='fixture')
        async with AsyncSession(_core_session=transport, trust_env=False) as client:
            await client.get('https://example.test', impersonate=profile)
        self.assertEqual(transport.request_async.call_args.kwargs['profile_overrides'],
                         {'user_agent': 'fixture'})
