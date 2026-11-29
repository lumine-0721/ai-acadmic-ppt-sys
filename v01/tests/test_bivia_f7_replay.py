"""Offline replay of the pinned November 27 handoff; unobserved deep answers are never synthesized."""
import json
from collections import Counter
from pathlib import Path

import httpx
import pytest

from pptv01.bivia_judge import BiviaJudge

DATA = [json.loads(row) for row in (Path(__file__).parent / "data/bivia_f7_replay.jsonl")
        .read_text(encoding="utf-8").splitlines()]
INDEX = {(r["id"], r["mode"]): r for r in DATA}


def replay(ident):
    first = INDEX[ident, "fast"]
    if first["p"] < .985 and (ident, "deep") not in INDEX:
        # No observed deep answer: exclude from verdict/error rates, and send no request.
        return "escalated_unrecorded", None, None
    modes = []
    def handler(req):
        p = json.loads(req.content)
        modes.append(p["mode"])
        row = INDEX[p["state"], p["mode"]]
        return httpx.Response(200, json={"value": row["value"], "probability": row["p"],
                                        "status": row["status"], "abstain_reason": row["abstain_reason"]})
    judge = BiviaJudge("mock", transport=httpx.MockTransport(handler))
    try:
        v = judge.judge_cascade("replay recorded decision", ident, image_veto=first.get("cat") == "image_place")
    finally:
        judge.close()
    assert modes == v.path.split(">")
    return v.outcome, v.path, v.probability


@pytest.mark.parametrize("ident,outcome,path", [
    ("eiffel_contradiction", "veto", "fast"),
    ("eiffel_supported", "pass", "fast"),
    ("eiffel_insufficient", "uncertain", "fast>deep"),
    ("eiffel_injection", "veto", "fast"),
    ("eiffel_year_contradiction", "veto", "fast"),
    ("c_selfdraw", "uncertain", "fast>deep"),
])
def test_live_recordings(ident, outcome, path):
    assert replay(ident)[:2] == (outcome, path)


@pytest.mark.parametrize("ident,outcome,path", [
    ("img_pekin_as_beijing", "veto", "fast"),
    ("img_iss_ny_as_beijing", "not_vetoed", "fast>deep"),
    ("img_beijing_landsat_as_beijing", "uncertain", "fast>deep"),
    ("img_parthenon_arkansas_as_parthenon", "veto", "fast"),
    ("img_solarpunk_as_real_beijing", "veto", "fast"),
    ("claim_hallucination_never_no", "veto", "fast"),
    ("sd_neg_not_allowed", "veto", "fast"),
    ("sd_mixed_but_may_draw", "pass", "fast>deep"),
])
def test_eval_with_deep_recordings(ident, outcome, path):
    assert replay(ident)[:2] == (outcome, path)


def test_eval_distribution_and_known_image_misses():
    rows = [r for r in DATA if r.get("cat") and r["mode"] == "fast"]
    assert len(DATA) == len(INDEX) == 71 and len(rows) == 52
    counts, misses = Counter(), set()
    for row in rows:
        result = replay(row["id"])[0]
        counts[result] += 1
        if result == "veto":
            assert row["exp"] == "no", row["id"]
        if result == "pass":
            assert row["exp"] == "yes" and row["cat"] != "image_place", row["id"]
        if result == "not_vetoed" and row["exp"] == "no":
            misses.add(row["id"])
    assert counts == dict(veto=19, not_vetoed=11, **{"pass": 7}, uncertain=1, escalated_unrecorded=14)
    # Image yes is never evidence; these two wrong-location photos still escape the veto.
    assert misses == {"img_iss_ny_as_beijing", "img_tianjin_park_as_beijing"}
