//! Dynamic loader and raw C-ABI bindings for precompiled `libliutls.{dylib,so}` / `liutls.dll`.

use std::ffi::{c_void, CStr, CString};
use std::os::raw::c_char;
use std::path::PathBuf;
use std::sync::OnceLock;

use libloading::Library;

use crate::error::{Error, Result};

/// Opaque C handle to a native `liutls` session.
#[repr(C)]
pub struct LiutlsSession {
    _private: [u8; 0],
}

/// Opaque C handle to a native `liutls` HTTP response.
#[repr(C)]
pub struct LiutlsResponse {
    _private: [u8; 0],
}

/// Opaque C handle to a native `liutls` WebSocket connection.
#[repr(C)]
pub struct LiutlsWebSocket {
    _private: [u8; 0],
}

#[repr(C)]
pub struct LiutlsRequest {
    _private: [u8; 0],
}

/// `liutls_request_callback`: exactly one of the response and the error JSON is non-NULL.
pub type RequestCallback =
    unsafe extern "C" fn(user_data: *mut c_void, resp: *mut LiutlsResponse, err_json: *mut c_char);

/// Asynchronous request entry points (native library >= 0.1.4; absent in older libraries).
pub(crate) struct AsyncApi {
    pub session_request_async: unsafe extern "C" fn(
        *mut LiutlsSession,
        *const c_char,
        *const u8,
        usize,
        Option<RequestCallback>,
        *mut c_void,
        *mut *mut c_char,
    ) -> *mut LiutlsRequest,
    pub request_cancel: unsafe extern "C" fn(*const LiutlsRequest),
    pub request_free: unsafe extern "C" fn(*mut LiutlsRequest),
}

pub(crate) struct NativeApi {
    // Keep the loaded dynamic library alive for the lifetime of the process.
    _lib: Library,
    pub version: unsafe extern "C" fn() -> *const c_char,
    pub string_free: unsafe extern "C" fn(*mut c_char),
    pub bytes_free: unsafe extern "C" fn(*mut u8, usize),
    pub list_presets_json: unsafe extern "C" fn() -> *mut c_char,
    pub session_new: unsafe extern "C" fn(*const c_char, *mut *mut c_char) -> *mut LiutlsSession,
    pub session_free: unsafe extern "C" fn(*mut LiutlsSession),
    pub session_request: unsafe extern "C" fn(
        *mut LiutlsSession,
        *const c_char,
        *const u8,
        usize,
        *mut *mut c_char,
    ) -> *mut LiutlsResponse,
    pub response_meta_json: unsafe extern "C" fn(*const LiutlsResponse) -> *const c_char,
    pub response_body_ptr: unsafe extern "C" fn(*const LiutlsResponse) -> *const u8,
    pub response_body_len: unsafe extern "C" fn(*const LiutlsResponse) -> usize,
    pub response_free: unsafe extern "C" fn(*mut LiutlsResponse),
    pub session_get_cookies_json:
        unsafe extern "C" fn(*mut LiutlsSession, *mut *mut c_char) -> *mut c_char,
    pub session_set_cookies_json:
        unsafe extern "C" fn(*mut LiutlsSession, *const c_char, *mut *mut c_char) -> i32,
    pub session_clear_cookies: unsafe extern "C" fn(*mut LiutlsSession) -> i32,
    pub ws_connect: unsafe extern "C" fn(
        *mut LiutlsSession,
        *const c_char,
        *mut *mut c_char,
    ) -> *mut LiutlsWebSocket,
    pub ws_meta_json: unsafe extern "C" fn(*const LiutlsWebSocket) -> *const c_char,
    pub ws_send: unsafe extern "C" fn(
        *mut LiutlsWebSocket,
        u8,
        *const u8,
        usize,
        *mut *mut c_char,
    ) -> i32,
    pub ws_recv: unsafe extern "C" fn(
        *mut LiutlsWebSocket,
        u64,
        *mut u8,
        *mut *mut u8,
        *mut usize,
        *mut *mut c_char,
    ) -> i32,
    pub ws_close:
        unsafe extern "C" fn(*mut LiutlsWebSocket, u16, *const c_char, *mut *mut c_char) -> i32,
    pub ws_free: unsafe extern "C" fn(*mut LiutlsWebSocket),
    /// `None` when the loaded native library predates asynchronous requests.
    pub async_api: Option<AsyncApi>,
}

// Function pointers and Library handle are thread-safe to share globally.
unsafe impl Send for NativeApi {}
unsafe impl Sync for NativeApi {}

static NATIVE_API: OnceLock<std::result::Result<NativeApi, String>> = OnceLock::new();

#[cfg(target_os = "macos")]
const LIB_FILENAME: &str = "libliutls.dylib";
#[cfg(target_os = "linux")]
const LIB_FILENAME: &str = "libliutls.so";
#[cfg(target_os = "windows")]
const LIB_FILENAME: &str = "liutls.dll";
#[cfg(not(any(target_os = "macos", target_os = "linux", target_os = "windows")))]
const LIB_FILENAME: &str = "libliutls.so";

fn candidate_paths() -> Vec<PathBuf> {
    let mut paths = Vec::new();
    if let Ok(env_path) = std::env::var("LIUTLS_LIB_PATH") {
        let trimmed = env_path.trim();
        if !trimmed.is_empty() {
            paths.push(PathBuf::from(trimmed));
        }
    }
    if let Some(bundled) = option_env!("LIUTLS_BUNDLED_LIB_PATH") {
        let trimmed = bundled.trim();
        if !trimmed.is_empty() {
            paths.push(PathBuf::from(trimmed));
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            paths.push(dir.join(LIB_FILENAME));
        }
    }
    paths.push(PathBuf::from(LIB_FILENAME));
    paths
}

unsafe fn load_sym<T: Copy>(lib: &Library, name: &[u8]) -> std::result::Result<T, String> {
    let sym = lib
        .get::<T>(name)
        .map_err(|e| format!("missing symbol {}: {e}", String::from_utf8_lossy(name)))?;
    Ok(*sym)
}

fn load_native_api() -> std::result::Result<NativeApi, String> {
    let candidates = candidate_paths();
    let mut errors = Vec::new();
    let mut loaded_lib = None;

    for path in &candidates {
        match unsafe { Library::new(path) } {
            Ok(lib) => {
                loaded_lib = Some(lib);
                break;
            }
            Err(e) => errors.push(format!("{}: {e}", path.display())),
        }
    }

    let lib = loaded_lib.ok_or_else(|| {
        format!(
            "could not load {LIB_FILENAME} from any candidate path (set LIUTLS_LIB_PATH to override):\n  {}",
            errors.join("\n  ")
        )
    })?;

    unsafe {
        let api = NativeApi {
            version: load_sym(&lib, b"liutls_version\0")?,
            string_free: load_sym(&lib, b"liutls_string_free\0")?,
            bytes_free: load_sym(&lib, b"liutls_bytes_free\0")?,
            list_presets_json: load_sym(&lib, b"liutls_list_presets_json\0")?,
            session_new: load_sym(&lib, b"liutls_session_new\0")?,
            session_free: load_sym(&lib, b"liutls_session_free\0")?,
            session_request: load_sym(&lib, b"liutls_session_request\0")?,
            response_meta_json: load_sym(&lib, b"liutls_response_meta_json\0")?,
            response_body_ptr: load_sym(&lib, b"liutls_response_body_ptr\0")?,
            response_body_len: load_sym(&lib, b"liutls_response_body_len\0")?,
            response_free: load_sym(&lib, b"liutls_response_free\0")?,
            session_get_cookies_json: load_sym(&lib, b"liutls_session_get_cookies_json\0")?,
            session_set_cookies_json: load_sym(&lib, b"liutls_session_set_cookies_json\0")?,
            session_clear_cookies: load_sym(&lib, b"liutls_session_clear_cookies\0")?,
            ws_connect: load_sym(&lib, b"liutls_ws_connect\0")?,
            ws_meta_json: load_sym(&lib, b"liutls_ws_meta_json\0")?,
            ws_send: load_sym(&lib, b"liutls_ws_send\0")?,
            ws_recv: load_sym(&lib, b"liutls_ws_recv\0")?,
            ws_close: load_sym(&lib, b"liutls_ws_close\0")?,
            ws_free: load_sym(&lib, b"liutls_ws_free\0")?,
            async_api: (|| -> std::result::Result<AsyncApi, String> {
                Ok(AsyncApi {
                    session_request_async: load_sym(&lib, b"liutls_session_request_async\0")?,
                    request_cancel: load_sym(&lib, b"liutls_request_cancel\0")?,
                    request_free: load_sym(&lib, b"liutls_request_free\0")?,
                })
            })()
            .ok(),
            _lib: lib,
        };
        Ok(api)
    }
}

pub(crate) fn api() -> Result<&'static NativeApi> {
    match NATIVE_API.get_or_init(load_native_api) {
        Ok(a) => Ok(a),
        Err(msg) => Err(Error::LibraryLoad(msg.clone())),
    }
}

pub(crate) fn to_cstring(s: &str) -> Result<CString> {
    CString::new(s).map_err(|_| Error::Other("string contains interior NUL byte".to_string()))
}

pub(crate) unsafe fn take_owned_string(api: &NativeApi, ptr: *mut c_char) -> Option<String> {
    if ptr.is_null() {
        return None;
    }
    let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
    (api.string_free)(ptr);
    Some(s)
}

pub(crate) unsafe fn take_err(api: &NativeApi, err_ptr: *mut c_char, fallback: &str) -> Error {
    let raw = take_owned_string(api, err_ptr).unwrap_or_else(|| fallback.to_string());
    Error::from_ffi_error(raw)
}
