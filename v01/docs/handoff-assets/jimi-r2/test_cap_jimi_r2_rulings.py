"""第 2 包 R0/R1 裁定锁：宝特给定原文，一字不改（GOAL 校验 sha256）。"""
from __future__ import annotations

from pathlib import Path

import pytest

from pptv01.contracts import (
    DesignElement,
    ElementKind,
    PageDesign,
    PageDesignEntry,
    SlidePlan,
    write_contract,
)
from pptv01.g_build.chart_rules import select_chart_type
from pptv01.llm import LLMOutputError
from pptv01.theme.select import select_theme
from pptv01.contracts import ProductionPlan
from tests.conftest import GOOD_A
from tests.fakes import FakeClient
from pptv01.grading.gates import check_gates
from pptv01.h_qa.occupancy import infer_page_role, score_occupancy


RID = "lumine-rulings"


def _page(pid: str, lid: str) -> PageDesignEntry:
    return PageDesignEntry(
        page_id=pid,
        layout_id=lid,
        layout_name=lid,
        elements=[
            DesignElement(
                element_id="title",
                kind=ElementKind.title,
                x_in=0.65,
                y_in=0.5,
                w_in=12.0,
                h_in=0.9,
                z_index=2,
                text=f"Title {pid}",
                font_size_pt=28.0,
            ),
            DesignElement(
                element_id="bullets",
                kind=ElementKind.bullet,
                x_in=0.65,
                y_in=1.8,
                w_in=11.0,
                h_in=2.5,
                z_index=2,
                text="• Point A",
                font_size_pt=18.0,
            ),
        ],
    )


def _slide_plan(lids: list[str]) -> SlidePlan:
    pages = [
        {
            "page_id": f"S{i:03d}",
            "title": f"Title S{i:03d}",
            "goal": "g",
            "key_points": ["p"],
            "content_summary": "s",
            "visual_intent": "v",
            "asset_needs": [],
            "status": "provisional",
        }
        for i, _ in enumerate(lids, 1)
    ]
    return SlidePlan(run_id=RID, status="provisional", narrative="ruling fixture", pages=pages)


def _write_deck(tmp_path: Path, lids: list[str]) -> None:
    write_contract(
        PageDesign(run_id=RID, pages=[_page(f"S{i:03d}", lid) for i, lid in enumerate(lids, 1)]),
        tmp_path / "page_design.json",
    )
    write_contract(_slide_plan(lids), tmp_path / "slide_plan.json")


def test_diversity_undertarget_fails_even_with_slide_plan(tmp_path: Path, monkeypatch) -> None:
    """Lumine ruling: under-target distinct count is FAIL even when slide_plan is present.

    Monkeypatch the realizable cap to 5 so this locks the FAIL path, not the
    honest-warning path used when eligibility itself is below the target.
    """
    import pptv01.grading.gates as gates_mod

    monkeypatch.setattr(gates_mod, "max_realizable_distinct_layouts", lambda *a, **k: 5)
    lids = ["cover", "section", "quote", "section", "quote", "section", "quote"]
    _write_deck(tmp_path, lids)
    g = {r.gate: r for r in check_gates(tmp_path).results}["layout_diversity"]
    assert g.status == "fail", g.detail
    assert "insufficient layout diversity" in (g.detail or "")


def test_diversity_at_eligibility_cap_is_honest_warning(tmp_path: Path) -> None:
    """Sparse pages that only qualify for fewer families than the target: hitting the cap is a warning."""
    lids = ["cover", "section", "quote", "section", "quote", "section", "quote"]
    _write_deck(tmp_path, lids)
    g = {r.gate: r for r in check_gates(tmp_path).results}["layout_diversity"]
    assert g.status == "warn", g.detail
    assert "realizable eligible" in (g.detail or "")


def test_full_visual_without_required_visual_is_not_occupancy_exempt() -> None:
    page = PageDesignEntry(
        page_id="S001",
        layout_id="full_visual",
        layout_name="full_visual",
        elements=[
            DesignElement(
                element_id="title",
                kind=ElementKind.title,
                x_in=0.6,
                y_in=0.3,
                w_in=12.0,
                h_in=0.7,
                text="全球排放趋势",
                font_size_pt=28.0,
            ),
        ],
    )
    role, exempt, _ = infer_page_role(page)
    occ = score_occupancy(page)
    assert role == "content" and exempt is False
    assert occ.exempt is False


def test_statement_with_support_bullets_within_max_is_still_exempt() -> None:
    # lumine: statement keeps "max only"; 3 short support bullets + title stay within statement max_items=4.
    page = PageDesignEntry(
        page_id="S001",
        layout_id="statement",
        layout_name="statement",
        elements=[
            DesignElement(
                element_id="title",
                kind=ElementKind.title,
                x_in=0.6,
                y_in=0.4,
                w_in=12.0,
                h_in=0.8,
                text="核心结论",
                font_size_pt=28.0,
            ),
            DesignElement(
                element_id="claim",
                kind=ElementKind.body,
                x_in=0.6,
                y_in=1.4,
                w_in=12.0,
                h_in=1.0,
                text="城市热岛效应在夜间最为显著",
                font_size_pt=20.0,
            ),
            DesignElement(
                element_id="support",
                kind=ElementKind.bullet,
                x_in=0.6,
                y_in=2.6,
                w_in=12.0,
                h_in=2.5,
                text="• 观测一\n• 观测二\n• 观测三",
                font_size_pt=16.0,
            ),
        ],
    )
    role, exempt, reason = infer_page_role(page)
    occ = score_occupancy(page)
    assert exempt is True and "breathing" in reason
    assert occ.exempt is True and occ.passed is True
    assert role == "statement"


def test_share_hint_with_absolute_counts_is_not_a_pie() -> None:
    sel = select_chart_type(
        ["华东", "华南", "华北", "西南"],
        [{"name": "销量", "values": [120.0, 95.0, 88.0, 64.0]}],
        title="各地区销量占比对比",
        hint="市场份额占比",
    )
    assert sel.chart_type == "column", sel
    assert sel.draco_rule == "categorical_column_default"


def test_non_numeric_series_values_do_not_crash_chart_selection() -> None:
    """Rule 5 used to do float(v) over the whole series and raise ValueError on '12%' / None."""
    sel = select_chart_type(
        ["华东", "华南", "华北"],
        [{"name": "销量", "values": ["12%", None, ""]}],
        title="各地区销量",
    )
    assert sel.chart_type in {"column", "bar"}
    assert sel.chart_type != "pie"


def test_j2_runner_up_anti_pick_is_rejected_and_retried() -> None:
    """warm-espresso avoids clinical healthcare; it must not be accepted as runner_up on a medical deck."""
    medical_pp = ProductionPlan(
        run_id=RID,
        source_utterance="制作一份临床医院门诊糖尿病管理汇报。",
        **{**GOOD_A, "topic": "临床医院门诊糖尿病管理", "purpose": "clinical_seminar", "audience": "physicians", "style": "clinical_clean", "defaults_applied": []},
    )
    client = FakeClient(
        [
            {
                "theme_id": "medical-clinical",
                "rationale": "临床医学专题适配洁净青蓝医疗主题。",
                "runner_up": "warm-espresso",
            },
            {
                "theme_id": "medical-clinical",
                "rationale": "临床医学专题适配洁净青蓝医疗主题。",
                "runner_up": "academic-default",
            },
        ]
    )
    sel = select_theme(medical_pp, client=client)
    assert sel.theme_id == "medical-clinical"
    assert sel.runner_up == "academic-default"


def test_j2_runner_up_anti_pick_across_both_attempts_raises() -> None:
    medical_pp = ProductionPlan(
        run_id=RID,
        source_utterance="制作一份临床医院门诊糖尿病管理汇报。",
        **{**GOOD_A, "topic": "临床医院门诊糖尿病管理", "purpose": "clinical_seminar", "audience": "physicians", "style": "clinical_clean", "defaults_applied": []},
    )
    client = FakeClient(
        [
            {
                "theme_id": "medical-clinical",
                "rationale": "临床医学专题适配洁净青蓝医疗主题。",
                "runner_up": "warm-espresso",
            },
            {
                "theme_id": "medical-clinical",
                "rationale": "临床医学专题适配洁净青蓝医疗主题。",
                "runner_up": "architectural-stone",
            },
        ]
    )
    with pytest.raises(LLMOutputError):
        select_theme(medical_pp, client=client)
