# 变更日志

> 只记对外可见的变化：新增、变更、修复、移除。破坏性变更标 **BREAKING**。

## 未发布

- **BREAKING** 技能改名：frontmatter `name` 由 `project-docs` 改为 `buildhelper`，安装目录、符号链接、示例路径与 CI 断言同步更新。按旧名安装的目录需改名为 `buildhelper`，否则目录名与 `name` 不一致。
- 长度检查改为 advisory：默认只数非空行，超过 `maxLines` 25% 才输出一条 WARN，退出码不变；`--strict` 下超过上限即 FAIL。新增顶层配置 `length`（`level` / `tolerance` / `countBlankLines`）。
- `collections` 的长度不再跟随 `touchedLevel`：改动过的 ADR、阶段记录、复盘超长只会 WARN，结构不合规仍 FAIL（ADR-011）。
- 修复文档自相矛盾：`SKILL.md` 曾同时声明「超限 WARN 不阻断」和「改动文件超限 FAIL」，现统一为上面的口径，并在 WARN 文案里给出拆分/迁移出口。
- 长度规则单一来源（复审 #1）：脚本不再内置 `level` / `tolerance` / `countBlankLines` 默认值，`length` 段三键必填；配置设了 `maxLines` 却没有 `length` 时输出 `skip length (unverified)`，不再套用隐藏默认值（ADR-006）。
- 修复容差边界（复审 #2）：上限 `100`、容差 `0.15` 时正好 `115` 行不再误报 WARN；`1e308` 这类超大容差不再抛 `OverflowError`，非有限容差（含超出浮点范围的整数）按配置错误退出 `2` 并指出键路径。
- 同步 `--strict` 说明（复审 #3）：中英文 README 与 `--help` 均列出「未知配置键、超长文档」两类失败。
- 回补严格长度门禁（复审第 2 轮 #1）：配置设了 `maxLines` 却缺 `length` 段时，普通模式仍输出 `skip length (unverified)`，`--strict` 则报 `--strict needs a length policy` 并 `exit 2`，不再让旧配置的严格校验从失败变成功。
- 修复长度策略的复审发现：缺 `length` 段的门禁改在实际执行到带 `maxLines` 的规则时才触发（元数据与范围外规则不再误报）；范围外的下划线规则仍校验 `maxLines` 类型，不能靠 `3.0` 绕过严格门禁；容差按配置字面值用 Fraction 精确比较，`100 × 1.15` 正好 115，`0.149999999995` 与 30 位小数容差都不受浮点或 Decimal 上下文舍入影响；小于 `1/maxLines` 的容差先短路（阈值按操作数精度精确比较），避免 `1e-1000000` 这类值展开巨大分母；超出 Decimal 指数范围的浮点按 `inf` 处理，元数据仍忽略，`length.tolerance` 报键路径而不是 `unexpected failure`。
- 新增 `.github/pull_request_template.md`：PR 正文统一带验收命令、验证 SHA、审查结论与回滚方案。
- `AGENTS.md` 改为 Ubuntu 口径（`python3`、正斜杠、bash 围栏），新增「交付与审查」一节并指向全局流程；「已踩的坑」合并两条长度规则、补一条推送事故。

## 0.4.1 — 2026-12-06

- 修复 `secrets.rules` 未知固定字段被静默放行：拼错 `pattern` 等字段现在默认 WARN、`--strict` 升 FAIL。
- 配置类型错误改为在合并与解析 `extends` 之前报出，并定位到文件与键路径（如 `extends: true`、`files.README.md: 5`）。
- 规划接续与必填检查共用范围判定：`--staged` / `--published` 排除的计划归 `expected-exclusion`，不再误报 `unverified`。

## 0.4.0 — 2026-12-06

- 配置未知键不再静默：`checks.json` 的未知固定字段默认 WARN、`--strict` 升为 FAIL；诊断给出键路径、所在配置文件与建议拼写。`extends` 链按层校验，动态键（阶段名、文件名、glob）不误报；类型错误以 `2` 退出并给出一行 `error:`。

- 修复 F1 的兼容性回退：旧式 `requiredFiles` 的 `sections` 仍接受「备选标题」数组，不会被当成类型错误（`skipped`）。

- 检查没跑不再显示 `ok`：生命周期漂移与规划接续改为 `skip` 行并标类别（`expected-exclusion` / `unverified` / `unavailable`）；无 git 时文案不再误写 `--staged`。退出码不变。

- CI 修复 Windows 断言步骤：job 级设 `PYTHONIOENCODING: utf-8`，避免打印含中文的校验输出时因 cp1252 报 `UnicodeEncodeError`；`actions/checkout`、`actions/setup-python` 升到 node24 版本（v7），消除 Node.js 20 弃用告警。

- 规划接续改为**全程在遮蔽围栏后的文本上解析**：示例表格里的 `pending` 行不再被算作本期未完成，代码块里的示例里程碑也不再被当成已有接续。

- 「本期范围」解析前先遮掉围栏代码块：代码里写成 `## Example output` 的标题不再被当成真标题提前结束小节，避免“本期已完成但无接续”被误判为通过。

- `--staged` 下 `plan_document` 与 `check_lessons` 改用 `file_exists()` 判断存在：此前删掉工作区文件即可让规划接续与经验条目检查静默跳过（索引里仍是坏的，却 exit 0）。
- 「本期范围」解析遇到同级或更高层级标题即停止，后续章节里的表格不再被算作本期条目。
- `collections` 的通配匹配统一按平台大小写语义（Windows 不敏感、POSIX 敏感），`sample.MD` 在两种模式下结论一致。
- 链接目标与入库范围判断共用同一套索引查询，目录按 `name/` 前缀匹配；指向“含已暂存文件的目录”不再误报 `links to unindexed path`。

- `--staged` 的路径存在性与链接目标判定也改为以索引为准：此前只切了内容，索引里完整的 README 会被误报 `missing file`，只在索引里的链接目标会被误报断链。
- `collections` 的暂存分支改用与 `Path.glob` 相同的分段通配语义，`docs/adr/archive/old.md` 不再被误当作 `docs/adr/*.md`。
- `-stage community --published` 现在会对未发布的社区必检文件报 `missing file (not published)`；该检查只覆盖本阶段自己的四份文件，不牵连本地过程文档。
- 本期范围全部完成、但 `## 下一个里程碑` 标题被删除时，不再算“跳过”，按 `lifecycle.next` 处理（默认失败）。

- `--staged` 统一以**索引**为来源：文件枚举改为从 `git ls-files` 取 markdown 与 ADR，占位符、链接、凭据扫描共用同一个索引读取入口。此前这四类检查仍读工作区，出现“暂存带占位符/坏章节的文档、再只改工作区”也能通过的情况；现已补两条回归覆盖「索引坏、工作区好」与「索引有、工作区已删」。

- `--staged` 改为校验**索引里的内容**（`git show :<path>`）；此前读工作区，导致“工作区已修好、索引里还是坏的”这次提交仍能通过。
- 显式选择 `-stage community` 时，索引中缺这四份文件不再算 local-only 跳过，而是报 `missing file (not in git index)` 失败。
- 规划接续只看当前检查范围里的主计划：`--published` 不再因本地 `docs/plan.md` 报错；`--staged` 读索引版本。
- `docs/plan.md`「本期范围」的空状态按未完成处理；「下一个里程碑」只写 `待定` / `TBD` / `待办` / `暂无` 视为未填写。

- 新增 `lessons` 检查：`AGENTS.md` 的「已踩的坑」每条须带来源日期，条数不超过 `maxItems`；改动过该文件时未达标直接失败，存量只告警。模板同步带上该节，下游项目随 skill 一起获得。

- 新增 `collections` 检查：`docs/adr/*.md`、`docs/history/*.md`、`docs/postmortems/*.md` 逐个核对必填章节与长度。存量文件按 `level`（默认 `warn`）；本次改动或新增的文件按 `touchedLevel`（默认 `fail`），改过就必须合规。

- 新增文档漂移与规划接续检查：改动集合里有代码却没有任何 markdown 变更时按 `lifecycle.drift` 告警；`docs/plan.md` 的「本期范围」全部完成而「下一个里程碑」为空时按 `lifecycle.next` 失败。阈值与触发时机见 `references/lifecycle.md`，开关在 `references/checks.json` 的 `lifecycle` 段。

- 校验器缺默认文件时会指出项目已有的等价文档（`checks.json` 的 `alternatives`，例如缺 `docs/plan.md` 时报出根 `ROADMAP.md`）。替代提示与 `--inventory` 按当前检查模式筛选候选文档，发布模式以忽略规则为准，暂存模式以 Git 索引为准。

- 项目配置的 `stages` 改为按阶段浅合并，覆盖某一档时不必重复其余阶段清单；`extends` 解析失败的错误信息注明「相对配置文件目录解析」。

- 存量项目改为直接用 `-config` 指向 skill 自带的 `references/checks-stock.json`，不再建议复制；复制单文件会因 `extends` 无法解析基础配置而失败，项目自定义规则改为另写配置并 `extends`。示例演示如何在配置中匹配既有 `AGENTS.md` 的标题，保留等效约定。

- `SKILL.md` 中期场景先找已有的计划/路线图：已有计划覆盖本期目标与验收条件时在原处补缺，原文件不在写盘白名单时先说明改动并请用户授权一次。

- 下游试跑反馈补进 `SKILL.md`：先判断阶段再选 `-stage`，探测项目已有配置，识别根目录复制的配置副本，`--staged` 先确认外层仓库根，并写明 DoD 未实际复验不得勾完成。

- 下游协作模板补充测试基线、纠正既有断言的确认条件，以及本地提交前核对分支、暂存文件和实际差异的步骤。

- 下游 `AGENTS.md` 模板补充按需分工的约定，说明执行者、测试者和审查者各自交回什么，由主 agent 整合并本地提交，用户决定项目方向并验收实际体验。

- README 和安装说明补充 skill 自用文件、下游 `AGENTS.md`、`docs/` 以及本地环境配置的提交边界，避免把维护者规则或本仓库的 `.gitignore` 带入下游项目。

- 下游工作指令区分局部冲突与整体阻塞；独立只读审查沿用已有授权，无授权先问。修复按原场景回归，用户从最短的完整流程开始试用；阶段记录区分自测、实际通过的场景和待验证项。

- 下游里程碑计划以一段可体验的使用流程为单位，记录调研依据、独立提交边界、通过条件和用户复验步骤。

- 立项交付前按本次确认记录分别核对项目名和目标目录。agent 补充的具体使用场景标为示例，影响范围的歧义列为开放问题。

- 生成或整理下游 `AGENTS.md` 后，按含义核对 Git 提交和推送约定；已有项目规则与模板不同时，不自动覆盖。

- 立项时区分已确认的方向、候选方案和待澄清的使用场景。非目标只记录明确排除的事项，允许暂时没有已确认的非目标。目标与架构模板不再暗示必须填写数值门槛或预先拆分组件。

- 下游项目立项时先记录最终使用效果和阶段路线，确定设计取舍后再创建架构文档。已有架构文档会检查章节和长度，项目仍可在指定阶段将其列为必填。README 模板按真实使用场景说明当前能力、首次操作和可观察结果。

- 下游 `AGENTS.md` 默认保留可共享的协作约定，说明分批本地提交、实际试用与待验证状态。项目模板用仓库相对路径描述运行要求，个人环境信息留在本地。下游 `docs/` 选择性提交已确认、可共享的资料。纯代码改动按影响范围自测。

## 0.3.0 — 2026-11-23

### 新增

- `--inventory`：只读盘点，为每份文档标出角色、行数、是否入库，以及 `keep` / `merge` / `archive` / `review` 处置建议和目标位置；不移动、不删除文件。
- `scopes`：同一类文档只能有一个家，`*_api.md`、`*_module.md` 出现在 `docs/api`、`docs/architecture.md` 之外时报 `duplicate scope`。
- `budgets`：`docs/` 下未归档的文档数超出预算时报 WARN；`adr/`、`history/`、`postmortems/` 不计入。
- `SKILL.md` 增加「三种调用场景」（开工 / 中期 / 收尾整理）与「一份文档只有一个家」归属表。
- `references/checklist.md` 增加 inventory 与归属、预算条目。
- CI 增加一步：运行 `scripts/test_check_docs.py`（stdlib unittest，不引入 pytest）。
- `--staged`：以 git 索引为准校验「这次提交会包含的文档」，已跟踪但被忽略的文件照常检查，未跟踪文件报 `skip`；与 `--published` 互斥。
- 凭据扫描：内置 GitHub Token、AWS 访问密钥、私钥头、带口令 URL、`password=` 赋值等规则；命中只报文件、行号与规则名，不回显原文；占位符放行，`--strict` 时升为 FAIL。
- 配置 `extends`：项目配置只写差异项即可继承基础规则，成环按配置错误退出。
- `references/checks-stock.json`：存量项目起点配置，只放宽既有 README 与架构文档的长度上限。
- `SKILL.md` 增加「存量整理」流程：递归盘点（不依赖 README 索引）→ 四类标注（保留/合并/仅本地/删除）→ 指明合并去处与引用更新 → 等确认 → 复验。仅在用户明确要求时执行。
- `references/checklist.md` 增加存量整理清单。
- `--inventory` 把落在归属目录里的文档（`docs/api/`、`docs/modules/`、根 `API.md`）直接判为 `keep`，不再因为文件名不匹配通配符而落到 `review`；`scopes.api` 的允许位置增加根 `API.md`，`merge` 目标仍是归属的第一个位置。

### 变更

- 文档以英文为主：`README.md`、`INSTALL.md` 改为英文，中文版移到 `README.zh-CN.md`、`INSTALL.zh-CN.md`。
- 本地模式改为同时扫描本地文档目录：被 `.gitignore` 忽略、但属于必填文件所在目录（通常是 `docs/`）的文档仍参与链接与占位符检查；其他被忽略路径继续跳过。
- 每次运行都打印 `config <配置文件>` 和一行 `scan ...`，说明用的是哪份配置、实际扫描份数与跳过份数。
- `-root` 可以指向仓库子目录，`--staged` 会把索引路径映射回该子目录。

### 修复

- 必填章节按 Markdown `#` 标题的层级和名称校验，不再把正文、代码块或注释中的示例当成章节。
- `--published` 不再检查被忽略的本地 ADR；发布边界识别 `docs/drafts/` 等带目录层级的忽略规则。
- 代码围栏内的示例链接不再误报断链；围栏内的占位符标记也不算未填。
- 发布边界告警只在「发布文件链接到被忽略路径」时触发，本地文档之间互链不再误报。
- `--staged` 不再把外层仓库的索引当成项目自己的：`-root` 是子目录时按前缀过滤索引路径。
- 凭据扫描的占位符判断改为看「命中的值」本身，`ghp_xxx…` 这类占位符不会因为替换后变成合法长度而误报。

## 0.2.0 — 2026-11-22

### 新增

- 发布边界检查：已发布的文件如果链接到被 `.gitignore` 忽略的路径，报 WARN（ADR-007）
- 容器工作区提示：根目录没有 `README` 但子目录自带 `.git` 时，提示改为对子项目跑 `-root`
- `--published`：只校验发布物，把 `.gitignore` 忽略的文件从必填清单里剔除（克隆里没有 `docs/`）
- CI：ubuntu（3.8 / 3.12）、windows、macos 四组合跑正反用例

### 变更

- 扫描跳过目标 `.gitignore` 忽略的路径（支持目录、通配符、根锚定；不支持 `!` 取反）
- **BREAKING**：`docs/` 整体改为本地，不随仓库发布；安装文档从 `docs/install.md` 移到根 `INSTALL.md`（ADR-007）

## 0.1.0 — 2026-11-22

### 新增

- `SKILL.md`：阶段门（立项 / 里程碑开始 / 里程碑结束 / 发版 / 复盘）、执行顺序、反模式
- `references/templates/`：9 份文档模板（README、goal、architecture、plan、phase、test-records、adr、postmortem、AGENTS）
- `references/checks.json`：唯一规则源（阶段 → 文件集、必填章节、长度上限）
- `scripts/check_docs.py`：校验器，退出码 `0` 通过 / `1` 有 FAIL / `2` 用法或配置错误
- `docs/install.md`：skill 型 agent、非 skill 型 agent、完全无 agent 三种接入方式

### 变更

- 校验器从 Windows PowerShell 换成 Python，跨平台且误用不再抛栈（ADR-005）
- 规则迁入 `checks.json` v2，新增 `-stage` 累计语义与长度 WARN（ADR-006）
- 仓库根即 skill 根，克隆到 `.agents/skills/` 或 `.dsh/skills/` 即可用（ADR-004）

### 修复

- 模板 README 与 architecture 提前链接尚未产生的文件，导致立项即断链
- 模板命名 `test-record.md` 与 `SKILL.md` 里的 `test-records.md` 不一致
