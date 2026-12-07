"""Demo 05: Safari TLS WebSocket (ws:// 与 wss://) 同步与异步通信。

运行方式:
    python3 demo/05_websocket.py
"""

import asyncio
import json
import os
import liutls


WS_ECHO_URL = os.environ.get("DEMO_WS_URL", "wss://echo.websocket.events")


def sync_demo() -> None:
    print(f"=== 同步 WebSocket ({WS_ECHO_URL}) ===")
    with liutls.Session(
        impersonate="safari_26_macos",
        timeout=(5.0, 15.0),
    ) as s:
        with s.ws_connect(WS_ECHO_URL) as ws:
            print("Status  :", ws.status_code)
            print("TLS Info:", ws.tls_info)

            ws.send_str("hello from liutls sync websocket")
            # 部分公共 echo 服务连接后会先推一条欢迎消息，连续读取至回显
            for _ in range(3):
                msg = ws.recv(timeout=5.0)
                print("Recv    :", repr(msg))
                if msg == "hello from liutls sync websocket":
                    break

            ws.send_json({"client": "liutls", "mode": "sync"})
            echoed = ws.recv(timeout=5.0)
            print("JSON    :", echoed)
            ws.ping(b"ping-sync")


async def async_demo() -> None:
    print(f"\n=== 异步 AsyncWebSocket ({WS_ECHO_URL}) ===")
    async with liutls.AsyncSession(
        impersonate="safari_26_macos",
        timeout=(5.0, 15.0),
    ) as s:
        async with s.ws_connect(WS_ECHO_URL) as ws:
            print("Status  :", ws.status_code)
            print("TLS Info:", ws.tls_info)

            payload = {"client": "liutls", "mode": "async"}
            await ws.send_json(payload)
            for _ in range(3):
                msg = await ws.recv(timeout=5.0)
                print("Recv    :", repr(msg))
                if isinstance(msg, str) and "liutls" in msg:
                    assert json.loads(msg) == payload
                    break

            await ws.send_bytes(b"\x00\x01\x02liutls")
            bin_msg = await ws.recv(timeout=5.0)
            print("Binary  :", repr(bin_msg))
            await ws.ping(b"ping-async")


def main() -> None:
    sync_demo()
    asyncio.run(async_demo())


if __name__ == "__main__":
    main()
