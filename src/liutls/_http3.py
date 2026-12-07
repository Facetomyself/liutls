"""HTTP/3 transport capability boundary backed by optional aioquic."""
try:
    import aioquic  # noqa: F401
except ImportError:  # pragma: no cover
    aioquic = None


class Http3Transport:
    """Explicit HTTP/3 boundary; full QUIC stream scheduling remains isolated."""
    def __init__(self):
        self._closed = False

    def close(self):
        self._closed = True

    def _require(self):
        if aioquic is None:
            raise ImportError('HTTP/3 support requires the aioquic package')
        raise NotImplementedError('HTTP/3 QUIC adapter is pending')

    def request_sync(self, **kwargs):
        self._require()

    async def request_async(self, **kwargs):
        self._require()
