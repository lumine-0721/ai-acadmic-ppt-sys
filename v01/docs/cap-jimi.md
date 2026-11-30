# Capability Expansion Notes (`cap-jimi-layout-charts`)

This document summarizes the J1 (Data-Driven Layout Catalog & LS Selection), J2 (Streamlined Theme Selection), and J3 (Real-Data Charts via OWID/World Bank + Draco Rules) additions on branch `feature/cap-jimi-layout-charts`, plus items queued for merge into `v01/README.md` and `v01/NOTICE.md`.

## Summary of Changes

- **J1a (Catalog & Formula Capacities)**: Added 8 declarative JSON layouts under `v01/src/pptv01/f_layout/catalog/` (`cover`, `section_divider`, `statement`, `bullets`, `two_column`, `three_card`, `media_text`, `full_visual`). All slot capacities (`min_chars`, `ideal_chars`, `max_chars`, `min_items`, `max_items`) are deterministically derived from `box` + reference `font_size_pt` via `capacity.py` (`estimate_slot_capacity` / `estimate_text_height_in`) and validated at load time so hand-edited capacities are rejected. `capacity.py::LayoutCapacitySpec` reads directly from the catalog as the single source of truth.
- **J1b (Stage F Layout Selection `LS`)**: Added `f_layout/select.py` invoked inside `run_stage_f`. Produces `LS_request_<n>.json` / `LS_response_<n>.json` on `AgentClient`, writes `llm_trace/LS.json` and `<run_dir>/layout_selection.json` (non-contract artifact carrying `layout_method`, `reasoning`, `runner_up`, and theme `runner_up_missing` audit flag). Validates hard constraints only (catalog membership, exact `group_count`, slot bounds, asset presence, no fabricated text outside `key_points`/`groups`). Falls back to deterministic 8-step rule mapping (`rule_fallback`) only when `PPTV01_LAYOUT_SELECT=rule` or `client is None`.
- **J1c (Generic Compiler & `layouts.py` Pruning)**: Replaced per-layout builders, `_score_layouts_for_page`, `_column_cluster_underflows`, `MIN_HORIZONTAL_CLUSTER_FILL_RATIO`, and diversity-swap loops with a single data-driven `compile_layout(spec, slot_map, theme)` compiler (`layouts.py` <= 800 lines). Preserved `capacity.py`, R8-4 theme skeleton decorations, bottom-anchored citations, placeholder utility trays, and all existing `h_qa/occupancy.py` thresholds (adding only the `rhythm == "breathing"` + content within declared `max` exemption).
- **J2 (Theme Selection)**: Removed `keywords` from `theme/library/selection-index.json` and removed keyword scoring from `theme/select.py`. Rewrote `best_for` / `avoid_for` as domain categories (lint-verified to avoid benchmark/fixture substrings). Single-step client theme selection asks for `{"theme_id", "rationale", "runner_up"}`, validates `runner_up` (in library and `!= theme_id`) when present, records `runner_up_missing=true` if absent in legacy answers, and rejects `avoid_for` anti-picks with retry. No-client fallback returns `academic-default` with rationale prefix `无模型兜底：固定 academic-default，未做关键词匹配` (`theme_method="keyword_fallback"` to preserve zero contract change).
- **J3 (Real Datasets & Draco Charts)**: Added `d_retrieve/datasets.py` (`OwidClient` and `WorldBankClient` on existing `httpx`, strict `BackendError` on failure, full `SourceCall` logging, `PPTV01_DATASETS=auto|none` gate) and `g_build/chart_rules.py` (Draco 2 chart-type selection table covering `column`, `bar`, `line`, `pie`, `doughnut`, `scatter`, and `table`). Extended `g_build/compile_ops.py`, `g_pptx/stage.py`, `renderers/powerpoint_com/`, and `h_qa/inspect.py` to support all 6 chart types, visible `数据来源：<name>（CC BY 4.0）` attribution below charts, and speaker-notes source lines.

---

## 待并入 `v01/README.md`

Add the following environment variable rows to the Environment Variables table in `v01/README.md`:

| Variable | Required | Meaning |
| --- | --- | --- |
| `PPTV01_LAYOUT_SELECT` | no | Stage F layout selection mode: unset/`auto` runs LLM/agent Stage `LS` whenever a client is present (no silent fallback); set `rule` to force deterministic 8-step `rule_fallback` |
| `PPTV01_DATASETS` | no | Stage D structured dataset retrieval (`auto` default / `none` off; automatically disabled when `PPTV01_ASSETS=none`): searches Our World in Data and World Bank Indicators API v2 (CC BY 4.0) for `chart_data` / `statistic` / `table` needs |

## 待并入 `v01/NOTICE.md`

- **presenton/presenton** (Apache-2.0): layout catalog `to_string(with_schema=True)` prompt format, per-slide structure selection prompt structure, and fixed-length output validation (`f_layout/catalog.py`, `f_layout/select.py`).
- **icip-cas/PPTAgent** (MIT): layout selector reasoning + runner-up format (`f_layout/select.py`).
- **hugohe3/ppt-master** (MIT): core layout roster, `page_rhythm` (`dense`/`normal`/`breathing`), and slot-capacity-as-upper-bound principle (`f_layout/catalog/*.json`, `f_layout/layouts.py`, `h_qa/occupancy.py`).
- **tristan-mcinnis/pptx-from-layouts-skill** (MIT): 8-step visual type decision order and group-count column rules (`f_layout/select.py`, `f_layout/catalog/*.json`).
- **SlideSpeak/slide-design-skill** (MIT): Bounded Intrinsic Content Island layout compilation, actionable validator error with alternative suggestions, and breathing occupancy exemption (`f_layout/layouts.py`, `f_layout/select.py`, `h_qa/occupancy.py`).
- **addsumtech/slides_maker** (MIT): anti-pick theme validation and candidate-comparison guidance (`theme/select.py`, `f_layout/select.py`).
- **cmudig/draco2** (MIT): visualization encoding constraint and preference rule table (`g_build/chart_rules.py`).
- **owid/etl** (MIT code; Our World in Data data CC BY 4.0) and **tgherzog/wbgapi** (MIT reference; World Bank Indicators API v2 data CC BY 4.0): structured dataset clients (`d_retrieve/datasets.py`).
- **ykuwai/ppt-mcp** (MIT): PowerPoint COM `XlChartType` constants (`renderers/powerpoint_com/constants.py`).
