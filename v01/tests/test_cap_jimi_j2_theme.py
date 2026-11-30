"""J2 tests: streamlined theme selection (no keywords, domain-category lint, fixed no-client fallback, runner_up + anti-pick, runner_up_missing audit)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from pptv01.contracts import (
    AssetRegistry,
    ProductionPlan,
    SlideAssetMapping,
    SlidePlan,
    UserInputRequests,
)
from pptv01.f_layout.select import LAYOUT_SELECTION_ARTIFACT
from pptv01.f_layout.stage import run_stage_f
from pptv01.llm import LLMOutputError
from pptv01.theme.select import NO_CLIENT_FALLBACK_RATIONALE, select_theme
from pptv01.theme.tokens import DEFAULT_THEME_ID, THEMES, load_selection_index
from tests.conftest import GOOD_A, GOOD_B
from tests.fakes import FakeClient

V01_ROOT = Path(__file__).resolve().parents[1]
RID = "20261130-000002-j2th"


def _collect_repo_prompt_corpus() -> list[tuple[str, str]]:
    """Collect topic/utterance strings from benchmark, fixtures, theme_holdout, and smoke."""
    corpus: list[tuple[str, str]] = []
    tasks_p = V01_ROOT / "benchmark" / "v1.0" / "tasks.json"
    if tasks_p.is_file():
        for t in json.loads(tasks_p.read_text(encoding="utf-8")).get("tasks", []):
            txt = str(t.get("utterance") or t.get("prompt") or "").strip()
            if txt:
                corpus.append((f"benchmark:{t.get('id')}", txt))
    holdout_p = V01_ROOT / "tests" / "fixtures" / "theme_holdout.json"
    if holdout_p.is_file():
        for c in json.loads(holdout_p.read_text(encoding="utf-8")).get("cases", []):
            corpus.append((f"holdout:{c.get('id')}", f"{c.get('topic','')} {c.get('purpose','')} {c.get('style','')}"))
    fx_pp = V01_ROOT / "fixtures" / "production_plan.json"
    if fx_pp.is_file():
        d = json.loads(fx_pp.read_text(encoding="utf-8"))
        corpus.append(("fixture:production_plan", f"{d.get('topic','')} {d.get('source_utterance','')}"))
    smoke_root = V01_ROOT / "smoke" / "agent-answers"
    if smoke_root.is_dir():
        for a_resp in sorted(smoke_root.glob("*/io/A_response_1.json")):
            d = json.loads(a_resp.read_text(encoding="utf-8"))
            corpus.append((f"smoke:{a_resp.parents[1].name}", f"{d.get('topic','')} {d.get('purpose','')} {d.get('style','')}"))
    return corpus


def test_j2_selection_index_has_zero_keywords_and_zero_repo_prompt_substrings():
    """selection-index.json must delete all keywords and contain zero benchmark/fixture topic substrings."""
    idx = load_selection_index()
    presets = idx["presets"]
    assert set(presets) == set(THEMES)

    corpus = _collect_repo_prompt_corpus()
    assert len(corpus) >= 50

    for tid, meta in presets.items():
        assert "keywords" not in meta, f"{tid} still has forbidden 'keywords' field"
        best_for = meta.get("best_for") or []
        avoid_for = meta.get("avoid_for") or []
        assert best_for and avoid_for, f"{tid} must declare non-empty best_for and avoid_for categories"
        for field_name, items in (("best_for", best_for), ("avoid_for", avoid_for)):
            for phrase in items:
                p_low = str(phrase).strip().casefold()
                assert p_low
                for src_id, text in corpus:
                    t_low = text.casefold()
                    assert p_low not in t_low, (
                        f"selection-index {tid}.{field_name} phrase {phrase!r} appears verbatim in {src_id}: {text!r}"
                    )


def test_j2_rule_select_theme_deleted_from_ast():
    src = (V01_ROOT / "src" / "pptv01" / "theme" / "select.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn_names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "_rule_select_theme" not in fn_names


def test_j2_no_client_fallback_always_returns_academic_default_honestly():
    for topic in ("精品手冲咖啡门店风味与烘焙工艺", "临床医院门诊流程优化", "量子计算与分布式算法"):
        pp = ProductionPlan(run_id=RID, source_utterance=f"制作关于{topic}的PPT。", **{**GOOD_A, "topic": topic})
        sel = select_theme(pp, client=None)
        assert sel.theme_id == DEFAULT_THEME_ID == "academic-default"
        assert sel.method == "keyword_fallback"
        assert sel.rationale.startswith("无模型兜底：固定 academic-default，未做关键词匹配")
        assert sel.rationale == NO_CLIENT_FALLBACK_RATIONALE
        assert sel.runner_up is None
        assert sel.runner_up_missing is False


def test_j2_client_validates_runner_up_and_rejects_avoid_for_anti_pick():
    medical_pp = ProductionPlan(
        run_id=RID,
        source_utterance="制作一份临床医院门诊糖尿病管理汇报。",
        **{**GOOD_A, "topic": "临床医院门诊糖尿病管理", "purpose": "clinical_seminar", "audience": "physicians", "style": "clinical_clean", "defaults_applied": []},
    )

    # 1. Anti-pick (warm-espresso avoids clinical healthcare & medicine) -> rejected, retried, succeeds on attempt 2
    client_anti = FakeClient([
        {"theme_id": "warm-espresso", "rationale": "暖色咖啡调性。", "runner_up": "academic-default"},
        {"theme_id": "medical-clinical", "rationale": "临床医学专题适配洁净青蓝医疗主题。", "runner_up": "academic-default"},
    ])
    sel = select_theme(medical_pp, client=client_anti)
    assert sel.theme_id == "medical-clinical"
    assert sel.runner_up == "academic-default"
    assert sel.runner_up_missing is False
    assert len(client_anti.calls) == 2

    # 2. Invalid runner_up (same as theme_id) -> rejected & retried
    client_same_ru = FakeClient([
        {"theme_id": "medical-clinical", "rationale": "适合医疗主题。", "runner_up": "medical-clinical"},
        {"theme_id": "medical-clinical", "rationale": "适合医疗主题。", "runner_up": "swiss-minimal"},
    ])
    sel2 = select_theme(medical_pp, client=client_same_ru)
    assert sel2.runner_up == "swiss-minimal"
    assert sel2.runner_up_missing is False
    assert len(client_same_ru.calls) == 2

    # 3. Unknown runner_up across both attempts -> raises LLMOutputError (never silently falls back)
    client_bad_ru = FakeClient([
        {"theme_id": "medical-clinical", "rationale": "适合医疗主题。", "runner_up": "ghost-theme"},
        {"theme_id": "medical-clinical", "rationale": "适合医疗主题。", "runner_up": "ghost-theme"},
    ])
    with pytest.raises(LLMOutputError):
        select_theme(medical_pp, client=client_bad_ru)


def test_j2_missing_runner_up_allowed_without_fabrication_and_recorded_in_layout_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Baote 2026-11-30 patch: legacy TH response without runner_up passes, leaves rationale untouched, records runner_up_missing=true."""
    monkeypatch.delenv("PPTV01_LAYOUT_SELECT", raising=False)
    pp = ProductionPlan(run_id=RID, source_utterance="做一个城市热岛效应研究汇报。", **GOOD_A)
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative=GOOD_B["narrative"],
        pages=[
            {"page_id": "S001", "status": "provisional", **{**GOOD_B["pages"][0], "page_role": "cover"}},
            {"page_id": "S002", "status": "provisional", **GOOD_B["pages"][1]},
        ],
    )
    reg = AssetRegistry(run_id=RID, assets=[])
    uir = UserInputRequests(run_id=RID, requests=[], summary="0 open")
    mp = SlideAssetMapping(run_id=RID, mappings=[], unused_assets=[])

    orig_rationale = "城市热岛属于城市生态与气候适应专题，契合森林生态主题调性。"
    ls_payload = {
        "pages": [
            {
                "page_id": "S001",
                "layout_id": "cover",
                "slot_map": {"title": sp.pages[0].title, "subtitle": sp.pages[0].key_points[0]},
                "reasoning": "封面页选 cover。",
                "runner_up": "statement",
            },
            {
                "page_id": "S002",
                "layout_id": "statement",
                "slot_map": {
                    "title": sp.pages[1].title,
                    "claim": sp.pages[1].headline,
                    "support": list(sp.pages[1].key_points),
                },
                "reasoning": "观点页选 statement。",
                "runner_up": "bullets",
            },
        ]
    }
    # Legacy TH response omits runner_up completely
    client = FakeClient([
        {"theme_id": "eco-canopy", "rationale": orig_rationale},
        ls_payload,
    ])
    design = run_stage_f(pp, sp, reg, uir, mp, tmp_path, client=client)
    assert design.theme_id == "eco-canopy"
    assert design.theme_rationale == orig_rationale  # MUST NOT fabricate a runner_up into rationale!

    sel_doc = json.loads((tmp_path / LAYOUT_SELECTION_ARTIFACT).read_text(encoding="utf-8"))
    assert sel_doc["theme_id"] == "eco-canopy"
    assert sel_doc["theme_runner_up"] is None
    assert sel_doc["runner_up_missing"] is True
