# Adapted from:
#   - presenton/presenton (Apache-2.0): generate_presentation_structure.py & get_dynamic_models.py
#   - icip-cas/PPTAgent (MIT): roles/layout_selector.yaml (candidate-comparison reasoning + runner_up)
#   - tristan-mcinnis/pptx-from-layouts-skill (MIT): rules/visual-types.md (8-step decision order) & rules/columns.md
#   - SlideSpeak/slide-design-skill (MIT): binding LLM layout selection + actionable validator errors with alternatives
#   - addsumtech/slides_maker (MIT): form-selection.md (list 2-3 candidates before picking)
"""Stage F Layout Selection (LS): LLM/agent per-slide layout selector with hard validation and explicit rule fallback."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from pptv01.contracts import PageRole, SlidePage
from pptv01.llm import AgentClient, ChatClient, LLMOutputError, complete_json

from .catalog import (
    CATALOG_LAYOUT_IDS,
    CatalogLayoutSpec,
    CatalogSlotSpec,
    VISUAL_SLOT_KINDS,
    format_catalog_for_prompt,
    load_catalog,
)

ENV_LAYOUT_SELECT = "PPTV01_LAYOUT_SELECT"
LAYOUT_SELECTION_ARTIFACT = "layout_selection.json"

_PUNCT_STRIP_RE = re.compile(r"[\s•·\-—–:：,，。.;；!！?？()（）【】\[\]\"'“”‘’]+")

_EIGHT_STEP_ORDER = """\
决策顺序（8 步，照 pptx-from-layouts rules/visual-types.md 映射到 8 个核心版式）：
1. 封面页（page_role=cover）→ cover
2. 章节分隔页（page_role=section）→ section_divider
3. 有真实绑定图表/表格/大图且文字极少（≤2 条简短要点）→ full_visual
4. 有真实绑定图片/图表/表格/结构图且配有说明要点 → media_text
5. 明确有 2 个语义分组（len(groups)==2）且无必须独占主槽的视觉资产 → two_column（group_count=2）
6. 明确有 3 个并行语义分组（len(groups)==3）且无必须独占主槽的视觉资产 → three_card（group_count=3）
7. 单一核心结论/总结页/极简焦点页（无分组、无视觉资产、1-2 条要点）→ statement
8. 其余普通要点/顺序步骤页 → bullets"""

_LS_SYSTEM_PROMPT_TEMPLATE = """\
你是学术演示文稿的版式选择总监（阶段 LS：逐页选版式）。
请严格依据下方 8 个核心版式目录（Presenton 格式）为每一页挑选最合适的 `layout_id` 并分配 `slot_map`。

{eight_step}

硬性规则：
1. 每页必须先在心里列出 2-3 个候选版式再做决定（slides_maker），并在 `reasoning` 里写清为何胜过最接近的 `runner_up`（PPTAgent 格式），`runner_up` 必须是目录里的合法 id 且不得等于 `layout_id`。
2. 输出数组长度必须严格等于输入页数，按 `page_id` 顺序一一对应。
3. 有分组时，若选分组版式，`group_count` 必须严格等于本页 `groups` 数量（2 组用 `two_column`，3 组用 `three_card`）；无视觉资产时不得选 `media_text` 或 `full_visual`。
4. 每个槽位的字数和条数必须严格落在 Schema 声明的 [min, max] 范围内。
5. `slot_map` 里的所有文字只能取自本页的 `title`、`headline`、`key_points` 或 `groups`（允许去掉末尾标点或截取原文子句），绝不允许编造新事实、新数字或外部信息。
6. 相邻两页尽量避免重复版式，但内容结构确实相同且有理由时允许重复。
7. 只输出一个 JSON 数组（或包含 `"pages"` 键的 JSON 对象），每页对象格式：
   {{"page_id": "S001", "layout_id": "...", "slot_map": {{...}}, "reasoning": "...", "runner_up": "..."}}

--- 版式目录 ---
{catalog_text}
"""


@dataclass(frozen=True)
class PageLayoutChoice:
    page_id: str
    layout_id: str
    slot_map: dict[str, Any]
    reasoning: str
    runner_up: str


@dataclass(frozen=True)
class LayoutSelectionResult:
    method: str  # "agent" | "llm" | "rule_fallback"
    choices: tuple[PageLayoutChoice, ...]
    warnings: tuple[str, ...] = ()
    attempts: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def by_page_id(self) -> dict[str, PageLayoutChoice]:
        return {c.page_id: c for c in self.choices}

    def to_artifact_dict(
        self,
        *,
        run_id: str,
        theme_id: str,
        theme_method: str,
        theme_runner_up: str | None = None,
        runner_up_missing: bool = False,
    ) -> dict[str, Any]:
        return {
            "run_id": run_id,
            "layout_method": self.method,
            "theme_id": theme_id,
            "theme_method": theme_method,
            "theme_runner_up": theme_runner_up,
            "runner_up_missing": bool(runner_up_missing),
            "warnings": list(self.warnings),
            "pages": [
                {
                    "page_id": c.page_id,
                    "layout_id": c.layout_id,
                    "slot_map": c.slot_map,
                    "reasoning": c.reasoning,
                    "runner_up": c.runner_up,
                }
                for c in self.choices
            ],
        }


def _display_title(page: SlidePage) -> str:
    hl = (getattr(page, "headline", None) or "").strip()
    return hl or page.title.strip()


def _normalize_for_grounding(text: str) -> str:
    return _PUNCT_STRIP_RE.sub("", (text or "").casefold())


def _extract_slot_texts(val: Any, kind: str) -> tuple[list[str], int]:
    """Return ``(items, total_chars)`` for a slot_map entry."""
    if val is None:
        return [], 0
    if kind == "group":
        if isinstance(val, Mapping):
            heading = str(val.get("heading") or "").strip()
            raw_pts = val.get("points")
            pts = [str(p).strip() for p in raw_pts if str(p).strip()] if isinstance(raw_pts, list) else []
            combined = ([heading] if heading else []) + pts
            total_chars = sum(len(x) for x in combined)
            return pts, total_chars
        if isinstance(val, list):
            items = [str(x).strip() for x in val if str(x).strip()]
            return items, sum(len(x) for x in items)
        s = str(val).strip()
        lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
        return lines, sum(len(x) for x in lines)
    if kind == "items":
        if isinstance(val, list):
            items = [str(x).strip() for x in val if str(x).strip()]
            return items, sum(len(x) for x in items)
        s = str(val).strip()
        lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
        return lines, sum(len(x) for x in lines)
    if isinstance(val, list):
        items = [str(x).strip() for x in val if str(x).strip()]
        return items, sum(len(x) for x in items)
    s = str(val).strip()
    return ([s] if s else []), len(s)


def _page_source_corpus(page: SlidePage) -> str:
    parts: list[str] = [page.title]
    hl = (getattr(page, "headline", None) or "").strip()
    if hl:
        parts.append(hl)
    parts.extend(page.key_points)
    for grp in getattr(page, "groups", ()) or ():
        parts.append(grp.heading)
        parts.extend(grp.points)
    return _normalize_for_grounding("".join(parts))


def _is_grounded_in_page(text: str, page_norm: str) -> bool:
    norm = _normalize_for_grounding(text)
    if not norm:
        return True
    if norm in page_norm:
        return True
    # Allow multi-clause selections composed from verbatim fragments of key_points / groups
    clauses = [c.strip() for c in re.split(r"[\n；;。！？!?]+", text) if c.strip()]
    if len(clauses) > 1 and all(_normalize_for_grounding(c) in page_norm for c in clauses):
        return True
    return False


def _suggest_alternatives(
    page: SlidePage,
    has_visual: bool,
    exclude_id: str,
) -> list[str]:
    n_groups = len(getattr(page, "groups", ()) or ())
    role = getattr(page, "page_role", None) or PageRole.content
    cands: list[str] = []
    if role is PageRole.cover:
        cands.extend(["cover", "statement"])
    elif role is PageRole.section_divider:
        cands.extend(["section_divider", "statement"])
    elif role is PageRole.quote_statement:
        cands.extend(["statement", "bullets"])
    if has_visual:
        cands.extend(["media_text", "full_visual"])
    if n_groups == 2:
        cands.append("two_column")
    elif n_groups == 3:
        cands.append("three_card")
    cands.extend(["bullets", "statement"])
    out: list[str] = []
    for lid in cands:
        if lid != exclude_id and lid not in out:
            out.append(lid)
    return out[:3]


def _default_slot_map_for_layout(
    page: SlidePage,
    spec: CatalogLayoutSpec,
    real_visuals: Sequence[Any],
) -> dict[str, Any]:
    """Build a deterministic verbatim slot_map from SlidePage fields for a given catalog spec."""
    title_txt = _display_title(page)
    pts = [p.strip() for p in page.key_points if p.strip()]
    groups = list(getattr(page, "groups", ()) or ())
    smap: dict[str, Any] = {}

    group_slots = [s for s in spec.slots if s.kind == "group"]
    n_gslots = len(group_slots)
    group_idx = 0
    for sl in spec.slots:
        if sl.kind == "title":
            smap[sl.slot_id] = title_txt
        elif sl.kind == "citation":
            continue
        elif sl.kind in VISUAL_SLOT_KINDS:
            if real_visuals:
                vis = real_visuals[0]
                smap[sl.slot_id] = getattr(vis, "asset_id", None) or getattr(vis, "request_id", None) or getattr(vis, "asset_path", "")
        elif sl.kind == "group":
            if group_idx < len(groups):
                g = groups[group_idx]
                smap[sl.slot_id] = {"heading": g.heading.strip(), "points": [p.strip() for p in g.points if p.strip()][: sl.max_items]}
            elif not groups and pts and n_gslots > 0:
                # Partition flat key_points evenly when direct build_layout_elements() caller omitted groups
                chunk = max(1, (len(pts) + n_gslots - 1) // n_gslots)
                start = group_idx * chunk
                slice_pts = pts[start : start + chunk]
                if slice_pts:
                    smap[sl.slot_id] = {"heading": "", "points": slice_pts[: sl.max_items]}
            group_idx += 1
        elif sl.kind == "items":
            if spec.id == "statement":
                smap[sl.slot_id] = pts[1 : 1 + sl.max_items] if len(pts) > 1 else []
            else:
                smap[sl.slot_id] = pts[: sl.max_items]
        elif sl.kind == "prose":
            if spec.id == "statement":
                smap[sl.slot_id] = pts[0] if pts else title_txt
            elif pts:
                smap[sl.slot_id] = "；".join(pts[:2])
        elif sl.kind == "line":
            if spec.id == "cover" and len(pts) >= 2:
                smap[sl.slot_id] = pts[:4]
            elif pts:
                smap[sl.slot_id] = pts[0]
        elif sl.kind == "stat":
            smap[sl.slot_id] = pts[0] if pts else title_txt
    return smap


def _rule_choose_single_page(
    page: SlidePage,
    idx: int,
    n_pages: int,
    real_visuals: Sequence[Any],
    *,
    concise: bool = False,
) -> tuple[str, str, str]:
    """Deterministic 8-step mapping (pptx-from-layouts rules/visual-types.md) -> (layout_id, reasoning, runner_up)."""
    role = getattr(page, "page_role", None) or PageRole.content
    groups = list(getattr(page, "groups", ()) or ())
    pts = [p.strip() for p in page.key_points if p.strip()]
    has_vis = bool(real_visuals)
    primary_vis_type = getattr(real_visuals[0], "slot_type", "") if has_vis else ""

    # Step 1: Cover (explicit role=cover, or slide 0 on legacy fixtures without page_role)
    if role is PageRole.cover or (idx == 0 and getattr(page, "page_role", None) is None and n_pages >= 3):
        return (
            "cover",
            "规则兜底（步骤1）：page_role=cover 映射至封面版式 cover（次优 section_divider）。",
            "section_divider",
        )
    # Step 2: Section divider
    if role is PageRole.section_divider:
        return (
            "section_divider",
            "规则兜底（步骤2）：page_role=section_divider 映射至章节分隔版式 section_divider（次优 statement）。",
            "statement",
        )
    # Step 3: Full visual (chart/table/hero visual with minimal text <= 1 brief takeaway)
    total_chars = sum(len(p) for p in pts)
    if has_vis and (
        (primary_vis_type in {"chart", "table"} and len(pts) <= 1)
        or (len(pts) <= 1 and total_chars <= 50)
    ):
        return (
            "full_visual",
            f"规则兜底（步骤3）：存在真实绑定视觉资产（{primary_vis_type or 'visual'}）且配文精简（{len(pts)} 条/{total_chars} 字），映射至 full_visual（次优 media_text）。",
            "media_text",
        )
    # Step 4: Media + text split
    if has_vis:
        return (
            "media_text",
            f"规则兜底（步骤4）：存在真实绑定视觉资产（{primary_vis_type or 'visual'}）并配 {len(pts)} 条要点，映射至 media_text（次优 full_visual）。",
            "full_visual",
        )
    # Step 5: Exactly 2 semantic groups -> two_column
    if len(groups) == 2:
        return (
            "two_column",
            "规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 two_column（group_count=2，次优 bullets）。",
            "bullets",
        )
    # Step 6: Exactly 3 semantic groups -> three_card
    if len(groups) == 3:
        return (
            "three_card",
            "规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 three_card（group_count=3，次优 bullets）。",
            "bullets",
        )
    # Step 7: Single focal conclusion / quote_statement / summary / ultra-concise page -> statement
    if role in (PageRole.summary, PageRole.quote_statement) or len(pts) <= 2 or (concise and len(pts) <= 3 and total_chars <= 75):
        return (
            "statement",
            f"规则兜底（步骤7）：总结或聚焦核心结论页（role={role.value}，{len(pts)} 条要点），映射至留白节奏 statement（次优 bullets）。",
            "bullets",
        )
    # Step 8: Default structured bullets
    return (
        "bullets",
        f"规则兜底（步骤8）：无绑定视觉且无 2/3 分组的常规要点页（{len(pts)} 条要点），映射至 bullets（次优 statement）。",
        "statement",
    )


def rule_select_layouts(
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[Any]],
    *,
    concise: bool = False,
) -> LayoutSelectionResult:
    """Explicit 8-step deterministic fallback (invoked ONLY when PPTV01_LAYOUT_SELECT=rule or client is None)."""
    cat = load_catalog()
    choices: list[PageLayoutChoice] = []
    warnings: list[str] = []
    n = len(pages)
    for idx, (page, visuals) in enumerate(zip(pages, real_visuals_per_page)):
        lid, reasoning, runner_up = _rule_choose_single_page(page, idx, n, visuals, concise=concise)
        spec = cat[lid]
        smap = _default_slot_map_for_layout(page, spec, visuals)
        if choices and choices[-1].layout_id == lid:
            warnings.append(f"{page.page_id}: adjacent duplicate layout {lid!r} (same as {choices[-1].page_id})")
        choices.append(
            PageLayoutChoice(
                page_id=page.page_id,
                layout_id=lid,
                slot_map=smap,
                reasoning=reasoning,
                runner_up=runner_up,
            )
        )
    return LayoutSelectionResult(method="rule_fallback", choices=tuple(choices), warnings=tuple(warnings))


def validate_ls_response(
    raw: Any,
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[Any]],
    *,
    catalog: Mapping[str, CatalogLayoutSpec] | None = None,
) -> tuple[list[PageLayoutChoice], list[str]]:
    """Validate LS model output against hard rules ONLY (zero ratios/thresholds).

    Raises ``ValueError`` with actionable slot/budget/actual/alternative details on any hard violation.
    Adjacent duplicate layouts emit warnings rather than hard errors.
    """
    cat = load_catalog() if catalog is None else catalog
    items_raw = raw.get("pages") if isinstance(raw, Mapping) and "pages" in raw else raw
    if not isinstance(items_raw, list):
        raise ValueError("LS output must be a JSON array (or object with 'pages' array)")
    if len(items_raw) != len(pages):
        raise ValueError(f"LS output length {len(items_raw)} does not equal slide count {len(pages)}")

    errors: list[str] = []
    warnings: list[str] = []
    choices: list[PageLayoutChoice] = []

    for idx, (item, page, visuals) in enumerate(zip(items_raw, pages, real_visuals_per_page)):
        if not isinstance(item, Mapping):
            errors.append(f"slide[{idx}] ({page.page_id}): entry must be a JSON object")
            continue

        pid = str(item.get("page_id") or "").strip()
        if pid != page.page_id:
            errors.append(f"slide[{idx}]: page_id {pid!r} does not match expected {page.page_id!r}")
            continue

        lid = str(item.get("layout_id") or "").strip()
        if lid not in cat:
            alts = _suggest_alternatives(page, bool(visuals), lid)
            errors.append(f"{pid}: unknown layout_id {lid!r}; must be in {list(CATALOG_LAYOUT_IDS)} (suggested: {alts})")
            continue

        spec = cat[lid]
        reasoning = str(item.get("reasoning") or "").strip()
        runner_up = str(item.get("runner_up") or "").strip()
        if not reasoning:
            errors.append(f"{pid}: reasoning must be a non-empty comparison explaining why {lid!r} beat runner_up")
        if runner_up not in cat or runner_up == lid:
            errors.append(f"{pid}: runner_up {runner_up!r} must be a valid catalog id different from layout_id {lid!r}")

        # Hard rule: visual asset requirement
        has_vis = bool(visuals)
        req_vis_slots = [s for s in spec.visual_slots if s.required]
        if req_vis_slots and not has_vis:
            alts = _suggest_alternatives(page, False, lid)
            errors.append(
                f"{pid}: layout {lid!r} requires a bound visual asset in slot {req_vis_slots[0].slot_id!r}, "
                f"but 0 real visual assets are available (suggested alternatives: {alts})"
            )

        # Hard rule: group_count must match B's group count
        groups = list(getattr(page, "groups", ()) or ())
        n_groups = len(groups)
        if spec.group_count is not None and n_groups != spec.group_count:
            alts = _suggest_alternatives(page, has_vis, lid)
            errors.append(
                f"{pid}: layout {lid!r} requires group_count={spec.group_count}, but SlidePlan has {n_groups} group(s) "
                f"(suggested alternatives: {alts})"
            )
        if n_groups in (2, 3) and spec.group_count != n_groups and not has_vis and page.page_role is PageRole.content:
            want_lid = "two_column" if n_groups == 2 else "three_card"
            errors.append(
                f"{pid}: content page has {n_groups} semantic groups without a bound visual; "
                f"must select group_count={n_groups} layout (suggested alternative: [{want_lid!r}])"
            )

        smap = item.get("slot_map")
        if not isinstance(smap, Mapping):
            errors.append(f"{pid}: slot_map must be a JSON object")
            continue

        known_slots = {s.slot_id: s for s in spec.slots}
        unknown_keys = [k for k in smap if k not in known_slots]
        if unknown_keys:
            errors.append(f"{pid}: slot_map has unknown slot key(s) {unknown_keys} for layout {lid!r}")

        page_norm = _page_source_corpus(page)
        for sl in spec.slots:
            if sl.kind == "citation":
                continue
            val = smap.get(sl.slot_id)
            if sl.kind in VISUAL_SLOT_KINDS:
                continue

            slot_items, char_count = _extract_slot_texts(val, sl.kind)
            item_count = len(slot_items)
            if sl.required and (char_count == 0 or item_count == 0):
                alts = _suggest_alternatives(page, has_vis, lid)
                errors.append(
                    f"{pid}.{sl.slot_id}: required slot is empty "
                    f"(budget chars=[{sl.min_chars}..{sl.max_chars}], items=[{sl.min_items}..{sl.max_items}]; "
                    f"suggested alternatives: {alts})"
                )
                continue

            if char_count > 0:
                if char_count < sl.min_chars or char_count > sl.max_chars:
                    alts = _suggest_alternatives(page, has_vis, lid)
                    errors.append(
                        f"{pid}.{sl.slot_id}: char count {char_count} outside budget [{sl.min_chars}..{sl.max_chars}] "
                        f"for layout {lid!r} (suggested alternatives: {alts})"
                    )
                if item_count < sl.min_items or item_count > sl.max_items:
                    alts = _suggest_alternatives(page, has_vis, lid)
                    errors.append(
                        f"{pid}.{sl.slot_id}: item count {item_count} outside budget [{sl.min_items}..{sl.max_items}] "
                        f"for layout {lid!r} (suggested alternatives: {alts})"
                    )

                # Anti-fabrication: all text in slot_map must come from page's title/headline/key_points/groups
                check_strings: list[str] = []
                if sl.kind == "group" and isinstance(val, Mapping):
                    h = str(val.get("heading") or "").strip()
                    if h:
                        check_strings.append(h)
                check_strings.extend(slot_items)
                for txt in check_strings:
                    if not _is_grounded_in_page(txt, page_norm):
                        errors.append(
                            f"{pid}.{sl.slot_id}: text {txt!r} is not grounded in SlidePlan title/headline/key_points/groups (no fabrication)"
                        )

        if choices and choices[-1].layout_id == lid:
            warnings.append(f"{pid}: adjacent duplicate layout {lid!r} (same as {choices[-1].page_id})")

        choices.append(
            PageLayoutChoice(
                page_id=pid,
                layout_id=lid,
                slot_map=dict(smap),
                reasoning=reasoning,
                runner_up=runner_up,
            )
        )

    if errors:
        raise ValueError("LS layout selection rejected:\n- " + "\n- ".join(errors))
    return choices, warnings


def _write_ls_trace(run_dir: Path, attempts: Sequence[Mapping[str, Any]], model_id: str) -> None:
    trace_dir = Path(run_dir) / "llm_trace"
    trace_dir.mkdir(parents=True, exist_ok=True)
    (trace_dir / "LS.json").write_text(
        json.dumps({"stage": "LS", "model_id": model_id, "attempts": list(attempts)}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def select_deck_layouts_ls(
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[Any]],
    *,
    run_dir: Path | None = None,
    client: ChatClient | Any | None = None,
    concise: bool = False,
    env: Mapping[str, str] | None = None,
) -> LayoutSelectionResult:
    """Select layouts via Stage LS (LLM/agent) or explicit 8-step rule_fallback.

    Fallback runs ONLY when ``PPTV01_LAYOUT_SELECT=rule`` or ``client is None``.
    When ``client`` is supplied and ``PPTV01_LAYOUT_SELECT`` is not ``rule``, never silently falls back.
    """
    eff_env = os.environ if env is None else env
    mode = eff_env.get(ENV_LAYOUT_SELECT, "").strip().lower()
    if client is None or mode == "rule":
        return rule_select_layouts(pages, real_visuals_per_page, concise=concise)

    cat = load_catalog()
    system_prompt = _LS_SYSTEM_PROMPT_TEMPLATE.format(
        eight_step=_EIGHT_STEP_ORDER,
        catalog_text=format_catalog_for_prompt(cat, with_schema=True),
    )
    pages_payload = []
    for p, visuals in zip(pages, real_visuals_per_page):
        pages_payload.append(
            {
                "page_id": p.page_id,
                "page_role": (getattr(p, "page_role", None) or PageRole.content).value,
                "title": p.title,
                "headline": (getattr(p, "headline", None) or "").strip(),
                "groups": [
                    {"heading": g.heading, "points": list(g.points)}
                    for g in (getattr(p, "groups", ()) or ())
                ],
                "key_points": list(p.key_points),
                "available_visuals": [
                    {
                        "slot_type": getattr(v, "slot_type", "image"),
                        "asset_id": getattr(v, "asset_id", None),
                        "request_id": getattr(v, "request_id", None),
                        "label": getattr(v, "label", ""),
                    }
                    for v in visuals
                ],
            }
        )
    user_payload = {
        "concise": concise,
        "page_count": len(pages),
        "pages": pages_payload,
        "scaffold": [
            {"page_id": p.page_id, "layout_id": "", "slot_map": {}, "reasoning": "", "runner_up": ""}
            for p in pages
        ],
    }

    validated_holder: dict[str, Any] = {}

    def _validate(raw: Any) -> Any:
        choices, warnings = validate_ls_response(raw, pages, real_visuals_per_page, catalog=cat)
        validated_holder["choices"] = choices
        validated_holder["warnings"] = warnings
        return raw

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, indent=2)},
    ]
    if hasattr(client, "set_stage"):
        client.set_stage("LS")

    try:
        res = complete_json(client, messages, _validate)
    except LLMOutputError as exc:
        if run_dir is not None and getattr(exc, "attempts", None):
            _write_ls_trace(run_dir, exc.attempts, getattr(client, "model_id", "unknown"))
        raise

    if run_dir is not None:
        _write_ls_trace(run_dir, res.attempts, getattr(client, "model_id", "unknown"))

    desc = client.describe() if hasattr(client, "describe") else {}
    method = "agent" if (isinstance(client, AgentClient) or desc.get("backend") == "agent") else "llm"
    return LayoutSelectionResult(
        method=method,
        choices=tuple(validated_holder["choices"]),
        warnings=tuple(validated_holder["warnings"]),
        attempts=tuple(res.attempts),
    )
