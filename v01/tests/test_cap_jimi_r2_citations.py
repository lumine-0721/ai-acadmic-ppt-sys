"""R2 tests: CSL-JSON emission, GB/T 7714 & APA citations, citeproc-py & fallback_minimal, speaker notes & last-slide bibliography (100% offline)."""

from __future__ import annotations

import builtins
import json
import sys
import types
from datetime import datetime, timezone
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
    ElementKind,
    MappingEntry,
    ProductionPlan,
    ResearchNote,
    ResearchRecord,
    ResearchStatus,
    SlideAssetMapping,
    SlidePlan,
    UserInputRequests,
    write_contract,
)
from pptv01.d_retrieve.stage import run_stage_d, services_from_env
from pptv01.f_layout.citations import (
    CITATIONS_ARTIFACT,
    STYLE_FILES,
    build_deck_citations,
    csl_dir,
    format_csl_bibliography,
    format_fallback_minimal,
    reference_record_to_csl_json,
)
from pptv01.f_layout.stage import run_stage_f
from pptv01.g_build.compile_ops import compile_deck_ops
from pptv01.g_pptx.stage import run_stage_g
from tests.conftest import GOOD_A, GOOD_B

V01_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSL_PATH = V01_ROOT / "tests" / "data" / "cap_jimi" / "sample_csl_items.json"
RID = "20261130-000022-r2ct"


def _load_sample_csl() -> list[dict[str, Any]]:
    return json.loads(SAMPLE_CSL_PATH.read_text(encoding="utf-8"))


def test_r2_vendored_csl_files_exist_and_are_valid_xml():
    base = csl_dir()
    for style_key, fname in STYLE_FILES.items():
        path = base / fname
        assert path.is_file(), f"missing vendored CSL file for {style_key}: {path}"
        head = path.read_text(encoding="utf-8")[:500]
        assert "<style" in head and "http://purl.org/net/xbiblio/csl" in head


def test_r2_fallback_minimal_when_citeproc_unavailable(monkeypatch: pytest.MonkeyPatch):
    items = _load_sample_csl()
    real_import = builtins.__import__

    def _block_citeproc(name: str, *args: Any, **kwargs: Any):
        if name == "citeproc" or name.startswith("citeproc."):
            raise ImportError("simulated missing citeproc-py")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_citeproc)
    fmt, csl_file, rendered = format_csl_bibliography(items, style="gbt7714")
    assert fmt == "fallback_minimal"
    assert csl_file == "china-national-standard-gb-t-7714-2015-numeric.csl"
    assert set(rendered.keys()) == {"A001", "A002", "R001"}
    assert "Oke, Timothy R." in rendered["A001"]
    assert "2017" in rendered["A001"]
    assert "https://doi.org/10.1175/JAMC-D-16-0001.1" in rendered["A001"]
    assert "张伟, 李娜" in rendered["A002"]
    assert "中华医学杂志, 2024" in rendered["A002"]
    assert "Wikipedia" in rendered["R001"]
    assert "accessed 2026-11-30" in rendered["R001"]
    # Verify exact fallback helper matches rendered output
    assert rendered["A001"] == format_fallback_minimal(items[0])


def test_r2_citeproc_path_renders_gbt7714_and_apa(monkeypatch: pytest.MonkeyPatch):
    items = _load_sample_csl()

    # Check if real citeproc-py is installed; if so exercise it directly, otherwise install
    # an offline stub matching citeproc-py's exact public API so the integration branch is verified.
    try:
        import citeproc  # noqa: F401

        real_installed = True
    except ImportError:
        real_installed = False

    if not real_installed:
        fake_mod = types.ModuleType("citeproc")
        fake_src_pkg = types.ModuleType("citeproc.source")
        fake_src_json = types.ModuleType("citeproc.source.json")

        class _CiteProcJSON:
            def __init__(self, data: list[dict[str, Any]]):
                self.data = {str(d["id"]): d for d in data}

        class _CitationStylesStyle:
            def __init__(self, path: str, validate: bool = False):
                self.path = Path(path)
                assert self.path.is_file()

        class _CitationItem:
            def __init__(self, key: str):
                self.key = key

        class _Citation:
            def __init__(self, citems: list[_CitationItem]):
                self.citems = citems

        class _Formatter:
            plain = "plain"

        class _CitationStylesBibliography:
            def __init__(self, style: _CitationStylesStyle, source: _CiteProcJSON, fmt: Any):
                self.style = style
                self.source = source
                self.fmt = fmt
                self._order: list[str] = []

            def register(self, citation: _Citation) -> None:
                for ci in citation.citems:
                    if ci.key not in self._order:
                        self._order.append(ci.key)

            def bibliography(self) -> list[str]:
                is_apa = self.style.path.name == "apa.csl"
                out: list[str] = []
                for idx, key in enumerate(self._order, 1):
                    d = self.source.data[key]
                    t = d.get("title", "")
                    if is_apa:
                        out.append(f"APA: {t} ({d.get('DOI') or d.get('URL', '')})")
                    else:
                        out.append(f"[{idx}] GBT7714: {t} [J]. {d.get('container-title', '')}.")
                return out

        fake_mod.Citation = _Citation  # type: ignore[attr-defined]
        fake_mod.CitationItem = _CitationItem  # type: ignore[attr-defined]
        fake_mod.CitationStylesBibliography = _CitationStylesBibliography  # type: ignore[attr-defined]
        fake_mod.CitationStylesStyle = _CitationStylesStyle  # type: ignore[attr-defined]
        fake_mod.formatter = _Formatter  # type: ignore[attr-defined]
        fake_src_json.CiteProcJSON = _CiteProcJSON  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "citeproc", fake_mod)
        monkeypatch.setitem(sys.modules, "citeproc.source", fake_src_pkg)
        monkeypatch.setitem(sys.modules, "citeproc.source.json", fake_src_json)

    fmt_gb, file_gb, out_gb = format_csl_bibliography(items, style="gbt7714")
    assert fmt_gb == "citeproc-py"
    assert file_gb == "china-national-standard-gb-t-7714-2015-numeric.csl"
    assert set(out_gb.keys()) == {"A001", "A002", "R001"}
    assert "Urban Heat Island" in out_gb["A001"]

    fmt_apa, file_apa, out_apa = format_csl_bibliography(items, style="apa")
    assert fmt_apa == "citeproc-py"
    assert file_apa == "apa.csl"
    assert set(out_apa.keys()) == {"A001", "A002", "R001"}
    assert out_apa["A001"] != out_gb["A001"]


def test_r2_stage_d_writes_companion_csl_json_without_fabricating(tmp_path: Path):
    pp = ProductionPlan(
        run_id=RID,
        source_utterance="整理城市热岛效应相关核心文献。",
        **{**GOOD_A, "topic": "城市热岛效应"},
    )
    sp = SlidePlan(
        run_id=RID,
        status="provisional",
        narrative="单页文献调研。",
        pages=[{"page_id": "S001", "status": "provisional", **GOOD_B["pages"][0]}],
    )
    reqs = AssetRequirements(
        run_id=RID,
        requirements=[
            AssetRequirement(
                asset_id="A001",
                page_ids=["S001"],
                need_refs=["S001#1"],
                type=AssetType.reference,
                purpose="Urban Heat Island Mitigation review paper",
                targets=[
                    {
                        "name": "Urban Heat Island Mitigation Through Cool Pavements",
                        "entity_type": "paper",
                        "verification": "to_verify",
                    }
                ],
                query_hints=["Urban Heat Island Mitigation Through Cool Pavements"],
                priority="required",
                acceptance=["DOI verified"],
            )
        ],
    )

    oa_payload = {
        "results": [
            {
                "id": "https://openalex.org/W123456",
                "title": "Urban Heat Island Mitigation Through Cool Pavements",
                "publication_year": 2017,
                "doi": "https://doi.org/10.1175/JAMC-D-16-0001.1",
                "type": "journal-article",
                "authorships": [
                    {"author": {"display_name": "Timothy R. Oke"}},
                    {"author": {"display_name": "Gerald Mills"}},
                ],
                "primary_location": {"source": {"display_name": "Journal of Applied Meteorology"}},
                "open_access": {"is_oa": True, "oa_url": "https://example.org/uhi.pdf"},
            }
        ]
    }
    cr_payload = {
        "status": "ok",
        "message": {
            "DOI": "10.1175/JAMC-D-16-0001.1",
            "title": ["Urban Heat Island Mitigation Through Cool Pavements"],
        },
    }

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "api.openalex.org/works" in url:
            return httpx.Response(200, json=oa_payload)
        if "api.crossref.org/works/" in url:
            return httpx.Response(200, json=cr_payload)
        return httpx.Response(404, json={"error": url})

    sv = services_from_env(
        {"PPTV01_ASSETS": "auto", "PPTV01_DATASETS": "none", "PPTV01_RELEVANCE": "structural", "PPTV01_PIXEL_RULES": "off"},
        transport=httpx.MockTransport(handler),
    )
    reg = run_stage_d(pp, sp, reqs, tmp_path, sv)
    assert reg.assets[0].status is AssetStatus.acquired
    assert reg.assets[0].file_path == "assets/A001.json"

    csl_path = tmp_path / "assets" / "A001.csl.json"
    assert csl_path.is_file(), "Stage D must emit companion assets/A###.csl.json"
    csl = json.loads(csl_path.read_text(encoding="utf-8"))
    assert csl["id"] == "A001"
    assert csl["type"] == "article-journal"
    assert csl["title"] == "Urban Heat Island Mitigation Through Cool Pavements"
    assert csl["DOI"].lower() == "10.1175/jamc-d-16-0001.1"
    assert csl["issued"] == {"date-parts": [[2017]]}
    assert csl["container-title"] == "Journal of Applied Meteorology"
    assert csl["author"][0] == {"given": "Timothy R.", "family": "Oke"}
    # Fields not returned by OpenAlex must NOT be fabricated
    assert "page" not in csl and "volume" not in csl and "issue" not in csl


def test_r2_end_to_end_citations_in_stage_f_and_g_speaker_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    items = _load_sample_csl()
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    # Write both A001.json + A001.csl.json and A002.json + A002.csl.json
    (assets_dir / "A001.csl.json").write_text(json.dumps(items[0], ensure_ascii=False), encoding="utf-8")
    (assets_dir / "A001.json").write_text(
        json.dumps({"title": items[0]["title"], "year": 2017, "doi": items[0]["DOI"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (assets_dir / "A002.csl.json").write_text(json.dumps(items[1], ensure_ascii=False), encoding="utf-8")
    (assets_dir / "A002.json").write_text(
        json.dumps({"title": items[1]["title"], "year": 2024, "doi": items[1]["DOI"]}, ensure_ascii=False),
        encoding="utf-8",
    )

    # Write Stage B research_brief.json with R001
    rb = ResearchRecord(
        run_id=RID,
        provider="wikipedia",
        status=ResearchStatus.ok,
        notes=[
            ResearchNote(
                note_id="R001",
                kind="encyclopedia",
                title="Urban heat island",
                text="An urban heat island is an urban area significantly warmer than surrounding rural areas.",
                source_url="https://en.wikipedia.org/wiki/Urban_heat_island",
                source_name="Wikipedia",
                license_or_terms="CC BY-SA 4.0",
                backend="wikipedia",
                query="Urban heat island",
                retrieved_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
            )
        ],
    )
    write_contract(rb, tmp_path / "research_brief.json")

    pp = ProductionPlan(run_id=RID, source_utterance="城市热岛效应与缓解措施。", **GOOD_A)
    p1 = {**GOOD_B["pages"][0], "page_id": "S001", "status": "provisional", "source_refs": []}
    p2 = {**GOOD_B["pages"][1], "page_id": "S002", "status": "provisional", "source_refs": ["R001"]}
    p3 = {
        **GOOD_B["pages"][1],
        "page_id": "S003",
        "title": "临床验证与总结",
        "page_role": "summary",
        "status": "provisional",
        "source_refs": ["R001"],
    }
    sp = SlidePlan(run_id=RID, status="provisional", narrative="三页引用验证。", pages=[p1, p2, p3])
    reg = AssetRegistry(
        run_id=RID,
        assets=[
            AssetRecord(
                asset_id="A001",
                type=AssetType.reference,
                status=AssetStatus.acquired,
                file_path="assets/A001.json",
                source_name="OpenAlex",
                source_url=items[0]["URL"],
                license_or_terms="OpenAlex metadata, CC0",
                identifier=items[0]["DOI"],
                retrieved_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
            ),
            AssetRecord(
                asset_id="A002",
                type=AssetType.reference,
                status=AssetStatus.acquired,
                file_path="assets/A002.json",
                source_name="Crossref",
                source_url=items[1]["URL"],
                license_or_terms="Crossref metadata",
                identifier=items[1]["DOI"],
                retrieved_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
            ),
        ],
    )
    mapping = SlideAssetMapping(
        run_id=RID,
        mappings=[
            MappingEntry(page_id="S002", asset_id="A001", usage="支撑城市热岛物理机制论断", accepted=True),
            MappingEntry(page_id="S003", asset_id="A002", usage="支撑临床验证进展对比", accepted=True),
        ],
    )
    uir = UserInputRequests(run_id=RID, requests=[])

    # Run Stage F with default GB/T 7714
    monkeypatch.setenv("PPTV01_LAYOUT_SELECT", "rule")
    monkeypatch.delenv("PPTV01_CITATION_STYLE", raising=False)
    design = run_stage_f(pp, sp, reg, uir, mapping, tmp_path)

    cit_path = tmp_path / CITATIONS_ARTIFACT
    assert cit_path.is_file()
    cit_data = json.loads(cit_path.read_text(encoding="utf-8"))
    assert cit_data["style"] == "gbt7714"
    assert cit_data["formatter"] in ("citeproc-py", "fallback_minimal")
    # Deck first-appearance order: S002 has A001=[1], R001=[2]; S003 has A002=[3], R001=[2]
    assert [e["key"] for e in cit_data["entries"]] == ["A001", "R001", "A002"]
    assert [e["number"] for e in cit_data["entries"]] == [1, 2, 3]
    assert cit_data["per_page"]["S002"] == [1, 2]
    assert cit_data["per_page"]["S003"] == [3, 2]

    # Bottom-anchored footer on S002 & S003 contains [1]/[2]/[3] and preserves R8-L bottom anchor
    s2_footers = [el for el in design.pages[1].elements if el.kind is ElementKind.footer]
    assert len(s2_footers) == 1
    assert "[1]" in (s2_footers[0].text or "") and "[2]" in (s2_footers[0].text or "")
    assert s2_footers[0].y_in >= 6.4

    # Stage G (DeckOps + python-pptx): per-slide full refs in notes + full deck bibliography on last slide
    deck_ops = compile_deck_ops(sp, design, reg, uir, tmp_path)
    notes_ops = {op.page_id: op.params["text"] for op in deck_ops.ops if op.kind.value == "set_notes"}
    assert "参考文献（本页引用）：" in notes_ops["S002"]
    assert "[1]" in notes_ops["S002"] and "Urban Heat Island Mitigation" in notes_ops["S002"]
    assert "[2]" in notes_ops["S002"] and "Wikipedia" in notes_ops["S002"]
    assert "全 deck 参考文献表" not in notes_ops["S002"]

    # Last slide (S003) has BOTH its page refs AND the full deck bibliography [1], [2], [3]
    assert "参考文献（本页引用）：" in notes_ops["S003"]
    assert "全 deck 参考文献表" in notes_ops["S003"]
    assert "[1]" in notes_ops["S003"] and "[2]" in notes_ops["S003"] and "[3]" in notes_ops["S003"]

    # python-pptx Stage G matches identically and adds ZERO extra slides
    pptx_path = run_stage_g(sp, design, reg, uir, tmp_path)
    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == 3
    s2_notes = prs.slides[1].notes_slide.notes_text_frame.text
    s3_notes = prs.slides[2].notes_slide.notes_text_frame.text
    assert "[1]" in s2_notes and "[2]" in s2_notes
    assert "全 deck 参考文献表" in s3_notes
    assert "[1]" in s3_notes and "[2]" in s3_notes and "[3]" in s3_notes

    # Switching PPTV01_CITATION_STYLE=apa updates style & short format
    deck_apa = build_deck_citations(RID, sp, mapping, reg, uir, tmp_path, env={"PPTV01_CITATION_STYLE": "apa"})
    assert deck_apa.style == "apa"
    assert deck_apa.csl_file == "apa.csl"
    assert deck_apa.per_page_short["S002"][0].startswith("[1] (")


def test_r2_reference_record_to_csl_json_omits_missing_fields():
    csl = reference_record_to_csl_json("A009", {"title": "Minimal Ref"})
    assert csl == {"id": "A009", "type": "document", "title": "Minimal Ref"}
