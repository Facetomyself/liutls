"""Public profile values and serialization, independent of transport."""
from dataclasses import asdict, dataclass, replace
from enum import Enum
from typing import Optional


class SafariPreset(str, Enum):
    SAFARI_17_5_MACOS = 'safari_17_5_macos'
    SAFARI_18_4_MACOS = 'safari_18_4_macos'
    SAFARI_18_4_IOS = 'safari_18_4_ios'
    SAFARI_26_MACOS = 'safari_26_macos'


DEFAULT_IMPERSONATE = SafariPreset.SAFARI_18_4_MACOS.value
_ALIASES = {
    'safari': DEFAULT_IMPERSONATE,
    'safari_17_5': SafariPreset.SAFARI_17_5_MACOS.value,
    'safari17_5': SafariPreset.SAFARI_17_5_MACOS.value,
    'safari_18_4': DEFAULT_IMPERSONATE,
    'safari18_4': DEFAULT_IMPERSONATE,
    'safari18_4_ios': SafariPreset.SAFARI_18_4_IOS.value,
    'safari_26': SafariPreset.SAFARI_26_MACOS.value,
    'safari26': SafariPreset.SAFARI_26_MACOS.value,
    **{member.value: member.value for member in SafariPreset},
}


def normalize_preset(preset):
    key = preset.value if isinstance(preset, SafariPreset) else str(preset).strip().lower()
    try:
        return _ALIASES[key]
    except KeyError:
        names = ', '.join(member.value for member in SafariPreset)
        raise ValueError(f'Unknown Safari preset {preset!r}. Expected one of: {names}') from None


class _Spec:
    def to_dict(self):
        return {key: value for key, value in asdict(self).items() if value is not None}


@dataclass(frozen=True)
class TlsSpec(_Spec):
    min_version: Optional[str] = None
    max_version: Optional[str] = None
    cipher_suites: Optional[list[str]] = None
    supported_groups: Optional[list[str]] = None
    key_share_groups: Optional[list[str]] = None
    extension_order: Optional[list[int]] = None
    sigalgs: Optional[list[str]] = None
    cert_compression: Optional[list[str]] = None
    grease: Optional[bool] = None
    permute_extensions: Optional[bool] = None
    enable_post_quantum: Optional[bool] = None
    alpn: Optional[list[str]] = None
    enable_ocsp_stapling: Optional[bool] = None
    enable_signed_cert_timestamps: Optional[bool] = None
    enable_session_tickets: Optional[bool] = None
    pre_shared_key_last: Optional[bool] = None


@dataclass(frozen=True)
class Http2Spec(_Spec):
    settings: Optional[list[tuple[int, int]]] = None
    initial_window_update: Optional[int] = None
    pseudo_header_order: Optional[list[str]] = None
    header_priority: Optional[str] = None
    rfc9218_priority_header: Optional[str] = None
    coalesce_preface: Optional[bool] = None
    max_frame_size: Optional[int] = None
    max_header_list_size: Optional[int] = None


@dataclass(frozen=True)
class Http3Spec(_Spec):
    quic_version: Optional[int] = None
    alpn: Optional[list[str]] = None
    initial_max_data: Optional[int] = None
    initial_max_stream_data_bidi_local: Optional[int] = None
    initial_max_stream_data_bidi_remote: Optional[int] = None
    initial_max_stream_data_uni: Optional[int] = None
    initial_max_streams_bidi: Optional[int] = None
    initial_max_streams_uni: Optional[int] = None
    max_idle_timeout_ms: Optional[int] = None
    max_udp_payload_size: Optional[int] = None
    active_connection_id_limit: Optional[int] = None
    grease_transport_parameter: Optional[bool] = None
    h3_settings: Optional[list[tuple[int, int]]] = None
    grease_h3_setting: Optional[bool] = None
    qpack_max_table_capacity: Optional[int] = None
    qpack_blocked_streams: Optional[int] = None
    max_field_section_size: Optional[int] = None
    pseudo_header_order: Optional[list[str]] = None


@dataclass(frozen=True)
class SafariProfile:
    preset: str = DEFAULT_IMPERSONATE
    tls: Optional[TlsSpec] = None
    http2: Optional[Http2Spec] = None
    http3: Optional[Http3Spec] = None
    header_mode: Optional[str] = None
    user_agent: Optional[str] = None

    def __post_init__(self):
        object.__setattr__(self, 'preset', normalize_preset(self.preset))
        if self.header_mode is not None:
            mode = self.header_mode.lower()
            if mode not in {'navigate', 'cors', 'xhr', 'auto'}:
                raise ValueError(f'Invalid header_mode {self.header_mode!r}')
            object.__setattr__(self, 'header_mode', mode)

    @classmethod
    def from_preset(cls, preset):
        return cls(preset=normalize_preset(preset))

    def override(self, *, tls=None, http2=None, http3=None, header_mode=None, user_agent=None):
        changes = {}
        for key, patch in (('tls', tls), ('http2', http2), ('http3', http3)):
            if patch is not None:
                base = getattr(self, key)
                changes[key] = patch if base is None else replace(base, **patch.to_dict())
        for key, value in (('header_mode', header_mode), ('user_agent', user_agent)):
            if value is not None:
                changes[key] = value
        return replace(self, **changes)

    def to_overrides_dict(self):
        result = {}
        for key in ('tls', 'http2', 'http3'):
            spec = getattr(self, key)
            if spec is not None and (fields := spec.to_dict()):
                result[key] = fields
        for key in ('header_mode', 'user_agent'):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        return result or None

    def to_dict(self):
        return {'preset': self.preset, **(self.to_overrides_dict() or {})}


def resolve_impersonate(impersonate):
    if isinstance(impersonate, SafariProfile):
        return impersonate.preset, impersonate.to_overrides_dict()
    return (DEFAULT_IMPERSONATE if impersonate is None else normalize_preset(impersonate)), None


__all__ = ['DEFAULT_IMPERSONATE', 'SafariPreset', 'TlsSpec', 'Http2Spec', 'Http3Spec',
           'SafariProfile', 'normalize_preset', 'resolve_impersonate']
