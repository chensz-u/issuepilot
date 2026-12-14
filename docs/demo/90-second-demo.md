# 90 秒演示 IssuePilot V5

在仓库根目录运行 `docker compose up --build`，打开 [控制台](http://localhost:8080)。演示使用本地快照，无需 GitHub 令牌。首次构建需要联网安装依赖。

## 0–30 秒　定位失败步骤

选择 **Historical replay → Rust · dtolnay/syn → Replay case**。从 **Failed run** 可以回到公开的失败记录。指出失败版本 `759be23936c7`，再对比两个版本的建议。

V4 给 Rust 仓库推荐了 pytest。V5 从当时的 Tests 作业里找回了 `cargo test --all-features --release --tests`。其中 `--release` 会改变构建模式，不能只给一条泛泛的 `cargo test`。

## 30–60 秒　核对来源与审批

在 **Verification plan** 查看工作目录、原始运行和配置出处。解释动作匹配和证据匹配的区别。回放本身不联网，点击外部来源需联网。

查看 **Replayable trajectory**，点击 **Approve evidence draft**，确认页面显示 **Human approved** 和 `PUBLISHED / false`。再点击 **Download audit bundle**，查看调查结果、事件和校验清单。审批不会执行命令或发评论。

## 60–90 秒　展示不能直接给命令的情况

切换到 **TypeScript · chensz-u/agentdeck** 并重新回放。单元测试和构建已经通过，失败的是 Playwright 浏览器依赖安装。此时系统要求人工核对运行环境，避免把“重跑测试”当作有效建议。

最后打开[评测报告](../evidence/historical-replay.md)。在 8 个有明确运行编号的历史案例中，验证动作匹配从 3 例提高到 8 例，代价是每例多读取一次作业详情。评分没有覆盖根因诊断，也没有重跑上游仓库。
