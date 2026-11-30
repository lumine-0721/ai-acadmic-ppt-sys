"""Offline paper pipeline integration using an Atom replay and HTTP mock responses."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from pptv01 import cli, doctor
from pptv01.a_plan.stage import build_plan
from pptv01.b_slide_plan.stage import run_stage_b
from pptv01.contracts import FilteredHit, RelevanceInfo, ResearchRecord, ResearchStatus, load_contract
from pptv01.paper import arxiv, parse, provider
from pptv01.retrieval import BackendError, DisabledResearch
from tests.conftest import GOOD_A, GOOD_B
from tests.fakes import FakeClient

REPLAY = (Path(__file__).with_name("replay") / "cap_codex" / "arxiv.xml").read_bytes()
IDENT = "1706.03762"
PLAN = build_plan(GOOD_A, run_id="paper-test", utterance="城市热岛")
PDF = b"%PDF-1.7\nmock fixture; parser stubbed"


@pytest.fixture
def replay(monkeypatch):
    calls, clock, sleeps = [], [100.0], []

    def sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    def handle(req):
        calls.append(req)
        if req.url.host == "export.arxiv.org":
            if req.url.params["id_list"] != IDENT:
                return httpx.Response(404)
            return httpx.Response(200, content=REPLAY)
        assert req.url == httpx.URL("https://arxiv.org/pdf/1706.03762v7")
        return httpx.Response(200, content=PDF)

    monkeypatch.setattr(arxiv, "_next_request", 0.0)
    monkeypatch.setattr(arxiv, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    monkeypatch.setattr(arxiv.ArxivClient, "from_env",
                        classmethod(lambda cls: cls(contact="research@example.test", transport=httpx.MockTransport(handle))))
    return calls, sleeps


@pytest.mark.parametrize("value", [IDENT, f"arXiv:{IDENT}", f"https://arxiv.org/abs/{IDENT}"])
def test_normalize_arxiv_id(value):
    assert arxiv.paper_ids([value]) == (IDENT,)


@pytest.mark.parametrize("value", ["file:///tmp/p.pdf", r"C:\tmp\p.pdf", "https://arxiv.org.evil.test/abs/1706.03762", "https://arxiv.org/abs/1706.03762?x=1"])
def test_invalid_paper_input_is_rejected(value):
    with pytest.raises(ValueError, match="--paper"):
        arxiv.normalize_id(value)


def test_max_papers_and_duplicate_alias():
    with pytest.raises(ValueError, match="at most 3"):
        arxiv.paper_ids([IDENT, "2301.00001", "2301.00002", "2301.00003"])
    with pytest.raises(ValueError, match="same"):
        arxiv.paper_ids([IDENT, f"arXiv:{IDENT}"])


def test_atom_metadata_and_polite_pdf_download(replay):
    calls, sleeps = replay
    with arxiv.ArxivClient.from_env() as client:
        paper, pdf = client.fetch(IDENT)
    assert paper.title == "Attention Is All You Need" and paper.summary.startswith("Offline fixture")
    assert paper.authors == ("Ashish Vaswani",) and paper.published.year == 2017
    assert paper.primary_category == "cs.CL" and paper.license_url.endswith("/4.0/")
    assert pdf == PDF and sleeps == [3.0]
    assert all("research@example.test" in r.headers["User-Agent"] for r in calls)


def test_sections_captions_and_truncation():
    body = "1 Introduction\n" + "actual extract " * 150 + "\n2Model Architecture\nMechanism.\n"
    body += "Table 1: Figure source caption.\nReferences\nBibliography text.\n"
    intro, model, caption = parse.split_text(body)
    assert intro.title == "Introduction" and len(intro.text) <= parse.EXCERPT_CHARS and intro.text.endswith("…")
    assert model == parse.Section("Model Architecture", "Mechanism.")
    assert caption == parse.Section("Table 1", "Table 1: Figure source caption.")


@pytest.mark.parametrize("mode,extra", [("pypdf", "paper"), ("pdfplumber", "paper-pdfplumber"), ("docling", "paper-docling")])
def test_optional_dependency_missing_is_explicit(monkeypatch, mode, extra):
    monkeypatch.setenv("PPTV01_PAPER_PARSER", mode)

    def unavailable(name):
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(parse.importlib, "import_module", unavailable)
    with pytest.raises(BackendError, match=rf"{mode}.*not installed.*\[{extra}\]"):
        parse.parse_pdf(PDF)


def test_pypdf_default_extracts_page_text(monkeypatch):
    def load(pdf_stream):
        assert pdf_stream.read() == PDF
        return SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: "1 Introduction\nVerbatim text.")])
    monkeypatch.setattr(parse, "_require", lambda name, extra: SimpleNamespace(PdfReader=load))
    assert parse.parse_pdf(PDF) == [parse.Section("Introduction", "Verbatim text.")]


def test_grobid_health_and_tei_are_opt_in(monkeypatch):
    assert "not configured" in doctor._probe_grobid().detail
    monkeypatch.setenv("PPTV01_GROBID_URL", "https://grobid.example.test")
    tei = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div><head>Methods</head>
      <p>Read the <ref>source</ref>.</p></div></body></text></TEI>"""
    monkeypatch.setattr(httpx, "get", lambda url, **kw: httpx.Response(
        200, request=httpx.Request("GET", url), text="true"))
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(
        200, request=httpx.Request("POST", url), text=tei))
    assert doctor._probe_grobid().ok
    assert parse.parse_pdf(PDF) == [parse.Section("Methods", "Read the source.")]


def test_paper_bypasses_filter_and_each_page_cites_section(tmp_path, monkeypatch, replay):
    monkeypatch.setattr(provider, "parse_pdf", lambda pdf: [parse.Section("Methods", "Verbatim method extract.")])
    class Base:
        def research(self, plan):
            dropped = FilteredHit(title="irrelevant", source_url="https://example.test/", kind="web",
                                  backend="mock", topic=plan.topic, query="topic", reason="low_relevance")
            return ResearchRecord(run_id=plan.run_id, provider="mock", status=ResearchStatus.no_results,
                                  filtered=[dropped], relevance_filter=RelevanceInfo(
                                      mode="structural", rules_version="t", n_candidates=1, n_kept=0, n_filtered=1))
    accepted = deepcopy(GOOD_B)
    for page in accepted["pages"]:
        page["source_refs"] = ["R002"]
    client = FakeClient([GOOD_B, accepted])
    paper = provider.PaperResearch((IDENT,), Base())
    plan, attempts, record = run_stage_b(PLAN, client, tmp_path, paper, paper_ids=(IDENT,))
    assert len(attempts) == 2 and "cite a retrieved arXiv section" in attempts[0]["error"]
    assert "论文模式" in client.calls[0][0]["content"]
    assert all(page.source_refs == ["R002"] for page in plan.pages)
    assert len(provider.paper_queries(record)) == 1 and record.queries[0].status.value == "ok"
    assert record.notes[1].source_url == f"https://arxiv.org/abs/{IDENT}#methods"
    rf = load_contract(ResearchRecord, tmp_path / "research_brief.json").relevance_filter
    assert (rf.n_candidates, rf.n_kept, rf.n_filtered) == (3, 2, 1)
    # Agent resume uses the same cited records and does not re-download.
    run_stage_b(PLAN, FakeClient([accepted]), tmp_path, paper, reuse_research=True, paper_ids=(IDENT,))
    assert len(replay[0]) == 2


@pytest.mark.parametrize("mixed", [False, True])
def test_cli_stops_on_paper_failure_even_with_one_success(tmp_path, monkeypatch, replay, capsys, mixed):
    monkeypatch.setattr(provider, "parse_pdf", lambda pdf: [parse.Section("Methods", "Valid text.")])
    client = FakeClient([GOOD_A])
    monkeypatch.setattr(cli, "client_from_env", lambda: client)
    args = ["run", "汇报论文", "--out", str(tmp_path), "--run-id", "failure", "--paper", "2301.00001"]
    if mixed:
        args += ["--paper", IDENT]
    assert cli.main(args) == 1
    assert "requested paper input failed" in capsys.readouterr().err
    record = load_contract(ResearchRecord, tmp_path / "failure" / "research_brief.json")
    assert record.queries[0].status.value == "error"
    assert record.status is (ResearchStatus.partial if mixed else ResearchStatus.failed)
    assert "论文模式" in client.calls[0][0]["content"] and len(client.calls) == 1
    assert not (tmp_path / "failure" / "slide_plan.json").exists()


def test_cli_rejects_local_pdf_before_model_config(capsys):
    assert cli.main(["run", "汇报论文", "--paper", "local.pdf"]) == 2
    assert "local PDF paths" in capsys.readouterr().err


def test_methods_cannot_crowd_out_results_and_conclusion():
    body = "1 Introduction\nMotivation.\n2 Methods\nDesign.\n"
    body += "".join(f"2.{i} Method variant {i}\nDetail.\n" for i in range(1, 40))
    body += "3 Results\n3.1 Translation\nMeasured outcome.\n4 Conclusion\nFinal evidence.\n"
    chosen = parse.split_text(body)
    assert len(chosen) == parse.MAX_SECTIONS
    assert chosen[-2:] == [parse.Section("Results — Translation", "Measured outcome."),
                           parse.Section("Conclusion", "Final evidence.")]
    assert {"Introduction", "Methods"} <= {s.title for s in chosen}
    assert max(len(s.text) for s in chosen) <= parse.EXCERPT_CHARS
