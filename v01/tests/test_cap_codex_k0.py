"""K0 accounting regressions; use only recorded/mock Bivia calls."""
from pptv01 import bivia_judge as bj
from pptv01.c_asset_requirements import run_stage_c
from pptv01.retrieval import DisabledResearch
from pptv01.runner import run_pipeline
from tests.conftest import GOOD_A, GOOD_B, GOOD_C, GOOD_TH
from tests.fakes import FakeClient
from tests.test_bivia_f7_cascade import answer, scripted
from tests.test_bivia_wiring import _c_inputs
from tests.test_runner import _test_render


def test_report_distinguishes_legacy_threshold_from_cascade(tmp_path):
    judge, sent = scripted([answer(p=.9849), answer(p=.90), answer(p=.985)] + [answer()] * 10,
                           threshold=.999)
    report, _ = run_pipeline("城市热岛", tmp_path, FakeClient([GOOD_A, GOOD_B, GOOD_C, GOOD_TH]),
                             research=DisabledResearch("offline"), bivia=judge, render_fn=_test_render)
    cfg = report.tool_config["bivia_judge"]
    assert "threshold" not in cfg and cfg["legacy_direct_threshold"] == .999
    assert cfg["threshold_applies_to"] == "judge_boolean direct calls only"
    assert (cfg["fast_decisive_p"], cfg["deep_min_p"]) == (bj.BIVIA_FAST_DECISIVE_P, bj.BIVIA_DEEP_MIN_P)
    assert [req["mode"] for req in sent[:3]] == ["fast", "deep", "fast"]
    assert cfg["stages"]["C"]["pass"] == 2


def test_one_logical_escalation_with_two_429_retries(monkeypatch):
    monkeypatch.setattr(bj, "_sleep", lambda _: None)
    monkeypatch.setattr(bj, "BIVIA_MAX_DEEP_CALLS_PER_RUN", 1)
    judge, sent = scripted([answer(p=.95), 429, 429, answer(), answer(p=.95)])
    stats = {}
    with bj.bivia_session(judge, stats, stage=True):
        assert judge.judge_cascade("q", "").outcome == "pass"
        assert judge.judge_cascade("q", "").reason == "deep_budget"
    assert [req["mode"] for req in sent] == ["fast", "deep", "deep", "deep", "fast"]
    assert stats["deep_escalations"] == 1 and stats["deep_http_attempts"] == 3


def test_reask_accepts_only_final_outcomes(tmp_path):
    judge, _ = scripted([answer("no"), answer(), answer(), answer()])
    stats = {}
    run_stage_c(*_c_inputs(), FakeClient([GOOD_C, GOOD_C]), tmp_path, bivia=judge, bivia_stats_out=stats)
    assert stats.get("veto", 0) == 0 and stats["pass"] == 2
    assert stats["reask_outcomes"] == {"veto": 1, "pass": 1}
    assert stats["calls"]["fast"] == 4
