## 背景

<!-- 为什么做这次改动、原来是什么样。任务/Issue 链接写这里。 -->

## 改动

<!-- 按主题分组，逐条说明改了什么（文件 / 行为）。 -->

## 验证

| 验收项 | 命令或 CI 链接 | 结果 | 验证 SHA |
| --- | --- | --- | --- |
| 三档 stage | `python3 scripts/check_docs.py -root . -stage founding` / `milestone` / `release` |  |  |
| 范围模式 | `--published` / `--staged` / `--strict` / `--inventory` |  |  |
| 单元测试 | `python3 scripts/test_check_docs.py` |  |  |
| 存量配置 | `python3 scripts/check_docs.py -root . -config references/checks-stock.json` |  |  |
| 独立审查 | `codex review` 结论（基线 → 候选 SHA） |  |  |
| BREAKING | 改名 / 配置键 / 退出码语义是否变化 |  |  |

<!-- 结果列写真实输出；失败、未测、不适用分别写明，不写「应该通过」。验证 SHA 是测的那次候选 head。 -->

## 发现但未修改的问题

<!-- 既有问题单独列出，避免「合并了 = 全好了」的错觉。 -->

## 环境 / 依赖 / 数据变化

<!-- 新增或去掉了什么依赖、版本是否变化；是否涉及数据迁移及恢复方式。 -->

## 回滚

<!-- 开 PR 时先写回滚方案（撤销方式、影响范围、数据恢复或向前修复步骤）；合并后在正文补上主线上的 squash SHA。
     squash 提交用 `git revert <squash SHA>`；历史 merge commit 用 `git revert -m 1 <merge SHA>`（先核对父节点）。 -->