"""Offline export checks; native PDF conversion is exercised separately in the demo."""
import hashlib
import json
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from pptv01 import cli
from pptv01.exporters import export_run, pdf


@pytest.fixture
def deck(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Title"
    tf = slide.placeholders[1].text_frame
    tf.text = "Item"
    p = tf.add_paragraph()
    p.text, p.level = "Detail", 1
    buf = BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, "PNG")
    buf.seek(0)
    slide.shapes.add_picture(buf, Inches(1), Inches(1))
    t = slide.shapes.add_table(2, 2, 0, 0, Inches(2), Inches(1)).table
    t.cell(0, 0).text = "A|B"
    t.cell(1, 1).text = "Fact"
    slide.notes_slide.notes_text_frame.text = "Explain --> this."
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = "Second"
    path = tmp_path / "deck.pptx"
    prs.save(path)
    return path


def test_export_marp_media_notes_manifest_and_hash(deck):
    original = deck.read_bytes()
    assert cli.main(["export", str(deck.parent), "--to", "md,notes"]) == 0
    dest = deck.parent / "exports"
    md = (dest / "deck.md").read_text(encoding="utf-8")
    assert md.startswith("---\nmarp: true\n---") and "\n---\n\n# Second" in md
    assert "  - Detail" in md and "A\\|B" in md and "Fact" in md
    assert md.count("<!--") == 2 and "Explain &#45;&#45;&gt; this." in md
    notes = (dest / "speaker_notes.md").read_text(encoding="utf-8")
    assert "1. Title" in notes and "2. Second" in notes and "Explain --> this." in notes
    m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    assert deck.read_bytes() == original and m["deck_sha256"] == hashlib.sha256(original).hexdigest()
    assert len(m["files"]) == 3 and "media/" in md and not (dest / "deck.pdf").exists()
    for f in m["files"]:
        assert f["method"] == "python-pptx" and f["generated_at"]
        assert f["sha256"] == hashlib.sha256((dest / f["path"]).read_bytes()).hexdigest()


def test_pdf_unavailable_no_fake_file(deck, monkeypatch):
    monkeypatch.setattr(pdf, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(pdf.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="no PDF converter"):
        export_run(deck.parent)
    assert not (deck.parent / "exports").exists()


def test_soffice_no_document_is_failure(deck, monkeypatch):
    monkeypatch.setattr(pdf, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(pdf.shutil, "which", lambda _: "soffice")
    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
    with pytest.raises(RuntimeError, match="produced no PDF"):
        export_run(deck.parent, "pdf")


def test_com_saveas_read_only_and_owned_process_check(deck, monkeypatch):
    events = []
    class Pres:
        def SaveAs(self, path, fmt):
            events.append(("save", fmt))
            Path(path).write_bytes(b"%PDF-1.7\nmock native converter")
    class Session:
        spawned_pids = {101}
        @contextmanager
        def step(self, name):
            yield
        def track_presentation(self, pres):
            return pres
        def close_presentation(self, pres):
            events.append("closed")
    class Presentations:
        def Open(self, path, *flags):
            events.append(("open", flags))
            return Pres()
    @contextmanager
    def session(**kwargs):
        assert kwargs == {"allow_existing_powerpoint": False}
        s = Session()
        s.app = SimpleNamespace(Presentations=Presentations())
        yield s
    monkeypatch.setattr(pdf, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(pdf, "open_powerpoint_session", session)
    monkeypatch.setattr(pdf, "_list_powerpnt_pids", lambda: set())
    m = json.loads(export_run(deck.parent, "pdf").read_text(encoding="utf-8"))
    assert m["files"][0]["method"] == "powerpoint_com"
    assert events == [("open", (-1, 0, 0)), ("save", 32), "closed"]
    monkeypatch.setattr(pdf, "_list_powerpnt_pids", lambda: {101})
    with pytest.raises(RuntimeError, match="left a session-owned"):
        export_run(deck.parent, "pdf")


def test_invalid_selection_rejected(deck):
    with pytest.raises(ValueError, match="--to"):
        export_run(deck.parent, "html")


def test_agent_answerer_recorded_in_report(tmp_path, monkeypatch):
    from pptv01.contracts import RunReport, load_contract
    exchange = tmp_path / "exchange"
    exchange.mkdir()
    for n in (1, 2):
        (exchange / f"A_response_{n}.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("PPTV01_LLM_BACKEND", "agent")
    monkeypatch.setenv("PPTV01_AGENT_RESPONSES_DIR", str(exchange))
    assert cli.main(["run", "test", "--out", str(tmp_path), "--run-id", "label",
                     "--agent-answerer", "Codex"]) == 1
    assert load_contract(RunReport, tmp_path / "label/run_report.json").model_id == "agent:Codex (manual, not an API model)"
