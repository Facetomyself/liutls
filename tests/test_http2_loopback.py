"""Opt-in HTTP/2 loopback server and client interoperability check."""
import os
from pathlib import Path
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import BaseHTTPRequestHandler, HTTPServer
import unittest

from liutls import Session


@unittest.skipUnless(os.environ.get('LIUTLS_LOOPBACK') == '1', 'set LIUTLS_LOOPBACK=1')
class Http2LoopbackTests(unittest.TestCase):
    def test_h2_tls_round_trip(self):
        try:
            import h2
        except ImportError:
            self.skipTest('h2 is unavailable')
        from h2.config import H2Configuration
        from h2.connection import H2Connection
        from h2.events import DataReceived, RequestReceived, StreamEnded, WindowUpdated
        with TemporaryDirectory(prefix='liutls-h2-') as folder:
            root=Path(folder); cert=root/'cert.pem'; key=root/'key.pem'; openssl=shutil.which('openssl')
            self.assertIsNotNone(openssl)
            subprocess.run([openssl,'req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=h2-loopback','-addext','subjectAltName=IP:127.0.0.1','-keyout',str(key),'-out',str(cert)],capture_output=True,check=True,timeout=15)
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(cert,key); context.set_alpn_protocols(['h2'])
            seen=[]; request_bodies=[]; paths={}
            class Handler(BaseHTTPRequestHandler):
                def handle(self):
                    stream=self.request; config=H2Configuration(client_side=False,header_encoding='utf-8'); conn=H2Connection(config=config); conn.initiate_connection(); stream.sendall(conn.data_to_send()); ended=False
                    while not ended:
                        data=stream.recv(65536)
                        if not data: break
                        for event in conn.receive_data(data):
                            if isinstance(event,RequestReceived): seen.append(dict(event.headers)); paths[event.stream_id]=dict(event.headers).get(':path',''); sid=event.stream_id
                            if isinstance(event,DataReceived): request_bodies.append(event.data); conn.acknowledge_received_data(event.flow_controlled_length,event.stream_id)
                            if isinstance(event,WindowUpdated) and event.stream_id == sid:
                                pass
                            if isinstance(event,StreamEnded):
                                payload=b'h2 fixture' if paths.get(event.stream_id,'').endswith('q=1') else b'x'*30000
                                conn.send_headers(sid,[(':status','200'),('content-type','text/plain')]);
                                offset=0
                                while offset < len(payload):
                                    allowance=min(conn.local_flow_control_window(sid),conn.max_outbound_frame_size,len(payload)-offset)
                                    if allowance <= 0: break
                                    offset += allowance
                                    conn.send_data(sid,payload[offset-allowance:offset],end_stream=offset==len(payload))
                                if offset==len(payload): ended=True
                        stream.sendall(conn.data_to_send())
                def log_message(self,*args): pass
            with HTTPServer(('127.0.0.1',0),Handler) as server:
                server.socket=context.wrap_socket(server.socket,server_side=True); worker=Thread(target=server.serve_forever,daemon=True); worker.start()
                try:
                    with Session(http_version='h2',trust_env=False,verify=cert) as client:
                        response=client.post(f'https://127.0.0.1:{server.server_port}/h2?q=1',data=b'payload',timeout=3)
                        streamed=client.get(f'https://127.0.0.1:{server.server_port}/h2?q=2',timeout=3,stream=True)
                        streamed_body=b''.join(streamed.iter_content(None)); streamed.close()
                    self.assertEqual((response.status_code,response.content,response.http_version),(200,b'h2 fixture','HTTP/2'))
                    self.assertEqual((streamed.status_code,streamed_body,streamed.http_version),(200,b'x'*30000,'HTTP/2'))
                    self.assertEqual([item[':path'] for item in seen],['/h2?q=1','/h2?q=2']); self.assertEqual(b''.join(request_bodies), b'payload')
                finally: server.shutdown(); worker.join(timeout=3)
