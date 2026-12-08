//! Safe, idiomatic Rust SDK for `liutls` — Safari TLS / HTTP/2 / HTTP/3 / mTLS / WebSocket
//! client backed by the precompiled native `libliutls` shared library.
//!
//! - Blocking [`RequestBuilder::send`] and runtime-agnostic async [`RequestBuilder::send_async`]
//!   (works with tokio, async-std, smol, ...; dropping the future cancels the request).
//! - [`RequestBuilder::header_mode`] picks the kind of request (`navigate`, `iframe`, `cors`,
//!   `script`, `module`, `style`, `image`, `font`, `beacon`), whose Safari headers are sent in
//!   real WebKit on-wire order; [`RequestBuilder::header_order`] sets an exact order.
//! - [`Response`] reports `connection_id` / `stream_id` and `encoded_body_size` /
//!   `decoded_body_size`.
//!
//! ```no_run
//! # async fn demo() -> liutls::Result<()> {
//! let session = liutls::Session::builder().impersonate("safari_26_macos").build()?;
//! let page = "https://example.com/";
//! let doc = session.get(page).send_async().await?;
//! let js = session
//!     .get("https://example.com/app.js")
//!     .header_mode("script")
//!     .header("Referer", page)
//!     .send_async()
//!     .await?;
//! assert_eq!(doc.connection_id, js.connection_id);
//! # Ok(())
//! # }
//! ```

mod async_request;
pub mod error;
mod ffi;
pub mod types;

use std::collections::HashMap;
use std::ffi::CStr;
use std::path::Path;
use std::ptr;
use std::slice;
use std::sync::Arc;
use std::time::Duration;

use serde::de::DeserializeOwned;
use serde::Serialize;
use serde_json::Value;

pub use crate::async_request::ResponseFuture;
pub use crate::error::{Error, Result};
use crate::ffi::{
    api, take_err, take_owned_string, to_cstring, LiutlsResponse, LiutlsSession, LiutlsWebSocket,
};
pub use crate::types::{Cookie, ResponseMeta, TlsInfo, WsMessage};
use crate::types::{
    RequestOptionsPayload, SessionConfigPayload, WsConnectOptionsPayload, WsMeta,
};

const WS_OPCODE_TEXT: u8 = 1;
const WS_OPCODE_BINARY: u8 = 2;
const WS_OPCODE_PING: u8 = 9;
const WS_OPCODE_PONG: u8 = 10;

/// Returns the version string of the loaded native `liutls` shared library.
pub fn version() -> Result<String> {
    let a = api()?;
    let ptr = unsafe { (a.version)() };
    if ptr.is_null() {
        return Ok(env!("CARGO_PKG_VERSION").to_string());
    }
    Ok(unsafe { CStr::from_ptr(ptr) }.to_string_lossy().into_owned())
}

/// Returns the list of built-in Safari fingerprint presets supported by the native library.
pub fn list_presets() -> Result<Vec<String>> {
    let a = api()?;
    let ptr = unsafe { (a.list_presets_json)() };
    let json = unsafe { take_owned_string(a, ptr) }
        .ok_or_else(|| Error::Other("liutls_list_presets_json returned NULL".to_string()))?;
    Ok(serde_json::from_str(&json)?)
}

/// Sends a one-shot HTTP `GET` request using a temporary default Safari `Session`.
pub fn get(url: impl Into<String>) -> Result<Response> {
    Session::new()?.get(url).send()
}

/// Creates a one-shot HTTP `POST` request builder backed by a temporary Safari `Session`.
pub fn post(url: impl Into<String>) -> OwnedRequestBuilder {
    OwnedRequestBuilder::new("POST", url)
}

/// Opens a one-shot Safari-TLS WebSocket connection (`ws://` or `wss://`).
pub fn ws_connect(url: impl Into<String>) -> Result<WebSocket> {
    let session = Session::new()?;
    let mut ws = session.ws_connect(url)?;
    ws._owned_session = Some(session);
    Ok(ws)
}

struct RawSessionHandle(*mut LiutlsSession);

unsafe impl Send for RawSessionHandle {}
unsafe impl Sync for RawSessionHandle {}

impl Drop for RawSessionHandle {
    fn drop(&mut self) {
        if !self.0.is_null() {
            if let Ok(a) = api() {
                unsafe { (a.session_free)(self.0) };
            }
            self.0 = ptr::null_mut();
        }
    }
}

/// Reusable Safari-impersonating HTTP/TLS/H2/H3/WebSocket session holding connection pools,
/// TLS 1.3 PSK ticket cache, `Alt-Svc` cache, and `CookieJar`.
///
/// Cloning a `Session` is cheap (`Arc` reference count increment) and shares the same pools
/// and cookies safely across threads (`Send + Sync`).
#[derive(Clone)]
pub struct Session {
    handle: Arc<RawSessionHandle>,
    default_headers: Vec<(String, Option<String>)>,
}

impl std::fmt::Debug for Session {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Session")
            .field("default_headers", &self.default_headers.len())
            .finish()
    }
}

impl Session {
    /// Creates a new `Session` with default Safari fingerprint (`safari_18_4_macos`, `http_version="auto"`).
    pub fn new() -> Result<Self> {
        Self::builder().build()
    }

    /// Returns a [`SessionBuilder`] for configuring impersonation, proxies, TLS/mTLS, and timeouts.
    pub fn builder() -> SessionBuilder {
        SessionBuilder::default()
    }

    /// Starts building a request with the given HTTP method and URL.
    pub fn request(&self, method: impl Into<String>, url: impl Into<String>) -> RequestBuilder<'_> {
        RequestBuilder::new(self, method.into(), url.into())
    }

    pub fn get(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("GET", url)
    }

    pub fn post(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("POST", url)
    }

    pub fn put(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("PUT", url)
    }

    pub fn patch(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("PATCH", url)
    }

    pub fn delete(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("DELETE", url)
    }

    pub fn head(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("HEAD", url).allow_redirects(false)
    }

    pub fn options(&self, url: impl Into<String>) -> RequestBuilder<'_> {
        self.request("OPTIONS", url)
    }

    /// Opens a Safari-TLS WebSocket (`ws://` or `wss://`) immediately with session defaults.
    pub fn ws_connect(&self, url: impl Into<String>) -> Result<WebSocket> {
        self.ws(url).connect()
    }

    /// Starts building a customized Safari-TLS WebSocket connection (`headers`, `origin`, `subprotocols`, `cert`, etc.).
    pub fn ws(&self, url: impl Into<String>) -> WsBuilder<'_> {
        WsBuilder::new(self, url.into())
    }

    /// Snapshots all cookies currently stored in this session's `CookieJar`.
    pub fn cookies(&self) -> Result<Vec<Cookie>> {
        let a = api()?;
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let json_ptr = unsafe { (a.session_get_cookies_json)(self.handle.0, &mut err_ptr) };
        if json_ptr.is_null() {
            return Err(unsafe { take_err(a, err_ptr, "failed to get session cookies") });
        }
        let json = unsafe { take_owned_string(a, json_ptr) }.unwrap_or_else(|| "[]".to_string());
        Ok(serde_json::from_str(&json)?)
    }

    /// Upserts cookies into this session's `CookieJar`.
    pub fn set_cookies(&self, cookies: &[Cookie]) -> Result<()> {
        let a = api()?;
        let payload = serde_json::to_string(cookies)?;
        let c_payload = to_cstring(&payload)?;
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let rc = unsafe {
            (a.session_set_cookies_json)(self.handle.0, c_payload.as_ptr(), &mut err_ptr)
        };
        if rc != 0 {
            return Err(unsafe { take_err(a, err_ptr, "failed to set session cookies") });
        }
        Ok(())
    }

    /// Clears all cookies from this session's `CookieJar`.
    pub fn clear_cookies(&self) -> Result<()> {
        let a = api()?;
        let rc = unsafe { (a.session_clear_cookies)(self.handle.0) };
        if rc != 0 {
            return Err(Error::Other("failed to clear session cookies".to_string()));
        }
        Ok(())
    }

    fn execute_request(
        &self,
        payload: &RequestOptionsPayload,
        body: Option<&[u8]>,
    ) -> Result<Response> {
        let a = api()?;
        let json = serde_json::to_string(payload)?;
        let c_json = to_cstring(&json)?;
        let (body_ptr, body_len) = match body {
            Some(b) if !b.is_empty() => (b.as_ptr(), b.len()),
            _ => (ptr::null(), 0),
        };
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let raw_resp = unsafe {
            (a.session_request)(
                self.handle.0,
                c_json.as_ptr(),
                body_ptr,
                body_len,
                &mut err_ptr,
            )
        };
        if raw_resp.is_null() {
            return Err(unsafe { take_err(a, err_ptr, "request failed") });
        }
        Response::from_raw(raw_resp)
    }

    fn execute_ws_connect(&self, payload: &WsConnectOptionsPayload) -> Result<WebSocket> {
        let a = api()?;
        let json = serde_json::to_string(payload)?;
        let c_json = to_cstring(&json)?;
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let raw_ws = unsafe { (a.ws_connect)(self.handle.0, c_json.as_ptr(), &mut err_ptr) };
        if raw_ws.is_null() {
            return Err(unsafe { take_err(a, err_ptr, "websocket connect failed") });
        }
        WebSocket::from_raw(raw_ws)
    }
}

/// Builder for configuring a [`Session`].
#[derive(Debug, Default)]
pub struct SessionBuilder {
    config: SessionConfigPayload,
    headers: Vec<(String, Option<String>)>,
}

impl SessionBuilder {
    /// Sets the Safari fingerprint preset (e.g. `"safari_18_4_macos"`, `"safari_26_macos"`).
    pub fn impersonate(mut self, preset: impl Into<String>) -> Self {
        self.config.impersonate = Some(preset.into());
        self
    }

    /// Sets fine-grained TLS / HTTP/2 / HTTP/3 profile overrides as a JSON value.
    pub fn profile_overrides(mut self, overrides: Value) -> Self {
        self.config.profile_overrides = Some(overrides);
        self
    }

    /// Sets the HTTP version policy (`"auto"`, `"h1"`, `"h2"`, `"h3"`, `"h3_only"`).
    pub fn http_version(mut self, version: impl Into<String>) -> Self {
        self.config.http_version = Some(version.into());
        self
    }

    /// Configures a single proxy URL (`http://`, `https://`, `socks5://`, `socks5h://`) for all schemes.
    pub fn proxy(mut self, proxy_url: impl Into<String>) -> Self {
        let p = proxy_url.into();
        let map = self.config.proxies.get_or_insert_with(HashMap::new);
        map.insert("http".to_string(), p.clone());
        map.insert("https".to_string(), p.clone());
        map.insert("all".to_string(), p);
        self
    }

    /// Configures scheme/host-keyed proxies (e.g. `"http"`, `"https"`, `"all"`).
    pub fn proxies(mut self, proxies: HashMap<String, String>) -> Self {
        self.config.proxies = Some(proxies);
        self
    }

    /// Enables or disables TLS server certificate verification (default `true`).
    pub fn verify(mut self, verify: bool) -> Self {
        self.config.verify = Some(verify);
        self
    }

    /// Sets a custom CA bundle PEM file path for server certificate verification.
    pub fn ca_bundle(mut self, path: impl AsRef<Path>) -> Self {
        self.config.verify = Some(true);
        self.config.ca_bundle_path = Some(path.as_ref().to_string_lossy().into_owned());
        self
    }

    /// Configures an mTLS client certificate from a single combined PEM file (cert + key).
    pub fn cert(mut self, pem_path: impl AsRef<Path>) -> Self {
        self.config.client_cert_path = Some(pem_path.as_ref().to_string_lossy().into_owned());
        self.config.client_key_path = None;
        self
    }

    /// Configures an mTLS client certificate from separate cert and private key PEM files.
    pub fn cert_and_key(
        mut self,
        cert_path: impl AsRef<Path>,
        key_path: impl AsRef<Path>,
    ) -> Self {
        self.config.client_cert_path = Some(cert_path.as_ref().to_string_lossy().into_owned());
        self.config.client_key_path = Some(key_path.as_ref().to_string_lossy().into_owned());
        self
    }

    /// Sets maximum redirects followed per request (default `30`).
    pub fn max_redirects(mut self, max: usize) -> Self {
        self.config.max_redirects = Some(max);
        self
    }

    /// Controls whether Safari profile default headers are merged into requests (default `true`).
    pub fn default_headers(mut self, enabled: bool) -> Self {
        self.config.default_headers = Some(enabled);
        self
    }

    /// Exact on-wire header order for every request of this session (case-insensitive names):
    /// the listed headers go first, in this order; the rest follow in Safari's order.
    pub fn header_order<I, S>(mut self, names: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.config.header_order = Some(names.into_iter().map(Into::into).collect());
        self
    }

    /// Sets both connect and read timeouts to `timeout`.
    pub fn timeout(mut self, timeout: Duration) -> Self {
        let ms = duration_to_ms(timeout);
        self.config.connect_timeout_ms = Some(ms);
        self.config.read_timeout_ms = Some(ms);
        self
    }

    pub fn connect_timeout(mut self, timeout: Duration) -> Self {
        self.config.connect_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    pub fn read_timeout(mut self, timeout: Duration) -> Self {
        self.config.read_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    /// Adds a session-wide default header (merged in-place into Safari's header template).
    pub fn header(mut self, name: impl Into<String>, value: impl Into<String>) -> Self {
        self.headers.push((name.into(), Some(value.into())));
        self
    }

    /// Removes a default Safari header slot session-wide.
    pub fn remove_header(mut self, name: impl Into<String>) -> Self {
        self.headers.push((name.into(), None));
        self
    }

    /// Builds the [`Session`].
    pub fn build(self) -> Result<Session> {
        let a = api()?;
        let json = serde_json::to_string(&self.config)?;
        let c_json = to_cstring(&json)?;
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let raw = unsafe { (a.session_new)(c_json.as_ptr(), &mut err_ptr) };
        if raw.is_null() {
            return Err(unsafe { take_err(a, err_ptr, "failed to create liutls session") });
        }
        Ok(Session {
            handle: Arc::new(RawSessionHandle(raw)),
            default_headers: self.headers,
        })
    }
}

/// Fluent builder for an HTTP/HTTPS request on a [`Session`].
pub struct RequestBuilder<'a> {
    session: &'a Session,
    method: String,
    url: String,
    query: Vec<(String, String)>,
    headers: Vec<(String, Option<String>)>,
    body: Option<Vec<u8>>,
    cookies: Vec<Cookie>,
    proxies: Option<HashMap<String, String>>,
    connect_timeout_ms: Option<u64>,
    read_timeout_ms: Option<u64>,
    allow_redirects: bool,
    max_redirects: Option<usize>,
    verify: Option<bool>,
    ca_bundle_path: Option<String>,
    client_cert_path: Option<String>,
    client_key_path: Option<String>,
    impersonate: Option<String>,
    profile_overrides: Option<Value>,
    http_version: Option<String>,
    default_headers: Option<bool>,
    header_mode: Option<String>,
    header_order: Option<Vec<String>>,
}

impl<'a> RequestBuilder<'a> {
    fn new(session: &'a Session, method: String, url: String) -> Self {
        Self {
            session,
            method,
            url,
            query: Vec::new(),
            headers: session.default_headers.clone(),
            body: None,
            cookies: Vec::new(),
            proxies: None,
            connect_timeout_ms: None,
            read_timeout_ms: None,
            allow_redirects: true,
            max_redirects: None,
            verify: None,
            ca_bundle_path: None,
            client_cert_path: None,
            client_key_path: None,
            impersonate: None,
            profile_overrides: None,
            http_version: None,
            default_headers: None,
            header_mode: None,
            header_order: None,
        }
    }

    pub fn header(mut self, name: impl Into<String>, value: impl Into<String>) -> Self {
        self.headers.push((name.into(), Some(value.into())));
        self
    }

    /// Explicitly removes a default Safari header slot for this request.
    pub fn remove_header(mut self, name: impl Into<String>) -> Self {
        self.headers.push((name.into(), None));
        self
    }

    /// Appends a URL-encoded query parameter `(key, value)` to the request URL.
    pub fn query(mut self, key: impl Into<String>, value: impl Into<String>) -> Self {
        self.query.push((key.into(), value.into()));
        self
    }

    pub fn body(mut self, body: impl Into<Vec<u8>>) -> Self {
        self.body = Some(body.into());
        self
    }

    /// Serializes `value` as JSON, sets the request body, and adds `Content-Type: application/json`
    /// if not already set.
    pub fn json<T: Serialize + ?Sized>(mut self, value: &T) -> Result<Self> {
        let bytes = serde_json::to_vec(value)?;
        if !self
            .headers
            .iter()
            .any(|(k, _)| k.eq_ignore_ascii_case("content-type"))
        {
            self.headers.push((
                "Content-Type".to_string(),
                Some("application/json".to_string()),
            ));
        }
        if self.header_mode.is_none() {
            self.header_mode = Some("cors".to_string());
        }
        self.body = Some(bytes);
        Ok(self)
    }

    /// Encodes key/value pairs as `application/x-www-form-urlencoded`.
    pub fn form<K: AsRef<str>, V: AsRef<str>>(mut self, pairs: &[(K, V)]) -> Self {
        let encoded = encode_query_pairs(
            pairs
                .iter()
                .map(|(k, v)| (k.as_ref(), v.as_ref())),
        );
        if !self
            .headers
            .iter()
            .any(|(k, _)| k.eq_ignore_ascii_case("content-type"))
        {
            self.headers.push((
                "Content-Type".to_string(),
                Some("application/x-www-form-urlencoded".to_string()),
            ));
        }
        self.body = Some(encoded.into_bytes());
        self
    }

    pub fn cookie(mut self, cookie: Cookie) -> Self {
        self.cookies.push(cookie);
        self
    }

    pub fn proxy(mut self, proxy_url: impl Into<String>) -> Self {
        let p = proxy_url.into();
        let map = self.proxies.get_or_insert_with(HashMap::new);
        map.insert("http".to_string(), p.clone());
        map.insert("https".to_string(), p.clone());
        map.insert("all".to_string(), p);
        self
    }

    pub fn proxies(mut self, proxies: HashMap<String, String>) -> Self {
        self.proxies = Some(proxies);
        self
    }

    pub fn timeout(mut self, timeout: Duration) -> Self {
        let ms = duration_to_ms(timeout);
        self.connect_timeout_ms = Some(ms);
        self.read_timeout_ms = Some(ms);
        self
    }

    pub fn connect_timeout(mut self, timeout: Duration) -> Self {
        self.connect_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    pub fn read_timeout(mut self, timeout: Duration) -> Self {
        self.read_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    pub fn allow_redirects(mut self, allow: bool) -> Self {
        self.allow_redirects = allow;
        self
    }

    pub fn max_redirects(mut self, max: usize) -> Self {
        self.max_redirects = Some(max);
        self
    }

    pub fn verify(mut self, verify: bool) -> Self {
        self.verify = Some(verify);
        self
    }

    pub fn ca_bundle(mut self, path: impl AsRef<Path>) -> Self {
        self.verify = Some(true);
        self.ca_bundle_path = Some(path.as_ref().to_string_lossy().into_owned());
        self
    }

    pub fn cert(mut self, pem_path: impl AsRef<Path>) -> Self {
        self.client_cert_path = Some(pem_path.as_ref().to_string_lossy().into_owned());
        self.client_key_path = None;
        self
    }

    pub fn cert_and_key(
        mut self,
        cert_path: impl AsRef<Path>,
        key_path: impl AsRef<Path>,
    ) -> Self {
        self.client_cert_path = Some(cert_path.as_ref().to_string_lossy().into_owned());
        self.client_key_path = Some(key_path.as_ref().to_string_lossy().into_owned());
        self
    }

    pub fn impersonate(mut self, preset: impl Into<String>) -> Self {
        self.impersonate = Some(preset.into());
        self
    }

    pub fn profile_overrides(mut self, overrides: Value) -> Self {
        self.profile_overrides = Some(overrides);
        self
    }

    pub fn http_version(mut self, version: impl Into<String>) -> Self {
        self.http_version = Some(version.into());
        self
    }

    pub fn default_headers(mut self, enabled: bool) -> Self {
        self.default_headers = Some(enabled);
        self
    }

    /// Kind of request, which decides Safari's `sec-fetch-*`, `accept` and `priority`
    /// headers: `"navigate"` (document, incl. form POST), `"cors"` (fetch / XHR), `"iframe"`,
    /// `"script"`, `"module"`, `"style"`, `"image"`, `"font"`, `"beacon"` or `"auto"`.
    pub fn header_mode(mut self, mode: impl Into<String>) -> Self {
        self.header_mode = Some(mode.into());
        self
    }

    /// Exact on-wire header order for this request (case-insensitive names): the listed headers
    /// go first, in this order; the rest follow in Safari's order. Overrides the session's.
    pub fn header_order<I, S>(mut self, names: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.header_order = Some(names.into_iter().map(Into::into).collect());
        self
    }

    /// Executes the request synchronously and returns the [`Response`].
    pub fn send(self) -> Result<Response> {
        let (session, payload, body) = self.into_payload();
        session.execute_request(&payload, body.as_deref())
    }

    /// Executes the request asynchronously. The returned future works with any async runtime
    /// (tokio, async-std, smol, ...), occupies no thread while waiting, and cancels the request
    /// when dropped. Requests of one session share its connections, so many can run at once.
    pub fn send_async(self) -> ResponseFuture {
        let (session, payload, body) = self.into_payload();
        ResponseFuture::new(Arc::clone(&session.handle), &payload, body)
    }

    fn into_payload(self) -> (&'a Session, RequestOptionsPayload, Option<Vec<u8>>) {
        let final_url = append_query_params(&self.url, &self.query);
        let payload = RequestOptionsPayload {
            method: self.method,
            url: final_url,
            headers: self.headers,
            cookies: self.cookies,
            proxies: self.proxies,
            connect_timeout_ms: self.connect_timeout_ms,
            read_timeout_ms: self.read_timeout_ms,
            allow_redirects: self.allow_redirects,
            max_redirects: self.max_redirects,
            verify: self.verify,
            ca_bundle_path: self.ca_bundle_path,
            client_cert_path: self.client_cert_path,
            client_key_path: self.client_key_path,
            impersonate: self.impersonate,
            profile_overrides: self.profile_overrides,
            http_version: self.http_version,
            default_headers: self.default_headers,
            header_mode: self.header_mode,
            header_order: self.header_order,
        };
        (self.session, payload, self.body)
    }
}

/// Owned request builder returned by top-level [`post()`].
pub struct OwnedRequestBuilder {
    method: String,
    url: String,
    query: Vec<(String, String)>,
    headers: Vec<(String, Option<String>)>,
    body: Option<Vec<u8>>,
    timeout: Option<Duration>,
    verify: Option<bool>,
    ca_bundle_path: Option<String>,
    impersonate: Option<String>,
}

impl OwnedRequestBuilder {
    fn new(method: &str, url: impl Into<String>) -> Self {
        Self {
            method: method.to_string(),
            url: url.into(),
            query: Vec::new(),
            headers: Vec::new(),
            body: None,
            timeout: None,
            verify: None,
            ca_bundle_path: None,
            impersonate: None,
        }
    }

    pub fn header(mut self, name: impl Into<String>, value: impl Into<String>) -> Self {
        self.headers.push((name.into(), Some(value.into())));
        self
    }

    pub fn query(mut self, key: impl Into<String>, value: impl Into<String>) -> Self {
        self.query.push((key.into(), value.into()));
        self
    }

    pub fn body(mut self, body: impl Into<Vec<u8>>) -> Self {
        self.body = Some(body.into());
        self
    }

    pub fn json<T: Serialize + ?Sized>(mut self, value: &T) -> Result<Self> {
        let bytes = serde_json::to_vec(value)?;
        if !self
            .headers
            .iter()
            .any(|(k, _)| k.eq_ignore_ascii_case("content-type"))
        {
            self.headers.push((
                "Content-Type".to_string(),
                Some("application/json".to_string()),
            ));
        }
        self.body = Some(bytes);
        Ok(self)
    }

    pub fn timeout(mut self, timeout: Duration) -> Self {
        self.timeout = Some(timeout);
        self
    }

    pub fn verify(mut self, verify: bool) -> Self {
        self.verify = Some(verify);
        self
    }

    pub fn ca_bundle(mut self, path: impl AsRef<Path>) -> Self {
        self.verify = Some(true);
        self.ca_bundle_path = Some(path.as_ref().to_string_lossy().into_owned());
        self
    }

    pub fn impersonate(mut self, preset: impl Into<String>) -> Self {
        self.impersonate = Some(preset.into());
        self
    }

    pub fn send(self) -> Result<Response> {
        let session = Session::new()?;
        self.apply(&session).send()
    }

    /// Asynchronous [`Self::send`] (see [`RequestBuilder::send_async`]).
    pub fn send_async(self) -> ResponseFuture {
        match Session::new() {
            Ok(session) => self.apply(&session).send_async(),
            Err(err) => ResponseFuture::failed(err),
        }
    }

    fn apply(self, session: &Session) -> RequestBuilder<'_> {
        let mut req = session.request(self.method, self.url);
        for (k, v) in self.query {
            req = req.query(k, v);
        }
        for (k, v) in self.headers {
            match v {
                Some(val) => req = req.header(k, val),
                None => req = req.remove_header(k),
            }
        }
        if let Some(b) = self.body {
            req = req.body(b);
        }
        if let Some(t) = self.timeout {
            req = req.timeout(t);
        }
        if let Some(v) = self.verify {
            req = req.verify(v);
        }
        if let Some(ca) = self.ca_bundle_path {
            req = req.ca_bundle(ca);
        }
        if let Some(imp) = self.impersonate {
            req = req.impersonate(imp);
        }
        req
    }
}

/// HTTP response backed by a zero-copy native `LiutlsResponse` buffer.
pub struct Response {
    raw: *mut LiutlsResponse,
    pub status_code: u16,
    pub reason: String,
    pub url: String,
    pub http_version: String,
    pub headers: Vec<(String, String)>,
    pub cookies: Vec<Cookie>,
    pub elapsed_ms: f64,
    pub history: Vec<ResponseMeta>,
    pub tls_info: Option<TlsInfo>,
    /// Process-unique id of the connection the response came on: responses with the same id
    /// shared one connection (e.g. requests multiplexed on one HTTP/2 connection).
    pub connection_id: Option<u64>,
    /// HTTP/2 or HTTP/3 stream id (`None` for HTTP/1.1).
    pub stream_id: Option<u64>,
    /// Body bytes as received on the wire: after removing chunked framing, before decoding
    /// `Content-Encoding` (like Resource Timing `encodedBodySize`).
    pub encoded_body_size: u64,
    /// Body bytes after `Content-Encoding` decoding (Resource Timing `decodedBodySize`).
    pub decoded_body_size: u64,
}

// LiutlsResponse is immutable after creation and freed exclusively on Drop.
unsafe impl Send for Response {}
unsafe impl Sync for Response {}

impl Drop for Response {
    fn drop(&mut self) {
        if !self.raw.is_null() {
            if let Ok(a) = api() {
                unsafe { (a.response_free)(self.raw) };
            }
            self.raw = ptr::null_mut();
        }
    }
}

impl std::fmt::Debug for Response {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Response")
            .field("status_code", &self.status_code)
            .field("url", &self.url)
            .field("http_version", &self.http_version)
            .field("body_len", &self.bytes().len())
            .finish()
    }
}

impl Response {
    pub(crate) fn from_raw(raw: *mut LiutlsResponse) -> Result<Self> {
        let a = api()?;
        let meta_ptr = unsafe { (a.response_meta_json)(raw) };
        if meta_ptr.is_null() {
            unsafe { (a.response_free)(raw) };
            return Err(Error::Other(
                "liutls_response_meta_json returned NULL".to_string(),
            ));
        }
        let meta_str = unsafe { CStr::from_ptr(meta_ptr) }.to_string_lossy();
        let meta: ResponseMeta = match serde_json::from_str(&meta_str) {
            Ok(m) => m,
            Err(e) => {
                unsafe { (a.response_free)(raw) };
                return Err(Error::Json(e));
            }
        };

        Ok(Self {
            raw,
            status_code: meta.status_code,
            reason: meta.reason,
            url: meta.url,
            http_version: meta.http_version,
            headers: meta.headers,
            cookies: meta.cookies,
            elapsed_ms: meta.elapsed_ms,
            history: meta.history,
            tls_info: meta.tls_info,
            connection_id: meta.connection_id,
            stream_id: meta.stream_id,
            encoded_body_size: meta.encoded_body_size,
            decoded_body_size: meta.decoded_body_size,
        })
    }

    /// Returns `true` when `status_code < 400`.
    pub fn ok(&self) -> bool {
        self.status_code < 400
    }

    /// Case-insensitive lookup for the first matching response header value.
    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.as_str())
    }

    /// Returns a zero-copy slice of the response body bytes.
    pub fn bytes(&self) -> &[u8] {
        let Ok(a) = api() else {
            return &[];
        };
        let len = unsafe { (a.response_body_len)(self.raw) };
        if len == 0 {
            return &[];
        }
        let ptr = unsafe { (a.response_body_ptr)(self.raw) };
        if ptr.is_null() {
            return &[];
        }
        unsafe { slice::from_raw_parts(ptr, len) }
    }

    /// Copies the response body into an owned `Vec<u8>`.
    pub fn into_bytes(self) -> Vec<u8> {
        self.bytes().to_vec()
    }

    /// Decodes the response body as UTF-8 `String`.
    pub fn text(&self) -> Result<String> {
        Ok(String::from_utf8(self.bytes().to_vec())?)
    }

    /// Lossily decodes the response body as UTF-8.
    pub fn text_lossy(&self) -> String {
        String::from_utf8_lossy(self.bytes()).into_owned()
    }

    /// Deserializes the response body from JSON into `T`.
    pub fn json<T: DeserializeOwned>(&self) -> Result<T> {
        Ok(serde_json::from_slice(self.bytes())?)
    }

    /// Returns `Err(Error::HttpStatus { .. })` when `status_code >= 400`.
    pub fn raise_for_status(self) -> Result<Self> {
        if self.status_code >= 400 {
            return Err(Error::HttpStatus {
                status_code: self.status_code,
                reason: self.reason.clone(),
                url: self.url.clone(),
            });
        }
        Ok(self)
    }
}

/// Fluent builder for establishing a Safari-TLS [`WebSocket`] connection on a [`Session`].
pub struct WsBuilder<'a> {
    session: &'a Session,
    url: String,
    headers: Vec<(String, Option<String>)>,
    cookies: Vec<Cookie>,
    subprotocols: Vec<String>,
    origin: Option<String>,
    proxies: Option<HashMap<String, String>>,
    connect_timeout_ms: Option<u64>,
    read_timeout_ms: Option<u64>,
    verify: Option<bool>,
    ca_bundle_path: Option<String>,
    client_cert_path: Option<String>,
    client_key_path: Option<String>,
    impersonate: Option<String>,
    profile_overrides: Option<Value>,
}

impl<'a> WsBuilder<'a> {
    fn new(session: &'a Session, url: String) -> Self {
        Self {
            session,
            url,
            headers: session.default_headers.clone(),
            cookies: Vec::new(),
            subprotocols: Vec::new(),
            origin: None,
            proxies: None,
            connect_timeout_ms: None,
            read_timeout_ms: None,
            verify: None,
            ca_bundle_path: None,
            client_cert_path: None,
            client_key_path: None,
            impersonate: None,
            profile_overrides: None,
        }
    }

    pub fn header(mut self, name: impl Into<String>, value: impl Into<String>) -> Self {
        self.headers.push((name.into(), Some(value.into())));
        self
    }

    pub fn remove_header(mut self, name: impl Into<String>) -> Self {
        self.headers.push((name.into(), None));
        self
    }

    pub fn cookie(mut self, cookie: Cookie) -> Self {
        self.cookies.push(cookie);
        self
    }

    pub fn subprotocol(mut self, proto: impl Into<String>) -> Self {
        self.subprotocols.push(proto.into());
        self
    }

    pub fn subprotocols(mut self, protos: Vec<String>) -> Self {
        self.subprotocols = protos;
        self
    }

    pub fn origin(mut self, origin: impl Into<String>) -> Self {
        self.origin = Some(origin.into());
        self
    }

    pub fn proxy(mut self, proxy_url: impl Into<String>) -> Self {
        let p = proxy_url.into();
        let map = self.proxies.get_or_insert_with(HashMap::new);
        map.insert("http".to_string(), p.clone());
        map.insert("https".to_string(), p.clone());
        map.insert("all".to_string(), p);
        self
    }

    pub fn timeout(mut self, timeout: Duration) -> Self {
        let ms = duration_to_ms(timeout);
        self.connect_timeout_ms = Some(ms);
        self.read_timeout_ms = Some(ms);
        self
    }

    pub fn connect_timeout(mut self, timeout: Duration) -> Self {
        self.connect_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    pub fn read_timeout(mut self, timeout: Duration) -> Self {
        self.read_timeout_ms = Some(duration_to_ms(timeout));
        self
    }

    pub fn verify(mut self, verify: bool) -> Self {
        self.verify = Some(verify);
        self
    }

    pub fn ca_bundle(mut self, path: impl AsRef<Path>) -> Self {
        self.verify = Some(true);
        self.ca_bundle_path = Some(path.as_ref().to_string_lossy().into_owned());
        self
    }

    pub fn cert(mut self, pem_path: impl AsRef<Path>) -> Self {
        self.client_cert_path = Some(pem_path.as_ref().to_string_lossy().into_owned());
        self.client_key_path = None;
        self
    }

    pub fn cert_and_key(
        mut self,
        cert_path: impl AsRef<Path>,
        key_path: impl AsRef<Path>,
    ) -> Self {
        self.client_cert_path = Some(cert_path.as_ref().to_string_lossy().into_owned());
        self.client_key_path = Some(key_path.as_ref().to_string_lossy().into_owned());
        self
    }

    pub fn impersonate(mut self, preset: impl Into<String>) -> Self {
        self.impersonate = Some(preset.into());
        self
    }

    pub fn profile_overrides(mut self, overrides: Value) -> Self {
        self.profile_overrides = Some(overrides);
        self
    }

    pub fn connect(self) -> Result<WebSocket> {
        let payload = WsConnectOptionsPayload {
            url: self.url,
            headers: self.headers,
            cookies: self.cookies,
            subprotocols: self.subprotocols,
            origin: self.origin,
            proxies: self.proxies,
            connect_timeout_ms: self.connect_timeout_ms,
            read_timeout_ms: self.read_timeout_ms,
            verify: self.verify,
            ca_bundle_path: self.ca_bundle_path,
            client_cert_path: self.client_cert_path,
            client_key_path: self.client_key_path,
            impersonate: self.impersonate,
            profile_overrides: self.profile_overrides,
        };
        self.session.execute_ws_connect(&payload)
    }
}

/// Safe RFC 6455 WebSocket connection over Safari TLS (`wss://`) or plain TCP (`ws://`).
pub struct WebSocket {
    raw: *mut LiutlsWebSocket,
    _owned_session: Option<Session>,
    pub url: String,
    pub status_code: u16,
    pub headers: Vec<(String, String)>,
    pub subprotocol: Option<String>,
    pub tls_info: Option<TlsInfo>,
}

// Native CoreWebSocket uses internal split async mutexes and is thread-safe.
unsafe impl Send for WebSocket {}
unsafe impl Sync for WebSocket {}

impl Drop for WebSocket {
    fn drop(&mut self) {
        if !self.raw.is_null() {
            if let Ok(a) = api() {
                unsafe { (a.ws_free)(self.raw) };
            }
            self.raw = ptr::null_mut();
        }
    }
}

impl std::fmt::Debug for WebSocket {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("WebSocket")
            .field("url", &self.url)
            .field("status_code", &self.status_code)
            .field("subprotocol", &self.subprotocol)
            .finish()
    }
}

impl WebSocket {
    fn from_raw(raw: *mut LiutlsWebSocket) -> Result<Self> {
        let a = api()?;
        let meta_ptr = unsafe { (a.ws_meta_json)(raw) };
        if meta_ptr.is_null() {
            unsafe { (a.ws_free)(raw) };
            return Err(Error::WebSocket(
                "liutls_ws_meta_json returned NULL".to_string(),
            ));
        }
        let meta_str = unsafe { CStr::from_ptr(meta_ptr) }.to_string_lossy();
        let meta: WsMeta = match serde_json::from_str(&meta_str) {
            Ok(m) => m,
            Err(e) => {
                unsafe { (a.ws_free)(raw) };
                return Err(Error::Json(e));
            }
        };
        Ok(Self {
            raw,
            _owned_session: None,
            url: meta.url,
            status_code: meta.status_code,
            headers: meta.headers,
            subprotocol: meta.subprotocol,
            tls_info: meta.tls_info,
        })
    }

    fn send_raw(&self, opcode: u8, data: &[u8]) -> Result<()> {
        let a = api()?;
        let ptr = if data.is_empty() {
            ptr::null()
        } else {
            data.as_ptr()
        };
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let rc = unsafe { (a.ws_send)(self.raw, opcode, ptr, data.len(), &mut err_ptr) };
        if rc != 0 {
            return Err(unsafe { take_err(a, err_ptr, "websocket send failed") });
        }
        Ok(())
    }

    pub fn send_text(&self, text: &str) -> Result<()> {
        self.send_raw(WS_OPCODE_TEXT, text.as_bytes())
    }

    pub fn send_bytes(&self, data: &[u8]) -> Result<()> {
        self.send_raw(WS_OPCODE_BINARY, data)
    }

    pub fn send_json<T: Serialize + ?Sized>(&self, value: &T) -> Result<()> {
        let s = serde_json::to_string(value)?;
        self.send_text(&s)
    }

    pub fn ping(&self, data: &[u8]) -> Result<()> {
        self.send_raw(WS_OPCODE_PING, data)
    }

    pub fn pong(&self, data: &[u8]) -> Result<()> {
        self.send_raw(WS_OPCODE_PONG, data)
    }

    /// Receives the next WebSocket frame using the connection's default timeout.
    /// Returns `Ok(None)` when the peer closes the connection cleanly.
    pub fn recv(&self) -> Result<Option<WsMessage>> {
        self.recv_ms(0)
    }

    /// Receives the next WebSocket frame with an explicit timeout override.
    pub fn recv_timeout(&self, timeout: Duration) -> Result<Option<WsMessage>> {
        self.recv_ms(duration_to_ms(timeout))
    }

    fn recv_ms(&self, timeout_ms: u64) -> Result<Option<WsMessage>> {
        let a = api()?;
        let mut opcode: u8 = 0;
        let mut data_ptr: *mut u8 = ptr::null_mut();
        let mut data_len: usize = 0;
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();

        let rc = unsafe {
            (a.ws_recv)(
                self.raw,
                timeout_ms,
                &mut opcode,
                &mut data_ptr,
                &mut data_len,
                &mut err_ptr,
            )
        };
        if rc < 0 {
            return Err(unsafe { take_err(a, err_ptr, "websocket recv failed") });
        }
        if rc == 0 {
            return Ok(None);
        }

        let bytes = if !data_ptr.is_null() && data_len > 0 {
            let v = unsafe { slice::from_raw_parts(data_ptr, data_len) }.to_vec();
            unsafe { (a.bytes_free)(data_ptr, data_len) };
            v
        } else {
            Vec::new()
        };

        let msg = match opcode {
            WS_OPCODE_TEXT => WsMessage::Text(String::from_utf8(bytes)?),
            WS_OPCODE_BINARY => WsMessage::Binary(bytes),
            WS_OPCODE_PING => WsMessage::Ping(bytes),
            WS_OPCODE_PONG => WsMessage::Pong(bytes),
            _ => WsMessage::Binary(bytes),
        };
        Ok(Some(msg))
    }

    /// Gracefully sends a Close frame (`code = 1000` for normal closure).
    pub fn close(&self, code: u16, reason: Option<&str>) -> Result<()> {
        let a = api()?;
        let c_reason = match reason {
            Some(r) => Some(to_cstring(r)?),
            None => None,
        };
        let reason_ptr = c_reason
            .as_ref()
            .map(|c| c.as_ptr())
            .unwrap_or(ptr::null());
        let mut err_ptr: *mut std::os::raw::c_char = ptr::null_mut();
        let rc = unsafe { (a.ws_close)(self.raw, code, reason_ptr, &mut err_ptr) };
        if rc != 0 {
            return Err(unsafe { take_err(a, err_ptr, "websocket close failed") });
        }
        Ok(())
    }
}

fn duration_to_ms(d: Duration) -> u64 {
    let ms = d.as_millis();
    if ms == 0 && !d.is_zero() {
        1
    } else {
        ms.min(u64::MAX as u128) as u64
    }
}

fn percent_encode_component(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for b in input.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char);
            }
            b' ' => out.push('+'),
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}

fn encode_query_pairs<'a>(pairs: impl Iterator<Item = (&'a str, &'a str)>) -> String {
    let mut out = String::new();
    for (i, (k, v)) in pairs.enumerate() {
        if i > 0 {
            out.push('&');
        }
        out.push_str(&percent_encode_component(k));
        out.push('=');
        out.push_str(&percent_encode_component(v));
    }
    out
}

fn append_query_params(url: &str, params: &[(String, String)]) -> String {
    if params.is_empty() {
        return url.to_string();
    }
    let (base, frag) = match url.split_once('#') {
        Some((b, f)) => (b, Some(f)),
        None => (url, None),
    };
    let encoded = encode_query_pairs(params.iter().map(|(k, v)| (k.as_str(), v.as_str())));
    let sep = if base.contains('?') { '&' } else { '?' };
    match frag {
        Some(f) => format!("{base}{sep}{encoded}#{f}"),
        None => format!("{base}{sep}{encoded}"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::thread;

    /// Minimal executor (no async runtime dependency): polls every future until all complete,
    /// parking the thread in between; the waker unparks it.
    fn block_on_all<F: std::future::Future + Unpin>(mut futs: Vec<F>) -> Vec<F::Output> {
        use std::task::{Context, Poll, Wake, Waker};
        struct Unpark(thread::Thread);
        impl Wake for Unpark {
            fn wake(self: Arc<Self>) {
                self.0.unpark();
            }
        }
        let waker = Waker::from(Arc::new(Unpark(thread::current())));
        let mut cx = Context::from_waker(&waker);
        let mut out: Vec<Option<F::Output>> = futs.iter().map(|_| None).collect();
        while out.iter().any(Option::is_none) {
            for (i, f) in futs.iter_mut().enumerate() {
                if out[i].is_none() {
                    if let Poll::Ready(v) = std::pin::Pin::new(f).poll(&mut cx) {
                        out[i] = Some(v);
                    }
                }
            }
            if out.iter().any(Option::is_none) {
                thread::park_timeout(Duration::from_millis(50));
            }
        }
        out.into_iter().map(Option::unwrap).collect()
    }

    #[test]
    fn send_async_runs_requests_concurrently_without_a_runtime() {
        use std::net::Shutdown;
        use std::sync::Barrier;

        // Every request is held until all 6 have arrived: they can only finish if all six are in
        // flight at once (a blocking implementation on this one thread would deadlock).
        const N: usize = 6;
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let barrier = Arc::new(Barrier::new(N));
        let server = thread::spawn(move || {
            let handles: Vec<_> = (0..N)
                .map(|_| {
                    let (mut stream, _) = listener.accept().unwrap();
                    let barrier = Arc::clone(&barrier);
                    thread::spawn(move || {
                        let mut buf = [0u8; 4096];
                        let n = stream.read(&mut buf).unwrap_or(0);
                        let head = String::from_utf8_lossy(&buf[..n]).into_owned();
                        barrier.wait();
                        let line = head.lines().next().unwrap_or("").to_string();
                        let dest = head
                            .lines()
                            .find(|l| l.to_ascii_lowercase().starts_with("sec-fetch-dest:"))
                            .unwrap_or("")
                            .to_string();
                        let body = format!("{line}|{dest}");
                        let resp = format!(
                            "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                            body.len(),
                            body
                        );
                        let _ = stream.write_all(resp.as_bytes());
                        let _ = stream.shutdown(Shutdown::Write);
                    })
                })
                .collect();
            for h in handles {
                h.join().unwrap();
            }
        });

        let session = Session::builder()
            .http_version("h1")
            .timeout(Duration::from_secs(10))
            .build()
            .unwrap();
        let futs: Vec<_> = (0..N)
            .map(|i| {
                session
                    .get(format!("http://127.0.0.1:{port}/r{i}"))
                    .header_mode("script")
                    .send_async()
            })
            .collect();
        let results = block_on_all(futs);
        for (i, r) in results.into_iter().enumerate() {
            let r = r.unwrap();
            assert_eq!(r.status_code, 200);
            let text = r.text().unwrap();
            assert!(text.starts_with(&format!("GET /r{i} HTTP/1.1|")), "{text}");
            assert!(text.contains("Sec-Fetch-Dest: script"), "{text}");
            assert!(r.connection_id.is_some());
            assert_eq!(r.encoded_body_size, r.decoded_body_size);
            assert_eq!(r.decoded_body_size, text.len() as u64);
        }
        server.join().unwrap();

        // Errors resolve the future too; dropping an unpolled / in-flight future is fine.
        let err = block_on_all(vec![session.get("http://127.0.0.1:1/").send_async()])
            .pop()
            .unwrap();
        assert!(err.is_err());
        drop(session.get("http://127.0.0.1:1/").send_async());
    }

    #[test]
    fn version_and_presets_load_from_native_library() {
        let ver = version().expect("version() must succeed");
        assert!(!ver.is_empty());

        let presets = list_presets().expect("list_presets() must succeed");
        assert!(presets.contains(&"safari_18_4_macos".to_string()));
        assert!(presets.contains(&"safari_26_macos".to_string()));
        assert!(presets.contains(&"safari_18_4_ios".to_string()));
        assert!(presets.contains(&"safari_17_5_macos".to_string()));
    }

    #[test]
    fn loopback_http_get_post_json_cookies_and_errors() {
        use std::net::Shutdown;

        fn read_http_request(stream: &mut std::net::TcpStream) -> (String, String) {
            let mut raw = Vec::new();
            let mut chunk = [0u8; 1024];
            let header_end = loop {
                if let Some(pos) = raw.windows(4).position(|w| w == b"\r\n\r\n") {
                    break pos + 4;
                }
                let n = stream.read(&mut chunk).unwrap_or(0);
                if n == 0 {
                    break raw.len();
                }
                raw.extend_from_slice(&chunk[..n]);
            };

            let headers_str = String::from_utf8_lossy(&raw[..header_end]).into_owned();
            let content_len: usize = headers_str
                .lines()
                .find_map(|line| {
                    let (name, val) = line.split_once(':')?;
                    if name.trim().eq_ignore_ascii_case("content-length") {
                        val.trim().parse::<usize>().ok()
                    } else {
                        None
                    }
                })
                .unwrap_or(0);

            while raw.len() < header_end + content_len {
                let n = stream.read(&mut chunk).unwrap_or(0);
                if n == 0 {
                    break;
                }
                raw.extend_from_slice(&chunk[..n]);
            }

            let body_end = (header_end + content_len).min(raw.len());
            let body_str = String::from_utf8_lossy(&raw[header_end..body_end]).into_owned();
            (headers_str, body_str)
        }

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();

        let server = thread::spawn(move || {
            for _ in 0..3 {
                let (mut stream, _) = listener.accept().unwrap();
                let (req_headers, req_body) = read_http_request(&mut stream);
                let first_line = req_headers.lines().next().unwrap_or("");

                let resp = if first_line.starts_with("GET /hello") {
                    let body = format!(
                        r#"{{"line":{:?},"has_safari":{}}}"#,
                        first_line,
                        req_headers.contains("Safari/")
                    );
                    format!(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nSet-Cookie: sid=rust42; Path=/\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                } else if first_line.starts_with("POST /echo") {
                    let has_cookie = req_headers.contains("sid=rust42");
                    let body = format!(r#"{{"cookie":{has_cookie},"echo":{req_body}}}"#);
                    format!(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    )
                } else {
                    "HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\nConnection: close\r\n\r\nnot found".to_string()
                };
                let _ = stream.write_all(resp.as_bytes());
                let _ = stream.flush();
                let _ = stream.shutdown(Shutdown::Write);
            }
        });

        let session = Session::builder()
            .impersonate("safari_18_4_macos")
            .timeout(Duration::from_secs(5))
            .build()
            .unwrap();

        // 1. GET with query params + Safari UA + Set-Cookie
        let r1 = session
            .get(format!("http://127.0.0.1:{port}/hello"))
            .query("q", "a b")
            .send()
            .unwrap()
            .raise_for_status()
            .unwrap();
        assert_eq!(r1.status_code, 200);
        let j1: Value = r1.json().unwrap();
        assert_eq!(j1["line"], "GET /hello?q=a+b HTTP/1.1");
        assert_eq!(j1["has_safari"], true);

        let cookies = session.cookies().unwrap();
        assert!(cookies.iter().any(|c| c.name == "sid" && c.value == "rust42"));

        // 2. POST JSON reusing session cookie
        let r2 = session
            .post(format!("http://127.0.0.1:{port}/echo"))
            .json(&serde_json::json!({"ok": 123}))
            .unwrap()
            .send()
            .unwrap();
        let j2: Value = r2.json().unwrap();
        assert_eq!(j2["cookie"], true);
        assert_eq!(j2["echo"]["ok"], 123);

        // 3. 404 -> raise_for_status() returns Error::HttpStatus
        let r3 = session
            .get(format!("http://127.0.0.1:{port}/missing"))
            .send()
            .unwrap();
        assert!(!r3.ok());
        assert!(matches!(
            r3.raise_for_status(),
            Err(Error::HttpStatus { status_code: 404, .. })
        ));

        // 4. Zero-Leak Proxy Guard -> Error::Proxy
        let proxy_err = session
            .get("https://example.com/")
            .proxy("http://127.0.0.1:9")
            .http_version("h3_only")
            .send()
            .expect_err("h3_only over HTTP proxy must fail");
        assert!(matches!(proxy_err, Error::Proxy(_)), "got {proxy_err:?}");

        // 5. Missing mTLS client cert -> Error::Ssl
        let ssl_err = session
            .get("https://127.0.0.1:1/")
            .cert("/nonexistent/client.pem")
            .send()
            .expect_err("missing mTLS cert must fail");
        assert!(matches!(ssl_err, Error::Ssl(_)), "got {ssl_err:?}");

        server.join().unwrap();
    }

    #[test]
    fn assert_send_sync_handles() {
        fn check<T: Send + Sync>() {}
        check::<Session>();
        check::<Response>();
        check::<WebSocket>();
        check::<Error>();
        // `tokio::spawn(req.send_async())` needs a `Send + 'static` future.
        fn check_spawnable<F: std::future::Future + Send + 'static>(_: F) {}
        if let Ok(session) = Session::new() {
            check_spawnable(session.get("http://127.0.0.1:1/").send_async());
        }
    }
}
