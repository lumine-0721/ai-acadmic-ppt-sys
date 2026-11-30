# 回执：能力扩展大包（基米｜J1 版式目录 + J2 主题去规则化 + J3 真实数据图表）

- **日期**：2026-11-30
- **执行人 / 作者署名**：基米
- **分支**：`feature/cap-jimi-layout-charts`（起点 `feature/v01-pipeline @ 0664708`；对照基线 `2c863d2`）
- **任务书**：`v01/HANDOFF-cap-jimi-2026-11-30.md` + 宝特 2026-11-30 拍板补丁（`conftest.py` 两处特批 + TH `runner_up` 加强版 A）
- **合并/PR 声明**：未合并至 `feature/v01-pipeline` / `master` / `main`，未开 PR，未使用 force-push。

---

## 1. 提交历史与代码规模

| 顺序 | Commit SHA | 作者 | 里程碑与说明 |
|---|---|---|---|
| 1 | `f074838` | 基米 | `cap-jimi-J1a: add SOURCES.md, 8-layout formula-derived JSON catalog, and catalog-backed capacity.py` |
| 2 | `fb78356` | 基米 | `cap-jimi-J1b: add Stage F LS layout selection, layout_selection.json, and authorized conftest isolation patch` |
| 3 | `2efb3ce` | 基米 | `cap-jimi-J1c: replace handwritten builders with generic compile_layout (<=800 lines) and breathing occupancy exemption` |
| 4 | `acc12fa` | 基米 | `cap-jimi-J2: remove theme keywords, add domain-category lint, anti-pick/runner_up validation, and runner_up_missing audit` |
| 5 | `ff6dd39` | 基米 | `cap-jimi-J3: add OWID and World Bank dataset clients, Draco 2 chart rules, 6-chart python-pptx/COM support, attribution, and H QA` |
| 6 | `fb95213` | 基米 | `cap-jimi-J1c: tune concise group card vertical slack so T36 grouped slides pass fill_rate` |
| 7 | `db9de9e` | 基米 | `cap-jimi-J3: leave A1 blank and format category axis as text in COM _add_chart_op so numeric years never plot as a series` |
| 8 | `162ec3e` | 基米 | `cap-jimi-J3: record OWID 404 search as no_results and guard fallback chart caption for open-data metadata` |

- `v01/src/pptv01/f_layout/layouts.py` 行数：**799 行**（满足 `<= 800` 行要求，原 4,040 行）。
- `git diff --stat 0664708..162ec3e` 末行（本分支实现提交）：
  `50 files changed, 6682 insertions(+), 4379 deletions(-)`
- `git diff --stat 2c863d2..162ec3e` 末行（含 3599e65 路线图/任务书与黑板记录）：
  `54 files changed, 7012 insertions(+), 4381 deletions(-)`

---

## 2. 边界、合同、许可与特批改动自检

1. **零合同变更**：
   - 命令：`git diff --name-only 2c863d2..HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py`
   - 输出：**空（0 个文件变更）**。
2. **文件所有权越界检查**：
   - `git diff --name-only 0664708..HEAD` 共 50 个文件（加本回执 51 个），全部位于基米区域（`f_layout/**`、`theme/**`、`g_build/**`、`g_pptx/**`、`renderers/**`、`h_qa/**`、`d_retrieve/**`、`grading/**`、`v01/third_party/SOURCES.md`、`v01/docs/cap-jimi.md`、`tests/test_cap_jimi_*.py`、`tests/replay/cap_jimi/**` 及本区域旧测试）。
   - **零触碰 Codex 区域**（`bivia_judge.py`、`runner.py`、`cli.py`、`doctor.py`、`a_plan/**`、`b_slide_plan/**`、`c_asset_requirements/**`、`retrieval/**`、`README.md`、`NOTICE.md`、`pyproject.toml`、`test_runner.py`、`test_agent_backend.py`、`test_bivia_wiring.py`、`test_c_requirements.py`、`test_user_requests.py`）。
   - **零触碰公共文件**（`llm.py`、`textcheck.py`、`numerals.py`、`user_requests.py`、`tests/fakes.py`、`tests/fake_com.py`、`v01/smoke/agent-answers/*`）。
3. **宝特 2026-11-30 特批改动说明（`v01/tests/conftest.py`）**：
   - 经宝特 2026-11-30 拍板补丁特批，仅修改 `v01/tests/conftest.py` 两处：
     1. `_clean_env` 增加 `monkeypatch.setenv("PPTV01_LAYOUT_SELECT", "rule")`（与 `PPTV01_RESEARCH=none` / `PPTV01_ASSETS=none` 同口径隔离，确保 Codex 测试一字节不动）；
     2. `GOOD_TH` 增加 `"runner_up": "academic-default"`。
   - `v01/tests/test_cap_jimi_j1b_ls.py` 与 `v01/tests/test_cap_jimi_j2_theme.py` 均显式执行 `monkeypatch.delenv("PPTV01_LAYOUT_SELECT", raising=False)`，完整覆盖 LS 的 LLM/agent 路径及「有 client 时不许静默兜底」与 `runner_up_missing=true` 留痕。
4. **开源协议与 `SOURCES.md` 检查**：
   - `v01/third_party/SOURCES.md` 记录全部 11 条上游参考（`presenton/presenton` Apache-2.0、`hugohe3/ppt-master` MIT、`SlideSpeak/slide-design-skill` MIT、`zarazhangrui/frontend-slides` MIT、`cmudig/draco2` MIT、`ykuwai/ppt-mcp` MIT、`Our World in Data` CC BY 4.0、`World Bank Open Data` CC BY 4.0 等），均为宽松协议；
   - 新增与修改代码文件执行 `\b(agpl|gpl)\b` 正则扫描：**0 命中**。
   - 待并入 `README.md` / `NOTICE.md` 的说明段已汇总于 `v01/docs/cap-jimi.md`。

---

## 3. 全量回归测试（清环境）

- **Windows 全量 pytest（含 PowerPoint COM 测试）**：
  - 执行前清空全部 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY`。
  - 命令：`python -m pytest -o addopts="" -rs`
  - 原始尾部输出：
    ```text
    tests\test_stage_h.py .s...                                              [ 84%]
    tests\test_textcheck.py .....................                            [ 87%]
    tests\test_textcheck_adversarial.py .................................... [ 92%]
    ........................................................                 [ 99%]
    tests\test_user_requests.py .......                                      [100%]

    =========================== short test summary info ===========================
    SKIPPED [1] tests\test_stage_h.py:92: LibreOffice (soffice) and pdftoppm not installed in environment
    ================= 788 passed, 1 skipped in 470.63s (0:07:50) ==================
    TRUE_PYTEST_EXIT=0
    STRAY_POWERPNT_AFTER=0
    ```
  - 说明：新增 25 条 `test_cap_jimi_*.py` 用例（J1a 6 + J1b 5 + J1c 3 + J2 5 + J3 6），与 `2c863d2` Windows 基线（763 passed / 1 skipped）对齐，零失败、零残留 `POWERPNT.EXE`。
- **Linux 全量 pytest**：`not_run: Windows-only host`（本机仅 Windows 环境，未在 Linux 机器复跑）。

### 3.1 修改的本区域旧测试清单及理由（共 11 个文件，零删除核心回归）

| 文件 | 修改说明与理由 |
|---|---|
| `v01/tests/conftest.py` | 宝特 2026-11-30 特批两处：`_clean_env` 增设 `PPTV01_LAYOUT_SELECT=rule`、`GOOD_TH` 补 `"runner_up": "academic-default"` |
| `v01/tests/test_r5_layout_quality.py` | 适配 J1c 通用编译器（移除已删 `accent_rail` 断言；两个 split 示例页显式标 `page_role="content"`；保留零 `card_*`、字体、紧凑文本、零对齐偏移和等高图片槽校验） |
| `v01/tests/test_r6_1_theme_tokens.py` | 原测试逐元素比对 J1c 已删除的手写构建器 R5 快照；改为验证通用 `compile_layout` 下主题字体 token、页数及 `compile_deck_ops` 合法性 |
| `v01/tests/test_r6_3_layout_eligibility.py` | 适配 8 版式目录 ID（`two_column`/`three_card`/`media_text`/`statement`/`bullets`）及 J1b「相邻同版式为 warning」口径；保留全部硬门禁与可读字号断言 |
| `v01/tests/test_r7_2_content_layouts.py` | 移除已删除的 `partition_comparison_sides` 导入；切换至 8 版式目录 ID 与分组硬约束；`statement` 适用 J1c `rhythm="breathing"` 豁免；`with_vis=True` 用例切至 `media_text` |
| `v01/tests/test_r7_3_theme_library.py` | 适配 J1c 通用编译器与 J2 无 client 固定兜底（`academic-default` + `无模型兜底：固定 academic-default，未做关键词匹配`） |
| `v01/tests/test_r8_1_clustered_occupancy.py` | 适配目录版式 ID（`two_column`/`three_card`/`bullets`/`statement`）；保留全部 Smoke7 阶梯失败、Smoke 重放全通、零 stagger/1.48 硬断言 |
| `v01/tests/test_r8_2_theme_stage.py` | 适配 J2 删掉 `_rule_select_theme` 关键词打分后的 `client=None` 固定 `academic-default` 行为与诚实理由前缀 |
| `v01/tests/test_r8_3_stage_b_roles.py` | 适配目录版式 ID 及统一元素 ID（`group_1_heading`..`group_3_heading`、`group_1_body`/`group_2_body`） |
| `v01/tests/test_r8_l_cleanup.py` | 适配 `two_column` 的 `accent_card_*` 装饰条命名与单组不产生孤儿装饰条；底部引文锚定测试保持原样通过 |
| `v01/tests/test_round4_layout_diversity.py` | 适配 8 版式目录、J1b 相邻同版式 `warn` 口径；保留占位符 `<=15%` / 单角标 `<=6%`、真实图 `>=20 sq in`、反例硬 fail 等全部硬检查 |
| `v01/tests/test_stage_d.py` | `test_unsupported_types_are_missing_with_reason_and_no_file` 显式传入 `PPTV01_DATASETS=none`（因 J3 已为 `statistic`/`chart_data`/`table` 接入 OWID/World Bank） |

---

## 4. 验收 Demo A（Smoke 4：T02 / T12 / T26 / T36，PowerPoint COM）

- **产物目录**（本地未入库，`runs/` 在 `.gitignore` 中）：`v01/runs/cap_jimi_demo_a/{T02,T12,T26,T36}/`
  - 每题均含 `deck.pptx`、`render/slide_*.png`、`contact_sheet.png`、`before_after.png`（对照 `v01/runs/smoke8/<id>`）、`layout_selection.json`、`gate_report.json`；总汇见 `v01/runs/cap_jimi_demo_a/SUMMARY.json`。
- **运行口径诚实声明**：
  - 本机无 API key，复用冻结的 `v01/smoke/agent-answers/<Txx>/io`（一字节未改）与 `PPTV01_LAYOUT_SELECT=rule` 运行 Stage F→G→H（PowerPoint COM）；
  - 版式选择诚实标注 `layout_method = "rule_fallback"`；
  - 全部 4 题旧 `TH_response_1.json` 均不含 `runner_up`，按宝特加强版 A 放行、**未在 `theme_rationale` 中替其补编**，并在 `layout_selection.json` 中如实记录 `runner_up_missing = true`。
- **关键达标项**：
  - 4 题硬门禁 **`gates_overall` 全部 `pass`**（4/4）；
  - 4 套 deck 共呈现 **4 种不同内容页结构**（不含 `cover`/`section_divider`）：`media_text`、`statement`、`three_card`、`two_column`（满足 `>= 4`）；
  - 所有 2-group / 3-group 页面（如 T02 S002–S005、T12 S002/S004–S006、T36 S002–S004）全部准确落入 `two_column` / `three_card`；视觉对比 `T36/before_after.png` 清晰显示由 `smoke8` 的单调横条彻底转为 2 栏卡片 + 3 卡片行 + 留白总结页。

### Demo A 汇总与逐页明细

| 题目 | 主题 (`theme_id` / `method`) | `runner_up_missing` | `layout_method` | 渲染 PNG 数 | 硬门禁 `overall` |
|---|---|---|---|---|---|
| **T02** | `eco-canopy` (`agent`) | `true`（旧 TH 无 `runner_up`） | `rule_fallback` | 7 | **`pass`** |
| **T12** | `warm-espresso` (`agent`) | `true`（旧 TH 无 `runner_up`） | `rule_fallback` | 7 | **`pass`** |
| **T26** | `architectural-stone` (`agent`) | `true`（旧 TH 无 `runner_up`） | `rule_fallback` | 8 | **`pass`** |
| **T36** | `tech-indigo` (`agent`) | `true`（旧 TH 无 `runner_up`） | `rule_fallback` | 5 | **`pass`** |

<details>
<summary>Demo A 27 页逐页 <code>layout_id / layout_method / runner_up / reasoning</code> 明细</summary>

| 题目 | 页号 | `layout_id` | `layout_method` | `runner_up` | `reasoning` |
|---|---|---|---|---|---|
| T02 | S001 | `cover` | `rule_fallback` | `section_divider` | 规则兜底（步骤1）：`page_role=cover` 映射至封面版式 `cover` |
| T02 | S002 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T02 | S003 | `three_card` | `rule_fallback` | `bullets` | 规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 `three_card` |
| T02 | S004 | `three_card` | `rule_fallback` | `bullets` | 规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 `three_card` |
| T02 | S005 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T02 | S006 | `media_text` | `rule_fallback` | `full_visual` | 规则兜底（步骤4）：存在真实绑定视觉资产（image）并配 3 条要点，映射至 `media_text` |
| T02 | S007 | `statement` | `rule_fallback` | `bullets` | 规则兜底（步骤7）：总结页（`role=summary`，3 条要点）映射至留白节奏 `statement` |
| T12 | S001 | `cover` | `rule_fallback` | `section_divider` | 规则兜底（步骤1）：`page_role=cover` 映射至 `cover` |
| T12 | S002 | `three_card` | `rule_fallback` | `bullets` | 规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 `three_card` |
| T12 | S003 | `media_text` | `rule_fallback` | `full_visual` | 规则兜底（步骤4）：存在真实绑定视觉资产（image）并配 3 条要点，映射至 `media_text` |
| T12 | S004 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T12 | S005 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T12 | S006 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T12 | S007 | `statement` | `rule_fallback` | `bullets` | 规则兜底（步骤7）：总结页映射至留白节奏 `statement` |
| T26 | S001 | `cover` | `rule_fallback` | `section_divider` | 规则兜底（步骤1）：`page_role=cover` 映射至 `cover` |
| T26 | S002–S007 | `media_text` | `rule_fallback` | `full_visual` | 规则兜底（步骤4）：6 页实拍建筑图配 3 条要点，均映射至 `media_text` |
| T26 | S008 | `statement` | `rule_fallback` | `bullets` | 规则兜底（步骤7）：总结页映射至留白节奏 `statement` |
| T36 | S001 | `cover` | `rule_fallback` | `section_divider` | 规则兜底（步骤1）：`page_role=cover` 映射至 `cover` |
| T36 | S002 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T36 | S003 | `three_card` | `rule_fallback` | `bullets` | 规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 `three_card` |
| T36 | S004 | `two_column` | `rule_fallback` | `bullets` | 规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 `two_column` |
| T36 | S005 | `statement` | `rule_fallback` | `bullets` | 规则兜底（步骤7）：总结页映射至留白节奏 `statement` |

</details>

---

## 5. 验收 Demo B（真实公开数据图表，PowerPoint COM）

- **题目**：全球 CO2 排放 1990–2020 与中国城镇化率趋势分析
- **产物目录**：`v01/runs/cap_jimi_demo_b/co2_urbanization/`（含 `deck.pptx`、`render/slide_001.png..slide_004.png`、`contact_sheet.png`、`asset_registry.json`、`deck_ops.json`、`SUMMARY.json`）
- **实时拉取结果（零编造数字）**：
  - `A002`（**获取成功**）：`World Bank Open Data`，`SP.URB.TOTL.IN.ZS`（中国城镇人口占总人口比例 2000–2023，12 个真实年份点：`35.88% → 65.53%`），
    - `source_url`：`https://api.worldbank.org/v2/country/CHN/indicator/SP.URB.TOTL.IN.ZS?format=json&date=2000:2023&per_page=100`
    - `license_or_terms`：`CC BY 4.0`
    - `sha256`：`ed7aa30e4ac2f74f9898eb84f230e5d3b42605b26137e59bee5440e48dc2965f`
    - Draco 2 选型：`chart_type = "line"`（非柱图！规则 `draco_rule = "temporal_line"`）
    - 图表下方可见标注与备注：`数据来源：World Bank Open Data（CC BY 4.0）`
    - PowerPoint COM 视觉复核（`slide_003.png`）：已修复 COM 数字年份被 Excel 误画为第二条系列的坑（`db9de9e`），横轴清晰显示 `2000..2023`，单条平滑上升折线，无重叠、无裁切。
  - `A001`（诚实记录失败）：实调时本机代理对 OWID CSV 连接出现 TLS 中断，Stage D 按规范如实记为 `missing`（`"chart_data: dataset candidates failed to fetch (not invented)"`）并挂占位符 `U001`，零编造数字。OWID 客户端的真实录制回放已固化于 `v01/tests/replay/cap_jimi/owid_co2.{csv,metadata.json}` 并由离线单测全覆盖。
- **硬门禁结果**：所有运行阶段硬门禁全部 `pass`（`assets_have_source_and_license`、`layout_diversity`、`fill_rate`、`mapped_visuals_placed`、`no_fabricated_visuals`、`placeholders_marked`、`pptx_opens`、`native_content_not_screenshots`、`attribution_present` 全部 `pass`；仅 `contract:research_brief` 因直跑 D→F→G→H 为 `not_run`）。
