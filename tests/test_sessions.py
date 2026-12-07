from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from liutls import AsyncSession, Session, session


def reply(**change):
    fields = dict(status_code=200, reason='', url='https://example.test/', http_version='HTTP/1.1',
                  headers=[], elapsed_ms=0, content=b'ok', cookies=[dict(name='result', value='ok')])
    fields.update(change)
    return SimpleNamespace(**fields)


class SessionTests(unittest.TestCase):
    def test_dispatch_cookies_options_and_close(self):
        transport = Mock()
        transport.request_sync.return_value = reply()
        hook = Mock(return_value=None)
        with session(_core_session=transport, params={'scope': 'base'}, headers={'X-Key': 'old'},
                     cookies={'stored': 'a'}, hooks={'response': hook}, trust_env=False) as client:
            response = client.head('https://example.test', headers={'x-key': None},
                                   cookies={'single': 'b'}, params={'page': 1}, timeout=(1, 2))
            args = transport.request_sync.call_args.kwargs
            self.assertEqual(args['url'], 'https://example.test/?scope=base&page=1')
            self.assertEqual(args['headers'], [('x-key', None)])
            self.assertEqual((args['connect_timeout_ms'], args['read_timeout_ms']), (1000, 2000))
            self.assertFalse(args['allow_redirects'])
            self.assertEqual(args['cookies'][0]['name'], 'single')
            self.assertEqual(transport.set_cookies.call_args.args[0][0]['name'], 'stored')
            self.assertEqual(client.cookies['result'], 'ok')
            self.assertNotIn('single', client.cookies)
            hook.assert_called_once_with(response)
        client.close()
        transport.close.assert_called_once_with()
        with self.assertRaisesRegex(RuntimeError, 'closed'):
            client.get('https://example.test')

    def test_default_transport_rejects_unsupported_protocol(self):
        with Session(trust_env=False) as client, self.assertRaises(NotImplementedError):
            client.get('https://example.test', http_version='h3_only')


class AsyncSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_dispatch_and_close(self):
        transport = Mock()
        transport.request_async = AsyncMock(return_value=reply())
        async with AsyncSession(_core_session=transport, trust_env=False) as client:
            response = await client.post('https://example.test', json={'ok': True})
            self.assertEqual(await response.aread(), b'ok')
            self.assertEqual(transport.request_async.call_args.kwargs['body'], b'{"ok": true}')
        await client.aclose()
        transport.close.assert_called_once_with()
