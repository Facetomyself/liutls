# 仓库维护约束

- 工作分支 `source-reconstruction`；`origin` 指向 fork。基线更新以独立提交登记新旧 SHA 与差异，保留旧样本证据。历史采用普通提交与快进推送。
- 开工前检查 `git status -sb`、远端分支和上游基线。提交前检查 `git diff --check`、暂存范围与凭据扫描；本地素材和测试输出落在受忽略的独立目录。
- 每次变更同时维护：行为或契约 → 证据和矩阵；结构或依赖 → 架构；工具或发布门禁 → README 与本维护文档；里程碑 → `CHANGELOG.md`。
- 文档更新与代码放在同一提交；回归记录包含实际命令、退出状态、平台与未验证项。
- 基础门禁：`PYTHONPATH=src python3 -m unittest discover -s tests -v`、`python3 tools/verify_baseline.py`。实现新增后增加分层回归、离线构建与平台矩阵。证据校验的通过只说明归档身份。
- 发布用独立版本名；记录构建输入、依赖锁、兼容矩阵、产物 SHA-256 和回滚提交。完成远端读回后再宣布发布。
- 每轮维护先执行 `git fetch origin main`，记录 `origin/main` SHA、提交时间和与 `source-reconstruction` 的差异。上游有更新时先保存 wheel、README、demo 和 `_core.pyi` 的新样本证据，再把可合并文档与测试更新快进或单独提交；不得把上游二进制历史覆盖到重建实现。
- 上游同步记录包含：检查时间、上游 SHA、旧 SHA、文件差异摘要、是否产生行为主张、受影响兼容矩阵条目和验证命令。没有更新也要记录一次检查结果。
- 上游 tag / release 可先于 `main` 出现；维护回合同时检查 `git ls-remote --tags origin` 与 GitHub tag API。若 tag 引入 Rust/C ABI 源码，登记 tag、annotated tag object、target commit、源码/库哈希及 ABI 变化，再决定建立兼容层。
- 2026-12-08：上游发布 `v0.1.2`，fork 的 `main` 同步到目标提交 `12ef20c7bf41b080c575b66813ca70712aa25d3d`；本 `source-reconstruction` 保留为历史重建成果和独立实现记录。GitHub Actions workflow 已禁用，后续验证按本地门禁执行。

构建和验证 Python 重建包：`PYTHONPATH=src python3 -m unittest discover -s tests -v`；离线打包：`python3 -m pip wheel --no-deps --no-build-isolation --no-index . -w dist`。在独立目标目录安装新轮包后验证导出。

### HTTPS 回环回归

常规测试默认跳过回环套件。使用 `LIUTLS_LOOPBACK=1 PYTHONPATH=src python3 -m unittest discover -s tests -p test_tls_loopback.py -v` 单独运行。需要 OpenSSL CLI；测试生成临时证书，只连接本机回环，不加载原版 wheel。

HTTPS 回环套件包含双向 TLS 回归：服务端要求客户端证书，并核对成功请求的客户端证书主题。

HTTP 正向代理的回环用例：`LIUTLS_LOOPBACK=1 PYTHONPATH=src python3 -m unittest discover -s tests -p test_proxy_loopback.py -v`。代理夹具仅连接本次用例启动的回环源站。

CONNECT 回环回归与普通正向代理共用 `test_proxy_loopback.py`；HTTPS 用例另需 OpenSSL CLI。

HTTP/1.1 报文回环复验：`LIUTLS_LOOPBACK=1 PYTHONPATH=src python3 -m unittest discover -s tests -p test_framing_loopback.py -v`。

### Wheel 构建验收

执行 `python3 tools/check_wheel.py`。工具复制源码和构建配置到临时目录，使用本机已安装的 pip、setuptools 和 wheel 离线构建，检查归档成员、隔离安装和导入路径，并打印产物 SHA-256。增加构建输入时同步更新工具的输入列表。

### 跨平台 CI

重建分支的 push 和面向该分支的 PR 触发 `.github/workflows/reconstruction.yml`。矩阵包含 Linux x86_64（Ubuntu 22.04/Python 3.10 与 ubuntu-latest/Python 3.12）、Linux ARM64、macOS ARM64（macos-15）和 Windows x64（Python 3.12）。每项运行样本校验、单元回归及隔离 wheel 验收；Linux x86_64/Python 3.12 额外运行回环用例。构建依赖版本在工作流中固定，矩阵结果以对应提交的 Actions 回执为准。

执行 `python3 tools/check_public_api.py` 生成四平台公开导出差异报告；更新公开 API 时同步核对该报告和兼容矩阵。

构建验收默认使用 `SOURCE_DATE_EPOCH=315532800`；发布流水线可显式设置该值。同源复验时固定构建依赖与该时间戳。

公开签名审计命令：`python3 tools/check_signatures.py`；CI 在单元回归前执行导出和签名审计。

最新本地门禁顺序：`python3 tools/check_transport_contract.py`、`python3 tools/check_public_api.py`、`python3 tools/check_signatures.py`、`python3 tools/check_wheel.py`、`LIUTLS_LOOPBACK=1 PYTHONPATH=src python3 -m unittest discover -s tests -q`、`python3 tools/verify_baseline.py`。

HTTP/2 回环复验：`LIUTLS_LOOPBACK=1 PYTHONPATH=src python3 -m unittest discover -s tests -p test_http2_loopback.py -v`，需要本机 `h2` 和 OpenSSL CLI。

### 可选协议依赖

`pip install .[http2]` 安装 `h2==4.*` 兼容范围；`pip install .[http3]` 安装 `aioquic==1.*` 兼容范围。CI 固定使用 `h2==4.2.0` 和 `aioquic==1.3.0`，回环用例仍由 `LIUTLS_LOOPBACK=1` 显式开启。

上游同步审计工具：`git fetch origin main && python3 tools/check_upstream_sync.py`。工具比较 `docs/evidence/baseline.json` 中的 pinned main、`origin/main` 和当前重建提交；上游 SHA 变化时以非零状态停止 CI，先登记新样本。
