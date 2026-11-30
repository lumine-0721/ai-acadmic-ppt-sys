# Cap-Jimi R2 Notes (`feature/cap-jimi-r2-cite-fixes`)

## R2 Standardized Citations (CSL-JSON + GB/T 7714-2015 / APA)

- **Stage D (`d_retrieve/stage.py`)**: When acquiring a `reference` asset (`assets/A###.json`), Stage D now also writes a companion `assets/A###.csl.json` using strictly the fields actually retrieved from OpenAlex/Crossref (zero fabricated fields; `AssetRecord` contract unchanged).
- **Stage F (`f_layout/citations.py`, `f_layout/stage.py`)**:
  - Builds a deck-ordered citation index (`[1]`, `[2]`, ...) by first appearance across `slide_plan.pages` from verified Stage D reference assets and Stage B `research_brief.json` notes referenced by `page.source_refs`.
  - Controlled by `PPTV01_CITATION_STYLE=gbt7714|apa` (default: `gbt7714`).
  - Bottom-anchored slide footers render `[n]` + short form while preserving the R8-L bottom anchor.
  - Emits non-contract `<run_dir>/citations.json` recording `style`, `csl_file`, `formatter` (`"citeproc-py"` or `"fallback_minimal"`), `entries`, `per_page`, and `deck_bibliography`.
- **Stage G (`g_build/compile_ops.py`, `g_pptx/stage.py`)**:
  - Appends per-page full bibliography entries to each slide's speaker notes.
  - Appends the full deck bibliography table to the **last slide's** speaker notes (no extra slide added).

## 待并入（交由 lumine 统一合并至公共文件）

本包按所有权边界**未修改** `v01/pyproject.toml`、`v01/README.md`、`v01/NOTICE.md`。后续合入主线时可按需补充：

1. **`v01/pyproject.toml`（可选依赖组）**：
   ```toml
   [project.optional-dependencies]
   citations = ["citeproc-py>=0.6.0"]
   ```
   （BSD-2-Clause；未安装时自动降级为 `formatter: "fallback_minimal"`，不阻塞离线/默认安装。）
2. **`v01/NOTICE.md`（第三方署名声明）**：
   - Citation Style Language styles (`apa.csl`, `china-national-standard-gb-t-7714-2015-numeric.csl`), vendored unmodified under `v01/third_party/csl/` from `citation-style-language/styles` @ `2af1e5307375f5471e6c20a4050af5f5e41aacf2`, licensed under **CC BY-SA 3.0** (https://creativecommons.org/licenses/by-sa/3.0/).
   - `citeproc-py` (optional runtime dependency), licensed under **BSD-2-Clause**.
3. **`v01/README.md`（环境变量说明）**：
   - `PPTV01_CITATION_STYLE`: `gbt7714`（默认，GB/T 7714-2015 数字制）或 `apa`（APA 第 7 版）。
