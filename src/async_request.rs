//! Runtime-agnostic `Future` over the native asynchronous request API
//! (`liutls_session_request_async`): no thread waits while the request is in flight.

use std::ffi::{c_void, CString};
use std::future::Future;
use std::os::raw::c_char;
use std::pin::Pin;
use std::ptr;
use std::sync::{Arc, Mutex};
use std::task::{Context, Poll, Waker};

use crate::error::{Error, Result};
use crate::ffi::{api, take_err, to_cstring, LiutlsRequest, LiutlsResponse};
use crate::types::RequestOptionsPayload;
use crate::{RawSessionHandle, Response};

/// What the native completion callback delivered.
enum Outcome {
    Response(*mut LiutlsResponse),
    Error(*mut c_char),
}

#[derive(Default)]
struct Slot {
    outcome: Option<Outcome>,
    waker: Option<Waker>,
}

/// Shared between the future and the native callback (one `Arc` reference is owned by the
/// in-flight native request and released by the callback, which runs exactly once).
#[derive(Default)]
struct Shared {
    slot: Mutex<Slot>,
}

// SAFETY: the raw pointers in `Outcome` are owned values handed over by the native library
// (a response / an error string); they are freed exactly once, by whoever takes them.
unsafe impl Send for Shared {}
unsafe impl Sync for Shared {}

impl Drop for Shared {
    fn drop(&mut self) {
        // The future was dropped (request cancelled) after the result arrived: free it.
        let slot = self.slot.get_mut().unwrap_or_else(|e| e.into_inner());
        if let (Some(outcome), Ok(a)) = (slot.outcome.take(), api()) {
            unsafe {
                match outcome {
                    Outcome::Response(resp) => (a.response_free)(resp),
                    Outcome::Error(err) => (a.string_free)(err),
                }
            }
        }
    }
}

unsafe extern "C" fn on_complete(
    user_data: *mut c_void,
    resp: *mut LiutlsResponse,
    err_json: *mut c_char,
) {
    // Never unwind into the native library.
    let _ = std::panic::catch_unwind(|| {
        // SAFETY: `user_data` is the `Arc<Shared>` reference given to the native request.
        let shared = unsafe { Arc::from_raw(user_data as *const Shared) };
        let waker = {
            let mut slot = shared.slot.lock().unwrap_or_else(|e| e.into_inner());
            slot.outcome = Some(if resp.is_null() {
                Outcome::Error(err_json)
            } else {
                Outcome::Response(resp)
            });
            slot.waker.take()
        };
        if let Some(w) = waker {
            w.wake();
        }
    });
}

enum State {
    /// Not sent yet: the request starts on the first poll.
    Pending {
        session: Arc<RawSessionHandle>,
        request_json: CString,
        body: Option<Vec<u8>>,
    },
    InFlight {
        shared: Arc<Shared>,
        request: *mut LiutlsRequest,
        // Keeps the native session alive while the request runs.
        _session: Arc<RawSessionHandle>,
    },
    Failed(Error),
    Done,
}

/// Future returned by [`crate::RequestBuilder::send_async`]: resolves to the [`Response`].
///
/// Works with any async runtime (it only uses the task `Waker`). Dropping it before completion
/// cancels the request.
pub struct ResponseFuture {
    state: State,
}

// SAFETY: the native request handle may be cancelled / freed from any thread.
unsafe impl Send for ResponseFuture {}

impl ResponseFuture {
    pub(crate) fn new(
        session: Arc<RawSessionHandle>,
        payload: &RequestOptionsPayload,
        body: Option<Vec<u8>>,
    ) -> Self {
        let state = match serde_json::to_string(payload)
            .map_err(Error::from)
            .and_then(|json| to_cstring(&json))
        {
            Ok(request_json) => State::Pending {
                session,
                request_json,
                body,
            },
            Err(err) => State::Failed(err),
        };
        Self { state }
    }

    pub(crate) fn failed(err: Error) -> Self {
        Self {
            state: State::Failed(err),
        }
    }

    fn start(
        session: Arc<RawSessionHandle>,
        request_json: &CString,
        body: Option<&[u8]>,
    ) -> Result<State> {
        let a = api()?;
        let async_api = a.async_api.as_ref().ok_or_else(|| {
            Error::Other(
                "the loaded liutls native library does not support asynchronous requests \
                 (native library 0.1.4 or newer is required)"
                    .to_string(),
            )
        })?;
        let (body_ptr, body_len) = match body {
            Some(b) if !b.is_empty() => (b.as_ptr(), b.len()),
            _ => (ptr::null(), 0),
        };
        let shared = Arc::new(Shared::default());
        let user_data = Arc::into_raw(Arc::clone(&shared)) as *mut c_void;
        let mut err_ptr: *mut c_char = ptr::null_mut();
        let request = unsafe {
            (async_api.session_request_async)(
                session.0,
                request_json.as_ptr(),
                body_ptr,
                body_len,
                Some(on_complete),
                user_data,
                &mut err_ptr,
            )
        };
        if request.is_null() {
            // Not started: the callback will never run, so reclaim its reference.
            drop(unsafe { Arc::from_raw(user_data as *const Shared) });
            return Err(unsafe { take_err(a, err_ptr, "request failed to start") });
        }
        Ok(State::InFlight {
            shared,
            request,
            _session: session,
        })
    }
}

impl Future for ResponseFuture {
    type Output = Result<Response>;

    fn poll(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output> {
        let this = &mut *self;
        if matches!(this.state, State::Pending { .. }) {
            let State::Pending {
                session,
                request_json,
                body,
            } = std::mem::replace(&mut this.state, State::Done)
            else {
                unreachable!()
            };
            this.state = match Self::start(session, &request_json, body.as_deref()) {
                Ok(state) => state,
                Err(err) => State::Failed(err),
            };
        }
        match &mut this.state {
            State::Failed(_) => {
                let State::Failed(err) = std::mem::replace(&mut this.state, State::Done) else {
                    unreachable!()
                };
                Poll::Ready(Err(err))
            }
            State::InFlight { shared, .. } => {
                let outcome = {
                    let mut slot = shared.slot.lock().unwrap_or_else(|e| e.into_inner());
                    match slot.outcome.take() {
                        Some(outcome) => outcome,
                        None => {
                            slot.waker = Some(cx.waker().clone());
                            return Poll::Pending;
                        }
                    }
                };
                // Release the request handle (the request has completed).
                let State::InFlight { request, .. } =
                    std::mem::replace(&mut this.state, State::Done)
                else {
                    unreachable!()
                };
                Poll::Ready(finish(request, outcome))
            }
            State::Done => Poll::Ready(Err(Error::Other(
                "ResponseFuture polled after completion".to_string(),
            ))),
            State::Pending { .. } => unreachable!("started above"),
        }
    }
}

fn finish(request: *mut LiutlsRequest, outcome: Outcome) -> Result<Response> {
    let a = api()?;
    if let Some(async_api) = &a.async_api {
        unsafe { (async_api.request_free)(request) };
    }
    match outcome {
        Outcome::Response(resp) => Response::from_raw(resp),
        Outcome::Error(err) => Err(unsafe { take_err(a, err, "request failed") }),
    }
}

impl Drop for ResponseFuture {
    fn drop(&mut self) {
        if let State::InFlight { request, .. } = &self.state {
            if let Ok(a) = api() {
                if let Some(async_api) = &a.async_api {
                    // The callback still runs once; `Shared::drop` frees its result.
                    unsafe {
                        (async_api.request_cancel)(*request);
                        (async_api.request_free)(*request);
                    }
                }
            }
        }
    }
}
