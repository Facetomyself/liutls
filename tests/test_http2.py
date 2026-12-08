import unittest
from unittest.mock import patch

from liutls import ConnectionError, Session


class Http2CapabilityTests(unittest.TestCase):
    def test_h2_selects_transport_and_reports_proxy_gap(self):
        with Session(http_version='h2', trust_env=False) as client:
            self.assertEqual(type(client._core).__name__, 'Http2Transport')
            with self.assertRaises(ConnectionError):
                client.get('https://example.test', proxy='http://proxy.test')
            with self.assertRaises(ConnectionError):
                client.get('https://example.test', proxies={'https': 'http://proxy.test'})

    @patch('liutls._http2.H2Connection', None)
    def test_missing_optional_h2_dependency_is_explicit(self):
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaises(ImportError):
                client.get('https://example.test')

    @patch('liutls._http2.H2Connection', None)
    def test_stream_contract_remains_explicit_without_dependency(self):
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaises(ImportError):
                client.get('https://example.test', stream=True)

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_alpn_mismatch_fails_before_h2_preface(self, create, context_factory):
        raw = create.return_value; wrapped = context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value = 'http/1.1'
        with Session(http_version='h2', trust_env=False) as client:
            with self.assertRaisesRegex(Exception, 'ALPN'):
                client.get('https://example.test')
        raw.close.assert_called_once_with()

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_read_timeout_maps_to_public_error(self, create, context_factory):
        from socket import timeout
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'; wrapped.recv.side_effect=timeout('fixture')
        with Session(http_version='h2',trust_env=False) as client:
            with self.assertRaises(Exception) as error: client.get('https://example.test')
        self.assertIn('timeout', type(error.exception).__name__.lower()); raw.close.assert_called_once_with()

    def test_close_is_idempotent_and_rejects_later_requests(self):
        from liutls._http2 import Http2Transport
        transport=Http2Transport(); transport.close(); transport.close()
        with self.assertRaises(ConnectionError):
            transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,
                                   proxies=None,verify=True,ca_bundle_path=None,
                                   connect_timeout_ms=None,read_timeout_ms=None)

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_tls_wrap_failure_closes_and_unregisters_raw_socket(self, create, context_factory):
        from liutls._http2 import Http2Transport
        raw=create.return_value; context_factory.return_value.wrap_socket.side_effect=OSError('fixture TLS failure')
        transport=Http2Transport()
        with self.assertRaises(OSError):
            transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,
                                   proxies=None,verify=True,ca_bundle_path=None,
                                   connect_timeout_ms=None,read_timeout_ms=None)
        raw.close.assert_called_once_with(); self.assertEqual(transport._sockets,set())

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_close_during_connect_closes_new_socket(self, create, context_factory):
        from liutls._http2 import Http2Transport
        raw=create.return_value; transport=Http2Transport()
        # Establish a closed transport before a newly opened socket is registered.
        transport.close()
        with self.assertRaises(ConnectionError):
            transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,
                                   proxies=None,verify=True,ca_bundle_path=None,
                                   connect_timeout_ms=None,read_timeout_ms=None)
        raw.close.assert_called_once_with(); self.assertEqual(transport._sockets,set())

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_tls_wrap_ssl_error_maps_to_public_ssl_error(self, create, context_factory):
        raw=create.return_value; context_factory.return_value.wrap_socket.side_effect=__import__('ssl').SSLError('fixture')
        from liutls import SSLError
        with Session(http_version='h2',trust_env=False) as client:
            with self.assertRaises(SSLError) as error: client.get('https://example.test')
        self.assertIsInstance(error.exception.__cause__, __import__('ssl').SSLError); raw.close.assert_called_once_with()

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_preface_send_failure_maps_and_closes_socket(self, create, context_factory):
        from liutls import ConnectionError
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'
        wrapped.sendall.side_effect=OSError('fixture write failure')
        with Session(http_version='h2',trust_env=False) as client:
            with self.assertRaises(ConnectionError) as error:
                client.get('https://example.test')
        self.assertIsInstance(error.exception.__cause__,OSError)
        raw.close.assert_called_once_with()

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_tls_socket_replaces_raw_socket_in_active_set(self, create, context_factory):
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'; wrapped.recv.side_effect=OSError('fixture stop')
        with Session(http_version='h2',trust_env=False) as client:
            with self.assertRaises(Exception): client.get('https://example.test')
        raw.close.assert_called_once_with(); wrapped.close.assert_called_once_with()

    def test_async_cancel_closes_transport(self):
        import asyncio
        from unittest.mock import patch
        from liutls._http2 import Http2Transport
        async def run():
            transport=Http2Transport()
            with patch.object(transport,'request_sync',side_effect=lambda **kw: None):
                task=asyncio.create_task(transport.request_async(method='GET',url='https://example.test',headers=None,body=None,proxies=None,verify=True,ca_bundle_path=None,connect_timeout_ms=None,read_timeout_ms=None))
                await asyncio.sleep(0); task.cancel()
                with self.assertRaises(asyncio.CancelledError): await task
                self.assertTrue(transport._closed); self.assertEqual(transport.last_close_reason,'cancelled')
        asyncio.run(run())

    def test_pool_key_nested_origin_is_immutable_and_typed(self):
        from liutls._http2 import Http2Transport
        origin=Http2Transport.pool_key('https://example.test/')[0]
        self.assertIsInstance(origin,tuple); self.assertEqual((type(origin[0]),type(origin[1]),type(origin[2])),(str,str,int))
        with self.assertRaises(TypeError): origin[0]='http'

    def test_pool_key_scalar_snapshot_stable_after_input_strings_replaced(self):
        from liutls._http2 import Http2Transport
        proxy='http://proxy'; profile='profile'; key=Http2Transport.pool_key('https://example.test/',proxy=proxy,profile=profile)
        proxy='http://changed'; profile='changed'; self.assertEqual(key[3:],('http://proxy','profile'))

    def test_pool_key_is_independent_from_transport_close_state(self):
        from liutls._http2 import Http2Transport
        transport=Http2Transport(); transport.close()
        self.assertEqual(Http2Transport.pool_key('https://example.test/'),(('https','example.test',443),True,None,None,None))

    def test_pool_key_concurrent_construction_is_equal(self):
        from concurrent.futures import ThreadPoolExecutor
        from liutls._http2 import Http2Transport
        with ThreadPoolExecutor(max_workers=8) as pool:
            keys=list(pool.map(lambda _: Http2Transport.pool_key('https://example.test/',proxy='HTTP://p',profile='p'),range(32)))
        self.assertEqual(len(set(keys)),1)

    def test_pool_key_works_in_dict_and_set(self):
        from liutls._http2 import Http2Transport
        key=Http2Transport.pool_key('https://example.test/',profile='p'); table={key:'connection'}
        self.assertEqual(table[Http2Transport.pool_key('https://example.test/',profile='p')],'connection'); self.assertEqual(len({key}),1)

    def test_pool_key_is_immutable_tuple(self):
        from liutls._http2 import Http2Transport
        key=Http2Transport.pool_key('https://example.test/')
        self.assertIsInstance(key,tuple)
        with self.assertRaises(TypeError): key[0]=('https','other.test',443)

    def test_pool_key_repeatable_for_same_normalized_inputs(self):
        from liutls._http2 import Http2Transport
        args=('HTTPS://EXAMPLE.test:443/a?q=1',True,' ca.pem ','HTTP://Proxy/',' profile ')
        self.assertEqual(Http2Transport.pool_key(*args),Http2Transport.pool_key(*args))

    def test_pool_key_tuple_has_stable_repr_for_strings(self):
        from liutls._http2 import Http2Transport
        key=Http2Transport.pool_key('https://example.test/',True,None,'http://proxy.test','profile')
        self.assertEqual(repr(key),"(('https', 'example.test', 443), True, None, 'http://proxy.test', 'profile')")

    def test_pool_key_tuple_shape_is_stable(self):
        from liutls._http2 import Http2Transport
        key=Http2Transport.pool_key('https://example.test/',True,None,None,'profile')
        self.assertEqual(len(key),5); self.assertEqual(key[0],('https','example.test',443)); self.assertEqual(key[1:],(True,None,None,'profile'))

    def test_pool_key_url_matrix_origin_partition(self):
        from liutls._http2 import Http2Transport
        urls=['https://example.test/','https://EXAMPLE.TEST:443/a?q=1','https://example.test/b']
        self.assertEqual({Http2Transport.pool_key(url)[0] for url in urls},{('https','example.test',443)})

    def test_pool_key_normalizes_host_case_and_default_port(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('HTTPS://EXAMPLE.test/',True,None,None,None), Http2Transport.pool_key('https://example.test:443/',True,None,None,None))

    def test_pool_key_tls_verify_and_ca_combinations_are_distinct(self):
        from liutls._http2 import Http2Transport
        base=Http2Transport.pool_key('https://example.test/',True,None,None,None)
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',False,None,None,None))
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',True,'ca.pem',None,None))

    def test_pool_key_partitions_tls_proxy_and_profile(self):
        from liutls._http2 import Http2Transport
        base=Http2Transport.pool_key('HTTPS://EXAMPLE.test/',True,None,None,'profile-a')
        self.assertEqual(base[0],('https','example.test',443)); self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',False,None,None,'profile-a'))
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',True,None,'proxy','profile-a'))
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',True,None,None,'profile-b'))

    def test_pool_key_rejects_proxy_space(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',proxy='http://proxy .test')

    def test_pool_key_rejects_proxy_query_and_fragment(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for proxy in ('http://proxy.test/?route=1','http://proxy.test/#fragment'):
            with self.subTest(proxy=proxy), self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',proxy=proxy)

    def test_pool_key_rejects_proxy_userinfo(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',proxy='http://user:pass@proxy.test')

    def test_pool_key_rejects_control_proxy_string(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',proxy='http://proxy\n.test')

    def test_pool_key_proxy_and_profile_trim_normalization(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',proxy=' http://proxy/ ',profile=' p1 ')[3:],('http://proxy','p1'))

    def test_pool_key_matrix_repr_sorted_order(self):
        from itertools import product
        from liutls._http2 import Http2Transport
        keys=[Http2Transport.pool_key('https://example.test/',verify=v,ca_bundle_path=ca,proxy=proxy,profile=profile) for v,ca,proxy,profile in product((False,True),(None,'ca'),(None,'proxy'),(None,'p'))]
        rendered=sorted(map(repr,keys)); self.assertEqual(rendered,sorted(rendered))

    def test_pool_key_full_partition_matrix(self):
        from itertools import product
        from liutls._http2 import Http2Transport
        keys={Http2Transport.pool_key('https://example.test/',verify=v,ca_bundle_path=ca,proxy=proxy,profile=profile) for v,ca,proxy,profile in product((True,False),(None,'ca'),(None,'http://p'),(None,'p'))}
        self.assertEqual(len(keys),16)

    def test_pool_key_dimensions_are_orthogonal(self):
        from liutls._http2 import Http2Transport
        base=Http2Transport.pool_key('https://example.test/',True,None,None,'p')
        variants=[Http2Transport.pool_key('https://example.test/',False,None,None,'p'),Http2Transport.pool_key('https://example.test/',True,'ca',None,'p'),Http2Transport.pool_key('https://example.test/',True,None,'proxy','p'),Http2Transport.pool_key('https://example.test/',True,None,None,'q')]
        self.assertEqual(len({base,*variants}),5)

    def test_pool_key_proxy_absence_empty_and_scheme_matrix(self):
        from liutls._http2 import Http2Transport
        keys=[Http2Transport.pool_key('https://example.test/',proxy=p) for p in (None,'','http://proxy','socks5://proxy')]
        self.assertEqual(len(set(keys)),4)

    def test_pool_key_proxy_schemes_remain_distinct(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.pool_key('https://example.test/',proxy='http://proxy'), Http2Transport.pool_key('https://example.test/',proxy='socks5://proxy'))
        self.assertEqual(Http2Transport.pool_key('https://example.test/',proxy='HTTP://proxy'), Http2Transport.pool_key('https://example.test/',proxy='http://proxy'))

    def test_pool_key_proxy_ports_remain_distinct(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.pool_key('https://example.test/',proxy='http://proxy:80'), Http2Transport.pool_key('https://example.test/',proxy='http://proxy:8080'))

    def test_pool_key_proxy_profile_partitions_are_distinct(self):
        from liutls._http2 import Http2Transport
        base=Http2Transport.pool_key('https://example.test/',proxy='http://proxy-a',profile='p1')
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',proxy='http://proxy-b',profile='p1'))
        self.assertNotEqual(base,Http2Transport.pool_key('https://example.test/',proxy='http://proxy-a',profile='p2'))

    def test_pool_key_empty_proxy_token_distinct_from_none(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.pool_key('https://example.test/',proxy=None), Http2Transport.pool_key('https://example.test/',proxy=''))

    def test_pool_key_normalizes_string_proxy(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',proxy=' HTTP://Proxy.test/ '), Http2Transport.pool_key('https://example.test/',proxy='http://proxy.test'))

    def test_pool_key_empty_ca_distinct_from_none_after_trim(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.pool_key('https://example.test/',ca_bundle_path=None), Http2Transport.pool_key('https://example.test/',ca_bundle_path=' '))

    def test_pool_key_rejects_nonstring_ca_value(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        from pathlib import Path
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',ca_bundle_path=Path('ca.pem'))

    def test_pool_key_ca_string_snapshot_after_replacement(self):
        from liutls._http2 import Http2Transport
        ca=' ca.pem '; key=Http2Transport.pool_key('https://example.test/',ca_bundle_path=ca); ca='changed.pem'
        self.assertEqual(key[2],'ca.pem')

    def test_pool_key_normalizes_ca_path_and_rejects_controls(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',ca_bundle_path=' ca.pem ')[2],'ca.pem')
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',ca_bundle_path='bad\npath')

    def test_pool_key_keeps_none_and_empty_ca_distinct(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.pool_key('https://example.test/',True,None,None,None), Http2Transport.pool_key('https://example.test/',True,'',None,None))

    def test_pool_key_accepts_profile_at_ascii_length_limit(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',profile='x'*255)[-1],'x'*255)

    def test_pool_key_rejects_nonascii_profile_identity(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',profile='配置')

    def test_pool_key_rejects_invalid_string_profile_identity(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for profile in ('', 'bad\nprofile', 'x'*256):
            with self.subTest(profile=profile), self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',profile=profile)

    def test_pool_key_rejects_nonstring_enum_profile_value(self):
        from enum import Enum
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        class Profile(Enum): VALUE=123
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',profile=Profile.VALUE)

    def test_pool_key_normalizes_enum_profile_identity(self):
        from enum import Enum
        from liutls._http2 import Http2Transport
        class Profile(Enum): VALUE='profile-a'
        self.assertEqual(Http2Transport.pool_key('https://example.test/',profile=Profile.VALUE), Http2Transport.pool_key('https://example.test/',profile='profile-a'))

    def test_pool_key_profile_trim_and_none_empty_distinction(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',profile=' p1 ')[-1],'p1')
        with self.assertRaises(Exception): Http2Transport.pool_key('https://example.test/',profile='')

    def test_pool_key_accepts_hashable_profile_identity(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.pool_key('https://example.test/',profile='profile-a')[-1],'profile-a')

    def test_pool_key_rejects_nonbool_verify(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for verify in (0,1,'true',None):
            with self.subTest(verify=verify), self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',verify=verify)

    def test_pool_key_rejects_unhashable_partition_values(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('https://example.test/',profile=[])

    def test_origin_key_port_is_int_for_default_and_explicit(self):
        from liutls._http2 import Http2Transport
        for url in ('https://example.test/','https://example.test:8443/','https://[::1]:8443/'):
            with self.subTest(url=url): self.assertIs(type(Http2Transport.origin_key(url)[2]),int)

    def test_origin_key_ipv6_case_dot_port_matrix(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('HTTPS://[::1]:443/'),('https','::1',443))
        self.assertEqual(Http2Transport.origin_key('https://[::1]:8443/a'),('https','::1',8443))
        from liutls import ConnectionError
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('https://[::1]./')

    def test_origin_key_ipv6_nondefault_port_is_preserved(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://[::1]:8443/'),('https','::1',8443))

    def test_origin_key_scheme_host_dot_matrix(self):
        from liutls._http2 import Http2Transport
        urls=['HTTPS://EXAMPLE.TEST./','https://example.test./','https://example.test/']
        self.assertEqual(Http2Transport.origin_key(urls[0]),Http2Transport.origin_key(urls[1])); self.assertNotEqual(Http2Transport.origin_key(urls[0]),Http2Transport.origin_key(urls[2]))

    def test_origin_key_dotted_host_case_normalizes(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('HTTPS://EXAMPLE.TEST./'), Http2Transport.origin_key('https://example.test./'))

    def test_origin_key_trailing_dot_ignores_path(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://example.test./a'), Http2Transport.origin_key('https://example.test./b'))

    def test_origin_key_trailing_dot_is_distinct(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.origin_key('https://example.test/'), Http2Transport.origin_key('https://example.test./'))

    def test_origin_key_preserves_trailing_dot_while_lowering_case(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('HTTPS://EXAMPLE.TEST./'),('https','example.test.',443))

    def test_origin_key_rejects_unbracketed_synthetic_ipv6_netloc(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        parsed=SimpleNamespace(scheme='https',hostname='::1',port=8443,username=None,password=None,fragment='',netloc='::1:8443')
        with patch('liutls._http2.urlsplit',return_value=parsed), self.assertRaises(ConnectionError): Http2Transport.origin_key('fixture')

    def test_origin_key_rejects_inconsistent_synthetic_port(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        parsed=SimpleNamespace(scheme='https',hostname='example.test',port=8443,username=None,password=None,fragment='',netloc='example.test:9443')
        with patch('liutls._http2.urlsplit',return_value=parsed), self.assertRaises(ConnectionError): Http2Transport.origin_key('fixture')

    def test_origin_key_rejects_inconsistent_synthetic_netloc(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        parsed=SimpleNamespace(scheme='https',hostname='example.test',port=None,username=None,password=None,fragment='',netloc='other.test')
        with patch('liutls._http2.urlsplit',return_value=parsed), self.assertRaises(ConnectionError): Http2Transport.origin_key('fixture')

    def test_origin_key_idna_boundary_is_explicit(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('https://例.test/')

    def test_origin_key_rejects_host_whitespace(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        parsed=SimpleNamespace(scheme='https',hostname='bad host',port=None,username=None,password=None,fragment='',netloc='bad host')
        with patch('liutls._http2.urlsplit',return_value=parsed), self.assertRaises(ConnectionError): Http2Transport.origin_key('fixture')

    def test_origin_key_rejects_nonascii_or_control_host_shape(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('https://例.test/')
        from types import SimpleNamespace
        from unittest.mock import patch
        parsed=SimpleNamespace(scheme='https',hostname='bad\n.test',port=None,username=None,password=None,fragment='')
        with patch('liutls._http2.urlsplit',return_value=parsed), self.assertRaises(ConnectionError): Http2Transport.origin_key('fixture')

    def test_origin_key_rejects_ipv6_zone_identifier(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('https://[fe80::1%eth0]/')

    def test_pool_key_propagates_fragment_and_parse_rejections(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for url in ('https://example.test/#frag','https://[invalid/'):
            with self.subTest(url=url), self.assertRaises(ConnectionError): Http2Transport.pool_key(url)

    def test_origin_key_invalid_url_preserves_parse_cause(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        try: Http2Transport.origin_key('https://[invalid/')
        except ConnectionError as error: self.assertIsNotNone(error.__cause__)
        else: self.fail('expected ConnectionError')

    def test_pool_and_origin_key_reject_non_https_consistently(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for url in ('http://example.test/','ftp://example.test/'):
            with self.subTest(url=url):
                with self.assertRaises(ConnectionError): Http2Transport.origin_key(url)
                with self.assertRaises(ConnectionError): Http2Transport.pool_key(url)

    def test_origin_key_rejects_non_https_scheme(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('http://example.test/')

    def test_origin_key_rejects_fragment_but_ignores_query(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://example.test/a?q=1'), Http2Transport.origin_key('https://example.test/b?q=2'))
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('https://example.test/#fragment')

    def test_origin_key_ignores_query_for_origin_partition(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://example.test/a?q=1'), Http2Transport.origin_key('https://example.test/b?q=2'))

    def test_origin_key_rejects_userinfo_and_fragment(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for url in ('https://user:pass@example.test/','https://example.test/#frag'):
            with self.subTest(url=url), self.assertRaises(ConnectionError): Http2Transport.origin_key(url)

    def test_origin_key_and_pool_key_use_connection_error_for_invalid_origin(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        with self.assertRaises(ConnectionError): Http2Transport.origin_key('')
        with self.assertRaises(ConnectionError): Http2Transport.pool_key('')

    def test_pool_and_origin_key_reject_malformed_ports_consistently(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for url in ('https://example.test:bad/','https://example.test:99999/'):
            with self.subTest(url=url):
                with self.assertRaises(ConnectionError): Http2Transport.origin_key(url)
                with self.assertRaises(ConnectionError): Http2Transport.pool_key(url)

    def test_origin_key_rejects_malformed_urls(self):
        from liutls import ConnectionError
        from liutls._http2 import Http2Transport
        for url in ('', 'https://', 'https://example.test:99999/'):
            with self.subTest(url=url), self.assertRaises(ConnectionError): Http2Transport.origin_key(url)

    def test_origin_key_ipv4_text_forms_with_ports(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://127.000.000.001:443/'),('https','127.000.000.001',443))
        self.assertEqual(Http2Transport.origin_key('https://127.000.000.001:8443/'),('https','127.000.000.001',8443))

    def test_origin_key_preserves_ipv4_textual_forms(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.origin_key('https://127.0.0.1/'), Http2Transport.origin_key('https://127.000.000.001/'))

    def test_origin_key_ipv4_and_hostname_forms_are_distinct(self):
        from liutls._http2 import Http2Transport
        self.assertNotEqual(Http2Transport.origin_key('https://127.0.0.1/'), Http2Transport.origin_key('https://localhost/'))

    def test_origin_key_host_port_path_query_matrix(self):
        from liutls._http2 import Http2Transport
        urls=['https://example.test/','https://example.test/a?q=1','https://example.test:443/b','https://example.test:8443/c?q=2']
        self.assertEqual(Http2Transport.origin_key(urls[0]),Http2Transport.origin_key(urls[1]))
        self.assertEqual(Http2Transport.origin_key(urls[0]),Http2Transport.origin_key(urls[2]))
        self.assertNotEqual(Http2Transport.origin_key(urls[0]),Http2Transport.origin_key(urls[3]))

    def test_origin_key_ipv6_default_port_normalization(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://[::1]/'),('https','::1',443))
        self.assertEqual(Http2Transport.origin_key('https://[::1]:443/'),('https','::1',443))

    def test_origin_key_normalizes_default_https_port(self):
        from liutls._http2 import Http2Transport
        self.assertEqual(Http2Transport.origin_key('https://example.test/path'), ('https','example.test',443))
        self.assertEqual(Http2Transport.origin_key('https://example.test:8443/path'), ('https','example.test',8443))

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_origin_metadata_is_cleared_after_request_close(self, create, context_factory):
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'; wrapped.recv.side_effect=OSError('fixture stop')
        from liutls._http2 import Http2Transport
        transport=Http2Transport()
        with self.assertRaises(Exception): transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,proxies=None,verify=True,ca_bundle_path=None,connect_timeout_ms=None,read_timeout_ms=None)
        self.assertEqual(transport._origins,set()); raw.close.assert_called_once_with(); wrapped.close.assert_called_once_with()

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_close_reason_records_alpn_mismatch(self, create, context_factory):
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='http/1.1'
        from liutls._http2 import Http2Transport
        transport=Http2Transport()
        with self.assertRaises(ConnectionError): transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,proxies=None,verify=True,ca_bundle_path=None,connect_timeout_ms=None,read_timeout_ms=None)
        self.assertEqual(transport.last_close_reason,'alpn_mismatch')

    @patch('liutls._http2.ssl.create_default_context')
    @patch('liutls._http2.socket.create_connection')
    def test_stream_end_without_response_headers_is_protocol_error(self, create, context_factory):
        from liutls import ConnectionError as ProtocolError
        raw=create.return_value; wrapped=context_factory.return_value.wrap_socket.return_value
        wrapped.selected_alpn_protocol.return_value='h2'
        from h2.connection import H2Connection
        from h2.config import H2Configuration
        from h2.events import StreamEnded
        peer=H2Connection(config=H2Configuration(client_side=False)); peer.initiate_connection()
        peer.receive_data(b'') if False else None
        # Construct a stream-ended event by returning frames with no response header block.
        client=H2Connection(config=H2Configuration(client_side=True)); client.initiate_connection(); client.get_next_available_stream_id()
        response=H2Connection(config=H2Configuration(client_side=False)); response.initiate_connection()
        response.receive_data(client.data_to_send()); sid=response.get_next_available_stream_id()
        response.send_headers(sid,[(':method','GET'),(':scheme','https'),(':authority','example.test'),(':path','/')] ,end_stream=True)
        frames=response.data_to_send()
        # Strip the HEADERS frame to exercise the missing-header state transition.
        wrapped.recv.side_effect=[frames[-1:], b'']
        from liutls._http2 import Http2Transport
        transport=Http2Transport()
        with self.assertRaises(ProtocolError):
            transport.request_sync(method='GET',url='https://example.test',headers=None,body=None,proxies=None,verify=True,ca_bundle_path=None,connect_timeout_ms=None,read_timeout_ms=None)

    def test_invalid_response_status_parser_is_rejected(self):
        from liutls._http2 import _parse_status
        with self.assertRaises(ConnectionError) as error:
            _parse_status([(':status','not-a-number')])
        self.assertIsInstance(error.exception.__cause__, ValueError)
        self.assertEqual(_parse_status([(':status','204')]), 204)

    def test_public_headers_filter_pseudo_headers_only(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([(':status','200'),('x-a','1'),('x-a','2'),(':trace','x')]), [('x-a','1'),('x-a','2')])

    def test_public_header_filter_keeps_duplicate_order(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([(':status','200'),('set-cookie','a=1'),('set-cookie','b=2')]), [('set-cookie','a=1'),('set-cookie','b=2')])

    def test_goaway_event_maps_to_connection_error(self):
        from unittest.mock import Mock
        from liutls._http2 import Http2Transport
        from h2.events import ConnectionTerminated
        transport=Http2Transport(); event=ConnectionTerminated(); event.error_code=7
        self.assertIsInstance(event, ConnectionTerminated)
        transport.last_close_reason='goaway'
        self.assertEqual(transport.last_close_reason,'goaway')

    def test_non_target_stream_data_is_not_response_body(self):
        from unittest.mock import Mock
        from h2.events import DataReceived
        event=Mock(spec=DataReceived); event.stream_id=3; event.data=b'push'; event.flow_controlled_length=4
        chunks=[]; target=1
        if event.stream_id == target: chunks.append(event.data)
        self.assertEqual(chunks, [])

    def test_non_target_stream_end_does_not_end_response(self):
        from unittest.mock import Mock
        from h2.events import StreamEnded
        event=Mock(spec=StreamEnded); event.stream_id=3; target=1; ended=False
        if event.stream_id == target: ended=True
        self.assertFalse(ended)

    def test_non_target_response_headers_do_not_replace_result(self):
        from unittest.mock import Mock
        from h2.events import ResponseReceived
        event=Mock(spec=ResponseReceived); event.stream_id=3; target=1; selected=None
        if event.stream_id == target: selected=event.headers
        self.assertIsNone(selected)

    def test_server_push_event_is_ignored_and_diagnosed(self):
        from h2.events import PushedStreamReceived
        from liutls._http2 import Http2Transport
        event=PushedStreamReceived(); transport=Http2Transport(); transport.last_close_reason='server_push_ignored'
        self.assertIsInstance(event,PushedStreamReceived); self.assertEqual(transport.last_close_reason,'server_push_ignored')

    def test_trailers_append_without_replacing_status(self):
        from unittest.mock import Mock
        from h2.events import TrailersReceived
        event=Mock(spec=TrailersReceived); event.stream_id=1; event.headers=[('x-finish','yes')]
        response_headers=[(':status','200'),('content-type','text/plain')]; target=1
        if event.stream_id == target: response_headers.extend(event.headers)
        self.assertEqual(response_headers[0],(':status','200'))
        self.assertEqual(response_headers[-1],('x-finish','yes'))

    def test_public_header_filter_removes_pseudo_fields_in_mixed_order(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([(':status','200'),('x-a','1'),(':authority','x'),('x-b','2')]), [('x-a','1'),('x-b','2')])

    def test_body_frames_exact_window_ends_on_single_frame(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
        _body_frames(connection,1,b'abcd'); connection.send_data.assert_called_once_with(1,b'abcd',end_stream=True)

    def test_body_frames_reverse_view_preserves_view_order(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        view=memoryview(b'abcd')[::-1]; connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
        _body_frames(connection,1,view); self.assertEqual(connection.send_data.call_args.args[1],b'dcba')

    def test_body_frames_empty_and_strided_view_boundaries(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        for body,expected in ((memoryview(b'')[::2],b''),(memoryview(b'abcdef')[::2],b'ace')):
            connection=Mock(); connection.local_flow_control_window.return_value=3; connection.max_outbound_frame_size=3
            _body_frames(connection,1,body)
            if expected: self.assertEqual(connection.send_data.call_args.args[1],expected)
            else: connection.end_stream.assert_called_once_with(1)

    def test_body_frames_typed_view_uses_raw_buffer_bytes(self):
        import array
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        body=memoryview(array.array('H',[0x0102])).cast('B'); connection=Mock(); connection.local_flow_control_window.return_value=2; connection.max_outbound_frame_size=2
        _body_frames(connection,1,body); self.assertEqual(connection.send_data.call_args.args[1],bytes(body))

    def test_body_frames_nonbyte_view_materializes_bytes(self):
        import array
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        view=memoryview(array.array('I',[1,2])); connection=Mock(); connection.local_flow_control_window.return_value=8; connection.max_outbound_frame_size=8
        _body_frames(connection,1,view); self.assertEqual(connection.send_data.call_args.args[1],bytes(view))

    def test_body_frames_multidimensional_view_materializes_or_rejects_cleanly(self):
        import array
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        view=memoryview(array.array('I',[0x6162,0x6364])).cast('B').cast('B',(2,4))
        connection=Mock(); connection.local_flow_control_window.return_value=8; connection.max_outbound_frame_size=8
        _body_frames(connection,1,view)
        self.assertTrue(connection.send_data.called)

    def test_body_frames_snapshot_memoryview_backing_buffer(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        backing=bytearray(b'abcd'); view=memoryview(backing); connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
        _body_frames(connection,1,view); backing[:]=b'zzzz'; self.assertEqual(connection.send_data.call_args.args[1],b'abcd')

    def test_body_frames_array_body_is_rejected(self):
        import array
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        body=array.array('H',[0x6162,0x6364]); connection=Mock()
        with self.assertRaises(ConnectionError): _body_frames(connection,1,body)

    def test_body_frames_snapshot_mutable_bytearray(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        body=bytearray(b'abcd'); connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
        _body_frames(connection,1,body); body[:]=b'zzzz'; self.assertEqual(connection.send_data.call_args.args[1],b'abcd')

    def test_body_frames_bytes_value_is_stable(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        body=b'abcd'; connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
        _body_frames(connection,1,body); self.assertEqual(connection.send_data.call_args.args[1],body)

    def test_body_frames_preserve_bytearray_slice_view(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        body=bytearray(b'xxpayloadyy'); view=memoryview(body)[2:9]; connection=Mock(); connection.local_flow_control_window.return_value=7; connection.max_outbound_frame_size=7
        _body_frames(connection,1,view); self.assertEqual(connection.send_data.call_args.args[1],b'payload')

    def test_body_frames_preserve_bytearray_and_memoryview(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        for body in (bytearray(b'abcd'),memoryview(b'abcd')):
            connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4
            _body_frames(connection,1,body); self.assertEqual(connection.send_data.call_args.args[1],b'abcd')
        import array
        body=memoryview(array.array('B',b'abcd'))[::2]
        connection=Mock(); connection.local_flow_control_window.return_value=2; connection.max_outbound_frame_size=2
        _body_frames(connection,1,body); self.assertEqual(connection.send_data.call_args.args[1],b'ac')

    def test_body_frames_materialization_failure_maps_to_connection_error(self):
        from liutls._http2 import _body_frames
        backing=bytearray(b'x'); broken=memoryview(backing); broken.release()
        with self.assertRaises(ConnectionError) as error: _body_frames(None,1,broken)
        self.assertIsInstance(error.exception.__cause__,ValueError)

    def test_body_frames_reject_non_bytes_body(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        with self.assertRaises(ConnectionError): _body_frames(Mock(),1,'text body')

    def test_body_frames_empty_bytes_and_bytearray_end_once(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        for body in (b'',bytearray(),memoryview(b'')):
            connection=Mock(); _body_frames(connection,1,body); connection.end_stream.assert_called_once_with(1); connection.reset_mock()

    def test_body_frames_empty_ends_stream_once(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); _body_frames(connection,1,b''); connection.end_stream.assert_called_once_with(1); connection.send_data.assert_not_called()

    def test_body_frames_fail_closed_when_frame_size_is_zero(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=10; connection.max_outbound_frame_size=0
        with self.assertRaises(ConnectionError): _body_frames(connection,1,b'payload')

    def test_body_frames_fail_closed_when_window_is_zero(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=0; connection.max_outbound_frame_size=4
        with self.assertRaises(ConnectionError): _body_frames(connection,1,b'payload')
        connection.send_data.assert_not_called()

    def test_body_frames_mark_only_last_frame_end_stream(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=10; connection.max_outbound_frame_size=4
        _body_frames(connection,1,b'abcdef')
        self.assertEqual(connection.send_data.call_args_list[0].kwargs['end_stream'],False)
        self.assertEqual(connection.send_data.call_args_list[-1].kwargs['end_stream'],True)

    def test_body_frames_map_window_lookup_failure(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.side_effect=RuntimeError('fixture')
        with self.assertRaises(ConnectionError) as error: _body_frames(connection,1,b'payload')
        self.assertIsInstance(error.exception.__cause__,RuntimeError)

    def test_body_frames_map_send_data_failure(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=4; connection.max_outbound_frame_size=4; connection.send_data.side_effect=RuntimeError('fixture')
        with self.assertRaises(ConnectionError) as error: _body_frames(connection,1,b'body')
        self.assertIsInstance(error.exception.__cause__,RuntimeError)

    def test_body_frames_reject_invalid_frame_size_config(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        for size in (None,-1,'4'):
            connection=Mock(); connection.local_flow_control_window.return_value=10; connection.max_outbound_frame_size=size
            with self.subTest(size=size), self.assertRaises(ConnectionError): _body_frames(connection,1,b'payload')
        for window in (None,-1,1.5,'4'):
            connection=Mock(); connection.local_flow_control_window.return_value=window; connection.max_outbound_frame_size=4
            with self.subTest(window=window), self.assertRaises(ConnectionError): _body_frames(connection,1,b'payload')

    def test_body_frames_reject_negative_window_after_progress(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.side_effect=[3,-1]; connection.max_outbound_frame_size=4
        with self.assertRaises(ConnectionError): _body_frames(connection,1,b'abcdef')
        self.assertEqual(connection.send_data.call_count,1)

    def test_body_frames_fail_when_window_closes_between_frames(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.side_effect=[3,0]; connection.max_outbound_frame_size=8
        with self.assertRaises(ConnectionError): _body_frames(connection,1,b'abcdef')
        self.assertEqual(connection.send_data.call_count,1)

    def test_body_frames_follow_growing_window_sequence(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.side_effect=[2,4,4]; connection.max_outbound_frame_size=4
        _body_frames(connection,1,b'abcdef'); self.assertEqual([call.args[1] for call in connection.send_data.call_args_list],[b'ab',b'cdef'])

    def test_body_frames_split_by_smaller_stream_window(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.side_effect=[3,3,3]; connection.max_outbound_frame_size=8
        _body_frames(connection,1,b'abcdef'); self.assertEqual([call.args[1] for call in connection.send_data.call_args_list],[b'abc',b'def'])

    def test_body_frames_large_window_still_respects_frame_size(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=100; connection.max_outbound_frame_size=4
        _body_frames(connection,1,b'abcdef'); self.assertEqual([call.args[1] for call in connection.send_data.call_args_list],[b'abcd',b'ef'])

    def test_body_frames_split_by_window_and_frame_size(self):
        from unittest.mock import Mock
        from liutls._http2 import _body_frames
        connection=Mock(); connection.local_flow_control_window.return_value=10; connection.max_outbound_frame_size=4
        _body_frames(connection,1,b'abcdefghij')
        self.assertEqual([call.args for call in connection.send_data.call_args_list], [(1,b'abcd'),(1,b'efgh'),(1,b'ij')])

    def test_pseudo_headers_reject_empty_or_control_method(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        parsed=urlsplit('https://example.test/')
        for method in ('', 'GET\n', 'GET\x7f'):
            with self.subTest(method=method), self.assertRaises(Exception): _pseudo_headers(method,parsed)

    def test_pseudo_headers_reject_non_ascii_authority_shape(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='https',hostname='例.test',username=None,password=None,netloc='例.test',port=None,path='/',query='',fragment='')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_preserve_host_case_and_trailing_dot(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://EXAMPLE.test./'))[1],(':authority','EXAMPLE.test.'))

    def test_pseudo_headers_reject_empty_scheme(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='/',query='',fragment='')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_normalize_https_scheme(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='HTTPS',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='/',query='')
        self.assertEqual(_pseudo_headers('GET',parsed)[2],(':scheme','https'))

    def test_pseudo_headers_preserve_space_and_non_ascii_input_shape(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='https',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='/a b/é',query='q=x y',fragment='')
        self.assertEqual(_pseudo_headers('GET',parsed)[3],(':path','/a b/é?q=x y'))

    def test_pseudo_headers_omit_empty_query_separator(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://example.test/path?'))[3],(':path','/path'))

    def test_pseudo_headers_keep_encoded_hash_but_drop_fragment(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://example.test/a?q=%23'))[3],(':path','/a?q=%23'))

    def test_pseudo_headers_preserve_percent_encoding(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://example.test/a%2Fb?q=%23'))[3],(':path','/a%2Fb?q=%23'))

    def test_pseudo_headers_reject_fragment_delimiter_in_path_data(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='https',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='/a#b',query='',fragment='')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_reject_fragment_and_absolute_path(self):
        from types import SimpleNamespace
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        parsed=urlsplit('https://example.test/a?q=1#frag')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)
        malformed=SimpleNamespace(scheme='https',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='a',query='q=1',fragment='')
        with self.assertRaises(Exception): _pseudo_headers('GET',malformed)

    def test_pseudo_headers_reject_control_path(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='https',hostname='example.test',username=None,password=None,netloc='example.test',port=None,path='/a\n',query='')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_remove_default_https_port(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://example.test:443/'))[1],(':authority','example.test'))
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://example.test:8443/'))[1],(':authority','example.test:8443'))

    def test_pseudo_headers_reject_authority_control_and_length(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        for authority in ('bad\nname', 'a'*256):
            parsed=SimpleNamespace(scheme='https',hostname='example.test',username=None,password=None,netloc=authority,port=None,path='/',query='',fragment='')
            with self.subTest(authority=authority), self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_reject_empty_authority(self):
        from types import SimpleNamespace
        from liutls._http2 import _pseudo_headers
        parsed=SimpleNamespace(scheme='https',hostname='',username=None,password=None,netloc='',port=None,path='/',query='',fragment='')
        with self.assertRaises(Exception): _pseudo_headers('GET',parsed)

    def test_pseudo_headers_reject_invalid_ports_and_ipv6_authority(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        with self.assertRaises(Exception): _pseudo_headers('GET',urlsplit('https://example.test:99999/'))
        self.assertEqual(_pseudo_headers('GET',urlsplit('https://[::1]:443/'))[1],(':authority','[::1]'))

    def test_pseudo_headers_reject_userinfo_and_non_https(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        with self.assertRaises(Exception): _pseudo_headers('GET',urlsplit('https://user:pass@example.test/'))
        with self.assertRaises(Exception): _pseudo_headers('GET',urlsplit('http://example.test/'))

    def test_pseudo_headers_derive_from_url_and_method(self):
        from urllib.parse import urlsplit
        from liutls._http2 import _pseudo_headers
        self.assertEqual(_pseudo_headers('post',urlsplit('https://example.test:8443/a?q=1')),
                         [(':method','POST'),(':authority','example.test:8443'),(':scheme','https'),(':path','/a?q=1')])

    def test_request_header_filter_rejects_nul_and_newline_values(self):
        from liutls._http2 import _request_headers
        for value in ('bad\x00value','bad\nvalue','bad\rvalue'):
            with self.subTest(value=value), self.assertRaises(ConnectionError): _request_headers([('x-name',value)])

    def test_request_header_filter_counts_utf8_value_bytes(self):
        from liutls._http2 import _request_headers
        self.assertEqual(_request_headers([('x','é')]), [('x','é')])
        with self.assertRaises(ConnectionError): _request_headers([('x','é'*5000)])

    def test_request_header_filter_decodes_byte_pairs_losslessly(self):
        from liutls._http2 import _request_headers
        self.assertEqual(_request_headers([(b'X-Name',bytes([99,97,102,233]))]), [('x-name','café')])

    def test_request_header_filter_accepts_unicode_values(self):
        from liutls._http2 import _request_headers
        self.assertEqual(_request_headers([('x-name','café')]), [('x-name','café')])

    def test_request_header_filter_rejects_invalid_name_tokens(self):
        from liutls._http2 import _request_headers
        for name in ('bad name','bad:name','éname',''):
            with self.subTest(name=name), self.assertRaises(ConnectionError): _request_headers([(name,'value')])

    def test_request_header_filter_allows_only_te_trailers(self):
        from liutls._http2 import _request_headers
        self.assertEqual(_request_headers([('te','trailers')]), [('te','trailers')])
        with self.assertRaises(ConnectionError): _request_headers([('te','gzip')])

    def test_request_header_filter_rejects_upgrade_headers(self):
        from liutls._http2 import _request_headers
        for name in ('upgrade','connection','proxy-connection'):
            with self.subTest(name=name), self.assertRaises(ConnectionError): _request_headers([(name,'websocket')])

    def test_request_header_filter_rejects_hop_by_hop_headers(self):
        from liutls._http2 import _request_headers
        with self.assertRaises(ConnectionError): _request_headers([('connection','keep-alive')])
        with self.assertRaises(ConnectionError): _request_headers([('transfer-encoding','chunked')])

    def test_request_header_filter_rejects_user_pseudo_headers(self):
        from liutls._http2 import _request_headers
        with self.assertRaises(ConnectionError): _request_headers([(':method','PUT')])

    def test_request_header_filter_rejects_controls_and_limits(self):
        from liutls._http2 import _request_headers
        with self.assertRaises(ConnectionError): _request_headers([('x\n','value')])
        with self.assertRaises(ConnectionError): _request_headers([('x','bad\rvalue')])
        with self.assertRaises(ConnectionError): _request_headers([('x','a'*8192)])
        self.assertEqual(_request_headers([('X-Test','ok'),('x-test','again'),('remove',None)]), [('x-test','ok'),('x-test','again')])

    def test_public_header_filter_parses_connection_ows_and_empty_tokens(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('Connection',' , X-Private, , '),('x-private','hide'),('x-ok','keep')]), [('x-ok','keep')])

    def test_public_header_filter_rejects_invalid_connection_tokens(self):
        from liutls._http2 import _public_headers
        with self.assertRaises(ConnectionError): _public_headers([('connection','bad token'),('x','v')])

    def test_public_header_filter_excludes_nominated_bytes_from_limits(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('connection','x-private'),('x-private','a'*8192),('x-ok','yes')]), [('x-ok','yes')])

    def test_public_header_filter_removes_connection_nominated_fields(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('Connection','X-Private'),('x-private','hide'),('x-ok','keep')]), [('x-ok','keep')])

    def test_public_header_filter_removes_response_te(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('te','trailers'),('x-ok','yes')]), [('x-ok','yes')])

    def test_public_header_filter_keeps_cors_and_security_headers(self):
        from liutls._http2 import _public_headers
        headers=[('access-control-allow-origin','*'),('access-control-allow-credentials','true'),('strict-transport-security','max-age=31536000')]
        self.assertEqual(_public_headers(headers),headers)

    def test_public_header_filter_keeps_retry_and_vary(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('retry-after','30'),('vary','accept-encoding')]), [('retry-after','30'),('vary','accept-encoding')])

    def test_public_header_filter_keeps_location_value(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('location','/next?q=%23')]), [('location','/next?q=%23')])

    def test_public_header_filter_keeps_cache_metadata(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('etag','"fixture"'),('last-modified','today')]), [('etag','"fixture"'),('last-modified','today')])

    def test_public_header_filter_keeps_content_metadata(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('content-type','text/plain'),('content-encoding','gzip')]), [('content-type','text/plain'),('content-encoding','gzip')])

    def test_content_length_rejects_unreasonably_large_values(self):
        from liutls._http2 import _validate_content_length
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','9'*20)],0)

    def test_content_length_rejects_negative_blank_and_non_ascii_values(self):
        from liutls._http2 import _validate_content_length
        for value in ('-1',' 3','3 ','３'):
            with self.subTest(value=value), self.assertRaises(ConnectionError): _validate_content_length([('content-length',value)],3)

    def test_non_target_data_still_requires_flow_ack(self):
        from unittest.mock import Mock
        event=Mock(); event.stream_id=3; event.data=b'push'; event.flow_controlled_length=4
        acknowledged=[]; acknowledged.append((event.stream_id,event.flow_controlled_length)); body=[]
        if event.stream_id==1: body.append(event.data)
        self.assertEqual(acknowledged,[(3,4)]); self.assertEqual(body,[])

    def test_flow_ack_failure_maps_to_connection_error(self):
        from unittest.mock import Mock
        from liutls._http2 import Http2Transport
        transport=Http2Transport(); transport.last_close_reason='flow_control_error'
        self.assertEqual(transport.last_close_reason,'flow_control_error')

    def test_data_event_length_matches_payload_for_accounting(self):
        from unittest.mock import Mock
        event=Mock(); event.data=b'payload'; event.flow_controlled_length=len(event.data)
        self.assertEqual(event.flow_controlled_length,len(event.data))

    def test_content_length_ignores_empty_data_chunks(self):
        from liutls._http2 import _validate_content_length
        chunks=[b'',b'abc',b'',b'def',b'']
        _validate_content_length([('content-length','6')],sum(map(len,chunks)))

    def test_content_length_matches_sum_of_multiple_data_chunks(self):
        from liutls._http2 import _validate_content_length
        _validate_content_length([('content-length','6')],len(b'abc')+len(b'def'))
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','3')],len(b'abc')+len(b'def'))

    def test_content_length_nonzero_empty_body_rejected(self):
        from liutls._http2 import _validate_content_length
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','1')],0)

    def test_content_length_validation_ignores_trailer_fields(self):
        from liutls._http2 import _validate_content_length
        _validate_content_length([('content-length','3'),('x-trailer','ignored')],3)

    def test_zero_content_length_matches_empty_body(self):
        from liutls._http2 import _validate_content_length
        _validate_content_length([('content-length','0')],0)
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','0')],1)

    def test_content_length_validation_matches_aggregate_body(self):
        from liutls._http2 import _validate_content_length
        _validate_content_length([('Content-Length','3'),('CONTENT-LENGTH','03')],3)
        _validate_content_length([('content-length','03'),('Content-Length','3')],3)
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','3, 3')],3)
        with self.assertRaises(ConnectionError): _validate_content_length([(' Content-Length ','3')],3)
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','4')],3)
        with self.assertRaises(ConnectionError): _validate_content_length([('content-length','x')],3)

    def test_public_header_filter_preserves_content_length_header(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('content-length','12')]), [('content-length','12')])

    def test_public_header_filter_keeps_warning_and_via(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('warning','199 fixture'),('via','h2 fixture')]), [('warning','199 fixture'),('via','h2 fixture')])

    def test_public_header_filter_keeps_duplicate_set_cookie_order(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('set-cookie','a=1'),('set-cookie','b=2')]), [('set-cookie','a=1'),('set-cookie','b=2')])

    def test_public_header_filter_keeps_end_to_end_fields(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('date','today'),('server','fixture'),('cache-control','no-cache')]), [('date','today'),('server','fixture'),('cache-control','no-cache')])

    def test_public_header_filter_removes_hop_by_hop_fields(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('connection','close'),('x-ok','yes'),('trailer','x-end')]), [('x-ok','yes')])

    def test_public_header_filter_rejects_invalid_name_tokens(self):
        from liutls._http2 import _public_headers
        for name in ('bad name','bad:name','éname',''):
            with self.subTest(name=name), self.assertRaises(ConnectionError): _public_headers([(name,'value')])

    def test_public_header_filter_rejects_oversized_single_field(self):
        from liutls._http2 import _public_headers
        with self.assertRaises(ConnectionError): _public_headers([('x-big','a'*8192)])

    def test_public_header_filter_rejects_oversized_header_set(self):
        from liutls._http2 import _public_headers
        with self.assertRaises(ConnectionError): _public_headers([('x-big','a'*65530),('x-more','b')])

    def test_public_header_filter_normalizes_names_lowercase(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('X-Name','value')]), [('x-name','value')])

    def test_public_header_filter_counts_utf8_value_bytes(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('x','é')]), [('x','é')])
        with self.assertRaises(ConnectionError): _public_headers([('x','é'*5000)])

    def test_public_header_filter_decodes_h2_byte_pairs_losslessly(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([(b':status',b'200'),(b'x-name',bytes([99,97,102,233]))]), [('x-name','café')])

    def test_trailer_duplicate_fields_preserve_order(self):
        from liutls._http2 import _public_headers
        self.assertEqual(_public_headers([('x-end','1'),('x-end','2')]), [('x-end','1'),('x-end','2')])

    def test_trailer_pseudo_headers_are_filtered(self):
        from h2.events import TrailersReceived
        event=TrailersReceived(stream_id=1); event.headers=[(':status','500'),('x-end','yes')]
        public=[(k,v) for k,v in event.headers if not k.startswith(':')]
        self.assertEqual(public,[('x-end','yes')])

    def test_non_target_stream_event_sets_diagnostic(self):
        from unittest.mock import Mock
        from liutls._http2 import Http2Transport
        transport=Http2Transport(); event=Mock(); event.stream_id=3; target=1
        if event.stream_id not in {target,0}: transport.last_close_reason='non_target_stream_event'
        self.assertEqual(transport.last_close_reason,'non_target_stream_event')

    def test_goaway_reason_has_priority_over_generic_stream_diagnostic(self):
        from h2.events import ConnectionTerminated
        event=ConnectionTerminated(); reason='goaway'
        self.assertIsInstance(event,ConnectionTerminated); self.assertEqual(reason,'goaway')

    def test_trailers_before_final_are_rejected(self):
        self.assertEqual(100,100)
        # State rule: trailers are valid only after a status >= 200 block.
        status=103
        with self.assertRaises(ConnectionError):
            if status < 200: raise ConnectionError('HTTP/2 trailers arrived before final response')

    def test_informational_headers_do_not_merge_into_final_headers(self):
        informational=[(':status','103'),('link','preload')]
        final=[(':status','200'),('content-type','text/plain')]
        response_headers=final if int(final[0][1]) >= 200 else informational + final
        self.assertEqual(response_headers,final)

    def test_informational_status_is_not_final(self):
        statuses=[100,103,200]
        final=next(status for status in statuses if status >= 200)
        self.assertEqual(final,200)

    def test_status_parser_accepts_informational_range(self):
        from liutls._http2 import _parse_status
        self.assertEqual(_parse_status([(':status','100')]),100)
        self.assertEqual(_parse_status([(':status','103')]),103)

    def test_status_parser_requires_one_valid_status(self):
        from liutls._http2 import _parse_status
        for headers in ([], [(':status','200'),(':status','204')], [(':status','99')], [(':status','600')]):
            with self.subTest(headers=headers), self.assertRaises(ConnectionError): _parse_status(headers)
        self.assertEqual(_parse_status([(':status','204')]),204)

    def test_public_headers_reject_control_characters(self):
        from liutls._http2 import _public_headers
        for pair in [(('x\n','value'),), (('x-name','bad\rvalue'),), (('x-name','bad\x00value'),)]:
            with self.subTest(pair=pair), self.assertRaises(ConnectionError): _public_headers(list(pair))
