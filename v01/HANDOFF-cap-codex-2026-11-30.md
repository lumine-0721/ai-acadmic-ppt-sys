# 任务书：能力扩展小包——F7 收尾 + 论文输入 + 多格式导出（致 Codex）

下达：宝特（lumine 2026-11-29：「要迅速扩展能力而不是每天验收」；分工：小包给 Codex）｜日期：2026-11-30
仓库：https://github.com/lumine-0721/ai-acadmic-ppt-sys
起点：`feature/v01-pipeline` @ `2c863d2` 或更新。**你的分支：`feature/cap-codex-paper-export`**（从起点新开）。
路线图：`v01/ROADMAP-capability-expansion-2026-11-30.md`。同时在跑的另一包是基米的 `feature/cap-jimi-layout-charts`，文件不相交。

## 给执行者的要求（这就是任务要求本身，不用反问）

本文件即完整要求：按 K0 → K1 → K2 顺序**实施**，中途不用逐项确认，**也不会有每日验收**。做完在黑板写「待验收」，验收人合并前看一次。

### 红线
- 不碰 `master` / `main`；不 force-push；不开 PR；不 rebase 已推送提交；不改仓库设置。只推 `feature/cap-codex-paper-export`。**不要自己合进 `feature/v01-pipeline`。**
- 冻结分支只读：`feature/v01-office-renderer`、`feature/miu-integration-aux`、`feature/v01-bivia-wiring`。
- **零合同变更**：`v01/src/pptv01/contracts.py`、`v01/contracts/`、`v01/fixtures/`、`v01/benchmark/` 一个字节都不许动。需要改合同就停下，在黑板你那行写「卡住：需改合同 …」，由 lumine 定。
- 不编数据、不编来源。密钥只从 env 读（`A8_API_KEY` 等），不进代码、日志、提交、回执。
- 每次推送前：清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY` 后跑全量 pytest，**真实退出码 0** 才推。pytest 全程零网络（论文抓取走回放）。
- 不调 Bivia live（K0 只改口径和计数，用 MockTransport 测）。

### 文件所有权（只许改这些）
- **你的**：`src/pptv01/bivia_judge.py`、`runner.py`、`cli.py`、`doctor.py`、`a_plan/**`、`b_slide_plan/**`、`c_asset_requirements/**`、`retrieval/**`；新建 `src/pptv01/paper/**`、`src/pptv01/exporters/**`；`v01/README.md`、`v01/NOTICE.md`、`v01/pyproject.toml`；测试 `tests/test_cap_codex_*.py`、`tests/replay/cap_codex/`、`tests/data/cap_codex/`；你区域的旧测试（`test_bivia_*`、`test_c_requirements.py`、`test_runner.py`、`test_retrieval.py`、`test_relevance.py`、`test_a_plan.py`、`test_keenable_backend.py`、`test_firecrawl_backend.py`、`test_agent_backend.py`、`test_r7_doctor.py`）可以改，每改一条写进回执。
- **基米的，你只能 import**：`f_layout/**`、`theme/**`、`g_build/**`、`g_pptx/**`、`renderers/**`、`h_qa/**`、`d_retrieve/**`、`e_mapping/**`、`grading/**`。需要它们没有的函数，就在 `exporters/` 里自己写薄封装，不改它们。
- **谁都不动**：`contracts.py`、`llm.py`、`textcheck.py`、`numerals.py`、`user_requests.py`、`tests/conftest.py`、`tests/fakes.py`、`tests/fake_com.py`。
- 新依赖只能做成 optional extra（`pyproject.toml` 里 `[project.optional-dependencies] paper = [...]`），没装时功能如实报「not installed」，测试要覆盖没装的情况。

### 黑板
开工先拉 `feature/v01-pipeline` 看 `v01/BLACKBOARD.md`，把「Codex｜能力扩展小包」那行从「待接手」改成「进行中」并推到 pipeline 分支（**只许改这一行**）。卡住改「卡住」写原因；做完改「待验收」。

## K0：F7 三个非阻塞小问题（黑板原记录，行号以 2c863d2 为准）

口径已定（宝特建议默认，lumine 可否决）：
1. **阈值显示**（`runner.py:178`，`bivia_judge.py` 级联常量）：`run_report.tool_config.bivia_judge.threshold` 现在显示的是 `PPTV01_BIVIA_THRESHOLD`，可级联实际固定用 0.985 / 0.90，容易误导。改法：`fast_decisive_p` / `deep_min_p` 作为权威值保留；`threshold` 改名为 `legacy_direct_threshold`，旁边加 `"threshold_applies_to": "judge_boolean direct calls only"`（`tool_config` 是自由 dict，不是合同字段）。读这个字段的代码和测试一起改，改了哪些写进回执。测试断言级联跑次里报告的数值 = 级联实际用的常量。
2. **deep 额度口径**（`bivia_judge.py:382-384` 重试循环）：「最多 30 次 deep」按**逻辑升级次数**算，HTTP 重试不占额度；重试次数单独记 `deep_http_attempts` 写进 billing/usage。测试：1 次升级 + 2 次 429 重试 = 额度用掉 1。
3. **C 阶段 reask 重复计数**（`c_asset_requirements/stage.py:189` 附近）：outcome 计数只算**最终采纳那一版**需求；reask 轮的判定另记 `reask_outcomes`。测试：一次 veto + 一次 reask 通过，最终 counts 只反映最终版。
- 不改阈值、不改回放数据（`tests/replay` 里 F7 的已有文件不动）。

## K1：真实论文输入（arXiv）

**照抄 / 复用**：
- lukasschwab/arxiv.py（MIT）：只抄 Atom 查询拼法（`id_list=`、`search_query=`）和字段解析（title、summary、authors、published、`arxiv:primary_category`、PDF 链接、license 链接），**用现有 httpx，不加这个依赖**。arXiv API 元数据是 CC0；遵守 arXiv API 礼仪（≥3 秒间隔、单连接、User-Agent 带 `PPTV01_RESEARCH_CONTACT`）。
- PDF 正文：默认 py-pdf/pypdf（BSD-3）；可选 jsvine/pdfplumber（MIT）和 docling-project/docling（MIT，`PPTV01_PAPER_PARSER=docling`）；可选 kermitt2/grobid（Apache-2.0）服务（`PPTV01_GROBID_URL`，给了才用）。**禁止 PyMuPDF（AGPL）、marker。**
- 章节切分参考 GROBID / docling 的输出结构：标题、摘要、各章节（Introduction / Method / Experiments / Conclusion…）、图表标题。

1. `pptv01 run "<一句话>" --paper <arXiv:2301.00001 | 2301.00001 | https://arxiv.org/abs/...>`（可重复多篇，最多 3 篇）。
2. 新模块 `src/pptv01/paper/`：`arxiv.py`（元数据 + PDF 下载，失败抛 `BackendError`）、`parse.py`（pypdf 默认，其他后端可选）、`provider.py`（包一层现有 `ResearchProvider`）。
3. 进流水线的方式（**零合同变更**）：
   - 每篇论文切成若干 `ResearchNote`：`kind="reference"`，`source_url` = `https://arxiv.org/abs/<id>`（章节笔记用 `…#<section-slug>`），`source_name="arXiv"`，`backend="arxiv"`，`query="paper:<id>"`，`license_or_terms` = arXiv 返回的 license URL（没有就写 `arXiv non-exclusive license (metadata CC0)`），`doc_type` = `preprint`，`text` = 该节摘录（截断上限在你的模块里定并写测试）。
   - 论文笔记**不经过**相关性过滤（用户点名的论文），但 `ResearchRecord.relevance_filter` 的计数校验（`n_kept == len(notes)` 等）必须仍然成立——要么把论文笔记计入 `n_candidates/n_kept`，要么证明你的组合方式满足校验；加测试。
   - 每篇论文在 `queries` 里有一条 `ResearchQueryRecord`，状态如实。
   - A/B 的 prompt 加「论文模式」：有论文时，叙事按论文结构（动机→方法→实验→结论→局限），每页 `source_refs` 指到对应章节笔记；B 的现有规则（无出处数字/结论不许出现、页数上限）不放松。
   - 论文抓取失败：如实记 error，**不许**退回到「凭标题瞎写」，`run` 以明确错误码退出。
4. **本地 PDF 不做**：`ResearchNote.source_url` 只允许 http(s)，做本地 PDF 要改合同——已列入 lumine 待决。CLI 给本地路径时报清楚的错误说明原因。
5. `doctor` 加一项：pypdf / pdfplumber / docling 是否装了、`PPTV01_GROBID_URL` 是否可达（只在用户运行 doctor 时探测）。

## K2：多格式导出

**照抄 / 复用**：ssine/pptx2md（Apache-2.0）遍历 slide → 标题 / 段落层级 / 图片 / 表格 / 备注的思路；marp-team/marp-cli（MIT）的 Markdown 方言（front-matter `marp: true`，`---` 分页，`<!-- 备注 -->` 写讲者备注）。
1. `pptv01 export <run_dir> --to pdf,md,notes`（默认三种都出），输出到 `<run_dir>/exports/`（非合同产物）：
   - `deck.pdf`：Windows 有 PowerPoint 时用 COM `Presentation.SaveAs(..., ppSaveAsPDF=32)`（在 `exporters/` 里自己写薄封装，跑完确认 POWERPNT.EXE 无残留），否则 LibreOffice `soffice --headless --convert-to pdf`；都没有就明确失败，不出假文件。
   - `deck.md`：Marp 兼容；图片拷到 `exports/media/` 用相对路径；每页末尾带该页引文和讲者备注注释。
   - `speaker_notes.md`：逐页「页码 + 标题 + 备注」，给汇报人打印用。
   - `exports/manifest.json`：每个文件的 sha256、生成方式（`powerpoint_com` / `soffice` / `python-pptx`）、时间。
2. 只读 `deck.pptx`（python-pptx 打开），不改它；导出前后 `deck.pptx` 的 sha256 一致，加测试。
3. README 加 `export` 和 `--paper` 的用法、新 env 开关。

## 验收（里程碑一次，执行者自证）

**一句话：用一篇真实 arXiv 论文端到端跑出 deck 并导出 PDF / Markdown / 讲稿三种格式，全量 pytest exit 0。**

1. 全量 pytest：Windows 和（能的话）Linux，各自清空 `PPTV01_*`、`A8_API_KEY`、`KEENABLE_API_KEY`、`FIRECRAWL_API_KEY`。基线 `2c863d2`：Windows 763 passed / 1 skipped，Linux 756 passed / 8 skipped。报真实退出码和完整计数，差额逐条说明。
2. Demo：`pptv01 run "把这篇论文做成 10 分钟组会汇报" --paper arXiv:1706.03762`（或任一 CC BY 论文），模型用 Windows 上的 `PPTV01_LLM_*`；没有 API 模型就用 agent 后端，并在 `run_report.model_id` 和回执里如实标注答题人。然后 `pptv01 export <run_dir>`。交：`research_brief.json` 里论文笔记摘录、`slide_plan.json` 每页 `source_refs`、`exports/` 三个文件和 manifest。
3. K0：三条各自的新测试名和断言。
4. 合同零交集：`git diff --name-only 2c863d2..HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py` 输出为空。
5. 越界自检：`git diff --name-only 2c863d2..HEAD` 里没有基米区域和「谁都不动」区域的文件。

## 提交和回执
- 每个子项一次提交，前缀 `cap-codex-K0:`、`cap-codex-K1:`、`cap-codex-K2:`。
- 普通 `git push origin feature/cap-codex-paper-export`。
- 回执写进 `v01/RECEIPT-cap-codex-<日期>.md`（在你的分支上）：每个提交完整 sha、`git diff --stat 2c863d2..HEAD` 末行、两平台全量 pytest 原始结尾几行 + 退出码、上面 1–5 条的命令和输出、demo 产物路径、新增/改动的测试名、新增 optional 依赖及其协议。
- 黑板你那行改「待验收」，写分支 head sha。**不要自己合并。**


> 补丁 2026-11-30：`tests/conftest.py` 已特批基米改两处（以基米分支合并后为准）（`_clean_env` 设 `PPTV01_LAYOUT_SELECT=rule`；`GOOD_TH` 带 `runner_up`）。你仍不许动 conftest；新的流水线测试要走完整 LS 就自己 `monkeypatch.delenv("PPTV01_LAYOUT_SELECT")`。

## GOAL（验收检查，编号）

（2026-11-30 补，lumine 同意的验收方法。）

- **凭证由验证者写**：每条检查由验证者（宝特 / 小弟脚本 `xiaodi-accept.sh`）在全新克隆上重跑，结果写成 `receipts/<分支>/<检查号>.md`（命令、输出末尾、退出码、提交号、美东时间）。
- **你写的 `RECEIPT-cap-codex-*.md` 只是声明**，验证者只拿它来对照核查，不当证据。你照样要写，但通不通过只看重跑结果。
- 检查的取法：验证者从 `feature/v01-pipeline` 上的这份任务书读 GOAL，**不读你分支上的副本**；你的分支若改了本节，直接判不通过。
- 格式（脚本机读，别改格式）：`[linux]` 由脚本在 Linux 上机械执行；`[windows]` / `[demo]` 只能在 lumine 的 Windows 机器上核，记 `UNVERIFIED-needs-windows`，**绝不记 PASS**。`$BASE` = 与 pipeline 的 merge-base，`$HEAD` = 被验提交，`$PY` = 装好 v01 的 Python；命令在仓库根目录执行，环境里没有任何密钥和 `PPTV01_*`。
- 预期写法：`exit=0`｜`empty`（输出为空且退出码 0）｜`contains:<文字>`｜`int<=N` / `int>=N` / `int==N`（输出里最后一个整数）。`@pytest` 指脚本的清环境全量 pytest 硬门槛。

- **G1** [linux] 清环境全量 pytest 通过
  - 命令：`@pytest`
  - 预期：`exit=0`
- **G2** [linux] 断网也能跑完全量 pytest（论文抓取只走回放）
  - 命令：`cd v01 && unshare -rn $PY -m pytest -q -o addopts= -p no:cacheprovider`
  - 预期：`exit=0`
- **G3** [linux] 合同零交集
  - 命令：`git diff --name-only $BASE $HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py`
  - 预期：`empty`
- **G4** [linux] 不越界：没碰基米区域和「谁都不动」区域（含 conftest）
  - 命令：`git diff --name-only $BASE $HEAD | grep -E '^v01/(src/pptv01/(f_layout|theme|g_build|g_pptx|renderers|h_qa|d_retrieve|e_mapping|grading)/|src/pptv01/(contracts|llm|textcheck|numerals|user_requests)\.py|tests/(conftest|fakes|fake_com)\.py)' || true`
  - 预期：`empty`
- **G5** [linux] K0①：run_report 不再用 `threshold` 显示旧阈值
  - 命令：`grep -n '"threshold": bivia.threshold' v01/src/pptv01/runner.py || true`
  - 预期：`empty`
- **G6** [linux] K0①：改名后的字段在
  - 命令：`grep -c 'legacy_direct_threshold' v01/src/pptv01/runner.py`
  - 预期：`int>=1`
- **G7** [linux] K0②③：额度口径和 reask 计数的新字段都在
  - 命令：`grep -rlE 'deep_http_attempts|reask_outcomes' v01/src/pptv01/bivia_judge.py v01/src/pptv01/c_asset_requirements/stage.py | wc -l`
  - 预期：`int==2`
- **G8** [linux] K0 有自己的测试文件
  - 命令：`ls v01/tests/test_cap_codex_*.py | wc -l`
  - 预期：`int>=1`
- **G9** [linux] `run` 有 `--paper`
  - 命令：`cd v01 && PYTHONPATH=src $PY -m pptv01.cli run --help`
  - 预期：`contains:--paper`
- **G10** [linux] 有 `export` 子命令
  - 命令：`cd v01 && PYTHONPATH=src $PY -m pptv01.cli export --help`
  - 预期：`contains:--to`
- **G11** [linux] 没用 AGPL/受限的 PDF 库
  - 命令：`grep -rnE 'import fitz|from fitz|pymupdf|import marker|from marker' v01/src || true`
  - 预期：`empty`
- **G12** [linux] 论文回放数据在自己的目录里
  - 命令：`ls v01/tests/replay/cap_codex | wc -l`
  - 预期：`int>=1`
- **G13** [linux] 新依赖只进 optional extra，不进必需依赖
  - 命令：`$PY -c "import tomllib;d=tomllib.load(open('v01/pyproject.toml','rb'));print(' '.join(x for x in d['project']['dependencies'] if any(k in x.lower() for k in ('pypdf','pdfplumber','docling','grobid'))))"`
  - 预期：`empty`
- **G14** [windows] Windows 清环境全量 pytest exit 0（基线 763 passed / 1 skipped）
  - 命令：`(lumine 机器) .\.venv\Scripts\python.exe -m pytest -o addopts="" -q`
  - 预期：`exit=0`
- **G15** [demo] 真实 arXiv 论文端到端跑出 deck，并导出 PDF / Markdown / 讲稿
  - 命令：`(lumine 机器) 见验收第 2 条`
  - 预期：`contains:exports/manifest.json`

### 范围之外
- 合并进 `feature/v01-pipeline`；本地 PDF 输入（要改合同，等 lumine）；论文图片抽取；引用格式化（CSL）；基米包的任何内容。

### 停止规则
- G1–G13 全部 PASS、G14–G15 由 lumine 在 Windows 上确认 → 本包完成。
- 任一 `[linux]` 检查 FAIL → 退回，只修失败的那条。
- 同一条连续两轮 FAIL，或第 6 轮还没完 → 停下，找 lumine。
