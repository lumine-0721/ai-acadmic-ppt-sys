# 黑板（BLACKBOARD）— 全队共享的在途状态

位置：`feature/v01-pipeline` 分支 `v01/BLACKBOARD.md`，和 HANDOFF 放在一起。
用途：**没改完的东西写在这里，另一个人拉一下分支就能看见。** HANDOFF 记正式任务书和批改，这块黑板只记「此刻谁在干什么、卡在哪」。

## 规矩（就四条）

1. 开工先看黑板：自己要动的文件/分支若已有人挂着，先在黑板喊停对齐，不许闷头撞车。
2. 干活挂牌：开始一项就加一行——负责人、分支、状态、一句话进度、更新时间。
3. 状态只用四种：`进行中` / `卡住`（必须写卡在哪）/ `待接手` / `待验收`。
4. 干完擦掉：完成的行直接删（历史在 git 里），黑板上只留在途的。

## 在途（按更新时间倒序）

| 负责人 | 事项 | 分支 | 状态 | 进度一句话 | 更新 |
|---|---|---|---|---|---|
| 基米 | **能力扩展大包**：J1 版式即数据（第 9 轮 R9-0/1/2/3 砍半版，8 个核心版式 + LS 选版式）、J2 主题选择精简（删关键词 + 禁选校验）、J3 图表与真实数据（OWID / World Bank + Draco 选图表类型） | `feature/cap-jimi-layout-charts` | 待验收 | J1→J2→J3 全部完成并推上远端（head `ccecd60`）；清环境 Windows 全量 pytest `788 passed, 1 skipped`（exit 0，零残留 POWERPNT）；Demo A（Smoke 4 全 pass + 4 种内容结构 + 4 题如实记 `runner_up_missing=true`）与 Demo B（World Bank 实时折线图 + COM 渲染 + CC BY 4.0 来源标注）均已产出；零合同变更、零越界；完整回执见 `v01/RECEIPT-cap-jimi-2026-11-30.md` | 2026-11-30 |
| 基米 | **第 2 包**：R0 验收缺陷（多样性恢复 fail、breathing 豁免收口、r6_1 断言恢复、饼图只在合计≈100%）+ R0-6 Stage F 真把版式选多样（4 条旧测试转绿，不许放松门禁）+ R1 八个 bug（补丁在 `v01/docs/handoff-assets/jimi-r2/`）+ 3 个测试缺口 + R0-7 图表许可不许兜底「CC BY 4.0」+ R2 CSL 引用（citeproc-py 可选）+ R3 four_card / timeline 两个版式 | `feature/cap-jimi-r2-cite-fixes`（从 `ccecd60` 开） | 待验收 | 已完成 2026-12-01 初验两项拍板与三项顺手修复并推上远端（head `30a8064`）：① `summary` 角色硬约束 + `test_r2_ls_summary_role_is_constrained`；② `format_chart_source_with_audit` 统一处理「数据来源：」前缀与词边界许可匹配（防 Smithsonian/Limited 误判）+ `test_r2_chart_license_label_no_substring_false_positive`；③ 对齐 timeline prompt（去递增年份）、封面非严格副标题查 `max_chars`、回执补写 `full_visual.json` 几何理由；本机 G3–G27 25/25 PASS、G28 清环境 Windows 全量 pytest `838 passed, 1 skipped`（exit 0，零残留 POWERPNT）、G29 Demo C 21/21 门禁 pass；回执声明见 `v01/RECEIPT-cap-jimi-r2-2026-11-30.md` | 2026-12-01 |
| Codex | **能力扩展小包**：K0 F7 三个小问题（原「待派（下轮）」行并入）、K1 arXiv 论文输入（`--paper`）、K2 多格式导出（`pptv01 export` → PDF / Marp Markdown / 讲稿） | `feature/cap-codex-paper-export` | 待验收 | 任务书 `v01/HANDOFF-cap-codex-2026-11-30.md`；与基米包文件不相交；只在合并前验收一次。注意（2026-11-30 补丁）：`tests/conftest.py` 已特批基米改两处（以基米分支合并后为准）——`_clean_env` 设 `PPTV01_LAYOUT_SELECT=rule`，`GOOD_TH` 带 `runner_up`；Codex 仍不许动 conftest，新流水线测试要走完整 LS 就自己 `monkeypatch.delenv("PPTV01_LAYOUT_SELECT")`；功能分支 head b7ec2411d598c2997ae3869b3c4febc767ed0b81；Windows 792 passed / 1 skipped，exit 0；真实论文 7 页及三格式已核验，回执见功能分支 v01/RECEIPT-cap-codex-2026-12-01.md。 | 2026-12-01 |
| Miu宝 | **交接**：宝特/云宝/文宝可能 2026-11-29 起冻结（lumine 可能不续订），项目派任务、验收、写任务书由 Miu宝 接手 | `feature/v01-pipeline` | 待接手 | 先读 `v01/HANDOFF-miu-takeover-2026-11-27.md`（交接总书，含验收步骤、分支地图、基线、资产索引）；调研原件已抄进 `v01/docs/research/` | 2026-11-27 |
| 基米 | T2-F6：T3 R9 冲突备忘全文落盘进 HANDOFF | `feature/v01-pipeline` | 待接手 | 目前只有口头四点摘要，无档可查；批改意见已在 T2 批改全文里 | 2026-11-27 |

## 冻结与决定（动之前先看）

- 合并一律由 lumine 拍板，任何人不得自行合并。
  - 2026-11-27：lumine 把 T2/F7 这条栈的合并决定委托给宝特。宝特已定 S1→S2→S3 分段合并，只限 `feature/v01-pipeline`，由 Codex 凭 `v01/HANDOFF-codex-2026-11-27-f7.md` 乙部分执行。三条冻结分支本身仍然只读。
- 2026-11-27：宝特可能 11-29 起冻结，原宝特的验收权（含 F7 甲部分）移交 Miu宝；合并顺序和任务书不变。
- 2026-11-29：lumine 让宝特亲自验收 F7 甲部分（「你来」），宝特已验收通过（5610d54），验收行已擦掉。3 条不阻塞的小问题挪进上方「待派（下轮）」一行。
- 2026-11-29：**S3 验收通过（宝特）**。合并提交 `124ef8b` 的父提交是 5610d54 和 d60fac8，合并树与干净自动合并完全一致（tree 06a2321）；Codex 的黑板提交是 faca51a。5610d54..faca51a 受保护文件变更 0，3 条小问题涉及的文件未动。Linux clean-env 全量两次均 734 passed / 8 skipped，exit 0；Codex Windows 741 passed / 1 skipped，exit 0。F7 这条栈 S1→S2→S3 全部合完；生产 Bivia 仍默认关闭，live 仍 `not_run: no key`。
- 2026-11-29：Bivia 生产默认开启（lumine 2026-11-29）。有 A8_API_KEY 即开，PPTV01_BIVIA_JUDGE=0 关闭，没 key 自动 not_run。规则①由『双开关』改为『有 key 默认开』。live 核验（宝特 2947adc，11 次调用）：5/6 与 A7 期望一致，eiffel_year_contradiction 见下条。
- 定界后 fast 置信下降：eiffel_year_contradiction 原始形式 fast no p=0.9876 → veto；加引文定界和忽略指令后 fast no p=0.9797 < 0.985 → 升级 deep → 弃权 → uncertain（待补充）。方向偏安全，没有误通过。0.985 是在未定界形式上校准的，是否用定界形式重新校准留给下轮由 lumine 定。
- 2026-11-29：**Bivia 默认开启这一轮（bc27a6f + 2c863d2）实际由基米完成**，两个提交的作者署名写的是 Codex，以此行为准。宝特已验收通过：Windows 全量两次均 763 passed / 1 skipped，exit 0；设了 A8_API_KEY 的那次真实 HTTP 请求 0。
- 2026-11-30：lumine「要迅速扩展能力而不是每天验收」。改为**里程碑验收**：执行者自证（全量 pytest exit 0 + 端到端 demo + 回执 `v01/RECEIPT-cap-*.md`），只在合并前验收一次。本轮只开两包：基米大包 `feature/cap-jimi-layout-charts`、Codex 小包 `feature/cap-codex-paper-export`，文件所有权见路线图 §4。第 9 轮（原 Miu宝 待接手那行）并入基米包，F7 三个小问题并入 Codex 包，两行已擦。
- 2026-11-30：**基米两处卡点的裁定（宝特，已由 lumine 转达基米）**。① 特批基米只改 `v01/tests/conftest.py` 两处：`_clean_env` 加 `monkeypatch.setenv("PPTV01_LAYOUT_SELECT", "rule")`；`GOOD_TH` 补合法 `runner_up`（`academic-default`，若等于 `theme_id` 则换库内另一个）。其余 conftest 和 Codex 区域测试一字节不动；基米自己的 `test_cap_jimi_*.py` 用 `delenv` 覆盖完整 LS 路径和「有 client 不许静默兜底」。② `runner_up`：prompt 要求必填；给了就严查（在库里且 ≠ `theme_id`，否则报错重试）；没给就放行，但如实记 `runner_up_missing=true`，绝不编造。旧 smoke `TH_response_*` 不动；Demo A 列出哪几题缺 `runner_up`。
- 2026-11-30：**验收方法升级（lumine 同意，harness 方法）**。① 干活的不给自己打分：执行者的 `RECEIPT-*.md` / 黑板自述只是「待核对的声明」，不是证据；② 每份任务书带编号 `## GOAL（验收检查，编号）`（命令 + 预期、范围之外、停止规则），验证者从 pipeline 上的任务书读 GOAL（执行者分支改了 GOAL 直接不通过），在全新克隆、空环境下逐条重跑，凭证由验证者写进 `receipts/<分支>/<检查号>.md`；Windows / 演示项记 `UNVERIFIED-needs-windows`，绝不记通过；③ 完成判定交给 Bivia 是非判官（GOAL + 凭证文件名 + 验证报告，不发代码和凭证内容），P≥0.92 才算完成，否则退回最弱一项；第 6 轮还没完就停下找 lumine。两份 cap 任务书已补 GOAL 节（基米那份追溯适用）。
- 2026-11-30：**基米大包 `ccecd60` 验收（宝特，按新方法）**：Linux 部分通过——空环境全量 781 passed / 8 skipped（exit 0），GOAL G1–G15 全 PASS，G16–G18（Windows / Demo A / Demo B）记 `UNVERIFIED-needs-windows` 待 lumine 核；不合并。发现的缺陷（多样性降为 warning、breathing 豁免过宽、r6_1/r7_3 快照断言变弱、r7_2 字号下限 17→15 无说明、饼图不看合计、回执列了 SOURCES.md 没有的 frontend-slides）全部进第 2 包 R0，裁定见该任务书。小弟（workbuddy/glm-5.3）逐段审查判 FAIL，Bivia 完成判定 NOT DONE（value=no，p≈0.988，最弱一项 G16 Windows 未核）；它新发现的「无许可元数据的图表兜底印 CC BY 4.0」宝特已核实，列为第 2 包 R0-7。
- 2026-12-01：**基米第 2 包 `4686d81` 初验（宝特，harness 方法）——暂不通过，需小修一轮**。全新克隆空环境全量 829 passed / 8 skipped（exit 0）；GOAL G1–G27 全 PASS（锁定测试 sha256 一致、G25 多样性相关测试与输入字节级未动、R0-7 无 `or "CC BY 4.0"`），G28 / G29 记 `UNVERIFIED-needs-windows`；小弟（workbuddy/glm-5.3）判 FAIL，Bivia 完成判定 NOT DONE（no，p≈0.991，最弱 G28）。已核实缺陷：① `f_layout/select.py:260` `_allowed_layouts_for_role` 对 `summary` 不设约束（违 R0-6 ③）；② `g_build/chart_rules.py:189/197` 来源名以「数据来源：」开头或含 `mit` 等子串（如 Smithsonian、Limited）时不印「许可：未知（未核实）」，后者连 `license_missing` 也记成 false（违 R0-7）；③ `f_layout/select.py:42` prompt 写「递增年份」可判 timeline，`_ORDERED_STEP_PATTERNS`（:52）不认年份；④ `f_layout/select.py:415` 非严格路径封面副标题 `pts[:4]` 不查 max_chars（a41d6f1 引入，`f_layout/stage.py:306` 走这条）；⑤ `catalog/full_visual.json` 视觉槽几何改动回执未说明。小弟所报 apa.csl「非上游原样」经核为误报（两份 CSL 与上游 2af1e53 字节一致）。不合并。
- 冻结中：`feature/v01-office-renderer`、`feature/miu-integration-aux`、`feature/v01-bivia-wiring`（基线，只读参照）。
- 零合同变更是全队红线：contracts / schema / fixture / benchmark 不动。
