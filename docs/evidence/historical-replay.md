# IssuePilot V5 评测报告

**问题**　收到一条 GitHub Actions 失败报告后，IssuePilot 能否找出失败时的检查步骤，说明在什么目录复验，并给出可追溯的依据？

**结果**　8 个历史案例中，V4 和 V5 都找到了失败运行。V4 对每个项目都建议 `python -m pytest -q`，碰巧覆盖 3 个 Python 案例。V5 还找到了失败提交的工作流，给出 7 条匹配的命令和 1 个需要人工确认的方案。每例多读取一次作业详情。

[逐例 JSON](replay-comparison.json) · [V4 代码](https://github.com/chensz-u/issuepilot/tree/76f57372b7500eb92467406d6520ec22baa9efff) · [V4 原始输出摘要](../../src/issuepilot/replays/v4.json) · [评分代码](../../src/issuepilot/replay.py) · [人工标注](../../src/issuepilot/replays/answers.json)

| 指标 | V4 | V5 |
| --- | ---: | ---: |
| 验证动作与工作目录匹配 | 3 / 8 | 8 / 8 |
| 动作匹配，且方案和草稿都引用两项关键证据 | 0 / 8 | 8 / 8 |
| 草稿引用的关键证据 | 8 / 16 | 16 / 16 |
| 草稿中超出参考集合的引用 | 0 | 0 |
| 工具调用总数 | 24 | 24 |
| 离线 HTTP 读取总数 | 32 | 40 |
| 单例耗时中位数 | 49.83 ms | 48.84 ms |

耗时记录来自 Windows、Python 3.12.13。每版每例运行一次，计时从启动调查到写入待审批状态，含本地 SQLite 读写，不含网络、进程启动、评分和审批。毫秒级差异不足以说明线上性能变化。控制台展示的 V4 耗时来自冻结记录，V5 是本次运行值。

## 逐例核对

点击项目名可读本地快照。每行的配置链接固定到当时的提交和行号。V4 列只判定验证动作，V5 列给出实际建议，所有命令的工作目录都是仓库根目录。

| 项目与快照 | 失败现场 | V4 动作 | V5 动作 | 后续记录 |
| --- | --- | --- | --- | --- |
| [dtolnay/syn](../../src/issuepilot/replays/inputs/syn-tests.json) | [运行](https://github.com/dtolnay/syn/actions/runs/48436846906) · [作业](https://github.com/dtolnay/syn/actions/runs/48436846906/job/148777843185) · [配置 L26-L30](https://github.com/dtolnay/syn/blob/759be23936c7552222c1161781b476667a1afd15/.github/workflows/ci.yml#L26-L30) | 未命中 | `cargo test --all-features --release --tests` | [提交](https://github.com/dtolnay/syn/commit/e5a358030b0a125d0e9a60daf305a596ee37eeb5) · [通过](https://github.com/dtolnay/syn/actions/runs/48452062412) |
| [serde-rs/json](../../src/issuepilot/replays/inputs/serde-clippy.json) | [运行](https://github.com/serde-rs/json/actions/runs/38144797327) · [作业](https://github.com/serde-rs/json/actions/runs/38144797327/job/114485787194) · [配置 L121-L123](https://github.com/serde-rs/json/blob/8af71cc0d7ceecd53b9c9b5a9ac512e98d1c78e7/.github/workflows/ci.yml#L121-L123) | 未命中 | `cargo clippy --all-features --tests -- -Dclippy::all -Dclippy::pedantic` | [提交](https://github.com/serde-rs/json/commit/4b4810a451a3095c7bcce792782e460cf1105d8d) · [通过](https://github.com/serde-rs/json/actions/runs/38145243082) |
| [sindresorhus/got](../../src/issuepilot/replays/inputs/got-node22.json) | [运行](https://github.com/sindresorhus/got/actions/runs/38352237855) · [作业](https://github.com/sindresorhus/got/actions/runs/38352237855/job/115147006413) · [配置 L25-L26](https://github.com/sindresorhus/got/blob/3ad1694fc786cb862109de3c7901bcf9e9a3287b/.github/workflows/main.yml#L25-L26) | 未命中 | `npm run test` | [提交](https://github.com/sindresorhus/got/commit/264ef3c6c7753e03ce0e60c34f1ffe82b610e2af) · [通过](https://github.com/sindresorhus/got/actions/runs/38354821279) |
| [sindresorhus/ky](../../src/issuepilot/replays/inputs/ky-node-latest.json) | [运行](https://github.com/sindresorhus/ky/actions/runs/32886772757) · [作业](https://github.com/sindresorhus/ky/actions/runs/32886772757/job/97928947138) · [配置 L21-L24](https://github.com/sindresorhus/ky/blob/af1fa9090497158b17f4280f47a4d77e03dc9fa6/.github/workflows/main.yml#L21-L24) | 未命中 | `npm test` | [提交](https://github.com/sindresorhus/ky/commit/8a9ae13b6ae2e1cfd9e1a62343ebe8526e7870ec) · [通过](https://github.com/sindresorhus/ky/actions/runs/32887559926) |
| [chensz-u/agentdeck](../../src/issuepilot/replays/inputs/agentdeck-runner.json) | [运行](https://github.com/chensz-u/agentdeck/actions/runs/49217714174) · [作业](https://github.com/chensz-u/agentdeck/actions/runs/49217714174/job/151411921723) · [配置 L34-L35](https://github.com/chensz-u/agentdeck/blob/abedcd4d67e69775a132d2321e581a97373b9a4e/.github/workflows/ci.yml#L34-L35) | 未命中 | 人工核对运行环境 | [提交](https://github.com/chensz-u/agentdeck/commit/4ff2c465160f2dc8f662896836656f1602adb2ce) · [通过](https://github.com/chensz-u/agentdeck/actions/runs/49218007479) |
| [ccaprani/pycba](../../src/issuepilot/replays/inputs/pycba-tests.json) | [运行](https://github.com/ccaprani/pycba/actions/runs/28280970139) · [作业](https://github.com/ccaprani/pycba/actions/runs/28280970139/job/83796531860) · [配置 L38-L39](https://github.com/ccaprani/pycba/blob/20ab9804a3498e158ad01ecb42fdbdee2aac0aa5/.github/workflows/pytest.yml#L38-L39) | 命中 | `python -m pytest` | [提交](https://github.com/ccaprani/pycba/commit/ab2ad615a4511b7d918fee994051965ad5244fe9) · [通过](https://github.com/ccaprani/pycba/actions/runs/28282425526) |
| [Open-EO/openeo-python-client](../../src/issuepilot/replays/inputs/openeo-tests.json) | [运行](https://github.com/Open-EO/openeo-python-client/actions/runs/48569064573) · [作业](https://github.com/Open-EO/openeo-python-client/actions/runs/48569064573/job/149231761948) · [配置 L50-L51](https://github.com/Open-EO/openeo-python-client/blob/50aab99497d870be95e9bceb8cb55f79f98f320b/.github/workflows/unittests.yml#L50-L51) | 命中 | `pytest -v` | [提交](https://github.com/Open-EO/openeo-python-client/commit/756841d8c2611e16a2b61059fda084f87fd76b9d) · [通过](https://github.com/Open-EO/openeo-python-client/actions/runs/48570618473) |
| [archisman-panigrahi/doi2bib3](../../src/issuepilot/replays/inputs/doi2bib-tests.json) | [运行](https://github.com/archisman-panigrahi/doi2bib3/actions/runs/37222996373) · [作业](https://github.com/archisman-panigrahi/doi2bib3/actions/runs/37222996373/job/111496914557) · [配置 L40-L41](https://github.com/archisman-panigrahi/doi2bib3/blob/c0cafbb4f5d8327ab8c87f362be152e09bb7fdb1/.github/workflows/pytest.yml#L40-L41) | 命中 | `python -m pytest` | [提交](https://github.com/archisman-panigrahi/doi2bib3/commit/9d2a51163ccc214df439860d73de4d5eae9e2e21) · [通过](https://github.com/archisman-panigrahi/doi2bib3/actions/runs/37223226568) |

三个容易误读的结果值得单独看。

- **syn** 的同一次运行里还有 Clippy 失败。这里只评 Tests 作业，`--all-features --release --tests` 都会影响检查范围，评分时保留这些参数。
- **AgentDeck** 的单元测试和构建已经通过。失败发生在安装浏览器依赖时。后续提交固定了 Ubuntu 版本。参考动作是核对环境，空计划或直接重跑测试都会失分。
- **openeo-python-client** 使用 `pytest -v`。V4 推荐的命令在这里算动作匹配，但缺少当时的工作流引用，所以完整方案仍未命中。

## 另测真实 GitHub 读取

2026 年 12 月 14 日，使用[已定版的 V5](https://github.com/chensz-u/issuepilot/tree/ff724d5421e0c938e0e3aa6d60d8868f9266822e) 对三个仓库分别发起一次匿名在线调查。向完整的五工具流程传入各自快照里的仓库、标题和正文。三次调查都返回了预期命令，没有工具错误。下表包含网络和调查时间，三次调查并行发起。[查看 HTTP 状态和实际输出](live-availability.json)。

| 公开运行 | 语言 | 成功读取 | 建议命令 | 调查耗时 |
| --- | --- | ---: | --- | ---: |
| [dtolnay/syn](https://github.com/dtolnay/syn/actions/runs/48436846906) | Rust | 9 / 9 | `cargo test --all-features --release --tests` | 8578 ms |
| [ccaprani/pycba](https://github.com/ccaprani/pycba/actions/runs/28280970139) | Python | 9 / 9 | `python -m pytest` | 8094 ms |
| [sindresorhus/got](https://github.com/sindresorhus/got/actions/runs/38352237855) | TypeScript | 9 / 9 | `npm run test` | 8000 ms |

在线调查读取当下的 README、Issue 和提交列表，失败作业与工作流仍按运行编号和版本定位。上表只说明这次实际请求和返回情况，不能用来估算服务可用率，也不计入离线评分。

上游的修复说明可以帮助判断命令是否对应原故障。[PyCBA 的提交](https://github.com/ccaprani/pycba/commit/ab2ad615a4511b7d918fee994051965ad5244fe9) 明确说明测试环境没有安装可选的 pandas，两个导出测试因此失败。[got 的提交](https://github.com/sindresorhus/got/commit/264ef3c6c7753e03ce0e60c34f1ffe82b610e2af) 将 HTTP/2 重定向测试的间歇性失败归因于端口复用。[syn 的提交](https://github.com/dtolnay/syn/commit/e5a358030b0a125d0e9a60daf305a596ee37eeb5) 只说明更新测试套件以适配 nightly。评分不要求系统从缺少日志的快照推断这些细节。

## 规则定版后追加的一例

在 [`ff724d5`](https://github.com/chensz-u/issuepilot/commit/ff724d5421e0c938e0e3aa6d60d8868f9266822e) 定版后，另选了此前未用于开发的 **dtolnay/thiserror**。它和 syn 属于同一位维护者，覆盖的工具链也相近，因此这次结果只能说明对这个新案例的表现。以下数据不计入前面的 8 例。

[失败作业](https://github.com/dtolnay/thiserror/actions/runs/35915701153/job/107366527216)的第 6 步失败，第 7、8 步被跳过。[当时的配置](https://github.com/dtolnay/thiserror/blob/b1827ee06f81a7d7f954e676771e19a97f9f8e3b/.github/workflows/ci.yml#L41-L43)里连续出现三条 `cargo test`。V4 建议 pytest，引用 1/2 项关键证据。V5 选中了第 6 步的 `cargo test --workspace --exclude thiserror_no_std_test`，引用 2/2 项关键证据，没有把跳过的步骤当成失败步骤。两版都没有误引。

[后续提交](https://github.com/dtolnay/thiserror/commit/40e87c524be1d48c1580274a677d25eb2c49862f)更新了 UI 测试预期的编译器输出，[同一作业随后通过](https://github.com/dtolnay/thiserror/actions/runs/35915998496/job/107367520830)。可以查看[单独保存的输入](holdout/inputs/thiserror-nightly.json)、[参考标注](holdout/answers.json)、[V4 原始输出摘要](holdout/v4.json)和[逐项对比](holdout/comparison.json)。

安装本项目后，从仓库根目录运行下面的 Python 代码即可单独复评。它读取这组独立数据，复用主评测的评分器。

```python
import asyncio
from pathlib import Path
from issuepilot import replay

replay.DATA = Path("docs/evidence/holdout")
report = asyncio.run(replay.compare_all())
print(report["before"], report["after"])
```

## 评测过程

1. 从公开 GitHub Actions 记录选择失败作业，保留运行、任务步骤、当时的提交记录、文件树条目和对应的少量 YAML 原文。根据现场信息写成简短报告。快照是字段摘录，树条目的 SHA 和大小指向上游完整文件。快照里的 YAML 只含表中标明的行。
2. 两版接收同一份报告和同一组可用记录。离线传输层响应 GitHub REST 读取，未收录的请求会失败。两个版本都调用失败运行、最近提交和源文件三个工具。回放没有补造 README 或 Issue 搜索结果。V4 的默认分支读取也固定在失败提交，避免误用修复后的配置。
3. V4 由 Git 历史中的 [`76f5737`](https://github.com/chensz-u/issuepilot/commit/76f57372b7500eb92467406d6520ec22baa9efff) 实际运行生成。保存它的命令、来源、草稿引用和开销。V5 从快照重新提取证据并走同一条调查流程。输入指纹不一致时拒绝比较。
4. 调查完成后才载入独立的参考动作、后续提交、通过记录和人工说明。两版共用同一评分函数。后续记录供人核对，不进入调查或审批草稿。

### 评分口径

- **动作匹配**要求只有一个步骤，类型、命令和工作目录一致。只有参考动作指定人工核对时，明确的手动步骤加空命令才得分。将 `python -m pytest` 和 `pytest` 视作等价，忽略 pytest 的 `-q`、`-v`，将 `npm run test` 和 `npm test` 视作等价。其余参数按顺序比较。
- **关键证据**每例两项，分别为失败运行 URL 和失败提交对应的工作流 URL。通过草稿中的证据 ID 回查真实来源，按 URL 去重。未解析的引用和参考集合外的引用计入误引。零误引也可能伴随漏引。
- **完整方案**要求动作匹配、方案证据集合与两项参考证据完全一致，并且草稿也引用它们。`--check` 还要求草稿零误引。

## 复现

在仓库根目录使用 Python 3.12 或更高版本。常规运行只需要已随包发布的快照和 V4 记录。

```bash
python -m pip install -e ".[dev]"
issuepilot-replay --case syn-tests
issuepilot-replay --check --output artifacts/replay-comparison.json
issuepilot-investigation-eval --output artifacts/investigation-evaluation.json
```

要重新采集 V4，使用包含上述提交的 Git 克隆，执行 `python scripts/capture_v4.py`，再运行对比命令。脚本从 Git 归档载入版本固定的实现，并覆盖本地 `src/issuepilot/replays/v4.json`。重新测量的时间会变化。CI 直接使用已提交的基线，输出报告保存在 `evaluation-report` 产物中。

## 适用范围

这 8 例由开发者筛选，包含 3 个 Python、3 个 TypeScript 和 2 个 Rust 项目，其中包括作者的 AgentDeck。每份快照只保留选定作业和相关配置，报告给出了运行编号。该集合用于开发和回归，未做盲测，也未评估在完整仓库中从大量作业里定位故障的能力。没有重跑上游代码，后续运行通过不能单独证明故障的唯一原因。

另有 [6 例合成回归](investigation-evaluation-v5.json) 检查干扰证据、工具失败、无证据时的审批限制等行为。V5 在缺少可用配置时要求人工核对或不给方案，更新了对应断言。原 [V4 合成报告](investigation-evaluation.json) 采用旧口径，不与历史回放合并计算。
