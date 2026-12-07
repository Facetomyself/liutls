# 架构与目录

| 路径 | 职责 | 状态 |
| --- | --- | --- |
| `wheels/`, `demo/`, `assets/` | 上游分发参考与样例 | 保留，样本固定 |
| `docs/evidence/` | 输入清单、主张、索引 | 初始基线 |
| `tools/`, `tests/` | 样本校验、离线回归 | 已建立 |
| `src/liutls/` | Python 公共 API、请求和响应、异常、会话配置 | 映射已实现 |
| `crates/` | 网络传输适配与 Python 绑定 | 计划 |

## 计划模块边界

公共 API → 请求规范化、Cookie、重定向、代理策略 → 传输接口 → DNS / 连接 / TLS / HTTP。协议协商与连接池通过显式状态和配置传递。传输可注入，以便独立验证封装层。交互时序与线协议验收独立于 API 类型验收。

### 首个实现切片

`src/liutls/structures.py` 独立实现映射契约。`pyproject.toml` 和 `setup.cfg` 将新实现打包为 `liutls-reconstruction`，导入名为 `liutls`；构建范围仅含 `src/`，参考 wheel 留在仓库，安装验证使用独立目标目录。

`src/liutls/status_codes.py` 集中维护公开状态别名，`src/liutls/exceptions.py` 集中维护公开异常及请求上下文；两者由包入口统一导出。

`src/liutls/models.py` 增加离线请求准备，独立于后续会话与传输；multipart 序列化由 `src/liutls/_multipart.py` 负责。

`src/liutls/_response.py` 将缓冲传输结果或 `next_chunk` / `anext_chunk` 流转换为公开响应模型；`models.py` 暴露公共类型。

`src/liutls/cookies.py` 管理 Cookie 作用域与变更状态，并在响应和传输数据之间转换。

`src/liutls/_session_policy.py` 将代理、超时与 CA 配置整理为传输输入，并同步 Cookie 容器；本层仅处理配置与状态。

`src/liutls/sessions.py` 负责公开会话生命周期，将请求模型、会话策略与响应模型接入可注入适配器；当前传输由 `_core_session` 注入。

`src/liutls/api.py` 提供顶层 HTTP 方法；缓冲请求由上下文管理会话，流式请求由响应关闭回调释放会话。

`src/liutls/_http1.py` provides the default direct HTTP/1.1 adapter using the standard library; transport injection remains available.

默认 HTTP/1.1 适配器逐跳处理重定向，收集历史；跨源跳转时移除绑定到原始源的请求头。

HTTP/1.1 适配器管理线路 Cookie；每跳按当前 URL 计算请求头并提取响应 Cookie，公开会话容器同步已接受的新增与更新。

逐跳 Cookie 变更包含新增、更新和按域名、路径、名称标识的删除记录；会话按响应历史顺序应用。

HTTPS 直连由标准库 TLS 实现；适配器在握手后采集协商元数据并交给 `TlsInfo`。

`tests/test_tls_loopback.py` 使用临时证书及回环服务器，独立验证默认 HTTPS 适配器的信任与握手行为。

HTTPS 适配器加载调用方配置的 PEM 客户端证书；跨源重定向清除客户端身份配置。

HTTP 目标可经显式配置的普通 HTTP 代理转发；代理建连失败直接报错。

对 HTTPS 目标，标准库适配器通过配置的普通 HTTP 代理建立 CONNECT 隧道，并在隧道内对源站建立 TLS。

CONNECT 将显式 `Proxy-Authorization` 独立交给代理握手，隧道内源站请求使用单独的请求头集合。

会话层统一规范化 HTTP 版本别名，适配器按规范值分派协议。

构建验收使用 `tools/check_wheel.py`，源码构建、产物检查和安装验证分布于独立临时目录。

`.github/workflows/reconstruction.yml` 在平台矩阵中调用离线样本与构建验收工具，并单独运行回环用例。

`src/liutls/profiles.py` 定义协议配置的值对象、预设名称与序列化边界；传输配置接入独立验收。

会话将 Profile 解析为规范名与覆盖字典；默认 HTTP/1.1 适配器对自定义配置提前返回能力错误。

`src/liutls/_transport_contract.py` 保存 Python 与原生传输之间的类型协议；`tools/check_transport_contract.py` 校验四平台 stub 一致性。

`src/liutls/_http2.py` 为 `h2` 可选依赖提供直连 HTTPS/HTTP2 传输基线；会话按 `http_version=h2` 选择该适配器。

`src/liutls/_http3.py` 隔离 HTTP/3 QUIC 能力；会话按 `h3` 和 `h3_only` 选择该边界，当前不打开 UDP。

HTTP/2 当前先完成缓冲 DATA 到公开 Response 流接口的适配，保留后续窗口和背压实现边界。

HTTP/2 客户端对每个 DATA frame 发送流控确认；回环夹具按当前窗口分块发送响应。

HTTP/2 传输对象用锁保护活动 socket 集合，关闭后拒绝新请求；当前保留每请求新连接的明确边界。

HTTP/2 TLS 握手后将活动 socket 集合从 raw socket 原子切换到 SSLSocket，关闭路径覆盖当前读取对象。

HTTP/2 活动 socket 附带规范化 origin key 供后续连接池分区；当前请求结束即关闭连接，不复用。

HTTP/2 传输保留最近一次关闭原因用于证据与动态差分记录。

### HTTP/2 连接池前置契约（待实现）

当前请求模型为每次请求独立 TLS socket 和 `H2Connection`，请求结束后释放 socket。后续连接池实现必须按 `(scheme, hostname, effective_port, verify, ca_bundle_path, client_identity, proxy_route, profile)` 分区；不同 key 不共享 TLS 会话或 h2 状态。复用连接必须为每个请求分配独立 stream，路由响应事件按 stream ID 隔离，GOAWAY 后停止新 stream，活动 stream 完成后关闭连接。当前 `origin_key` 只用于生命周期 bookkeeping，不代表复用已经完成。
