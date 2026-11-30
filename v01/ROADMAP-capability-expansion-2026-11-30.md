# 能力扩展路线图（2026-11-30）

作者：宝特（Grok-Bot），受 lumine 指示：「要迅速扩展能力而不是每天验收」（2026-11-29）。
基线：`feature/v01-pipeline` @ `2c863d2`（F7 栈 S1–S3 已合，Bivia 默认开启已验收；Linux clean-env 756 passed / 8 skipped，Windows 763 passed / 1 skipped）。
本文件只是计划，不改代码。本轮只有**两个并行包**：

| 包 | 执行 | 分支 | 任务书 |
|---|---|---|---|
| **大包：版式即数据 + 图表与真实数据** | 基米 | `feature/cap-jimi-layout-charts` | `v01/HANDOFF-cap-jimi-2026-11-30.md` |
| **小包：F7 收尾 + 论文输入 + 多格式导出** | Codex | `feature/cap-codex-paper-export` | `v01/HANDOFF-cap-codex-2026-11-30.md` |

两包的文件所有权互不相交（见 §4）。后续阶段（§6）等这两包合完再派。

---

## 0. 结论先行

- 现在的流水线 A→H 能从一句话做出一份可打开、可编辑、带出处的 PPTX，"诚实"做得很好（不编数据、不编来源、缺什么就挂「待补充」）。
- 但离「学术汇报 PPT 生成器」还差几块硬能力，最大的四块是：
  1. **版式**：F 阶段 4040 行 Python 现场打分算版式，每修一次多一个阈值（第 8 轮三个病的根）。第 9 轮调研早就做完，一直卡在 5 个未决项上。
  2. **图表和数据**：D 阶段对 `chart_data` / `statistic` / `table` 一律记 `missing`（`d_retrieve/stage.py:960-962`「no structured data source is wired」），G 阶段图表类型写死成 `"column"`（`g_build/compile_ops.py:640`）。学术 PPT 没有图表等于没做完。
  3. **真实论文输入**：没有任何 PDF / arXiv 入口，「把这篇论文做成组会汇报」这个最常见的学术场景完全做不了。
  4. **导出**：只有 `deck.pptx` 和 H 阶段 QA 用的渲染 PNG，没有正式的 PDF / 讲稿 / Markdown 导出。
- 打法：**全部照抄成熟开源项目**（照抄 → 复用 → 融合 → 超越），每项都写清上游仓库、协议、要搬的具体文件。AGPL/GPL 一律不直接抄（PyMuPDF 是 AGPL，已排除）。
- 节奏：**只在里程碑（合并前）验收一次**。执行者自己跑全量 pytest、自己做端到端 demo、在黑板上交回执；宝特（或冻结后的 Miu宝）只在合并前看一次。

---

## 1. 现状盘点（2c863d2）

| 能力 | 现状 | 缺口 |
|---|---|---|
| 规划 / 叙事（A、B） | 有：页角色、结论句 headline、语义 groups、讲者备注 | 只吃一句话，不吃论文 |
| 检索（B） | Wikipedia、Crossref、SearXNG、Keenable、Firecrawl，带相关性过滤 | 没有 arXiv / 论文全文 |
| 资产（D） | Commons 图片（许可白名单）、OpenAlex/Crossref 文献 | **图表数据、统计数、表格完全没有数据源** |
| 版式（F） | 13.333×7.5 几何、CJK 容量、8 套主题、TH 单步选主题 | 版式是代码不是数据；打分换版式；主题兜底按关键词打分 |
| 生成（G） | python-pptx / PowerPoint COM 原生文本、形状、图表、表格、图片、备注 | **图表只有柱状图** |
| QA（H） | 渲染 → 6 类检查 → 有界修复 | 够用 |
| 引用 | 每页底部锚定引文，许可检查 | 没有规范引文格式（APA / GB/T 7714）、没有参考文献页（→ 后续阶段） |
| 讲者备注 | 有（2–5 句，`speaker_notes`） | 够用；导出成讲稿缺 |
| 编辑回路 | 只有 `provide` 补资产 + `--resume` | 没有「第 3 页改成两栏」这种自然语言修改（→ 后续阶段） |
| 导出 | `deck.pptx`；H 的 render/*.png | **没有 PDF / 讲稿 / Markdown 导出命令** |
| 公式 | 无 | LaTeX 公式（→ 后续阶段） |

---

## 2. 缺口 × 上游方案（协议已于 2026-11-30 逐个核对 LICENSE 文件）

| 缺口 | 上游（协议 / 成熟度） | 搬什么 | 归属 |
|---|---|---|---|
| 版式即数据 + 逐页选版式 | **presenton/presenton**（Apache-2.0，★约 12k，11-23 仍有提交） | 版式目录 + 带容量的槽位 schema + 「逐页选版式」两段 prompt 和 `to_string` 目录格式（详见 `docs/research/round9_port_survey.md` §2.1、附录 A） | 基米 |
| 选版式理由格式 | **icip-cas/PPTAgent**（MIT，★约 5.3k） | `roles/layout_selector.yaml` 的理由格式、`suggested_characters` | 基米 |
| 版式名单 / 节奏 / 容量规则 | **hugohe3/ppt-master**（MIT） | `presentation_core` 版式名单、`page_rhythm`、slot capacity 规则 | 基米 |
| 按组数分版式、视觉类型决策顺序 | tristan-mcinnis/pptx-from-layouts-skill（MIT） | `rules/visual-types.md` 8 步决策、`rules/columns.md` | 基米 |
| 内容成团、报错带替代版式 | SlideSpeak slide-design-skill（MIT） | content-sized island、「报错附可行替代版式」 | 基米 |
| 主题选择 | addsumtech/slides_maker（MIT） | anti-pick（禁选）校验；五步比稿**本轮不做** | 基米 |
| 图表类型推荐 | **cmudig/draco2**（MIT，CMU 数据可视化组） | 把 Draco 的「数据形状 → 图形编码」硬约束和偏好排序搬成一张小规则表（时间序列→折线、类别比较→条形、占比且 ≤6 类→饼/环、两数值变量→散点、多维精确值→表格） | 基米 |
| 图表数据源 ① | **Our World in Data**：owid/etl（MIT 代码），数据 CC BY 4.0 | grapher 的 `.csv` + `.metadata.json` 公共接口：按指标搜、下载、带出处和许可 | 基米 |
| 图表数据源 ② | **World Bank Indicators API**（数据 CC BY 4.0）；客户端参考 tgherzog/wbgapi（MIT） | 指标搜索 + 国家/年份序列；我们用现有 httpx + 回放，不加依赖 | 基米 |
| 原生图表类型 | scanny/python-pptx（MIT，已在用） | `XL_CHART_TYPE` 的 BAR / LINE / PIE / DOUGHNUT / XY_SCATTER；COM 端 `AddChart2` 对应常量 | 基米 |
| arXiv 论文输入 | **lukasschwab/arxiv.py**（MIT，★约 1.6k）；arXiv API（元数据 CC0） | 只抄它的 Atom 查询拼法和字段解析（用现有 httpx，不加依赖） | Codex |
| PDF 正文抽取 | **py-pdf/pypdf**（BSD-3，★约 10k）为默认；**jsvine/pdfplumber**（MIT）可选；**docling-project/docling**（MIT）作可选高质量后端；**kermitt2/grobid**（Apache-2.0）作可选服务（env 配 URL） | 抽题目、摘要、章节标题和正文段落，按章节切成研究笔记 | Codex |
| 多格式导出 | ssine/pptx2md（Apache-2.0，★约 1.3k）；marp-team/marp-cli（MIT）的 Markdown 方言 | pptx → Markdown（标题、要点、备注、图片引用）的遍历思路；输出 Marp 兼容 Markdown；PDF 用 LibreOffice / PowerPoint 自带导出 | Codex |

**排除：** PyMuPDF（AGPL-3.0）；marker（代码 Apache-2.0，但模型权重另有限制性许可，且依赖重，不用）；Quarto 总仓（AGPL，见 `miu_latest.md`）；CSL 样式库（CC BY-SA 3.0，可用但要署名和相同方式共享，放到后续阶段单独定）。

---

## 3. 本轮两个包

### 3.1 大包（基米）：`feature/cap-jimi-layout-charts`

**目标：** 版式从「代码算」变成「数据 + 选」，同时让图表真正有数据、有类型。一轮做完，内容页从「只有文字和图片」跳到「有结构的版式 + 带出处的真实数据图表」。

- **J1 = 第 9 轮 R9-1 / R9-2 / R9-3**：版式目录 JSON（8 个核心版式）、LS 选版式（在 F 阶段内部调用，像现在的 TH 一样）、通用 `compile_layout`，`layouts.py` 删到 ≤ 800 行。
- **J2 = R9-4 精简版**：删掉 `selection-index.json` 的 `keywords` 和关键词打分；单步选主题 + 禁选校验。
- **J3 = 图表与数据**：D 阶段接 OWID + World Bank，`chart_data` / `statistic` / `table` 能拿到带出处的真实数据；G 阶段按 Draco 规则选图表类型（柱 / 条 / 折线 / 饼环 / 散点 / 表格）。
- **验收（一句话）：** smoke 四题（T02/T12/T26/T36）端到端重跑，分组页落到 `*-N` 版式、至少一张真实数据图表带出处且不是柱状图，Windows 与 Linux clean-env 全量 pytest exit 0。

### 3.2 小包（Codex）：`feature/cap-codex-paper-export`

**目标：** 补上学术场景的入口和出口，顺手收掉 F7 的 3 个小毛病。

- **K0**：F7 三个非阻塞小问题（阈值显示、deep 额度口径、C 阶段 reask 重复计数）。
- **K1**：`pptv01 run "…" --paper arXiv:XXXX.XXXXX`（或 arXiv URL）：抓元数据 + PDF 正文，切成研究笔记进 B。
- **K2**：`pptv01 export <run_dir> --to pdf,md,notes`：输出 `exports/deck.pdf`、`exports/deck.md`（Marp 兼容）、`exports/speaker_notes.md`。
- **验收（一句话）：** 用一篇真实 arXiv 论文端到端跑出 deck 并导出三种格式，全量 pytest exit 0。

---

## 4. 文件所有权（两包互不相交）

| 区域 | 基米 | Codex | 谁都不动 |
|---|---|---|---|
| `src/pptv01/f_layout/**`、`theme/**`、`g_build/**`、`g_pptx/**`、`renderers/**`、`h_qa/**`、`d_retrieve/**`、`e_mapping/**`、`grading/**` | ✅ | ❌（只能 import） | |
| `src/pptv01/bivia_judge.py`、`runner.py`、`cli.py`、`doctor.py`、`a_plan/**`、`b_slide_plan/**`、`c_asset_requirements/**`、`retrieval/**`、新建 `paper/**`、新建 `exporters/**` | ❌（只能 import） | ✅ | |
| `v01/README.md`、`v01/NOTICE.md`、`v01/pyproject.toml` | ❌：要加的说明写进 `v01/docs/cap-jimi.md`，合并时由验收人并入 | ✅ | |
| 测试 | 新增 `tests/test_cap_jimi_*.py`、`tests/replay/cap_jimi/`、`tests/data/cap_jimi/`；可改自己区域的旧测试（r5–r8 版式、stage_d/e/f/g/h），逐条写进回执 | 新增 `tests/test_cap_codex_*.py`、`tests/replay/cap_codex/`、`tests/data/cap_codex/`；可改 bivia / C / runner / retrieval / a_plan 相关旧测试，逐条写进回执 | `tests/conftest.py`、`tests/fakes.py`、`tests/fake_com.py` |
| 合同 | | | `contracts.py`、`v01/contracts/`、`v01/fixtures/`、`v01/benchmark/`（红线） |
| 共用小模块 | | | `llm.py`、`textcheck.py`、`numerals.py`、`user_requests.py`（只 import） |
| 黑板 | 只改自己那一行 | 只改自己那一行 | |

真需要越界时：不许直接改，在黑板自己那行写「卡住：需要改 <文件>，原因 …」，由 lumine 定。

---

## 5. 第 9 轮 5 个未决项：宝特建议默认，lumine 可否决

1. **砍不砍一半？** → **砍。** 采纳 Miu宝评审：容量由公式生成、禁止手填；fallback 不许充数；行数/禁词验收改用 AST 检查。目录先做 **8 个核心版式**：`cover`、`section_divider`、`statement`、`bullets`、`two_column`（group_count=2）、`three_card`（=3）、`media_text`（图/图表 + 文字）、`full_visual`（整页图/图表/表格）。`four_card`、`timeline`、`standard/compact` 两档留到下一轮。
2. **R9-0 整段 vendor 还是只留清单？** → **只留来源清单 + 自写摘要。** 建 `v01/third_party/SOURCES.md`：每条写上游 URL、commit、协议、搬了哪段、改成什么。需要逐字照抄的 prompt 段（presenton Apache-2.0 / 其他 MIT）可以抄，但只抄必需的段落，文件头保留版权和协议声明，`NOTICE.md` 的条目写进 `docs/cap-jimi.md` 由合并时并入。
3. **R9-4 主题：五步比稿还是精简？** → **精简。** 删 `keywords` 字段和关键词打分；有模型时单步选并写 `rationale` + `runner_up`，校验 `runner_up` 在库里且 ≠ `theme_id`，禁选（`avoid_for`）命中直接报错重试。没模型时固定返回 `academic-default`。
   - ⚠️ 合同约束：`PageDesign.theme_method` 只允许 `agent | llm | keyword_fallback | explicit`，加 `default_fallback` 要改合同。**本轮默认不改合同**：兜底仍写 `keyword_fallback`，但 `theme_rationale` 必须以「无模型兜底：固定 academic-default，未做关键词匹配」开头。是否加新枚举值由 lumine 定。
4. **密封留出集 20 题谁出、放哪？** → **本轮不卡它。** 里程碑验收用 smoke 四题 + 冻结 benchmark 里的 smoke 层。20 题由 lumine（或 Miu宝）在下一个里程碑前出，存在仓库外（建议 lumine 本机 `F:\pptv01-holdout\`），执行者永远看不到。
5. **谁执行？** → **基米**（lumine 2026-11-29 定的分工：大包给基米，小包给 Codex）。

同时定下的 LS 细节（不改合同）：
- `layout_method` / `reasoning` / `runner_up` 合同里没有字段 → 写进新的运行产物 `layout_selection.json`（非合同文件），`PageDesignEntry.layout_id` 填目录 id，`notes` 写一句理由摘要。以后要不要升成合同字段由 lumine 定。
- LS 的 agent 答案文件不许由执行者自己写（防自评）。没有 API 模型时用显式开关 `PPTV01_LAYOUT_SELECT=rule` 走 8 步确定性映射，标 `layout_method: "rule_fallback"`。

---

## 6. 后续阶段（本轮不派，等两包合完）

| 阶段 | 内容 | 候选上游（协议） |
|---|---|---|
| P2-a 引用规范化 | CSL-JSON → APA / GB/T 7714 格式化；末尾参考文献页；正文 `[1]` 编号 | brechtm/citeproc-py（BSD-2）；CSL 样式（CC BY-SA 3.0，要署名）；Crossref 内容协商可直接取 CSL-JSON |
| P2-b 论文图表复用 | 从 arXiv 论文里抽图（按论文许可：CC BY 可用，arXiv 默认许可不可） | pdfplumber（MIT）、docling（MIT）的图片抽取 |
| P2-c 自然语言修改回路 | `pptv01 revise <run_dir> "第 3 页改成两栏"` → 只重跑受影响的 F/G/H 页 | PPTAgent 的 editor 角色（MIT）；presenton 的 edit 接口（Apache-2.0） |
| P2-d 公式 | LaTeX → 图片或 OMML | matplotlib mathtext（PSF 类许可）；latex2mathml（MIT）+ MathML→OMML |
| P2-e .potx 母版路线 | R9-5 spike：目录编译成 CustomLayout | PowerPoint COM `Slides.AddSlide` |
| P2-f 密封留出集评测 | 20 题，主题落家族 ≥90%、禁选 0 | 自建（仓库外） |
| P3 | 更多版式（four_card、timeline、compact 档）、图标库（tabler-icons MIT、lucide ISC） | 同上 |

---

## 7. 里程碑验收规则（替代每日验收）

1. 执行者开工挂黑板一行「进行中」，中途**不需要**任何人点头；卡住才改「卡住」并写清楚卡在哪。
2. 执行者自己验证：每个子项一次提交（提交说明以 `cap-jimi-J1:` / `cap-codex-K0:` 这类前缀开头）；推送前清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY` 跑全量 pytest，真实退出码 0 才推。
3. 做完在黑板把自己那行改成「待验收」，回执写进 `v01/RECEIPT-cap-<name>-<日期>.md`（含 demo 产物路径、测试原始结尾、合同零交集命令输出）。
4. 验收人（宝特；宝特冻结则 Miu宝）在合并前看一次：重跑全量、看 demo、查合同零交集，然后按 lumine 的授权合进 `feature/v01-pipeline`。建议顺序：**先合 Codex（小、风险低），再合基米**；两包文件不相交，理论上无冲突。
5. 合并由 lumine 拍板（或 lumine 明确委托验收人）。

---

## 8. 需要 lumine 拍板的事

1. 第 9 轮 5 个默认（§5）——不否决就按默认走。
2. `theme_method` 要不要加 `default_fallback`（合同变更，本轮默认不加）。
3. LS 的 `layout_method/reasoning/runner_up` 以后要不要进合同（本轮放 `layout_selection.json`）。
4. **本地 PDF 输入要改合同**：`ResearchNote.source_url` 只允许 `http(s)://`，`kind` 只有 `encyclopedia | reference | web`。本轮 Codex 只做 arXiv（有公开 URL，`kind="reference"`）；本地 PDF 先不做，要做就得改合同。
5. demo 用哪个模型：两包的端到端 demo 都需要 `PPTV01_LLM_*`（API 模型）。若 Windows 上没有，可接受的替代是 agent 后端 + 答题人如实标注（LS/TH 答案仍不许执行者自写）。
6. 两包的合并授权：是否像 F7 栈一样委托给验收人。
7. 数据图表的许可展示：OWID / World Bank 都是 CC BY 4.0，要求署名。默认在图表下方印「数据来源：… （CC BY 4.0）」并写进讲者备注，不另征求。
