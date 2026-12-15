# IssuePilot · GitHub 故障调查助手

[![CI](https://github.com/chensz-u/issuepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/chensz-u/issuepilot/actions/workflows/ci.yml)
[90 秒演示](docs/demo/90-second-demo.md) · [8 个历史案例与评测方法](docs/evidence/historical-replay.md) · [逐例结果](docs/evidence/replay-comparison.json)

**给出一条 CI 失败记录，找回当时的工作流，生成带来源的验证方案。** IssuePilot 支持在线只读调查，也能离线回放公开 GitHub Actions 故障。它把证据、验证命令和待审批草稿放在同一页，供维护者核对。

例如，Rust 项目 `syn` 在 [nightly 测试](https://github.com/dtolnay/syn/actions/runs/48436846906) 中失败。旧版固定建议运行 pytest。V5 根据[失败提交里的工作流](https://github.com/dtolnay/syn/blob/759be23936c7552222c1161781b476667a1afd15/.github/workflows/ci.yml#L26-L30) 找回 `cargo test --all-features --release --tests`，保留了测试范围和构建模式。

![IssuePilot 回放 syn 的 Rust 测试故障，对比 V4 和 V5 的验证动作、引用与读取次数](docs/assets/issuepilot-v5.png)

## 在相同输入上对比 V4 和 V5

| 评测项 | V4 | V5 |
| --- | ---: | ---: |
| 选对验证动作和工作目录 | 3 / 8 | **8 / 8** |
| 同时给出正确动作、失败运行和对应的工作流证据 | 0 / 8 | **8 / 8** |
| 关键证据命中 | 8 / 16 | **16 / 16** |
| 参考集合外的引用 | 0 | 0 |
| 每例工具调用 / 离线 HTTP 读取 | 3 / 4 | 3 / 5 |

这 8 个案例覆盖 Python、TypeScript、Rust，来自人工筛选的公开失败记录。V5 多读取一次作业详情，7 例建议了具体命令，1 例安装环境故障要求人工核对。结果衡量的是**复验动作和引用**，不能推算线上根因诊断准确率。项目没有执行上游命令。

另做了两项独立检查。规则定版后，新加入的 [thiserror 案例](docs/evidence/historical-replay.md#规则定版后追加的一例)里有三条相邻的 Cargo 命令，V5 选中了实际失败的那条。[三次在线调查](docs/evidence/historical-replay.md#另测真实-github-读取)也找到了对应命令。两项结果均未计入上表。

## 试用历史回放

**网页**　在仓库根目录执行以下命令。

```bash
docker compose up --build
```

打开 [控制台](http://localhost:8080)，选择 **Historical replay → Rust · dtolnay/syn → Replay case**。再切到 **chensz-u/agentdeck**，看系统在浏览器依赖安装失败时为什么没有推荐测试命令。回放不需要 GitHub 令牌或模型密钥。

**命令行**　使用 Python 3.12 及以上版本，在虚拟环境中安装项目。安装后即可离线运行。

```bash
python -m pip install -e ".[dev]"
issuepilot-replay --case syn-tests
issuepilot-replay --check --output artifacts/replay-comparison.json
```

**在线调查**　选择 **Live investigation**，填写公开仓库的 `owner/name` 和故障描述。可附上 GitHub Actions 运行链接或 `Actions run 123456` 这样的编号。可选的 `GITHUB_TOKEN` 用于 GitHub API 读取。一次批量请求最多接收 5 条报告。

同一次运行有多个失败作业时，建议贴出[具体作业的链接](https://github.com/dtolnay/syn/actions/runs/48436846906/job/148777843185)。IssuePilot 只检查链接指定的作业，并在验证方案中保留跳转链接。每次最多读取 3 页作业，每页 50 条。找不到指定作业，或未指定作业且列表不完整时，不会从已读作业中猜选。

## 从故障报告到人工审批

| 环节 | 实现与取舍 |
| --- | --- |
| [获取证据](src/issuepilot/investigation_tools.py) | 在线读取 README、Issue、失败运行与作业、最近提交和相关文件。优先按指定运行的 `head_sha` 读取当时的工作流，最多读取 3 个候选文件，每个上限 200,000 字节。 |
| [生成方案](src/issuepilot/planning.py) | 先在完整工作流中定位作业，再匹配步骤名，保留工作目录和参数。同一作业内步骤重名或命令不受支持时交给人工确认。没有明确运行时，可依据已有故障证据和 `package.json`、`Cargo.toml`、pytest 配置选择检查。 |
| [调查与审批](src/issuepilot/investigation_graph.py) | LangGraph 编排检索、假设、方案、质量检查和草稿。SQLite 保存检查点，进程重启后可继续审批。没有证据时不生成方案，工具出错时禁止批准。 |
| [历史回放](src/issuepilot/replay.py) | 将 GitHub 响应摘录交给原有读取工具，重新生成证据。调查结束后才加载参考答案及后续提交。V4 由[历史代码](scripts/capture_v4.py)实际运行采集。 |
| [调查轨迹与审计](frontend/src/App.tsx) | React 展示 SSE 事件、证据来源和前后对比。可导出含调查结果、事件和 SHA-256 清单的 ZIP。导出包含用户填写的标题与正文，分享前请检查。 |

作业名称支持简单矩阵，例如 `build (ubuntu-latest, 3.13)` 和 `Check Python ${{ matrix.python-version }}`。匹配时只展开配置中直接列出的值，最多 256 种组合，跳过含 `include` 或 `exclude` 的矩阵。命令和路径中的表达式留给人工确认。[离线回归测试](tests/test_replay.py)用合成工作流检查跨作业重名、矩阵版本与目录选择，结果不计入 8 例历史评测。

验证方案使用确定性规则生成。审批仅保存决定，**不会执行命令、修改仓库或发布 GitHub 评论**。系统没有下载完整 Actions 日志，也不会展开动态 shell 脚本。SQLite 适合本地和单实例部署。

## API 和本地开发

启动后可访问 [FastAPI 接口文档](http://localhost:8000/docs)。

| 请求 | 用途 |
| --- | --- |
| `GET /api/replays` | 列出历史故障，不返回后续修复与评分 |
| `POST /api/replays/syn-tests` | 新建一次离线调查并返回两版对比，无需请求体 |
| `POST /api/investigations` 或 `/api/investigations/batch` | 在线调查或批量调查 |
| `GET /api/investigations/{id}` | 重新加载调查 |
| `GET /api/investigations/{id}/events` | 获取有序 SSE 事件 |
| `POST /api/investigations/{id}/approval` | 以 `approve` 或 `reject` 恢复检查点 |
| `GET /api/investigations/{id}/audit.zip` | 下载审计包 |

后端安装后运行 `python -m uvicorn issuepilot.api:app --reload`。另开终端进入 `frontend`，运行 `npm ci` 和 `npm run dev`。前端可使用 Node.js 22.12+（22.x）或 24.x。早期诊断 API 仍可用。

[CI](.github/workflows/ci.yml) 运行 Python 测试、Ruff、依赖与许可检查、前端测试及构建、Docker Compose 构建，并上传三份评测报告。[6 例合成回归](docs/evidence/investigation-evaluation-v5.json) 用于检查干扰证据、审批和流程完整性，和历史故障分开计分。

[开源依赖与案例来源](THIRD_PARTY_NOTICES.md) · [回放数据](src/issuepilot/replays/inputs) · [评分与回归测试](tests/test_replay.py)
