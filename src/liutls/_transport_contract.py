"""Typed transport boundary reconstructed from the pinned native stub."""
from dataclasses import dataclass
from typing import Any, Optional, Protocol, Sequence


@dataclass(frozen=True)
class CoreCookie:
    name: str
    value: str
    domain: str = ''
    path: str = '/'
    secure: bool = False
    http_only: bool = False
    expires: Optional[int] = None
    same_site: Optional[str] = None


@dataclass(frozen=True)
class CoreTlsInfo:
    version: Optional[str] = None
    cipher: Optional[str] = None
    pq_group: Optional[str] = None
    resumed: bool = False
    alpn: Optional[str] = None
    peer_cert_subject: Optional[str] = None


class CoreBodyStream(Protocol):
    def next_chunk(self) -> Optional[bytes]: ...
    async def anext_chunk(self) -> Optional[bytes]: ...
    def close(self) -> None: ...


class CoreResponse(Protocol):
    status_code: int
    reason: str
    url: str
    http_version: str
    headers: list[tuple[str, str]]
    cookies: list[CoreCookie]
    elapsed_ms: float
    content: Optional[bytes]
    stream: Optional[CoreBodyStream]

    def close(self) -> None: ...


class CoreSession(Protocol):
    def request_sync(self, **kwargs: Any) -> CoreResponse: ...
    async def request_async(self, **kwargs: Any) -> CoreResponse: ...
    def get_cookies(self) -> list[CoreCookie]: ...
    def set_cookies(self, cookies: Sequence[CoreCookie]) -> None: ...
    def clear_cookies(self) -> None: ...
    def close(self) -> None: ...
