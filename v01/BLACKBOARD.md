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
| 待派（下轮） | F7 验收留下的 3 条非阻塞小问题 | `feature/v01-pipeline` | 待接手 | ① 级联固定用 0.985 / 0.90，`PPTV01_BIVIA_THRESHOLD` 只对旧的 `judge_boolean` 直调生效，run_report 的 `threshold` 字段可能和级联实际用的线不一致（`bivia_judge.py:459`，`runner.py:178`）；② deep 额度按 HTTP 次数算，重试也计入，比「30 次升级」更严（`bivia_judge.py:382-384`）；③ C 阶段 reask 轮会对新一版需求再记一次 outcome 计数（`c_asset_requirements/stage.py:189`）。改动前先定口径，仍守零合同变更 | 2026-11-29 |
| Miu宝 | **交接**：宝特/云宝/文宝可能 2026-11-29 起冻结（lumine 可能不续订），项目派任务、验收、写任务书由 Miu宝 接手 | `feature/v01-pipeline` | 待接手 | 先读 `v01/HANDOFF-miu-takeover-2026-11-27.md`（交接总书，含验收步骤、分支地图、基线、资产索引）；调研原件已抄进 `v01/docs/research/` | 2026-11-27 |
| Miu宝（原宝特） | 第 9 轮任务书（版式即数据 / 选版式 / 主题选择，原 T-18） | `feature/v01-pipeline` | 待接手 | 调研已完成并入库 `v01/docs/research/round9_port_survey.md`（含 Miu宝评审与更正）；等 S3 合完 + lumine 拍板 5 个未决项（见交接总书 §4.2）后再写 | 2026-11-27 |
| 基米 | T2-F6：T3 R9 冲突备忘全文落盘进 HANDOFF | `feature/v01-pipeline` | 待接手 | 目前只有口头四点摘要，无档可查；批改意见已在 T2 批改全文里 | 2026-11-27 |

## 冻结与决定（动之前先看）

- 合并一律由 lumine 拍板，任何人不得自行合并。
  - 2026-11-27：lumine 把 T2/F7 这条栈的合并决定委托给宝特。宝特已定 S1→S2→S3 分段合并，只限 `feature/v01-pipeline`，由 Codex 凭 `v01/HANDOFF-codex-2026-11-27-f7.md` 乙部分执行。三条冻结分支本身仍然只读。
- 2026-11-27：宝特可能 11-29 起冻结，原宝特的验收权（含 F7 甲部分）移交 Miu宝；合并顺序和任务书不变。
- 2026-11-29：lumine 让宝特亲自验收 F7 甲部分（「你来」），宝特已验收通过（5610d54），验收行已擦掉。3 条不阻塞的小问题挪进上方「待派（下轮）」一行。
- 2026-11-29：**S3 验收通过（宝特）**。合并提交 `124ef8b` 的父提交是 5610d54 和 d60fac8，合并树与干净自动合并完全一致（tree 06a2321）；Codex 的黑板提交是 faca51a。5610d54..faca51a 受保护文件变更 0，3 条小问题涉及的文件未动。Linux clean-env 全量两次均 734 passed / 8 skipped，exit 0；Codex Windows 741 passed / 1 skipped，exit 0。F7 这条栈 S1→S2→S3 全部合完；生产 Bivia 仍默认关闭，live 仍 `not_run: no key`。
- 2026-11-29：Bivia 生产默认开启（lumine 2026-11-29）。有 A8_API_KEY 即开，PPTV01_BIVIA_JUDGE=0 关闭，没 key 自动 not_run。规则①由『双开关』改为『有 key 默认开』。live 核验（宝特 2947adc，11 次调用）：5/6 与 A7 期望一致，eiffel_year_contradiction 见下条。
- 定界后 fast 置信下降：eiffel_year_contradiction 原始形式 fast no p=0.9876 → veto；加引文定界和忽略指令后 fast no p=0.9797 < 0.985 → 升级 deep → 弃权 → uncertain（待补充）。方向偏安全，没有误通过。0.985 是在未定界形式上校准的，是否用定界形式重新校准留给下轮由 lumine 定。
- 冻结中：`feature/v01-office-renderer`、`feature/miu-integration-aux`、`feature/v01-bivia-wiring`（基线，只读参照）。
- 零合同变更是全队红线：contracts / schema / fixture / benchmark 不动。
