"""J3 tests: OWID + World Bank clients (offline recorded replays), Stage D dataset wiring, Draco 2 chart rules, python-pptx + COM 6 chart types, attribution & H QA."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE

from pptv01.contracts import (
    AssetRecord,
    AssetRegistry,
    AssetRequirement,
    AssetRequirements,
    AssetStatus,
    AssetType,
    DeckOp,
    DeckOpKind,
    DesignElement,
    ElementKind,
    PageDesign,
    PageDesignEntry,
    ProductionPlan,
    SlideAssetMapping,
    SlidePlan,
    UserInputRequests,
    write_contract,
)
from pptv01.d_retrieve.datasets import OwidClient, WorldBankClient
from pptv01.d_retrieve.stage import run_stage_d, services_from_env
from pptv01.g_build.chart_rules import format_chart_source_line, select_chart_type
from pptv01.g_build.compile_ops import compile_deck_ops
from pptv01.g_pptx.stage import run_stage_g
from pptv01.h_qa.inspect import classify_chart_shape, inspect_deck
from pptv01.renderers.powerpoint_com.constants import CHART_TYPE_MAP
from pptv01.renderers.powerpoint_com.executor import _add_chart_op
from pptv01.retrieval.backends import BackendError
from tests.conftest import GOOD_A, GOOD_B

V01_ROOT = Path(__file__).resolve().parents[1]
REPLAY_DIR = V01_ROOT / "tests" / "replay" / "cap_jimi"
RID = "20261130-000003-j3ch"


def _replay_transport() -> httpx.MockTransport:
    owid_search = (REPLAY_DIR / "owid_search_co2.json").read_text(encoding="utf-8")
    owid_meta = (REPLAY_DIR / "owid_co2.metadata.json").read_text(encoding="utf-8")
    owid_csv = (REPLAY_DIR / "owid_co2.csv").read_text(encoding="utf-8")
    wb_chn = (REPLAY_DIR / "worldbank_chn_urbanization.json").read_text(encoding="utf-8")

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "ourworldindata.org/api/search" in url:
            if "co2" in url.lower() or "carbon" in url.lower():
                return httpx.Response(200, text=owid_search, headers={"content-type": "application/json"})
            return httpx.Response(200, json={"results": [], "nbHits": 0}, headers={"content-type": "application/json"})
        if "ourworldindata.org/grapher/" in url and url.endswith(".metadata.json"):
            return httpx.Response(200, text=owid_meta, headers={"content-type": "application/json"})
        if "ourworldindata.org/grapher/" in url and ".csv" in url:
            return httpx.Response(200, text=owid_csv, headers={"content-type": "text/csv"})
        if "api.worldbank.org/v2/country/" in url and "SP.URB.TOTL.IN.ZS" in url:
            return httpx.Response(200, text=wb_chn, headers={"content-type": "application/json"})
        return httpx.Response(404, json={"error": f"unmocked replay URL: {url}"})

    return httpx.MockTransport(handler)


def test_j3_owid_client_replay_fetch_and_error_never_invents():
    with httpx.Client(transport=_replay_transport()) as http:
        client = OwidClient(http)
        hits, sc_search = client.search("全球 CO2 排放 1990-2020")
        assert sc_search.backend == "our_world_in_data"
        assert sc_search.status == "ok" and sc_search.hits >= 1
        assert hits[0].provider == "our_world_in_data"

        ds, scs = client.fetch_chart("annual-co2-emissions-per-country", entities=["World", "China"], year_min=1990, year_max=2023)
        assert len(scs) == 2 and all(c.status == "ok" for c in scs)
        assert ds.license_or_terms == "CC BY 4.0"
        assert "ourworldindata.org/grapher/annual-co2-emissions-per-country" in ds.source_url
        assert len(ds.chart_payload["labels"]) >= 5
        assert ds.chart_payload["labels"][0] == "1990"
        assert [s["name"] for s in ds.chart_payload["series"]] == ["World", "China"]
        assert all(isinstance(v, float) and v > 0 for s in ds.chart_payload["series"] for v in s["values"])

    # HTTP failure -> raises BackendError (never fabricates numbers)
    err_transport = httpx.MockTransport(lambda req: httpx.Response(503, text="service unavailable"))
    with httpx.Client(transport=err_transport) as http:
        with pytest.raises(BackendError):
            OwidClient(http).fetch_chart("annual-co2-emissions-per-country")


def test_j3_worldbank_client_replay_fetch_and_error_never_invents():
    with httpx.Client(transport=_replay_transport()) as http:
        client = WorldBankClient(http)
        hits = client.search("中国城镇化率变化趋势 2000-2023")
        assert hits and hits[0].identifier == "SP.URB.TOTL.IN.ZS" and hits[0].country_iso == "CHN"

        ds, sc = client.fetch_indicator("SP.URB.TOTL.IN.ZS", country_iso="CHN", year_min=2000, year_max=2023)
        assert sc.backend == "world_bank" and sc.status == "ok" and sc.hits >= 5
        assert ds.license_or_terms == "CC BY 4.0"
        assert "api.worldbank.org/v2/country/CHN/indicator/SP.URB.TOTL.IN.ZS" in ds.source_url
        assert ds.chart_payload["labels"][0] == "2000"
        assert ds.chart_payload["labels"][-1] == "2023"
        # Verify real World Bank 2023 China urbanization (~65.53%)
        assert 60.0 < ds.chart_payload["series"][0]["values"][-1] < 70.0

    # Empty / malformed World Bank payload -> raises BackendError (never fabricates numbers)
    empty_transport = httpx.MockTransport(lambda req: httpx.Response(200, json=[{"page": 1}, []]))
    with httpx.Client(transport=empty_transport) as http:
        with pytest.raises(BackendError):
            WorldBankClient(http).fetch_indicator("SP.URB.TOTL.IN.ZS", country_iso="CHN")


def test_j3_stage_d_acquires_real_datasets_and_respects_pptv01_datasets_none(tmp_path: Path):
    pp = ProductionPlan(
        run_id=RID,
        source_utterance="制作全球 CO2 排放与中国城镇化率数据分析 PPT。",
        **{**GOOD_A, "topic": "全球 CO2 排放与中国城镇化率分析"},
    )
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="两页实证数据展示。",
        pages=[
            {"page_id": "S001", "status": "provisional", **GOOD_B["pages"][0]},
            {"page_id": "S002", "status": "provisional", **GOOD_B["pages"][1]},
        ],
    )
    reqs = AssetRequirements(
        run_id=RID,
        requirements=[
            AssetRequirement(
                asset_id="A001",
                page_ids=["S001"],
                need_refs=["S001#1"],
                type=AssetType.chart_data,
                purpose="全球与中国 CO2 排放 1990-2020 趋势数据",
                targets=[{"name": "Global CO2 emissions", "entity_type": "dataset", "verification": "to_verify"}],
                query_hints=["co2 emissions per country"],
                priority="required",
                acceptance=["CC BY 4.0"],
            ),
            AssetRequirement(
                asset_id="A002",
                page_ids=["S002"],
                need_refs=["S002#1"],
                type=AssetType.table,
                purpose="中国城镇化率 2000-2023 年度数据表",
                targets=[{"name": "中国城镇化率", "entity_type": "dataset", "verification": "to_verify"}],
                query_hints=["中国城镇化率 SP.URB.TOTL.IN.ZS"],
                priority="required",
                acceptance=["CC BY 4.0"],
            ),
        ],
    )

    # 1. PPTV01_DATASETS=auto acquires real OWID + World Bank datasets with sha256 & CC BY 4.0
    run_on = tmp_path / "ds_on"
    run_on.mkdir()
    sv_on = services_from_env(
        {"PPTV01_ASSETS": "auto", "PPTV01_DATASETS": "auto", "PPTV01_RELEVANCE": "structural", "PPTV01_PIXEL_RULES": "off"},
        transport=_replay_transport(),
    )
    reg_on = run_stage_d(pp, sp, reqs, run_on, sv_on)
    by_id = {a.asset_id: a for a in reg_on.assets}
    assert by_id["A001"].status is AssetStatus.acquired
    assert by_id["A001"].license_or_terms == "CC BY 4.0"
    assert by_id["A001"].source_url and "ourworldindata.org" in by_id["A001"].source_url
    assert by_id["A001"].sha256 == hashlib.sha256((run_on / by_id["A001"].file_path).read_bytes()).hexdigest()
    assert by_id["A001"].candidates

    assert by_id["A002"].status is AssetStatus.acquired
    assert by_id["A002"].license_or_terms == "CC BY 4.0"
    assert by_id["A002"].source_url and "worldbank.org" in by_id["A002"].source_url
    tbl_json = json.loads((run_on / by_id["A002"].file_path).read_text(encoding="utf-8"))
    assert "columns" in tbl_json and "rows" in tbl_json and len(tbl_json["rows"]) >= 5

    # 2. PPTV01_DATASETS=none skips all dataset HTTP calls and marks missing cleanly
    called = []
    def fail_transport(req: httpx.Request) -> httpx.Response:
        called.append(str(req.url))
        return httpx.Response(500)

    run_off = tmp_path / "ds_off"
    run_off.mkdir()
    sv_off = services_from_env(
        {"PPTV01_ASSETS": "auto", "PPTV01_DATASETS": "none", "PPTV01_RELEVANCE": "structural", "PPTV01_PIXEL_RULES": "off"},
        transport=httpx.MockTransport(fail_transport),
    )
    reg_off = run_stage_d(pp, sp, reqs, run_off, sv_off)
    assert called == []
    assert all(a.status is AssetStatus.missing for a in reg_off.assets)


def test_j3_draco2_rule_table_selects_all_seven_data_visual_types():
    # 1. Time series -> line
    s_line = select_chart_type(["1990", "2000", "2010", "2020"], [{"name": "World", "values": [22.0, 25.0, 33.0, 35.0]}])
    assert s_line.chart_type == "line" and s_line.draco_rule == "temporal_line"

    # 2. Categorical > 6 categories -> bar
    s_bar_many = select_chart_type(["A", "B", "C", "D", "E", "F", "G"], [{"name": "Score", "values": [1, 2, 3, 4, 5, 6, 7]}])
    assert s_bar_many.chart_type == "bar" and s_bar_many.draco_rule == "categorical_bar_long_or_many"

    # 2b. Categorical long labels -> bar
    s_bar_long = select_chart_type(
        ["Very Long Department Label Alpha", "Very Long Department Label Beta", "Very Long Department Label Gamma"],
        [{"name": "Budget", "values": [12.0, 18.0, 15.0]}],
    )
    assert s_bar_long.chart_type == "bar" and s_bar_long.draco_rule == "categorical_bar_long_or_many"

    # 3. Compact categorical -> column
    s_col = select_chart_type(["华东", "华南", "华北", "西南"], [{"name": "销量", "values": [120.0, 95.0, 88.0, 64.0]}])
    assert s_col.chart_type == "column" and s_col.draco_rule == "categorical_column_default"

    # 4. Part-of-whole summing ~100% <= 6 -> pie
    s_pie = select_chart_type(["煤炭", "石油", "天然气", "可再生能源"], [{"name": "占比", "values": [40.0, 28.0, 18.0, 14.0]}])
    assert s_pie.chart_type == "pie" and s_pie.draco_rule == "part_of_whole_pie"

    # 5. Part-of-whole with doughnut hint -> doughnut
    s_donut = select_chart_type(["研发", "运营", "市场"], [{"name": "成本占比", "values": [50.0, 30.0, 20.0]}], hint="环形结构占比")
    assert s_donut.chart_type == "doughnut" and s_donut.draco_rule == "part_of_whole_doughnut"

    # 6. Two numeric variables -> scatter
    s_scatter = select_chart_type(
        ["12.5", "18.2", "24.0", "31.5"],
        [{"name": "GDP vs CO2", "x_values": [12.5, 18.2, 24.0, 31.5], "values": [3.2, 5.1, 6.8, 9.4]}],
        title="人均GDP与碳排放相关性散点",
    )
    assert s_scatter.chart_type == "scatter" and s_scatter.draco_rule == "bivariate_quantitative_scatter"

    # 7. Multidimensional exact values -> table
    s_tbl = select_chart_type(
        ["北京", "上海", "广州"],
        [{"name": f"指标{i}", "values": [1.0, 2.0, 3.0]} for i in range(1, 5)],
        hint="多维精确数值对照表",
    )
    assert s_tbl.chart_type == "table" and s_tbl.draco_rule == "multidim_exact_table"


def test_j3_all_six_chart_types_compile_pptx_attribution_and_h_qa_inspect(tmp_path: Path):
    """End-to-end compile_deck_ops + python-pptx + H QA across column, bar, line, pie, doughnut, scatter."""
    chart_cases: list[tuple[str, str, dict[str, Any], XL_CHART_TYPE]] = [
        (
            "A001", "line",
            {
                "title": "Global CO2 Emissions (Gt)", "source": "Our World in Data (CC BY 4.0)",
                "source_name": "Our World in Data", "license": "CC BY 4.0",
                "labels": ["1990", "2000", "2010", "2020"],
                "series": [{"name": "World", "values": [22.7, 25.5, 33.4, 34.8]}],
            },
            XL_CHART_TYPE.LINE_MARKERS,
        ),
        (
            "A002", "bar",
            {
                "title": "Emissions by Long Sector Name", "source": "World Bank Open Data (CC BY 4.0)",
                "source_name": "World Bank Open Data", "license": "CC BY 4.0",
                "labels": ["Electricity and Heat Production", "Manufacturing and Construction", "Transport Sector Emissions"],
                "series": [{"name": "Share", "values": [42.0, 24.0, 21.0]}],
            },
            XL_CHART_TYPE.BAR_CLUSTERED,
        ),
        (
            "A003", "column",
            {
                "title": "Regional Output", "source": "World Bank Open Data (CC BY 4.0)",
                "source_name": "World Bank Open Data", "license": "CC BY 4.0",
                "labels": ["East", "West", "North", "South"],
                "series": [{"name": "Index", "values": [82.0, 67.0, 74.0, 91.0]}],
            },
            XL_CHART_TYPE.COLUMN_CLUSTERED,
        ),
        (
            "A004", "pie",
            {
                "title": "Energy Mix Share", "source": "Our World in Data (CC BY 4.0)",
                "source_name": "Our World in Data", "license": "CC BY 4.0",
                "labels": ["Coal", "Oil", "Gas", "Renewables"],
                "series": [{"name": "Share %", "values": [36.0, 31.0, 23.0, 10.0]}],
            },
            XL_CHART_TYPE.PIE,
        ),
        (
            "A005", "doughnut",
            {
                "title": "Budget Breakdown 环形结构", "source": "World Bank Open Data (CC BY 4.0)",
                "source_name": "World Bank Open Data", "license": "CC BY 4.0",
                "hint": "doughnut",
                "labels": ["R&D", "Ops", "Infra"],
                "series": [{"name": "Share %", "values": [45.0, 35.0, 20.0]}],
            },
            XL_CHART_TYPE.DOUGHNUT,
        ),
        (
            "A006", "scatter",
            {
                "title": "GDP vs CO2 相关性散点", "source": "Our World in Data (CC BY 4.0)",
                "source_name": "Our World in Data", "license": "CC BY 4.0",
                "data_kind": "scatter",
                "labels": ["10.5", "20.0", "35.2", "50.8"],
                "series": [{"name": "Countries", "x_values": [10.5, 20.0, 35.2, 50.8], "values": [2.1, 4.4, 7.2, 11.5]}],
            },
            XL_CHART_TYPE.XY_SCATTER,
        ),
    ]

    (tmp_path / "assets").mkdir()
    asset_records: list[AssetRecord] = []
    sp_pages = []
    pd_pages = []
    for idx, (aid, expected_type, payload, _xl) in enumerate(chart_cases, 1):
        pid = f"S{idx:03d}"
        rel = f"assets/{aid}.json"
        raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        (tmp_path / rel).write_bytes(raw)
        asset_records.append(
            AssetRecord(
                asset_id=aid,
                status=AssetStatus.acquired,
                type=AssetType.chart_data,
                file_path=rel,
                source_url=f"https://ourworldindata.org/grapher/sample-{aid.lower()}",
                source_name=payload["source_name"],
                license_or_terms="CC BY 4.0",
                author=payload["source_name"],
                attribution=format_chart_source_line(payload["source_name"], "CC BY 4.0"),
                sha256=hashlib.sha256(raw).hexdigest(),
                mime="application/json",
                retrieved_at="2026-11-30T14:00:00+08:00",
            )
        )
        sp_pages.append({
            "page_id": pid,
            "status": "provisional",
            **{
                **GOOD_B["pages"][0],
                "title": payload["title"],
                "headline": f"{payload['title']} 呈现清晰量化规律。",
                "speaker_notes": f"本页展示 {payload['title']} 的公开实证数据。图中数据来自公开权威数据库并附完整许可出处。",
            },
        })
        pd_pages.append(
            PageDesignEntry(
                page_id=pid,
                layout_id="full_visual",
                layout_name="full_visual",
                elements=[
                    DesignElement(element_id="title", kind=ElementKind.title, x_in=0.65, y_in=0.40, w_in=12.0, h_in=0.85, z_index=2, text=payload["title"], font="Microsoft YaHei", font_size_pt=24.0, bold=True),
                    DesignElement(element_id="vis_1", kind=ElementKind.chart, x_in=0.85, y_in=1.50, w_in=11.6, h_in=4.80, z_index=2, asset_id=aid, asset_path=rel, role="chart"),
                ],
            )
        )

    sp = SlidePlan(run_id=RID, status="provisional", narrative="六类 Draco 图表全覆盖。", pages=sp_pages)
    pd = PageDesign(run_id=RID, theme_id="academic-default", pages=pd_pages)
    reg = AssetRegistry(run_id=RID, assets=asset_records)
    uir = UserInputRequests(run_id=RID, requests=[], summary="0 open")
    write_contract(sp, tmp_path / "slide_plan.json")
    write_contract(pd, tmp_path / "page_design.json")
    write_contract(reg, tmp_path / "asset_registry.json")
    write_contract(uir, tmp_path / "user_input_requests.json")

    # 1. compile_deck_ops selects all 6 Draco chart types + records draco_rule + source caption & speaker notes
    ops = compile_deck_ops(sp, pd, reg, uir, tmp_path)
    chart_ops = [o for o in ops.ops if o.kind is DeckOpKind.add_chart]
    assert [o.params["chart_type"] for o in chart_ops] == [c[1] for c in chart_cases]
    assert all(o.params.get("draco_rule") for o in chart_ops)
    note_ops = [o for o in ops.ops if o.kind is DeckOpKind.set_notes]
    assert all("数据来源：" in str(o.params["text"]) and "CC BY 4.0" in str(o.params["text"]) for o in note_ops)
    src_tb_ops = [o for o in ops.ops if o.kind is DeckOpKind.add_textbox and "数据来源：" in str(o.params.get("text", ""))]
    assert len(src_tb_ops) == 6

    # 2. python-pptx renders all 6 chart types natively + visible source caption + speaker notes
    deck_path = run_stage_g(sp, pd, reg, uir, tmp_path)
    prs = Presentation(str(deck_path))
    assert len(prs.slides) == 6
    for slide, (_aid, exp_name, _payload, exp_xl) in zip(prs.slides, chart_cases):
        chart_shapes = [sh for sh in slide.shapes if getattr(sh, "has_chart", False)]
        assert len(chart_shapes) == 1
        assert chart_shapes[0].chart.chart_type == exp_xl
        cname, n_ser = classify_chart_shape(chart_shapes[0])
        assert cname == exp_name and n_ser >= 1
        slide_texts = "\n".join(sh.text_frame.text for sh in slide.shapes if getattr(sh, "has_text_frame", False))
        assert "数据来源：" in slide_texts and "CC BY 4.0" in slide_texts
        notes_txt = slide.notes_slide.notes_text_frame.text
        assert "数据来源：" in notes_txt and "draco_rule=" in notes_txt

    # 3. Stage H QA inspect_deck recognizes all 6 chart types cleanly with zero chart issues
    qa_issues = inspect_deck(deck_path, slide_plan=sp, design=pd, reg=reg, uir=uir)
    chart_issues = [i for i in qa_issues if "chart" in i.description.lower()]
    assert not chart_issues, chart_issues


def test_j3_powerpoint_com_chart_op_supports_all_six_types_including_doughnut_and_scatter():
    """Verify COM executor _add_chart_op + CHART_TYPE_MAP across all 6 types without touching tests/fake_com.py."""
    assert CHART_TYPE_MAP["doughnut"] == -4120
    assert CHART_TYPE_MAP["scatter"] == -4169

    class _FakeCell:
        def __init__(self):
            self.Value = None

    class _FakeCells:
        def __init__(self):
            self.grid: dict[tuple[int, int], _FakeCell] = {}

        def __call__(self, r: int, c: int) -> _FakeCell:
            return self.grid.setdefault((r, c), _FakeCell())

        def ClearContents(self):
            self.grid.clear()

    class _FakeSheet:
        def __init__(self):
            self.Cells = _FakeCells()

    class _FakeWorkbook:
        def __init__(self):
            self.sheet = _FakeSheet()
            self.closed = False

        def Worksheets(self, idx: int):
            return self.sheet

        def Close(self, SaveChanges: bool = False):
            self.closed = True

    class _FakeChartData:
        def __init__(self):
            self.Workbook = _FakeWorkbook()

        def Activate(self):
            pass

    class _FakeChart:
        def __init__(self):
            self.HasTitle = False
            self.ChartTitle = type("T", (), {"Text": ""})()
            self.ChartData = _FakeChartData()
            self.source_range = ""

        def SetSourceData(self, rng: str):
            self.source_range = rng

    class _FakeChartShape:
        def __init__(self, xl_type: int):
            self.xl_type = xl_type
            self.Name = ""
            self.Chart = _FakeChart()

    class _FakeShapes:
        def __init__(self):
            self.created: list[_FakeChartShape] = []

        def AddChart2(self, style: int, xl_type: int, x: float, y: float, w: float, h: float):
            sh = _FakeChartShape(xl_type)
            self.created.append(sh)
            return sh

    fake_slide = type("FakeSlide", (), {"Shapes": _FakeShapes()})()
    for op_num, (ctype, expected_xl) in enumerate(
        (
            ("column", 51),
            ("bar", 57),
            ("line", 4),
            ("pie", 5),
            ("doughnut", -4120),
            ("scatter", -4169),
        ),
        start=1,
    ):
        op = DeckOp(
            op_id=f"OP{op_num:04d}",
            page_id="S001",
            kind=DeckOpKind.add_chart,
            element_id=f"vis_{ctype}",
            asset_id="A001",
            source_refs=["Our World in Data (CC BY 4.0)"],
            params={
                "shape_name": f"CHART_A001__{ctype}",
                "chart_type": ctype,
                "title": f"Test {ctype}",
                "categories": ["10.5", "20.5", "30.5"],
                "series": [{"name": "S1", "x_values": [10.5, 20.5, 30.5], "values": [40.0, 35.0, 25.0]}],
                "x_in": 1.0,
                "y_in": 1.5,
                "w_in": 6.0,
                "h_in": 4.0,
            },
        )
        sh, name = _add_chart_op(fake_slide, op)
        assert sh.xl_type == expected_xl
        assert name == f"CHART_A001__{ctype}"
        assert sh.Chart.source_range == "Sheet1!$A$1:$B$4"
        if ctype == "scatter":
            assert sh.Chart.ChartData.Workbook.sheet.Cells(2, 1).Value == 10.5
        else:
            assert sh.Chart.ChartData.Workbook.sheet.Cells(2, 1).Value == "10.5"
