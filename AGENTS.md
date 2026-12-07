# liutls reconstruction branch

维护入口：[逆向约束](docs/reverse-engineering.md) · [项目维护](docs/maintenance.md) · [架构](docs/architecture.md) · [兼容矩阵](docs/compatibility.md)。

- `source-reconstruction` 承载独立实现。`main` 保持上游分发历史。
- 先登记样本与主张，再定义可观测契约与独立验收，最后实现。
- 每项行为改动同时更新关联证据、兼容矩阵和回归用例；目录或接口变化同步更新架构文档。
- 样本运行与网络实测须先明确执行环境、目标、出口约束与留存范围。默认检查只读解析本地归档。
- 每个维护回合先核对 `git fetch origin main` 与重建分支 SHA，将上游同步纳入持续目标；有上游变化时先登记新样本身份，再评估兼容性影响。
- 提交前运行 `PYTHONPATH=src python3 -m unittest discover -s tests -v` 和 `python3 tools/verify_baseline.py`。
