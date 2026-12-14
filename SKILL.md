---
name: buildhelper
description: Scaffold and maintain a project's documentation set — goal and scope, architecture with ADRs, milestone plan, phase records, test records, README, CHANGELOG, and project-level AGENTS.md constraints. Use when starting a project, opening or closing a milestone, preparing a release, running a retrospective, or when asked to organize, audit, or scaffold project documentation.
whenToUse: 新项目立项、里程碑开始或结束、发版、复盘，或被要求整理、补齐、审计项目文档
---

# 项目文档建设与维护

阅读本 skill 的 agent 协助用户约定项目文档和工作方式。默认输出中文，代码、命令、标识符、提交信息用英文。

先确定两个目录。**Skill 根目录**是本文件所在的目录（buildhelper 仓库根）；其中的根 `README.md` 介绍 buildhelper，根 `AGENTS.md` 供维护 buildhelper 的 agent 使用，都不是目标项目的文档。**目标项目根目录**由本次任务确定，即使 skill 安装在该项目的子目录中，项目文档也写到目标项目。

| 从 skill 读取 | 在目标项目中编写 |
|---|---|
| `references/templates/README.md` | 根 `README.md`，给项目使用者阅读 |
| `references/templates/AGENTS.template.md` | 根 `AGENTS.md`，给接手项目的 agent 阅读，默认入库，由用户按项目调整 |
| `references/templates/` 中的目标、计划、架构等模板 | 按阶段写入目标项目 `docs/`，只发布已确认且可共享的内容 |

buildhelper 自己的 `docs/` 是本地维护记录。使用者从安装包内的 `SKILL.md`、`references/` 和 `scripts/` 即可开展工作。

## 何时用

- 新项目从零建立文档骨架
- 里程碑开始时写本期计划，结束时写阶段结论
- 发版前对齐 README、CHANGELOG、测试记录
- 文档审计：检查缺失文件、断链、过期命令、重复的 ADR 编号、同一件事的多份副本
- 文档越积越多，需要收敛到唯一归属

## 何时不用

- 只是补一段 API 说明 — 直接改对应文档，不要跑流程
- 用户只想要一份空模板 — 直接从 `references/templates/` 复制给他，不写盘

## 三条硬规则

1. **只补缺，不重写。** 已存在的文件一律先读；已有段落只做校准。项目约定与模板不同时，先指出具体差异、对实际工作的影响，让用户取舍，保留用户已有的修改；结构性改动先给出 diff 摘要并等确认。项目已有本期计划（如根 `ROADMAP.md` 写到本期目标与验收条件）时，以它为本期计划的家，在原处补缺，不另建 `docs/plan.md`。唯一例外是用户明确要求的「存量整理」（见下节）。
2. **写盘白名单。** 只允许写 `README.md`、`CHANGELOG.md`、`AGENTS.md`、`docs/**`。不碰源码、CI 配置、`.git`、依赖清单。项目已有的计划/路线图在白名单外且确实要补缺时，先说明改哪几条并请用户授权一次，不复制成第二份计划。
3. **信息不足就问，不编。** 目标、用户、完成标准探测不出来时，从尚不清楚且会影响当前工作的事项中选一个询问用户；不允许生成占位式假目标然后把流程走完。

## 阶段门与产出

| 触发 | 必产出 | 可延后 |
|---|---|---|
| 立项 | 项目 `README.md`、`AGENTS.md`、`docs/goal.md`。在目标文档中记下最终使用效果和粗略阶段路线 | 架构文档、ADR、详细排期 |
| 首次确定关键设计，或接入已有项目时查明模块边界 | 在 `docs/architecture.md` 记下已确认的边界、依据和选择理由。旧决定的原因无法查证时写「原因未确认」 | 需要单独追溯的取舍再写 ADR |
| 里程碑开始 | 已有计划或路线图的本期目标与 DoD；都没有才建 `docs/plan.md` | — |
| 里程碑结束 | `docs/history/NN-<名字>.md`、计划文档状态更新（`plan.md` 或已有路线图） | 独立测试记录 |
| 发版 | `CHANGELOG.md`、README 的安装与运行节 | — |
| 复盘 / 事故 | `docs/postmortems/YYYY-MM-DD-<标题>.md`，并提炼出一条规则 | — |

阶段门之外不主动生成文档。用户没有说要发版，就不要写 CHANGELOG。

里程碑结案前至少要有一次覆盖 DoD 的实际复验；没有证据就写「已实现，待实际验证」，不勾完成、不写结案结论。agent 自测不等于用户验收（2026-11-28 下游试跑）。

**调研到何时结束。** 先读现有入口、用户材料和约束，只查会改变本期选择的未知项。能用证据说明谁遇到什么问题、已有办法哪里不够、还有哪些假设待验证，就可以提出本期方向。若缺口会改变范围或关键选型，说明备选方案的利弊、推荐理由和未验证之处，让用户决定，或提议一个最小实验；需要做实验的判据是：缺口无法靠读代码或现有测试判定，且选错要返工一小时以上。其余未知记下何时需要再查。局部修正只需说明复现条件和影响面。

**阶段到何时完成。** 用一次完整使用来命名阶段。例如“说一句话后看到字幕”包含输入和可见结果，采集、识别和显示可以各自验证、分别提交。只细化当前阶段的操作、预期结果、适用反例和提交边界。方向、范围和验收方式确认一次即可执行，范围变化或出现新的关键取舍时再讨论（2026-11-26 协作约定）。

## 三种调用场景

同一个 skill，三套起手式。先判断处在哪一步，再决定要不要新建文件。

| 场景 | 起手动作 | 产物 |
|---|---|---|
| 开工（bootstrap） | 探测项目类型 + 盘点已有文档 | 缺失的核心文档骨架 |
| 中期（maintain） | 先找本期计划的家：`docs/plan.md`、根 `ROADMAP.md` 等 | 只补缺、只校准 |
| 收尾 / 整理（consolidate） | 先跑 `--inventory`，出清单等确认 | 合并、归档、删除后的收敛结果 |

判断错了代价很高：中期误当开工＝重复造文档；开工误当整理＝把仅有的几份也清掉。拿不准就直接问用户处在哪一步。

## 执行顺序

1. **探测（只读）** — 见下节；先看清项目是什么，再决定写什么。
2. **盘点** — 列出「已有 / 缺失 / 过期」三列，不要边盘点边写。
3. **询问** — 用“谁做什么、会看到什么结果”复述用户已确认的方向。选项中的例子不等于选定的方案。如果同一句需求有两种解释，会改变用户能做什么或看到什么，先说明差别，一次问一个问题。可以后定的记为开放问题；普通、可回滚且不改变使用效果的实现细节留给编码时决定，不逐项追问。
4. **生成** — 只写缺失项；从 `references/templates/` 复制，替换掉所有 `<!-- fill -->`。
5. **交叉校验** — 对照本次立项的原话和已查证的项目事实，核对 README、目标和架构描述的输入、输出与范围是否一致。按交付清单分别核对项目名和目标目录。用户只确认了使用形态时，具体场景可标为示例，影响范围的歧义列为开放问题。建议不得写成决定，候选指标须经用户认可才能作为验收门槛（2026-11-26 立项试用反馈）。README 和 `AGENTS.md` 里的可运行命令须有实际入口（能定位到脚本、工作目录和参数）；只核对入口记「入口已核对」，按文档执行并看到预期的首个结果才记「命令已实测」。有计划后核对范围，发版时再核对变更记录。
6. **自检** — 新建或调整文档骨架、阶段交付或审计时，使用 skill 安装目录中的校验器，以目标项目为 `-root`（见「校验」）；退出码 `1` 表示有 FAIL。存量项目先区分内容缺口和检查配置不匹配：缺内容就补原文，等效章节只因标题不同而报缺时保留原文，用项目配置匹配已有标题（见「项目适配」）。**判定“等效”的判据**：该标题下的正文覆盖了本批次要求的全部要点；只有“正文已覆盖、仅标题不同”才算等效，历史批次里的同名标题不能给本批次作证。退出码 `2` 表示用法或配置错误。文档入库时可加 `--staged` 辅助检查。它按索引选文件、并直接读取索引里的内容（`git show :<path>`），所以“工作区已修好、索引里还是坏的”会被抓出来，最终用 `git diff --cached` 审阅实际暂存的内容。日常纯代码改动若未改变文档所述行为、命令或约定，运行对应代码测试即可。
7. **报告** — 新增、修改、跳过分别列清；跳过必须给理由。

新建或整理下游 `AGENTS.md` 时，交付前按 `references/checklist.md` 的 Git 核对项通读成稿。不要求照抄模板：已有等效约定就保留，新生成时漏掉的补齐；已有项目明确采用不同做法时，保留原文，说明差异与影响，让用户取舍。结构检查通过不能代替这一步（2026-11-26 下游试用）。

编写下游项目指令时，区分局部待定项和影响全局的冲突：前者列明影响，其余工作继续；后者先请用户取舍。阶段或关键改动需要独立只读审查时，沿用用户或目标项目的授权，没有授权先问；模板本身不构成授权。交接和复验方式见 `references/templates/AGENTS.template.md`。引导用户从最短的完整流程开始，只记录实际验证的场景。阶段结案时用 `references/templates/phase.md` 记录反馈去向，需要保留复现步骤时使用测试记录模板。

## 一份文档只有一个家

文档乱的根因不是数量，是同一件事有几份文档。新建文件之前先查这张表；表里没有归属的先问，默认不建。下表用于下游项目，`docs/` 选择性入库。buildhelper 自身的 `docs/` 是维护过程记录，只留本地。

| 内容 | 唯一位置 | 入库 |
|---|---|---|
| 入口、安装、许可 | `README.md`、`INSTALL.md`、`LICENSE` | 是 |
| agent 约束 | `AGENTS.md` | 是 |
| 版本变化 | `CHANGELOG.md` | 是 |
| 目标与非目标 | `docs/goal.md` | 已确认、可共享的目标 |
| 架构、模块边界 | `docs/architecture.md`（模块多才拆 `docs/modules/`） | 已确认、可共享的边界 |
| 里程碑与 DoD | `docs/plan.md`；项目已有路线图时以它为本期计划的家 | 已确认的共享路线与验收条件 |
| 决策与理由 | `docs/adr/NNN-*.md` | 已采纳、可共享的决定及理由 |
| 对外接口契约 | `docs/api/` | 可向仓库读者公开的契约 |
| 验收与缺陷 | `docs/test-records.md` | 脱敏后的实测结论与复现方法 |
| 阶段结论、复盘 | `docs/history/`、`docs/postmortems/` | 可共享的结论。原始日志、设备信息和未公开材料留在本地 |

三条推论：

- `*_api.md`、`*_module.md` 散落在模块目录，就是同一件事的多个副本，校验器会报 `duplicate scope`。
- 归档目录（`adr/`、`history/`、`postmortems/`）允许增长；`docs/` 其余文件有预算（`checks.json` 的 `budgets`），超了说明该合并，而不是接着加。
- 过程物料（`plans/`、`specs/`、带日期的设计稿）用完归档成一份阶段结论，原件不要留在现行文档里。


## 存量整理（仅在用户明确要求时）

用户说「整理 / 合并 / 清理 / 迁移文档」才进入；其余情况一律走上一节的「只补缺」。整理会删改已有内容，权限和风险都不同。

1. **递归盘点，不看索引。** 用 `glob` 列出全部 `*.md`（跳过 `node_modules`、`.venv`、构建产物），不要只读 README 的文档索引——索引本身可能过期，没被索引的文档恰恰最该处理。
2. **先分类，不写盘。** 每份标一类：**保留**（仍有效）、**合并**（结论有效但归属错）、**仅本地**（有价值但不入库）、**删除**（已被替代或纯过程流水）。给出四列清单和份数。
3. **合并与删除必须写去处。** 每条都要说明：有效结论搬到哪份文件的哪一节、哪些引用要同步改。没有去处的不能删——原样搬进 `docs/history/` 不算处理，归档不是垃圾桶。
4. **停等确认。** 清单交给用户，等明确批准再动；批准范围之外的文档不碰。
5. **执行后复验。** 跑一次校验，报告删了几份、合并了几条结论、哪些引用被更新、哪些判定为仅本地。

## 探测清单（只读）

- **是不是一个项目**：根目录有 `README` 或清单文件 → 是项目；根目录没有 `README` 但有子目录自带 `.git` → 是容器工作区，让用户挑一个子项目，不要给容器根写文档；纯笔记、归档、下载目录不接入，除非用户明确要求（2026-11-22 studyAI 实测：容器根上校验只会得到 4 个无意义的 FAIL）
- 清单文件：`package.json`、`pyproject.toml`、`go.mod`、`Cargo.toml`、`*.csproj`
- 命令来源：清单里的 `scripts`、`Makefile`、`justfile`、CI 配置
- 已有文档：`README*`、`docs/**`、`CHANGELOG*`、`AGENTS.md`、`CLAUDE.md`、`ROADMAP*`
- 项目配置：`docs/checks.json`、根 `checks*.json`；有就先读，校验时用 `-config` 指它，不要拿默认规则套存量项目。根目录若有一份从 skill 复制的 `checks-stock.json`，提醒用户改用 skill 安装目录里的那份并清掉复制件，删除需授权（2026-11-28 下游试跑）
- 写入前核对目标项目的 `.gitignore` 和 Git 已跟踪文件。buildhelper 的忽略清单仅供维护本仓库使用。下游沿用自己的规则，不复制该清单。若 skill 仅供项目本地使用，只忽略它的具体安装目录。若既有规则会排除原本要共享的文档，说明影响，请用户取舍。
- 事实来源：所有命令从上述文件抄，不凭印象写；查不到就标「未验证」

## 每份文档的最低要求

| 文件 | 必须有什么 |
|---|---|
| `README.md` | 适用人群、用途、已有与待验证的能力。从干净环境到首个可观察结果的步骤，或明确当前尚无可运行入口。只链接已经存在且可共享的文档 |
| `docs/goal.md` | 问题、用户、最终使用效果、非目标、成功标准和粗略阶段路线 |
| `docs/architecture.md`（按需） | 写实际组件边界、数据流和已确认的设计理由。已有 ADR 时再加索引 |
| `docs/adr/NNN-*.md` | 背景、决策、备选、后果 |
| `docs/plan.md` | 本期目标、粗粒度任务、DoD、风险、验收方式 |
| `docs/history/NN-*.md` | 达成情况、未完成及原因、风险、下阶段 |
| `docs/test-records.md` | 验收结论、已知缺陷与复现、证据位置 |
| `AGENTS.md` | 简明协作约定、可复现的命令和运行要求、实际模块边界、禁止事项、验收及本地提交方式 |

长度上限的数值和口径都只在 `references/checks.json`：`maxLines` 是上限，`length` 段决定怎么算、何时报；`level` / `tolerance` / `countBlankLines` 三个键必须写全，脚本不内置默认值（ADR-006）。配置里设了 `maxLines` 却没有 `length` 段时不套用隐藏默认值：普通模式输出 `skip length (unverified)`，`--strict` 下按配置错误 `exit 2`，不静默放行。仓库配置按非空行计数，超出上限 25% 以内不输出任何内容，再多才给一条 advisory WARN，退出码不变；`--strict` 下超过上限即 FAIL。**行数是事后体检，不是写作预算**：超限先拆分或迁到归属目录，不要为凑数删掉描述、命令、错误原文这类可验证内容（2026-12-11 用户反馈：agent 会把 `47/40` 当目标去压缩说明）。

## 反模式（禁止）

- 一次性生成全套文档；空表格、空章节、`TBD` 留在交付物里
- 独立 `FIXME.md` / `TODO.md` 当长期仓库（改用 issue，或代码内 `FIXME(owner,#id): 原因`）
- `plan.md` 细化到任务级；`README.md` 里塞目标、架构、计划
- 把命令手抄进 README 而不指向真实脚本名
- 用自己编的目标替代用户确认，或把「待定」当成已完成
- 不要链接此刻不存在的文件：阶段文档等它产生后再加索引（2026-11-22 dogfooding 暴露，模板索引会让立项即断链）
- 为了让长度检查通过去删描述、合并句子或省略示例：先拆分或迁到归属目录；真要精简只删重复，不删事实（命令、路径、错误原文、数据）
- 存量项目不要为了通过长度检查去压缩 README：先补缺失文档，超长记为已知（2026-11-22 ctrip：168 行 vs 上限 40，压缩等于重写）
- 把「整理」做成「旧文档原样搬进 `docs/history/`」：归档不是去处，结论必须有新的落点，引用也要跟着改
- 只按 README 索引盘点存量文档：没被索引的文件永远处理不到，而它们往往最该处理
- 同一件事开第二份文档：先查「一份文档只有一个家」，有归属就合并进去
- 项目已有路线图或计划仍另建 `docs/plan.md`：已有计划覆盖本期就补原处，没有才建
- 把 `*_api.md`、`*_module.md` 平铺在模块目录里：这是同一文档的副本，校验会报 `duplicate scope`
- 整理只搬运不收敛：`docs/` 超出 `budgets` 说明还在堆积，搬进 `docs/history/` 不等于处理

## 校验

`scripts/check_docs.py` 检查必填文件、必填章节、长度超限、相对链接、**发布边界**（已发布文件不得链接被 `.gitignore` 忽略的路径）、**重复归属**（`*_api.md` 之类不在唯一位置）、**文档预算**（`docs/` 下的文件数）、ADR 编号、残留占位符、**疑似凭据**。只用 Python 3.8+ 标准库，Windows / macOS / Linux 是同一份脚本。

```text
python3 "<skill 根>/scripts/check_docs.py" -root "<目标项目根>" -stage founding   # macOS / Linux
python  "<skill 根>/scripts/check_docs.py" -root "<目标项目根>" -stage founding   # Windows
```

项目已有文档时，改用 `-config "<skill 根>/references/checks-stock.json"` 跑：它只放宽已有文档的长度上限，不需要复制进项目（见「项目适配」）。

`-stage` 三档，累计：`founding`（默认，按立项所需文件检查）、`milestone`（加里程碑计划，默认 `docs/plan.md`，项目可配置成已有路线图）、`release`（加 `CHANGELOG.md`）。先从已有文档判断阶段：本期计划已存在就用 `milestone`，要发版才上 `release`；拿不准才用默认的 `founding`。直接上 `release` 会给立项阶段的正常缺项刷 FAIL。
**档位只决定“查哪些文档”，不等于授权**：用户指定 `release` 只做只读预检；写 `CHANGELOG.md`、改版本号、宣称可发布，都要用户另行明确授权。`docs/test-records.md` 属于“存在即检查”，三档都会查，不是发版专属缺口。

三种范围，互斥，选一个：

| 模式 | 校验对象 | 用在哪 |
|---|---|---|
| 本地（默认） | 磁盘上的全部文档，含被忽略的 `docs/` | 写文档时的自检 |
| `--published` | 只校验会随仓库发布的文件，被忽略的从必填清单剔除；显式 `-stage community` 例外：必检文件不在发布范围即 FAIL | CI、验收克隆下来的仓库 |
| `--staged` | git 索引：这次提交真正会包含的文件 | 提交前、pre-commit |

`--staged` 读的是索引而不是 `.gitignore`，所以「已跟踪但被忽略」的文件照常校验；未跟踪的文档会报 `skip untracked`，工作区与索引内容不同会报 `note worktree differs`（**校验的是索引内容**，路径存在性也按索引判断）。它不是仓库或无 git 时以 `2` 退出并说明原因。项目根只是外层仓库的子目录时，先 `git rev-parse --show-toplevel` 确认仓库根：索引属于外层仓库，`--staged` 的结论不一定等于本项目单独入库的范围（2026-11-28 下游试跑）。

`--inventory` 是只读报告：为每份文档标出角色（`entry` / `goal` / `architecture` / `api` / `process` …）、行数、是否入库，以及处置建议 `keep` / `merge` / `archive` / `review` 和目标位置。落在某个归属目录里的文档（例如 `docs/api/`、`docs/modules/`、根 `API.md`）直接算 `keep`，不看文件名是否匹配通配符；`merge` 的目标是该归属的第一个允许位置。它不移动、不删除任何文件。整理场景先跑它，把表格交给用户确认，再按批准的范围动手。

缺默认文件时，校验器会在当前模式的文件范围内查 `alternatives`（默认来自 `references/checks.json`）。例如缺 `docs/plan.md` 时，可能提示已有 `ROADMAP.md`，`--inventory` 会把候选路线图标为 `keep`、角色为 `plan`。发布模式只考虑未被忽略的候选文件，暂存模式只考虑 Git 索引中的候选文件。先读候选文档，核对它是否覆盖本期计划，再决定在哪里补缺。

凭据扫描是**规则匹配，不是保证**：只匹配常见 Token、云访问密钥、私钥头、带口令的 URL、`password=` 之类的赋值，命中时只输出 `文件:行号` 和规则名，绝不回显原文；`<your-token>`、`xxx`、`example` 这类占位符放行。它不查 Git 历史、不扫被忽略的文件，也不承诺能识别全部秘密——真实凭据不要写进文档，改用环境变量。默认报 WARN，`--strict` 升为 FAIL。配置文件的未知固定字段同样默认 WARN、`--strict` 升为 FAIL；`extends` 链按层校验，诊断给键路径与所在文件；类型错误以 `2` 退出并给出一行 `error:`。

退出码约定：`0` 通过、`1` 有 FAIL、`2` 用法或配置错误（`-root` 不存在、`checks.json` 缺失或语法坏、阶段名不认识、`--published` 与 `--staged` 同时给）。脚本不打印 traceback，错误一律一行 `error: ...`。文档按 UTF-8 → GB18030 依次尝试解码，UTF-8 BOM、CRLF、GBK 都能正确匹配章节。

扫描范围按模式不同：本地模式照常读取必填文件所在的本地文档目录（通常就是被忽略的 `docs/`），其他被忽略路径（归档、生成物、`study/` 这类研究目录）跳过，并打印 `skip  gitignored (not scanned)` 列出排除了哪些；`--published` 只扫会随仓库发布的文件。每次运行都会打印 `config <配置文件>` 和一行 `scan ...`，写明扫了几份、跳过几份，判断「没报警」是真没问题还是没扫到，看这几行。**判定一次检查是否真的生效**：`config` 行确认用的哪份配置，`scan` 行确认扫到几份；带 `skip` 的检查即使同段输出里有 `ok` 也不能算通过；`skip` 会标类别：`expected-exclusion`（模式/阶段预期排除，不算失败）、`unverified`（无法判定）、`unavailable`（该跑没跑），后两类不得当成通过。代码围栏里的示例链接和 `<!-- fill -->` 不算真链接、也不算未填占位符。没有 Python 时不要硬跑，按 `references/checklist.md` 人工核对。

阶段、章节、长度上限与口径（`length`）、文档预算、归属规则都在 `references/checks.json`，要加检查项就改那个文件，不改脚本。
文档漂移与规划接续也在同文件配置（`lifecycle.drift` / `lifecycle.next`）：改动集合里有代码却没有任何 markdown 改动时按 `drift` 报 WARN 或 FAIL；`docs/plan.md` 的「本期范围」全部完成而「下一个里程碑」为空时按 `next` 处理。阈值语义见 `references/lifecycle.md` 第四、五节。
多文件文档目录由 `collections` 约束结构：`docs/adr/*.md`、`docs/history/*.md`、`docs/postmortems/*.md` 逐个检查必填章节与长度。**章节**按 `level`（默认 `warn`）/ `touchedLevel`（默认 `fail`）判：改动或新增的文件必须结构合规，避免“只补一半也算完成”；**长度**只按 `length` 段判，不跟随改动状态——改一份 ADR 不会因为它写长了就判失败。
`AGENTS.md` 的「已踩的坑」由 `lessons` 检查：每条须带来源日期（`YYYY-MM-DD`），条数不超过 `maxItems`（默认 10）。超限时先合并或淘汰，而不是继续堆叠；改动过该文件时未达标直接失败。

### 项目适配

配置中，`files` 条目的 `checkIfPresent: true` 让校验器在文档出现后检查章节和长度。下游架构文档默认采用这条规则。如果项目把同一文件列入某个 `stages` 阶段，从该阶段起按必填处理。发布模式和暂存模式沿用各自的文件范围。

存量项目直接指向 skill 自带的配置，**不要把它复制进项目**：

```text
python "<skill 根>/scripts/check_docs.py" -root "<目标项目根>" -config "<skill 根>/references/checks-stock.json"
```

`references/checks-stock.json` 只放宽已有 README 和架构文档的长度上限，其他规则照旧（`length` 的口径一并继承）。它 `extends` 同目录的 `checks.json`；`extends` 按**配置文件所在目录**解析，复制单个文件到项目后会找不到基础配置，以 `2` 退出并打印缺失路径。

项目要加自己的规则时，另写一份项目配置并 `extends` 上面那份。相对路径从新配置所在目录算起，例如 skill 装在 `.agents/skills/buildhelper`、项目配置放 `docs/checks.json`：

```json
{
  "extends": "../.agents/skills/buildhelper/references/checks-stock.json",
  "stages": { "milestone": ["ROADMAP.md"] },
  "files": {
    "ROADMAP.md": { "sections": ["## 当前里程碑（M1）", "### 完成定义（DoD）", "### 风险", "### 验收方式"], "maxLines": 120 },
    "AGENTS.md": { "sections": ["## Commands", "## Restrictions", "## Definition of done"] }
  }
}
```

`files` 按文件、`stages` 按阶段浅合并，其余键整键覆盖，只写差异项即可；`extends` 成环以 `2` 退出。`sections` 按标题原文精确匹配，标题带后缀时要写全（如 `## 当前里程碑（M1）`）。如上例，里程碑阶段可直接校验项目原有的 `ROADMAP.md`。已有 `AGENTS.md` 的章节承担同样的职责时，可在 `files` 中覆盖 `sections`，按实际标题填写，保留原文和既有约定。写完先跑一次 `-stage milestone -config docs/checks.json`，核对第一行 `config` 指向项目配置，并检查两个文件的章节结果。

**项目配置必须保住这三段，否则下游相当于没检查**：`lessons`（`AGENTS.md` 经验条目带日期、不超上限）、`collections`（ADR / 阶段记录 / 复盘的结构）、`lifecycle`（文档漂移与规划接续）。做法二选一：`extends` skill 的配置（推荐，新增检查会自动继承），或在新配置里显式复制这三段。确认继承是否生效：用同一 `-root` 分别跑 `-config <项目配置>` 和 skill 默认配置，对比 `lessons` / `collections` 的结果行；项目里没有对应文件或该节时两处都不打印，属正常。

## 资源

- `references/templates/` — 9 份模板，按阶段门取用：`README.md`、`AGENTS.template.md`（指令模板，防止被误读为当前生效的 `AGENTS.md`）、`goal.md`、`plan.md`、`architecture.md`、`phase.md`、`adr.md`、`test-records.md`、`postmortem.md`
- `references/checklist.md` — 交付前逐条勾
- `references/lifecycle.md` — 事件 → 文档的触发表：什么事件该动哪份文档、文档漂移怎么判定、本期做完之后接什么
- `references/templates/community/` — 4 份社区文档模板（`CONTRIBUTING`、`SECURITY`、`CODE_OF_CONDUCT`、`SUPPORT`），下游复制到 `.github/`；对应 `-stage community`
- `references/checks.json` — 唯一规则源：阶段 → 文件集、必填章节、长度上限、凭据规则、替代文档（`alternatives`）
- `references/checks-stock.json` — 存量项目起点：用 `-config` 直接指向，只放宽长度；不要复制单文件
- `scripts/check_docs.py` — 必填文件 / 必填章节 / 相对链接 / ADR 编号 / 占位符 / 发布边界 / 凭据
- `scripts/test_check_docs.py` — 校验器单元测试，改脚本后运行；需要可写临时目录和 Git
