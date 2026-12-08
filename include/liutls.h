/*
 * liutls C ABI Header
 *
 * ABI-stable C interface to the precompiled liutls Safari TLS / HTTP/2 / HTTP/3 / WebSocket engine.
 * All functions are panic-safe (Rust panics never unwind into the caller).
 *
 * Thread-safety:
 *   - Functions may be called concurrently from any threads, including on the SAME handle:
 *     concurrent liutls_session_request / liutls_ws_connect / cookie calls on one LiutlsSession*;
 *     liutls_ws_send / liutls_ws_recv / liutls_ws_close on one LiutlsWebSocket* (e.g. one thread
 *     blocked in liutls_ws_recv while another sends or closes; concurrent receivers are serialized);
 *     the read-only accessors of one LiutlsResponse*.
 *   - EXCEPTION: liutls_session_free, liutls_ws_free, liutls_response_free and liutls_request_free
 *     destroy the handle.
 *     A *_free call must NOT race with any other call on the same handle (it must happen after every
 *     other call on that handle has returned, and no call may start afterwards), and borrowed pointers
 *     obtained from the handle (meta JSON, response body) become invalid. Violating this is a
 *     use-after-free. Handles are independent: a LiutlsResponse* or LiutlsWebSocket* stays valid
 *     after the LiutlsSession* that created it is freed.
 *
 * fork() (Unix):
 *   - A LiutlsSession* created before fork() may be used in the child: on first use the child
 *     transparently rebuilds a fresh session from the original config_json. Connection pools, TLS
 *     session tickets, the Alt-Svc cache and COOKIES are not inherited (same as the Python binding);
 *     snapshot them with liutls_session_get_cookies_json before fork() and restore them with
 *     liutls_session_set_cookies_json in the child if needed.
 *   - A LiutlsWebSocket* created before fork() cannot be used in the child: liutls_ws_send /
 *     liutls_ws_recv / liutls_ws_close fail with kind "websocket_error" and message
 *     "WebSocket handle was created in a different process (fork)" (liutls_ws_meta_json still works).
 *   - liutls_session_free / liutls_ws_free on a handle inherited from the parent (and, for sessions,
 *     not used in the child) intentionally leak it instead of touching the parent's sockets/runtime.
 *     LiutlsResponse* is plain memory and remains fully usable (and freeable) in the child.
 *
 * profile_overrides (session config_json, req_json, opts_json):
 *   Same JSON shape the Python binding accepts for SafariProfile overrides:
 *   {"tls": {...}, "http2": {...}, "http3": {...}, "user_agent": "...", "header_mode": "..."}.
 *   TLS versions accept "1.3" / "TLS1.3" / "TLSv1.3"; extension_order takes IANA wire IDs; HTTP/3
 *   transport-parameter keys (e.g. "max_idle_timeout_ms") are merged over the preset's parameters;
 *   "user_agent" / "header_mode" set defaults (session level) or per-request values; null means
 *   absent. Unknown keys are rejected with kind "request_exception".
 *   header_mode (here or in req_json): the kind of request, which decides Safari's sec-fetch-*,
 *   accept and priority headers: "navigate" (document, incl. form POST), "cors" / "xhr" / "fetch",
 *   "iframe", "script", "module", "style", "image", "font", "beacon", or "auto" (= not explicit:
 *   falls back to the request/session profile_overrides header_mode, else automatic detection).
 *
 * header_order (session config_json or req_json): array of header names (case-insensitive). The
 *   listed headers are sent first, in that order; the others follow in Safari's on-wire order.
 *
 * Error reporting convention:
 *   When `out_err` is non-NULL and a call fails, `*out_err` is set to a heap-allocated NUL-terminated
 *   UTF-8 JSON string: `{"kind": "<error_kind>", "message": "<details>"}`.
 *   The caller MUST release `*out_err` via `liutls_string_free(*out_err)`.
 */

#ifndef LIUTLS_H
#define LIUTLS_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct LiutlsSession LiutlsSession;
typedef struct LiutlsResponse LiutlsResponse;
typedef struct LiutlsWebSocket LiutlsWebSocket;
typedef struct LiutlsRequest LiutlsRequest;

/*
 * Completion callback of liutls_session_request_async. Exactly one of `resp` (owned: free with
 * liutls_response_free) and `err_json` (owned {"kind","message"} JSON: free with liutls_string_free)
 * is non-NULL. Runs on a liutls worker thread: keep it short and never block in it.
 */
typedef void (*liutls_request_callback)(void *user_data, LiutlsResponse *resp, char *err_json);

/* WebSocket opcodes for liutls_ws_send / liutls_ws_recv */
#define LIUTLS_WS_OPCODE_TEXT   1
#define LIUTLS_WS_OPCODE_BINARY 2
#define LIUTLS_WS_OPCODE_CLOSE  8
#define LIUTLS_WS_OPCODE_PING   9
#define LIUTLS_WS_OPCODE_PONG   10

/* Returns static NUL-terminated crate version string (do NOT free). */
const char *liutls_version(void);

/* Returns heap-allocated JSON array of built-in Safari preset names (free via liutls_string_free). */
char *liutls_list_presets_json(void);

/* Frees a string allocated by liutls (safe on NULL). */
void liutls_string_free(char *s);

/* Frees a byte buffer allocated by liutls_ws_recv (safe on NULL or len == 0). */
void liutls_bytes_free(uint8_t *ptr, size_t len);

/*
 * Creates a new Session from optional UTF-8 JSON config (NULL or "{}" for defaults).
 * Returns NULL on error and populates `*out_err`.
 */
LiutlsSession *liutls_session_new(const char *config_json, char **out_err);

/* Closes and frees a Session handle (safe on NULL). Must not race with any other call on `session`. */
void liutls_session_free(LiutlsSession *session);

/*
 * Executes an HTTP/HTTPS request synchronously (blocking on internal Tokio runtime).
 * `req_json`: UTF-8 JSON object with method, url, headers, cookies, proxies, timeouts, etc.
 * `body_ptr` / `body_len`: optional raw request body bytes (pass NULL, 0 if no body).
 * Returns owned LiutlsResponse* on success, or NULL on error (`*out_err` populated).
 */
LiutlsResponse *liutls_session_request(
    LiutlsSession *session,
    const char *req_json,
    const uint8_t *body_ptr,
    size_t body_len,
    char **out_err
);

/*
 * Starts the same request without blocking and returns at once. `callback(user_data, resp,
 * err_json)` is invoked EXACTLY ONCE, on a liutls worker thread, when the request completes, fails
 * or is cancelled. Returns a request handle (release it with liutls_request_free; releasing does not
 * cancel), or NULL if the request could not be started (`*out_err` populated; the callback is then
 * never invoked). Many requests may be in flight on one session; they share its connections.
 */
LiutlsRequest *liutls_session_request_async(
    LiutlsSession *session,
    const char *req_json,
    const uint8_t *body_ptr,
    size_t body_len,
    liutls_request_callback callback,
    void *user_data,
    char **out_err
);

/*
 * Asks an asynchronous request to stop (safe to call repeatedly and after completion). The callback
 * still runs exactly once: with kind "request_cancelled" unless the request had already completed.
 */
void liutls_request_cancel(const LiutlsRequest *req);

/* Releases a request handle (safe on NULL). Does not cancel the request. */
void liutls_request_free(LiutlsRequest *req);

/*
 * Returns borrowed NUL-terminated UTF-8 JSON metadata for `resp`:
 *   status_code, reason, url, http_version, headers, cookies, elapsed_ms, history, tls_info,
 *   connection_id (process-unique; equal ids = same connection), stream_id (HTTP/2 / HTTP/3, else
 *   null), encoded_body_size (bytes as received, before content decoding) and decoded_body_size.
 * Valid until `liutls_response_free(resp)` (do NOT pass to liutls_string_free).
 */
const char *liutls_response_meta_json(const LiutlsResponse *resp);

/* Returns borrowed pointer to response body bytes (valid until liutls_response_free; may be NULL if len == 0). */
const uint8_t *liutls_response_body_ptr(const LiutlsResponse *resp);

/* Returns response body length in bytes. */
size_t liutls_response_body_len(const LiutlsResponse *resp);

/* Frees a LiutlsResponse handle (safe on NULL). Must not race with any other call on `resp`. */
void liutls_response_free(LiutlsResponse *resp);

/* Returns heap-allocated JSON array of session cookies (free via liutls_string_free), or NULL on error. */
char *liutls_session_get_cookies_json(LiutlsSession *session, char **out_err);

/* Upserts JSON array of cookies into session jar. Returns 0 on success, -1 on error. */
int32_t liutls_session_set_cookies_json(
    LiutlsSession *session,
    const char *cookies_json,
    char **out_err
);

/* Clears all cookies in the session jar. Returns 0 on success, -1 on NULL session or error. */
int32_t liutls_session_clear_cookies(LiutlsSession *session);

/*
 * Opens a Safari-TLS WebSocket (ws:// or wss://) using the session's profile, cookies, and proxies.
 * Returns owned LiutlsWebSocket* on success, or NULL on error (`*out_err` populated).
 */
LiutlsWebSocket *liutls_ws_connect(
    LiutlsSession *session,
    const char *opts_json,
    char **out_err
);

/*
 * Returns borrowed NUL-terminated UTF-8 JSON metadata for `ws`:
 *   url, status_code, headers, subprotocol, tls_info.
 * Valid until `liutls_ws_free(ws)` (do NOT pass to liutls_string_free).
 */
const char *liutls_ws_meta_json(const LiutlsWebSocket *ws);

/*
 * Sends a WebSocket frame (`opcode`: 1=text, 2=binary, 9=ping, 10=pong).
 * Returns 0 on success, -1 on error (`*out_err` populated).
 */
int32_t liutls_ws_send(
    LiutlsWebSocket *ws,
    uint8_t opcode,
    const uint8_t *data_ptr,
    size_t data_len,
    char **out_err
);

/*
 * Receives the next WebSocket frame.
 * `timeout_ms`: 0 uses default timeout; >0 overrides timeout in milliseconds.
 * Returns:
 *    1 = message received (`*out_opcode` set to 1/2/9/10; `*out_ptr`/`*out_len` must be freed via liutls_bytes_free)
 *    0 = connection closed cleanly (`*out_opcode` set to 8, `*out_ptr` = NULL, `*out_len` = 0)
 *   -1 = error (`*out_err` populated)
 */
int32_t liutls_ws_recv(
    LiutlsWebSocket *ws,
    uint64_t timeout_ms,
    uint8_t *out_opcode,
    uint8_t **out_ptr,
    size_t *out_len,
    char **out_err
);

/*
 * Gracefully closes a WebSocket connection (`code`: 0 defaults to 1000; `reason`: optional UTF-8 string).
 * Returns 0 on success, -1 on error.
 */
int32_t liutls_ws_close(
    LiutlsWebSocket *ws,
    uint16_t code,
    const char *reason,
    char **out_err
);

/* Closes and frees a LiutlsWebSocket handle (safe on NULL). Must not race with any other call on `ws`. */
void liutls_ws_free(LiutlsWebSocket *ws);

#ifdef __cplusplus
}
#endif

#endif /* LIUTLS_H */
