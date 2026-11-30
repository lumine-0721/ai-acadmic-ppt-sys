# 任务书：基米第 2 包——验收缺陷修复 + 6 个确认 bug + 规范引用（CSL）+ 两个新版式

下达：宝特（lumine 2026-11-30「反重力基米干完了 续活」）｜日期：2026-11-30
仓库：https://github.com/lumine-0721/ai-acadmic-ppt-sys
**起点：`feature/cap-jimi-layout-charts` @ `ccecd60`**（第 1 包还没合进 pipeline，所以从它开）。**你的分支：`feature/cap-jimi-r2-cite-fixes`**。
上一包验收：Linux 重跑 GOAL G1–G15 全部通过（781 passed / 8 skipped），G16–G18 等 lumine 在 Windows 上核。下面 R0 是验收中发现、必须修的问题，宝特已拍板口径。

## 给执行者的要求（这就是任务要求本身，不用反问）

按 R0 → R1 → R2 → R3 顺序**实施**，中途不用逐项确认，没有每日验收。做完在黑板写「待验收」。

### 红线（和第 1 包相同）
- 不碰 `master` / `main`；不 force-push；不开 PR；不 rebase 已推送提交；不改仓库设置。只推 `feature/cap-jimi-r2-cite-fixes`；**不要自己合并**，也不要往 `feature/cap-jimi-layout-charts` 推东西。
- **零合同变更**：`contracts.py`、`v01/contracts/`、`v01/fixtures/`、`v01/benchmark/` 一字节不动。需要改合同就停下，黑板写「卡住」。
- 不编数据、不编来源、不编引文。密钥只从 env 读。
- 每次推送前：清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY` 跑全量 pytest，真实退出码 0 才推。测试零网络。
- 照抄优先，每条新规则写清出自哪个上游文件（记进 `v01/third_party/SOURCES.md`）。

### 文件所有权（和第 1 包相同）
- **你的**：`f_layout/**`、`theme/**`、`g_build/**`、`g_pptx/**`、`renderers/**`、`h_qa/**`、`d_retrieve/**`、`e_mapping/**`、`grading/**`、`v01/third_party/**`、`v01/docs/cap-jimi*.md`；新测试 `tests/test_cap_jimi_r2_*.py`、`tests/replay/cap_jimi/`、`tests/data/cap_jimi/`；你区域的旧测试可改，逐条写理由。
- **Codex 的，只能 import**：`bivia_judge.py`、`runner.py`、`cli.py`、`doctor.py`、`a_plan/**`、`b_slide_plan/**`、`c_asset_requirements/**`、`retrieval/**`、`paper/**`、`exporters/**`、`README.md`、`NOTICE.md`、`pyproject.toml`。
- **谁都不动**：`contracts.py`、`llm.py`、`textcheck.py`、`numerals.py`、`user_requests.py`、`tests/conftest.py`（第 1 包的两处特批已用完，本包不许再改）、`tests/fakes.py`、`tests/fake_com.py`。
- 新依赖不能加进 `pyproject.toml`（那是 Codex 区域）：只许可选 import，没装时如实降级并记录；要加的依赖写进 `v01/docs/cap-jimi-r2.md` 的「待并入」节，合并时由验收人并入。

### 黑板
开工先拉 `feature/v01-pipeline` 看 `v01/BLACKBOARD.md`，把「基米｜第 2 包」那行改成「进行中」并推到 pipeline（只许改这一行）。卡住改「卡住」写原因；做完改「待验收」并写分支 head sha。

## R0：第 1 包验收缺陷（宝特已拍板，照做）

**现成补丁和锁定测试**（已在 ccecd60 上验过红 / 绿，放在 pipeline 分支 `v01/docs/handoff-assets/jimi-r2/`，用 `git show origin/feature/v01-pipeline:v01/docs/handoff-assets/jimi-r2/<文件> > /tmp/<文件>` 取，再 `git apply`）：

- `01…` `02…` `04…` `06…` `09…` `11…`（R1 六个 bug）、`13-diversity-undertarget-restores-fail.diff`（R0-1）、`14-full-visual-missing-visual-not-exempt.diff`（R0-2 ①）、`15-pie-only-when-sum-near-100.diff`（R0-4）、`16-chart-nonnumeric-values-do-not-crash.diff`（R1-7）、`18-theme-runner-up-anti-pick.diff`（R1-8）。按这个顺序在 ccecd60 上全部 `git apply` 干净。
- 不给你的：03 / 05 / 10 / 17（Codex 区域）、07 / 08 / 12（`textcheck` / `numerals`，谁都不动）。
- `test_cap_jimi_r2_rulings.py`：裁定锁定测试（8 个），**原样**放到 `v01/tests/test_cap_jimi_r2_rulings.py`，一个字节都不许改（GOAL 校验 sha256）。
- 补丁 13 的要点（防你手改走样）：`n >= 4` 时 `distinct < base_required` → 只有 `0 < max_realizable < base_required` **且** `distinct >= max_realizable`（已用满资格允许的全部版式）才给 warning（文案带 `realizable eligible`）；其余一律 fail，需要数 `min(base_required, max_realizable)`。相邻重复仍只警告。
- 全部打上后，Linux 全量正好 4 条旧测试红（见 R0-6），其他全绿——这 4 条是真问题，不是测试写错。


1. **版式多样性口径回到原任务书**（`grading/gates.py` 约 582–616 行，ccecd60）：
   - 现状：有 `slide_plan.json` 且版式种类 ≥2 但少于 `min(5, n)`（受可实现上限约束）时只给 warning。正式跑次总有 `slide_plan.json`，所以实际上从不 fail。
   - **拍板**：种类不足 `min(base_required, max_realizable)` **一律 fail**；只有「相邻两页同版式」保持 warning-only（第 1 包任务书原文）。删掉「有 sp 且 ≥2 种就 warn」那一支。
   - 测试：`tests/test_round4_layout_diversity.py` 的（b）用例补一份页数对齐的 `slide_plan.json`，在有 sp 时仍断言 fail；把（a）里过期的「Adjacent duplicate must fail」注释改对。新增测试 `test_r2_diversity_under_target_fails_even_with_slide_plan` 和 `test_r2_adjacent_duplicate_is_warning_only`（放 `tests/test_cap_jimi_r2_fixes.py`）。
2. **breathing 豁免收口**（`h_qa/occupancy.py` `infer_page_role`，约 73–88 行）：
   - **拍板 ①**：目录里有 `min_items>=1` 的视觉槽（image / chart / table）、但页面上没有对应真实视觉元素的页（典型：缺图的 `full_visual`）**不豁免**，按普通内容页走原检查。不新增阈值。
   - **拍板 ②**（选 B）：`statement` 带 support 要点时维持现在「只看 max」的口径（不超过该版式 max_chars / max_items 就豁免），**用测试锁住**，以免以后被当漏洞改掉。`cover` 带 bullet 不豁免保持不变。
   - 新增测试 `test_r2_full_visual_without_visual_not_exempt`、`test_r2_statement_with_support_bullets_exempt_within_max`；同时把文件头那句过期注释「never exempt bullet-bearing content by layout_id」改成和现行口径一致。
3. **恢复 `tests/test_r6_1_theme_tokens.py` 的断言强度**：
   - 第 1 包把 `test_r6_1_smoke5_theme_token_snapshot_identical_rendering` 从逐元素断言（`color_hex` / `fill_hex` / `line_hex` / `font` / `font_size_pt` / 坐标 / DeckOps 全等）弱化成只查 theme_id、layout_id 和标题字体。
   - **拍板**：拆成两段。① token 应用（不依赖旧几何）：每个有色元素的 `color_hex` / `fill_hex` / `line_hex` 必须属于该主题 `ThemeTokens` 的色板，`font` / `font_size_pt` 必须来自主题或容量公式——**必须恢复**。② 几何 / DeckOps 快照：用现在的 `compile_layout` 重录 fixture 后恢复全等比较（fixture 放 `tests/data/cap_jimi/`，**不许动 `v01/fixtures/`**）；确实恢复不了的，回执里逐条写明删了哪条断言、为什么。
   - `test_r7_3_theme_snapshot_parity` 同样收紧：至少锁文字色、强调色和标题字号。文档串改到和真实断言一致。
4. **饼/环图只在总和约等于 100% 时选**（`g_build/chart_rules.py` 约 140 行）：
   - 现状第三项 `share_hint and total > 0 and len(cats) <= 5`：标题里有「占比」时，即使数值是绝对量（如销量 120/95/88）也会画成饼图，违背 Draco 规则和原任务书「占比且总和≈100% 且 ≤6 类」。
   - **拍板**：删掉第三项。只有总和在 100±1（或比例总和在 1±0.01）且 ≤6 类时才选 pie / doughnut；标题提示只能用来在两者之间选，不能单独触发饼图。
   - 新增测试 `test_r2_pie_requires_sum_near_100`：「标题含占比、数值 120/95/88」→ 不是 pie / doughnut；「40/28/18/14」→ pie 或 doughnut；「33/33/33」（总和 99）→ pie 或 doughnut；「50/30/15」（总和 95）→ 不是 pie。
5. **第 1 包回执和 SOURCES 对不上**：回执里列了 `zarazhangrui/frontend-slides`（MIT），`SOURCES.md` 里没有。要么补进 `SOURCES.md`（带 commit、协议、搬了什么），要么在新回执里说明那条是误写。

6. **Stage F 真把版式选多样（不许放松门禁）**：打上补丁 13 后这 4 条红——
   - `tests/test_round4_layout_diversity.py::test_r5_3_multi_visual_five_slide_deck_places_all_ten_visuals_and_passes_gate`（Stage F 出了 `cover` + `media_text`×4，只有 2 种，资格上限 4）
   - `tests/test_r6_3_layout_eligibility.py::test_r6_3_smoke5_replay_passes_fill_rate_and_all_gates[T12]` / `[T26]` / `[T02]`（7–8 页只有 3 种，要 ≥4）
   - **拍板**：改 `f_layout/select.py`（必要时 `f_layout/stage.py`），让 Stage F 在资格允许时真选出不同版式；这 4 条测试的函数体和 `tests/fixtures/r6_theme_snapshot/` **一字不动**，门禁不许回退成 warning，也不许改 `max_realizable_distinct_layouts` 让上限变小来蒙混。
   - 同时修复审查 19 / 25 已交叉确认的 `select.py` 问题（ccecd60 行号）：
     - ① 规则兜底 `rule_select_layouts`（约 340–366）产出的 choices **从不过** `validate_ls_response`：`statement` 单要点时 items 槽为空列表（约 246）、prose 槽零要点回退成标题（约 251，可能超 `max_chars`）。改成兜底结果也走同一个校验器；不合格就换下一个合格版式，不许带病产出。
     - ② `concise` 在 LLM 路径是空操作：payload 传了（约 574），system prompt（约 45–63）没解释、validator 也不用。要么在 prompt 写清含义并在 validator 里按同一预算硬查，要么删掉这个字段——不许留一个模型看不懂的开关。
     - ③ `page_role` 和版式没有硬校验：`role=cover` 选 `bullets` 能过。validator 加 role→可选版式的硬查（至少 cover→`cover`、section→`section`；summary / quote_statement 只能落到 statement 一类或你在目录里声明的允许集）。
     - 顺手（不单列 GOAL）：prompt 第 3 步写「≤2 条」而代码是 `len(pts) <= 1`、第 7 步 statement 不查字数（约 295–297 / 326）——把 prompt 和代码改成同一口径；`zip(pages, real_visuals_per_page)`（约 392 / 550）加长度断言。
   - 多样性的做法自己定（例如：规则路径在多个合格版式之间按「和上一页不同、全 deck 尚未用过」优先排序；LLM 路径把 deck 级多样性要求写进 prompt，并在 validator 里对「资格允许却低于目标」报错重问一次）。
   - 新增测试（放 `tests/test_cap_jimi_r2_fixes.py`）：`test_r2_ls_rule_fallback_is_validated`、`test_r2_ls_cover_role_requires_cover_layout`、`test_r2_ls_concise_is_enforced_or_removed`。

7. **图表许可兜底是编造**（小弟 glm-5.3 审查发现，宝特已核 ccecd60）：`g_pptx/stage.py` 约 248 行 `chart_meta.get("license") or "CC BY 4.0"`、`f_layout/stage.py` 约 207 / 209 行 `… or "CC BY 4.0"`——没有许可元数据的图表会在幻灯片上印「CC BY 4.0」，违反「不编数据」红线。**拍板**：没有许可就印「许可：未知（未核实）」并在 `layout_selection.json` / 讲者备注里如实记 `license_missing=true`，不许写任何具体协议名。测试 `test_r2_chart_without_license_is_not_labelled_cc_by`（放 `tests/test_cap_jimi_r2_fixes.py`）。
8. **其余审查意见（不强制，回执里逐条回应「改了 / 不改及理由」）**：`d_retrieve/stage.py` 约 1066 / 1068 行给 world_bank +0.08、owid +0.02 的自造偏置，没有上游出处；`WorldBankClient.search` 只查本地写死目录、没调 World Bank 指标搜索 API；`tests/test_r6_3_layout_eligibility.py` 约 221 行可读字号下限 17.0→15.0（本包 G25 要求该文件回到 ccecd60 原样，如需改字号下限先找 lumine）；`catalog.py` `derive_slot_capacity` 的常数（0.55 / 0.06 / 0.08）没有上游出处。

## R1：8 个已复核的 bug + 3 个测试缺口（都在你的区域，已在 ccecd60 上验证过红/绿）

每条都要先写测试看它红，再修到绿；测试统一放 `tests/test_cap_jimi_r2_patches.py`，函数名照下面写。

1. **空内容页的 occupancy 被判合格**（`h_qa/occupancy.py`，`void_fail = bool(merged and max_void_in >= VOID_MAX_IN)`，ccecd60 约 559 行）：内容带完全空时 `merged == []`，`bool(merged and …)` 把最严重的欠填判成通过。改成 `void_fail = max_void_in >= VOID_MAX_IN`（`_max_void` 在空时已返回整段内容带高度）。测试 `test_r2_occupancy_empty_content_page_is_flagged`：只有标题、内容带全空的 content 页 → `exempt is False`、`max_void_in >= VOID_MAX_IN`、`passed is False`。
2. **G 阶段图示节点放不下时静默丢节点**（`g_pptx/stage.py` 旧图示路径，节点循环里 `if nx + box_w > el.x_in + el.w_in: break`）：改成抛 `DeckGenerationError`，信息写明节点数和槽位尺寸、「do not silently drop nodes」。测试 `test_r2_stage_g_diagram_overflow_raises`。
3. **E 阶段映射接受捏造的 `request_id`**（`e_mapping/validate.py` `validate_mapping`）：`mappings` 和 `unused_assets` 里的 `request_id` 必须存在于 `user_input_requests` 或可用资产池；`asset_id` 有效但 `request_id` 属于别的资产也要拒。新增 `_request_id_errors()` 在 `_ref_key` 之前调用。测试 `test_r2_mapping_with_fabricated_request_id_rejected`：映射里写 `U999`（不存在）→ 问题列表含 `request_id` 和 `U999`，并抛 `MappingRuleError`。
4. **主题图表配色把背景色塞进系列**（`theme/tokens.py`，调用 `_complete_graph_colors(seeds, data.get("background"), count=10)`，约 294 行）：补色种子改用 `data["primary"]`。测试 `test_r2_theme_graph_series_excludes_background`：全部主题的 `graph_colors` 都不含 `background`、都含 `primary`、每色对背景对比度 > 1.2。
5. **门禁在 `deck_ops.json` 损坏时静默改用 page_design 或白名单**（`grading/gates.py` `_load_declared_structural_names` 两处 `except Exception: pass`）：改为抛专门的 `DeclaredStructuralLoadError`，`no_fabricated_visuals` 门禁据此判 fail，detail 含 `deck_ops.json invalid/unreadable`。测试 `test_r2_corrupt_deck_ops_fails_no_fabricated` 和 `test_r2_corrupt_deck_ops_without_page_design_no_fallback_whitelist`。和 R0-1 改的是同一文件，注意别互相覆盖。
6. **COM 测量吞掉 BoundHeight 失败**（`renderers/powerpoint_com/measure.py` `measure_presentation`，形状循环里 `except Exception: continue`）：BoundHeight / BoundWidth / HasTextFrame 读取失败改为抛 `RenderExecutionError("failed to measure shape …")`；字体 / AutoSize 读取失败仍软失败并留下测量记录（`font_name == ""`）。测试 `test_r2_measure_raises_when_boundheight_fails` 和 `test_r2_measure_still_records_shape_when_font_lookup_fails`（用你自己测试文件里的假 COM 对象，不改 `fake_com.py`）。
7. **图表选型遇到非数字就崩**（`g_build/chart_rules.py` 规则 5，约 134 行 `vals = [float(v) for v in …]`）：`"12%"` / `None` / `""` 直接 `ValueError`。改成逐个 `float()`，失败的跳过（补丁 16）；再与 R0-4 的「合计≈100%」一起判断。测试在裁定锁定文件里：`test_non_numeric_series_values_do_not_crash_chart_selection`。
8. **`runner_up` 没过禁选检查**（`theme/select.py` 约 120 行）：医疗 deck 能拿 `warm-espresso`（它的 `avoid_for` 写了临床）当 runner_up。对 `runner_up` 也调用 `_check_anti_pick`，命中就 `ValueError("anti-pick violation: runner_up …")` 走重试；两次都命中 → `LLMOutputError`（补丁 18）。测试：`test_j2_runner_up_anti_pick_is_rejected_and_retried`、`test_j2_runner_up_anti_pick_across_both_attempts_raises`（在锁定文件里）。
9. **三个测试缺口**（审查 14；H3 / H4 和裁定冲突，**不要**照它写）。放 `tests/test_cap_jimi_r2_patches.py`：
   - `test_r2_owid_search_404_recorded_as_no_results`：OWID 搜索 404 时 `d_retrieve/stage.py` 约 1034 行记 `SourceCall(status="no_results")`，这条路径没有测试。MockTransport 对 `ourworldindata.org/api/search` 返回 404 → 调用记录 `status == "no_results"`、需求记 missing、**不产出任何数据集**。
   - `test_r2_occ_cover_with_bullets_not_exempt`：`layout_id="cover"` 带非空 bullet → `infer_page_role` 返回 `("content", False, "")`。
   - `test_r2_occ_breathing_over_declared_max_not_exempt`：`statement` 字数超过该版式 `max_total_content_chars()` → 不豁免。

不在本包：`textcheck.py` / `numerals.py` 的 3 个已知问题（谁都不动，等 lumine 破例）；`bivia_judge.py` 直调 deep 记账（Codex 区域）。

## R2：规范引用（CSL）——学术 PPT 的核心缺口

**调研结论（照抄 → 复用 → 融合 → 超越）：**

| 上游 | 协议（2026-11-30 核过 LICENSE） | 用法 |
|---|---|---|
| brechtm/citeproc-py | BSD-2-Clause | **复用**：CSL 处理器，CSL-JSON + .csl 样式 → 正文标记和参考文献条目。可选 import，没装时降级（见下）。 |
| citation-style-language/styles | CC BY-SA 3.0（样式文件） | **照抄**：只 vendor 两份样式 `apa.csl`、`china-national-standard-gb-t-7714-2015-numeric.csl` 到 `v01/third_party/csl/`，文件原样不改，`SOURCES.md` 写来源、commit、协议和署名（CC BY-SA 要求署名、相同方式共享，只约束这两个文件本身）。**宝特建议默认，lumine 可否决。** |
| Crossref / OpenAlex 元数据 | CC0 | **复用**：D 阶段已有的 reference 资产（DOI、标题、作者、年份、期刊）直接转成 CSL-JSON；不另联网补字段，缺字段就留空，不编。 |
| pybtex | MIT | 只作对照参考（BibTeX 样式名单），不引入。 |
| citeproc-js | CPAL / AGPL 双许可 | **排除**，不抄。 |

**超越点**：引文编号和条目只来自本次运行真的拿到的来源（研究笔记 + D 阶段资产），沿用我们的证据和引用门槛，任何页面的 `[n]` 都能追到 `source_refs` 或 `asset_id`。

**要做的：**
1. `d_retrieve/`：reference 资产落盘时额外写 `assets/A###.csl.json`（CSL-JSON，只用已拿到的字段；`AssetRecord` 不改）。研究笔记（网页、百科）在 F 阶段按 CSL `webpage` 类型临时构造（URL、标题、站名、访问日期），不落合同。
2. `f_layout/`：新增 `citations.py`：按 deck 首次出现顺序编号；页底引文改为 `[n]` + 短形式（默认 GB/T 7714 数字制；`PPTV01_CITATION_STYLE=gbt7714|apa` 可切换，在你的模块里读）。现有「引文底部锚定」（R8-L）和证据 / 引用门槛不放松。
3. `g_build/compile_ops.py`：每页讲者备注末尾追加该页引用的完整参考文献条目；**最后一页（summary 或最后一页 content）的讲者备注追加全 deck 参考文献表**。不新增页面（加页要动 B，不在本包）。
4. 降级：citeproc-py 没装时，`[n]` 编号照样有，条目用「作者. 标题. 来源, 年. DOI/URL」的最小格式，并在新产物 `<run_dir>/citations.json`（非合同）里记 `formatter: "fallback_minimal"`，不冒充 CSL；装了就记 `formatter: "citeproc-py"` 和样式名。
5. 测试零网络：用 `tests/data/cap_jimi/` 里的 CSL-JSON 样本；装了 citeproc-py 和没装两条路径都测（没装用 monkeypatch 让 import 失败）。测试放 `tests/test_cap_jimi_r2_citations.py`。

## R3：两个新版式（第 9 轮砍掉的那一半里最常用的两个）

照第 1 包 J1 的同一套做法（容量由公式算、不许手填、LS 硬校验、规则兜底 8 步表补上对应步骤）：
1. `four_card`（group_count=4）：照 pptx-from-layouts（MIT）`rules/columns.md` 的 `column_4` 和 presenton（Apache-2.0）四卡模板的槽位容量。
2. `timeline`（有序 3–5 步）：照 ppt-master（MIT）`presentation_core` 名单里的 `process_timeline` 和 pptx-from-layouts `visual-types.md` 的「有序步骤」判定。`PointGroup` 没有「有序」字段，**不许改合同**：只有当 B 的 groups 标题明显是步骤序列（如「第一步 / 阶段一 / 1.」开头，规则写清楚并测试）时才可选 timeline；LS 由模型选时也要过同一条硬校验。
3. 目录总数从 8 变 10；第 1 包里「目录正好 8 个」的测试改成 10，理由写进回执。
4. `SOURCES.md` 补条目。

## 验收（里程碑一次；凭证由验证者写，你的 RECEIPT 只是声明）

**一句话：R0 四条拍板和 R1 六个 bug 都有测试锁住，引用编号和参考文献进了讲者备注，目录 10 个版式，Linux / Windows clean-env 全量 pytest exit 0。**

回执写进 `v01/RECEIPT-cap-jimi-r2-<日期>.md`（只是声明）：每个提交完整 sha、`git diff --stat ccecd60..HEAD` 末行、两平台全量 pytest 原始结尾 + 退出码、R0-3 删掉的每条断言及理由、新增 / 改动的测试名、Demo C 的产物路径。提交前缀 `cap-jimi-r2-R0:` … `cap-jimi-r2-R3:`，作者写基米。

## GOAL（验收检查，编号）

- 凭证由验证者（宝特 / 小弟脚本）在全新克隆、空环境下重跑后写进 `receipts/<分支>/<检查号>.md`；你的 `RECEIPT-*.md` 只当声明。
- 验证者读 `feature/v01-pipeline` 上这份任务书的 GOAL；你的分支改了本节直接不通过。
- `[linux]` 机械执行；`[windows]` / `[demo]` 记 `UNVERIFIED-needs-windows`，绝不记 PASS。`$BASE` = `ccecd60`（验证者用 `--base ccecd60`），`$HEAD` = 被验提交，`$PY` = 装好 v01 的 Python；命令在仓库根目录跑。
- 预期写法：`exit=0`｜`empty`｜`contains:<文字>`｜`int<=N` / `int>=N` / `int==N`。`@pytest` = 清环境全量 pytest 硬门槛。

- **G1** [linux] 清环境全量 pytest 通过
  - 命令：`@pytest`
  - 预期：`exit=0`
- **G2** [linux] 断网全量 pytest 通过（零网络）
  - 命令：`cd v01 && unshare -rn $PY -m pytest -q -o addopts= -p no:cacheprovider`
  - 预期：`exit=0`
- **G3** [linux] 合同零交集
  - 命令：`git diff --name-only $BASE $HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py`
  - 预期：`empty`
- **G4** [linux] 不越界（Codex 区域、谁都不动区域，含 conftest）
  - 命令：`git diff --name-only $BASE $HEAD | grep -E '^v01/(src/pptv01/(bivia_judge|runner|cli|doctor|contracts|llm|textcheck|numerals|user_requests)\.py|src/pptv01/(a_plan|b_slide_plan|c_asset_requirements|retrieval|paper|exporters)/|README\.md|NOTICE\.md|pyproject\.toml|tests/(conftest|fakes|fake_com)\.py)' || true`
  - 预期：`empty`
- **G5** [linux] R0-1 多样性：种类不足在有 slide_plan 时也 fail；相邻重复只警告
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_fixes.py -k "test_r2_diversity_under_target_fails_even_with_slide_plan or test_r2_adjacent_duplicate_is_warning_only"`
  - 预期：`contains:2 passed`
- **G6** [linux] R0-1：旧测试（b）带上了 slide_plan
  - 命令：`b=$(git show $BASE:v01/tests/test_round4_layout_diversity.py | grep -c 'slide_plan.json'); h=$(grep -c 'slide_plan.json' v01/tests/test_round4_layout_diversity.py); echo $((h-b))`
  - 预期：`int>=1`
- **G7** [linux] R0-2 breathing 豁免：缺图 full_visual 不豁免、statement 带 support 在 max 内豁免
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_fixes.py -k "test_r2_full_visual_without_visual_not_exempt or test_r2_statement_with_support_bullets_exempt_within_max"`
  - 预期：`contains:2 passed`
- **G8** [linux] R0-3 r6_1 恢复 token 断言（颜色 / 填充 / 线色 / 字号）
  - 命令：`grep -cE 'assert .*(color_hex|fill_hex|line_hex|font_size_pt)' v01/tests/test_r6_1_theme_tokens.py`
  - 预期：`int>=4`
- **G9** [linux] R0-3 r7_3 快照收紧（不只查背景）
  - 命令：`grep -cE 'assert .*(color_hex|font_size_pt)' v01/tests/test_r7_3_theme_library.py`
  - 预期：`int>=2`
- **G10** [linux] R0-4 饼图只在总和≈100% 时选
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_fixes.py -k test_r2_pie_requires_sum_near_100`
  - 预期：`contains:1 passed`
- **G11** [linux] R0-4：「有占比提示就画饼」那一项删掉了
  - 命令：`grep -nE 'share_hint and total > 0 and len\(cats\) <= 5' v01/src/pptv01/g_build/chart_rules.py || true`
  - 预期：`empty`
- **G12** [linux] R1 六个 bug 的测试全在且全绿（8 个测试函数）
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_patches.py -k "test_r2_occupancy_empty_content_page_is_flagged or test_r2_stage_g_diagram_overflow_raises or test_r2_mapping_with_fabricated_request_id_rejected or test_r2_theme_graph_series_excludes_background or test_r2_corrupt_deck_ops_fails_no_fabricated or test_r2_corrupt_deck_ops_without_page_design_no_fallback_whitelist or test_r2_measure_raises_when_boundheight_fails or test_r2_measure_still_records_shape_when_font_lookup_fails"`
  - 预期：`contains:8 passed`
- **G13** [linux] R1-1 源码里不再有 `bool(merged and …)` 的空页放过
  - 命令：`grep -n 'bool(merged and max_void_in' v01/src/pptv01/h_qa/occupancy.py || true`
  - 预期：`empty`
- **G14** [linux] R1-2 图示循环里不再静默 break
  - 命令：`grep -nA1 'if nx + box_w > el.x_in + el.w_in' v01/src/pptv01/g_pptx/stage.py | grep -c 'break' || true`
  - 预期：`int==0`
- **G15** [linux] R2 两份 CSL 样式已 vendor，来源清单写了 CC BY-SA
  - 命令：`ls v01/third_party/csl/apa.csl v01/third_party/csl/china-national-standard-gb-t-7714-2015-numeric.csl && grep -c 'CC BY-SA 3.0' v01/third_party/SOURCES.md`
  - 预期：`int>=1`
- **G16** [linux] R2 引用测试在且全绿（有 / 没有 citeproc-py 两条路径）
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_citations.py`
  - 预期：`exit=0`
- **G17** [linux] R2 降级路径如实标 `fallback_minimal`
  - 命令：`grep -c 'fallback_minimal' v01/src/pptv01/f_layout/citations.py`
  - 预期：`int>=1`
- **G18** [linux] R3 两个新版式文件都在
  - 命令：`ls v01/src/pptv01/f_layout/catalog/four_card.json v01/src/pptv01/f_layout/catalog/timeline.json | wc -l`
  - 预期：`int==2`
- **G19** [linux] R3：目录正好 10 个
  - 命令：`ls v01/src/pptv01/f_layout/catalog/*.json | wc -l`
  - 预期：`int==10`
- **G20** [linux] 没有自写 LS/TH 答案文件
  - 命令：`git diff --name-only --diff-filter=AM $BASE $HEAD | grep -E '(LS|TH)_response_' || true`
  - 预期：`empty`
- **G21** [linux] `layouts.py` 仍不超过 800 行
  - 命令：`wc -l < v01/src/pptv01/f_layout/layouts.py`
  - 预期：`int<=800`
- **G22** [linux] 裁定锁定测试原样放入（sha256 一致，换行统一为 LF 后计算）
  - 命令：`tr -d '\r' < v01/tests/test_cap_jimi_r2_rulings.py | sha256sum`
  - 预期：`contains:89c798c0d210c716a5a421f6fead0235ccb64f42110d102154d4c73d75b426c5`
- **G23** [linux] 裁定锁定测试全绿（多样性 fail / 资格上限 warning / full_visual 不豁免 / statement 在 max 内豁免 / 饼图 / 非数字 / runner_up 禁选×2）
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_rulings.py`
  - 预期：`contains:8 passed`
- **G24** [linux] R0-6：补丁 13 打上后红的 4 条旧测试转绿（连同 T36 共 5 条）
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider "tests/test_round4_layout_diversity.py::test_r5_3_multi_visual_five_slide_deck_places_all_ten_visuals_and_passes_gate" "tests/test_r6_3_layout_eligibility.py::test_r6_3_smoke5_replay_passes_fill_rate_and_all_gates"`
  - 预期：`contains:5 passed`
- **G25** [linux] R0-6：上面 4 条测试和它们的输入一字没动（没靠改测试变绿）
  - 命令：`git diff --name-only $BASE $HEAD -- v01/tests/test_r6_3_layout_eligibility.py v01/tests/fixtures/r6_theme_snapshot; $PY -c "import ast,os,subprocess as s;f=lambda r:[ast.dump(n) for n in ast.parse(s.check_output(['git','show',r+':v01/tests/test_round4_layout_diversity.py'])).body if getattr(n,'name','')=='test_r5_3_multi_visual_five_slide_deck_places_all_ten_visuals_and_passes_gate'];a=f(os.environ['BASE']);print('' if a and a==f(os.environ['HEAD']) else 'R5_3_CHANGED')"`
  - 预期：`empty`
- **G26** [linux] R0-6 `select.py` 三项（兜底过校验、cover 角色硬查、concise）+ R1-9 三个测试缺口
  - 命令：`cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_fixes.py tests/test_cap_jimi_r2_patches.py -k "test_r2_ls_rule_fallback_is_validated or test_r2_ls_cover_role_requires_cover_layout or test_r2_ls_concise_is_enforced_or_removed or test_r2_owid_search_404_recorded_as_no_results or test_r2_occ_cover_with_bullets_not_exempt or test_r2_occ_breathing_over_declared_max_not_exempt"`
  - 预期：`contains:6 passed`
- **G27** [linux] R0-7：图表不再兜底印「CC BY 4.0」，且有测试锁住
  - 命令：`grep -nE 'or "CC BY 4\.0"' v01/src/pptv01/g_pptx/stage.py v01/src/pptv01/f_layout/stage.py; cd v01 && $PY -m pytest -q -o addopts= -p no:cacheprovider tests/test_cap_jimi_r2_fixes.py -k test_r2_chart_without_license_is_not_labelled_cc_by | grep -q '1 passed' || echo TEST_MISSING_OR_RED`
  - 预期：`empty`
- **G28** [windows] Windows 清环境全量 pytest exit 0
  - 命令：`(lumine 机器) .\.venv\Scripts\python.exe -m pytest -o addopts="" -q`
  - 预期：`exit=0`
- **G29** [demo] Demo C：重跑 smoke T02 或 T26（agent 答案 + `PPTV01_LAYOUT_SELECT=rule`），讲者备注里有 `[n]` 编号和完整参考文献，最后一页备注有全 deck 参考文献表；附 `citations.json`
  - 命令：`(lumine 机器) 见验收一句话`
  - 预期：`contains:citations.json`

### 范围之外
- 合并任何分支；`textcheck.py` / `numerals.py`；Codex 包；新增「参考文献页」（要动 B）；图标库；`.potx` 母版；密封留出集。

### 停止规则
- G1–G27 全部 PASS、G28–G29 由 lumine 在 Windows 上确认 → 本包完成。
- 任一 `[linux]` FAIL → 退回，只修失败的那条。
- 同一条连续两轮 FAIL，或第 6 轮还没完 → 停下，找 lumine。
