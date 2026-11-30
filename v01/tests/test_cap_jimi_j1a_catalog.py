"""Tests for J1a (R9-0 SOURCES.md & R9-1 8-layout formula-derived JSON catalog)."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from pptv01.f_layout.capacity import LAYOUT_CAPACITY_SPECS, get_layout_capacity
from pptv01.f_layout.catalog import (
    CATALOG_DIR,
    CATALOG_LAYOUT_IDS,
    CatalogValidationError,
    derive_slot_capacity,
    format_catalog_for_prompt,
    load_catalog,
    validate_catalog_dict,
)

V01_ROOT = Path(__file__).resolve().parents[1]


def test_j1a_catalog_has_exact_10_core_layouts_and_valid_schema():
    cat = load_catalog()
    assert tuple(sorted(cat)) == tuple(sorted(CATALOG_LAYOUT_IDS))
    assert len(cat) == 10

    for lid, spec in cat.items():
        assert spec.id == lid
        assert spec.rhythm in {"dense", "normal", "breathing"}
        assert spec.use_when and spec.avoid_when
        group_slots = [s for s in spec.slots if s.kind == "group"]
        if spec.group_count is None:
            if spec.min_groups is not None and spec.max_groups is not None:
                assert len(group_slots) == spec.max_groups
                assert sum(1 for s in group_slots if s.required) == spec.min_groups
            else:
                assert len(group_slots) == 0
        else:
            assert len(group_slots) == spec.group_count
        # Non-overlapping slot boxes inside every catalog layout
        for i, a in enumerate(spec.slots):
            for b in spec.slots[i + 1 :]:
                ox = max(0.0, min(a.box.x_in + a.box.w_in, b.box.x_in + b.box.w_in) - max(a.box.x_in, b.box.x_in))
                oy = max(0.0, min(a.box.y_in + a.box.h_in, b.box.y_in + b.box.h_in) - max(a.box.y_in, b.box.y_in))
                assert ox * oy <= 0.01, f"{lid}: overlapping slots {a.slot_id} and {b.slot_id}"

    assert cat["two_column"].group_count == 2
    assert cat["three_card"].group_count == 3
    assert cat["four_card"].group_count == 4
    assert cat["timeline"].group_count is None
    assert cat["timeline"].min_groups == 3 and cat["timeline"].max_groups == 5


def test_j1a_hand_filled_capacity_is_rejected():
    raw = json.loads((CATALOG_DIR / "bullets.json").read_text(encoding="utf-8"))
    # Verify unmodified catalog entry passes
    spec = validate_catalog_dict(raw, source="bullets.json")
    assert spec.id == "bullets"

    # Perturbing any formula-derived capacity field must raise CatalogValidationError
    for field_name in ("min_chars", "ideal_chars", "max_chars", "max_items"):
        tampered = copy.deepcopy(raw)
        tampered["slots"][1][field_name] = int(tampered["slots"][1][field_name]) + 5
        with pytest.raises(CatalogValidationError, match="hand-filled"):
            validate_catalog_dict(tampered, source="tampered.json")


def test_j1a_group_count_mismatch_is_rejected():
    raw = json.loads((CATALOG_DIR / "two_column.json").read_text(encoding="utf-8"))
    tampered = copy.deepcopy(raw)
    tampered["group_count"] = 3
    with pytest.raises(CatalogValidationError, match="group_count"):
        validate_catalog_dict(tampered, source="bad_group.json")


def test_j1a_capacity_py_reads_from_catalog_as_single_source_of_truth():
    cat = load_catalog()
    assert set(LAYOUT_CAPACITY_SPECS) == set(CATALOG_LAYOUT_IDS)
    for lid, cspec in cat.items():
        cap_spec = get_layout_capacity(lid)
        assert cap_spec.layout_id == lid
        assert cap_spec.rhythm == cspec.rhythm
        assert cap_spec.group_count == cspec.group_count
        assert cap_spec.max_chars == cspec.max_total_content_chars()
        for sl in cspec.slots:
            derived = derive_slot_capacity(sl.kind, sl.box, sl.font_size_pt, required=sl.required)
            assert sl.max_chars == derived["max_chars"]
            assert sl.max_items == derived["max_items"]
    # Legacy alias lookup still resolves cleanly
    assert get_layout_capacity("two-content").layout_id == "two_column"
    assert get_layout_capacity("image-right").layout_id == "media_text"


def test_j1a_prompt_catalog_formatting_matches_presenton_style():
    text = format_catalog_for_prompt(with_schema=True)
    for idx, lid in enumerate(CATALOG_LAYOUT_IDS):
        assert f"### Slide Layout: {idx}" in text
        assert f"- Id: {lid}" in text
    assert "- Schema:" in text
    assert "group_count: 2" in text
    assert "group_count: 3" in text


def test_j1a_sources_md_exists_and_zero_copyleft_hits():
    sources_md = V01_ROOT / "third_party" / "SOURCES.md"
    assert sources_md.is_file()
    content = sources_md.read_text(encoding="utf-8")
    for required_upstream in ("presenton", "PPTAgent", "ppt-master", "pptx-from-layouts", "SlideSpeak", "slides_maker", "draco2", "owid/etl", "wbgapi"):
        assert required_upstream in content

    # Verify zero copyleft license hits across new third_party/SOURCES.md, docs/cap-jimi.md, and catalog files
    pat = re.compile(r"(?:a)?g" + r"pl", re.I)
    scan_paths = [
        sources_md,
        V01_ROOT / "docs" / "cap-jimi.md",
        V01_ROOT / "src" / "pptv01" / "f_layout" / "catalog.py",
        *sorted(CATALOG_DIR.glob("*.json")),
    ]
    for p in scan_paths:
        assert not pat.search(p.read_text(encoding="utf-8")), f"forbidden license token in {p}"
