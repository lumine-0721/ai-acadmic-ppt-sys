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
DEFAULT_CONCISE_MAX_CHARS = 120

_PUNCT_STRIP_RE = re.compile(r"[\s•·\-—–:：,，。.;；!！?？()（）【】\[\]\"'“”‘’]+")

_EIGHT_STEP_ORDER = """\
决策顺序（8 步，照 pptx-from-layouts rules/visual-types.md 映射到核心版式）：
1. 封面页（page_role=cover）→ cover
2. 章节分隔页（page_role=section_divider）→ section_divider
3. 有真实绑定图表/表格/大图且文字极少（≤1 条简短要点且 ≤50 字）→ full_visual
4. 有真实绑定图片/图表/表格/结构图且配有说明要点 → media_text
5. 明确有 3–5 个有序步骤分组（标题以「第一步/阶段一/步骤1/Step 1/Phase 1/1./①」等明显步骤序列开头）且无绑定视觉资产 → timeline；否则 2 个语义分组 → two_column（group_count=2）
6. 明确有 3 个并行语义分组（len(groups)==3）→ three_card（group_count=3）；4 个并行语义分组（len(groups)==4）→ four_card（group_count=4）
7. 单一核心结论/总结页/极简焦点页（无分组、无视觉资产，且总字数不超过 statement 槽位上限）→ statement
8. 其余普通要点页 → bullets"""

_ZH_NUM_MAP: dict[str, int] = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5,
    "A": 1, "B": 2, "C": 3, "D": 4, "E": 5,
}
_ORDERED_STEP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("zh_di", re.compile(r"^第\s*([一二三四五六七八九十\d]+)\s*(?:步|阶段|期|轮|代|章|节|项|环节)")),
    ("zh_phase", re.compile(r"^(?:阶段|步骤|流程|时期|环节|里程碑)\s*([一二三四五六七八九十\dA-Ea-e])(?:\b|[\s:：\-—–、.。)）]|$)")),
    ("en_step", re.compile(r"^(?:step|phase|stage|milestone)\s*(\d+)(?:\b|[\s:：\-—–.)）]|$)", re.I)),
    ("num_prefix", re.compile(r"^(?:(\d{1,2})\s*[.、)）:：\-—–]|[\(（](\d{1,2})[\)）]|([①②③④⑤]))")),
)


def _extract_step_token(heading: str) -> tuple[str, int] | None:
    """Return ``(pattern_kind, ordinal_value)`` if ``heading`` starts with an explicit step marker."""
    h = (heading or "").strip()
    if not h:
        return None
    for kind, pat in _ORDERED_STEP_PATTERNS:
        m = pat.match(h)
        if not m:
            continue
        raw_tok = next((g for g in m.groups() if g is not None), "")
        tok = raw_tok.strip().upper()
        if tok in _ZH_NUM_MAP:
            return (kind, _ZH_NUM_MAP[tok])
        if tok.isascii() and tok.isdigit():
            return (kind, int(tok))
    return None


def is_ordered_step_groups(groups: Sequence[Any]) -> bool:
    """Return True iff ``groups`` has 3..5 entries whose headings form an explicit monotonic step sequence.

    Enforces R3-2 without changing the ``PointGroup`` contract: parallel topical groups
    (e.g. "架构设计" / "性能评估" / "工程落地") return False and are rejected for ``timeline``.
    """
    if not (3 <= len(groups) <= 5):
        return False
    parsed: list[tuple[str, int]] = []
    for g in groups:
        heading = (getattr(g, "heading", None) if not isinstance(g, Mapping) else g.get("heading")) or ""
        tok = _extract_step_token(str(heading))
        if tok is None:
            return False
        parsed.append(tok)
    # Require monotonic strictly increasing ordinals across all groups
    vals = [v for _, v in parsed]
    return all(vals[i] < vals[i + 1] for i in range(len(vals) - 1))

_LS_SYSTEM_PROMPT_TEMPLATE = """\
你是学术演示文稿的版式选择总监（阶段 LS：逐页选版式）。
请严格依据下方核心版式目录（Presenton 格式）为每一页挑选最合适的 `layout_id` 并分配 `slot_map`。

{eight_step}

硬性规则：
1. 每页必须先在心里列出 2-3 个候选版式再做决定（slides_maker），并在 `reasoning` 里写清为何胜过最接近的 `runner_up`（PPTAgent 格式），`runner_up` 必须是目录里的合法 id 且不得等于 `layout_id`。
2. 输出数组长度必须严格等于输入页数，按 `page_id` 顺序一一对应。
3. 角色硬约束：`page_role=cover` 必须选 `cover`；`page_role=section_divider` 必须选 `section_divider`；`page_role=quote_statement` 必须选 `statement`；`page_role=summary` 无绑定视觉时必须选 `statement`（有绑定视觉时仅限 `media_text` / `full_visual`）。
4. 视觉与分组硬约束：有真实绑定视觉资产时，必须选带视觉槽的版式（`cover` / `media_text` / `full_visual`）；无视觉资产时不得选 `media_text` 或 `full_visual`。有分组时，若选分组版式，`group_count` 必须严格等于本页 `groups` 数量。
5. 每个槽位的字数和条数必须严格落在 Schema 声明的 [min, max] 范围内。
6. `slot_map` 里的所有文字只能取自本页的 `title`、`headline`、`key_points` 或 `groups`（允许去掉末尾标点或截取原文子句），绝不允许编造新事实、新数字或外部信息。
7. 精简约束：当输入 `concise=true` 时，每页非标题正文总字数（`slot_map` 中除 `title` 外的全部文字）不得超过 `concise_max_chars`（默认 120 字），优先采用精简表述与留白版式。
8. 整份多样性：当页数 >= 4 时，在硬约束允许的范围内尽量选用不同版式（覆盖全部可实现版式类型并减少相邻重复）。相邻两页仅在内容结构确实相同且有理由时才允许重复。
9. 只输出一个 JSON 数组（或包含 `"pages"` 键的 JSON 对象），每页对象格式：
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
        license_missing: bool = False,
    ) -> dict[str, Any]:
        return {
            "run_id": run_id,
            "layout_method": self.method,
            "theme_id": theme_id,
            "theme_method": theme_method,
            "theme_runner_up": theme_runner_up,
            "runner_up_missing": bool(runner_up_missing),
            "license_missing": bool(license_missing),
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


def _check_pages_visuals_len(pages: Sequence[SlidePage], real_visuals_per_page: Sequence[Sequence[Any]]) -> None:
    if len(pages) != len(real_visuals_per_page):
        raise ValueError(
            f"pages count ({len(pages)}) does not match real_visuals_per_page count ({len(real_visuals_per_page)})"
        )


def _display_title(page: SlidePage) -> str:
    hl = (getattr(page, "headline", None) or "").strip()
    return hl or page.title.strip()


def _normalize_for_grounding(text: str) -> str:
    return _PUNCT_STRIP_RE.sub("", (text or "").casefold())


def _bound_verbatim_text(text: str, max_chars: int) -> str:
    """Return a verbatim substring/clause of ``text`` strictly <= ``max_chars``."""
    s = (text or "").strip()
    if max_chars <= 0 or len(s) <= max_chars:
        return s
    clauses = [c.strip() for c in re.split(r"[，,；;。！？!?]+", s) if c.strip()]
    if clauses and len(clauses[0]) <= max_chars:
        acc = clauses[0]
        for c in clauses[1:]:
            if len(acc) + 1 + len(c) <= max_chars:
                acc = f"{acc}，{c}"
            else:
                break
        return acc
    return s[:max_chars].strip()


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
    clauses = [c.strip() for c in re.split(r"[\n；;。！？!?，,]+", text) if c.strip()]
    if len(clauses) > 1 and all(_normalize_for_grounding(c) in page_norm for c in clauses):
        return True
    return False


def _allowed_layouts_for_role(role: PageRole, *, has_visual: bool = False) -> set[str] | None:
    if role is PageRole.cover:
        return {"cover"}
    if role is PageRole.section_divider:
        return {"section_divider"}
    if role is PageRole.quote_statement:
        return {"statement"}
    if role is PageRole.summary:
        return {"media_text", "full_visual"} if has_visual else {"statement"}
    return None


def _suggest_alternatives(
    page: SlidePage,
    has_visual: bool,
    exclude_id: str,
) -> list[str]:
    groups = list(getattr(page, "groups", ()) or ())
    n_groups = len(groups)
    role = getattr(page, "page_role", None) or PageRole.content
    cands: list[str] = []
    if role is PageRole.cover:
        cands.append("cover")
    elif role is PageRole.section_divider:
        cands.append("section_divider")
    elif role is PageRole.quote_statement:
        cands.append("statement")
    elif role is PageRole.summary:
        cands.extend(["media_text", "full_visual"] if has_visual else ["statement"])
    elif has_visual:
        cands.extend(["media_text", "full_visual"])
    else:
        if is_ordered_step_groups(groups):
            cands.append("timeline")
        if n_groups == 2:
            cands.append("two_column")
        elif n_groups == 3:
            cands.append("three_card")
        elif n_groups == 4:
            cands.append("four_card")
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
    *,
    concise: bool = False,
    concise_max_chars: int = DEFAULT_CONCISE_MAX_CHARS,
    strict_cover_subtitle: bool = False,
) -> dict[str, Any]:
    """Build a deterministic verbatim slot_map from SlidePage fields respecting slot budgets."""
    title_txt = _display_title(page)
    short_title = page.title.strip() or title_txt
    pts = [p.strip() for p in page.key_points if p.strip()]
    groups = list(getattr(page, "groups", ()) or ())
    smap: dict[str, Any] = {}

    group_slots = [s for s in spec.slots if s.kind == "group"]
    n_gslots = len(group_slots)
    group_idx = 0
    non_title_used = 0

    def _fit_items_budget(raw_items: list[str], sl: CatalogSlotSpec) -> list[str]:
        nonlocal non_title_used
        cap = sl.max_chars
        if concise:
            cap = min(cap, max(0, concise_max_chars - non_title_used))
        kept: list[str] = []
        used = 0
        for p in raw_items[: sl.max_items]:
            if used + len(p) <= cap:
                kept.append(p)
                used += len(p)
            elif not kept and cap >= sl.min_chars:
                clipped = _bound_verbatim_text(p, cap)
                if clipped:
                    kept.append(clipped)
                    used += len(clipped)
                break
            else:
                break
        non_title_used += used
        return kept

    for sl in spec.slots:
        if sl.kind == "title":
            cand_t = title_txt if len(title_txt) <= sl.max_chars else (short_title if len(short_title) <= sl.max_chars else _bound_verbatim_text(short_title, sl.max_chars))
            smap[sl.slot_id] = cand_t
        elif sl.kind == "citation":
            continue
        elif sl.kind in VISUAL_SLOT_KINDS:
            if real_visuals:
                vis = real_visuals[0]
                smap[sl.slot_id] = getattr(vis, "asset_id", None) or getattr(vis, "request_id", None) or getattr(vis, "asset_path", "")
        elif sl.kind == "group":
            if group_idx < len(groups):
                g = groups[group_idx]
                h = g.heading.strip()
                g_pts = [p.strip() for p in g.points if p.strip()][: sl.max_items]
                # Keep heading + points within slot max_chars & concise budget
                cap = sl.max_chars
                if concise:
                    per_g = max(20, (concise_max_chars - non_title_used) // max(1, n_gslots - group_idx))
                    cap = min(cap, per_g)
                if len(h) > max(8, cap // 2):
                    h = _bound_verbatim_text(h, max(8, cap // 2))
                rem = max(0, cap - len(h))
                kept_pts: list[str] = []
                for p in g_pts:
                    if sum(len(x) for x in kept_pts) + len(p) <= rem:
                        kept_pts.append(p)
                    elif not kept_pts and rem > 0:
                        kept_pts.append(_bound_verbatim_text(p, rem))
                        break
                non_title_used += len(h) + sum(len(x) for x in kept_pts)
                smap[sl.slot_id] = {"heading": h, "points": kept_pts}
            elif not groups and pts and n_gslots > 0:
                chunk = max(1, (len(pts) + n_gslots - 1) // n_gslots)
                start = group_idx * chunk
                slice_pts = pts[start : start + chunk]
                if slice_pts:
                    smap[sl.slot_id] = {"heading": "", "points": slice_pts[: sl.max_items]}
            group_idx += 1
        elif sl.kind == "items":
            if spec.id == "statement":
                if len(pts) > 1:
                    kept = _fit_items_budget(pts[1 : 1 + sl.max_items], sl)
                    if kept:
                        smap[sl.slot_id] = kept
            else:
                kept = _fit_items_budget(pts, sl)
                if kept:
                    smap[sl.slot_id] = kept
        elif sl.kind == "prose":
            raw_p = (pts[0] if pts else short_title) if spec.id == "statement" else ("；".join(pts[:2]) if pts else "")
            if raw_p and len(raw_p) < sl.min_chars:
                hl_txt = (getattr(page, "headline", None) or "").strip()
                if hl_txt and len(hl_txt) >= sl.min_chars:
                    raw_p = hl_txt
                elif len(short_title) >= sl.min_chars:
                    raw_p = short_title
                elif len(f"{short_title}：{raw_p}") >= sl.min_chars:
                    raw_p = f"{short_title}：{raw_p}"
            if raw_p:
                cap = sl.max_chars
                if concise:
                    cap = min(cap, max(sl.min_chars, concise_max_chars - non_title_used))
                bounded = _bound_verbatim_text(raw_p, cap)
                if bounded:
                    smap[sl.slot_id] = bounded
                    non_title_used += len(bounded)
        elif sl.kind == "line":
            if spec.id == "cover" and len(pts) >= 2 and not concise:
                if not strict_cover_subtitle:
                    kept_sub: list[str] = []
                    used_sub = 0
                    for p in pts[:4]:
                        if used_sub + len(p) <= sl.max_chars:
                            kept_sub.append(p)
                            used_sub += len(p)
                        else:
                            rem_sub = sl.max_chars - used_sub
                            if rem_sub >= 4:
                                clipped = _bound_verbatim_text(p, rem_sub)
                                if clipped:
                                    kept_sub.append(clipped)
                                    used_sub += len(clipped)
                            break
                    if not kept_sub:
                        kept_sub = [_bound_verbatim_text(pts[0], sl.max_chars)]
                    smap[sl.slot_id] = kept_sub
                else:
                    joined = pts[:4]
                    if sum(len(x) for x in joined) <= sl.max_chars and len(joined) <= sl.max_items:
                        smap[sl.slot_id] = joined
                    else:
                        smap[sl.slot_id] = _bound_verbatim_text(pts[0], sl.max_chars)
            elif pts:
                cap = sl.max_chars
                if concise:
                    cap = min(cap, max(0, concise_max_chars - non_title_used))
                bounded = _bound_verbatim_text(pts[0], cap)
                if bounded:
                    smap[sl.slot_id] = bounded
                    non_title_used += len(bounded)
        elif sl.kind == "stat":
            raw_s = pts[0] if pts else short_title
            smap[sl.slot_id] = _bound_verbatim_text(raw_s, sl.max_chars)
    return smap


def _rule_choose_single_page(
    page: SlidePage,
    idx: int,
    n_pages: int,
    real_visuals: Sequence[Any],
    *,
    concise: bool = False,
    catalog: Mapping[str, CatalogLayoutSpec] | None = None,
) -> tuple[str, str, str]:
    """Deterministic 8-step mapping (pptx-from-layouts rules/visual-types.md) -> (layout_id, reasoning, runner_up)."""
    cat = load_catalog() if catalog is None else catalog
    raw_role = getattr(page, "page_role", None)
    role = raw_role or PageRole.content
    groups = list(getattr(page, "groups", ()) or ())
    pts = [p.strip() for p in page.key_points if p.strip()]
    has_vis = bool(real_visuals)
    primary_vis_type = getattr(real_visuals[0], "slot_type", "") if has_vis else ""

    # Step 1: Cover (explicit role=cover, or slide 0 on legacy fixtures without page_role)
    if role is PageRole.cover or (idx == 0 and raw_role is None and n_pages >= 3):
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
    # Step 3: Full visual (chart/table/hero visual with minimal text <= 1 brief takeaway, <= 50 chars)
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
    # Step 5a: Ordered 3..5 step sequence -> timeline
    if is_ordered_step_groups(groups):
        ru = "three_card" if len(groups) == 3 else ("four_card" if len(groups) == 4 else "bullets")
        return (
            "timeline",
            f"规则兜底（步骤5）：B 阶段声明 {len(groups)} 个显式有序步骤分组，严格映射至 timeline（次优 {ru}）。",
            ru,
        )
    # Step 5b: Exactly 2 semantic groups -> two_column
    if len(groups) == 2:
        return (
            "two_column",
            "规则兜底（步骤5）：B 阶段声明 2 个语义分组，严格映射至 two_column（group_count=2，次优 bullets）。",
            "bullets",
        )
    # Step 6a: Exactly 3 parallel semantic groups -> three_card
    if len(groups) == 3:
        return (
            "three_card",
            "规则兜底（步骤6）：B 阶段声明 3 个并行语义分组，严格映射至 three_card（group_count=3，次优 bullets）。",
            "bullets",
        )
    # Step 6b: Exactly 4 parallel semantic groups -> four_card
    if len(groups) == 4:
        return (
            "four_card",
            "规则兜底（步骤6）：B 阶段声明 4 个并行语义分组，严格映射至 four_card（group_count=4，次优 bullets）。",
            "bullets",
        )
    # Step 7: Single focal conclusion / quote_statement / summary / concise page within statement max_chars -> statement
    stmt_max = cat["statement"].max_total_content_chars() if "statement" in cat else 565
    if (
        role in (PageRole.summary, PageRole.quote_statement)
        or (len(pts) <= 2 and total_chars <= stmt_max)
        or (concise and len(pts) <= 3 and total_chars <= min(75, stmt_max))
    ):
        return (
            "statement",
            f"规则兜底（步骤7）：总结或聚焦核心结论页（role={role.value}，{len(pts)} 条/{total_chars} 字），映射至留白节奏 statement（次优 bullets）。",
            "bullets",
        )
    # Step 8: Default structured bullets
    return (
        "bullets",
        f"规则兜底（步骤8）：无绑定视觉且无分组的常规要点页（{len(pts)} 条要点），映射至 bullets（次优 statement）。",
        "statement",
    )


def _candidate_layouts_for_rule_page(
    page: SlidePage,
    idx: int,
    n_pages: int,
    real_visuals: Sequence[Any],
    primary_lid: str,
) -> list[str]:
    """Return ordered structurally eligible catalog layouts for a single page."""
    raw_role = getattr(page, "page_role", None)
    role = raw_role or PageRole.content
    groups = list(getattr(page, "groups", ()) or ())
    has_vis = bool(real_visuals)

    if role is PageRole.cover:
        return ["cover"]
    if role is PageRole.section_divider:
        return ["section_divider"]
    if role is PageRole.quote_statement:
        return ["statement"]
    if role is PageRole.summary:
        return ["media_text", "full_visual"] if has_vis else ["statement"]

    cands: list[str] = [primary_lid]
    if idx == 0 and raw_role is None and n_pages >= 3:
        return ["cover"]
    if has_vis:
        for alt in ("media_text", "full_visual"):
            if alt not in cands:
                cands.append(alt)
        return cands
    if is_ordered_step_groups(groups) and "timeline" not in cands:
        cands.append("timeline")
    if len(groups) == 2 and "two_column" not in cands:
        cands.append("two_column")
    elif len(groups) == 3 and "three_card" not in cands:
        cands.append("three_card")
    elif len(groups) == 4 and "four_card" not in cands:
        cands.append("four_card")
    for alt in ("bullets", "statement"):
        if alt not in cands:
            cands.append(alt)
    return cands


def _validate_single_page_item(
    item: Mapping[str, Any],
    idx: int,
    page: SlidePage,
    visuals: Sequence[Any],
    cat: Mapping[str, CatalogLayoutSpec],
    *,
    concise: bool = False,
    concise_max_chars: int = DEFAULT_CONCISE_MAX_CHARS,
) -> tuple[PageLayoutChoice | None, list[str]]:
    errors: list[str] = []
    if not isinstance(item, Mapping):
        return None, [f"slide[{idx}] ({page.page_id}): entry must be a JSON object"]

    pid = str(item.get("page_id") or "").strip()
    if pid != page.page_id:
        return None, [f"slide[{idx}]: page_id {pid!r} does not match expected {page.page_id!r}"]

    lid = str(item.get("layout_id") or "").strip()
    if lid not in cat:
        alts = _suggest_alternatives(page, bool(visuals), lid)
        return None, [f"{pid}: unknown layout_id {lid!r}; must be in {list(CATALOG_LAYOUT_IDS)} (suggested: {alts})"]

    spec = cat[lid]
    reasoning = str(item.get("reasoning") or "").strip()
    runner_up = str(item.get("runner_up") or "").strip()
    if not reasoning:
        errors.append(f"{pid}: reasoning must be a non-empty comparison explaining why {lid!r} beat runner_up")
    if runner_up not in cat or runner_up == lid:
        errors.append(f"{pid}: runner_up {runner_up!r} must be a valid catalog id different from layout_id {lid!r}")

    # Hard rule: page_role constraint
    raw_role = getattr(page, "page_role", None)
    role = raw_role or PageRole.content
    has_vis = bool(visuals)
    allowed_for_role = _allowed_layouts_for_role(role, has_visual=has_vis)
    if allowed_for_role is not None and lid not in allowed_for_role:
        errors.append(
            f"{pid}: page_role={role.value!r} requires layout in {sorted(allowed_for_role)}, got {lid!r}"
        )

    # Hard rule: visual asset requirement (both directions)
    req_vis_slots = [s for s in spec.visual_slots if s.required]
    if req_vis_slots and not has_vis:
        alts = _suggest_alternatives(page, False, lid)
        errors.append(
            f"{pid}: layout {lid!r} requires a bound visual asset in slot {req_vis_slots[0].slot_id!r}, "
            f"but 0 real visual assets are available (suggested alternatives: {alts})"
        )
    if has_vis and not spec.visual_slots:
        alts = _suggest_alternatives(page, True, lid)
        errors.append(
            f"{pid}: page has {len(visuals)} bound visual asset(s) that must be placed, "
            f"but layout {lid!r} has no visual slot (suggested alternatives: {alts})"
        )

    # Hard rule: group_count / timeline ordered-step constraints must match B's groups
    groups = list(getattr(page, "groups", ()) or ())
    n_groups = len(groups)
    ordered_steps = is_ordered_step_groups(groups)
    if lid == "timeline":
        if not ordered_steps:
            alts = _suggest_alternatives(page, has_vis, lid)
            errors.append(
                f"{pid}: layout 'timeline' requires 3..5 groups with explicit ordered step/phase/ordinal "
                f"headings (got {n_groups} unordered or out-of-range group(s); suggested alternatives: {alts})"
            )
    if spec.group_count is not None and n_groups != spec.group_count:
        alts = _suggest_alternatives(page, has_vis, lid)
        errors.append(
            f"{pid}: layout {lid!r} requires group_count={spec.group_count}, but SlidePlan has {n_groups} group(s) "
            f"(suggested alternatives: {alts})"
        )
    if (
        n_groups in (2, 3, 4)
        and spec.group_count != n_groups
        and not (lid == "timeline" and ordered_steps)
        and not has_vis
        and role is PageRole.content
    ):
        want_lid = {2: "two_column", 3: "three_card", 4: "four_card"}[n_groups]
        want_spec = cat.get(want_lid)
        group_layout_feasible = True
        if want_spec is not None:
            for g_obj, g_sl in zip(groups, want_spec.group_slots):
                g_chars = len(g_obj.heading.strip()) + sum(len(p.strip()) for p in g_obj.points if p.strip())
                if g_chars < g_sl.min_chars:
                    group_layout_feasible = False
                    break
        if group_layout_feasible:
            errors.append(
                f"{pid}: content page has {n_groups} semantic groups without a bound visual; "
                f"must select group_count={n_groups} layout (suggested alternative: [{want_lid!r}])"
            )

    smap = item.get("slot_map")
    if not isinstance(smap, Mapping):
        errors.append(f"{pid}: slot_map must be a JSON object")
        return None, errors

    known_slots = {s.slot_id: s for s in spec.slots}
    unknown_keys = [k for k in smap if k not in known_slots]
    if unknown_keys:
        errors.append(f"{pid}: slot_map has unknown slot key(s) {unknown_keys} for layout {lid!r}")

    page_norm = _page_source_corpus(page)
    non_title_chars = 0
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

        if sl.kind != "title":
            non_title_chars += char_count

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

    if concise and non_title_chars > concise_max_chars:
        errors.append(
            f"{pid}: concise mode enforces non-title slot text <= {concise_max_chars} chars, got {non_title_chars}"
        )

    if errors:
        return None, errors
    return (
        PageLayoutChoice(
            page_id=pid,
            layout_id=lid,
            slot_map=dict(smap),
            reasoning=reasoning,
            runner_up=runner_up,
        ),
        [],
    )


def validate_ls_response(
    raw: Any,
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[Any]],
    *,
    catalog: Mapping[str, CatalogLayoutSpec] | None = None,
    concise: bool = False,
    concise_max_chars: int = DEFAULT_CONCISE_MAX_CHARS,
) -> tuple[list[PageLayoutChoice], list[str]]:
    """Validate LS model output against hard rules ONLY (zero ratios/thresholds).

    Raises ``ValueError`` with actionable slot/budget/actual/alternative details on any hard violation.
    Adjacent duplicate layouts emit warnings rather than hard errors.
    """
    _check_pages_visuals_len(pages, real_visuals_per_page)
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
        choice, page_errs = _validate_single_page_item(
            item,
            idx,
            page,
            visuals,
            cat,
            concise=concise,
            concise_max_chars=concise_max_chars,
        )
        if page_errs:
            errors.extend(page_errs)
            continue
        assert choice is not None
        if choices and choices[-1].layout_id == choice.layout_id:
            warnings.append(
                f"{choice.page_id}: adjacent duplicate layout {choice.layout_id!r} (same as {choices[-1].page_id})"
            )
        choices.append(choice)

    if errors:
        raise ValueError("LS layout selection rejected:\n- " + "\n- ".join(errors))
    return choices, warnings


def rule_select_layouts(
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[Any]],
    *,
    concise: bool = False,
    concise_max_chars: int = DEFAULT_CONCISE_MAX_CHARS,
) -> LayoutSelectionResult:
    """Explicit 8-step deterministic fallback with hard validation and deck-level diversity.

    Invoked ONLY when ``PPTV01_LAYOUT_SELECT=rule`` or ``client is None``. Every emitted page
    is validated through ``validate_ls_response`` so fallback never produces malformed slot maps.
    """
    _check_pages_visuals_len(pages, real_visuals_per_page)
    cat = load_catalog()
    n = len(pages)
    used_layouts: set[str] = set()
    raw_items: list[dict[str, Any]] = []

    for idx, (page, visuals) in enumerate(zip(pages, real_visuals_per_page)):
        primary_lid, primary_reason, primary_ru = _rule_choose_single_page(
            page, idx, n, visuals, concise=concise, catalog=cat
        )
        cands = _candidate_layouts_for_rule_page(page, idx, n, visuals, primary_lid)

        # Evaluate every candidate through the exact same hard validator
        valid_cands: list[tuple[str, dict[str, Any], str, str]] = []
        for cand_lid in cands:
            spec = cat[cand_lid]
            smap = _default_slot_map_for_layout(
                page, spec, visuals, concise=concise, concise_max_chars=concise_max_chars, strict_cover_subtitle=True
            )
            ru = primary_ru if cand_lid == primary_lid else primary_lid
            if ru == cand_lid or ru not in cat:
                ru = next((k for k in CATALOG_LAYOUT_IDS if k != cand_lid), "bullets")
            reason = (
                primary_reason
                if cand_lid == primary_lid
                else f"规则兜底（校验/多样性均衡）：在合格候选中选用 {cand_lid}（优于次优 {ru}），避免整份退化为单一重复版式。"
            )
            probe = {
                "page_id": page.page_id,
                "layout_id": cand_lid,
                "slot_map": smap,
                "reasoning": reason,
                "runner_up": ru,
            }
            ch, errs = _validate_single_page_item(
                probe, idx, page, visuals, cat, concise=concise, concise_max_chars=concise_max_chars
            )
            if ch is not None and not errs:
                valid_cands.append((cand_lid, smap, reason, ru))

        if not valid_cands:
            # Last resort: check every catalog layout so fallback still satisfies hard validator
            for cand_lid in CATALOG_LAYOUT_IDS:
                if cand_lid in cands:
                    continue
                spec = cat[cand_lid]
                smap = _default_slot_map_for_layout(
                    page, spec, visuals, concise=concise, concise_max_chars=concise_max_chars, strict_cover_subtitle=True
                )
                ru = next((k for k in CATALOG_LAYOUT_IDS if k != cand_lid), "bullets")
                reason = f"规则兜底（合法候选回退）：原首选未通过硬校验，改选合格版式 {cand_lid}（次优 {ru}）。"
                probe = {
                    "page_id": page.page_id,
                    "layout_id": cand_lid,
                    "slot_map": smap,
                    "reasoning": reason,
                    "runner_up": ru,
                }
                ch, errs = _validate_single_page_item(
                    probe, idx, page, visuals, cat, concise=concise, concise_max_chars=concise_max_chars
                )
                if ch is not None and not errs:
                    valid_cands.append((cand_lid, smap, reason, ru))
                    break

        if not valid_cands:
            # Should be unreachable for well-formed pages, raise loudly rather than emit invalid output
            raise ValueError(f"{page.page_id}: rule_select_layouts found no catalog layout passing hard validation")

        chosen = valid_cands[0]
        prev_lid = raw_items[-1]["layout_id"] if raw_items else None
        if n >= 4 and len(valid_cands) > 1:
            # Prefer a validated layout not yet used in this deck once the primary is already represented;
            # only break an adjacent duplicate with a non-breathing layout so multi-bullet content pages
            # are not artificially flipped into breathing statement slides once distinctness is satisfied.
            unused_alts = [c for c in valid_cands[1:] if c[0] not in used_layouts]
            if chosen[0] in used_layouts and unused_alts:
                chosen = unused_alts[0]
            elif prev_lid == chosen[0]:
                non_adj = [c for c in valid_cands[1:] if c[0] != prev_lid and cat[c[0]].rhythm != "breathing"]
                if non_adj:
                    chosen = non_adj[0]

        lid, smap, reason, ru = chosen
        used_layouts.add(lid)
        raw_items.append(
            {
                "page_id": page.page_id,
                "layout_id": lid,
                "slot_map": smap,
                "reasoning": reason,
                "runner_up": ru,
            }
        )

    # Full deck validation pass: guarantees rule_fallback satisfies exact same contract as LLM output
    choices, warnings = validate_ls_response(
        raw_items,
        pages,
        real_visuals_per_page,
        catalog=cat,
        concise=concise,
        concise_max_chars=concise_max_chars,
    )
    return LayoutSelectionResult(method="rule_fallback", choices=tuple(choices), warnings=tuple(warnings))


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
    concise_max_chars: int = DEFAULT_CONCISE_MAX_CHARS,
    env: Mapping[str, str] | None = None,
) -> LayoutSelectionResult:
    """Select layouts via Stage LS (LLM/agent) or explicit 8-step rule_fallback.

    Fallback runs ONLY when ``PPTV01_LAYOUT_SELECT=rule`` or ``client is None``.
    When ``client`` is supplied and ``PPTV01_LAYOUT_SELECT`` is not ``rule``, never silently falls back.
    """
    _check_pages_visuals_len(pages, real_visuals_per_page)
    eff_env = os.environ if env is None else env
    mode = eff_env.get(ENV_LAYOUT_SELECT, "").strip().lower()
    if client is None or mode == "rule":
        return rule_select_layouts(
            pages, real_visuals_per_page, concise=concise, concise_max_chars=concise_max_chars
        )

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
        "concise_max_chars": concise_max_chars if concise else None,
        "page_count": len(pages),
        "pages": pages_payload,
        "scaffold": [
            {"page_id": p.page_id, "layout_id": "", "slot_map": {}, "reasoning": "", "runner_up": ""}
            for p in pages
        ],
    }

    validated_holder: dict[str, Any] = {}

    def _validate(raw: Any) -> Any:
        choices, warnings = validate_ls_response(
            raw,
            pages,
            real_visuals_per_page,
            catalog=cat,
            concise=concise,
            concise_max_chars=concise_max_chars,
        )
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
