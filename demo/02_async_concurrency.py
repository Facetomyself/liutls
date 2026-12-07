"""Demo 02: AsyncSession 异步高并发 + stream=True 背压流式下载。

运行方式:
    python3 demo/02_async_concurrency.py
"""

import asyncio
import time
import liutls


async def main() -> None:
    async with liutls.AsyncSession(
        impersonate="safari_26_macos",
        http_version="auto",
        timeout=(5.0, 15.0),
    ) as session:
        # 1. 异步高并发请求（同一连接池无锁 HTTP/2 多路复用）
        urls = [f"https://httpbin.org/get?idx={i}" for i in range(10)]
        t0 = time.perf_counter()
        responses = await asyncio.gather(*(session.get(url) for url in urls))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        ok_count = sum(1 for r in responses if r.status_code == 200)
        protos = sorted({r.http_version for r in responses})
        print(f"并发请求完成: {ok_count}/{len(urls)} 成功, 耗时 {elapsed_ms:.1f} ms, 协议={protos}")

        # 2. stream=True 异步流式下载（支持背压，内存占用恒定）
        async with await session.get(
            "https://httpbin.org/stream-bytes/65536",
            stream=True,
        ) as stream_resp:
            stream_resp.raise_for_status()
            chunks = 0
            total_bytes = 0
            async for chunk in stream_resp.aiter_content(chunk_size=16384):
                chunks += 1
                total_bytes += len(chunk)
            print(f"流式下载完成: {total_bytes} bytes ({chunks} chunks)")


if __name__ == "__main__":
    asyncio.run(main())
