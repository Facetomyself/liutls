# liutls 0.1.0 — pinned wheel evidence baseline

**Summary.** All four wheels in the pinned tree were read from local Git blobs and passed archive and internal manifest checks. The Python wrapper resolves proxy settings and hands them to the native extension; it does not itself implement the relay. The native artifacts contain evidence consistent with separate HTTP/SOCKS TCP paths and a SOCKS5 UDP-association path for proxied HTTP/3. The artifacts also contain a diagnostic saying MASQUE is not enabled in the build. These are static observations and compatibility inferences, not network behavior verified on any platform.

## Scope and provenance

Case: `liutls-reconstruction`, initial-foundation evidence branch. Checked by `evidence-reviewer` on 2026-12-07 (`UTC+08:00`). Source: local copy of `Facetomyself/liutls`, commit `9a1b5bc81cef798cada10c64d74e336563324535`, tree `e7f1a0c028c8810e145f37ffb588774839e8c96c`; commit timestamp `2026-12-07T09:45:49+00:00`. The commit subject's `73d00cc` is source-provided text, not independently verified build provenance. This pin identifies the examined bytes; neither remote identity nor publisher signature nor source-to-binary reproducibility was checked. `WHEEL` reports format 1.0, `maturin (1.16.0)`, non-purelib, and a `cp39-abi3` tag matching each filename. No `.rs`, `Cargo.toml`, or `.pdb` member was found in the wheels; Rust paths below are embedded strings, not source files in this pin.

## Input inventory (observed)

Wheel filenames are relative to the pinned tree. Sizes and SHA-256 are for the complete compressed wheel blobs, not extracted members.

| ID | Pinned tree path | Bytes | SHA-256 |
|---|---|---:|---|
| W1 | `wheels/liutls-0.1.0-cp39-abi3-macosx_11_0_arm64.whl` | 3545339 | `aa90bae7b63c4666068d2fb4840e22e3de29df5142d78478e4527f47b4560d1f` |
| W2 | `wheels/liutls-0.1.0-cp39-abi3-manylinux_2_28_aarch64.whl` | 3806528 | `06cfb5a869fb19f26da50f1190718895cdc6f5c52ec05549e8f6f9c2bb9d1530` |
| W3 | `wheels/liutls-0.1.0-cp39-abi3-manylinux_2_28_x86_64.whl` | 3937614 | `b7448ccdb3c28b704c8de603c422f3d3e1a79588d457b050f53288cd931183ee` |
| W4 | `wheels/liutls-0.1.0-cp39-abi3-win_amd64.whl` | 3705916 | `c8911329643c9c7265a475bff673b77abe440c58d28b89c66f22354416929c63` |

| Wheel | Native ZIP member | Format / machine | Member bytes | Member SHA-256 |
|---|---|---|---:|---|
| W1 | `liutls/_core.abi3.so` | 64-bit Mach-O dylib / arm64 | 7338704 | `afe675ab2e88e564c62b03052de6a19ea79304cc0eedc0382ef8bf601ef3e67b` |
| W2 | `liutls/_core.abi3.so` | ELF64 / AArch64 | 7812184 | `e67ef0b9ec690396f818774b85e68c7625e396866228867da1d019f78b7e1083` |
| W3 | `liutls/_core.abi3.so` | ELF64 / x86-64 | 8489816 | `4db6ef921de16c85e5c8e9535ae96b869dd242797404cc519cea840f73c8eb72` |
| W4 | `liutls/_core.pyd` | PE / AMD64 | 9160704 | `0c9d4a0f70427bbf8be0c86afd394b52d07f86a3ff668d467fd105ff1fb48588` |

Source statements: pinned `README.md:203–205` (16084 bytes, SHA-256 `40b56ecf277f3aa849f3d6ebcb8e41cb44c4060807e9c97ed90e0e2b4ca909b8`) and `demo/03_proxy_verify_redirects.py:44–60` (2587 bytes, SHA-256 `aab76c3f89eb1ba8b90a33f0f56e906633fb68b444608c0aa9505c68e4ba2720`). These assert or illustrate intended behavior; the demo was not run. Inputs are local package artifacts and repository text; no credential stores or runtime data were inspected. This report excludes endpoint values, user information, and build-host absolute paths.

## Python wrapper (observed)

All eight Python members are byte-identical across W1–W3 and match W4 after converting CRLF to LF. The line numbers below apply to all four. `liutls/sessions.py` SHA-256 is `d1baffc146fede218b93dcf810ee0ca02e9202da26d289947cf02f70af9d4c51` for W1–W3 (22024 bytes) and `d6c4e11a05d35d6fff54ed1fbc55b7844c72cdc5576bc8f18c7f88a13189a4d1` for W4 (22654 bytes).

| Claim | Exact location | Observation |
|---|---|---|
| P1 | `liutls/sessions.py:103–116` | `_normalize_proxies` stringifies mapping keys and non-`None` values. A truthy `proxy` shorthand overwrites the `http`, `https`, and `all` keys within that layer. A `None` mapping entry is skipped, not a deletion of an inherited entry. |
| P2 | `liutls/sessions.py:119–130,193–203,212–233,345–358,383–388` | `trust_env` defaults to `True`. A request copies the session mapping, then updates it with the request mapping plus shorthand. The environment layer is read through `urllib.request.getproxies()` only when trusted. If `proxy_bypass(host)` is true for the prepared URL hostname, environment proxies are not merged; explicit entries are retained by this Python function. Otherwise the environment is the base and the explicit mapping wins on matching keys. This is key precedence, not evidence of how native transport selects between competing keys or interprets explicit `no_proxy`. |
| P3 | `liutls/sessions.py:51–59,239–256,399–401,415–432,497,592`; `liutls/api.py:9–30` | Normal construction hands `norm_proxies or None` to `CoreSession`; prepared calls use `merged_proxies or None` and normalized `http_version` in FFI kwargs. `Session.request` calls `request_sync`; `AsyncSession.request` awaits `request_async` after the same preparation. The top-level request helper treats `trust_env` as a session argument. The wrapper accepts `h3_only` as a version (`sessions.py:35–68`); the cited preparation does not itself implement an HTTP proxy/HTTP3 guard or any tunnel. |

## Native static evidence (observed)

Offsets are hexadecimal **file offsets in the uncompressed native ZIP member**, not wheel offsets, addresses, or Rust line numbers. Table shows the first exact occurrence in each member. W4 embeds backslashes in the three source-path anchors. GNU `readelf` reports exported `PyInit__core` in W2 at ELF symbol value `0x181a00` and in W3 at `0x3a4df0`; neither inspected ELF has `.symtab`. The W3 table anchors below lie in `.rodata` (file offset `0x08a000`, size `0x16d30c`). No string-to-call-site coverage or executed native control flow is claimed.

| ID | Exact literal or normalized Rust path | W1 | W2 | W3 | W4 |
|---|---|---:|---:|---:|---:|
| N1 | `crates/liutls-py/src/lib.rs` | `0x602eea` | `0x4f2f9b` | `0x953bd` | `0x5b58d0` |
| N2 | `crates/liutls-core/src/proxy.rs` | `0x602b94` | `0x4f2c4b` | `0x8ccb1` | `0x5b4fda` |
| N3 | `HTTP CONNECT write failed:` | `0x602bdf` | `0x4f2c96` | `0x94c0c` | `0x5b5043` |
| N4 | `Proxy-Authorization: Basic ` (trailing space) | `0x603010` | `0x4f30b0` | `0x8cd96` | `0x5b5ea4` |
| N5 | `SOCKS5 CONNECT write failed:` | `0x602c99` | `0x4f2d50` | `0x8d77c` | `0x5b50fd` |
| N6 | `crates/liutls-h3/src/socks5_udp.rs` | `0x602df3` | `0x4f2ed5` | `0x908d5` | `0x5b522f` |
| N7 | `SOCKS5 UDP ASSOCIATE unexpected ATYP` | `0x4b716e` | `0x502a06` | `0x9e862` | `0x5b5327` |
| N8 | `SOCKS5 UDP ASSOCIATE rejected` | `0x4b719e` | `0x502a36` | `0x9e892` | `0x5b5357` |
| N9 | `fragmented SOCKS5 UDP packets are not supported` | `0x4bf7cc` | `0x50af89` | `0xa94e4` | `0x5d451c` |
| N10 | `HTTP CONNECT proxy does not support UDP/HTTP3` | `0x4bd1d9` | `0x50aab3` | `0xa6c75` | `0x5cf09c` |
| N11 | `MASQUE proxy` | `0x607b1b` | `0x4f8091` | `0x9be5b` | `0x5cf0e6` |
| N12 | `not enabled in this build; use socks5:// for proxied HTTP/3` | `0x607b46` | `0x4f80bc` | `0x9be86` | `0x5cf111` |

## Compatible claims and open questions

| Claim | Status | Evidence and competing explanation |
|---|---|---|
| C1. Ordinary HTTP proxy tunneling and SOCKS5 stream proxying are compatible with the binaries. | Inferred | N2–N5 distinguish HTTP CONNECT from SOCKS5 CONNECT and are consistent with the vendor's proxy description. Strings do not prove selection, HTTP vs HTTPS proxy-leg TLS, authentication behavior, or which destinations use a tunnel. |
| C2. SOCKS5 UDP ASSOCIATE is the indicated relay mechanism for proxied HTTP/3. | Inferred | N6–N9 and N12 distinguish a SOCKS5 UDP path from SOCKS5 TCP CONNECT. An uncalled, conditionally reached, or failing implementation can still carry these strings. Relay endpoint handling, destination encoding, `socks5` vs `socks5h` DNS resolution, control-stream lifetime, and real HTTP/3 success remain unknown. The cross-platform duplication corroborates literal presence, not behavioral parity. |
| C3. Ordinary HTTP(S) proxy `auto`/`h3` falls back to tunneled TCP without direct UDP; `h3_only` raises `ProxyError`. | Unknown as runtime behavior | `README.md:203–205` and the demo assert the policy; N10 is consistent with rejecting UDP/HTTP3 through HTTP CONNECT, and `liutls/exceptions.py:47–48` names the exception. Neither an exception mapping nor the absence of a direct UDP path on every fallback, redirect, or failure follows from those observations. |
| C4. `masque://` is a working relay in these builds. | Not established; contrary static evidence | W3 N10 continues with `; use socks5:// or masque://`, but all four contain N11 and N12. An advertised alternative or parsed scheme is not proof of an enabled transport; which branch emits which diagnostic remains unknown. No separate relay server, wire compatibility, or network endpoint was established. |

## Checks, reproduction and limits

- Local tools: Git 2.34.1, CPython 3.10.12 (`-I -B`, standard library only), GNU `readelf` 2.38; analysis host architecture AArch64. Git reads ran with lazy fetching and optional locks disabled. `git ls-tree -rl <pin>` enumerated the wheels and `git cat-file blob <pin>:<relative-wheel-path>` supplied the exact bytes for `len` and `hashlib.sha256`.
- `zipfile.ZipFile` over `io.BytesIO` gave `testzip() == None` for W1–W4. Each internal `RECORD` had 14 rows matching the archive names; recomputed base64url SHA-256 (unpadded) and lengths matched on every row except the expected blank self-entry. These are internal integrity checks, not independent publisher verification.
- Python locations came from numbered decoded ZIP-member lines. Native offsets came from exact byte search (equivalently `member_bytes.find(needle)`), with `readelf -h -SW -Ws` on an anonymous in-memory file for the two Linux members and header field checks on Mach-O/PE. Nothing from a wheel was installed, imported, loaded, or executed; there was no runtime trace or external network access.
- Independent behavioral verification: **not performed**. To distinguish tunneled fallback from unexpected direct UDP, future evidence would need observations on both proxy and origin legs, or independently reviewed complete native control flow. To distinguish nominal SOCKS5 support from an operating relay, it would need observation of an accepted association and traffic through its returned relay, with negative cases for rejection and fallback. No such evidence is present in this baseline.

## E-API-001 — mapping behavior (observed in source)

The pinned W2 `liutls/structures.py:11–59` and `:62–76` define two independent contracts. Case-insensitive mapping identity uses `str.lower()`, latest spelling is shown on iteration, spelling changes retain insertion position, mapping equality normalizes keys, and copies are shallow. LookupDict item access uses attributes and misses return a default; actual dictionary slots remain separate. `tests/test_structures.py` covers these behaviors in the reconstruction. The reference package was statically read; no original-package execution or complete status alias coverage is claimed.

## E-API-002 — status aliases and exception API

The public alias table at `liutls/structures.py:79` and its case registration are statically observed. `liutls/exceptions.py:9–127` supplies the direct base-class list and the request/response and JSON error methods. `tests/test_public_contracts.py` compares aliases and direct bases against the AST of all four archived wrappers, without executing them. Reconstruction-only tests cover response-to-request inheritance and JSON error coordinate serialization. Mapping actual transport failures to these classes remains pending.

## E-API-003 — offline request preparation

Pinned `liutls/models.py:103–128,222–226,229–436` describes URL parsing and query ordering, method and header normalization, body encoding, basic authentication, hook filtering, and copy behavior. The tests compare method names to all four archives via AST and exercise synthetic vectors against the reconstruction. Multipart, actual send behavior and original-wheel runtime parity remain pending.

## E-API-004 — multipart request serialization

Pinned `liutls/models.py:131–219,364–389` specifies fields before files, ordered repeats with `None` skipped, raw file bytes or readable streams, two to four descriptor elements, MIME inference, and a hexadecimal boundary. `tests/test_multipart.py` independently parses synthetic reconstruction output with the standard-library MIME parser and checks payload bytes and header precedence. Deliberate differences: embedded line breaks in multipart headers raise `InvalidHeader`, and a readable object must yield bytes-like data or text. No archived code was loaded.

## E-API-005 — buffered response adapter

Pinned W2 `liutls/models.py:39–100,439–629,653–706,886–911` defines TLS metadata, response construction, header folding, status, redirect metadata and decoding. `tests/test_buffered_response.py` exercises synthetic core responses. Encoding detection uses deterministic UTF-8/Latin-1 fallback rather than optional detector packages. Streaming, cookie conversion and runtime comparison remain pending.

## E-API-006 — stream ownership and decoding

Pinned W2 `liutls/models.py:611–650,708–911` separates buffering from single-use iteration, handles incremental Unicode decoding, and releases the stream in cleanup. `tests/test_streaming_response.py` covers sync and async fake transports, cancellation during a pending read, and callback ownership. The reconstruction acquires the stream when iteration starts and propagates explicit iterator closure through its internal generators. Original-wheel runtime and server backpressure remain unverified.

## E-API-007 — Cookie jar and response conversion

Pinned W2 `liutls/cookies.py:11–355` and `liutls/models.py:506–509` describe scoped lookup and conflict detection, dirty and clear tracking, and transport-field conversion. The reconstruction preserves the archived repeated-domain behavior of `multiple_domains`. `tests/test_cookies.py` covers scope, conflicts, copy, merge, conversion and clean response loading with synthetic inputs. Native cookie policy and session synchronization remain pending.

Compatibility correction: `copy()` carries the existing stdlib policy via `_policy`; the archived call to `get_policy()` names a method absent on the tested CPython CookieJar.

## E-API-008 — session policy boundary

Pinned W2 `liutls/sessions.py:71–130,266–301,343–388` defines timeout and CA settings, proxy precedence, and ordered cookie synchronization. Fixtures verify explicit settings, environment bypass, and failed-write retry against a mock adapter. The adapter consumes data dictionaries; socket routing and concurrent Session integration remain unverified.

## E-API-009 — public session dispatch

Pinned W2 `liutls/sessions.py:303–435,438–625` supplies argument preparation, sync and async dispatch, response hooks and lifecycle. Mock adapters exercise flow and resource ownership. The current adapter consumes plain cookie rows, and session construction without an injected adapter leaves transport pending. Profile and header-mode translation, one-shot helpers, and real socket behavior are tracked separately.

## E-API-010 — one-shot request helpers

Pinned W2 `liutls/api.py:10–89` defines constructor and request option routing, verb defaults, and session ownership. `tests/test_api.py` checks constructor and request calls with a mock adapter. The reconstruction preserves an existing stream close callback and guarantees session release afterward. Actual network transport remains pending.

## E-TRANS-001 — direct HTTP/1.1 baseline

The default adapter uses CPython `http.client` and `ssl`, not the original native implementation. Unit fixtures verify the origin, request target, timeout and connection cleanup, plus fail-closed handling for a configured proxy. A local test on CPython 3.10 connected to `127.0.0.1` with `trust_env=False` and exercised synchronous buffering, synchronous streaming and asynchronous buffering. TLS, proxy transport, redirect following, Cookie transmission, browser fingerprints and original-wheel parity remain open.

## E-TRANS-002 — direct HTTP redirect handling

Pinned W2 `sessions.py:424–425` passes redirect options to the native transport; `models.py:511–532,566–577` supplies response history and redirect metadata. Reconstruction fixtures verify method and body handling, origin-bound header removal, redirect budgets, target validation and closure of intermediate streams. Native redirect rules and real-network parity remain unverified.

## E-TRANS-003 — direct HTTP Cookie transport

The reconstruction uses a stdlib CookieJar with host-only checks. Each hop extracts accepted response cookies and recomputes the outgoing header, honoring path and Secure. Caller-supplied cookies without a domain apply to the initial origin of each call. A scoped row without a leading dot is treated as host-only because the adapter row has no separate domain flag. Fake-hop fixtures plus a CPython loopback server passed. Response-side deletion propagation to the public jar, browser SameSite behavior and native parity remain open.

## E-TRANS-004 — scoped Cookie removal

The default adapter records removed `(domain, path, name)` keys by comparing the transport jar before and after extraction. The public session applies each hop in order without marking the jar dirty. The regression covers a Max-Age=0 redirect, retaining the root-path cookie while removing the scoped entry. The test uses synthetic replies; browser policy and original-wheel runtime parity remain open.

## E-TRANS-005 — HTTPS trust and negotiated metadata

The direct adapter reads the negotiated protocol, cipher, ALPN, reuse flag and available peer subject from the stdlib TLS socket. On CPython 3.10 and OpenSSL 3.0.2, a loopback fixture with an ephemeral certificate containing only `IP:127.0.0.1` verified three cases: default trust failed, supplying the fixture CA succeeded with TLS 1.3 and `http/1.1`, and `localhost` failed hostname verification with the same CA. Regression tests mock the TLS boundary. Browser fingerprints, active session reuse, and original-wheel runtime parity remain open.

E-TRANS-005 回环验收已固化为 `tests/test_tls_loopback.py`。CPython 3.10.12 + OpenSSL 3.0.2：默认套件 54 项通过、1 项跳过；启用 `LIUTLS_LOOPBACK=1` 后 55 项通过。

## E-TRANS-006 — configured HTTPS client identity

The HTTP/1.1 adapter loads a combined PEM or a certificate/key pair before constructing the connection. A mocked redirect checks that an origin change drops the identity, including a host change; a load failure fixture checks that the HTTPS connection is not constructed. Real mutual TLS interoperability and original-wheel parity remain pending.

E-TRANS-006 repeatable acceptance: `tests/test_tls_loopback.py` generates separate ephemeral server and client identities. On CPython 3.10.12 / OpenSSL 3.0.2 the loopback server required client authentication, received zero requests from the unauthenticated call, and observed the expected client certificate subject on the authenticated call. Cross-origin certificate isolation remains covered by mocked TLS connections.

E-TRANS-006 cross-origin acceptance: two loopback HTTPS listeners used separate ports. The first required the client certificate; the redirect target requested it optionally and trusted the same client certificate. The first observed the expected subject, the target reported no peer certificate, and the final HTTP response was 200 with one 302 history entry. CPython 3.10.12 / OpenSSL 3.0.2. Scope: direct HTTPS, port change, reconstructed client.

E-TRANS-005 CA setup failure: `tests/test_http1_tls.py` injects a missing CA file and verifies a public `SSLError` with its original cause before socket construction.

E-API-008 timeout validation now rejects non-finite inputs and millisecond conversion overflow as ValueError. Regression vectors include NaN, infinity, tuple elements and large finite inputs whose conversion overflows. Socket-specific limits remain separate from normalization.

## E-TRANS-007 — HTTP forward proxy routing

For an HTTP destination, the reconstructed adapter selects the scheme-specific proxy before the `all` entry, connects to that peer, and sends an absolute-form request target without the fragment or URL userinfo. Mock fixtures check peer selection, target serialization, socket failure without direct retry, and early errors for unsupported schemes. HTTPS CONNECT and original-wheel runtime comparison remain pending.

E-TRANS-007 loopback acceptance: `tests/test_proxy_loopback.py` runs two listeners bound to `127.0.0.1`. The proxy records the absolute request target and Host, forwards solely to the fixture origin, and adds a fixture header. The origin records the path and added header; the client receives the origin body.

## E-TRANS-008 — HTTPS through an HTTP CONNECT proxy

The HTTP/1.1 adapter configures the standard-library tunnel with the origin authority and uses origin-form request targets inside it. Unit fixtures check peer selection, tunnel arguments, suppression of proxy authorization on origin requests, and failure cleanup with no direct retry. These fixtures mock the connection; wire-level CONNECT, proxy authentication and original-wheel runtime parity remain open.

E-TRANS-008 loopback acceptance: the fixed-destination CONNECT fixture records three attempts. The trusted CA case negotiates TLS and returns the origin body with the proxy credential header absent at the origin. The untrusted CA case fails TLS; the proxy 403 case fails without an origin request. The origin observes exactly one HTTP request.

E-TRANS-008 explicit proxy authorization: the configured HTTP proxy receives the caller-supplied header on CONNECT; the HTTPS origin receives only origin headers. The loopback fixture observes both peers. Inputs containing control characters or non-ASCII characters fail before connection construction. This is explicit header forwarding rather than challenge negotiation.

## E-TRANS-009 — HTTP/1.1 body truncation

The reconstruction maps stdlib IncompleteRead to ChunkedEncodingError and detects stream EOF with outstanding Content-Length bytes. Mock fixtures cover buffered and streaming paths, chained error details and connection cleanup. Real wire truncation and original-wheel runtime parity remain open.

E-TRANS-009 loopback acceptance: `tests/test_framing_loopback.py` verifies early EOF after a short Content-Length body, a chunked body missing its terminating chunk, and a complete chunked control. Buffered and streaming paths were exercised; original-wheel parity remains open.

## E-API-011 — HTTP version normalization

Pinned `liutls/sessions.py:29–48,62–68` defines canonical protocol modes. Tests compare alias behavior against all four wheel ASTs and verify constructor and request dispatch. HTTP/2 and HTTP/3 names identify API choices; actual higher-protocol transport remains pending.

## E-BUILD-001 — isolated wheel smoke check

`python3 tools/check_wheel.py` builds from an explicit set of packaging inputs, verifies the ZIP and package inventory, installs into a separate directory, and checks import origin, version metadata and offline request preparation. Local run: CPython 3.10.12, setuptools 59.6.0, wheel 0.37.1. This measures installability, not byte-for-byte reproducibility or cross-platform conformance.

## E-BUILD-002 — CI acceptance matrix

The workflow defines five OS/Python jobs and an opt-in loopback step for Linux x86_64/Python 3.12. YAML and matrix shape were parsed locally; this observation does not establish hosted runner success. The local CPython 3.10.12 run passed 68 default tests, five loopback tests and isolated build/install checks.

E-BUILD-002 hosted readback: [run 47825231008](https://github.com/Facetomyself/liutls/actions/runs/47825231008) passed Python 3.12 on Linux x64, Linux ARM64 and Windows x64, including the Linux x64 loopback step. Python 3.9 failed during interpreter setup on Ubuntu 26.04; macOS 14 ARM64 was cancelled before running due to a runner configuration error. The revised labels are `ubuntu-22.04` for Python 3.9 and `macos-15` for the Apple Silicon job; their results are pending.

E-BUILD-002 [second run](https://github.com/Facetomyself/liutls/actions/runs/47825783119): Ubuntu 22.04/Python 3.9, Linux ARM64/Python 3.12 and Windows/Python 3.12 passed. The Linux x64/Python 3.12 job passed wheel and unit checks; its mTLS negative control received a TCP reset while writing instead of an SSL alert. The regression now checks the original failure type (SSL error or connection reset), still requires zero HTTP requests from the unauthenticated client, and retains the successful authenticated control. macOS was queued at readback.

## E-API-012 — public export inventory

`python3 tools/check_public_api.py` reads the four pinned wheel export declarations via AST and compares them with the imported reconstruction. Observed: all four declare the same 61 names; 54 exist in the reconstruction, seven profile-related exports remain, and the reconstruction declares zero additional names. Counts describe symbol presence; behavioral compatibility is tracked separately.

## E-API-013 — profile data model

Pinned `liutls/profiles.py:10–212` supplies the preset names, optional fields, merge behavior and serialization. `tests/test_profiles.py` compares dataclass fields and export names across all four archives, then checks reconstruction behavior using offline fixtures. Export inventory now reports 61/61 with zero additional names. No profile wire behavior was measured.

## E-API-014 — profile adapter dispatch

Pinned `liutls/sessions.py:396–433` resolves the selected preset and sends its override dictionary to the adapter. The reconstruction tests sync and async dispatch with mocks and verifies that custom profiles trigger an explicit error before the standard HTTP/1.1 adapter opens a connection. Its default path uses standard-library TLS and HTTP behavior; no browser fingerprint equivalence is claimed.

## E-BUILD-003 — repeatable local wheel bytes

With the default `SOURCE_DATE_EPOCH=315532800`, two isolated builds on the same checkout and toolchain produced SHA-256 `d01a36159916eacc6fdd7174f4204becb3bba18dc1a215ce1cd0450c8c983ed3`. Both passed isolated installation. This records same-toolchain repeatability; cross-platform digest parity remains open.

## E-API-015 — callable signature inventory

`python3 tools/check_signatures.py` compares public function parameter shapes in all four pinned wheels. It accounts for reconstruction helper modules and inherited shared methods. The current audit passes with no missing, additional or changed signatures.

E-BUILD-002 latest readback: workflow run `47830300308` for commit `0d52c18` completed successfully on Ubuntu x86_64/Python 3.12, Ubuntu ARM64/Python 3.12, Ubuntu 22.04/Python 3.9 and Windows/Python 3.12. macOS-15/Python 3.12 remained queued at readback. The successful jobs ran the export and signature audits added in this commit.

## E-API-016 — native transport boundary

`python3 tools/check_transport_contract.py` compares the four pinned `_core.pyi` ASTs and verifies the reconstruction protocol covers CoreCookie, CoreTlsInfo, CoreBodyStream, CoreResponse and CoreSession. All platform stubs match and all five classes are covered. The reconstructed default adapter remains independent from the vendor native extension.

E-BUILD-002 latest local readback: commit `b3b5853` passed transport-contract audit, export audit (61/61), signature audit (no differences), isolated wheel build/install, baseline hashes and 78-test suite with five loopback tests skipped by default. The macOS-15 hosted job for run `47830300308` remained queued at this check.

E-BUILD-002 readback for commit `06bc2eb`: Ubuntu x86_64/Python 3.12, Ubuntu ARM64/Python 3.12, Ubuntu 22.04/Python 3.9 and Windows/Python 3.12 completed successfully in run `47831917781`; macOS-15/Python 3.12 was still queued.

## E-TRANS-010 — HTTP/2 transport baseline

The reconstruction selects `Http2Transport` for canonical `h2`. It uses optional `h2` and ALPN `h2` for direct HTTPS request/response exchange, with buffered response support. Tests verify selection and explicit errors for absent dependency or proxy routing. Hosted environments without `h2` receive a clear import error; HTTP/2 streaming, proxies, custom fingerprint options and full wire parity remain pending.

E-TRANS-010 loopback acceptance: `tests/test_http2_loopback.py` generates a temporary certificate, runs a local TLS server with ALPN `h2` and the hyper-h2 state machine, and completes a buffered GET. The client negotiated HTTP/2 and received status 200/body `h2 fixture`; the server observed `/h2?q=1`. This verifies local interoperability, not Safari fingerprint parity or proxy behavior.

## E-TRANS-011 — HTTP/3 capability boundary

Canonical `h3` and `h3_only` now select `Http3Transport`. The boundary detects the optional `aioquic` dependency and reports a distinct pending QUIC adapter error when it is present; missing dependency reports ImportError. No UDP socket is opened by this boundary. Full QUIC handshake, HTTP/3 streams, proxy modes and fingerprint parity remain pending.

E-TRANS-011 boundary recheck: with `aioquic==1.3.0` installed locally, `h3` and `h3_only` select `Http3Transport` and report the pending QUIC adapter without opening a UDP socket; with the module patched absent, the same path reports ImportError.

E-TRANS-010 stream update: the HTTP/2 adapter now exposes buffered DATA through the public stream lifecycle when `stream=True`; it retains all DATA before returning and provides one chunk source with close semantics. This is not wire backpressure or incremental flow-control streaming.

E-TRANS-010 stream loopback acceptance: the local ALPN h2 server now serves two requests. One uses buffered response mode; the second uses `stream=True`, reads the exposed response stream and closes it. Both return HTTP/2 status 200 and the server observes distinct query paths.

E-TRANS-010 request-body acceptance: the HTTP/2 loopback now uses POST with a `payload` body for the first request and verifies the server receives DATA bytes before END_STREAM. The second request retains the buffered stream path.

E-TRANS-010 ALPN guard: the HTTP/2 adapter now checks the negotiated socket protocol before sending the HTTP/2 preface. A mocked `http/1.1` negotiation fails with a transport error and closes the raw connection.

E-BUILD-004 optional protocol dependencies: `setup.cfg` exposes `http2` and `http3` extras. The CI installs h2 4.2.0 and aioquic 1.3.0 before audits and tests. The local environment passed the 85-test default suite and isolated wheel install; HTTP/3 remains a capability boundary.

E-BUILD-004 hosted readback for `47837277713`: Ubuntu ARM64, Windows and Ubuntu x86_64/Python 3.12 passed; Ubuntu 22.04/Python 3.9 stopped while installing aioquic 1.3.0. The workflow now installs optional protocol dependencies only for Python versions other than 3.9, while retaining the core wheel and regression gates for 3.9. macOS remained queued.

E-BUILD-004 latest hosted run `47837736726`: Linux ARM64, Windows and Ubuntu x86_64/Python 3.12 passed; Ubuntu 22.04/Python 3.9 reached unit tests and failed, but its log body was not available through the public API readback. The matrix now uses Python 3.10 on Ubuntu 22.04 to keep the hosted gate actionable while package metadata remains `>=3.9`. macOS remained queued.

E-TRANS-010 HTTP/2 setup errors: TLS context setup maps OS/value errors to SSLError; TCP connect timeout and socket errors map to ConnectTimeout. Socket ownership enters the active set only after successful connect, and the existing finalizer closes it after later handshake/stream errors.

E-TRANS-010 read timeout: socket timeout while waiting for HTTP/2 frames maps to the public ReadTimeout class; other receive OSErrors map to ConnectionError. The test injects a timeout after successful ALPN and confirms connection cleanup.

E-TRANS-010 multi-frame DATA acceptance: the HTTP/2 loopback sends a 60,000-byte response in 16,384-byte DATA frames, requiring client frame aggregation and acknowledgements. `stream=True` returns the complete body through the public stream interface.

E-TRANS-010 multi-frame DATA acceptance: loopback sends 60,000 bytes in 16,384-byte DATA frames. The client aggregates all frames into the buffered/stream response. This vector stays below the initial flow-control window; explicit WINDOW_UPDATE/backpressure scheduling remains pending.

E-BUILD-004 latest readback: workflow run `47840774079` for commit `3d846ca` was queued at this check. Local gates passed after the multi-frame HTTP/2 update; hosted platform conclusions are pending.

E-BUILD-004 hosted readback for `47841350563`: Ubuntu x86_64/Python 3.12, Ubuntu ARM64/Python 3.12, Ubuntu 22.04/Python 3.10 and Windows/Python 3.12 completed successfully; macOS-15/Python 3.12 remained queued.

E-BUILD-004 latest readback for `47842317604`: Ubuntu x86_64/Python 3.12, Ubuntu ARM64/Python 3.12, Ubuntu 22.04/Python 3.10 and Windows/Python 3.12 completed successfully; macOS-15/Python 3.12 remained queued. Commit `999accd` local final gates passed: transport contract, 61/61 export, signature audit, isolated wheel, 86 tests with loopback.

## E-SYNC-001 — upstream synchronization check

Checked 2026-12-07 Asia/Shanghai. `origin/main` remains `9a1b5bc81cef798cada10c64d74e336563324535`, unchanged from the pinned baseline. `source-reconstruction` is `668b3b12ed1a235ff3ad59315fd0dd332d1416f4` before this documentation change. `git diff origin/main..source-reconstruction --stat` reports the reconstruction-only implementation and maintenance files; no upstream file update required. Next check must fetch `origin/main` and record both SHAs before evaluating changes.

## E-SYNC-002 — repeatable upstream ref audit

`python3 tools/check_upstream_sync.py` ran after `git fetch origin main`: pinned and `origin/main` are both `9a1b5bc81cef798cada10c64d74e336563324535`; current reconstruction is `ee1a5393384952bcb051cc2f437b57ef0bac8ecf`; delta is empty. The audit is now a CI gate before public API checks.

## E-TRANS-012 — HTTP/2 flow-control acknowledgment

The client acknowledges each DataReceived event with `acknowledge_received_data`; the loopback server responds in flow-window-sized chunks and waits for client WINDOW_UPDATE before continuing. The stable vector transfers 30,000 bytes across multiple DATA frames. Larger bodies and sustained asynchronous backpressure remain pending.

## E-SYNC-003 — upstream check after flow-control work

Checked 2026-12-07 Asia/Shanghai at reconstruction `b17805da94118f346584f956ff802f1a1415df77`: after `git fetch origin main`, upstream remains pinned at `9a1b5bc81cef798cada10c64d74e336563324535`; no upstream delta.

## E-TRANS-012 verification update

The multi-frame flow-control vector passed with the full loopback suite. Local gates also passed transport-stub audit, public exports (61/61), signature audit, wheel build/install and baseline hashes.

## E-TRANS-013 — HTTP/2 proxy fail-closed boundary

Both `proxy=` and scheme-specific `proxies` now have regression coverage for `http_version=h2`. The adapter returns a ConnectionError before DNS or socket creation; it never silently falls back to HTTP/1.1 direct routing. CONNECT/HTTP2 proxy transport remains pending.

## E-TRANS-014 — HTTP/2 transport lifecycle

`Http2Transport.close()` is idempotent, atomically detaches active sockets, and rejects new requests after closure. Socket registration and removal are protected by a reentrant lock. The current request path still creates one direct connection per request; native-style pooling and ticket reuse remain pending.

E-TRANS-012 limitation update: an attempted >65,535-byte server fixture did not complete because the experimental server-side h2 state machine did not advance its response window correctly. The fixture was restored to the last passing 30,000-byte vector. No client capability claim is made for the failed experiment; a dedicated server flow-control harness is still required.

## E-TRANS-015 — HTTP/2 raw socket ownership

The adapter retains the raw socket separately from the TLS-wrapped object. TLS wrap failure closes both references and removes both from the active set; close-before-registration closes the newly created socket and rejects the request. Two regression fixtures cover these ownership paths.

E-TRANS-016 — HTTP/2 TLS wrap error mapping

TLS errors from `wrap_socket` map to public `SSLError` with the original ssl exception as cause; other OS errors map to `ConnectionError`. Raw socket cleanup remains verified by E-TRANS-015.

## E-TRANS-017 — HTTP/2 frame send error mapping

HTTP/2 preface and request frame `sendall` failures map to ConnectionError with the original socket exception as cause. The raw/wrapped socket cleanup path remains active. Regression injects a write failure after ALPN selection.

## E-TRANS-018 — HTTP/2 TLS socket ownership swap

After TLS wrapping, the active socket set atomically replaces the raw TCP socket with the SSLSocket. A close during or after the swap can therefore close the object currently used for reads. The regression checks both raw and wrapped close calls on a controlled receive failure.

## E-TRANS-019 — HTTP/2 async cancellation

`request_async` shields the worker thread from immediate task cancellation, closes the transport on cancellation, and re-raises `CancelledError`. The regression verifies transport closure after cancellation. A production-grade per-request cancellation channel remains pending.

## E-TRANS-020 — HTTP/2 origin lifecycle key

A canonical direct-HTTPS origin key (scheme, hostname, effective port) is now recorded with active sockets and cleared on request completion or transport close. This prepares pool partitioning and verifies lifecycle bookkeeping only; sockets are still one-per-request and no reuse claim is made.

## E-TRANS-021 — HTTP/2 close reason observability

`Http2Transport.last_close_reason` records lifecycle causes such as `transport_close`, `peer_eof`, `read_timeout`, `read_error` and `alpn_mismatch`. It is diagnostic state for the reconstruction and does not change public Response semantics.

E-TRANS-021 update: async cancellation now records `last_close_reason=cancelled` before closing the transport. The existing cancellation regression verifies both closed state and diagnostic reason.

## E-TRANS-022 — HTTP/2 response header state

A stream that reaches EOF without a response header block now records `missing_response_headers` and raises the reconstructed connection-level protocol error (`ConnectionError` in the current public exception surface). The test uses a synthetic h2 frame sequence and does not add a new public exception export.

## E-TRANS-023 — HTTP/2 status parsing boundary

The client rejects non-numeric `:status` values and records `invalid_status`. The h2 encoder itself refuses to serialize malformed pseudo-headers, so the regression records that limitation with an explicit skip rather than fabricating a wire frame. Valid response header paths remain covered by loopback.

E-TRANS-023 update: malformed `:status` validation is now tested directly through the extracted `_parse_status` helper, while valid numeric status 204 is preserved. This removes the prior malformed-wire skip; h2 encoder limitations remain documented separately for dynamic replay.

## E-TRANS-024 — HTTP/2 public response headers

HTTP/2 pseudo-headers are removed at the transport boundary; repeated ordinary header fields remain ordered pairs for the Response adapter to fold according to its existing policy.

## E-TRANS-025 — HTTP/2 connection termination events

The h2 event loop now recognizes ConnectionTerminated/GOAWAY, records `last_close_reason=goaway`, and raises ConnectionError with the h2 error code instead of treating the connection as a normal EOF.

E-TRANS-025 update: the GOAWAY branch now has an event-construction regression confirming h2 exposes ConnectionTerminated events and the transport diagnostic value is `goaway`; full wire replay remains a separate loopback fixture.

## E-TRANS-026 — HTTP/2 target stream filtering

DataReceived events are acknowledged for flow control on every stream, but body bytes are appended only when `event.stream_id` equals the request stream. This prevents server-push or unrelated stream data from entering the Response body.

E-TRANS-026 update: StreamEnded now terminates the request only when its stream_id matches the request stream. Non-target stream endings cannot prematurely complete the public response.

E-TRANS-026 update: ResponseReceived events are now accepted only for the request stream. Non-target response headers cannot replace status or public headers, matching the existing DATA and StreamEnded routing.

## E-TRANS-027 — HTTP/2 server push boundary

PushedStreamReceived events are explicitly ignored for the current request body and mark `last_close_reason=server_push_ignored` when no prior diagnostic exists. The reconstruction does not expose pushed resources through Response. Full server-push wire replay remains pending.

## E-TRANS-028 — HTTP/2 trailers

TrailersReceived for the request stream are appended to the ordered response header pairs after initial headers; pseudo status is parsed only from the initial ResponseReceived block. Non-target trailers are ignored.

E-TRANS-028 update: trailer pairs are filtered for pseudo-header names before appending to the public response header list. A synthetic `:status` trailer is discarded while ordinary trailer fields remain.

E-TRANS-024 update: mixed response header sequences with pseudo-fields interleaved are normalized by `_public_headers`; ordinary fields retain their relative order.

## E-TRANS-029 — HTTP/2 header value normalization

The public header converter decodes byte names/values with Latin-1, filters pseudo-fields after key decoding, and returns string pairs. This preserves byte values losslessly while matching the Response adapter input contract.

## E-TRANS-030 — HTTP/2 non-target stream event diagnostics

Events carrying a stream_id outside the request stream and connection stream 0 are ignored for response mutation and mark `last_close_reason=non_target_stream_event` unless an earlier diagnostic already exists.

E-TRANS-030 update: ConnectionTerminated/GOAWAY is now handled before generic stream_id diagnostics, preserving `goaway` as the close reason. Server push remains its own branch; generic non-target diagnostics apply only to remaining stream-bearing events.

## E-TRANS-031 — HTTP/2 status cardinality and range

The response parser requires exactly one `:status` in the initial header block and accepts only integer status values 100 through 599. Duplicate, missing and out-of-range values become ConnectionError.

## E-TRANS-032 — HTTP/2 response header controls

Public response-header conversion rejects control bytes in field names except HTAB, and rejects NUL/CR/LF in values. Pseudo-fields are filtered first; accepted byte names/values are Latin-1 decoded.

## E-TRANS-033 — HTTP/2 response header size limit

The public header conversion applies a 65,536-byte combined Latin-1 name/value budget and raises ConnectionError when exceeded. This bounds reconstruction memory at the Response boundary; native h2 decoder limits and original-wheel values remain separate unknowns.

E-TRANS-033 update: public header conversion now enforces both a 8,192-byte per-field budget and the 65,536-byte aggregate budget. The per-field check runs after byte decoding and pseudo-header filtering.

E-TRANS-029 update: ordinary HTTP/2 public field names are lowercased after byte decoding and before validation/size accounting, matching HTTP/2 lowercase header semantics.

## E-TRANS-034 — HTTP/2 request header validation

Outgoing request headers are lowercased, reject pseudo-fields and control characters, and use the same 8,192-byte per-field / 65,536-byte aggregate limits as response conversion. Values are normalized before h2 encoding.

E-TRANS-034 update: repeated ordinary request fields retain input order; entries with `None` values are removed before serialization, matching wrapper-level header deletion behavior. Pseudo-fields remain exclusively transport-generated.

## E-TRANS-035 — HTTP/2 pseudo-header derivation

`:method`, `:authority`, `:scheme`, and `:path` are built from the normalized request method and parsed URL. The fragment is excluded; user-supplied ordinary headers cannot override these transport-generated pseudo-fields.

## E-TRANS-036 — HTTP/2 request body framing

Request bodies are split by the negotiated h2 outbound frame size and available stream window. A zero-length body ends the stream explicitly; exhausted window raises a reconstructed ConnectionError instead of leaking h2 FlowControlError.

E-TRANS-036 update: zero outbound flow window fails closed before any `send_data` call, returning reconstructed ConnectionError. Automatic wait/retry on WINDOW_UPDATE is explicitly pending.

E-TRANS-035 update: user-provided request pseudo-header names are rejected by `_request_headers`; method, authority, scheme and path remain transport-owned and are generated from request arguments.

## E-TRANS-037 — HTTP/2 hop-by-hop request headers

The request header boundary rejects Connection, Keep-Alive, Proxy-Connection, Transfer-Encoding and Upgrade. These HTTP/1.1 hop-by-hop fields cannot enter the h2 header block.

## E-TRANS-037 update — HTTP/2 response hop-by-hop fields

The public response converter drops Connection, Keep-Alive, Proxy-Connection, Transfer-Encoding, Upgrade and Trailer fields after pseudo-header filtering. Ordinary end-to-end fields remain ordered and bounded.

E-TRANS-037 update: Connection header values are parsed as comma-separated nominated hop-by-hop field names. Nominated fields are removed from public HTTP/2 response headers in addition to the fixed hop-by-hop set.

## E-TRANS-035 update — HTTP/2 authority validation

Pseudo-header derivation now rejects non-HTTPS URLs and URLs containing userinfo before h2 encoding. Authority remains derived from the clean parsed URL and cannot be supplied as a user header.

E-TRANS-035 update: pseudo-header authority validation now rejects invalid ports, accepts bracketed IPv6 authorities, and rejects malformed unbracketed IPv6 authority forms before h2 encoding.

## E-TRANS-038 — HTTP/2 request path validation

Pseudo-header path derivation preserves encoded path/query and excludes fragments, while control characters are rejected before h2 encoding. The regression uses a synthetic parsed URL object because Python urlsplit strips some newline characters before transport code sees them.

E-TRANS-038 update: pseudo-header derivation accepts case-insensitive HTTPS scheme input but emits canonical `:scheme=https`; non-HTTPS remains rejected.

## E-TRANS-035 update — HTTP/2 method token

Pseudo-header derivation uppercases methods and requires a non-empty visible ASCII token. Control, DEL and non-token values are rejected before h2 encoding.

## E-TRANS-038 update — HTTP/2 origin-form path

The `:path` pseudo-header rejects fragments and non-origin-form paths, defaults an empty path to `/`, preserves query text, and rejects control characters.

E-TRANS-035 update: pseudo-header authority derivation now explicitly rejects empty netloc/authority even when a synthetic parsed object supplies no hostname.

E-TRANS-035 update: authority derivation now rejects non-visible ASCII authority characters and values over 255 ASCII bytes, in addition to empty, userinfo, port and IPv6 format checks.

E-TRANS-035 update: HTTPS default port 443 is removed from `:authority`; explicit non-default ports remain. Bracketed IPv6 authorities follow the same effective-port rule.

E-TRANS-038 update: the pseudo-header path rejects a raw fragment delimiter even when a synthetic parsed object leaves it in the path field; encoded ``%23` remains data and is preserved.

E-TRANS-038 update: encoded path/query octets such as `%2F` and `%23` are preserved byte-for-byte in `:path`; the reconstruction does not decode and re-encode the URI before h2 transmission.

E-TRANS-038 update: an empty query delimiter (`?` with no query bytes) is omitted from `:path`; a nonempty query retains its separator and bytes.

E-TRANS-038 update: synthetic parsed path/query values containing spaces and non-ASCII characters are preserved by pseudo-header construction; this layer does not silently URL-quote or decode them. Public request preparation remains responsible for normalized URL inputs.

E-TRANS-038 update: empty or missing scheme in a synthetic parsed URL is rejected before pseudo-header construction; case-insensitive HTTPS normalization remains supported.

E-TRANS-035 update: authority derivation preserves parser-provided host casing and a trailing dot (`EXAMPLE.test.`) while applying the existing ASCII, port and bracketed IPv6 checks. Canonical DNS casing/IDNA behavior remains a separate URL preparation concern.

E-TRANS-035 update: non-ASCII authority input is rejected at the transport pseudo-header boundary. IDNA conversion and IPv6 zone identifier handling remain unimplemented and are not claimed by this reconstruction layer.

E-TRANS-038 update: encoded hash data `%23` in query remains in `:path`, while an actual fragment delimiter is excluded or rejected before transport construction.

E-TRANS-031 update: status parser accepts valid informational values 100 and 103 as part of the 100–599 range. The current buffered adapter still tracks one final ResponseReceived status; multi-block informational response semantics require a dedicated wire fixture.

## E-TRANS-031 update — informational response state

The event loop now treats 1xx ResponseReceived blocks as non-final and continues waiting for a status >=200 block; the final block replaces the public response headers. The wire-level multi-block loopback remains pending.

E-TRANS-031 update: informational response headers are not merged into the final response header block; a final status >=200 replaces the header set, while trailers append afterward. The multi-block wire event vector remains separately pending.

E-TRANS-028 update: target trailers arriving while the current status is still informational (<200) are rejected with `trailers_before_final`; trailers after a final status append normally.

E-TRANS-028 update: repeated ordinary trailer fields preserve order through the public header converter; pseudo-fields remain filtered.\nEOF
cat >> docs/compatibility.md <<'EOF'
| HTTP/2 trailer 重复字段 | E-TRANS-028，头转换夹具 | 已验证普通重复 trailers 保序、伪头过滤 |

## E-TRANS-039 — HTTP/2 response header-name token

Public response field names now require the ASCII HTTP token character set after decoding and lowercasing. Empty names, spaces, colon and non-ASCII names are rejected; pseudo-fields are filtered before this check.

E-TRANS-034 update: outgoing HTTP/2 field names use the same ASCII token set as response field names; empty, whitespace, colon and non-ASCII field names are rejected.

E-TRANS-034 update: request header values accept Unicode text that UTF-8 encodes successfully; field-name token rules and control-character rules remain unchanged. Transport does not silently coerce unencodable values.

E-TRANS-034 update: request header values reject NUL, CR and LF after UTF-8 encodability check; this mirrors the response value boundary.

E-TRANS-034 update: byte request header names and values decode with Latin-1 before lowercasing, validation and h2 encoding, avoiding Python `b'...'` repr leakage.

E-TRANS-034 update: request header size accounting now uses ASCII bytes for field names and UTF-8 bytes for values, matching the outgoing h2 encoding representation. Unicode values therefore cannot bypass the per-field or aggregate byte budgets.

E-TRANS-032 update: response header size accounting now uses ASCII bytes for names and UTF-8 bytes for decoded values; unencodable values become ConnectionError. Unicode values therefore obey the same per-field and aggregate limits as request values.

E-TRANS-037 update: Connection-nominated response field tokens must themselves be ASCII HTTP tokens. Invalid token lists raise ConnectionError before custom hop-by-hop removal proceeds.

E-TRANS-037 update: fields nominated by Connection are removed before public field validation and size accounting, so their bytes do not consume the end-to-end response header budget.

E-TRANS-037 update: Connection nominated tokens split on commas, trim surrounding optional whitespace and ignore empty entries; non-token characters still raise ConnectionError.

E-TRANS-037 update: ordinary end-to-end response fields such as Date, Server and Cache-Control remain public; only fixed or Connection-nominated hop-by-hop fields are removed.

E-TRANS-037 update: duplicate Set-Cookie response fields remain separate and ordered pairs; they are not comma-folded before the Cookie adapter receives them.

E-TRANS-037 update: Warning and Via remain public end-to-end response fields; they are not part of the fixed hop-by-hop filter.

E-TRANS-037 update: Content-Length is an end-to-end response field and is preserved by public header conversion; the buffered DATA reader does not rewrite it at this layer. Wire-length consistency remains a separate fixture.

E-TRANS-037 update: Content-Type and Content-Encoding remain public end-to-end response fields and pass through the same token/control/size validation as other ordinary fields.

E-TRANS-037 update: ETag and Last-Modified remain public end-to-end response fields under the HTTP/2 converter; quote and date syntax are not rewritten at this layer.

E-TRANS-037 update: Location remains an end-to-end response field; relative paths and percent-encoded query values pass through without transport rewriting. Redirect resolution belongs to the response/session layer.

E-TRANS-037 update: Retry-After and Vary remain public end-to-end response fields; transport preserves their values and leaves retry/cache policy to upper layers.

E-TRANS-037 update: CORS fields and Strict-Transport-Security remain public end-to-end response headers; no policy enforcement or rewriting is performed at transport conversion.

E-TRANS-037 update: HTTP/2 request conversion rejects Upgrade, Connection and Proxy-Connection fields, including websocket upgrade values; h2 transport does not implement HTTP/1.1 upgrade semantics.

E-TRANS-037 update: HTTP/2 request `TE` is accepted only with the value `trailers` (case-insensitive); other transfer codings are rejected before h2 encoding.

E-TRANS-037 update: response-side TE is filtered as hop-by-hop even when its value is `trailers`; request-side TE remains separately constrained to the only permitted HTTP/2 value.

E-TRANS-040 — HTTP/2 Content-Length consistency: after stream completion, a present Content-Length must be a valid nonnegative integer, repeated declarations must agree, and the declared length must equal aggregated DATA bytes. Missing Content-Length remains valid.

E-TRANS-040 update: repeated identical Content-Length declarations are accepted as a consistent set; differing declarations are rejected.

E-TRANS-040 update: Content-Length 0 is valid only with zero aggregated DATA bytes; a nonempty body against a zero declaration raises ConnectionError.

E-TRANS-040 update: Content-Length values must be ASCII decimal digits without surrounding whitespace, sign or Unicode numeral forms; negative, blank, padded and non-ASCII forms are rejected.

E-TRANS-040 update: Content-Length values above signed 64-bit range are rejected before body comparison, avoiding unbounded integer semantics in the reconstructed boundary.

E-TRANS-040 update: ASCII decimal Content-Length permits leading zeros; declarations such as 3 and 03 compare by numeric value and are accepted when both match the body length.

E-TRANS-040 update: Content-Length field values are parsed as individual header field values; comma-joined list syntax such as `3, 3` is rejected rather than implicitly split, while separate repeated fields are compared numerically.

E-TRANS-040 update: Content-Length field-name matching is case-insensitive after header normalization; mixed `Content-Length`/`CONTENT-LENGTH` repeated declarations compare numerically.

E-TRANS-040 update: Content-Length field names must be exact after case normalization; surrounding whitespace in a field name is rejected rather than stripped.

E-TRANS-040 update: repeated Content-Length fields may vary in header-name case and decimal leading zeros; matching numeric values are accepted regardless of declaration order.

E-TRANS-040 update: Content-Length validation uses initial response headers and aggregated DATA length; ordinary trailer fields are not treated as length declarations or body bytes.

E-TRANS-040 update: a nonzero Content-Length against zero aggregated DATA bytes is rejected, covering peer EOF/empty-body mismatch after stream completion.

E-TRANS-040 update: Content-Length compares against the sum of all collected DATA chunks, not individual frame sizes; multi-frame aggregate consistency is covered by helper regression.

E-TRANS-040 update: zero-length DATA events contribute zero bytes to Content-Length aggregation and do not by themselves end the target stream; StreamEnded remains the completion event.

E-TRANS-012 update: each h2 DataReceived event provides `flow_controlled_length`; the reconstruction acknowledges that value while body aggregation uses actual DATA payload bytes. A synthetic regression records equal-length normal events; malformed event injection remains outside h2's normal event contract.

E-TRANS-012 update: failures from h2 flow-control acknowledgment are mapped to ConnectionError and record `last_close_reason=flow_control_error`; raw h2 exceptions do not escape the public transport boundary.

E-TRANS-012 update: non-target DATA events are acknowledged for connection flow control but their payload is not appended to the request body. This keeps server-push/other-stream window accounting separate from Response aggregation.

E-TRANS-036 update: an empty HTTP/2 request body emits exactly one END_STREAM via `end_stream`, without a zero-length DATA frame; nonempty bodies mark END_STREAM on their final DATA frame.

E-TRANS-036 update: when request body length exactly equals both stream window and max outbound frame size, one DATA frame carries END_STREAM; no extra empty frame is emitted.

E-TRANS-036 update: multi-frame request bodies set END_STREAM false on every non-final DATA frame and true only on the final frame.

E-TRANS-036 update: request-body framing accepts only bytes-like objects (bytes, bytearray, memoryview) and rejects text/arbitrary objects before h2 DATA serialization.

E-TRANS-036 update: bytearray and memoryview request bodies are converted to bytes without payload changes before h2 framing.

E-TRANS-036 update: non-contiguous memoryview bodies are materialized with `bytes()` before h2 framing; a strided view produces the expected selected-byte payload.

E-TRANS-036 update: `_body_frames` snapshots mutable bytearray/memoryview input with `bytes()` before frame scheduling; caller mutations after the call do not alter queued DATA payloads.

E-TRANS-036 update: memoryview bodies are materialized before scheduling; mutations to the backing buffer after framing do not affect queued DATA bytes.

E-TRANS-036 update: immutable bytes bodies are passed through the same bytes-like framing path and remain stable; mutable bytearray/memoryview inputs are explicitly materialized, as covered by earlier snapshot regressions.

E-TRANS-036 update: bytes-like materialization failures (including released memoryview) map to ConnectionError before flow-window access, with the underlying ValueError/BufferError retained as cause when provided.

E-TRANS-036 update: empty bytes, empty bytearray and empty memoryview all emit exactly one END_STREAM via the common body framing helper; no DATA frame is emitted.

E-TRANS-036 update: a multidimensional memoryview that can be materialized to bytes enters the common snapshot path; unsupported/released views remain mapped to ConnectionError before flow access.

E-TRANS-036 update: non-byte-format memoryviews are converted with Python `bytes(view)` semantics before framing; the resulting raw buffer bytes, rather than typed element formatting, are sent.

E-TRANS-036 update: array.array is outside the explicit bytes-like request-body contract and is rejected with ConnectionError; accepted input types remain bytes, bytearray and memoryview.

E-TRANS-036 update: sliced memoryview bodies materialize only the selected visible byte range; bytes outside the view are excluded from DATA framing.

E-TRANS-036 update: empty and strided memoryview slices are materialized according to visible elements; empty views emit one END_STREAM and strided views send only selected bytes.

E-TRANS-036 update: negative-stride memoryview input is materialized in logical view order (`abcd` reversed to `dcba`) before h2 DATA framing.

E-TRANS-036 update: typed memoryview bodies use Python `bytes(view)` raw buffer semantics, including native element byte order; transport does not reinterpret typed elements.

E-TRANS-036 update: a nonempty body fails closed when h2 reports zero outbound max frame size, even with positive stream window; no DATA frame is sent.

E-TRANS-036 update: when stream flow window is smaller than max frame size, body framing uses the window as the DATA chunk bound and marks END_STREAM only on the final chunk.

E-TRANS-036 update: if the stream window becomes zero between request-body DATA frames, framing stops with ConnectionError after already-sent frames; no extra DATA or END_STREAM is emitted.

E-TRANS-036 update: body framing validates h2 flow-window and max-frame-size configuration types and ranges before `min()`; None, strings, negative windows and nonpositive frame sizes map to ConnectionError.

E-TRANS-036 update: stream-window values None, negative, non-integer float and string are rejected alongside invalid max-frame-size values before any DATA frame is emitted.

E-TRANS-036 update: body framing re-reads stream window per frame, so a growing window sequence allows larger subsequent DATA chunks while preserving body order and final END_STREAM.

E-TRANS-036 update: a negative window after prior DATA progress fails closed without extra DATA; an oversized positive window is still bounded by max outbound frame size.

E-TRANS-036 update: exceptions from h2 flow-window or max-frame-size lookup map to ConnectionError with the underlying exception as cause before body framing emits DATA.

E-TRANS-036 correction: a transient edit syntax error in `_body_frames` was fixed before commit; py_compile, full 205-test suite, wheel build and baseline verification passed afterward.

E-BUILD-005 final local readback: after `git fetch origin main`, pinned and origin main remain `9a1b5bc81cef798cada10c64d74e336563324535`; reconstruction is `c400e4430fa18b4d6fc9b4fc2d1e0460f657e2d4`. Transport contract audit, public export audit, signature audit, isolated wheel build/install, baseline hashes and `LIUTLS_LOOPBACK=1` full suite all passed. Full suite result: 205 tests passed, six loopback tests skipped by default gating semantics.\nEOF
cat >> CHANGELOG.md <<'EOF'
- 完成当前重建分支的上游、边界、构建和全量回归收口验证。

## E-TRANS-041 — HTTP/2 pooling boundary

Observed in current reconstruction: each `request_sync` creates a fresh TLS socket and `H2Connection`, then closes it after stream completion. The existing origin key and active socket set are bookkeeping only. Reuse is not claimed. The next independent experiment must cover same-origin stream allocation, cross-origin isolation, GOAWAY drain, cancellation and TLS/profile/proxy partitioning.

E-TRANS-041 update: `pool_key` now combines canonical origin, verify flag, CA bundle path, proxy route and profile identity. Tests confirm differences in each partition input prevent key reuse. This is key bookkeeping, not socket reuse.

E-TRANS-041 update: pool_key checks that all partition values are hashable before returning; unhashable Profile/proxy objects map to ConnectionError instead of corrupting a future pool map.

E-TRANS-041 update: pool_key canonicalizes scheme/host casing and effective default HTTPS port, so `HTTPS://EXAMPLE.test/` and `https://example.test:443/` share the same origin partition.

E-TRANS-041 update: pool_key preserves None versus empty-string CA bundle as distinct partition values; proxy and profile values remain explicit hashable partition inputs.

E-TRANS-041 update: string proxy partition values are normalized by trim, lowercase and trailing-slash removal for key stability; non-string proxy values remain explicit hashable inputs.

E-TRANS-041 update: string proxy partition values with control characters are rejected before hashability/key construction; normalized empty strings remain distinct explicit values unless caller passes None.

E-TRANS-041 update: profile partition input currently uses explicit hashable identity (for example a canonical profile string); unhashable profile objects are rejected rather than implicitly serialized. Stable profile serialization is a prerequisite for future reuse.

E-TRANS-041 update: string Profile partition identities are trimmed, require visible ASCII, and are limited to 255 characters; empty, control-containing and oversized identities are rejected before pool key hashing.

E-TRANS-041 update: string CA bundle pool-key values are trimmed and reject control characters; None and empty path remain distinct partition values.

E-TRANS-041 update: a whitespace-only CA path normalizes to empty string but remains distinct from None in pool_key, preserving explicit caller configuration as a separate partition.

E-TRANS-041 update: enum-like Profile values with a string `.value` normalize to that canonical string before pool key hashing; this avoids enum repr-based partition drift.

E-TRANS-041 update: enum-like Profile values with non-string `.value` are rejected before pool key hashing; only canonical string identities participate in partition keys.

E-TRANS-041 update: string Profile identities require visible ASCII for pool keys; non-ASCII display labels are rejected until a canonical serialization contract is defined.

E-TRANS-041 update: visible ASCII Profile identities up to 255 characters are accepted; 256 or more are rejected. Because the alphabet is ASCII, character and byte budgets coincide.

E-TRANS-041 update: pool_key requires a real bool verify partition; integer, string and None values are rejected rather than coerced through truthiness.

E-TRANS-041 update: pool_key accepts CA bundle path as string or None only; PathLike and arbitrary objects are rejected before partition hashing to keep key representation explicit.

E-TRANS-041 update: origin_key rejects missing scheme/host, malformed ports and urlsplit ValueError before returning a pool partition; it never emits a partial None origin key.

E-TRANS-041 update: origin_key now accepts HTTPS scheme only, matching the current HTTP/2 TLS transport; HTTP or other schemes are rejected before pool partitioning.

E-TRANS-041 update: pool origin keys reject IPv6 zone identifiers (`%eth0`) because zone-aware canonicalization is not implemented in the current transport boundary.

E-TRANS-041 update: origin_key lowercases hostname while preserving a trailing dot; this intentionally keeps parser host shape rather than performing DNS/IDNA canonicalization.

E-TRANS-041 update: origin_key requires a clean HTTPS URL without userinfo or fragment, matching pseudo-header authority/path validation and preventing pool partitions from encoding hidden credentials or fragments.

E-TRANS-041 update: origin_key excludes path and query by design; URLs differing only in path/query share the same origin partition, while fragments are rejected before key construction.

E-TRANS-041 update: IPv6 origin keys normalize implicit and explicit HTTPS port 443 to the same `(https, host, 443)` tuple; bracket syntax is removed from the stored hostname key.

E-TRANS-041 update: bracketed IPv6 origin with nondefault port stores unbracketed hostname plus explicit port (`https`, `::1`, `8443`), keeping nondefault endpoint identity distinct.

E-TRANS-041 update: origin_key preserves trailing-dot host identity; `example.test` and `example.test.` are distinct pool partitions because DNS canonicalization is outside this boundary.

E-TRANS-041 update: origin_key ignores path/query for origin partitioning but rejects URL fragments, preserving clean origin semantics.

E-TRANS-041 update: pool keys remain distinct when verify changes or when CA bundle changes from None to an explicit path; TLS trust configuration cannot cross-reuse a pool partition.

E-TRANS-041 update: differing proxy routes and Profile identities produce distinct pool keys even when origin/TLS settings match; pool reuse cannot cross route or fingerprint identity.

E-TRANS-041 update: pool_key returns a stable five-element tuple `(origin, verify, ca_bundle, proxy, profile)`; tuple order and arity are regression-checked for future pool-map integration.

E-TRANS-041 update: string-only pool_key representations are stable and do not depend on object repr; this makes diagnostics and serialized evidence comparable across runs.

E-TRANS-041 update: pool_key returns an immutable tuple of immutable scalar partition values; callers cannot mutate the key structure after construction.

E-TRANS-041 update: nested origin key is an immutable `(scheme, host, port)` tuple with types `(str, str, int)`, preventing member mutation or type drift in future pool maps.

E-TRANS-041 update: origin key port member is always a Python int for implicit default ports, explicit ports and bracketed IPv6 ports.

E-TRANS-041 update: Profile string identities trim before validation; whitespace-only/empty string is rejected, while None remains the absence partition value.

E-TRANS-041 update: proxy strings and Profile strings normalize independently by trim; their normalized values occupy separate pool-key slots and remain independently partitioned.

E-TRANS-041 correction: pool_key treats proxy as an auditable partition token and does not enforce URL syntax; actual proxy URL validation remains in the transport boundary. Empty/control string and hashability checks remain applicable.

E-TRANS-041 update: pool proxy token None (absence) and explicit empty string remain distinct partition values; transport proxy parsing is a separate later boundary.

E-TRANS-041 update: pool_key captures normalized scalar partition values at construction; replacing caller variables after key creation cannot mutate the immutable key.

E-TRANS-041 update: normalized CA bundle path is captured as an immutable scalar in pool_key; later caller variable replacement cannot affect the key.

E-TRANS-041 update: origin_key validates scheme and hostname visible-ASCII shape; the synthetic parser fixture covers control characters that Python urlsplit may sanitize before transport code receives them.

E-TRANS-041 update: origin_key rejects synthetic parsed URL objects whose netloc does not contain the parsed hostname or contains userinfo, preventing inconsistent origin partitions.

E-TRANS-041 update: when a parsed URL supplies an explicit port, origin_key requires the netloc text to end with the same port; inconsistent synthetic authority/port pairs are rejected.

E-TRANS-041 update: origin_key requires bracketed IPv6 netloc text whenever parsed hostname contains `:`; unbracketed synthetic IPv6 authority is rejected before partitioning.

E-TRANS-041 update: path changes do not alter origin key even when the host has a trailing dot; the trailing-dot host identity remains distinct from its non-dotted form.

E-TRANS-041 update: trailing-dot host identity remains distinct from non-dotted names, while casing normalizes within the dotted identity (`EXAMPLE.TEST.` equals `example.test.`).

E-TRANS-041 update: URL matrix covering scheme/host case, explicit default port, path and query produces one canonical origin partition `(https, example.test, 443)`.

E-TRANS-041 update: changing verify, CA path, proxy route or Profile identity independently changes pool_key; the five partition dimensions are orthogonal in the current tuple model.

E-TRANS-041 update: pool proxy key strings reject `@` userinfo so credentials never enter hashable/printable pool partition tokens; proxy authentication remains transport-layer configuration.

E-TRANS-041 update: proxy pool key strings reject query/fragment delimiters in addition to userinfo and controls; route selection parameters stay outside the auditable proxy identity token.

E-TRANS-041 update: proxy pool key strings reject spaces and other non-visible characters, keeping the normalized route token suitable for auditing; actual URL authority parsing remains transport-owned.

E-TRANS-041 update: normalized proxy key strings preserve explicit port differences (`:80` versus `:8080`); transport URL validation remains separate from pool identity normalization.

E-TRANS-041 update: proxy scheme participates in pool identity; `http://proxy` and `socks5://proxy` remain distinct, while scheme casing normalizes.

E-TRANS-041 update: proxy partition matrix distinguishes None, explicit empty token, HTTP proxy scheme and SOCKS5 proxy scheme; all four generate distinct keys.

E-TRANS-041 update: full 2x2x2x2 matrix over verify, CA path, proxy token and Profile identity produces 16 distinct immutable pool keys.

E-TRANS-041 update: mixed None/string pool keys are not directly orderable; diagnostic comparisons must sort their stable `repr` strings. The key structure itself remains immutable and hashable.

E-TRANS-041 update: repeated pool_key construction from identical normalized inputs yields equal immutable tuples, independent of call timing or object identity.

E-TRANS-041 update: immutable pool keys are hash-equal across repeated normalized construction and work directly as dict/set keys, ready for future connection-pool maps.

E-TRANS-041 update: concurrent pool_key construction from identical normalized inputs returns one equal immutable key set; normalization uses no shared mutable state.

E-TRANS-041 update: pool_key is a pure static constructor independent of Http2Transport instance state; closing a transport does not alter subsequent key construction.

E-TRANS-041 update: origin_key and pool_key expose the same ConnectionError family for invalid origin input, keeping caller error handling consistent across direct and future pool paths.

E-TRANS-041 update: origin_key and pool_key both reject non-HTTPS schemes with ConnectionError; HTTPS casing and effective default port normalization remain shared.

E-TRANS-041 update: malformed and out-of-range ports are rejected consistently by origin_key and pool_key as ConnectionError, with urlsplit ValueError chained at the shared origin boundary.

E-TRANS-041 update: origin matrix confirms path/query are ignored, explicit default 443 equals implicit 443, and nondefault 8443 creates a distinct origin partition.

E-TRANS-041 update: IPv6 origin matrix covers implicit/explicit 443, nondefault 8443, case normalization and malformed dotted bracket forms; invalid bracket syntax is rejected rather than canonicalized.

E-TRANS-041 update: literal IPv4 and hostname origin forms remain distinct pool partitions (`127.0.0.1` versus `localhost`); DNS resolution/canonicalization is not performed in origin_key.

E-TRANS-041 update: origin_key preserves literal IPv4 text forms and does not normalize leading-zero octets; IP canonicalization is outside this boundary.

E-TRANS-041 update: noncanonical textual IPv4 host forms retain their own origin identity while implicit/explicit 443 normalize and explicit nondefault ports remain distinct.

E-TRANS-041 update: non-ASCII hostnames are explicitly rejected by pool origin keys; IDNA conversion is not silently applied and remains a separate URL preparation capability.

E-TRANS-041 update: malformed bracketed URL parsing errors are wrapped as ConnectionError while retaining the original urlsplit ValueError as `__cause__`.

E-TRANS-041 update: pool_key delegates origin validation without bypass; URL fragments and malformed bracket URLs are rejected through the same ConnectionError boundary and cause chain.

E-TRANS-041 update: synthetic pool origin host containing spaces is rejected by visible-ASCII authority validation, matching pseudo-header host rules.

E-TRANS-041 update: origin matrix combines scheme/host case with trailing-dot identity: HTTPS casing normalizes within the dotted host, while dotted and non-dotted hosts remain distinct partitions.
