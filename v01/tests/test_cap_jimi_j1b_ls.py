"""Tests for J1b (R9-2 Stage F LS layout selection: agent/LLM, hard validator, no silent fallback, rule_fallback)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pptv01.contracts import (
    AssetRegistry,
    PageRole,
    PointGroup,
    ProductionPlan,
    SlideAssetMapping,
    SlidePage,
    SlidePlan,
    SlideStatus,
    UserInputRequests,
)
from pptv01.f_layout.select import (
    LAYOUT_SELECTION_ARTIFACT,
    rule_select_layouts,
    select_deck_layouts_ls,
    validate_ls_response,
)
from pptv01.f_layout.stage import SlotItem, run_stage_f
from pptv01.llm import AgentClient, AwaitingAgentResponse, LLMOutputError
from tests.conftest import GOOD_A, GOOD_TH
from tests.fakes import FakeClient


def _sample_pages() -> tuple[ProductionPlan, SlidePlan]:
    plan = ProductionPlan(run_id="ls-demo", source_utterance="帮我做一个城市热岛效应的 PPT。", **GOOD_A)
    pages = [
        SlidePage(
            page_id="S001",
            title="城市热岛效应概览",
            page_role=PageRole.cover,
            headline="城市热岛效应：成因、观测与缓解策略",
            goal="开场引入主题",
            key_points=["城区气温长期高于周边郊区"],
            groups=[],
            content_summary="封面页。",
            speaker_notes="欢迎参加本次关于城市热岛效应的专题汇报，下面我们将从观测差异、形成机制与缓解路径三个维度展开。",
            visual_intent="封面标题页",
            status=SlideStatus.provisional,
        ),
        SlidePage(
            page_id="S002",
            title="地表与大气热岛对比",
            page_role=PageRole.content,
            headline="地表热岛与大气热岛在观测口径与峰值时段上存在系统差异",
            goal="对比两类观测口径",
            key_points=["地表热岛白昼峰值显著", "大气热岛夜间温差最明显"],
            groups=[
                PointGroup(heading="地表热岛", points=["遥感反演地表温度", "白昼峰值显著"]),
                PointGroup(heading="大气热岛", points=["气象站近地气温", "夜间温差最明显"]),
            ],
            content_summary="两组对比。",
            speaker_notes="本页将地表热岛与大气热岛并列对比，帮助听众明确遥感反演与气象站观测的口径区别。",
            visual_intent="两栏对比",
            status=SlideStatus.provisional,
        ),
        SlidePage(
            page_id="S003",
            title="三大缓解路径",
            page_role=PageRole.content,
            headline="绿地增湿、高反照率表面与通风廊道共同削弱城市热岛",
            goal="并列展示三类对策",
            key_points=["增加城市绿地与水体", "推广高反照率屋面材料", "打通城市通风廊道"],
            groups=[
                PointGroup(heading="蓝绿基础设施", points=["增加城市绿地与水体"]),
                PointGroup(heading="高反照率表面", points=["推广高反照率屋面材料"]),
                PointGroup(heading="通风廊道", points=["打通城市通风廊道"]),
            ],
            content_summary="三组并列。",
            speaker_notes="针对前述成因，工程实践主要围绕蓝绿空间、反射表面与风道规划三条并行路径推进。",
            visual_intent="三卡片网格",
            status=SlideStatus.provisional,
        ),
    ]
    sp = SlidePlan(run_id="ls-demo", status=SlideStatus.provisional, narrative="引入、对比、对策。", pages=pages)
    return plan, sp


def _valid_ls_payload() -> list[dict]:
    return [
        {
            "page_id": "S001",
            "layout_id": "cover",
            "slot_map": {
                "title": "城市热岛效应：成因、观测与缓解策略",
                "subtitle": "城区气温长期高于周边郊区",
            },
            "reasoning": "候选 cover / section_divider：本页为 page_role=cover 封面页，cover 胜过 section_divider。",
            "runner_up": "section_divider",
        },
        {
            "page_id": "S002",
            "layout_id": "two_column",
            "slot_map": {
                "title": "地表热岛与大气热岛在观测口径与峰值时段上存在系统差异",
                "group_1": {"heading": "地表热岛", "points": ["遥感反演地表温度", "白昼峰值显著"]},
                "group_2": {"heading": "大气热岛", "points": ["气象站近地气温", "夜间温差最明显"]},
            },
            "reasoning": "候选 two_column / bullets：本页含 2 个明确对比分组，two_column 胜过 bullets。",
            "runner_up": "bullets",
        },
        {
            "page_id": "S003",
            "layout_id": "three_card",
            "slot_map": {
                "title": "绿地增湿、高反照率表面与通风廊道共同削弱城市热岛",
                "group_1": {"heading": "蓝绿基础设施", "points": ["增加城市绿地与水体"]},
                "group_2": {"heading": "高反照率表面", "points": ["推广高反照率屋面材料"]},
                "group_3": {"heading": "通风廊道", "points": ["打通城市通风廊道"]},
            },
            "reasoning": "候选 three_card / bullets：本页含 3 个并行等权分组，three_card 胜过 bullets。",
            "runner_up": "bullets",
        },
    ]


def test_j1b_agent_ls_awaits_retries_and_never_silently_falls_back(monkeypatch, tmp_path):
    monkeypatch.delenv("PPTV01_LAYOUT_SELECT", raising=False)
    plan, sp = _sample_pages()
    io_dir = tmp_path / "io"
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    # 1. No LS_response_1.json -> MUST raise AwaitingAgentResponse (no silent fallback)
    with pytest.raises(AwaitingAgentResponse) as exc_info:
        select_deck_layouts_ls(sp.pages, [[], [], []], run_dir=run_dir, client=AgentClient(io_dir))
    assert exc_info.value.request_path.name == "LS_request_1.json"
    req1 = json.loads((io_dir / "LS_request_1.json").read_text(encoding="utf-8"))
    assert req1["stage"] == "LS"
    assert "### Slide Layout: 0" in req1["messages"][0]["content"]
    assert "8 步" in req1["messages"][0]["content"]

    # 2. Invalid LS_response_1.json (wrong layout for 2 groups) -> triggers LS_request_2.json with actionable error
    bad = _valid_ls_payload()
    bad[1]["layout_id"] = "bullets"
    bad[1]["slot_map"] = {"title": bad[1]["slot_map"]["title"], "body": ["地表热岛白昼峰值显著"]}
    bad[1]["runner_up"] = "statement"
    (io_dir / "LS_response_1.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(AwaitingAgentResponse) as retry_exc:
        select_deck_layouts_ls(sp.pages, [[], [], []], run_dir=run_dir, client=AgentClient(io_dir))
    assert retry_exc.value.request_path.name == "LS_request_2.json"
    req2 = json.loads((io_dir / "LS_request_2.json").read_text(encoding="utf-8"))
    assert "two_column" in req2["messages"][-1]["content"]

    # 3. Valid LS_response_2.json -> succeeds with method='agent' and persists llm_trace/LS.json
    (io_dir / "LS_response_2.json").write_text(json.dumps(_valid_ls_payload(), ensure_ascii=False), encoding="utf-8")
    res = select_deck_layouts_ls(sp.pages, [[], [], []], run_dir=run_dir, client=AgentClient(io_dir))
    assert res.method == "agent"
    assert [c.layout_id for c in res.choices] == ["cover", "two_column", "three_card"]
    trace = json.loads((run_dir / "llm_trace" / "LS.json").read_text(encoding="utf-8"))
    assert trace["stage"] == "LS" and len(trace["attempts"]) == 2


def test_j1b_llm_ls_in_run_stage_f_writes_layout_selection_and_never_falls_back(monkeypatch, tmp_path):
    monkeypatch.delenv("PPTV01_LAYOUT_SELECT", raising=False)
    plan, sp = _sample_pages()
    reg = AssetRegistry(run_id=plan.run_id, assets=[])
    uir = UserInputRequests(run_id=plan.run_id, requests=[])
    mp = SlideAssetMapping(run_id=plan.run_id, mappings=[], unused_assets=[])

    # Run 1: both attempts invalid -> MUST raise LLMOutputError (NO silent fallback to rule_fallback)
    bad = _valid_ls_payload()
    bad[0]["layout_id"] = "media_text"  # no visual asset -> hard error
    bad_client = FakeClient([GOOD_TH, bad, bad])
    with pytest.raises(LLMOutputError, match="requires a bound visual asset"):
        run_stage_f(plan, sp, reg, uir, mp, tmp_path / "fail_run", client=bad_client)
    assert (tmp_path / "fail_run" / "llm_trace" / "LS.json").is_file()

    # Run 2: valid TH + LS -> layout_selection.json written with method='llm'
    good_client = FakeClient([GOOD_TH, _valid_ls_payload()])
    run_dir = tmp_path / "ok_run"
    design = run_stage_f(plan, sp, reg, uir, mp, run_dir, client=good_client)
    assert [p.layout_id for p in design.pages] == ["cover", "two_column", "three_card"]
    ls_doc = json.loads((run_dir / LAYOUT_SELECTION_ARTIFACT).read_text(encoding="utf-8"))
    assert ls_doc["layout_method"] == "llm"
    assert [p["layout_id"] for p in ls_doc["pages"]] == ["cover", "two_column", "three_card"]
    assert all(p["reasoning"] and p["runner_up"] for p in ls_doc["pages"])
    assert all("LS(" in p.notes for p in design.pages)


def test_j1b_hard_validator_rejects_group_mismatch_char_budget_and_fabrication():
    _, sp = _sample_pages()

    # 1. Group count mismatch (three_card on 2-group slide)
    bad_grp = _valid_ls_payload()
    bad_grp[1]["layout_id"] = "three_card"
    with pytest.raises(ValueError, match="group_count=3"):
        validate_ls_response(bad_grp, sp.pages, [[], [], []])

    # 2. Missing visual on media_text
    bad_vis = _valid_ls_payload()
    bad_vis[0]["layout_id"] = "media_text"
    with pytest.raises(ValueError, match="requires a bound visual asset"):
        validate_ls_response(bad_vis, sp.pages, [[], [], []])

    # 3. Char budget violation (< min_chars) includes slot, budget, actual, and suggested alternatives
    bad_min = _valid_ls_payload()
    bad_min[0]["slot_map"]["title"] = "热"
    with pytest.raises(ValueError, match=r"S001\.title.*outside budget.*suggested alternatives"):
        validate_ls_response(bad_min, sp.pages, [[], [], []])

    # 4. Fabricated text not grounded in SlidePlan key_points / groups
    bad_fab = _valid_ls_payload()
    bad_fab[1]["slot_map"]["group_1"]["points"] = ["火星基地去年增长了 99%"]
    with pytest.raises(ValueError, match="no fabrication"):
        validate_ls_response(bad_fab, sp.pages, [[], [], []])


def test_j1b_adjacent_duplicate_emits_warning_only():
    _, sp = _sample_pages()
    p1 = sp.pages[0].model_copy(update={"page_role": PageRole.content, "groups": [], "key_points": ["城区气温长期高于周边郊区", "观测需区分尺度"]})
    p2 = p1.model_copy(update={"page_id": "S002"})
    payload = [
        {
            "page_id": "S001",
            "layout_id": "bullets",
            "slot_map": {"title": p1.headline, "body": list(p1.key_points)},
            "reasoning": "候选 bullets / statement：双条说明采用 bullets。",
            "runner_up": "statement",
        },
        {
            "page_id": "S002",
            "layout_id": "bullets",
            "slot_map": {"title": p2.headline, "body": list(p2.key_points)},
            "reasoning": "候选 bullets / statement：内容结构一致仍采用 bullets。",
            "runner_up": "statement",
        },
    ]
    choices, warnings = validate_ls_response(payload, [p1, p2], [[], []])
    assert [c.layout_id for c in choices] == ["bullets", "bullets"]
    assert any("adjacent duplicate" in w for w in warnings)


def test_j1b_explicit_rule_fallback_maps_8_steps(monkeypatch):
    _, sp = _sample_pages()
    # Explicit client=None -> rule_fallback
    res_none = select_deck_layouts_ls(sp.pages, [[], [], []], client=None, env={})
    assert res_none.method == "rule_fallback"
    assert [c.layout_id for c in res_none.choices] == ["cover", "two_column", "three_card"]

    # Explicit PPTV01_LAYOUT_SELECT=rule even with client -> rule_fallback without calling client
    fake = FakeClient([])
    res_rule = select_deck_layouts_ls(sp.pages, [[], [], []], client=fake, env={"PPTV01_LAYOUT_SELECT": "rule"})
    assert res_rule.method == "rule_fallback"
    assert fake.calls == []

    # Visual page with minimal text -> full_visual; visual page with 3 points -> media_text
    chart_vis = [SlotItem(slot_type="chart", asset_id="A001", request_id=None, asset_path="assets/A001.json", label="趋势图")]
    p_full = sp.pages[1].model_copy(update={"groups": [], "key_points": ["近三十年排放持续上升"]})
    p_media = sp.pages[1].model_copy(
        update={"page_id": "S004", "groups": [], "key_points": ["工业排放占主体", "能源结构转型加速", "区域差异持续扩大"]}
    )
    res_vis = rule_select_layouts([p_full, p_media], [chart_vis, chart_vis])
    assert [c.layout_id for c in res_vis.choices] == ["full_visual", "media_text"]
