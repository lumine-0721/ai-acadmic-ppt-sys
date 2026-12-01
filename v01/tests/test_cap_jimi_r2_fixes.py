"""R2 R0 regression tests: diversity gate fail with slide_plan, breathing exemption, pie ~100%, select.py rules, chart license honesty."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pptx import Presentation

from pptv01.contracts import (
    AssetRecord,
    AssetRegistry,
    AssetStatus,
    AssetType,
    DesignElement,
    ElementKind,
    PageDesign,
    PageDesignEntry,
    PageRole,
    PointGroup,
    ProductionPlan,
    SlideAssetMapping,
    SlidePage,
    SlidePlan,
    UserInputRequests,
    write_contract,
)
from pptv01.f_layout.select import (
    LAYOUT_SELECTION_ARTIFACT,
    rule_select_layouts,
    select_deck_layouts_ls,
    validate_ls_response,
)
from pptv01.f_layout.stage import run_stage_f
from pptv01.g_build.chart_rules import UNKNOWN_LICENSE_LABEL, select_chart_type
from pptv01.g_build.compile_ops import compile_deck_ops
from pptv01.g_pptx.stage import run_stage_g
from pptv01.grading.gates import check_gates
from pptv01.h_qa.occupancy import infer_page_role, score_occupancy
from pptv01.llm import LLMOutputError
from tests.conftest import GOOD_A, GOOD_B
from tests.fakes import FakeClient

RID = "20261130-000004-r2fx"


def _simple_design_page(pid: str, lid: str) -> PageDesignEntry:
    return PageDesignEntry(
        page_id=pid,
        layout_id=lid,
        layout_name=lid,
        elements=[
            DesignElement(element_id="title", kind=ElementKind.title, x_in=0.65, y_in=0.45, w_in=12.0, h_in=0.90, z_index=2, text=f"Title {pid}", font_size_pt=24.0),
            DesignElement(element_id="bullets", kind=ElementKind.bullet, x_in=0.65, y_in=1.60, w_in=11.5, h_in=3.80, z_index=2, text="• Point A\n• Point B", font_size_pt=16.0),
        ],
    )


def _diverse_7_slide_plan() -> SlidePlan:
    return SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="7-page deck with 5 realizable layouts.",
        pages=[
            SlidePage(page_id="S001", page_role=PageRole.cover, title="Cover", goal="g", key_points=["Subtitle"], content_summary="s", speaker_notes="S1 note. Second sentence.", visual_intent="cover"),
            SlidePage(page_id="S002", page_role=PageRole.section_divider, title="Sec", goal="g", key_points=["Intro"], content_summary="s", speaker_notes="S2 note. Second sentence.", visual_intent="section"),
            SlidePage(
                page_id="S003", page_role=PageRole.content, title="Two", goal="g",
                key_points=["A1", "B1"],
                groups=[PointGroup(heading="Left", points=["A1"]), PointGroup(heading="Right", points=["B1"])],
                content_summary="s", speaker_notes="S3 note. Second sentence.", visual_intent="two",
            ),
            SlidePage(
                page_id="S004", page_role=PageRole.content, title="Three", goal="g",
                key_points=["A1", "B1", "C1"],
                groups=[PointGroup(heading="G1", points=["A1"]), PointGroup(heading="G2", points=["B1"]), PointGroup(heading="G3", points=["C1"])],
                content_summary="s", speaker_notes="S4 note. Second sentence.", visual_intent="three",
            ),
            SlidePage(page_id="S005", page_role=PageRole.content, title="Bullets", goal="g", key_points=["P1", "P2", "P3"], content_summary="s", speaker_notes="S5 note. Second sentence.", visual_intent="list"),
            SlidePage(page_id="S006", page_role=PageRole.content, title="More", goal="g", key_points=["P1", "P2", "P3"], content_summary="s", speaker_notes="S6 note. Second sentence.", visual_intent="list"),
            SlidePage(page_id="S007", page_role=PageRole.summary, title="End", goal="g", key_points=["Final takeaway"], content_summary="s", speaker_notes="S7 note. Second sentence.", visual_intent="summary"),
        ],
    )


# --- R0-1 ---
def test_r2_diversity_under_target_fails_even_with_slide_plan(tmp_path: Path):
    sp = _diverse_7_slide_plan()
    write_contract(sp, tmp_path / "slide_plan.json")
    # Only 3 distinct layouts when realizable >= 5 -> MUST FAIL even though slide_plan.json is present!
    design = PageDesign(
        run_id=RID,
        pages=[
            _simple_design_page("S001", "cover"),
            _simple_design_page("S002", "bullets"),
            _simple_design_page("S003", "statement"),
            _simple_design_page("S004", "bullets"),
            _simple_design_page("S005", "statement"),
            _simple_design_page("S006", "bullets"),
            _simple_design_page("S007", "statement"),
        ],
    )
    write_contract(design, tmp_path / "page_design.json")
    gate = {r.gate: r for r in check_gates(tmp_path).results}["layout_diversity"]
    assert gate.status == "fail"
    assert "insufficient layout diversity" in gate.detail


def test_r2_adjacent_duplicate_is_warning_only(tmp_path: Path):
    design = PageDesign(
        run_id=RID,
        pages=[
            _simple_design_page("S001", "cover"),
            _simple_design_page("S002", "two_column"),
            _simple_design_page("S003", "two_column"),
            _simple_design_page("S004", "three_card"),
            _simple_design_page("S005", "bullets"),
            _simple_design_page("S006", "statement"),
        ],
    )
    write_contract(design, tmp_path / "page_design.json")
    gate = {r.gate: r for r in check_gates(tmp_path).results}["layout_diversity"]
    assert gate.status == "warn"
    assert "adjacent" in gate.detail


# --- R0-2 ---
def test_r2_full_visual_without_visual_not_exempt():
    page = PageDesignEntry(
        page_id="S002",
        layout_id="full_visual",
        layout_name="full_visual",
        elements=[
            DesignElement(element_id="title", kind=ElementKind.title, x_in=0.65, y_in=0.40, w_in=12.0, h_in=0.90, z_index=2, text="缺图全幅页", font_size_pt=24.0),
            DesignElement(element_id="takeaway", kind=ElementKind.body, x_in=0.65, y_in=1.55, w_in=11.0, h_in=0.60, z_index=2, text="仅有一行短结语而没有真实图片", font_size_pt=16.0),
        ],
    )
    role, exempt, _reason = infer_page_role(page)
    assert exempt is False
    assert role == "content"
    occ = score_occupancy(page)
    assert occ.exempt is False and occ.passed is False


def test_r2_statement_with_support_bullets_exempt_within_max():
    page = PageDesignEntry(
        page_id="S005",
        layout_id="statement",
        layout_name="statement",
        elements=[
            DesignElement(element_id="title", kind=ElementKind.title, x_in=0.65, y_in=0.42, w_in=12.0, h_in=0.95, z_index=2, text="核心结论", font_size_pt=24.0),
            DesignElement(element_id="claim", kind=ElementKind.body, x_in=0.85, y_in=2.10, w_in=11.6, h_in=1.10, z_index=2, text="把人工智能当作增效工具而非全知权威", font_size_pt=22.0),
            DesignElement(element_id="bullets", kind=ElementKind.bullet, x_in=0.85, y_in=3.40, w_in=11.6, h_in=1.20, z_index=2, text="• 关注数据隐私与公平\n• 保持人类最终把关", font_size_pt=16.0),
        ],
    )
    _role, exempt, reason = infer_page_role(page)
    assert exempt is True
    assert "breathing" in reason
    assert score_occupancy(page).passed is True


# --- R0-4 ---
def test_r2_pie_requires_sum_near_100():
    # Absolute quantities with "占比" in title MUST NOT become pie/doughnut
    s_abs = select_chart_type(["华东", "华南", "华北"], [{"name": "销量", "values": [120.0, 95.0, 88.0]}], title="各区销量占比对比")
    assert s_abs.chart_type not in ("pie", "doughnut")

    # Sums to 100 -> pie or doughnut
    s_100 = select_chart_type(["煤炭", "石油", "天然气", "新能源"], [{"name": "占比", "values": [40.0, 28.0, 18.0, 14.0]}])
    assert s_100.chart_type in ("pie", "doughnut")

    # Sums to 99 (within 100 +/- 1) -> pie or doughnut
    s_99 = select_chart_type(["A", "B", "C"], [{"name": "份额", "values": [33.0, 33.0, 33.0]}])
    assert s_99.chart_type in ("pie", "doughnut")

    # Sums to 95 (outside 100 +/- 1) -> NOT pie/doughnut
    s_95 = select_chart_type(["A", "B", "C"], [{"name": "份额", "values": [50.0, 30.0, 15.0]}])
    assert s_95.chart_type not in ("pie", "doughnut")


# --- R0-6 ---
def test_r2_ls_rule_fallback_is_validated():
    """rule_select_layouts outputs must pass validate_ls_response (incl. single-point statement & zero-point edge cases)."""
    pages = [
        SlidePage(page_id="S001", page_role=PageRole.cover, title="研究总览", goal="封面", key_points=["简要副标题"], content_summary="s", speaker_notes="开场。介绍主题。", visual_intent="cover"),
        SlidePage(page_id="S002", page_role=PageRole.quote_statement, title="极简焦点页", goal="强调", key_points=["核心判断一句"], content_summary="s", speaker_notes="核心结论。继续说明。", visual_intent="quote"),
        SlidePage(page_id="S003", page_role=PageRole.content, title="超长标题裁剪与单要点边界检验测试", headline="这是一个超过默认标题字数上限且需要自动裁剪为合法原文子句的长标题用来验证规则兜底必然过硬校验", goal="测试", key_points=["单要点内容用于检验 statement 留白回退"], content_summary="s", speaker_notes="单要点页。仅测试边界。", visual_intent="text"),
        SlidePage(page_id="S004", page_role=PageRole.content, title="常规多要点页", goal="列举", key_points=["第一条完整说明", "第二条完整说明", "第三条完整说明"], content_summary="s", speaker_notes="列举三条。说明细节。", visual_intent="bullets"),
    ]
    res = rule_select_layouts(pages, [[], [], [], []])
    assert res.method == "rule_fallback"
    raw_back = [
        {"page_id": c.page_id, "layout_id": c.layout_id, "slot_map": c.slot_map, "reasoning": c.reasoning, "runner_up": c.runner_up}
        for c in res.choices
    ]
    # Must pass validate_ls_response cleanly with zero errors
    validated, _warnings = validate_ls_response(raw_back, pages, [[], [], [], []])
    assert len(validated) == len(pages)
    # Single-point statement must not emit empty list for support slot
    s2 = res.by_page_id()["S002"]
    assert s2.layout_id == "statement"
    assert s2.slot_map.get("support") != []


def test_r2_ls_cover_role_requires_cover_layout():
    pages = [
        SlidePage(page_id="S001", page_role=PageRole.cover, title="研究报告封面", goal="封面", key_points=["第一条", "第二条", "第三条"], content_summary="s", speaker_notes="开场。介绍主题。", visual_intent="cover"),
    ]
    bad_raw = {
        "pages": [
            {
                "page_id": "S001",
                "layout_id": "bullets",
                "slot_map": {"title": "研究报告封面", "items": ["第一条", "第二条", "第三条"]},
                "reasoning": "误选 bullets。",
                "runner_up": "cover",
            }
        ]
    }
    with pytest.raises(ValueError, match="page_role='cover'"):
        validate_ls_response(bad_raw, pages, [[]])

    # Non-strict cover subtitle default slot_map must also respect cover.subtitle max_chars
    from pptv01.f_layout.catalog import get_catalog_layout
    from pptv01.f_layout.select import _default_slot_map_for_layout

    cover_spec = get_catalog_layout("cover")
    sub_slot = next(s for s in cover_spec.slots if s.slot_id == "subtitle")
    long_cover = SlidePage(
        page_id="S001",
        page_role=PageRole.cover,
        title="超长副标题封面",
        goal="封面",
        key_points=["这是一段刻意拉长的封面副标题第一要点文本用于触发字符上限裁剪"] * 4,
        content_summary="s",
        speaker_notes="开场。介绍主题。",
        visual_intent="cover",
    )
    smap = _default_slot_map_for_layout(long_cover, cover_spec, [], strict_cover_subtitle=False)
    sub_val = smap["subtitle"]
    sub_chars = sum(len(x) for x in sub_val) if isinstance(sub_val, list) else len(str(sub_val))
    assert sub_chars <= sub_slot.max_chars


def test_r2_ls_concise_is_enforced_or_removed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("PPTV01_LAYOUT_SELECT", raising=False)
    long_pt = "这是一段非常冗长的说明文字，故意超过精简模式的每页正文总字数预算上限，用来验证校验器真的拦截过长内容而不是忽略精简开关。"
    pages = [
        SlidePage(
            page_id="S001",
            page_role=PageRole.content,
            title="精简测试页",
            goal="检验 concise 预算",
            key_points=[long_pt, long_pt, long_pt],
            content_summary="s",
            speaker_notes="本页验证精简开关生效。第二句。",
            visual_intent="list",
        )
    ]
    over_budget_resp = {
        "pages": [
            {
                "page_id": "S001",
                "layout_id": "bullets",
                "slot_map": {"title": "精简测试页", "items": [long_pt, long_pt, long_pt]},
                "reasoning": "尝试放入超长要点。",
                "runner_up": "statement",
            }
        ]
    }
    client = FakeClient([over_budget_resp, over_budget_resp])
    with pytest.raises(LLMOutputError):
        select_deck_layouts_ls(pages, [[]], client=client, concise=True, concise_max_chars=80)
    # Prompt must explicitly explain concise_max_chars
    assert "concise_max_chars" in client.calls[0][0]["content"]


# --- R0-7 ---
def test_r2_chart_without_license_is_not_labelled_cc_by(tmp_path: Path):
    """Charts lacking verified license metadata must NEVER print 'CC BY 4.0'; must label unknown & record license_missing=true."""
    (tmp_path / "assets").mkdir()
    chart_payload = {
        "title": "Internal Survey Trend",
        "source": "Internal Lab Survey 2026",
        "source_name": "Internal Lab Survey 2026",
        "labels": ["2021", "2022", "2023", "2024"],
        "series": [{"name": "Score", "values": [62.0, 68.0, 74.0, 81.0]}],
    }
    raw = (json.dumps(chart_payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    rel = "assets/A001.json"
    (tmp_path / rel).write_bytes(raw)

    pp = ProductionPlan(run_id=RID, source_utterance="做一个内部调研数据汇报。", **GOOD_A)
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="单页图表测试。",
        pages=[
            {
                "page_id": "S001",
                "status": "provisional",
                **{
                    **GOOD_B["pages"][0],
                    "title": "内部调研年度趋势",
                    "headline": "2021 至 2024 年内部调研得分持续上升",
                    "key_points": ["连续四年保持增长趋势", "数据尚未核实开放协议"],
                    "speaker_notes": "本页展示内部调研年度得分走势。该数据集目前未声明具体开放许可协议。",
                },
            }
        ],
    )
    reg = AssetRegistry(
        run_id=RID,
        assets=[
            AssetRecord(
                asset_id="A001",
                status=AssetStatus.acquired,
                type=AssetType.chart_data,
                file_path=rel,
                source_url="https://example.org/internal-survey",
                source_name="Internal Lab Survey 2026",
                license_or_terms="unknown",
                author="Internal Lab",
                attribution="",
                sha256=hashlib.sha256(raw).hexdigest(),
                mime="application/json",
                retrieved_at="2026-11-30T14:00:00+08:00",
            )
        ],
    )
    uir = UserInputRequests(run_id=RID, requests=[], summary="0 open")
    mp = SlideAssetMapping(
        run_id=RID,
        mappings=[{"page_id": "S001", "asset_id": "A001", "usage": "内部调研趋势折线图", "accepted": True}],
        unused_assets=[],
    )

    pd = run_stage_f(pp, sp, reg, uir, mp, tmp_path)
    sel_doc = json.loads((tmp_path / LAYOUT_SELECTION_ARTIFACT).read_text(encoding="utf-8"))
    assert sel_doc["license_missing"] is True

    # Stage F caption must NOT fabricate CC BY 4.0 and must display UNKNOWN_LICENSE_LABEL
    s1_texts = "\n".join(e.text or "" for e in pd.pages[0].elements)
    assert "CC BY" not in s1_texts
    assert UNKNOWN_LICENSE_LABEL in s1_texts

    # compile_deck_ops must record license_missing=True and speaker notes license_missing=true without CC BY 4.0
    ops = compile_deck_ops(sp, pd, reg, uir, tmp_path)
    chart_op = next(o for o in ops.ops if o.kind.value == "add_chart")
    assert chart_op.params["license_missing"] is True
    assert "CC BY" not in str(chart_op.params["source_line"])
    assert UNKNOWN_LICENSE_LABEL in str(chart_op.params["source_line"])
    note_op = next(o for o in ops.ops if o.kind.value == "set_notes")
    assert "license_missing=true" in str(note_op.params["text"])
    assert "CC BY" not in str(note_op.params["text"])

    # python-pptx Stage G must also never print CC BY 4.0 and must record license_missing=true in notes
    pptx_path = run_stage_g(sp, pd, reg, uir, tmp_path)
    prs = Presentation(str(pptx_path))
    slide = prs.slides[0]
    slide_txt = "\n".join(sh.text_frame.text for sh in slide.shapes if getattr(sh, "has_text_frame", False))
    notes_txt = slide.notes_slide.notes_text_frame.text
    assert "CC BY" not in slide_txt and UNKNOWN_LICENSE_LABEL in slide_txt
    assert "CC BY" not in notes_txt and "license_missing=true" in notes_txt


def test_r2_ls_summary_role_is_constrained():
    """page_role=summary without bound visuals MUST be constrained to statement (rejects bullets/cover)."""
    pages = [
        SlidePage(
            page_id="S005",
            page_role=PageRole.summary,
            title="全篇研究结论与行动建议",
            goal="总结核心发现",
            key_points=["核心发现一：夜间热岛强度显著高于白昼", "核心发现二：绿地与水体协同降温最有效"],
            content_summary="s",
            speaker_notes="总结页回顾核心结论。给出后续规划建议。",
            visual_intent="summary",
        )
    ]
    bad_raw = {
        "pages": [
            {
                "page_id": "S005",
                "layout_id": "bullets",
                "slot_map": {
                    "title": "全篇研究结论与行动建议",
                    "body": ["核心发现一：夜间热岛强度显著高于白昼", "核心发现二：绿地与水体协同降温最有效"],
                },
                "reasoning": "尝试用 bullets 展示总结页。",
                "runner_up": "statement",
            }
        ]
    }
    with pytest.raises(ValueError, match="page_role='summary'"):
        validate_ls_response(bad_raw, pages, [[]])

    good_raw = {
        "pages": [
            {
                "page_id": "S005",
                "layout_id": "statement",
                "slot_map": {
                    "title": "全篇研究结论与行动建议",
                    "claim": "核心发现一：夜间热岛强度显著高于白昼",
                    "support": ["核心发现二：绿地与水体协同降温最有效"],
                },
                "reasoning": "summary 页落到留白聚焦的 statement 版式。",
                "runner_up": "bullets",
            }
        ]
    }
    validated, _warns = validate_ls_response(good_raw, pages, [[]])
    assert len(validated) == 1 and validated[0].layout_id == "statement"

    # Rule fallback also obeys the same constraint
    rule_res = rule_select_layouts(pages, [[]])
    assert rule_res.choices[0].layout_id == "statement"


def test_r2_chart_license_label_no_substring_false_positive():
    """Substring tokens like 'mit' in Smithsonian/Limited or prefixed '数据来源：' must NEVER bypass missing-license labelling."""
    from pptv01.g_build.chart_rules import format_chart_source_with_audit

    # Substring false positives (contain 'mit' inside words or institution names)
    for src in (
        "Smithsonian Institution",
        "Acme Analytics Limited",
        "Global Climate Committee",
        "MIT Energy Initiative",
        "数据来源：Smithsonian Institution",
        "数据来源：World Bank",
        "数据来源：Acme Limited",
    ):
        line, missing = format_chart_source_with_audit(src, "")
        assert missing is True, f"expected license_missing=True for {src!r}, got line={line!r}"
        assert UNKNOWN_LICENSE_LABEL in line, f"missing unknown label for {src!r}, got {line!r}"
        assert "CC BY" not in line
        assert line.startswith("数据来源：")
        assert not line.startswith("数据来源：数据来源：")

    # Explicit verified licenses must pass cleanly with license_missing=False
    line_mit, miss_mit = format_chart_source_with_audit("Internal Benchmark", "MIT")
    assert miss_mit is False and line_mit == "数据来源：Internal Benchmark（MIT）"

    line_cc, miss_cc = format_chart_source_with_audit("数据来源：World Bank（CC BY 4.0）", "")
    assert miss_cc is False and line_cc == "数据来源：World Bank（CC BY 4.0）"

    line_emb_mit, miss_emb_mit = format_chart_source_with_audit("Open Dataset (MIT License)", "")
    assert miss_emb_mit is False and UNKNOWN_LICENSE_LABEL not in line_emb_mit

    # Idempotent when UNKNOWN_LICENSE_LABEL is already present
    line_idem, miss_idem = format_chart_source_with_audit(f"数据来源：World Bank（{UNKNOWN_LICENSE_LABEL}）", "")
    assert miss_idem is True and line_idem.count(UNKNOWN_LICENSE_LABEL) == 1
