/*
 * liutls C ABI Header
 *
 * ABI-stable C interface to the precompiled liutls Safari TLS / HTTP/2 / HTTP/3 / WebSocket engine.
 * All functions are panic-safe and thread-safe.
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

/* Closes and frees a Session handle (safe on NULL). */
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
 * Returns borrowed NUL-terminated UTF-8 JSON metadata for `resp`:
 *   status_code, reason, url, http_version, headers, cookies, elapsed_ms, history, tls_info.
 * Valid until `liutls_response_free(resp)` (do NOT pass to liutls_string_free).
 */
const char *liutls_response_meta_json(const LiutlsResponse *resp);

/* Returns borrowed pointer to response body bytes (valid until liutls_response_free; may be NULL if len == 0). */
const uint8_t *liutls_response_body_ptr(const LiutlsResponse *resp);

/* Returns response body length in bytes. */
size_t liutls_response_body_len(const LiutlsResponse *resp);

/* Frees a LiutlsResponse handle (safe on NULL). */
void liutls_response_free(LiutlsResponse *resp);

/* Returns heap-allocated JSON array of session cookies (free via liutls_string_free), or NULL on error. */
char *liutls_session_get_cookies_json(LiutlsSession *session, char **out_err);

/* Upserts JSON array of cookies into session jar. Returns 0 on success, -1 on error. */
int32_t liutls_session_set_cookies_json(
    LiutlsSession *session,
    const char *cookies_json,
    char **out_err
);

/* Clears all cookies in the session jar. Returns 0 on success, -1 on NULL session. */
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

/* Frees a LiutlsWebSocket handle (safe on NULL). */
void liutls_ws_free(LiutlsWebSocket *ws);

#ifdef __cplusplus
}
#endif

#endif /* LIUTLS_H */
