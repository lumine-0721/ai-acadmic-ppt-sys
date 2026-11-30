# Adapted from:
#   - presenton/presenton (Apache-2.0): declarative catalog-driven slide layout registry
#   - hugohe3/ppt-master (MIT): slot bounds as upper capacity, never stretch sparse content
#   - SlideSpeak/slide-design-skill (MIT): Bounded Intrinsic Content Island & equal-row group compilation
"""Data-driven generic layout compiler (`compile_layout`) and theme-skeleton decoration (Stage F, J1c)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from pptv01.contracts import (
    CANVAS_H_IN,
    CANVAS_W_IN,
    DesignElement,
    ElementKind,
    PageDesignEntry,
    PageRole,
    ProductionPlan,
    SlidePage,
)
from pptv01.theme import ACADEMIC_DEFAULT_THEME, DEFAULT_THEME_ID, ThemeTokens

from .capacity import estimate_text_height_in, fit_text_to_box, get_layout_capacity, wrap_mixed_text
from .catalog import (
    CATALOG_LAYOUT_IDS,
    CATALOG_LEGACY_ALIASES,
    CatalogLayoutSpec,
    CatalogSlotSpec,
    VISUAL_SLOT_KINDS,
    get_catalog_layout,
)
from .validate import MIN_FONT_PT

CANONICAL_LAYOUT_IDS: tuple[str, ...] = CATALOG_LAYOUT_IDS
LEGACY_LAYOUT_ID = "header-bullets-box"

LAYOUT_ALIASES: dict[str, str] = {
    **CATALOG_LEGACY_ALIASES,
    "header-bullets-box": "header-bullets-box",
    "split_text_left": "header-bullets-box",
    "split_visual_left": "header-bullets-box",
    "top_points_multi_visual": "header-bullets-box",
    "clean_text_focus": "header-bullets-box",
}

GRID_MARGIN_X = 0.65
GRID_USABLE_W = 12.03
GRID_RIGHT_X = round(GRID_MARGIN_X + GRID_USABLE_W, 3)
GRID_GUTTER = 0.43
SPLIT_VIS_W = 5.95
SPLIT_TEXT_W = round(GRID_USABLE_W - SPLIT_VIS_W - GRID_GUTTER, 3)
MAX_PLACEHOLDER_AREA_RATIO = 0.15

_SOURCE_REF_INLINE_RE = re.compile(r"\[[RA]\d{3}\]|DOI:\S+", re.I)
_COMPARISON_RE = re.compile(r"对比|比较|差异|优劣|两类|两种|vs\.?|compare|contrast|pros|cons", re.I)
_TIMELINE_RE = re.compile(r"流程|步骤|阶段|演变|时间线|演进|过程|workflow|process|timeline|phase|stage|step", re.I)
_STEP_MARKER_RE = re.compile(r"^(?:\d+[.)、]|第[一二三四五六七八九十\d]+[步阶条项]|步骤|阶段|首先|其次|最后|step\s*\d+)", re.I)


def display_title(page: SlidePage) -> str:
    """Prefer assertive conclusion-sentence ``headline`` when present, falling back to ``page.title``."""
    hl = (getattr(page, "headline", None) or "").strip()
    return hl or page.title


def normalize_layout_id(raw: str | None) -> str:
    val = (raw or "").strip().lower()
    if not val:
        return ""
    if val in CATALOG_LAYOUT_IDS:
        return val
    return LAYOUT_ALIASES.get(val, val)


def slide_content_area_in2(canvas_w_in: float = CANVAS_W_IN, canvas_h_in: float = CANVAS_H_IN) -> float:
    """Usable slide content area in sq in (shared by Stage F, Stage H QA, and hard gates)."""
    usable_w = max(1.0, float(canvas_w_in) - 2.0 * GRID_MARGIN_X)
    usable_h = max(1.0, float(canvas_h_in) - 1.50)
    return usable_w * usable_h


@dataclass
class SlotItem:
    slot_type: str  # "image" | "chart" | "table" | "diagram_json" | "placeholder"
    asset_id: str | None
    request_id: str | None
    asset_path: str | None
    label: str
    width_px: int | None = None
    height_px: int | None = None
    attribution: str = ""

    @property
    def aspect_ratio(self) -> float | None:
        if self.width_px and self.height_px and self.width_px > 0 and self.height_px > 0:
            return self.width_px / self.height_px
        return None


def has_sourced_numeric_fact(
    page: SlidePage,
    citations: Sequence[str] = (),
    real_visuals: Sequence[SlotItem] = (),
    research_claims: Sequence[Any] = (),
) -> bool:
    """Return True when the slide carries a chart/table or a sourced numeric fact."""
    if any(v.slot_type in ("chart", "table") for v in real_visuals):
        return True
    pts = [p.strip() for p in page.key_points if p.strip()]
    numeric_pts = [re.sub(r"^\d+[.)、]\s*", "", p).strip() for p in pts]
    numeric_pts = [p for p in numeric_pts if re.search(r"\d", p)]
    if not numeric_pts:
        return False
    if citations or any(_SOURCE_REF_INLINE_RE.search(p) for p in numeric_pts):
        return True
    for claim in research_claims:
        refs = getattr(claim, "source_refs", None) if not isinstance(claim, dict) else claim.get("source_refs")
        if not refs:
            continue
        ctext = (getattr(claim, "claim", None) if not isinstance(claim, dict) else claim.get("claim")) or ""
        claim_nums = set(re.findall(r"\d+(?:\.\d+)?", ctext))
        for np_txt in numeric_pts:
            if set(re.findall(r"\d+(?:\.\d+)?", np_txt)) & claim_nums:
                return True
    return False


def is_comparison_eligible(page: SlidePage, real_visuals: Sequence[SlotItem] = ()) -> bool:
    groups = list(getattr(page, "groups", ()) or ())
    return len(groups) == 2 or len(real_visuals) >= 2


def is_timeline_eligible(page: SlidePage) -> bool:
    pts = [p.strip() for p in page.key_points if p.strip()]
    if len(pts) < 3:
        return False
    step_hits = sum(1 for p in pts if _STEP_MARKER_RE.match(p))
    return step_hits >= 3 or bool(_TIMELINE_RE.search(f"{page.title} {page.goal} {page.visual_intent}"))


def eligible_layouts_for_page(
    page: SlidePage,
    idx: int,
    n_pages: int,
    real_visuals: Sequence[SlotItem],
    placeholders: Sequence[SlotItem] = (),
    *,
    concise: bool = False,
    citations: Sequence[str] = (),
    research_claims: Sequence[Any] = (),
) -> dict[str, float]:
    """Return catalog layouts structurally compatible with ``page`` (hard eligibility only, no scoring)."""
    del placeholders, concise, citations, research_claims
    role = getattr(page, "page_role", None) or PageRole.content
    groups = list(getattr(page, "groups", ()) or ())
    has_vis = bool(real_visuals)
    elig: list[str] = []
    if role is PageRole.cover:
        elig = ["cover"]
    elif role is PageRole.section_divider:
        elig = ["section_divider"]
    elif has_vis:
        elig = ["media_text", "full_visual"]
    else:
        from .select import is_ordered_step_groups
        if len(groups) == 2:
            elig.append("two_column")
        elif len(groups) == 3:
            elig.append("three_card")
        elif len(groups) == 4:
            elig.append("four_card")
        if is_ordered_step_groups(groups):
            elig.append("timeline")
        elig.extend(["bullets", "statement"])
    return {lid: 1.0 for lid in dict.fromkeys(elig)}


def max_realizable_distinct_layouts(
    pages_or_elig: Sequence[Any],
    real_visuals_per_page: Sequence[Sequence[SlotItem]] | None = None,
) -> int:
    """Upper bound on distinct realizable layouts across a deck (used by hard gates)."""
    if not pages_or_elig:
        return 0
    if isinstance(pages_or_elig[0], Mapping):
        union: set[str] = set()
        for m in pages_or_elig:
            union.update(m.keys())
        return min(len(pages_or_elig), len(union))
    vis_all = real_visuals_per_page or [[] for _ in pages_or_elig]
    union = set()
    n = len(pages_or_elig)
    for idx, (p, vis) in enumerate(zip(pages_or_elig, vis_all)):
        union.update(eligible_layouts_for_page(p, idx, n, vis).keys())
    return min(n, len(union))


def select_deck_layouts(
    pages: Sequence[SlidePage],
    real_visuals_per_page: Sequence[Sequence[SlotItem]],
    placeholders_per_page: Sequence[Sequence[SlotItem]] = (),
    production: ProductionPlan | None = None,
    *,
    concise: bool = False,
    page_citations: Sequence[Sequence[str]] = (),
    research_claims: Sequence[Any] = (),
) -> list[str]:
    """Deterministic 8-step rule layout list (delegates directly to ``select.rule_select_layouts``)."""
    del placeholders_per_page, production, page_citations, research_claims
    from .select import rule_select_layouts

    res = rule_select_layouts(pages, real_visuals_per_page, concise=concise)
    return [c.layout_id for c in res.choices]


def _refit_title_element(el: DesignElement, new_x: float, new_w: float, *, align: str | None = None) -> DesignElement:
    text = (el.text or "").strip()
    fit = fit_text_to_box(text, new_w, el.h_in, el.font_size_pt or 24.0, min_font_pt=MIN_FONT_PT[ElementKind.title])
    upd: dict[str, Any] = {
        "x_in": round(new_x, 3),
        "w_in": round(new_w, 3),
        "font_size_pt": fit.font_size_pt,
        "text": fit.text,
    }
    if align is not None:
        upd["align"] = align
    return el.model_copy(update=upd)


def _shape_el(eid: str, x: float, y: float, w: float, h: float, fill: str, line: str, role: str, z: int = 0) -> DesignElement:
    return DesignElement(
        element_id=eid,
        kind=ElementKind.shape,
        x_in=round(x, 3),
        y_in=round(y, 3),
        w_in=round(w, 3),
        h_in=round(h, 3),
        z_index=z,
        fill_hex=fill,
        line_hex=line,
        role=role,
    )


def _apply_theme_surface(elements: list[DesignElement], theme: ThemeTokens, layout_id: str = "") -> list[DesignElement]:
    """Apply ``theme.title_font``, ``bg_canvas``, and R8-4 structural skeleton tokens on content slides."""
    out = [el.model_copy(update={"font": theme.title_font}) if (el.kind is ElementKind.title and el.font != theme.title_font) else el for el in elements]
    lid = normalize_layout_id(layout_id) or ""
    is_default = (
        theme.theme_id == DEFAULT_THEME_ID
        and theme.bg_motif == "none"
        and theme.title_style == "left_rule"
        and theme.accent_position == "under_title"
        and theme.card_style == "outlined"
    )
    if is_default or lid in ("cover", "full_visual", "section_divider"):
        if theme.has_tinted_canvas and not any(el.element_id == "bg_canvas" for el in out):
            out = [_shape_el("bg_canvas", 0.0, 0.0, CANVAS_W_IN, CANVAS_H_IN, theme.background, theme.background, "canvas_bg"), *out]
        return out

    title_idx = next((i for i, el in enumerate(out) if el.kind is ElementKind.title and el.element_id == "title"), None)
    title_el = out[title_idx] if title_idx is not None else None
    is_narrow_title = bool(title_el is not None and title_el.w_in < 9.0)
    use_dark_header = bool(theme.title_style == "filled_header" and theme.accent_position == "left_bar" and title_el is not None and lid != "statement")

    if theme.card_style != "outlined":
        updated_cards: list[DesignElement] = []
        for el in out:
            if el.kind is ElementKind.shape and el.element_id.startswith(("bg_card_", "bg_panel_", "bg_hero")):
                if theme.card_style == "filled_soft":
                    el = el.model_copy(update={"fill_hex": theme.surface_warm, "line_hex": None})
                elif theme.card_style == "borderless":
                    el = el.model_copy(update={"fill_hex": theme.background, "line_hex": None})
                elif theme.card_style == "accent_top":
                    el = el.model_copy(update={"fill_hex": theme.surface_light, "line_hex": theme.primary})
            elif theme.card_style == "accent_top" and el.kind is ElementKind.shape and el.element_id.startswith(("accent_panel_", "accent_card_")):
                el = el.model_copy(update={"h_in": max(el.h_in, 0.11)})
            updated_cards.append(el)
        out = updated_cards

    drop_divider = theme.title_style == "centered_rule" or theme.accent_position in ("left_bar", "none") or (theme.accent_position == "corner_badge" and theme.title_style == "numbered_title")
    if drop_divider and lid != "statement":
        out = [el for el in out if not (el.kind is ElementKind.shape and el.element_id == "accent_divider")]

    title_idx = next((i for i, el in enumerate(out) if el.kind is ElementKind.title and el.element_id == "title"), None)
    title_el = out[title_idx] if title_idx is not None else None
    motif_bg_shapes: list[DesignElement] = []
    header_accents: list[DesignElement] = []

    if theme.bg_motif == "left_rail":
        motif_bg_shapes.extend([
            _shape_el("bg_motif_rail", 0.0, 0.0, 0.34, CANVAS_H_IN, theme.primary_deep, theme.primary_deep, "bg_motif_rail"),
            _shape_el("bg_motif_rail_edge", 0.34, 0.0, 0.06, CANVAS_H_IN, theme.accent, theme.accent, "bg_motif_rail_edge"),
        ])
    elif theme.bg_motif == "split_zone" and lid != "statement":
        motif_bg_shapes.append(_shape_el("bg_motif_split_zone", 0.0, 0.0, CANVAS_W_IN / 2.0, CANVAS_H_IN, theme.surface_warm, theme.stroke, "bg_motif_split_zone"))
    elif theme.bg_motif == "corner_bracket":
        motif_bg_shapes.extend([
            _shape_el("bg_motif_tl_h", 0.20, 0.18, 1.50, 0.09, theme.primary, theme.primary, "bg_motif_bracket"),
            _shape_el("bg_motif_tl_v", 0.20, 0.18, 0.09, 1.05, theme.primary, theme.primary, "bg_motif_bracket"),
            _shape_el("bg_motif_br_h", CANVAS_W_IN - 1.70, CANVAS_H_IN - 0.27, 1.50, 0.09, theme.accent, theme.accent, "bg_motif_bracket"),
            _shape_el("bg_motif_br_v", CANVAS_W_IN - 0.29, CANVAS_H_IN - 1.23, 0.09, 1.05, theme.accent, theme.accent, "bg_motif_bracket"),
        ])
    elif theme.bg_motif == "top_band" and lid != "statement":
        if use_dark_header and title_el is not None:
            motif_bg_shapes.append(_shape_el("bg_motif_header", 0.0, 0.0, CANVAS_W_IN, 1.42, theme.primary, theme.primary, "bg_motif_header"))
        elif theme.title_style == "numbered_title":
            motif_bg_shapes.append(_shape_el("bg_motif_top_bar", 0.0, 0.0, CANVAS_W_IN, 0.20, theme.primary_deep, theme.primary_deep, "bg_motif_top_bar"))
        else:
            motif_bg_shapes.extend([
                _shape_el("bg_motif_header", 0.0, 0.14, CANVAS_W_IN, 1.28, theme.surface_warm, theme.stroke, "bg_motif_header"),
                _shape_el("bg_motif_top_bar", 0.0, 0.0, CANVAS_W_IN, 0.14, theme.primary_deep, theme.primary_deep, "bg_motif_top_bar"),
            ])
    elif theme.bg_motif == "fine_grid" and lid != "statement":
        motif_bg_shapes.extend([
            _shape_el("bg_motif_top_bar", 0.0, 0.0, CANVAS_W_IN, 0.10, theme.accent, theme.accent, "bg_motif_top_bar"),
            _shape_el("bg_motif_header", 0.0, 0.10, CANVAS_W_IN, 1.32, theme.surface_warm, theme.stroke, "bg_motif_header"),
            _shape_el("bg_motif_grid_v", GRID_MARGIN_X + GRID_USABLE_W / 2.0 - 0.015, 1.42, 0.03, 5.66, theme.stroke, theme.stroke, "bg_motif_grid"),
            _shape_el("bg_motif_grid_h", GRID_MARGIN_X, 7.08, GRID_USABLE_W, 0.03, theme.stroke, theme.stroke, "bg_motif_grid"),
        ])

    if title_el is not None and lid != "statement":
        cur_title = title_el.model_copy(update={"color_hex": theme.primary_text}) if use_dark_header else title_el
        if theme.title_style == "centered_rule" and not is_narrow_title:
            cur_title = _refit_title_element(cur_title, cur_title.x_in, cur_title.w_in, align="center")
            header_accents.append(_shape_el("accent_center_rule", (CANVAS_W_IN - 2.40) / 2.0, min(1.42, cur_title.y_in + cur_title.h_in + 0.04), 2.40, 0.06, theme.accent, theme.accent, "centered_rule", z=1))
        elif theme.title_style == "numbered_title":
            mark_x = cur_title.x_in
            header_accents.append(_shape_el("accent_title_marker", mark_x, cur_title.y_in + 0.08, 0.20, max(0.44, cur_title.h_in - 0.22), theme.accent, theme.accent, "title_index_block", z=1))
            cur_title = _refit_title_element(cur_title, mark_x + 0.32, cur_title.w_in - 0.32)
        if theme.accent_position == "left_bar":
            bar_x = cur_title.x_in
            bar_color = theme.accent_light if use_dark_header else theme.accent
            header_accents.append(_shape_el("accent_title_bar", bar_x, cur_title.y_in + 0.06, 0.09, max(0.46, cur_title.h_in - 0.16), bar_color, bar_color, "title_left_bar", z=1))
            cur_title = _refit_title_element(cur_title, bar_x + 0.20, cur_title.w_in - 0.20)
        out[title_idx] = cur_title

    if theme.accent_position == "corner_badge":
        header_accents.append(_shape_el("accent_corner_badge", CANVAS_W_IN - 1.15, 0.0, 1.15, 0.24, theme.accent, theme.accent, "corner_badge", z=1))

    prefix: list[DesignElement] = []
    if theme.has_tinted_canvas and not any(el.element_id == "bg_canvas" for el in out):
        prefix.append(_shape_el("bg_canvas", 0.0, 0.0, CANVAS_W_IN, CANVAS_H_IN, theme.background, theme.background, "canvas_bg"))
    return [*prefix, *motif_bg_shapes, *header_accents, *out]


def _anchor_y(box_y: float, box_h: float, content_h: float, anchor: str) -> float:
    """Position a content cluster at ``top`` or ``upper_middle`` inside ``[box_y, box_y + box_h]`` without stretching."""
    slack = max(0.0, box_h - content_h)
    if anchor == "upper_middle":
        return round(box_y + min(1.05, slack * 0.42), 3)
    return round(box_y, 3)


def _place_visual_in_box(
    vis: SlotItem,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    idx: int,
    theme: ThemeTokens,
    *,
    dark_bg: bool = False,
    notes_list: list[str] | None = None,
) -> list[DesignElement]:
    """Place a bound image/chart/table/diagram inside ``box`` with a directly anchored attribution caption."""
    raw_cap = (vis.attribution or "").strip()
    has_cap = bool(raw_cap)
    cap_txt = raw_cap
    if has_cap and vis.slot_type in ("chart", "table") and not cap_txt.startswith("数据来源："):
        cap_txt = f"数据来源：{cap_txt}"
    cap_max_h = min(0.95, max(0.38, box_h * 0.28))
    cap_fit = fit_text_to_box(cap_txt, box_w, cap_max_h, 10.5, min_font_pt=MIN_FONT_PT[ElementKind.caption]) if has_cap else None
    if cap_fit is not None and cap_fit.still_overflows:
        trimmed = " ".join(cap_fit.lines[: max(1, cap_fit.max_lines)])
        trimmed = trimmed[:-1].rstrip() + "…" if len(trimmed) > 8 else trimmed
        cap_fit = fit_text_to_box(trimmed, box_w, cap_max_h, 10.5, min_font_pt=MIN_FONT_PT[ElementKind.caption])
    cap_h = round(max(0.34, min(cap_max_h, estimate_text_height_in(cap_fit.lines, cap_fit.font_size_pt) + 0.08)), 3) if cap_fit else 0.0
    avail_h = max(0.9, box_h - (cap_h + 0.06 if has_cap else 0.0))

    draw_w, draw_h = box_w, avail_h
    if vis.slot_type == "image" and vis.aspect_ratio:
        ar = vis.aspect_ratio
        if notes_list is not None and vis.width_px and vis.height_px:
            notes_list.append(f"adapted image slot for aspect ratio {vis.width_px}x{vis.height_px}")
        if box_w / max(avail_h, 0.1) > ar:
            draw_h = avail_h
            draw_w = min(box_w, round(draw_h * ar, 3))
        else:
            draw_w = box_w
            draw_h = min(avail_h, round(draw_w / ar, 3))

    draw_x = round(box_x + (box_w - draw_w) / 2.0, 3)
    draw_y = round(box_y + (avail_h - draw_h) / 2.0, 3)
    kind_map = {"image": ElementKind.image, "chart": ElementKind.chart, "table": ElementKind.table, "diagram_json": ElementKind.shape}
    ekind = kind_map.get(vis.slot_type, ElementKind.image)
    role = "diagram_json" if vis.slot_type == "diagram_json" else vis.slot_type
    eid = f"vis_{idx}" if ekind is not ElementKind.shape else f"diag_{idx}"

    els: list[DesignElement] = [
        DesignElement(
            element_id=eid, kind=ekind, x_in=draw_x, y_in=draw_y, w_in=round(draw_w, 3), h_in=round(draw_h, 3),
            z_index=2, asset_id=vis.asset_id, request_id=vis.request_id, asset_path=vis.asset_path, role=role,
            fill_hex=theme.diagram_fill if role == "diagram_json" else None,
            line_hex=theme.diagram_line if role == "diagram_json" else None,
        )
    ]
    if cap_fit is not None:
        els.append(
            DesignElement(
                element_id=f"cap_{idx}", kind=ElementKind.caption, x_in=round(box_x, 3),
                y_in=round(draw_y + draw_h + 0.05, 3), w_in=round(box_w, 3), h_in=cap_h, z_index=3,
                text=cap_fit.text, font=theme.font_family, font_size_pt=cap_fit.font_size_pt,
                color_hex=theme.caption_on_dark if dark_bg else theme.caption_on_light,
                align="left", role="attribution_caption",
            )
        )
    return els


def _place_visuals_group(
    visuals: Sequence[SlotItem],
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    start_idx: int,
    theme: ThemeTokens,
    *,
    dark_bg: bool = False,
    notes_list: list[str] | None = None,
) -> list[DesignElement]:
    if not visuals:
        return []
    n = len(visuals)
    if n == 1:
        return _place_visual_in_box(visuals[0], box_x, box_y, box_w, box_h, start_idx, theme, dark_bg=dark_bg, notes_list=notes_list)
    els: list[DesignElement] = []
    gap = 0.22
    if box_w >= 8.0:
        each_w = round((box_w - gap * (n - 1)) / n, 3)
        for i, vis in enumerate(visuals):
            els.extend(_place_visual_in_box(vis, round(box_x + i * (each_w + gap), 3), box_y, each_w, box_h, start_idx + i, theme, dark_bg=dark_bg, notes_list=notes_list))
    else:
        each_h = round((box_h - gap * (n - 1)) / n, 3)
        for i, vis in enumerate(visuals):
            els.extend(_place_visual_in_box(vis, box_x, round(box_y + i * (each_h + gap), 3), box_w, each_h, start_idx + i, theme, dark_bg=dark_bg, notes_list=notes_list))
    return els


def _place_placeholder_tray(
    placeholders: Sequence[SlotItem],
    theme: ThemeTokens,
    *,
    dark_bg: bool = False,
) -> list[DesignElement]:
    """Render compact bottom placeholder utility strip strictly <= 15% of slide content area."""
    if not placeholders:
        return []
    n = len(placeholders)
    max_total_area = MAX_PLACEHOLDER_AREA_RATIO * slide_content_area_in2() * 0.85
    tray_w = 5.20 if n == 1 else GRID_USABLE_W
    gap = 0.14
    each_w = round((tray_w - gap * (n - 1)) / n, 3)
    max_tray_h = round(min(0.70, max(0.42, max_total_area / max(tray_w, 1.0))), 3)

    fits = []
    req_h = 0.58
    for idx, ph in enumerate(placeholders):
        if not (ph.request_id or "").strip():
            raise ValueError(f"placeholder SlotItem at index {idx} missing request_id")
        txt = ph.label.strip()
        fit = fit_text_to_box(txt, each_w, max_tray_h, 11.0, min_font_pt=MIN_FONT_PT[ElementKind.placeholder])
        if fit.still_overflows:
            kept = " ".join(fit.lines[: max(1, fit.max_lines)])
            suffix = f"…（{ph.request_id}）"
            kept = (kept[: max(4, len(kept) - len(suffix))] + suffix) if len(kept) > len(suffix) + 4 else kept
            fit = fit_text_to_box(kept, each_w, max_tray_h, 11.0, min_font_pt=MIN_FONT_PT[ElementKind.placeholder])
        fits.append(fit)
        req_h = max(req_h, round(min(max_tray_h, estimate_text_height_in(fit.lines, fit.font_size_pt) + 0.08), 3))

    tray_h = req_h
    start_x = round(GRID_RIGHT_X - tray_w, 3) if n == 1 else GRID_MARGIN_X
    y_in = round(CANVAS_H_IN - 0.28 - tray_h, 3)
    fill = theme.dark_placeholder_fill if dark_bg else theme.placeholder_fill
    line = theme.dark_placeholder_line if dark_bg else theme.placeholder_line
    fg = theme.dark_placeholder_text if dark_bg else theme.placeholder_text

    els: list[DesignElement] = []
    for idx, (ph, fit) in enumerate(zip(placeholders, fits)):
        px = round(start_x + idx * (each_w + gap), 3)
        els.append(
            DesignElement(
                element_id=f"PLACEHOLDER_{ph.request_id}", kind=ElementKind.placeholder,
                x_in=px, y_in=y_in, w_in=each_w, h_in=tray_h, z_index=4,
                text=fit.text, font=theme.font_family, font_size_pt=fit.font_size_pt,
                color_hex=fg, fill_hex=fill, line_hex=line, align="left",
                asset_id=ph.asset_id, request_id=ph.request_id, role="placeholder_tray",
            )
        )
    return els


def _format_bullets(items: Sequence[str]) -> str:
    return "\n".join(f"• {str(p).strip()}" for p in items if str(p).strip())


def compile_layout(
    spec: CatalogLayoutSpec,
    slot_map: Mapping[str, Any],
    theme: ThemeTokens = ACADEMIC_DEFAULT_THEME,
    *,
    page: SlidePage | None = None,
    real_visuals: Sequence[SlotItem] = (),
    placeholders: Sequence[SlotItem] = (),
    citations: Sequence[str] = (),
    notes: list[str] | None = None,
    preview_path: str | None = None,
) -> PageDesignEntry:
    """Generic data-driven layout compiler: compile any 8-layout catalog entry into a ``PageDesignEntry``."""
    notes_list = notes if notes is not None else []
    page_id = page.page_id if page is not None else "S001"
    is_dark = spec.id in ("cover", "section_divider", "full_visual")
    elements: list[DesignElement] = []

    if is_dark:
        elements.append(_shape_el("bg_hero", 0.0, 0.0, CANVAS_W_IN, CANVAS_H_IN, theme.primary_deep, theme.primary_deep, "hero_bg", z=0))
        if spec.id != "full_visual":
            elements.append(_shape_el("accent_bar", 0.85, 1.55 if spec.id == "cover" else 1.95, 1.60, 0.08, theme.accent_light, theme.accent_light, "accent_bar", z=1))

    ph_els = _place_placeholder_tray(placeholders, theme, dark_bg=is_dark)
    bottom_limit = round(min((e.y_in for e in ph_els), default=CANVAS_H_IN - 0.30) - 0.12, 3)

    cit_el: DesignElement | None = None
    if citations:
        cit_h = 0.40
        cit_y = round(bottom_limit - cit_h, 3)
        cit_txt = "  |  ".join(c.strip() for c in citations if c.strip())
        cit_fit = fit_text_to_box(cit_txt, GRID_USABLE_W, cit_h, 10.5, min_font_pt=MIN_FONT_PT[ElementKind.footer])
        cit_el = DesignElement(
            element_id="footer",
            kind=ElementKind.footer,
            x_in=GRID_MARGIN_X,
            y_in=cit_y,
            w_in=GRID_USABLE_W,
            h_in=cit_h,
            z_index=3,
            text=cit_fit.text,
            font=theme.font_family,
            font_size_pt=cit_fit.font_size_pt,
            color_hex=theme.citation_on_dark if is_dark else theme.citation_on_light,
            align="left",
            role="anchored_citation",
        )
        bottom_limit = round(cit_y - 0.10, 3)

    # Pre-measure group slots together so cards/columns in a row share one unified intrinsic height
    group_slots = [s for s in spec.slots if s.kind == "group"]
    if group_slots:
        group_data: list[tuple[CatalogSlotSpec, str, str, float, float]] = []
        max_card_h = 1.40
        for g_idx, sl in enumerate(group_slots, 1):
            raw_g = slot_map.get(sl.slot_id)
            heading = ""
            pts: list[str] = []
            if isinstance(raw_g, Mapping):
                heading = str(raw_g.get("heading") or "").strip()
                pts = [str(x).strip() for x in (raw_g.get("points") or []) if str(x).strip()]
            elif isinstance(raw_g, list):
                pts = [str(x).strip() for x in raw_g if str(x).strip()]
            elif isinstance(raw_g, str) and raw_g.strip():
                pts = [ln.strip() for ln in raw_g.splitlines() if ln.strip()]
            elif page is not None and g_idx - 1 < len(getattr(page, "groups", ()) or ()):
                grp = page.groups[g_idx - 1]
                heading = grp.heading.strip()
                pts = [p.strip() for p in grp.points if p.strip()]

            if not heading and not pts:
                continue
            inner_w = round(sl.box.w_in - 0.36, 3)
            avail_box_h = max(1.2, min(sl.box.h_in, bottom_limit - sl.box.y_in))
            if heading:
                h_fit = fit_text_to_box(heading, inner_w, 0.72, sl.font_size_pt + 2.0, min_font_pt=MIN_FONT_PT[ElementKind.body])
                head_h = max(0.42, min(0.76, estimate_text_height_in(h_fit.lines, h_fit.font_size_pt) + 0.08))
                h_txt, h_pt = h_fit.text, h_fit.font_size_pt
            else:
                head_h, h_txt, h_pt = 0.0, "", sl.font_size_pt + 2.0
            body_txt = _format_bullets(pts) if pts else ""
            b_fit = fit_text_to_box(body_txt or " ", inner_w, max(0.7, avail_box_h - head_h - 0.36), sl.font_size_pt, min_font_pt=MIN_FONT_PT[ElementKind.bullet])
            body_h = max(0.55, estimate_text_height_in(b_fit.lines, b_fit.font_size_pt) + 0.14) if body_txt else 0.0
            if body_txt and (head_h + body_h) < 2.75:
                for up_pt in (18.0, 20.0):
                    if up_pt <= sl.font_size_pt:
                        continue
                    cand = fit_text_to_box(body_txt, inner_w, max(0.7, avail_box_h - head_h - 0.36), up_pt, min_font_pt=MIN_FONT_PT[ElementKind.bullet])
                    if not cand.still_overflows and cand.font_size_pt >= up_pt - 0.1:
                        b_fit, body_h = cand, max(0.55, estimate_text_height_in(cand.lines, cand.font_size_pt) + 0.14)
                        if (head_h + body_h) >= 2.75:
                            break
            needed_h = min(avail_box_h, round(head_h + body_h + (0.42 if heading else 0.34), 3))
            max_card_h = max(max_card_h, needed_h)
            group_data.append((sl, h_txt, b_fit.text if body_txt else "", h_pt, b_fit.font_size_pt))

        if group_data:
            ref_box = group_data[0][0].box
            band_start = min(ref_box.y_in, 1.50)
            free_band = max(1.2, bottom_limit - band_start)
            avail_card_max = max(1.2, min(ref_box.h_in, free_band))
            row_h = round(min(avail_card_max, max(max_card_h, min(2.92, max_card_h + 0.85) if free_band >= 4.20 else max_card_h)), 3)
            row_y = round(band_start + min(1.18, max(0.0, (free_band - row_h) * 0.50)), 3) if group_data[0][0].anchor == "upper_middle" else round(ref_box.y_in, 3)

            if spec.id == "timeline":
                n_steps = len(group_data)
                gap_t = 0.22 if n_steps <= 4 else 0.18
                step_w = round((GRID_USABLE_W - gap_t * (n_steps - 1)) / n_steps, 3)
                elements.append(_shape_el("timeline_rail", GRID_MARGIN_X, round(row_y - 0.14, 3), GRID_USABLE_W, 0.05, theme.accent, theme.accent, "timeline_rail", z=1))
            for g_idx, (sl, h_txt, b_txt, h_pt, b_pt) in enumerate(group_data, 1):
                bx, bw = (round(GRID_MARGIN_X + (g_idx - 1) * (step_w + gap_t), 3), step_w) if spec.id == "timeline" else (sl.box.x_in, sl.box.w_in)
                pad_x = 0.14 if spec.id in ("four_card", "timeline") else 0.18
                inner_x, inner_w = round(bx + pad_x, 3), round(bw - 2 * pad_x, 3)
                bar_c = theme.primary if g_idx % 2 == 1 else theme.accent
                elements.extend([
                    _shape_el(f"bg_card_{g_idx}", bx, row_y, bw, row_h, theme.surface_light, theme.stroke, "group_card_bg", z=1),
                    _shape_el(f"accent_card_{g_idx}", bx, row_y, bw, 0.07, bar_c, bar_c, "group_card_accent", z=1),
                ])
                if h_txt:
                    head_h = round(min(0.76, max(0.46, estimate_text_height_in([h_txt], h_pt) + 0.10)), 3)
                    elements.append(DesignElement(element_id=f"group_{g_idx}_heading", kind=ElementKind.body, x_in=inner_x, y_in=round(row_y + 0.24, 3), w_in=inner_w, h_in=head_h, z_index=2, text=h_txt, font=theme.title_font, font_size_pt=h_pt, bold=True, color_hex=theme.primary_deep, align="left", role="group_heading"))
                    body_y = round(row_y + 0.24 + head_h + 0.18, 3)
                else:
                    body_y = round(row_y + 0.24, 3)
                if b_txt:
                    body_h = round(max(0.50, row_y + row_h - body_y - 0.10), 3)
                    elements.append(DesignElement(element_id=f"group_{g_idx}_body", kind=ElementKind.bullet, x_in=inner_x, y_in=body_y, w_in=inner_w, h_in=body_h, z_index=2, text=b_txt, font=theme.font_family, font_size_pt=b_pt, color_hex=theme.background_text, align="left", role="group_bullets"))

    vis_used = 0
    has_takeaway = bool(spec.id == "full_visual" and str(slot_map.get("takeaway") or "").strip())
    for sl in spec.slots:
        if sl.kind in ("group", "citation"):
            continue

        bx, by, bw = sl.box.x_in, sl.box.y_in, sl.box.w_in
        eff_bottom = round(bottom_limit - 0.56, 3) if (has_takeaway and sl.kind in VISUAL_SLOT_KINDS) else bottom_limit
        bh = round(max(0.45, min(sl.box.h_in, eff_bottom - by)), 3)
        if by + bh > eff_bottom and sl.kind != "title":
            by = round(max(1.50, eff_bottom - bh), 3)

        if sl.kind == "title":
            t_txt = str(slot_map.get(sl.slot_id) or (display_title(page) if page else "")).strip() or "演示文稿"
            # Expand cover title width cleanly when no cover image is bound
            eff_w = 11.60 if (spec.id == "cover" and not real_visuals) else bw
            t_fit = fit_text_to_box(t_txt, eff_w, bh, sl.font_size_pt, min_font_pt=MIN_FONT_PT[ElementKind.title])
            if t_fit.adjusted and t_fit.note:
                notes_list.append(f"title: {t_fit.note}")
            elements.append(
                DesignElement(
                    element_id="title",
                    kind=ElementKind.title,
                    x_in=bx,
                    y_in=by,
                    w_in=eff_w,
                    h_in=bh,
                    z_index=2,
                    text=t_fit.text,
                    font=theme.title_font,
                    font_size_pt=t_fit.font_size_pt,
                    bold=True,
                    color_hex=theme.primary_text if is_dark else theme.primary_deep,
                    align="left",
                    role="slide_title",
                )
            )
            if not is_dark:
                elements.append(
                    DesignElement(
                        element_id="accent_divider",
                        kind=ElementKind.shape,
                        x_in=GRID_MARGIN_X,
                        y_in=round(min(1.44, by + bh + 0.05), 3),
                        w_in=GRID_USABLE_W,
                        h_in=0.04,
                        z_index=1,
                        fill_hex=theme.accent,
                        line_hex=theme.accent,
                        role="title_divider",
                    )
                )
        elif sl.kind in VISUAL_SLOT_KINDS:
            if vis_used < len(real_visuals):
                remaining = real_visuals[vis_used:]
                elements.extend(_place_visuals_group(remaining, bx, by, bw, bh, vis_used + 1, theme, dark_bg=is_dark, notes_list=notes_list))
                vis_used = len(real_visuals)
        else:
            raw_val = slot_map.get(sl.slot_id)
            is_cover_bullets = bool(spec.id == "cover" and sl.slot_id == "subtitle" and isinstance(raw_val, list) and len(raw_val) >= 2)
            if isinstance(raw_val, list):
                item_list = [str(x).strip() for x in raw_val if str(x).strip()]
                txt = _format_bullets(item_list) if (sl.kind == "items" or is_cover_bullets) else "\n".join(item_list)
            else:
                txt = str(raw_val or "").strip()
                item_list = [ln.lstrip("•·- ").strip() for ln in txt.splitlines() if ln.strip()]
            if not txt:
                continue
            ekind = ElementKind.bullet if (sl.kind == "items" or is_cover_bullets) else ElementKind.body
            eff_w = 11.60 if (spec.id == "cover" and sl.slot_id == "subtitle" and not real_visuals) else bw
            if is_cover_bullets:
                bh = round(max(bh, eff_bottom - by), 3)

            # Structured bullet rows for bullets layout (prevents bottom void while keeping intrinsic per-row sizing)
            if spec.id == "bullets" and sl.kind == "items" and len(item_list) >= 2:
                band_start = min(by, 1.54)
                free_h = max(1.2, bottom_limit - band_start)
                gap = 0.22
                row_fits = [
                    fit_text_to_box(f"• {pt}", eff_w - 0.36, max(0.50, (free_h - gap * (len(item_list) - 1)) / len(item_list)), sl.font_size_pt, min_font_pt=MIN_FONT_PT[ekind])
                    for pt in item_list
                ]
                raw_hs = [max(0.82, estimate_text_height_in(f.lines, f.font_size_pt) + 0.20) for f in row_fits]
                total_h = sum(raw_hs) + gap * (len(row_fits) - 1)
                if total_h > free_h:
                    scale = max(0.5, (free_h - gap * (len(row_fits) - 1)) / max(sum(raw_hs), 0.1))
                    raw_hs = [round(h * scale, 3) for h in raw_hs]
                    total_h = sum(raw_hs) + gap * (len(row_fits) - 1)
                elif free_h - total_h > 2.0 and len(row_fits) >= 2:
                    gap = round(min(0.52, (free_h - sum(raw_hs)) / (len(row_fits) + 1)), 3)
                    total_h = sum(raw_hs) + gap * (len(row_fits) - 1)
                cur_y = round(band_start + max(0.0, (free_h - total_h) * 0.46), 3)
                for r_i, (r_fit, r_h) in enumerate(zip(row_fits, raw_hs), 1):
                    elements.extend([
                        _shape_el(f"accent_row_{r_i}", bx, cur_y + 0.10, 0.08, max(0.32, r_h - 0.20), theme.accent, theme.accent, "row_accent", z=1),
                        DesignElement(
                            element_id=f"bullets_{r_i}" if r_i > 1 else "bullets", kind=ekind,
                            x_in=round(bx + 0.22, 3), y_in=round(cur_y, 3), w_in=round(eff_w - 0.26, 3), h_in=round(r_h, 3),
                            z_index=2, text=r_fit.text, font=theme.font_family, font_size_pt=r_fit.font_size_pt,
                            color_hex=theme.background_text, align="left", role="slot_items",
                        ),
                    ])
                    cur_y = round(cur_y + r_h + gap, 3)
                continue

            fit = fit_text_to_box(txt, eff_w, bh, sl.font_size_pt, min_font_pt=MIN_FONT_PT[ekind])
            if fit.adjusted and fit.note:
                notes_list.append(f"{sl.slot_id}: {fit.note}")
            intrinsic_h = round(min(bh, max(0.46, estimate_text_height_in(fit.lines, fit.font_size_pt) + 0.14)), 3)
            placed_y = _anchor_y(by, bh, intrinsic_h, "middle" if is_cover_bullets else sl.anchor)
            if is_cover_bullets and (eff_bottom - (placed_y + intrinsic_h)) >= 1.50:
                placed_y = round(max(by, eff_bottom - intrinsic_h - 1.30), 3)
            elements.append(
                DesignElement(
                    element_id="bullets" if (sl.kind == "items" or is_cover_bullets) else sl.slot_id, kind=ekind,
                    x_in=bx, y_in=placed_y, w_in=eff_w, h_in=intrinsic_h, z_index=2,
                    text=fit.text, font=theme.font_family, font_size_pt=fit.font_size_pt,
                    bold=(sl.kind == "prose" and spec.id == "statement"),
                    color_hex=(theme.text_on_dark_soft if is_dark else (theme.primary_deep if spec.id == "statement" and sl.kind == "prose" else theme.background_text)),
                    align="left", role=f"slot_{sl.kind}",
                )
            )

    if cit_el is not None:
        elements.append(cit_el)
    elements.extend(ph_els)
    elements = _apply_theme_surface(elements, theme, spec.id)

    return PageDesignEntry(
        page_id=page_id, layout_id=spec.id, layout_name=spec.id,
        canvas_width_in=CANVAS_W_IN, canvas_height_in=CANVAS_H_IN,
        elements=elements, preview_path=preview_path, notes="; ".join(notes_list),
    )


def build_layout_elements(
    layout_id: str, page: SlidePage, points: Sequence[str], real_visuals: Sequence[SlotItem],
    placeholders: Sequence[SlotItem], citations: Sequence[str], notes: list[str], *,
    concise: bool = False, theme: ThemeTokens = ACADEMIC_DEFAULT_THEME,
    slot_map: Mapping[str, Any] | None = None, allow_sparse: bool = True,
) -> list[DesignElement]:
    """Build elements for ``layout_id`` via the single data-driven ``compile_layout`` compiler."""
    del concise, allow_sparse
    from .select import _default_slot_map_for_layout
    spec = get_catalog_layout(layout_id)
    eff_page = page.model_copy(update={"key_points": list(points)})
    eff_map = slot_map if slot_map is not None else _default_slot_map_for_layout(eff_page, spec, real_visuals)
    return list(compile_layout(spec, eff_map, theme, page=eff_page, real_visuals=real_visuals, placeholders=placeholders, citations=citations, notes=notes).elements)
