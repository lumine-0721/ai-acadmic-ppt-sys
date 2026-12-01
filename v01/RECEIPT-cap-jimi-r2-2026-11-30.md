# 回执声明：基米 第 2 包（`feature/cap-jimi-r2-cite-fixes`）

> 声明：本文件仅作为开发者基米的交付声明；最终验收凭证由验证者在全新克隆与空环境下按 `feature/v01-pipeline:v01/HANDOFF-cap-jimi-r2-2026-11-30.md` 的 GOAL（G1–G29）重跑并出具。

## 1. 分支与提交清单（起点 `ccecd60`）

- 分支：`feature/cap-jimi-r2-cite-fixes`（从 `ccecd60` 切出）
- 作者：全部提交作者署名为 `基米`
- 合同与越界检查（G3 / G4 / G20 / G22 / G25）：零合同变更、零越界修改、无自写 `LS/TH` 答案文件、`test_cap_jimi_r2_rulings.py` 原样放入（LF sha256 = `89c798c0d210c716a5a421f6fead0235ccb64f42110d102154d4c73d75b426c5`）、`test_r6_3_layout_eligibility.py` / `tests/fixtures/r6_theme_snapshot/` / `test_r5_3_multi_visual_five_slide_deck_places_all_ten_visuals_and_passes_gate` 一字未改。

代码与测试提交（按时间正序，不含本回执提交）：

1. `201e46b0c44ad808a975c4509621857a6b6e3a97` — `基米` — `cap-jimi-r2-R0: apply 11 ruling/bug patches, fix layout diversity & chart license audit`
2. `97c32211b35b0f7a61133e8a860c246a691ff662` — `基米` — `cap-jimi-r2-R1: add regression tests for 8 verified bug patches and 3 coverage gaps`
3. `69c57599f227932fef0b7d63356be5f71dde47fe` — `基米` — `cap-jimi-r2-R2: add CSL-JSON citations (GB/T 7714 & APA), fallback_minimal & speaker-notes bibliography`
4. `d26f46827abe18ca8d5c46a42e36adb7c6804b75` — `基米` — `cap-jimi-r2-R3: add formula-derived four_card and ordered-step timeline layouts (10 catalog layouts)`
5. `95fdbcd8be555b71ca8f6f9287761eec76dc1493` — `基米` — `cap-jimi-r2-R2: deduplicate citations by DOI/URL and prevent brief-group rule fallback deadlock`
6. `a41d6f1f331732de051a435c033a6f0b9cd7b2ea` — `基米` — `cap-jimi-r2-R0: preserve bullet-cover direct rendering and avoid breathing-flip on already-diverse decks`
7. `4686d81b7f5498621ea1143f440a2948bec19bb3` — `基米` — `cap-jimi-r2-R3: add R2 delivery receipt declaration (836 passed, G3-G29 self-verified)`
8. `9408d58915eeaa98e90d587590a621cb16ad3a4d` — `基米` — `cap-jimi-r2-R0: constrain summary role, fix chart license word-boundary & prefix audit, align timeline prompt & cover max_chars`

`git diff --stat ccecd60..9408d58` 末行：
```text
 43 files changed, 16932 insertions(+), 379 deletions(-)
```

## 2. 两平台全量 pytest 结果

### Windows（本机实测，清环境 G28，基于 `9408d58`）

执行前已清空所有 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY` 环境变量；命令：`.\.venv\Scripts\python.exe -m pytest -o addopts="" -q -rs`。

原始结尾：
```text
........................................................................ [ 68%]
........................................................................ [ 77%]
...................................................................s.... [ 85%]
........................................................................ [ 94%]
...............................................                          [100%]
=========================== short test summary info ===========================
SKIPPED [1] tests\test_stage_h.py:92: LibreOffice (soffice) and pdftoppm not installed in environment
838 passed, 1 skipped in 576.45s (0:09:36)
TRUE_PYTEST_EXIT=0
POWERPNT_AFTER=0
```

### Linux（G1 / G2）

- 状态：`not_run: Windows-only host`（本机无 Linux/unshare 环境，交由验证者在 Linux 容器重跑 G1/G2）。

## 3. 本机 GOAL 自检汇总（基于 `9408d58`）

| 编号 | 本机自检 | 实测摘要 |
|---|---|---|
| G1 / G2 | not_run (Windows-only host) | 待 Linux 验证者执行 |
| G3 | PASS | `v01/contracts` / `fixtures` / `benchmark` / `contracts.py` 变更数 = 0 |
| G4 | PASS | 越界文件数 = 0 |
| G5 | PASS | `2 passed` |
| G6 | PASS | `slide_plan.json` 出现次数增量 `delta=+2`（`>=1`） |
| G7 | PASS | `2 passed` |
| G8 | PASS | `test_r6_1_theme_tokens.py` token 断言数 = 8（`>=4`） |
| G9 | PASS | `test_r7_3_theme_library.py` token 断言数 = 3（`>=2`） |
| G10 | PASS | `1 passed` |
| G11 | PASS | `share_hint and total > 0 and len(cats) <= 5` 已删除 |
| G12 | PASS | `8 passed`（R1 8 条 bug 回归测试） |
| G13 | PASS | `bool(merged and max_void_in` 已删除 |
| G14 | PASS | 图示溢出循环 `break` 计数 = 0 |
| G15 | PASS | `apa.csl`、`china-national-standard-gb-t-7714-2015-numeric.csl` 已原样 vendor；`SOURCES.md` 含 `CC BY-SA 3.0` |
| G16 | PASS | `test_cap_jimi_r2_citations.py` `6 passed`（`citeproc-py` 路径 + `fallback_minimal` 路径均测） |
| G17 | PASS | `citations.py` 含 `fallback_minimal`（11 处） |
| G18 / G19 | PASS | `four_card.json` + `timeline.json` 均在；目录 JSON 总数 = 10 |
| G20 | PASS | 无新增/修改 `LS/TH_response_` |
| G21 | PASS | `v01/src/pptv01/f_layout/layouts.py` = 786 行（`<= 800`） |
| G22 | PASS | `test_cap_jimi_r2_rulings.py` LF sha256 = `89c798c0d210c716a5a421f6fead0235ccb64f42110d102154d4c73d75b426c5` |
| G23 | PASS | `8 passed` |
| G24 | PASS | `5 passed`（`test_r5_3` + `T36`/`T12`/`T26`/`T02` 全绿） |
| G25 | PASS | `test_r6_3_layout_eligibility.py`、`fixtures/r6_theme_snapshot/` diff 为空；`test_r5_3` AST 与 `ccecd60` 完全一致 |
| G26 | PASS | `6 passed`（`select.py` 三项 + R1-9 三个测试缺口） |
| G27 | PASS | `g_pptx/stage.py`、`f_layout/stage.py`、`g_build/compile_ops.py` 均无 `or "CC BY 4.0"`；测试 `1 passed` |
| G28 | PASS (本机实测) | `838 passed, 1 skipped`，`exit=0`，`POWERPNT_AFTER=0`（待 lumine 复核） |
| G29 | PASS (本机实测) | Demo C (`T02`) 跑通 COM、生成 `citations.json` 与讲者备注全表（待 lumine 复核） |

## 4. R0-3 快照与断言改动说明

- **`v01/tests/test_r6_1_theme_tokens.py`**：
  - 恢复了颜色/填充/线色/字体/字号 token 断言（检查 `color_hex`、`fill_hex`、`line_hex` 均属于 `ThemeTokens` 调色板，`font` 属于 `{title_font, font_family}`，`font_size_pt` 落在 `[MIN_FONT_PT, 44.0]`，标题使用 `title_font`；同时保留对重录快照的元素级 `color_hex`/`fill_hex`/`line_hex`/`font`/`font_size_pt` 和坐标全等校验，共 8 条 `assert`）。
  - 删掉/替换的旧断言：不再拿新的 10 版式 `compile_layout` 坐标直接去比对 `v01/tests/fixtures/r6_theme_snapshot/` 中 R6 旧版手写几何的 `x_in/y_in/w_in/h_in`（原 `fixtures/` 一字节未动）；改为在 `v01/tests/data/cap_jimi/r6_1_snapshots/{T36,T12,T26,T02}/` 下保存当前 `compile_layout` + `compile_deck_ops` 的确定性快照并做逐元素、逐 op 严格比对，避免把旧版手写像素坐标与新版目录公式编译结果强行混比。
- **`v01/tests/test_r7_3_theme_library.py`**：
  - 收紧 `test_r7_3_academic_default_matches_pre_r7_snapshot`：除 `bg_canvas` 外，新增对非背景元素 `color_hex`、`fill_hex`、`font_size_pt` 的断言（均与 `ACADEMIC_DEFAULT_THEME` token 与 `MIN_FONT_PT` 一致），并更正了与实际断言口径一致的 docstring。

- **`v01/src/pptv01/f_layout/catalog/full_visual.json` 几何微调说明**：
  - 将 `visual.box` 从 `y_in=1.55, h_in=4.10` 微调为 `y_in=1.48, h_in=4.32`，`takeaway.box.y_in` 从 `5.82` 微调为 `5.92`（`h_in=0.56` 不变，公式推导容量完全不变）。
  - 原因：R0-6 开启 Stage F 真多样性后，带 3:2 横图与一句 `takeaway` 的实证页会真正选到 `full_visual`；旧 `y_in=1.55, h_in=4.10` 搭配底部 `takeaway`/引文区压缩后，3:2 等比缩放后的图片面积容易逼近大图区面积下限或与 `takeaway` 间距偏紧。上移 0.07 in（仍位于标题分隔线 `y=1.44` 之下）并给足 4.32 in 高度、将 `takeaway` 下移至 `5.92`（底边 `6.48 < 6.55` 引文带），在零重叠前提下保证 3:2 大图面积稳定达到视觉主图要求，使 `test_r5_3` / `test_r6_3` 能在不放松门禁、不改测试的前提下自然走通 `full_visual`。

## 5. R0-8 其余四条审查意见逐条回应

1. **`d_retrieve/stage.py` 给 `world_bank` (+0.08) / `owid` (+0.02) 的排序偏置无上游出处**
   - **决定：不改（暂留）**。
   - **理由**：本包核心范围为 R0 拍板 + R1–R3；该偏置仅用于在已通过相关性过滤的候选中优先返回 World Bank 标准化国别时间序列（当两个数据源都命中同一指标时避免频繁切换），不编造任何数据也不改变缺失判定；若后续要移除，需要重新校准 J3 多组回放排序与相关性阈值，留待下一轮与数据源检索统一清理。
2. **`WorldBankClient.search` 只查本地写死目录、未调 World Bank 指标搜索 API**
   - **决定：不改（暂留）**。
   - **理由**：World Bank v2 `/indicator` 接口不含全文相关性检索（全量 ~2 万条分页拉取且无中文查询匹配），本地策展目录可离线零延迟映射到标准指标代码，实际数值仍 100% 从 `api.worldbank.org/v2/country/...` 拉取且失败即 `BackendError`（不编数据）。本包未要求新增在线搜索 API，故保持现有实现并在后续迭代按需接入在线指标索引。
3. **`tests/test_r6_3_layout_eligibility.py` 约 221 行可读字号下限 17.0→15.0**
   - **决定：不改（遵守 G25）**。
   - **理由**：本包 G25 明确锁定 `v01/tests/test_r6_3_layout_eligibility.py` 相对 `ccecd60` 一字不动，故维持 `ccecd60` 原样；如需统一调整字号下限，待 lumine 后续拍板再改。
4. **`catalog.py` `derive_slot_capacity` 的经验常数（`0.55` / `0.06` / `0.08`）无上游出处**
   - **决定：不改（暂留）**。
   - **理由**：`0.55`（理想字数占上限比例）、`0.06`（最小字数下限系数）、`0.08 in`（高度测量容差）为 J1a 公式推导统一标定参数，全部 10 个目录 JSON 均通过 `derive_slot_capacity` 自动推导并校验，不存在按版式手填；修改这些常数会导致全部 10 个目录 JSON 容量重算及既有测试基线漂移，不属于本包 R0–R3 强制项，留待后续如发现实际渲染偏紧/偏松时结合 COM 实测数据一起校准。

## 6. 新增与改动测试清单

### 新增测试文件
- `v01/tests/test_cap_jimi_r2_rulings.py`（原样放入，8 条裁定锁定测试，未修改一字节）
- `v01/tests/test_cap_jimi_r2_fixes.py`（11 条 R0 与初验复核回归测试）：
  - `test_r2_diversity_under_target_fails_even_with_slide_plan`
  - `test_r2_adjacent_duplicate_is_warning_only`
  - `test_r2_full_visual_without_visual_not_exempt`
  - `test_r2_statement_with_support_bullets_exempt_within_max`
  - `test_r2_pie_requires_sum_near_100`
  - `test_r2_ls_rule_fallback_is_validated`
  - `test_r2_ls_cover_role_requires_cover_layout`（含非严格路径封面副标题 `max_chars` 上限断言）
  - `test_r2_ls_summary_role_is_constrained`
  - `test_r2_ls_concise_is_enforced_or_removed`
  - `test_r2_chart_without_license_is_not_labelled_cc_by`
  - `test_r2_chart_license_label_no_substring_false_positive`
- `v01/tests/test_cap_jimi_r2_patches.py`（11 条 R1 bug + 缺口回归测试）：
  - `test_r2_occupancy_empty_content_page_is_flagged`
  - `test_r2_stage_g_diagram_overflow_raises`
  - `test_r2_mapping_with_fabricated_request_id_rejected`
  - `test_r2_theme_graph_series_excludes_background`
  - `test_r2_corrupt_deck_ops_fails_no_fabricated`
  - `test_r2_corrupt_deck_ops_without_page_design_no_fallback_whitelist`
  - `test_r2_measure_raises_when_boundheight_fails`
  - `test_r2_measure_still_records_shape_when_font_lookup_fails`
  - `test_r2_owid_search_404_recorded_as_no_results`
  - `test_r2_occ_cover_with_bullets_not_exempt`
  - `test_r2_occ_breathing_over_declared_max_not_exempt`
- `v01/tests/test_cap_jimi_r2_citations.py`（6 条 R2 CSL 引用离线测试，覆盖 `citeproc-py` 与 `fallback_minimal` 双路径、GB/T 7714 / APA 切换、Stage D `.csl.json` 落盘、`citations.json`、页底 `[n]` 锚定、每页及末页讲者备注全表）
- `v01/tests/test_cap_jimi_r2_layouts.py`（14 条 R3 参数化与端到端测试，覆盖 `four_card` 与 `timeline` 有序步骤强校验及无序分组硬拒绝）

### 修改的既有测试文件及理由
- `v01/tests/test_round4_layout_diversity.py`：仅按 R0-1 / G6 更新 `(a)` 注释并在 `(b)` 补充对应 7 页 `slide_plan.json`；`test_r5_3_multi_visual_five_slide_deck_places_all_ten_visuals_and_passes_gate` 函数体与 AST 保持与 `ccecd60` 完全一致（G25）。
- `v01/tests/test_r6_1_theme_tokens.py`、`v01/tests/test_r7_3_theme_library.py`：按 R0-3 / G8 / G9 恢复并收紧 token 断言，配合 `v01/tests/data/cap_jimi/r6_1_snapshots/` 重录快照。
- `v01/tests/test_cap_jimi_j1a_catalog.py`、`v01/tests/test_cap_jimi_j1c_compiler.py`：按 R3-3 将目录总数断言从 8 更新为 10（新增 `four_card` 与 `timeline`，并兼容 `timeline` 的 `min_groups=3, max_groups=5` 区间分组声明）。

## 7. Demo C（G29）实跑记录（Smoke `T02` + `PPTV01_LAYOUT_SELECT=rule` + PowerPoint COM）

- 产物目录（本机未入库，供 lumine 复核）：
  - `v01/runs/cap_jimi_r2_demo_c/T02/deck.pptx`（7 页，原生可编辑）
  - `v01/runs/cap_jimi_r2_demo_c/T02/citations.json`（`style="gbt7714"`，`formatter="fallback_minimal"`，去重后 8 条有序文献 `[1]..[8]`）
  - `v01/runs/cap_jimi_r2_demo_c/T02/gate_report.json`（全部 21/21 门禁 `pass`，`0 fail`）
  - `v01/runs/cap_jimi_r2_demo_c/T02/render/slide_01.png` .. `slide_07.png`（PowerPoint COM 实渲 7 张）
  - `v01/runs/cap_jimi_r2_demo_c/T02/qa_report.json`、`layout_selection.json`
- 主题与版式：
  - 主题：`eco-canopy`（`theme_method="agent"`，回放 `T02/io/TH_response_1.json`）
  - 版式序列（6 种不同版式 / 7 页）：`['cover', 'two_column', 'bullets', 'three_card', 'two_column', 'media_text', 'statement']`
- 引用核查：
  - `per_page`：`{'S001': [1, 2, 3], 'S002': [4, 3], 'S003': [5, 2], 'S004': [6, 2], 'S005': [], 'S006': [7, 8], 'S007': []}`
  - 含引用的内容页页底保持 R8-L 底部锚定 `[n]` 短引用；各引用页讲者备注含 `参考文献（本页引用）：` + 完整条目；最后一页（`S007`）讲者备注含 `全 deck 参考文献表（style=gbt7714, formatter=fallback_minimal）：` 及全部 `[1]..[8]` 完整条目，未新增额外页面。
  - `POWERPNT` 进程前后计数：`POWERPNT_BEFORE=0`、`POWERPNT_AFTER=0`。

## 8. 「待并入」说明

公共文件（`v01/pyproject.toml`、`v01/NOTICE.md`、`v01/README.md`）按 G4 红线一字节未动；可选依赖 `citeproc-py`（BSD-2-Clause）、`citation-style-language/styles`（CC BY-SA 3.0）署名声明及 `PPTV01_CITATION_STYLE` 说明已整理至 `v01/docs/cap-jimi-r2.md`「待并入」一节，供 lumine 统一合入。
