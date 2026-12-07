import asyncio
import unittest

from liutls import Response, StreamConsumedError
from test_buffered_response import core


class Stream:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.closed = 0

    def next_chunk(self):
        return next(self.chunks, None)

    async def anext_chunk(self):
        return self.next_chunk()

    def close(self):
        self.closed += 1


class StreamingTests(unittest.TestCase):
    def test_rechunk_and_single_use(self):
        stream = Stream([b'ab', b'', b'cdef', b'g'])
        response = Response.from_core(core(stream=stream))
        self.assertIs(response.raw, stream)
        self.assertEqual(list(response.iter_content(3)), [b'abc', b'def', b'g'])
        self.assertIsNone(response.raw)
        self.assertEqual(stream.closed, 1)
        with self.assertRaises(StreamConsumedError):
            response.iter_content()
        with self.assertRaisesRegex(RuntimeError, 'already consumed'):
            _ = response.content

    def test_incremental_decode_and_early_close(self):
        stream = Stream([b'caf\xc3', b'\xa9\n', b'more\n'])
        response = Response.from_core(core(stream=stream))
        lines = response.iter_lines(2, decode_unicode=True)
        self.assertEqual(next(lines), 'café')
        lines.close()
        response.close()
        self.assertEqual(stream.closed, 1)

    def test_buffering_is_replayable(self):
        stream = Stream([b'one', b'two'])
        response = Response.from_core(core(stream=stream))
        self.assertEqual(response.content, b'onetwo')
        self.assertEqual(list(response.iter_content(3)), [b'one', b'two'])
        self.assertEqual(stream.closed, 1)


class AsyncStreamingTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_buffering_and_lines(self):
        stream = Stream([b'foo|', b'bar|baz'])
        response = Response.from_core(core(stream=stream))
        self.assertEqual(await response.aread(), b'foo|bar|baz')
        self.assertEqual([line async for line in response.aiter_lines(3, delimiter=b'|')], [b'foo', b'bar', b'baz'])
        self.assertEqual(stream.closed, 1)

    async def test_cancel_releases_stream_and_callback(self):
        started = asyncio.Event()

        class PendingStream(Stream):
            async def anext_chunk(self):
                started.set()
                await asyncio.Future()

        stream = PendingStream([])
        closed = []
        response = Response.from_core(core(stream=stream), close_callback=lambda: closed.append(True))
        task = asyncio.create_task(response.aread())
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await response.aclose()
        self.assertEqual((stream.closed, closed), (1, [True]))
        self.assertIsNone(response.raw)
