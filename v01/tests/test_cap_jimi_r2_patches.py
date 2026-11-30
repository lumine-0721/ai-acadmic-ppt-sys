"""R1 regression & gap tests for the 8 verified R2 bug patches + 3 coverage gaps."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pptx import Presentation

from pptv01.contracts import (
    AssetRecord,
    AssetRegistry,
    AssetRequirement,
    AssetRequirements,
    AssetStatus,
    AssetType,
    DesignElement,
    ElementKind,
    MappingEntry,
    PageDesign,
    PageDesignEntry,
    ProductionPlan,
    SlideAssetMapping,
    SlidePlan,
    UserInputRequests,
    write_contract,
)
from pptv01.d_retrieve.stage import run_stage_d, services_from_env
from pptv01.e_mapping.stage import MappingRuleError, build_mapping
from pptv01.e_mapping.validate import validate_mapping
from pptv01.f_layout.catalog import load_catalog
from pptv01.g_pptx.stage import DeckGenerationError, _add_diagram_json_element
from pptv01.grading.gates import DeclaredStructuralLoadError, _check_pptx_visual_gates, _load_declared_structural_names
from pptv01.h_qa.occupancy import VOID_MAX_IN, infer_page_role, score_occupancy
from pptv01.renderers.powerpoint_com.constants import MSO_TRUE
from pptv01.renderers.powerpoint_com.measure import measure_presentation
from pptv01.renderers.protocol import RenderExecutionError
from pptv01.theme.tokens import contrast_ratio, load_theme_library
from tests.conftest import GOOD_A, GOOD_B

RID = "20261130-000011-r2p1"


# ---------------------------------------------------------------------------
# R1-1: Empty content band must NOT pass occupancy
# ---------------------------------------------------------------------------


def test_r2_occupancy_empty_content_page_is_flagged():
    page = PageDesignEntry(
        page_id="S002",
        layout_id="bullets",
        elements=[
            DesignElement(
                element_id="S002_title",
                kind=ElementKind.title,
                x_in=0.65,
                y_in=0.45,
                w_in=12.0,
                h_in=0.72,
                text="只有标题没有正文的页面",
                font_size_pt=28.0,
            ),
        ],
        notes="Empty content band test",
    )
    res = score_occupancy(page)
    assert res.exempt is False
    assert res.max_void_in >= VOID_MAX_IN
    assert res.passed is False


# ---------------------------------------------------------------------------
# R1-2: Legacy diagram JSON overflow raises instead of silently dropping nodes
# ---------------------------------------------------------------------------


def test_r2_stage_g_diagram_overflow_raises(tmp_path: Path):
    diag_file = tmp_path / "assets" / "A001.json"
    diag_file.parent.mkdir(parents=True, exist_ok=True)
    diag_file.write_text(
        json.dumps(
            {
                "nodes": [{"id": f"n{i}", "label": f"Node {i}"} for i in range(12)],
                "edges": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    el = DesignElement(
        element_id="S002_diagram",
        kind=ElementKind.image,
        x_in=0.65,
        y_in=1.5,
        w_in=4.0,
        h_in=3.0,
        asset_id="A001",
        asset_path="assets/A001.json",
    )
    with pytest.raises(DeckGenerationError) as ei:
        _add_diagram_json_element(slide, el, tmp_path)
    msg = str(ei.value)
    assert "12" in msg
    assert "do not silently drop nodes" in msg


# ---------------------------------------------------------------------------
# R1-3: Stage E mapping rejects fabricated request_id
# ---------------------------------------------------------------------------


def test_r2_mapping_with_fabricated_request_id_rejected(tmp_path: Path):
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="映射校验测试。",
        pages=[{"page_id": "S001", "status": "provisional", **GOOD_B["pages"][0]}],
    )
    img_path = tmp_path / "assets" / "A001.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    img_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    img_path.write_bytes(img_bytes)
    import hashlib
    reg = AssetRegistry(
        run_id=RID,
        assets=[
            AssetRecord(
                asset_id="A001",
                type=AssetType.image,
                status=AssetStatus.acquired,
                file_path="assets/A001.png",
                source_name="Wikimedia Commons",
                license_or_terms="CC BY 4.0",
                author="Test Author",
                attribution="Test Author, CC BY 4.0",
                source_url="https://example.org/a001.png",
                retrieved_at="2026-11-30T00:00:00Z",
                sha256=hashlib.sha256(img_bytes).hexdigest(),
                mime="image/png",
                width=800,
                height=600,
            )
        ],
    )
    mapping = SlideAssetMapping(
        run_id=RID,
        mappings=[
            MappingEntry(
                page_id="S001",
                asset_id="A001",
                request_id="U999",
                usage="hero_visual",
                accepted=True,
            )
        ],
    )
    uir = UserInputRequests(run_id=RID, requests=[])
    problems = validate_mapping(mapping, sp, reg, uir, tmp_path)
    joined = "\n".join(problems)
    assert "request_id" in joined
    assert "U999" in joined

    pp = ProductionPlan(
        run_id=RID,
        source_utterance="映射校验测试。",
        **GOOD_A,
    )
    raw = {
        "mappings": [
            {
                "page_id": "S001",
                "asset_id": "A001",
                "request_id": "U999",
                "usage": "展示系统总体架构以支撑第一页论点",
                "accepted": True,
            }
        ],
        "unused_assets": [],
    }
    with pytest.raises(MappingRuleError) as ei:
        build_mapping(raw, pp, sp, reg, uir, tmp_path)
    assert "request_id" in str(ei.value)
    assert "U999" in str(ei.value)


# ---------------------------------------------------------------------------
# R1-4: Theme graph_colors never includes background and contrasts > 1.2
# ---------------------------------------------------------------------------


def test_r2_theme_graph_series_excludes_background():
    themes = load_theme_library()
    assert len(themes) >= 8
    for tid, tok in themes.items():
        bg = tok.background.upper()
        pri = tok.primary.upper()
        series_upper = [c.upper() for c in tok.graph_colors]
        assert bg not in series_upper, f"{tid}: background {bg} leaked into graph_colors"
        assert pri in series_upper, f"{tid}: primary {pri} missing from graph_colors"
        for c in tok.graph_colors:
            ratio = contrast_ratio(c, tok.background)
            assert ratio > 1.2, f"{tid}: color {c} vs background {tok.background} has low contrast {ratio:.2f}"


# ---------------------------------------------------------------------------
# R1-5: Corrupt deck_ops.json fails no_fabricated_visuals (never silently falls back)
# ---------------------------------------------------------------------------


def _make_minimal_pptx_and_reg(run_dir: Path) -> tuple[Path, AssetRegistry]:
    run_dir.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tb = slide.shapes.add_textbox(100000, 100000, 2000000, 500000)
    tb.name = "S001_title"
    tb.text_frame.text = "Title"
    pptx_path = run_dir / "deck.pptx"
    prs.save(str(pptx_path))
    reg = AssetRegistry(run_id=RID, assets=[])
    return pptx_path, reg


def test_r2_corrupt_deck_ops_fails_no_fabricated(tmp_path: Path):
    run_dir = tmp_path / "corrupt_with_pd"
    pptx_path, reg = _make_minimal_pptx_and_reg(run_dir)
    # Write a valid page_design.json alongside corrupt deck_ops.json
    pd = PageDesign(
        run_id=RID,
        pages=[
            PageDesignEntry(
                page_id="S001",
                layout_id="cover",
                elements=[
                    DesignElement(
                        element_id="S001_title",
                        kind=ElementKind.title,
                        x_in=0.65,
                        y_in=1.0,
                        w_in=10.0,
                        h_in=1.0,
                        text="Title",
                        font_size_pt=28.0,
                    )
                ],
            )
        ],
    )
    write_contract(pd, run_dir / "page_design.json")
    (run_dir / "deck_ops.json").write_text("{corrupt json", encoding="utf-8")

    with pytest.raises(DeclaredStructuralLoadError):
        _load_declared_structural_names(run_dir)

    gates = {g.gate: g for g in _check_pptx_visual_gates(run_dir, reg, None, None)}
    nf = gates["no_fabricated_visuals"]
    assert nf.status == "fail"
    assert "deck_ops.json invalid/unreadable" in nf.detail


def test_r2_corrupt_deck_ops_without_page_design_no_fallback_whitelist(tmp_path: Path):
    run_dir = tmp_path / "corrupt_no_pd"
    _pptx_path, reg = _make_minimal_pptx_and_reg(run_dir)
    (run_dir / "deck_ops.json").write_text("NOT VALID JSON", encoding="utf-8")

    with pytest.raises(DeclaredStructuralLoadError):
        _load_declared_structural_names(run_dir)

    gates = {g.gate: g for g in _check_pptx_visual_gates(run_dir, reg, None, None)}
    nf = gates["no_fabricated_visuals"]
    assert nf.status == "fail"
    assert "deck_ops.json invalid/unreadable" in nf.detail


# ---------------------------------------------------------------------------
# R1-6: PowerPoint COM measurement raises on BoundHeight error, tolerates Font error
# ---------------------------------------------------------------------------


class _FakeFont:
    def __init__(self, *, fail_access: bool = False):
        self._fail_access = fail_access

    @property
    def Name(self) -> str:
        if self._fail_access:
            raise RuntimeError("font lookup COM failure")
        return "Arial"

    @property
    def NameFarEast(self) -> str:
        if self._fail_access:
            raise RuntimeError("font lookup COM failure")
        return "Microsoft YaHei"

    @property
    def Size(self) -> float:
        if self._fail_access:
            raise RuntimeError("font lookup COM failure")
        return 18.0


class _FakeTextRange:
    def __init__(self, *, fail_bound: bool = False, fail_font: bool = False):
        self.Text = "Sample measured heading"
        self._fail_bound = fail_bound
        self._fail_font = fail_font

    @property
    def BoundWidth(self) -> float:
        if self._fail_bound:
            raise RuntimeError("BoundWidth COM failure")
        return 240.0

    @property
    def BoundHeight(self) -> float:
        if self._fail_bound:
            raise RuntimeError("BoundHeight COM failure")
        return 32.0

    @property
    def Font(self) -> _FakeFont:
        if self._fail_font:
            raise RuntimeError("Font property COM failure")
        return _FakeFont()


class _FakeTextFrame2:
    def __init__(self, *, fail_bound: bool = False, fail_font: bool = False):
        self.HasText = MSO_TRUE
        self.AutoSize = 0
        self.TextRange = _FakeTextRange(fail_bound=fail_bound, fail_font=fail_font)


class _FakeShape:
    def __init__(self, name: str, *, fail_bound: bool = False, fail_font: bool = False):
        self.Id = 101
        self.Name = name
        self.HasTextFrame = MSO_TRUE
        self.Width = 300.0
        self.Height = 40.0
        self.TextFrame2 = _FakeTextFrame2(fail_bound=fail_bound, fail_font=fail_font)


class _FakeSlide:
    def __init__(self, shapes: list[_FakeShape]):
        self.Shapes = shapes


class _FakeSlides:
    def __init__(self, slides: list[_FakeSlide]):
        self._slides = slides
        self.Count = len(slides)

    def __call__(self, idx: int) -> _FakeSlide:
        return self._slides[idx - 1]


class _FakePres:
    def __init__(self, slides: list[_FakeSlide]):
        self.Slides = _FakeSlides(slides)
        self.Fonts: list[Any] = []
        self.closed = False

    def Close(self) -> None:
        self.closed = True


class _FakePresentations:
    def __init__(self, pres: _FakePres):
        self._pres = pres

    def Open(self, *_args: Any, **_kwargs: Any) -> _FakePres:
        return self._pres


class _FakeApp:
    def __init__(self, pres: _FakePres):
        self.Version = "16.0"
        self.Build = "0"
        self.Presentations = _FakePresentations(pres)

    def Quit(self) -> None:
        pass


def test_r2_measure_raises_when_boundheight_fails(tmp_path: Path):
    pptx_path = tmp_path / "dummy.pptx"
    pptx_path.write_bytes(b"PK\x03\x04dummy")
    pres = _FakePres([_FakeSlide([_FakeShape("S001_title", fail_bound=True)])])
    with pytest.raises(RenderExecutionError) as ei:
        measure_presentation(pptx_path, page_ids=["S001"], app_factory=lambda: _FakeApp(pres))
    assert "failed to measure shape" in str(ei.value)
    assert "S001_title" in str(ei.value)


def test_r2_measure_still_records_shape_when_font_lookup_fails(tmp_path: Path):
    pptx_path = tmp_path / "dummy.pptx"
    pptx_path.write_bytes(b"PK\x03\x04dummy")
    pres = _FakePres([_FakeSlide([_FakeShape("S001_title", fail_font=True)])])
    res = measure_presentation(pptx_path, page_ids=["S001"], app_factory=lambda: _FakeApp(pres))
    assert len(res.measurements) == 1
    m = res.measurements[0]
    assert m.shape_name == "S001_title"
    assert m.font_name == ""
    assert m.bound_h_pt == 32.0


# ---------------------------------------------------------------------------
# R1-9: Three coverage gaps
# ---------------------------------------------------------------------------


def test_r2_owid_search_404_recorded_as_no_results(tmp_path: Path):
    pp = ProductionPlan(
        run_id=RID,
        source_utterance="制作非标准主题指标分析 PPT。",
        **{**GOOD_A, "topic": "罕见外太空地质指标"},
    )
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="单页数据查询。",
        pages=[{"page_id": "S001", "status": "provisional", **GOOD_B["pages"][0]}],
    )
    reqs = AssetRequirements(
        run_id=RID,
        requirements=[
            AssetRequirement(
                asset_id="A001",
                page_ids=["S001"],
                need_refs=["S001#1"],
                type=AssetType.chart_data,
                purpose="外太空未知指标历史变化",
                targets=[{"name": "Exotic nonexistent metric", "entity_type": "dataset", "verification": "to_verify"}],
                query_hints=["exotic_nonexistent_metric_xyz"],
                priority="required",
                acceptance=["CC BY 4.0"],
            )
        ],
    )

    def handler(req: httpx.Request) -> httpx.Response:
        if "ourworldindata.org/api/search" in str(req.url):
            return httpx.Response(404, text="not found")
        return httpx.Response(404, text="not found")

    sv = services_from_env(
        {"PPTV01_ASSETS": "auto", "PPTV01_DATASETS": "auto", "PPTV01_RELEVANCE": "structural", "PPTV01_PIXEL_RULES": "off"},
        transport=httpx.MockTransport(handler),
    )
    reg = run_stage_d(pp, sp, reqs, tmp_path, sv)
    owid_calls = [c for c in reg.sources if c.backend == "our_world_in_data"]
    assert owid_calls, "expected at least one OWID search SourceCall"
    assert all(c.status == "no_results" for c in owid_calls)
    assert len(reg.assets) == 1
    assert reg.assets[0].status is AssetStatus.missing
    assert not list((tmp_path / "assets").glob("A001*"))


def test_r2_occ_cover_with_bullets_not_exempt():
    page = PageDesignEntry(
        page_id="S001",
        layout_id="cover",
        elements=[
            DesignElement(
                element_id="S001_title",
                kind=ElementKind.title,
                x_in=0.65,
                y_in=1.5,
                w_in=11.0,
                h_in=1.2,
                text="封面标题",
                font_size_pt=36.0,
            ),
            DesignElement(
                element_id="S001_bullets",
                kind=ElementKind.bullet,
                x_in=0.65,
                y_in=3.0,
                w_in=11.0,
                h_in=2.0,
                text="• 非法放进封面的要点一\n• 非法放进封面的要点二",
                font_size_pt=18.0,
            ),
        ],
    )
    assert infer_page_role(page) == ("content", False, "")


def test_r2_occ_breathing_over_declared_max_not_exempt():
    stmt_spec = load_catalog()["statement"]
    over_budget_text = "超长论述内容测试文本。" * ((stmt_spec.max_total_content_chars() // 10) + 5)
    assert len(over_budget_text) > stmt_spec.max_total_content_chars()
    page = PageDesignEntry(
        page_id="S003",
        layout_id="statement",
        elements=[
            DesignElement(
                element_id="S003_title",
                kind=ElementKind.title,
                x_in=0.65,
                y_in=0.45,
                w_in=12.0,
                h_in=0.72,
                text="核心论断页",
                font_size_pt=28.0,
            ),
            DesignElement(
                element_id="S003_quote",
                kind=ElementKind.body,
                x_in=1.2,
                y_in=2.0,
                w_in=10.8,
                h_in=2.4,
                text=over_budget_text,
                font_size_pt=20.0,
            ),
        ],
    )
    role, exempt, reason = infer_page_role(page)
    assert role == "content"
    assert exempt is False
    assert reason == ""
