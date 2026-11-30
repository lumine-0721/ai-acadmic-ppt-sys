# 任务书：能力扩展大包——版式即数据 + 图表与真实数据（致 基米）

下达：宝特（lumine 2026-11-29：「要迅速扩展能力而不是每天验收」；分工：大包给基米）｜日期：2026-11-30
仓库：https://github.com/lumine-0721/ai-acadmic-ppt-sys
起点：`feature/v01-pipeline` @ `2c863d2` 或更新。**你的分支：`feature/cap-jimi-layout-charts`**（从起点新开）。
路线图：`v01/ROADMAP-capability-expansion-2026-11-30.md`。同时在跑的另一包是 Codex 的 `feature/cap-codex-paper-export`，文件不相交。

## 给执行者的要求（这就是任务要求本身，不用反问）

本文件即完整要求：按 J1 → J2 → J3 顺序**实施**，中途不用逐项确认，**也不会有每日验收**。只有做完全部、在黑板写「待验收」后，验收人看一次再合并。

### 红线
- 不碰 `master` / `main`；不 force-push；不开 PR；不 rebase 已推送提交；不改仓库设置。只推 `feature/cap-jimi-layout-charts`。**不要自己合进 `feature/v01-pipeline`。**
- 冻结分支只读：`feature/v01-office-renderer`、`feature/miu-integration-aux`、`feature/v01-bivia-wiring`。
- **零合同变更**：`v01/src/pptv01/contracts.py`、`v01/contracts/`、`v01/fixtures/`、`v01/benchmark/` 一个字节都不许动。真觉得需要改合同，停下，在黑板你那行写「卡住：需改合同 …」，由 lumine 定。
- 不编数据：拿不到真实数据就记 `missing` + 原因，绝不生成"示意数据"。图表数据必须带来源 URL 和许可。
- 密钥只从 env 读，不进代码、日志、提交、回执。
- 每次推送前：清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY` 后跑全量 pytest，**真实退出码 0** 才推。
- 照抄优先：每条规则都要能指出出自哪个上游文件；不许自己发明阈值再靠测试打补丁。

### 文件所有权（只许改这些）
- **你的**：`src/pptv01/f_layout/**`、`theme/**`、`g_build/**`、`g_pptx/**`、`renderers/**`、`h_qa/**`、`d_retrieve/**`、`e_mapping/**`、`grading/**`；新建 `src/pptv01/f_layout/catalog/*.json`、`v01/third_party/SOURCES.md`、`v01/docs/cap-jimi.md`；测试 `tests/test_cap_jimi_*.py`、`tests/replay/cap_jimi/`、`tests/data/cap_jimi/`；你区域的旧测试（`test_r5_*`…`test_r8_*`、`test_round4_*`、`test_stage_d/e/f/g/h.py`、`test_r6_4_pixel_rules.py` 等）可以改，但每改一条都写进回执并说明理由。
- **Codex 的，你只能 import**：`bivia_judge.py`、`runner.py`、`cli.py`、`doctor.py`、`a_plan/**`、`b_slide_plan/**`、`c_asset_requirements/**`、`retrieval/**`、`paper/**`、`exporters/**`、`README.md`、`NOTICE.md`、`pyproject.toml`。
- **谁都不动**：`contracts.py`、`llm.py`、`textcheck.py`、`numerals.py`、`user_requests.py`、`tests/conftest.py`、`tests/fakes.py`、`tests/fake_com.py`。
- 要给 README / NOTICE 加的话写进 `v01/docs/cap-jimi.md` 的「待并入」节，合并时由验收人并入。新增 env 开关在你自己的模块里读，不改 `runner.py`。不新增必需依赖。

### 黑板
开工先拉 `feature/v01-pipeline` 看 `v01/BLACKBOARD.md`，把「基米｜能力扩展大包」那行从「待接手」改成「进行中」并推到 pipeline 分支（**只许改这一行**）。卡住改「卡住」写原因；做完改「待验收」。

## 必读
- `v01/docs/research/round9_port_survey.md`（主调研；§5 是第 9 轮草案，下面已按默认值裁剪）
- `v01/docs/research/r9_miu_review.md`、`v01/docs/research/miu_latest.md`
- 路线图 §5：第 9 轮 5 个未决项的默认值（**宝特建议默认，lumine 可否决**；没否决就照做）

## J1：版式即数据（= 第 9 轮 R9-1 / R9-2 / R9-3，砍半版）

**照抄**：presenton（Apache-2.0）的版式目录 + 带容量的槽位 schema + 逐页选版式 prompt 和 `to_string(with_schema=True)` 目录格式；PPTAgent（MIT）`roles/layout_selector.yaml` 的理由格式；ppt-master（MIT）的 `page_rhythm` 和 slot capacity 规则；pptx-from-layouts（MIT）`rules/visual-types.md` 的 8 步决策和 `rules/columns.md` 的按组数分版式；SlideSpeak（MIT）的「内容按自身高度成团」和「报错附替代版式」。具体文件路径见调研附录 B。

1. **R9-0（精简）**：不整段 vendor。写 `v01/third_party/SOURCES.md`：每条上游 URL、commit、协议、搬了哪段、改成什么。逐字抄的 prompt 段只抄必需部分，文件头保留版权和协议声明。`rg -i "agpl|gpl"` 在你新增内容里零命中。
2. **R9-1 目录**：`f_layout/catalog/<layout_id>.json`，**只做 8 个**：`cover`、`section_divider`、`statement`、`bullets`、`two_column`（group_count=2）、`three_card`（=3）、`media_text`、`full_visual`。
   - 字段：`id`、`name`、`description`、`use_when`、`avoid_when`、`rhythm`（`dense|normal|breathing`）、`group_count`（定值或 null）、`slots[]`（`slot_id`、`kind`∈title/line/prose/items/group/stat/image/chart/table/citation、`min_chars`、`ideal_chars`、`max_chars`、`min_items`、`max_items`、`box`、`anchor`∈top/upper_middle）。
   - **容量必须由公式从 `box` + 主题字号算出**（复用 `capacity.py` 的 `fit_text_to_box` / `estimate_text_height_in`），JSON 里手填的容量要被一个测试打回。`capacity.py` 的 `LayoutCapacitySpec` 改成从目录读，作为唯一来源。
   - 目录要有 schema 校验测试；分组版式的 `group_count` 等于 group 槽数。
3. **R9-2 选版式（LS）**：在 F 阶段内部调用（和现在 `select_theme` 一样，**不改 runner.py**）。
   - 请求/答案文件 `LS_request_<n>.json` / `LS_response_<n>.json`，trace 写 `llm_trace/LS.json`。
   - 请求：目录文本（presenton 格式）+ 每页 `page_role`、`headline`、`groups`、`key_points`、可用资产 + 8 步决策顺序 + 「先列 2–3 个候选再选」。
   - 答案每页一项，长度 = 页数：`{"page_id","layout_id","slot_map","reasoning","runner_up"}`。
   - 校验只做硬规则，**不许有阈值和比例**：layout_id 在目录里；有分组时 group_count = B 的组数；每槽字数/条数在 [min,max]；图片/图表槽确有资产；槽位文字只能来自本页 key_points / groups（防编造）。不过就返回可行动错误（哪个槽、预算、实际、建议的替代版式），重试一次。相邻同版式只给 warning。
   - 兜底：只有显式 `PPTV01_LAYOUT_SELECT=rule`，或没有任何 client 时，走 8 步确定性映射（页角色 + 组数 → 版式），标 `rule_fallback`。有 client 时不许静默兜底。
   - `layout_method` / `reasoning` / `runner_up` 合同里没有字段 → 写进新产物 `<run_dir>/layout_selection.json`（非合同文件）；`PageDesignEntry.layout_id` 填目录 id，`notes` 写一句理由摘要。
   - **LS / TH 的 agent 答案文件不许由你自己写**（防自评）。
4. **R9-3 删减**：
   - 删 `_score_layouts_for_page`、`_column_cluster_underflows`、`MIN_HORIZONTAL_CLUSTER_FILL_RATIO`、`select_deck_layouts` 里按多样性强行换版式的几遍、每个版式手写的 builder、hero-statement「拿第 1 条要点当大字结论」。
   - 换成一个通用 `compile_layout(spec, slot_map, theme) -> PageDesignEntry`：按槽位框摆；同一行卡片/栏取最高那张的高度，整组按 `anchor` 放；不拉伸文本框，不缩到最小字号以下。
   - 保留：`capacity.py` 测量、主题骨架 token 装饰（R8-4）、引文底部锚定（R8-L）、占位托盘、证据和引用门槛、**occupancy 的阈值和全部检查不许改**。occupancy 只加一条豁免：`rhythm=="breathing"` 且内容不超过该版式 max，豁免原因写进报告。
   - 验收用 **AST** 不用 grep：测试解析 `f_layout/*.py`，断言没有「数值和 VOID_MAX / fill 比例比较后决定选哪个版式」的分支；被删函数名不再定义；`layouts.py` ≤ 800 行。

## J2：主题选择精简版（= R9-4 砍半）

**照抄**：slides_maker（MIT）`design-by-topic.md` 的 anti-pick（禁选）规则；**不做**五步比稿。
- `theme/library/selection-index.json` **删掉 `keywords` 字段**；`best_for` / `avoid_for` 改写成领域类别（如「临床医学和健康科普」「文化遗产和艺术史」「气候和生态」「数据和政策分析」），lint 测试：任何词不得是仓库里任何 fixture/benchmark 题目的子串。
- 删 `_rule_select_theme()` 的关键词打分。有 client：单步选，答案 `{"theme_id","rationale","runner_up"}`，校验 runner_up 在库里且 ≠ theme_id；命中 `avoid_for` 报错重试。没 client：固定 `academic-default`。
- ⚠️ `theme_method` 合同只允许 `agent|llm|keyword_fallback|explicit`。**不改合同**：兜底仍写 `keyword_fallback`，但 `theme_rationale` 必须以「无模型兜底：固定 academic-default，未做关键词匹配」开头，并加测试锁住。是否新增 `default_fallback` 由 lumine 定。

## J3：图表与真实数据

**照抄 / 复用**：
- 数据源①：Our World in Data grapher 公共接口（`https://ourworldindata.org/grapher/<slug>.csv` + `.metadata.json`；owid/etl 代码 MIT，数据 CC BY 4.0）。
- 数据源②：World Bank Indicators API v2（`https://api.worldbank.org/v2/...?format=json`，数据 CC BY 4.0；查询拼法参考 tgherzog/wbgapi，MIT）。用现有 httpx，**不加依赖**；所有网络测试走 `tests/replay/cap_jimi/` 回放（照 `tools/record_replays.py` 的做法录制），pytest 全程零网络。
- 图表类型：cmudig/draco2（MIT）的硬约束 + 偏好排序，搬成一张小规则表并在 `SOURCES.md` 写明对应 Draco 规则名：时间序列 → 折线；类别比较（类别名长或 >6 类）→ 条形，否则柱状；占比且总和≈100% 且 ≤6 类 → 饼/环；两个数值变量 → 散点；精确值多维 → 表格。
1. 新建 `d_retrieve/datasets.py`：`OwidClient`、`WorldBankClient`，失败一律抛 `BackendError`（不吞成假数据），每次调用记 `SourceCall`。
2. `d_retrieve/stage.py`：`chart_data` / `statistic` / `table` 需求先按需求文字搜指标（OWID 搜索 + World Bank 指标搜索），用现有相关性打分选一个并把候选写进 `candidates`；拿到后存 `assets/A###.json`（照 `g_build/compile_ops.py:_parse_chart_file` 已支持的 JSON 形状，带 `source`），`AssetRecord` 填 `source_url`、`source_name`、`license_or_terms="CC BY 4.0"`、`attribution`、`retrieved_at`、`sha256`。找不到才记 `missing`，原因写清楚。开关 `PPTV01_DATASETS=auto|none`（在 d_retrieve 里读，默认 auto；`PPTV01_ASSETS=none` 时也关）。
3. `g_build/compile_ops.py` 不再写死 `"chart_type": "column"`：按上面的规则表选，写进 op params，并把规则名写进 `notes`/`source_refs` 旁的说明。python-pptx 路径和 PowerPoint COM 路径（`renderers/powerpoint_com/`）都要支持 column / bar / line / pie / doughnut / scatter，COM 端用对应 `xlChartType` 常量；`fake_com.py` 不许改，需要就在你自己的测试文件里扩展。
4. 图表下方印「数据来源：<name>（CC BY 4.0）」，讲者备注里也写一句来源。
5. H 阶段：图表页的 QA 能识别新类型（不新增阈值）。

## 验收（里程碑一次，执行者自证）

**一句话：smoke 四题端到端重跑，分组页落到 `*-N` 版式、至少一张真实数据图表带出处且不是柱状图，Windows 与 Linux clean-env 全量 pytest exit 0。**

1. 全量 pytest：Windows 和（能的话）Linux，各自清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY`。基线 `2c863d2`：Windows 763 passed / 1 skipped，Linux 756 passed / 8 skipped。报真实退出码和完整计数；被删、被改的旧测试逐条列出理由。
2. Demo A（版式）：用仓库里 `v01/smoke/agent-answers/T02、T12、T26、T36` 的已有答案，agent 后端 `--resume` 从头跑；LS/TH 用 API 模型（若 Windows 上有 `PPTV01_LLM_*`），否则 `PPTV01_LAYOUT_SELECT=rule`（如实标 `rule_fallback`）。产出：每题 `deck.pptx`、`render/`、一张 `contact_sheet.png`、与 `smoke/review/smoke8` 的前后对比，每页 `layout_id / layout_method / reasoning / runner_up` 表。要求：有 2/3 组的页落到 `two_column` / `three_card`（或有写明理由的替代）；四题内容页合计至少 4 种结构。
3. Demo B（图表）：跑一题需要数据的题目（如「全球 CO₂ 排放 1990–2020 趋势」或「中国城镇化率变化」），deck 里至少一张 OWID 或 World Bank 真实数据的折线/条形/饼图，`asset_registry.json` 里有完整来源和许可。
4. 合同零交集：`git diff --name-only 2c863d2..HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py` 输出为空。
5. 越界自检：`git diff --name-only 2c863d2..HEAD` 里没有 Codex 区域和「谁都不动」区域的文件。
6. 诚实：没有任何 `LS_response_*` / `TH_response_*` 出自你手；兜底路径都有标记。

## 提交和回执
- 每个子项一次提交，前缀 `cap-jimi-J1a:`（R9-0/1）、`cap-jimi-J1b:`（R9-2）、`cap-jimi-J1c:`（R9-3）、`cap-jimi-J2:`、`cap-jimi-J3:`。作者署名写你自己（基米），别写成 Codex。
- 普通 `git push origin feature/cap-jimi-layout-charts`。
- 回执写进 `v01/RECEIPT-cap-jimi-<日期>.md`（在你的分支上）：每个提交完整 sha、`git diff --stat 2c863d2..HEAD` 末行、两平台全量 pytest 原始结尾几行 + 退出码、上面 1–6 条的命令和输出、demo 产物路径、新增/改动的测试名、`SOURCES.md` 摘要。
- 黑板你那行改「待验收」，写分支 head sha。**不要自己合并。**


## 补丁 2026-11-30（宝特裁定，回应基米 9a342b2 的两处卡点）

1. **特批改 `v01/tests/conftest.py`，只限两处**，其余 conftest 和 Codex 区域测试仍一字节不动：
   - `_clean_env` 加 `monkeypatch.setenv("PPTV01_LAYOUT_SELECT", "rule")`（和现有 `PPTV01_RESEARCH=none` / `PPTV01_ASSETS=none` 同一隔离方式）；
   - `GOOD_TH` 补合法 `runner_up`：`academic-default`，若它等于 `theme_id` 就换库里另一个。
   - 你自己的 `test_cap_jimi_*.py` 用 `monkeypatch.delenv("PPTV01_LAYOUT_SELECT")` 覆盖完整 LS（LLM / agent）路径，以及「有 client 不许静默兜底」。
   - 回执里贴 conftest 的 diff，证明只改了这两处。
2. **`runner_up` 口径（替换 J2 原文的「校验 runner_up」一条）**：
   - TH prompt 要求必填 `runner_up`；
   - 给了就严查：必须在库里且 ≠ `theme_id`，否则报可行动错误并重试；
   - 没给就放行，但在 `theme_rationale` 或运行产物里如实记 `runner_up_missing=true`，**绝不编造补值**；
   - 旧的 `v01/smoke/agent-answers/*/io/TH_response_*.json` 不动；Demo A 回执列出哪几题缺 `runner_up`。
3. 其余要求不变。拍板后你自己把黑板那行改回「进行中」。

## GOAL（验收检查，编号）

（2026-11-30 补，lumine 同意的验收方法；本包追溯适用。）

- **凭证由验证者写**：每条检查由验证者（宝特 / 小弟脚本 `xiaodi-accept.sh`）在全新克隆上重跑，结果写成 `receipts/<分支>/<检查号>.md`（命令、输出末尾、退出码、提交号、美东时间）。
- **执行者的 `RECEIPT-*.md` 只是声明**，验证者只拿它来对照核查，不当证据。
- 检查的取法：验证者从 `feature/v01-pipeline` 上的这份任务书读 GOAL，**不读执行者分支上的副本**；执行者分支若改了本节，直接判不通过。
- 格式（脚本机读，别改格式）：`[linux]` 由脚本在 Linux 上机械执行；`[windows]` / `[demo]` 只能在 lumine 的 Windows 机器上核，脚本记 `UNVERIFIED-needs-windows`，**绝不记 PASS**。命令里 `$BASE` = 与 pipeline 的 merge-base，`$HEAD` = 被验提交，`$PY` = 装好 v01 的 Python；命令在仓库根目录执行，环境里没有任何密钥和 `PPTV01_*`。
- 预期写法：`exit=0`（退出码 0）｜`empty`（输出为空且退出码 0）｜`contains:<文字>`｜`int<=N` / `int>=N` / `int==N`（输出里最后一个整数）。`@pytest` 指脚本的清环境全量 pytest 硬门槛。

- **G1** [linux] 清环境全量 pytest 通过
  - 命令：`@pytest`
  - 预期：`exit=0`
- **G2** [linux] 断网也能跑完全量 pytest（测试只用回放，零网络）
  - 命令：`cd v01 && unshare -rn $PY -m pytest -q -o addopts= -p no:cacheprovider`
  - 预期：`exit=0`
- **G3** [linux] 合同零交集
  - 命令：`git diff --name-only $BASE $HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py`
  - 预期：`empty`
- **G4** [linux] 不越界：没碰 Codex 区域和「谁都不动」区域（conftest 单列 G5）
  - 命令：`git diff --name-only $BASE $HEAD | grep -E '^v01/(src/pptv01/(bivia_judge|runner|cli|doctor|contracts|llm|textcheck|numerals|user_requests)\.py|src/pptv01/(a_plan|b_slide_plan|c_asset_requirements|retrieval|paper|exporters)/|README\.md|NOTICE\.md|pyproject\.toml|tests/(fakes|fake_com)\.py)' || true`
  - 预期：`empty`
- **G5** [linux] conftest 只有特批的两处改动（`PPTV01_LAYOUT_SELECT=rule` 和 `GOOD_TH.runner_up`）
  - 命令：`git diff -U0 $BASE $HEAD -- v01/tests/conftest.py | grep -E '^[+-][^+-]' | grep -vE 'monkeypatch\.setenv\("PPTV01_LAYOUT_SELECT", "rule"\)|"runner_up": "' | wc -l`
  - 预期：`int==0`
- **G6** [linux] 特批的两处确实都在
  - 命令：`git diff -U0 $BASE $HEAD -- v01/tests/conftest.py | grep -cE '^\+.*(PPTV01_LAYOUT_SELECT|"runner_up")'`
  - 预期：`int==2`
- **G7** [linux] `layouts.py` 不超过 800 行
  - 命令：`wc -l < v01/src/pptv01/f_layout/layouts.py`
  - 预期：`int<=800`
- **G8** [linux] 被删的打分函数和常量在源码里不再出现
  - 命令：`grep -rnE '_score_layouts_for_page|_column_cluster_underflows|MIN_HORIZONTAL_CLUSTER_FILL_RATIO' v01/src || true`
  - 预期：`empty`
- **G9** [linux] 有 AST 测试守着「不按阈值或比例选版式」
  - 命令：`grep -lE '^import ast|^from ast ' v01/tests/test_cap_jimi_j1c_compiler.py`
  - 预期：`contains:test_cap_jimi_j1c_compiler.py`
- **G10** [linux] 版式目录正好 8 个
  - 命令：`ls v01/src/pptv01/f_layout/catalog/*.json | wc -l`
  - 预期：`int==8`
- **G11** [linux] 执行者没有自己写 LS/TH 答案文件
  - 命令：`git diff --name-only --diff-filter=AM $BASE $HEAD | grep -E '(LS|TH)_response_' || true`
  - 预期：`empty`
- **G12** [linux] 主题索引里没有 `keywords` 字段了
  - 命令：`grep -c '"keywords"' v01/src/pptv01/theme/library/selection-index.json || true`
  - 预期：`int==0`
- **G13** [linux] 来源清单在，且不含 GPL 系
  - 命令：`test -f v01/third_party/SOURCES.md || echo MISSING; grep -iE 'agpl|[^a-z]gpl' v01/third_party/SOURCES.md || true`
  - 预期：`empty`
- **G14** [linux] 图表类型不再写死成柱状
  - 命令：`grep -n '"chart_type": "column"' v01/src/pptv01/g_build/compile_ops.py || true`
  - 预期：`empty`
- **G15** [linux] 两个数据源客户端都在
  - 命令：`grep -cE '^class (OwidClient|WorldBankClient)\b' v01/src/pptv01/d_retrieve/datasets.py`
  - 预期：`int==2`
- **G16** [windows] Windows 清环境全量 pytest exit 0（基线 763 passed / 1 skipped）
  - 命令：`(lumine 机器) .\.venv\Scripts\python.exe -m pytest -o addopts="" -q`
  - 预期：`exit=0`
- **G17** [demo] Demo A：smoke 四题重跑，分组页落到 `two_column` / `three_card`，四题合计至少 4 种结构，列出缺 `runner_up` 的题
  - 命令：`(lumine 机器) 见 J 验收第 2 条`
  - 预期：`contains:layout_selection.json`
- **G18** [demo] Demo B：至少一张 OWID 或 World Bank 真实数据图表，不是柱状，出处和许可完整
  - 命令：`(lumine 机器) 见 J 验收第 3 条`
  - 预期：`contains:CC BY 4.0`

### 范围之外
- 合并进 `feature/v01-pipeline`（由 lumine 或受托验收人做）；Codex 包的任何内容；`four_card` / `timeline` / `.potx` 母版；密封留出集。

### 停止规则
- G1–G15 全部 PASS、G16–G18 由 lumine 在 Windows 上确认 → 本包完成。
- 任一 `[linux]` 检查 FAIL → 退回执行者，只修失败的那条。
- 同一条检查连续两轮 FAIL，或做到第 6 轮还没完 → 停下，找 lumine。
