"""Tests for J1c (R9-3 generic compile_layout, AST verification, layouts.py <= 800, breathing occupancy exemption)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from pptv01.contracts import PageDesign, PageRole, PointGroup, SlidePage, SlideStatus, load_contract
from pptv01.f_layout.catalog import CATALOG_LAYOUT_IDS, get_catalog_layout
from pptv01.f_layout.layouts import compile_layout
from pptv01.f_layout.validate import validate_page_geometry
from pptv01.h_qa.occupancy import CELL_VOID_MAX_FRACTION, CELL_VOID_MAX_IN, VOID_MAX_IN, check_deck_occupancy, score_occupancy
from pptv01.theme import ACADEMIC_DEFAULT_THEME, THEMES

V01_ROOT = Path(__file__).resolve().parents[1]
F_LAYOUT_DIR = V01_ROOT / "src" / "pptv01" / "f_layout"
SMOKE7_DIR = V01_ROOT / "tests" / "fixtures" / "smoke7_page_design"


def test_j1c_ast_no_deleted_symbols_no_void_or_fill_ratio_branch_and_line_budget():
    layouts_py = F_LAYOUT_DIR / "layouts.py"
    lines = layouts_py.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 800, f"layouts.py has {len(lines)} lines (> 800)"

    forbidden_defs = {
        "_score_layouts_for_page",
        "_column_cluster_underflows",
        "MIN_HORIZONTAL_CLUSTER_FILL_RATIO",
    }
    forbidden_cmp_names = {"VOID_MAX_IN", "VOID_MAX", "MIN_HORIZONTAL_CLUSTER_FILL_RATIO", "fill_ratio"}

    for py_path in sorted(F_LAYOUT_DIR.glob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                assert node.name not in forbidden_defs, f"{py_path.name}: forbidden definition {node.name}"
            if isinstance(node, ast.Name):
                assert node.id not in forbidden_defs, f"{py_path.name}: forbidden reference {node.id}"
            if isinstance(node, ast.Compare):
                # Reject any comparison against VOID_MAX / fill_ratio or 0.52 magic number
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name) and sub.id in forbidden_cmp_names:
                        raise AssertionError(f"{py_path.name}: forbidden layout-selection comparison against {sub.id}")
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, float) and abs(sub.value - 0.52) < 1e-9:
                        raise AssertionError(f"{py_path.name}: forbidden 0.52 fill-ratio comparison")


def test_j1c_compile_layout_compiles_all_8_catalog_layouts_and_aligns_group_row_height():
    page_two = SlidePage(
        page_id="S002",
        title="地表与大气热岛对比",
        page_role=PageRole.content,
        headline="地表与大气热岛在观测口径上存在系统差异",
        goal="对比两类口径",
        key_points=["地表热岛白昼峰值显著", "大气热岛夜间温差最明显"],
        groups=[
            PointGroup(heading="地表热岛", points=["卫星遥感反演地表辐射温度", "白昼受太阳辐射驱动峰值高", "空间分辨率可达百米级"]),
            PointGroup(heading="大气热岛", points=["气象站近地气温"]),
        ],
        content_summary="对比两类口径。",
        speaker_notes="本页对比地表与大气热岛观测口径的差异。",
        visual_intent="两栏对比",
        status=SlideStatus.provisional,
    )
    spec = get_catalog_layout("two_column")
    slot_map = {
        "title": page_two.headline,
        "group_1": {"heading": "地表热岛", "points": ["卫星遥感反演地表辐射温度", "白昼受太阳辐射驱动峰值高", "空间分辨率可达百米级"]},
        "group_2": {"heading": "大气热岛", "points": ["气象站近地气温"]},
    }
    entry = compile_layout(spec, slot_map, ACADEMIC_DEFAULT_THEME, page=page_two)
    assert entry.layout_id == "two_column"
    assert validate_page_geometry(entry) == []

    # Both cards in the row MUST share the exact same top y and height (equal-row intrinsic island, not stretched)
    cards = [e for e in entry.elements if e.element_id.startswith("bg_card_")]
    assert len(cards) == 2
    assert cards[0].y_in == cards[1].y_in
    assert cards[0].h_in == cards[1].h_in
    assert cards[0].h_in < spec.group_slots[0].box.h_in  # bounded intrinsic height, not stretched to full 4.5in

    # Verify all 10 catalog layouts compile cleanly with every theme token bundle
    for lid in CATALOG_LAYOUT_IDS:
        sp_spec = get_catalog_layout(lid)
        smap = {"title": "学术演示标准标题测试"}
        if lid == "statement":
            smap["claim"] = "核心研究结论清晰聚焦于单一陈述"
        elif lid == "bullets":
            smap["body"] = ["要点一：数据来源清晰可核查", "要点二：版式几何由目录声明"]
        elif lid == "two_column":
            smap["group_1"] = {"heading": "维度一", "points": ["观测口径明确"]}
            smap["group_2"] = {"heading": "维度二", "points": ["实验可复现"]}
        elif lid == "three_card":
            for i in (1, 2, 3):
                smap[f"group_{i}"] = {"heading": f"卡片 {i}", "points": [f"核心结论条目 {i}"]}
        elif lid == "four_card":
            for i in (1, 2, 3, 4):
                smap[f"group_{i}"] = {"heading": f"维度 {i}", "points": [f"关键指标条目 {i}"]}
        elif lid == "timeline":
            for i in (1, 2, 3, 4):
                smap[f"group_{i}"] = {"heading": f"阶段{i}：关键节点", "points": [f"阶段{i}执行成果"]}
        elif lid == "media_text":
            smap["body"] = ["右侧文字要点紧扣左侧实景图"]
        for theme in (ACADEMIC_DEFAULT_THEME, THEMES["tech-indigo"], THEMES["warm-espresso"]):
            compiled = compile_layout(sp_spec, smap, theme)
            assert compiled.layout_id == lid
            assert validate_page_geometry(compiled) == []


def test_j1c_occupancy_thresholds_unchanged_breathing_exempt_and_smoke7_still_fails():
    # Thresholds must stay untouched
    assert VOID_MAX_IN == 1.60
    assert CELL_VOID_MAX_IN == 1.25
    assert CELL_VOID_MAX_FRACTION == 0.45

    # Breathing catalog layout within declared max is exempt with explicit reason
    stmt_spec = get_catalog_layout("statement")
    stmt_entry = compile_layout(
        stmt_spec,
        {"title": "核心结论", "claim": "城市热岛效应在夜间最为显著"},
        ACADEMIC_DEFAULT_THEME,
    )
    occ = score_occupancy(stmt_entry)
    assert occ.passed is True
    assert occ.exempt is True
    assert "breathing" in occ.exempt_reason

    # Smoke7 legacy staircase fixtures MUST still fail occupancy (never accidentally exempted)
    failed_any = False
    for fx in sorted(SMOKE7_DIR.glob("*.json")):
        design = load_contract(PageDesign, fx)
        rep = check_deck_occupancy(design)
        if not rep.passed:
            failed_any = True
    assert failed_any, "smoke7 legacy staircase fixtures must still fail occupancy checks"
