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
| 基米 | **能力扩展大包**：J1 版式即数据（第 9 轮 R9-0/1/2/3 砍半版，8 个核心版式 + LS 选版式）、J2 主题选择精简（删关键词 + 禁选校验）、J3 图表与真实数据（OWID / World Bank + Draco 选图表类型） | `feature/cap-jimi-layout-charts` | 卡住 | 卡住：需越界改 `v01/tests/conftest.py`（或拍板旧测试/smoke 兼容口径），原因：① J1b 规定「仅显式 `PPTV01_LAYOUT_SELECT=rule` 或无 client 时兜底、有 client 不许静默兜底」，但「谁都不动」的 `conftest.py:_clean_env` 清空全部 `PPTV01_*` 且未设 `PPTV01_LAYOUT_SELECT=rule`，导致 Codex 区域 5 份单测（`test_runner.py`/`test_agent_backend.py`/`test_bivia_wiring.py`/`test_c_requirements.py`/`test_user_requests.py`）因仅预置 A/B/C/TH 答案、无 LS 答案而必然失败；② J2 要求 TH 答案校验 `runner_up` 在库且 ≠ `theme_id`，但 `conftest.py:GOOD_TH` 与 Demo A 必用的 `v01/smoke/agent-answers/*/io/TH_response_1.json` 均不含 `runner_up`（且禁自写 TH 答案）。等 lumine 拍板后再动代码 | 2026-11-30 |
| Codex | **能力扩展小包**：K0 F7 三个小问题（原「待派（下轮）」行并入）、K1 arXiv 论文输入（`--paper`）、K2 多格式导出（`pptv01 export` → PDF / Marp Markdown / 讲稿） | `feature/cap-codex-paper-export` | 待接手 | 任务书 `v01/HANDOFF-cap-codex-2026-11-30.md`；与基米包文件不相交；只在合并前验收一次 | 2026-11-30 |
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
- 冻结中：`feature/v01-office-renderer`、`feature/miu-integration-aux`、`feature/v01-bivia-wiring`（基线，只读参照）。
- 零合同变更是全队红线：contracts / schema / fixture / benchmark 不动。
