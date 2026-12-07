use std::fmt;

/// Unified error type returned by the `liutls` Rust SDK.
#[derive(Debug)]
pub enum Error {
    /// Failed to locate or load the precompiled `liutls` shared library.
    LibraryLoad(String),
    /// Proxy configuration, authentication, tunnel, or Zero-Leak Proxy Guard failure.
    Proxy(String),
    /// TLS / BoringSSL handshake, CA verification, or mTLS client certificate failure.
    Ssl(String),
    /// QUIC / HTTP/3 protocol error.
    Quic(String),
    /// WebSocket handshake, framing, or connection error.
    WebSocket(String),
    /// TCP/QUIC connect or TLS handshake timeout.
    ConnectTimeout(String),
    /// Waiting for response headers, body, or WebSocket frame timed out.
    ReadTimeout(String),
    /// Generic request timeout.
    Timeout(String),
    /// Underlying transport / network connection error.
    Connection(String),
    /// Redirect chain exceeded `max_redirects`.
    TooManyRedirects(String),
    /// Failed to decompress response body (`gzip`/`deflate`/`br`/`zstd`).
    ContentDecoding(String),
    /// HTTP status code >= 400 raised by `Response::raise_for_status()`.
    HttpStatus {
        status_code: u16,
        reason: String,
        url: String,
    },
    /// Invalid URL or scheme.
    InvalidUrl(String),
    /// Invalid HTTP header.
    InvalidHeader(String),
    /// JSON serialization or deserialization error.
    Json(serde_json::Error),
    /// Non-UTF-8 response text or string decoding error.
    Utf8(std::string::FromUtf8Error),
    /// Catch-all FFI or request error.
    Other(String),
}

impl Error {
    pub(crate) fn from_ffi_error(raw: String) -> Self {
        // Parse structured JSON error `{"kind": "...", "message": "..."}` if provided by the native library,
        // falling back to plain message string classification.
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(&raw) {
            if let (Some(kind), Some(msg)) = (
                v.get("kind").and_then(|k| k.as_str()),
                v.get("message").and_then(|m| m.as_str()),
            ) {
                return Self::from_kind(kind, msg.to_string());
            }
        }
        let lower = raw.to_ascii_lowercase();
        if lower.contains("proxy error") {
            Self::Proxy(raw)
        } else if lower.contains("ssl error") || lower.contains("certificate") {
            Self::Ssl(raw)
        } else if lower.contains("quic") {
            Self::Quic(raw)
        } else if lower.contains("websocket") {
            Self::WebSocket(raw)
        } else if lower.contains("connect timeout") {
            Self::ConnectTimeout(raw)
        } else if lower.contains("read timeout") {
            Self::ReadTimeout(raw)
        } else if lower.contains("timeout") {
            Self::Timeout(raw)
        } else if lower.contains("too many redirects") || lower.contains("exceeded") && lower.contains("redirects") {
            Self::TooManyRedirects(raw)
        } else if lower.contains("content decoding") {
            Self::ContentDecoding(raw)
        } else if lower.contains("invalid url") {
            Self::InvalidUrl(raw)
        } else if lower.contains("invalid header") {
            Self::InvalidHeader(raw)
        } else if lower.contains("connection error") {
            Self::Connection(raw)
        } else {
            Self::Other(raw)
        }
    }

    pub(crate) fn from_kind(kind: &str, message: String) -> Self {
        match kind {
            "proxy_error" => Self::Proxy(message),
            "ssl_error" => Self::Ssl(message),
            "quic_protocol_error" => Self::Quic(message),
            "websocket_error" => Self::WebSocket(message),
            "connect_timeout" => Self::ConnectTimeout(message),
            "read_timeout" => Self::ReadTimeout(message),
            "timeout" => Self::Timeout(message),
            "connection_error" => Self::Connection(message),
            "too_many_redirects" => Self::TooManyRedirects(message),
            "content_decoding_error" => Self::ContentDecoding(message),
            "invalid_url" => Self::InvalidUrl(message),
            "invalid_header" => Self::InvalidHeader(message),
            _ => Self::Other(message),
        }
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::LibraryLoad(m) => write!(f, "failed to load liutls native library: {m}"),
            Self::Proxy(m) => write!(f, "proxy error: {m}"),
            Self::Ssl(m) => write!(f, "SSL error: {m}"),
            Self::Quic(m) => write!(f, "QUIC protocol error: {m}"),
            Self::WebSocket(m) => write!(f, "WebSocket error: {m}"),
            Self::ConnectTimeout(m) => write!(f, "connect timeout: {m}"),
            Self::ReadTimeout(m) => write!(f, "read timeout: {m}"),
            Self::Timeout(m) => write!(f, "timeout: {m}"),
            Self::Connection(m) => write!(f, "connection error: {m}"),
            Self::TooManyRedirects(m) => write!(f, "too many redirects: {m}"),
            Self::ContentDecoding(m) => write!(f, "content decoding error: {m}"),
            Self::HttpStatus {
                status_code,
                reason,
                url,
            } => write!(f, "HTTP {status_code} {reason} for url: {url}"),
            Self::InvalidUrl(m) => write!(f, "invalid URL: {m}"),
            Self::InvalidHeader(m) => write!(f, "invalid header: {m}"),
            Self::Json(e) => write!(f, "JSON error: {e}"),
            Self::Utf8(e) => write!(f, "UTF-8 decode error: {e}"),
            Self::Other(m) => write!(f, "{m}"),
        }
    }
}

impl std::error::Error for Error {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Json(e) => Some(e),
            Self::Utf8(e) => Some(e),
            _ => None,
        }
    }
}

impl From<serde_json::Error> for Error {
    fn from(e: serde_json::Error) -> Self {
        Self::Json(e)
    }
}

impl From<std::string::FromUtf8Error> for Error {
    fn from(e: std::string::FromUtf8Error) -> Self {
        Self::Utf8(e)
    }
}

pub type Result<T> = std::result::Result<T, Error>;
