use std::collections::HashMap;

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// HTTP cookie stored in a `Session` or returned by a `Response`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Cookie {
    pub name: String,
    pub value: String,
    #[serde(default)]
    pub domain: String,
    #[serde(default = "default_path")]
    pub path: String,
    #[serde(default)]
    pub secure: bool,
    #[serde(default)]
    pub http_only: bool,
    #[serde(default)]
    pub expires: Option<i64>,
    #[serde(default)]
    pub same_site: Option<String>,
    #[serde(default)]
    pub host_only: bool,
}

fn default_path() -> String {
    "/".to_string()
}

impl Cookie {
    pub fn new(name: impl Into<String>, value: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            value: value.into(),
            domain: String::new(),
            path: "/".to_string(),
            secure: false,
            http_only: false,
            expires: None,
            same_site: None,
            host_only: false,
        }
    }

    pub fn domain(mut self, domain: impl Into<String>) -> Self {
        self.domain = domain.into();
        self.host_only = !self.domain.is_empty() && !self.domain.starts_with('.');
        self
    }

    pub fn path(mut self, path: impl Into<String>) -> Self {
        self.path = path.into();
        self
    }

    pub fn secure(mut self, secure: bool) -> Self {
        self.secure = secure;
        self
    }
}

/// Negotiated TLS / QUIC cryptographic session diagnostics.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct TlsInfo {
    pub version: Option<String>,
    pub cipher: Option<String>,
    pub pq_group: Option<String>,
    #[serde(default)]
    pub resumed: bool,
    pub alpn: Option<String>,
    pub peer_cert_subject: Option<String>,
}

/// Response metadata (also used for redirect `history` hops).
#[derive(Debug, Clone, Deserialize)]
pub struct ResponseMeta {
    pub status_code: u16,
    pub reason: String,
    pub url: String,
    pub http_version: String,
    #[serde(default)]
    pub headers: Vec<(String, String)>,
    #[serde(default)]
    pub cookies: Vec<Cookie>,
    #[serde(default)]
    pub elapsed_ms: f64,
    #[serde(default)]
    pub history: Vec<ResponseMeta>,
    #[serde(default)]
    pub tls_info: Option<TlsInfo>,
    /// Process-unique id of the connection (equal ids: same connection).
    #[serde(default)]
    pub connection_id: Option<u64>,
    /// HTTP/2 or HTTP/3 stream id (`None` for HTTP/1.1).
    #[serde(default)]
    pub stream_id: Option<u64>,
    /// Body bytes as received (after removing chunked framing, before content decoding).
    #[serde(default)]
    pub encoded_body_size: u64,
    /// Body bytes after content decoding.
    #[serde(default)]
    pub decoded_body_size: u64,
}

/// Handshake metadata for an opened `WebSocket`.
#[derive(Debug, Clone, Deserialize)]
pub(crate) struct WsMeta {
    pub url: String,
    pub status_code: u16,
    #[serde(default)]
    pub headers: Vec<(String, String)>,
    #[serde(default)]
    pub subprotocol: Option<String>,
    #[serde(default)]
    pub tls_info: Option<TlsInfo>,
}

/// A received WebSocket frame.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WsMessage {
    Text(String),
    Binary(Vec<u8>),
    Ping(Vec<u8>),
    Pong(Vec<u8>),
}

impl WsMessage {
    pub fn as_text(&self) -> Option<&str> {
        match self {
            Self::Text(s) => Some(s.as_str()),
            _ => None,
        }
    }

    pub fn as_bytes(&self) -> &[u8] {
        match self {
            Self::Text(s) => s.as_bytes(),
            Self::Binary(b) | Self::Ping(b) | Self::Pong(b) => b.as_slice(),
        }
    }
}

#[derive(Debug, Default, Serialize)]
pub(crate) struct SessionConfigPayload {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub impersonate: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub profile_overrides: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub http_version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub verify: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ca_bundle_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_cert_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_key_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub proxies: Option<HashMap<String, String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub max_redirects: Option<usize>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub default_headers: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub connect_timeout_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub read_timeout_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub enable_dns_https_discovery: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub header_order: Option<Vec<String>>,
}

#[derive(Debug, Serialize)]
pub(crate) struct RequestOptionsPayload {
    pub method: String,
    pub url: String,
    pub headers: Vec<(String, Option<String>)>,
    pub cookies: Vec<Cookie>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub proxies: Option<HashMap<String, String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub connect_timeout_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub read_timeout_ms: Option<u64>,
    pub allow_redirects: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub max_redirects: Option<usize>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub verify: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ca_bundle_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_cert_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_key_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub impersonate: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub profile_overrides: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub http_version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub default_headers: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub header_mode: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub header_order: Option<Vec<String>>,
}

#[derive(Debug, Serialize)]
pub(crate) struct WsConnectOptionsPayload {
    pub url: String,
    pub headers: Vec<(String, Option<String>)>,
    pub cookies: Vec<Cookie>,
    pub subprotocols: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub origin: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub proxies: Option<HashMap<String, String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub connect_timeout_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub read_timeout_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub verify: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ca_bundle_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_cert_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client_key_path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub impersonate: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub profile_overrides: Option<Value>,
}
