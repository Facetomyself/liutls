# 兼容矩阵

基线：`9a1b5bc81cef798cada10c64d74e336563324535`；各项状态见下表。

| 能力 | 验收口径 | 证据阶段 | 重建阶段 |
| --- | --- | --- | --- |
| 公开导出、函数签名、类型声明 | 归档接口清单与调用契约逐项比对 | 四平台 `__all__` 已提取，签名与类型声明分项验收 | 61 / 61 个公开名称已导出 |
| 请求序列化、响应、Cookie、异常 | 固定输入和本地回执差分 | 待验证 | 待实现 |
| Session / AsyncSession | 生命周期、并发、取消、流式读取 | 待验证 | 待实现 |
| 代理与连线选择 | 显式代理、环境代理、绕过及 TCP/UDP 目的地址 | Python 静态基线；运行待验 | 待实现 |
| TLS、HTTP/1.1、HTTP/2、HTTP/3 | 协商、错误、连接状态与服务端观测 | 待验证 | 待实现 |
| 平台构建 | Linux aarch64/x86_64、macOS arm64、Windows x86_64 | 上游归档存在 | 待构建 |

| 首批契约 | 基线 | 当前状态 |
| --- | --- | --- |
| `CaseInsensitiveDict`、`LookupDict` | E-API-001，静态源码 | 已实现并覆盖 3 项回归；原包运行差分待验 |
| `codes` 状态别名、公开异常和警告 | E-API-002，四平台 AST | 全量别名与直接继承关系已对照；传输错误映射待实现 |
| `Request` / `PreparedRequest` | E-API-003 | URL、请求头、JSON、表单、字节与可读请求体、认证和钩子已实现；multipart 见 E-API-004，运行差分待验 |
| multipart 请求体 | E-API-004，静态规格与独立 MIME 解析 | 已实现；含换行的部件头显式报错；原包运行差分待验 |
| 缓冲 `Response` / `TlsInfo` | E-API-005，静态规格与合成夹具 | 已覆盖状态、重定向元数据、响应头、文本、JSON、TLS 元数据；Cookie 适配和原包差分待验 |
| 同步与异步响应流 | E-API-006，合成传输流 | 已验证分块、缓冲重读、增量解码、提前关闭及异步取消；真实线路与原包差分待验 |
| Cookie 容器与响应适配 | E-API-007，静态规格与合成夹具 | 已覆盖作用域、冲突、复制、合并及传输数据转换；会话同步与线路策略待验 |
| 会话配置与 Cookie 同步 | E-API-008，静态规格与模拟适配器 | 已覆盖代理配置优先级、超时、CA 路径、Cookie 同步与失败重试；公开会话接入及线路验证待完成 |
| `Session` / `AsyncSession` | E-API-009，静态规格与模拟适配器 | 已验证请求分派、响应钩子和关闭；默认传输、配置映射和原包差分待验 |
| 顶层 HTTP 方法 | E-API-010，静态规格与模拟会话 | 已覆盖参数分派、重定向默认值及缓冲/流式会话关闭；真实线路待验 |
| 默认 HTTP/1.1 直连 | E-TRANS-001，模拟连接与本地回环 | 已验证同步缓冲、同步流式、异步缓冲；TLS、代理、重定向与 Cookie 线路行为待验 |
| HTTP/1.1 重定向 | E-TRANS-002，模拟逐跳回执 | 已覆盖跳转上限、跨源头部隔离、方法与请求体及中间流关闭；原包差分待验 |
| HTTP/1.1 Cookie 收发 | E-TRANS-003，逐跳夹具与回环 | 已覆盖接收、重定向后重发、域与路径及 Secure；删除同步、SameSite 和原包差分待验 |
| HTTP/1.1 Cookie 删除同步 | E-TRANS-004，模拟逐跳回执 | 已验证 Max-Age=0、路径隔离、下一跳与公开容器同步；原包差分待验 |
| HTTPS 信任校验与 TLS 元数据 | E-TRANS-005，模拟与本地回环 | 已验证 CA 信任、主机名校验、TLS 版本、密码套件及 ALPN；会话复用和原包差分待验 |
| HTTPS 回环复验 | E-TRANS-005 | 通过 `LIUTLS_LOOPBACK=1` 复现，默认离线套件跳过 |
| HTTPS 客户端证书 | E-TRANS-006，回环双向 TLS 与模拟 TLS 边界 | 回环验证服务端认证客户端；模拟连接验证加载失败与跨源身份隔离；原包差分待验 |
| HTTPS 跨源客户端证书隔离 | E-TRANS-006，双 HTTPS 回环服务 | 已验证端口变化后目标收到 HTTP 请求且客户端证书为空；原版差分待验 |
| HTTPS CA 配置错误 | E-TRANS-005，模拟 TLS 边界 | 已验证统一为 `SSLError`、保留异常链、连接构造前返回 |
| 会话超时边界 | E-API-008 | NaN、无穷值及毫秒换算溢出返回 `ValueError` |
| HTTP 正向代理 | E-TRANS-007，模拟连接与双端回环 | 已验证目标序列化、代理地址选择、建连失败和 HTTP 实际转发；HTTPS CONNECT 与原包差分待验 |
| HTTPS 经 HTTP CONNECT | E-TRANS-008，模拟连接 | 已验证代理地址、隧道目标、头部隔离与失败清理；真实隧道及原包差分待验 |
| HTTPS CONNECT 回环验收 | E-TRANS-008 | 已验证可信 CA 成功、未知 CA 失败、代理 403 后源站请求数维持原值；原版差分待验 |
| CONNECT 代理认证头 | E-TRANS-008，模拟连接与回环 | 已验证显式认证头仅发送至代理；控制字符与非 ASCII 值提前报错；407 协商待验 |
| HTTP/1.1 响应体截断 | E-TRANS-009，模拟响应 | 已验证缓冲与流式读取的错误映射和连接释放；线路差分待验 |
| HTTP/1.1 实际报文截断 | E-TRANS-009，回环服务 | 缓冲与流式均识别长度截断及分块截断；完整分块对照正常；原包差分待验 |
| HTTP 版本参数 | E-API-011，四平台 AST 与模拟传输 | 已验证别名、覆盖优先级及提前报错；HTTP/2、HTTP/3 线路待实现 |
| 重建版 wheel CI | E-BUILD-002 | 第二轮：Linux x86_64/Python 3.9、Linux ARM64 与 Windows x64 通过；Linux x86_64/Python 3.12 的 mTLS 回环断言已修正，复跑待核验；macOS 回执待核验 |
| 公开导出覆盖 | E-API-012，四平台 AST 与重建版导入 | 61 / 61；名称覆盖与行为兼容分别验收 |
| Profile 配置模型 | E-API-013，四平台 AST 与离线夹具 | 已实现规范名、字段、合并与序列化；传输适配及线路指纹待验 |
| Profile 传输映射 | E-API-014，模拟同步与异步适配器 | 已验证规范名和覆盖字典的分派；标准库默认走常规协议栈，实际线路指纹待验 |
| Wheel 字节复验 | E-BUILD-003，两次独立临时构建 | 同一工具链两次 SHA-256 一致；跨平台哈希对照待验 |
| 公开可调用签名 | E-API-015，四平台 AST | API、会话、响应、Profile 的参数形状全量通过；运行时语义分项验收 |
| 原生传输边界 | E-API-016，四平台 `_core.pyi` AST | 五个核心类型及 `list_presets` / `runtime_pid` 入口已登记；Rust 行为差分待验 |
| HTTP/2 直连基线 | E-TRANS-010，协议模块与能力夹具 | 已接入可选 h2、ALPN 选择和缓冲请求边界；HTTP/2 回环、流式、代理与指纹差分待验 |
| HTTP/2 回环互操作 | E-TRANS-010 | 已验证 TLS ALPN `h2`、GET 路径、状态和响应体；流式、代理、指纹及原包差分待验 |
| HTTP/3 能力边界 | E-TRANS-011，传输选择夹具 | 已登记 h3/h3_only、aioquic 依赖和无 UDP 副作用边界；QUIC 实现待完成 |
| HTTP/2 stream 生命周期 | E-TRANS-010，离线适配器夹具 | 已接入缓冲 DATA 到公开流接口的转换；真实背压与增量调度待验 |
| HTTP/2 流式回环 | E-TRANS-010，本地 ALPN h2 服务 | 已验证 buffered 与 `stream=True` 两条响应路径；窗口背压与原包差分待验 |
| HTTP/2 请求体 | E-TRANS-010，本地 ALPN h2 服务 | 已验证 POST DATA、END_STREAM、缓冲响应和公开流；窗口背压及原包差分待验 |
| HTTP/2 ALPN 守卫 | E-TRANS-010，模拟 TLS socket | 已验证协商非 h2 时不发送 preface 并关闭连接；真实协议差分待验 |
| 可选协议依赖 | E-BUILD-004 | `http2` / `http3` extra 和 CI 固定版本已登记；Python 3.10 CI 安装协议依赖；HTTP/3 完整实现待验 |
| HTTP/2 连接错误映射 | E-TRANS-010，边界实现 | TLS 配置与 TCP 连接错误已分层映射；读取超时与原包差分待验 |
| HTTP/2 读取超时 | E-TRANS-010，模拟 socket | 已验证 frame receive timeout 到 `ReadTimeout` 的映射和连接清理；真实线路差分待验 |
| HTTP/2 多帧 DATA | E-TRANS-010，本地 ALPN h2 服务 | 已验证多帧响应聚合、窗口确认和公开流读取；持续背压与原包差分待验 |
| HTTP/2 多帧 DATA | E-TRANS-010，本地 ALPN h2 服务 | 已验证多帧响应聚合与公开流读取；WINDOW_UPDATE/持续背压与原包差分待验 |
| 上游同步检查 | E-SYNC-001，Git refs 与差异摘要 | 上游 main 未变化；持续同步流程已纳入维护约束 |
| 可重复上游 ref 审计 | E-SYNC-002，Git ref 与差异脚本 | pinned main 与 origin/main 一致；脚本已接入 CI |
| HTTP/2 WINDOW_UPDATE | E-TRANS-012，本地 ALPN h2 服务 | 已验证 DATA 确认、窗口更新和多帧响应；持续背压、大体量和原包差分待验 |
| HTTP/2 代理失败闭环 | E-TRANS-013，离线适配器夹具 | 已验证 proxy 与 proxies 配置在 h2 下提前报错且不直连；代理传输待实现 |
| HTTP/2 传输生命周期 | E-TRANS-014，离线状态夹具 | 已验证幂等关闭、关闭后拒绝新请求和活动 socket 清理；连接池复用待验 |
| HTTP/2 超初始窗口实验 | E-TRANS-012 | 实验夹具未正确推进服务端窗口，已恢复通过版本；不升级客户端结论 |
| HTTP/2 原始 socket 所有权 | E-TRANS-015，模拟 TLS/生命周期夹具 | 已验证 wrap 失败、关闭竞态、集合摘除和双重关闭安全；原包差分待验 |
| HTTP/2 TLS wrap 异常 | E-TRANS-016，模拟 TLS 边界 | 已验证 ssl 错误到 `SSLError` 的映射、异常链和原始 socket 清理 |
| HTTP/2 frame 发送错误 | E-TRANS-017，模拟 socket | 已验证 preface 写入失败映射、异常链和 socket 清理 |
| HTTP/2 TLS socket 所有权交换 | E-TRANS-018，模拟并发边界 | 已验证 raw TCP 到 SSLSocket 的原子替换、失败清理和关闭对象覆盖 |
| HTTP/2 异步取消 | E-TRANS-019，异步状态夹具 | 已验证取消关闭传输并重新抛出 CancelledError；线程内请求中止通道待验 |
| HTTP/2 origin key bookkeeping | E-TRANS-020，离线生命周期夹具 | 已验证默认端口规范化和请求完成后清理；连接复用未实现 |
| HTTP/2 关闭原因 | E-TRANS-021，状态夹具 | 已登记 transport close、peer EOF、读取超时/错误和 ALPN mismatch；原包诊断字段差分待验 |
| HTTP/2 异步取消诊断 | E-TRANS-021，异步状态夹具 | 已验证取消原因记录为 `cancelled` 并关闭传输 |
| HTTP/2 响应头状态 | E-TRANS-022，合成 h2 frame | 已验证无 response headers 时记录诊断并抛出连接级错误；原包异常分类待验 |
| HTTP/2 :status 解析 | E-TRANS-023，客户端解析代码与 h2 编码器边界 | 非数字状态已定义拒绝路径；h2 无法生成 malformed wire fixture，动态回放待验 |
| HTTP/2 :status parser | E-TRANS-023，纯解析夹具 | 已验证 malformed 与合法数值状态；动态 malformed wire 回放仍受 h2 编码器限制 |
| HTTP/2 响应头过滤 | E-TRANS-024，纯转换夹具 | 已验证伪头过滤、普通重复头保序；原包头折叠差分待验 |
| HTTP/2 GOAWAY | E-TRANS-025，h2 事件分支 | 已接入 ConnectionTerminated 诊断和错误映射；真实 GOAWAY 回环待验 |
| HTTP/2 GOAWAY 事件回归 | E-TRANS-025，h2 事件对象 | 已验证事件类型和诊断状态；完整 wire GOAWAY 回环待验 |
| HTTP/2 非目标 stream | E-TRANS-026，事件过滤夹具 | 已验证非目标 DATA 仍确认流控但不进入响应体；server push wire 回放待验 |
| HTTP/2 非目标 stream 结束 | E-TRANS-026，事件过滤夹具 | 已验证非目标 StreamEnded 不结束当前响应；server push wire 回放待验 |
| HTTP/2 非目标响应头 | E-TRANS-026，事件过滤夹具 | 已验证非目标 ResponseReceived 不覆盖状态和头；server push wire 回放待验 |
| HTTP/2 server push | E-TRANS-027，h2 事件边界 | 已登记 PushedStreamReceived 忽略策略和诊断状态；完整 wire 回放待验 |
| HTTP/2 trailers | E-TRANS-028，事件过滤夹具 | 已验证目标 trailers 保序追加、状态不覆盖和非目标隔离；真实 trailer wire 回放待验 |
| HTTP/2 trailer 伪头过滤 | E-TRANS-028，事件转换夹具 | 已验证 trailer 中伪头被剔除、普通字段保留；wire trailer 差分待验 |
| HTTP/2 混合伪头序列 | E-TRANS-024，纯转换夹具 | 已验证伪头交错时普通头保序输出 |
| HTTP/2 头值规范化 | E-TRANS-029，纯转换夹具 | 已验证 byte 头名/值 Latin-1 解码、伪头过滤和字符串输出 |
| HTTP/2 非目标事件诊断 | E-TRANS-030，事件边界夹具 | 已验证非目标 stream 事件不改变响应并记录诊断原因 |
| HTTP/2 事件分支优先级 | E-TRANS-030，事件边界夹具 | 已验证 GOAWAY 原因优先、server push 独立、普通非目标事件单独诊断 |
| HTTP/2 :status 基数与范围 | E-TRANS-031，纯解析夹具 | 已验证缺失、重复、非法和越界状态拒绝；原包分类差分待验 |
| HTTP/2 响应头控制字符 | E-TRANS-032，纯转换夹具 | 已验证头名/值控制字符拒绝、伪头过滤及 byte 解码 |
| HTTP/2 响应头大小 | E-TRANS-033，纯转换夹具 | 已验证 65,536 字节合计上限和超限错误；原生解码器限制差分待验 |
| HTTP/2 单字段头大小 | E-TRANS-033，纯转换夹具 | 已验证 8,192 字节单字段和 65,536 字节总量双重上限 |
| HTTP/2 头名小写化 | E-TRANS-029，纯转换夹具 | 已验证普通字段名规范化为小写并参与校验和大小统计 |
| HTTP/2 请求头校验 | E-TRANS-034，纯转换夹具 | 已验证小写化、伪头/控制字符拒绝和双重大小上限 |
| HTTP/2 请求头顺序与删除 | E-TRANS-034，纯转换夹具 | 已验证重复头保序、None 值剔除、伪头由 transport 生成 |
| HTTP/2 伪头构造 | E-TRANS-035，纯 URL 转换夹具 | 已验证方法大写、authority/ scheme/path 派生及 fragment 排除 |
| HTTP/2 请求体分帧 | E-TRANS-036，纯 h2 connection 夹具 | 已验证按窗口/最大帧分块和空 body 结束；持续窗口更新发送待验 |
| HTTP/2 零窗口请求体 | E-TRANS-036，纯 connection 夹具 | 已验证不发送数据即失败；自动等待 WINDOW_UPDATE 待实现 |
| HTTP/2 请求伪头归属 | E-TRANS-035，纯请求头夹具 | 已验证用户 `:method` 等伪头拒绝、transport 伪头独立构造 |
| HTTP/2 hop-by-hop 请求头 | E-TRANS-037，纯请求头夹具 | 已验证五类 HTTP/1.1 hop-by-hop 字段拒绝 |
| HTTP/2 响应 hop-by-hop 头 | E-TRANS-037，纯响应头夹具 | 已验证六类 hop-by-hop 字段剔除、普通头保留和顺序稳定 |
| HTTP/2 Connection nominated fields | E-TRANS-037，响应头转换夹具 | 已验证 Connection token 解析及自定义逐跳字段剔除 |
| HTTP/2 authority 校验 | E-TRANS-035，纯 URL 夹具 | 已验证 HTTPS、无 userinfo、authority transport-owned；真实 URL 差分待验 |
| HTTP/2 authority 端口与 IPv6 | E-TRANS-035，URL 解析夹具 | 已验证端口范围、括号 IPv6 和非法 authority 拒绝 |
| HTTP/2 path 校验 | E-TRANS-038，伪头解析夹具 | 已验证 path/query 保留、fragment 排除和控制字符拒绝 |
| HTTP/2 scheme 规范化 | E-TRANS-038，伪头解析夹具 | 已验证 HTTPS 大小写归一化为 `https`，其他 scheme 拒绝 |
| HTTP/2 method token | E-TRANS-035，伪头解析夹具 | 已验证大写、非空、可见 ASCII 约束和控制字符拒绝 |
| HTTP/2 origin-form path | E-TRANS-038，URL 伪头夹具 | 已验证空路径、query、fragment 拒绝、绝对路径拒绝和控制字符边界 |
| HTTP/2 空 authority | E-TRANS-035，synthetic URL 夹具 | 已验证空 host/netloc 在 pseudo-header 构造前拒绝 |
| HTTP/2 authority 字符与长度 | E-TRANS-035，synthetic URL 夹具 | 已验证可见 ASCII、255 字节上限、空值、端口和 IPv6 约束 |
| HTTP/2 authority 默认端口 | E-TRANS-035，URL 伪头夹具 | 已验证 HTTPS 443 省略、非默认端口保留和 IPv6 authority 处理 |
| HTTP/2 query/path fragment delimiter | E-TRANS-038，synthetic path 夹具 | 已验证 raw `#` 拒绝、percent-encoded fragment data 保留 |
| HTTP/2 percent-encoding | E-TRANS-038，URL 伪头夹具 | 已验证 `%2F` / `%23` 在 path/query 中原样保留 |
| HTTP/2 空 query 分隔符 | E-TRANS-038，URL 伪头夹具 | 已验证空 query 不生成尾随 `?`、非空 query 保持原样 |
| HTTP/2 path/query shape | E-TRANS-038，synthetic parsed URL | 已验证 transport 保留输入形状、不隐式重编码；上游 URL preparation 差分另行验收 |
| HTTP/2 空 scheme | E-TRANS-038，synthetic URL 夹具 | 已验证空/缺失 scheme 拒绝和 HTTPS 大小写归一化 |
| HTTP/2 host 形状 | E-TRANS-035，URL 伪头夹具 | 已验证 host 大小写与尾点保持 parser 输入形状；IDNA/DNS canonicalization 待验 |
| HTTP/2 非 ASCII authority | E-TRANS-035，synthetic URL 夹具 | 已验证非 ASCII host 拒绝；IDNA 与 IPv6 zone identifier 待验 |
| HTTP/2 encoded hash query | E-TRANS-038，URL 伪头夹具 | 已验证 `%23` 保留，raw fragment 不进入 transport path |
| HTTP/2 informational status | E-TRANS-031，纯 parser 夹具 | 已验证 100/103 合法范围；多块 informational/final response 语义待 wire 验收 |
| HTTP/2 informational 状态机 | E-TRANS-031，状态转换夹具 | 已定义 1xx 非最终、>=200 最终块规则；多块 wire 回放待验 |
| HTTP/2 informational 头替换 | E-TRANS-031，状态转换夹具 | 已验证 1xx 头不污染最终头集合、最终块替换；wire 多块回放待验 |
| HTTP/2 trailers 时序 | E-TRANS-028，状态时序夹具 | 已验证 1xx 阶段 trailers 拒绝、最终响应后 trailers 追加 |
| HTTP/2 响应头名 token | E-TRANS-039，纯转换夹具 | 已验证空名、空格、冒号、非 ASCII 字段名拒绝 |
| HTTP/2 请求头名 token | E-TRANS-034，纯请求头夹具 | 已验证请求和响应两侧字段名采用相同 ASCII token 规则 |
| HTTP/2 请求头 Unicode value | E-TRANS-034，纯请求头夹具 | 已验证 UTF-8 可编码 Unicode value 保留；不可编码值边界明确 |
| HTTP/2 请求头 value 控制字符 | E-TRANS-034，纯请求头夹具 | 已验证 NUL/CR/LF 拒绝和 Unicode 可编码值保留 |
| HTTP/2 请求头 byte pair | E-TRANS-034，纯请求头夹具 | 已验证 byte 头名和值 Latin-1 无损解码后再规范化 |
| HTTP/2 UTF-8 请求头大小 | E-TRANS-034，纯请求头夹具 | 已验证 Unicode value 按 UTF-8 字节计入 8,192/65,536 上限 |
| HTTP/2 UTF-8 响应头大小 | E-TRANS-032，纯响应头夹具 | 已验证 Unicode value 按 UTF-8 计数及超限拒绝 |
| HTTP/2 Connection token 校验 | E-TRANS-037，响应头转换夹具 | 已验证逗号 token ASCII 约束及非法 token 拒绝 |
| HTTP/2 nominated 字段大小 | E-TRANS-037，响应头转换夹具 | 已验证 Connection 声明字段先剔除、再进行公共头大小统计 |
| HTTP/2 Connection token OWS | E-TRANS-037，响应头转换夹具 | 已验证逗号拆分、OWS 剥除和空 token 忽略 |
| HTTP/2 端到端响应头 | E-TRANS-037，响应头转换夹具 | 已验证 Date/Server/Cache-Control 保留、逐跳字段剔除 |
| HTTP/2 Set-Cookie 重复字段 | E-TRANS-037，响应头转换夹具 | 已验证重复 Set-Cookie 独立保序，避免逗号折叠破坏 cookie 属性 |
| HTTP/2 Warning/Via | E-TRANS-037，响应头转换夹具 | 已验证端到端 Warning 与 Via 保留 |
| HTTP/2 Content-Length | E-TRANS-037，响应头转换夹具 | 已验证 Content-Length 保留；DATA 长度一致性 wire 验收待验 |
| HTTP/2 content metadata headers | E-TRANS-037，响应头转换夹具 | 已验证 Content-Type/Content-Encoding 保留和公共头校验 |
| HTTP/2 cache metadata headers | E-TRANS-037，响应头转换夹具 | 已验证 ETag/Last-Modified 保留且值不重写 |
| HTTP/2 Location | E-TRANS-037，响应头转换夹具 | 已验证相对 Location 和 percent-encoded query 原样保留 |
| HTTP/2 Retry-After/Vary | E-TRANS-037，响应头转换夹具 | 已验证重试/缓存语义头保留、策略不在 transport 层执行 |
| HTTP/2 CORS/Security headers | E-TRANS-037，响应头转换夹具 | 已验证 Access-Control-* 与 Strict-Transport-Security 保留 |
| HTTP/2 Upgrade/WebSocket 头 | E-TRANS-037，纯请求头夹具 | 已验证 Upgrade/Connection/Proxy-Connection 拒绝，避免 HTTP/1.1 upgrade 语义泄漏 |
| HTTP/2 TE 头 | E-TRANS-037，纯请求头夹具 | 已验证仅允许 `trailers`，其他 transfer coding 拒绝 |
| HTTP/2 response TE | E-TRANS-037，响应头转换夹具 | 已验证响应侧 TE 剔除、请求侧仅允许 trailers |
| HTTP/2 Content-Length consistency | E-TRANS-040，纯聚合长度夹具 | 已验证正确长度通过、错误/冲突/非法声明拒绝；wire truncation 独立覆盖 |
| HTTP/2 重复 Content-Length | E-TRANS-040，纯聚合长度夹具 | 已验证同值重复通过、不同值拒绝 |
| HTTP/2 零 Content-Length | E-TRANS-040，纯长度夹具 | 已验证空 body/0 声明通过、非空 body/0 声明拒绝 |
| HTTP/2 Content-Length 值格式 | E-TRANS-040，纯长度夹具 | 已验证仅接受无空白/无符号 ASCII 十进制数字 |
| HTTP/2 超大 Content-Length | E-TRANS-040，纯长度夹具 | 已验证超过 int64 范围的声明拒绝 |
| HTTP/2 Content-Length 前导零 | E-TRANS-040，纯长度夹具 | 已验证 `3`/`03` 数值等价并与 body 长度一致时通过 |
| HTTP/2 Content-Length 列表语法 | E-TRANS-040，纯长度夹具 | 已验证逗号拼接值拒绝、重复独立字段数值比较 |
| HTTP/2 Content-Length 头名大小写 | E-TRANS-040，纯长度夹具 | 已验证混合大小写字段名统一匹配 |
| HTTP/2 Content-Length 字段名空白 | E-TRANS-040，纯长度夹具 | 已验证字段名周围空白拒绝、大小写规范化保留 |
| HTTP/2 Content-Length 重复规范化 | E-TRANS-040，纯长度夹具 | 已验证字段名大小写、前导零和声明顺序均不影响数值一致性 |
| HTTP/2 Content-Length/trailers 边界 | E-TRANS-040，长度/头转换夹具 | 已验证 trailers 不改变 Content-Length 或 body 长度比较 |
| HTTP/2 空 body/非零长度 | E-TRANS-040，纯长度夹具 | 已验证非零 Content-Length 与空 DATA 拒绝 |
| HTTP/2 多帧 body 长度 | E-TRANS-040，聚合长度夹具 | 已验证 Content-Length 与多 chunk 合计比较 |
| HTTP/2 空 DATA frame | E-TRANS-040，聚合长度夹具 | 已验证空 chunk 不影响 body 合计和长度校验 |
| HTTP/2 DATA flow length | E-TRANS-012，h2 event contract | 已验证正常 DataReceived flow_controlled_length 与 payload 长度一致；异常 event 注入待专门 harness |
| HTTP/2 flow ack 异常 | E-TRANS-012，状态边界夹具 | 已验证 acknowledge_received_data 异常映射和诊断状态 |
| HTTP/2 非目标 DATA 流控 | E-TRANS-012，事件边界夹具 | 已验证非目标 DATA 确认 flow window、但不进入目标 body |
| HTTP/2 空请求体 END_STREAM | E-TRANS-036，h2 connection 夹具 | 已验证空 body 单次结束、非空 body 最后一帧结束 |
| HTTP/2 请求体 exact frame boundary | E-TRANS-036，h2 connection 夹具 | 已验证精确窗口/帧大小时单帧 END_STREAM |
| HTTP/2 多帧 END_STREAM | E-TRANS-036，h2 connection 夹具 | 已验证仅最后 DATA frame 携带 END_STREAM |
| HTTP/2 请求体类型 | E-TRANS-036，body framing 夹具 | 已验证 bytes-like 接受、文本/任意对象拒绝 |
| HTTP/2 bytes-like body 内容 | E-TRANS-036，body framing 夹具 | 已验证 bytearray/memoryview 转 bytes 后 payload 保持一致 |
| HTTP/2 非连续 memoryview body | E-TRANS-036，body framing 夹具 | 已验证 strided memoryview materialize 后 payload 正确 |
| HTTP/2 可变 body 快照 | E-TRANS-036，body framing 夹具 | 已验证 bytearray 修改不影响已生成的 DATA payload |
| HTTP/2 memoryview 生命周期 | E-TRANS-036，body framing 夹具 | 已验证 backing buffer 修改不影响已生成 payload |
| HTTP/2 immutable bytes body | E-TRANS-036，body framing 夹具 | 已验证 bytes 稳定传输；可变 buffer 快照语义独立覆盖 |
| HTTP/2 body materialize 错误 | E-TRANS-036，body framing 夹具 | 已验证 released memoryview/转换失败映射为 ConnectionError |
| HTTP/2 空 bytes-like body 等价 | E-TRANS-036，body framing 夹具 | 已验证 bytes/bytearray/memoryview 空值统一单次 END_STREAM |
| HTTP/2 多维 memoryview body | E-TRANS-036，body framing 夹具 | 已验证可 materialize 多维 view，异常 view 明确失败 |
| HTTP/2 typed memoryview body | E-TRANS-036，body framing 夹具 | 已验证非 byte format view 按原始 buffer bytes materialize |
| HTTP/2 array body 边界 | E-TRANS-036，body framing 夹具 | 已验证 array.array 拒绝，bytes-like 合约保持明确 |
| HTTP/2 sliced memoryview body | E-TRANS-036，body framing 夹具 | 已验证切片 view 只发送其可见范围的字节 |
| HTTP/2 memoryview 空/步长切片 | E-TRANS-036，body framing 夹具 | 已验证空 view 单次 END_STREAM、步长 view 只发送可见字节 |
| HTTP/2 负 stride memoryview | E-TRANS-036，body framing 夹具 | 已验证反向 view 按逻辑顺序发送 |
| HTTP/2 typed view raw bytes | E-TRANS-036，body framing 夹具 | 已验证多字节 typed view 按 `bytes(view)` 原始 buffer 发送 |
| HTTP/2 max frame size 边界 | E-TRANS-036，body framing 夹具 | 已验证 zero max frame size fail-closed、无 DATA 发送 |
| HTTP/2 小窗口分帧 | E-TRANS-036，body framing 夹具 | 已验证 stream window 优先于 max frame size、多帧切分和最后帧 END_STREAM |
| HTTP/2 动态窗口关闭 | E-TRANS-036，body framing 夹具 | 已验证帧间 window 归零后 fail-closed、无额外 DATA |
| HTTP/2 flow config 类型/范围 | E-TRANS-036，body framing 夹具 | 已验证 window/frame size 非法配置拒绝，避免裸 TypeError |
| HTTP/2 stream window 配置 | E-TRANS-036，body framing 夹具 | 已验证 None/负值/float/string window fail-closed |
| HTTP/2 动态窗口增长 | E-TRANS-036，body framing 夹具 | 已验证每帧重新读取 window、后续帧可增大且顺序保持 |
| HTTP/2 window 序列边界 | E-TRANS-036，body framing 夹具 | 已验证负增长 fail-closed、大窗口仍受 max frame size 限制 |
| HTTP/2 flow config accessor 异常 | E-TRANS-036，body framing 夹具 | 已验证 window/frame size lookup 异常统一映射、保留 cause |
| HTTP/2 body framing syntax gate | E-TRANS-036 | 修正编辑语法错误后通过 py_compile 与全量回归 |
| HTTP/2 连接池前置契约 | E-TRANS-041，架构/状态约束 | 当前每请求独立连接；复用 key、stream 路由、GOAWAY drain 实验待实现 |
| HTTP/2 pool key 分区 | E-TRANS-041，纯 key 夹具 | 已验证 origin/TLS/CA/proxy/profile 差异隔离；实际连接复用待实现 |
| HTTP/2 pool key hashability | E-TRANS-041，key 夹具 | 已验证不可哈希 Profile/proxy 分区值拒绝 |
| HTTP/2 pool key origin 规范化 | E-TRANS-041，key 夹具 | 已验证 scheme/host 大小写与默认 443 归一化 |
| HTTP/2 pool optional 分区值 | E-TRANS-041，key 夹具 | 已验证 None/空 CA 值隔离、proxy/Profile 显式参与 key |
| HTTP/2 pool proxy key 规范化 | E-TRANS-041，key 夹具 | 已验证字符串 proxy trim/lower/trailing slash 归一化 |
| HTTP/2 pool proxy key 校验 | E-TRANS-041，key 夹具 | 已验证控制字符 proxy 拒绝和 None/empty 分区语义 |
| HTTP/2 pool Profile identity | E-TRANS-041，key 夹具 | 已验证可哈希 Profile identity 参与 key、不可哈希对象拒绝 |
| HTTP/2 pool Profile key 校验 | E-TRANS-041，key 夹具 | 已验证空值、控制字符和超长 Profile identity 拒绝 |
| HTTP/2 pool CA bundle key | E-TRANS-041，key 夹具 | 已验证路径 trim、控制字符拒绝和 None/empty 分区差异 |
| HTTP/2 pool CA None/empty | E-TRANS-041，key 夹具 | 已验证 whitespace-only path -> empty 与 None 保持不同 key |
| HTTP/2 pool enum Profile | E-TRANS-041，key 夹具 | 已验证 string-valued enum 与 canonical string identity 生成相同 key |
| HTTP/2 pool 非字符串 enum Profile | E-TRANS-041，key 夹具 | 已验证非字符串 `.value` 拒绝、字符串 `.value` 归一化 |
| HTTP/2 pool Profile 非 ASCII | E-TRANS-041，key 夹具 | 已验证非 ASCII identity 拒绝，避免未定义序列化分区 |
| HTTP/2 pool Profile length | E-TRANS-041，key 夹具 | 已验证 255 字符上限和超限拒绝 |
| HTTP/2 pool verify 类型 | E-TRANS-041，key 夹具 | 已验证仅接受 bool，拒绝 int/string/None 隐式分区 |
| HTTP/2 pool CA key 类型 | E-TRANS-041，key 夹具 | 已验证 string/None 接受、PathLike/对象拒绝 |
| HTTP/2 pool origin URL 校验 | E-TRANS-041，origin key 夹具 | 已验证空/缺 host、非法端口和解析异常拒绝 |
| HTTP/2 pool origin scheme | E-TRANS-041，origin key 夹具 | 已验证仅 HTTPS accepted，非 HTTPS scheme 拒绝 |
| HTTP/2 pool IPv6 zone | E-TRANS-041，origin key 夹具 | 已验证 IPv6 zone identifier 拒绝，未伪造 zone canonicalization |
| HTTP/2 pool host key 形状 | E-TRANS-041，origin key 夹具 | 已验证 host lowercase、trailing dot 保留，DNS/IDNA canonicalization 未实现 |
| HTTP/2 pool clean URL | E-TRANS-041，origin key 夹具 | 已验证 userinfo/fragment 拒绝、与 pseudo-header URL 边界一致 |
| HTTP/2 pool query partition | E-TRANS-041，origin key 夹具 | 已验证 path/query 不影响 origin key，fragment 仍拒绝 |
| HTTP/2 pool IPv6 default port | E-TRANS-041，origin key 夹具 | 已验证隐式/显式 443 与 IPv6 authority key 一致 |
| HTTP/2 pool IPv6 非默认端口 | E-TRANS-041，origin key 夹具 | 已验证 bracketed IPv6 host 与 explicit port 稳定保留 |
| HTTP/2 pool trailing dot | E-TRANS-041，origin key 夹具 | 已验证 trailing-dot host 与无尾点 host 分区不同 |
| HTTP/2 pool query/fragment 组合 | E-TRANS-041，origin key 夹具 | 已验证 query 忽略、fragment 拒绝 |
| HTTP/2 pool TLS 分区组合 | E-TRANS-041，key 夹具 | 已验证 verify/CA 变化生成不同 pool key |
| HTTP/2 pool proxy/Profile 分区 | E-TRANS-041，key 夹具 | 已验证 proxy route 与 Profile identity 变化分别隔离 pool key |
| HTTP/2 pool key tuple shape | E-TRANS-041，key 夹具 | 已验证 key 五元组字段顺序与长度固定 |
| HTTP/2 pool key repr 稳定性 | E-TRANS-041，key 夹具 | 已验证 string partition key repr 可重复、可审计 |
| HTTP/2 pool key 不可变性 | E-TRANS-041，key 夹具 | 已验证 tuple key 结构不可修改 |
| HTTP/2 pool nested origin key | E-TRANS-041，key 夹具 | 已验证 nested tuple 不可变且 scheme/host/port 类型固定 |
| HTTP/2 pool port 类型 | E-TRANS-041，origin key 夹具 | 已验证 default/explicit/IPv6 port 均为 int |
| HTTP/2 pool Profile trim/空值 | E-TRANS-041，key 夹具 | 已验证 trim 规范化、空字符串拒绝、None absence 分区 |
| HTTP/2 pool proxy/Profile trim 组合 | E-TRANS-041，key 夹具 | 已验证两个分区槽独立 trim、无跨槽碰撞 |
| HTTP/2 pool proxy key/URL 边界 | E-TRANS-041，key 与 transport 分层 | pool key 保持 token 分区，proxy URL 语法由 transport 单独校验 |
| HTTP/2 pool proxy None/empty token | E-TRANS-041，key 夹具 | 已验证 absence 与显式空 token 分区不同 |
| HTTP/2 pool key scalar snapshot | E-TRANS-041，key 夹具 | 已验证 proxy/Profile 输入替换不影响已生成 key |
| HTTP/2 pool CA scalar snapshot | E-TRANS-041，key 夹具 | 已验证 trim 后 CA path snapshot 独立于调用方变量 |
| HTTP/2 pool origin text | E-TRANS-041，origin key 夹具 | 已验证非 ASCII/控制字符 scheme-host 拒绝及 urlsplit 预处理限制 |
| HTTP/2 pool netloc consistency | E-TRANS-041，synthetic parser 夹具 | 已验证 parsed hostname 与 netloc 不一致时拒绝 |
| HTTP/2 pool port/netloc 一致性 | E-TRANS-041，synthetic parser 夹具 | 已验证 parsed.port 与 netloc 端口不一致时拒绝 |
| HTTP/2 pool IPv6 netloc bracket | E-TRANS-041，synthetic parser 夹具 | 已验证 IPv6 authority 必须 bracketed、非 bracketed 拒绝 |
| HTTP/2 pool 尾点/path 组合 | E-TRANS-041，origin key 夹具 | 已验证 path 忽略、host trailing dot 保留分区差异 |
| HTTP/2 pool 尾点 host case | E-TRANS-041，origin key 夹具 | 已验证 dotted host 内大小写归一化、尾点与无尾点分区差异 |
| HTTP/2 pool URL 矩阵 | E-TRANS-041，origin key 矩阵夹具 | 已验证 scheme/host/443/path/query 组合稳定归一化 |
| HTTP/2 pool key 维度正交性 | E-TRANS-041，key 矩阵夹具 | 已验证 TLS/CA/proxy/Profile 各单维变化均生成独立 key |
| HTTP/2 pool proxy userinfo | E-TRANS-041，key 夹具 | 已验证 proxy URL userinfo/credentials 拒绝，避免进入 pool key |
| HTTP/2 pool proxy query/fragment | E-TRANS-041，key 夹具 | 已验证 proxy token `?`/`#` delimiters 拒绝 |
| HTTP/2 pool proxy authority 字符 | E-TRANS-041，key 夹具 | 已验证空格/不可见字符拒绝、transport URL 解析分层 |
| HTTP/2 pool proxy port | E-TRANS-041，key 夹具 | 已验证显式 proxy port 差异生成不同 key |
| HTTP/2 pool proxy scheme | E-TRANS-041，key 夹具 | 已验证 http/socks5 分区差异、scheme casing 归一化 |
| HTTP/2 pool proxy key matrix | E-TRANS-041，key 矩阵夹具 | 已验证 None/empty/http/socks5 四种 proxy partition distinct |
| HTTP/2 pool 全维矩阵 | E-TRANS-041，key 矩阵夹具 | 已验证 verify/CA/proxy/Profile 四维二值组合 16 keys 全部独立 |
| HTTP/2 pool matrix 诊断排序 | E-TRANS-041，key 诊断夹具 | 已验证混合 None/string key 通过 stable repr 排序输出 |
| HTTP/2 pool key 重复构造 | E-TRANS-041，key 夹具 | 已验证相同规范输入重复构造 equality 稳定 |
| HTTP/2 pool key hash map | E-TRANS-041，dict/set 夹具 | 已验证 key 可作 dict/set key、重复构造 hash/equality 一致 |
| HTTP/2 pool key 并发构造 | E-TRANS-041，并发 key 夹具 | 已验证 32 次并发构造 equality/hash 一致 |
| HTTP/2 pool key/transport 状态隔离 | E-TRANS-041，状态夹具 | 已验证 transport close 不影响静态 pool key 构造 |
| HTTP/2 pool/origin 错误一致性 | E-TRANS-041，错误边界夹具 | 已验证 malformed origin 在 origin_key/pool_key 均映射 ConnectionError |
| HTTP/2 key scheme 错误一致性 | E-TRANS-041，错误矩阵夹具 | 已验证 origin/pool key 对 HTTP/FTP 均一致拒绝 |
| HTTP/2 pool 端口解析错误 | E-TRANS-041，错误矩阵夹具 | 已验证 malformed/out-of-range port 在两种 key API 一致拒绝 |
| HTTP/2 pool host/port/path/query 矩阵 | E-TRANS-041，origin key 矩阵 | 已验证 implicit/explicit 443 等价、8443 独立、path/query 忽略 |
| HTTP/2 pool IPv6 origin 矩阵 | E-TRANS-041，origin key 矩阵 | 已验证 443/8443、case、bracket malformed 组合 |
| HTTP/2 pool IPv4/hostname | E-TRANS-041，origin key 矩阵 | 已验证 literal IP 与 hostname 不合并、保留文本 origin 语义 |
| HTTP/2 pool IPv4 文本形式 | E-TRANS-041，origin key 夹具 | 已验证 IPv4 文本形式保留、不执行 IP canonicalization |
| HTTP/2 pool IPv4 文本/端口矩阵 | E-TRANS-041，origin key 夹具 | 已验证非标准 IPv4 文本、443 和非默认端口组合 |
| HTTP/2 pool IDNA boundary | E-TRANS-041，origin key 夹具 | 已验证 non-ASCII hostname 拒绝、IDNA 未隐式启用 |
| HTTP/2 pool URL parse 异常链 | E-TRANS-041，错误夹具 | 已验证 malformed bracket URL 映射 ConnectionError 且保留 parse cause |
| HTTP/2 pool wrapper 错误透传 | E-TRANS-041，key/error 夹具 | 已验证 fragment/parse rejection 在 pool_key 中保留 |
| HTTP/2 pool host whitespace | E-TRANS-041，synthetic origin key 夹具 | 已验证 host 空格拒绝并与 authority 规则一致 |
| HTTP/2 pool scheme/host/trailing-dot 矩阵 | E-TRANS-041，origin key 矩阵 | 已验证 scheme/host case 归一化、trailing dot 分区差异 |
