# 能力扩展小包交付回执 · 2026-12-01

分支：`feature/cap-codex-paper-export`；分支基点：`3599e65d21570a18abadbc9d75c4309ce947f279`。未合并，未开启 PR，未调用 Bivia live。

## 提交

~~~text
eaecf3e456244702fafd39f6067d3bacf818de0f cap-codex-K0: separate cascade policy, retry billing and adopted outcomes
32bf36a258de4bbb1958167679bca78f53fb3740 cap-codex-K1: ingest cited arXiv sections as explicit paper input
e067d9ef4fe23ecf8b2e99eeba08ead6ae5b395d cap-codex-K1: reserve paper evidence across narrative sections
fc7498495a5730f0e0b661a263a47e739ab3a10b cap-codex-K2: export native PDF, cited Marp slides and speaker notes
~~~
回执作为单独文档提交；其 SHA 由 pipeline 黑板引用（避免自引用）。

## Windows 验证与失败溯源

Windows 11，CPython 3.13。每次推送前：清除所有 PPTV01_* 和三个密钥环境变量；启用 HF_HUB_OFFLINE=1 和 Python 审计钩子，禁止 socket connect、DNS、bind、sendto；随后从 v01 运行 `python -m pytest -ra`，不过滤用例。真实获取论文与原生 PDF 演示不属于 pytest。

首轮：`1 failed, 762 passed, 1 skipped`，exit 1。缓存 CLIP 在线检查元数据时被 DNS 审计钩子拦下。修复运行环境：使用 Hugging Face 官方离线变量，不更改缓存、不跳过视觉测试、不编辑 conftest。原失败测试随后 1 passed，exit 0。

修复环境后，基线全量：
~~~text
=========================== short test summary info ===========================
SKIPPED [1] tests\test_stage_h.py:92: LibreOffice (soffice) and pdftoppm not installed in environment
763 passed, 1 skipped in 612.77s (0:10:12)
exit_code=0
~~~
K1 推送前：
~~~text
=========================== short test summary info ===========================
SKIPPED [1] tests\test_stage_h.py:92: LibreOffice (soffice) and pdftoppm not installed in environment
786 passed, 1 skipped in 770.81s (0:12:50)
exit_code=0
~~~
K2 代码提交全量：
~~~text
=========================== short test summary info ===========================
SKIPPED [1] tests\test_stage_h.py:92: LibreOffice (soffice) and pdftoppm not installed in environment
792 passed, 1 skipped in 541.52s (0:09:01)
exit_code=0
~~~
对 Windows 基线通过数的增量：K0 +3；K1 +20（含参数化及章节保底）；K2 +6。唯一跳过是 LibreOffice 渲染集成；PowerPoint COM 实跑。Linux 未跑：本机 WSL 无已安装发行版，未发现 Docker/Podman；无 Linux 退出码。

## K0 口径与旧用例

- 阈值：直接调用的阈值改名为 legacy_direct_threshold，报告明确仅对 judge_boolean 直接调用生效。级联的权威阈值仍是 0.985 / 0.90。
- 额度：单次升级发生两次 429 重试时消耗一个逻辑额度、产生三个 deep HTTP 尝试；两个指标均写入阶段 usage。
- C：只统计最终被采纳版本；丢弃轮次的判定归入 reask_outcomes，HTTP 请求、路径及计费不回滚。
- 旧测试变化（没有改冻结测试数据）：test_deep_quota_spans_stages_and_counts_retries 改为 test_deep_quota_spans_stages_and_excludes_http_retries，30 次逻辑升级可有 31 次 deep 请求；test_c_one_reask_with_attempts 分开断言最终/丢弃轮；test_runner_failed_c_persists_trace_substep_and_billing 核实失败未采纳且仍有账单；test_stage_c_veto_once_per_object_per_reask_round 核实丢弃轮记录；test_stage_h_sparse_stats_render_missing_counts_as_zero 增加两个新 usage 键。

## K1 / K2：真实论文端到端

数据：arXiv:1706.03762。环境没有配置完整 API 模型，实际答题者是 Codex，非宝特、非 API、非测试 fake。agent 回答 A/B/C/TH；修复标识后重新完整运行，run_report.model_id 为 `agent:Codex (manual, not an API model)`。Bivia 关闭。只使用点名论文（额外搜索和素材抓取关闭）。

~~~powershell
$env:PPTV01_LLM_BACKEND="agent"; $env:PPTV01_AGENT_RESPONSES_DIR="demo-agent-v2"
$env:PPTV01_RESEARCH="none"; $env:PPTV01_ASSETS="none"; $env:PPTV01_BIVIA_JUDGE="0"
pptv01 run "把这篇论文做成 10 分钟组会汇报" --paper arXiv:1706.03762 --renderer powerpoint-com --agent-answerer Codex --out demo --run-id attention-final
pptv01 export demo/attention-final
~~~
A–H 全部 done，overall=complete，0 占位。两条命令均 exit 0。演示目录相对本机交付证据根：`demo/attention-final/`（不将机器路径、整篇论文或运行日志提交进源码仓库）。
research_brief.json：27 条真实摘录；Atom 摘要单列，正文预算为 18，另有最多 8 条图表标题，每条摘录最多 1200 字符。方法章节再多也不挤掉已识别的结果与结论；不合成缺失章节。

| 笔记 | 摘录 |
|---|---|
| [R018 · Attention Is All You Need — Results — Machine Translation](https://arxiv.org/abs/1706.03762#results-machine-translation) | On the WMT 2014 English-to-German translation task, the big transform… |
| [R019 · Attention Is All You Need — Conclusion](https://arxiv.org/abs/1706.03762#conclusion) | In this work, we presented the Transformer, the first sequence transd… |

| 页 | 主题 | slide_plan.json · source_refs |
|---|---|---|
| S001 | 读这篇论文要回答什么 | R001 |
| S002 | 循环瓶颈在哪里 | R003 |
| S003 | 词如何找到上下文 | R008 |
| S004 | 多个注意力头为何并存 | R009 |
| S005 | 没有循环，顺序从何而来 | R013 |
| S006 | 翻译实验支持什么 | R018 |
| S007 | 结论及边界 | R019 |

输出文件与验证：

- deck.pptx：导出前后 SHA-256 均为 `83e8a3f39fbf8c4ab0bb6f031d8874cd70e32cb6242f494cba9f07dc3707e840`。
- exports/manifest.json：3 项哈希均以实际字节复核；PDF 为 7 页（pdfinfo），7 页 Markdown 都含对应来源与备注；PowerPoint 进程在 PDF 转换前后均为空。
- exports/deck.md：python-pptx · `3eaaea256e5fe4a4bd1d8d90522ba763735647917c341ce90370325de14242f0`
- exports/deck.pdf：powerpoint_com · `91507c0a597f4fa6cb224d6fa45db1a4bfbae610261079388863d92356f0bb54`
- exports/speaker_notes.md：python-pptx · `1fc37c3b112947e55199757407889dc5db828227fe9cd2e5058c09bf15adebd2`

## 范围、依赖与测试清单

`git diff --name-only 2c863d2..HEAD -- v01/contracts v01/fixtures v01/benchmark v01/src/pptv01/contracts.py`：无输出，exit 0。从 3599e65 对本包改动按文件白名单核验：无基米/公共文件；相对 2c863d2 的黑板、两份 handoff 和路线图是 3599e65 已有的文档。代码提交相对 2c863d2 的 diff stat 末行：
~~~text
27 files changed, 1464 insertions(+), 36 deletions(-)
~~~
含回执的最终 diff stat：28 files changed, 1588 insertions(+), 36 deletions(-)。

仅 optional：paper → pypdf（BSD-3-Clause）；paper-pdfplumber → pdfplumber（MIT）；paper-docling → docling（MIT）；GROBID（Apache-2.0）为可选外部服务。未新增强制依赖。真实演示用 pypdf 和 PowerPoint；其他后端按专项测试覆盖范围，不声明真实服务验收。

新增测试函数（含参数化者在 pytest 中展开）：

**test_cap_codex_export.py**
- `test_export_marp_media_notes_manifest_and_hash`
- `test_pdf_unavailable_no_fake_file`
- `test_soffice_no_document_is_failure`
- `test_com_saveas_read_only_and_owned_process_check`
- `test_invalid_selection_rejected`
- `test_agent_answerer_recorded_in_report`

**test_cap_codex_k0.py**
- `test_report_distinguishes_legacy_threshold_from_cascade`
- `test_one_logical_escalation_with_two_429_retries`
- `test_reask_accepts_only_final_outcomes`

**test_cap_codex_paper.py**
- `test_normalize_arxiv_id`
- `test_invalid_paper_input_is_rejected`
- `test_max_papers_and_duplicate_alias`
- `test_atom_metadata_and_polite_pdf_download`
- `test_sections_captions_and_truncation`
- `test_optional_dependency_missing_is_explicit`
- `test_pypdf_default_extracts_page_text`
- `test_grobid_health_and_tei_are_opt_in`
- `test_paper_bypasses_filter_and_each_page_cites_section`
- `test_cli_stops_on_paper_failure_even_with_one_success`
- `test_cli_rejects_local_pdf_before_model_config`
- `test_methods_cannot_crowd_out_results_and_conclusion`
