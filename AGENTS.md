# AGENTS.md — buildhelper

本文件供维护 buildhelper 仓库的 agent 使用。调用此 skill 时读取 `SKILL.md`，下游项目的指令范本在 `references/templates/AGENTS.template.md`。

## 命令

```bash
# 校验文档骨架。退出码 0 通过 / 1 有 FAIL / 2 用法或配置错误
python3 scripts/check_docs.py -root . -stage founding
# 阶段累计：milestone 加 docs/plan.md，release 加 CHANGELOG.md
# 发布物 / 提交内容 / 存量项目长度放宽
python3 scripts/check_docs.py -root . -stage release --published
python3 scripts/check_docs.py -root . --staged
python3 scripts/check_docs.py -root . -config references/checks-stock.json
# 只读盘点：每份文档的角色与 keep/merge/archive 建议，不改文件
python3 scripts/check_docs.py -root . -stage release --inventory
# 反例：空目录 founding 应 exit 1；release 缺 CHANGELOG 应 exit 1；未知阶段应 exit 2；--published 与 --staged 同给应 exit 2
# 运行校验器单元测试（需要 Python 和 Git）
python3 scripts/test_check_docs.py
```

## 禁止事项

- 不要把规则写回脚本或 `SKILL.md`：阶段、章节、长度只在 `references/checks.json`（ADR-006）
- 不要给校验脚本加第三方依赖，也不要让它打印 traceback：异常一律收敛成一行 `error: ...` 并 exit 2
- 不要把模板命名为 `AGENTS.md` / `CLAUDE.md`。Windows 大小写不敏感，`agents.md` 会被当成真指令注入会话
- 不要在 `SKILL.md` 里写具体项目的路径或命令，只写探测顺序
- 不要一次生成全套文档，不要用 `<!-- fill -->` 占位充当完成
- 不要为某次事故单独加一条规则而不注明来源（issue 号或日期）
- 不要把 skill 物料放回 `skill/` 之类的子目录：DSH 只发现一层 `<根>/<名字>/SKILL.md`，多一层就失去「克隆即用」（ADR-004）
- 不要提交 `docs/` 下任何文件：整个文档集都是本地过程记录，`.gitignore` 已挡（ADR-007）
- 不要让脚本自动移动或删除文档：`--inventory` 只出建议，收敛动作必须由用户确认（ADR-008）

## 仓库结构与运行要求

- 仓库根即 skill 根（ADR-004）。入口为 `SKILL.md`，模板和规则在 `references/`，校验器和测试在 `scripts/`。
- 校验器使用 Python 3.8+ 标准库，索引模式需要 Git。文档按 UTF-8 → GB18030 依次尝试解码，UTF-8 BOM 与 CRLF 都能处理。
- 文档写入白名单：`README.md`、`CHANGELOG.md`、`AGENTS.md`、`SKILL.md`、`docs/**`、`references/**`、`scripts/**`。
- 提交前逐项检查 `git diff --cached`。文档示例使用仓库相对路径或占位符。机器标识、个人目录、工具安装状态和原始日志留在本地（2026-11-26 文档审查）。

## 交付与审查

- 交付流程、闸门与审查门槛见维护者本地的全局流程 `05-多 Agent 协作与提交推送流程.md`（不在本仓库）；验收命令见「完成定义」。
- 改校验器、`checks.json`、CI 或发布物：必须 `codex review`（基线 + 候选 SHA + 验收条件），自审不算；纯文案可自审并标注。
- PR 用 `.github/pull_request_template.md`，正文写完存 `temp/pr-body.md` 再 `gh pr create --body-file`。
- `master` 保护尚未开启（05 待决 #2）：直推是能力不是许可，push 仍是单独的发布动作。

## 完成定义

- 改 `SKILL.md`、模板、`checks.json` 或 `check_docs.py` 后，必须跑三档 `-stage` 并贴实际输出：正常 `0`、空目录 `1`、坏配置或未知阶段 `2`
- 改校验器后还要跑 `--published`、`--staged`、`--strict`、`--inventory` 与 `-config references/checks-stock.json`，并核对单元测试结果。受限环境的已知问题和替代验证见本地 `docs/test-records.md`
- 新增检查项时同时给正例（应 0 FAIL）和反例（应非 0）
- 文档与实现不一致时先改文档

## 已踩的坑

> 每条一行：现象 → 规则（YYYY-MM-DD，来源）。上限 10 条，超了先合并或淘汰；连续 10 个任务没再触发就删。

- `git diff --stat` 只统计未暂存改动，暂存后就看不到 → 提交前核对用 `git status --short --branch` + `git diff --cached --stat`（2026-11-28，评审反馈）
- 回读校验重新猜编码会把 GBK 的 `C2 B7` 当成 UTF-8 → 写入前保存 payload，写后按字节比对（2026-11-28，校验器修复）
- Python `tempfile` 清理要 chmod，受限沙箱下会抛 PermissionError → 单元测试在非受限环境执行（2026-11-30，本地验证）
- `--staged` 只切了一部分检查时，“工作区已修好、索引里还是坏的”照样通过 → 内容读取必须共用同一个索引入口，文件枚举也必须来自索引（2026-11-30，复审第 2 轮）
- `--staged` 的“内容”和“路径存在性”必须来自同一个索引视图：只切内容不切存在性，会把索引里完整的 README 误报成 `missing file`，也会把只在索引里的链接目标误报成断链（2026-11-30，复审第 3 轮修复）
- staged 下任何 `is_file()` 判断都是漏检入口：只要它决定“要不要检查”，删掉工作区文件就能让该检查静默跳过 → 一律改用 `file_exists()`（2026-12-01，复审第 4 轮）
- 解析 markdown 结构（标题层级、小节边界、表格归属）前先过 `mask_fenced()`：示例代码里写的 `## xxx` 会被当成真标题，把一节提前截断，让后置检查静默放行（2026-12-01，复审第 5 轮）
- Windows runner 上直接 `print` 子进程输出会因 cp1252 报 `UnicodeEncodeError`（`ok lessons ... 条` 命中）→ CI job 级设 `PYTHONIOENCODING: utf-8`，action 同步升到 node24 版本（2026-12-01，CI run 28）
- 长度上限是事后体检、不是写作预算，策略也只能有一份：脚本不内置默认值、`length` 三键必填；超限文案给拆分出口，缺 `length` 段输出 `skip`、`--strict` exit 2（2026-12-11，用户反馈 + 复审 #1/#2，ADR-011/ADR-006）
- 本地提交 66 秒后被维护者手动推到 master：master 上的提交默认会被发布 → 审查要在提交前完成；未审查的候选只放分支或标 wip，别留在 master；已发布的提交只能补审查与新提交（2026-12-14，直推事故）

## 文档指针

- 目标与范围：`docs/goal.md`（仅本地）
- 架构：`docs/architecture.md`（仅本地）
- 计划与 DoD：`docs/plan.md`（仅本地）
- 决策：`docs/adr/`（仅本地）
