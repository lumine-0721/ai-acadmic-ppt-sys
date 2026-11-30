# Adapted from:
#   - presenton/presenton (Apache-2.0): templates/presentation_layout.py (to_string(with_schema=True))
#   - hugohe3/ppt-master (MIT): presentation_core roster, page_rhythm, slot capacity rules
#   - SlideSpeak/slide-design-skill (MIT): layout-fit-model declarative slot contracts
"""Data-driven 10-layout catalog with formula-derived slot capacities (Stage F, J1a + R3)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from pptv01.contracts import CANVAS_H_IN, CANVAS_W_IN

from .capacity import (
    estimate_slot_capacity,
    estimate_text_height_in,
    fit_text_to_box,
    wrap_mixed_text,
)

CATALOG_DIR = Path(__file__).resolve().parent / "catalog"

CATALOG_LAYOUT_IDS: tuple[str, ...] = (
    "cover",
    "section_divider",
    "statement",
    "bullets",
    "two_column",
    "three_card",
    "four_card",
    "timeline",
    "media_text",
    "full_visual",
)

VALID_RHYTHMS: frozenset[str] = frozenset({"dense", "normal", "breathing"})
VALID_SLOT_KINDS: frozenset[str] = frozenset(
    {"title", "line", "prose", "items", "group", "stat", "image", "chart", "table", "citation"}
)
VALID_ANCHORS: frozenset[str] = frozenset({"top", "upper_middle"})
VISUAL_SLOT_KINDS: frozenset[str] = frozenset({"image", "chart", "table"})
TEXT_SLOT_KINDS: frozenset[str] = VALID_SLOT_KINDS - VISUAL_SLOT_KINDS

# Legacy layout IDs mapped to the 10 core catalog IDs for backward compatibility with existing fixtures/gates.
CATALOG_LEGACY_ALIASES: dict[str, str] = {
    "section": "section_divider",
    "quote": "statement",
    "hero-statement": "statement",
    "big-number": "statement",
    "single-column": "bullets",
    "needs-input-list": "bullets",
    "two-content": "two_column",
    "comparison": "two_column",
    "two-cols": "two_column",
    "two-cols-header": "two_column",
    "three-card": "three_card",
    "four-card": "four_card",
    "column_4": "four_card",
    "process_timeline": "timeline",
    "process-timeline": "timeline",
    "image-left": "media_text",
    "image-right": "media_text",
    "full-bleed": "full_visual",
    "image": "full_visual",
    "full": "full_visual",
    "fact": "statement",
}


class CatalogValidationError(ValueError):
    """Raised when a layout catalog JSON violates schema or hand-fills slot capacities."""


@dataclass(frozen=True)
class SlotBox:
    x_in: float
    y_in: float
    w_in: float
    h_in: float


@dataclass(frozen=True)
class CatalogSlotSpec:
    slot_id: str
    kind: str
    required: bool
    font_size_pt: float
    min_chars: int
    ideal_chars: int
    max_chars: int
    min_items: int
    max_items: int
    box: SlotBox
    anchor: str
    description: str = ""


@dataclass(frozen=True)
class CatalogLayoutSpec:
    id: str
    name: str
    description: str
    use_when: tuple[str, ...]
    avoid_when: tuple[str, ...]
    rhythm: str
    group_count: int | None
    slots: tuple[CatalogSlotSpec, ...]
    min_groups: int | None = None
    max_groups: int | None = None

    @property
    def primary_content_slots(self) -> tuple[CatalogSlotSpec, ...]:
        return tuple(s for s in self.slots if s.kind not in {"title", "citation"})

    @property
    def visual_slots(self) -> tuple[CatalogSlotSpec, ...]:
        return tuple(s for s in self.slots if s.kind in VISUAL_SLOT_KINDS)

    @property
    def group_slots(self) -> tuple[CatalogSlotSpec, ...]:
        return tuple(s for s in self.slots if s.kind == "group")

    def max_total_content_chars(self) -> int:
        return sum(s.max_chars for s in self.slots if s.kind not in {"citation"} and s.kind in TEXT_SLOT_KINDS)

    def max_total_items(self) -> int:
        return sum(s.max_items for s in self.slots if s.kind in {"items", "group", "prose", "line", "stat"})


def derive_slot_capacity(
    kind: str,
    box: SlotBox,
    font_size_pt: float,
    *,
    required: bool = True,
) -> dict[str, int]:
    """Deterministically derive slot char/item capacities from geometry + font size via capacity.py.

    Uses ``estimate_slot_capacity`` and cross-checks rendered height with ``estimate_text_height_in``
    so JSON files can never smuggle hand-tuned thresholds.
    """
    if kind not in VALID_SLOT_KINDS:
        raise CatalogValidationError(f"unsupported slot kind {kind!r}")

    if kind in VISUAL_SLOT_KINDS:
        return {
            "min_chars": 0,
            "ideal_chars": 0,
            "max_chars": 0,
            "min_items": 1 if required else 0,
            "max_items": 1,
        }

    if font_size_pt <= 0:
        raise CatalogValidationError(f"text slot kind={kind!r} requires font_size_pt > 0")

    cap = estimate_slot_capacity(box.w_in, box.h_in, font_size_pt)
    # Verify line budget against calibrated PowerPoint BoundHeight estimate
    max_lines = cap.max_lines
    while max_lines > 1 and estimate_text_height_in(["测"] * max_lines, font_size_pt) > box.h_in + 0.08:
        max_lines -= 1
    max_chars = max(1, cap.cjk_chars_per_line * max_lines)
    ideal_chars = max(1, round(max_chars * 0.55))

    if not required or kind == "citation":
        min_chars = 0
    else:
        min_chars = max(2, min(8, round(max_chars * 0.06)))

    if kind == "citation":
        min_items, max_items = 0, 4
    elif kind == "items":
        min_items = 1 if required else 0
        max_items = max(1, min(6, max_lines // 2))
    elif kind == "group":
        # Reserve 1 line for the group heading; cap at 4 items per column (pptx-from-layouts rules/columns.md)
        min_items = 1 if required else 0
        max_items = max(1, min(4, max(1, max_lines - 1) // 2))
    else:
        min_items = 1 if required else 0
        max_items = 1

    return {
        "min_chars": int(min_chars),
        "ideal_chars": int(ideal_chars),
        "max_chars": int(max_chars),
        "min_items": int(min_items),
        "max_items": int(max_items),
    }


def validate_catalog_dict(raw: Mapping[str, Any], *, source: str = "<catalog>") -> CatalogLayoutSpec:
    """Validate one layout JSON dict against schema rules and formula-derived capacities."""
    if not isinstance(raw, Mapping):
        raise CatalogValidationError(f"{source}: catalog entry must be a JSON object")

    req_top = ("id", "name", "description", "use_when", "avoid_when", "rhythm", "group_count", "slots")
    for key in req_top:
        if key not in raw:
            raise CatalogValidationError(f"{source}: missing required field {key!r}")

    lid = str(raw["id"] or "").strip()
    name = str(raw["name"] or "").strip()
    desc = str(raw["description"] or "").strip()
    if not lid or not name or not desc:
        raise CatalogValidationError(f"{source}: id, name, and description must be non-empty strings")

    rhythm = str(raw["rhythm"] or "").strip()
    if rhythm not in VALID_RHYTHMS:
        raise CatalogValidationError(f"{source} ({lid}): invalid rhythm {rhythm!r}; must be in {sorted(VALID_RHYTHMS)}")

    use_when = raw["use_when"]
    avoid_when = raw["avoid_when"]
    if not isinstance(use_when, list) or not use_when or not all(isinstance(x, str) and x.strip() for x in use_when):
        raise CatalogValidationError(f"{source} ({lid}): use_when must be a non-empty list of strings")
    if not isinstance(avoid_when, list) or not avoid_when or not all(isinstance(x, str) and x.strip() for x in avoid_when):
        raise CatalogValidationError(f"{source} ({lid}): avoid_when must be a non-empty list of strings")

    group_count = raw["group_count"]
    if group_count is not None and (not isinstance(group_count, int) or isinstance(group_count, bool) or group_count < 1):
        raise CatalogValidationError(f"{source} ({lid}): group_count must be null or a positive integer")

    raw_slots = raw["slots"]
    if not isinstance(raw_slots, list) or not raw_slots:
        raise CatalogValidationError(f"{source} ({lid}): slots must be a non-empty list")

    slots: list[CatalogSlotSpec] = []
    seen_slot_ids: set[str] = set()
    for idx, s in enumerate(raw_slots):
        if not isinstance(s, Mapping):
            raise CatalogValidationError(f"{source} ({lid}): slot[{idx}] must be an object")
        for sk in (
            "slot_id",
            "kind",
            "font_size_pt",
            "min_chars",
            "ideal_chars",
            "max_chars",
            "min_items",
            "max_items",
            "box",
            "anchor",
        ):
            if sk not in s:
                raise CatalogValidationError(f"{source} ({lid}): slot[{idx}] missing {sk!r}")

        sid = str(s["slot_id"] or "").strip()
        if not sid or sid in seen_slot_ids:
            raise CatalogValidationError(f"{source} ({lid}): duplicate or empty slot_id {sid!r}")
        seen_slot_ids.add(sid)

        kind = str(s["kind"] or "").strip()
        if kind not in VALID_SLOT_KINDS:
            raise CatalogValidationError(f"{source} ({lid}.{sid}): invalid kind {kind!r}")

        anchor = str(s["anchor"] or "").strip()
        if anchor not in VALID_ANCHORS:
            raise CatalogValidationError(f"{source} ({lid}.{sid}): invalid anchor {anchor!r}")

        raw_box = s["box"]
        if not isinstance(raw_box, Mapping):
            raise CatalogValidationError(f"{source} ({lid}.{sid}): box must be an object")
        try:
            box = SlotBox(
                x_in=float(raw_box["x_in"]),
                y_in=float(raw_box["y_in"]),
                w_in=float(raw_box["w_in"]),
                h_in=float(raw_box["h_in"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CatalogValidationError(f"{source} ({lid}.{sid}): invalid box: {exc}") from None

        if (
            box.x_in < -0.01
            or box.y_in < -0.01
            or box.w_in <= 0
            or box.h_in <= 0
            or box.x_in + box.w_in > CANVAS_W_IN + 0.01
            or box.y_in + box.h_in > CANVAS_H_IN + 0.01
        ):
            raise CatalogValidationError(f"{source} ({lid}.{sid}): box {box} exceeds 13.333x7.5 canvas")

        required = bool(s.get("required", kind != "citation"))
        font_size_pt = float(s["font_size_pt"])
        expected = derive_slot_capacity(kind, box, font_size_pt, required=required)

        for field_name, exp_val in expected.items():
            got_val = s[field_name]
            if not isinstance(got_val, int) or isinstance(got_val, bool) or got_val != exp_val:
                raise CatalogValidationError(
                    f"{source} ({lid}.{sid}): hand-filled {field_name}={got_val!r} does not match "
                    f"formula-derived value {exp_val} (box={box.w_in}x{box.h_in}in @ {font_size_pt:g}pt)"
                )

        if kind in TEXT_SLOT_KINDS and expected["ideal_chars"] > 0:
            sample = "字" * expected["ideal_chars"]
            fit = fit_text_to_box(sample, box.w_in, box.h_in, font_size_pt, min_font_pt=font_size_pt)
            if fit.still_overflows:
                raise CatalogValidationError(
                    f"{source} ({lid}.{sid}): ideal_chars={expected['ideal_chars']} overflows box at {font_size_pt:g}pt"
                )

        slots.append(
            CatalogSlotSpec(
                slot_id=sid,
                kind=kind,
                required=required,
                font_size_pt=font_size_pt,
                min_chars=expected["min_chars"],
                ideal_chars=expected["ideal_chars"],
                max_chars=expected["max_chars"],
                min_items=expected["min_items"],
                max_items=expected["max_items"],
                box=box,
                anchor=anchor,
                description=str(s.get("description") or "").strip(),
            )
        )

    n_group_slots = sum(1 for sl in slots if sl.kind == "group")
    req_group_slots = sum(1 for sl in slots if sl.kind == "group" and sl.required)
    raw_min_g = raw.get("min_groups")
    raw_max_g = raw.get("max_groups")
    min_groups: int | None = None
    max_groups: int | None = None
    if raw_min_g is not None or raw_max_g is not None:
        if (
            not isinstance(raw_min_g, int)
            or isinstance(raw_min_g, bool)
            or not isinstance(raw_max_g, int)
            or isinstance(raw_max_g, bool)
            or raw_min_g < 1
            or raw_max_g < raw_min_g
        ):
            raise CatalogValidationError(
                f"{source} ({lid}): min_groups/max_groups must be valid integers with 1 <= min_groups <= max_groups"
            )
        min_groups, max_groups = raw_min_g, raw_max_g

    if group_count is None:
        if min_groups is not None and max_groups is not None:
            if n_group_slots != max_groups or req_group_slots != min_groups:
                raise CatalogValidationError(
                    f"{source} ({lid}): ranged group layout requires {max_groups} group slots "
                    f"({min_groups} required), got {n_group_slots} ({req_group_slots} required)"
                )
        elif n_group_slots != 0:
            raise CatalogValidationError(f"{source} ({lid}): group_count is null but found {n_group_slots} group slot(s)")
    elif n_group_slots != group_count:
        raise CatalogValidationError(
            f"{source} ({lid}): group_count={group_count} does not equal group slot count {n_group_slots}"
        )

    return CatalogLayoutSpec(
        id=lid,
        name=name,
        description=desc,
        use_when=tuple(x.strip() for x in use_when),
        avoid_when=tuple(x.strip() for x in avoid_when),
        rhythm=rhythm,
        group_count=group_count,
        slots=tuple(slots),
        min_groups=min_groups,
        max_groups=max_groups,
    )


def load_catalog_from_dir(catalog_dir: Path) -> dict[str, CatalogLayoutSpec]:
    """Load and strictly validate all layout JSON files in ``catalog_dir``."""
    catalog_dir = Path(catalog_dir)
    if not catalog_dir.is_dir():
        raise CatalogValidationError(f"catalog directory does not exist: {catalog_dir}")
    out: dict[str, CatalogLayoutSpec] = {}
    for path in sorted(catalog_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        spec = validate_catalog_dict(raw, source=path.name)
        if spec.id != path.stem:
            raise CatalogValidationError(f"{path.name}: id {spec.id!r} must match filename stem {path.stem!r}")
        out[spec.id] = spec
    return out


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, CatalogLayoutSpec]:
    """Load the 8 built-in core layouts from ``f_layout/catalog/*.json``."""
    cat = load_catalog_from_dir(CATALOG_DIR)
    missing = [lid for lid in CATALOG_LAYOUT_IDS if lid not in cat]
    extra = [lid for lid in cat if lid not in CATALOG_LAYOUT_IDS]
    if missing or extra:
        raise CatalogValidationError(f"catalog mismatch: missing={missing}, extra={extra}")
    return cat


def resolve_catalog_id(layout_id: str | None) -> str:
    """Resolve a canonical or legacy layout ID into one of the 8 core catalog IDs."""
    key = (layout_id or "").strip().lower()
    if key in CATALOG_LAYOUT_IDS:
        return key
    if key in CATALOG_LEGACY_ALIASES:
        return CATALOG_LEGACY_ALIASES[key]
    return "bullets"


def get_catalog_layout(layout_id: str) -> CatalogLayoutSpec:
    """Return the validated ``CatalogLayoutSpec`` for ``layout_id`` (resolving legacy aliases)."""
    cat = load_catalog()
    return cat[resolve_catalog_id(layout_id)]


def format_catalog_for_prompt(
    catalog: Mapping[str, CatalogLayoutSpec] | None = None,
    *,
    with_schema: bool = True,
) -> str:
    """Format the layout catalog in Presenton's ``to_string(with_schema=True)`` style (Apache-2.0)."""
    cat = load_catalog() if catalog is None else catalog
    ordered_ids = [lid for lid in CATALOG_LAYOUT_IDS if lid in cat] + [
        lid for lid in sorted(cat) if lid not in CATALOG_LAYOUT_IDS
    ]
    blocks: list[str] = []
    for idx, lid in enumerate(ordered_ids):
        spec = cat[lid]
        if spec.group_count is not None:
            grp_desc = str(spec.group_count)
        elif spec.min_groups is not None and spec.max_groups is not None:
            grp_desc = f"{spec.min_groups}..{spec.max_groups} (ordered steps only)"
        else:
            grp_desc = "null"
        lines = [
            f"### Slide Layout: {idx}",
            f"- Id: {spec.id}",
            f"- Name: {spec.name}",
            f"- Description: {spec.description}",
            f"- Rhythm: {spec.rhythm} | group_count: {grp_desc}",
            f"- Use when: {'; '.join(spec.use_when)}",
            f"- Avoid when: {'; '.join(spec.avoid_when)}",
        ]
        if with_schema:
            lines.append("- Schema:")
            for sl in spec.slots:
                req_tag = "required" if sl.required else "optional"
                if sl.kind in VISUAL_SLOT_KINDS:
                    cap_str = f"{sl.min_items}..{sl.max_items} visual asset"
                else:
                    cap_str = (
                        f"{sl.min_chars}..{sl.max_chars} chars (ideal {sl.ideal_chars}), "
                        f"{sl.min_items}..{sl.max_items} items"
                    )
                extra = f" — {sl.description}" if sl.description else ""
                lines.append(f"  - {sl.slot_id} ({sl.kind}, {req_tag}, anchor={sl.anchor}): {cap_str}{extra}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def text_fits_slot_box(text: str, slot: CatalogSlotSpec) -> bool:
    """Check whether ``text`` wraps inside ``slot.box`` at ``slot.font_size_pt``."""
    if slot.kind in VISUAL_SLOT_KINDS or not text.strip():
        return True
    cap = estimate_slot_capacity(slot.box.w_in, slot.box.h_in, slot.font_size_pt)
    lines = wrap_mixed_text(text.strip(), slot.box.w_in, slot.font_size_pt)
    return len(lines) <= cap.max_lines
