"""Extract actual PDF sections/captions; parser imports are opt-in and lazy."""

from __future__ import annotations

import importlib
import io
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

from pptv01.retrieval.backends import BackendError

EXCERPT_CHARS = 1200
MAX_SECTIONS = 18
MAX_CAPTIONS = 8
MAX_PAGES = 80
_HEAD = re.compile(
    r"^(?:\d+(?:\.\d+)*[.)]?\s*|\s*)(Abstract|Introduction|Background|Related Work|"
    r"Model(?: Architecture)?|Methods?|Methodology|Approach|Materials and Methods|"
    r"Experiment(?:s|al (?:Setup|Results))?|Evaluation|Results(?: and Discussion)?|"
    r"Discussion|Limitations?|Conclusions?(?: and Future Work)?|References|Bibliography|Acknowledg(?:e)?ments?)$",
    re.I,
)
_NUMBERED = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+([A-Z][\w ,/&'’():-]{2,75})$")
_LATEX_NUMBERED = re.compile(r"^\d+(?:\.\d+)*[.)]?(?=[A-Z])([A-Z][\w ,/&'’():-]{2,75})$")
_CAPTION = re.compile(r"^(?:Fig(?:ure)?\.?|Table)\s*\d+\s*[.:]\s*\S", re.I)


@dataclass(frozen=True)
class Section:
    title: str
    text: str


def excerpt(value: str) -> str:
    value = " ".join(value.split())
    return value if len(value) <= EXCERPT_CHARS else value[:EXCERPT_CHARS - 1].rstrip() + "…"


# The Atom abstract has its own note outside the body quota. Reserve real
# evidence from the remaining buckets, then fill unused places in paper order.
_BUCKETS = tuple(re.compile(pattern, re.I) for pattern in (
    r"\b(introduction|motivation|background)\b",
    r"\b(methods?|methodology|approach|architecture|training)\b",
    r"\b(results?|findings)\b", r"\b(experiments?|experimental|evaluation)\b",
    r"\b(conclusions?|concluding)\b", r"\b(limitations?|future work)\b",
))


def _select_sections(sections: list[Section]) -> list[Section]:
    reserved: set[int] = set()
    for pattern in _BUCKETS:
        for i, section in enumerate(sections):
            if pattern.search(section.title):
                reserved.add(i)
                break
    for i in range(len(sections)):
        if len(reserved) >= MAX_SECTIONS:
            break
        reserved.add(i)
    return [sections[i] for i in sorted(reserved)]


def split_text(text: str) -> list[Section]:
    sections: list[Section] = []
    captions: list[Section] = []
    title = "正文开头 / Opening text"
    parent = ""
    body: list[str] = []
    stopped = False

    def flush() -> None:
        if body and title.casefold() != "abstract":
            sections.append(Section(title, excerpt(" ".join(body))))
        body.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        clean = re.sub(r"^#{1,6}\s+", "", line)
        match = _HEAD.fullmatch(clean) or _NUMBERED.fullmatch(clean) or _LATEX_NUMBERED.fullmatch(clean)
        if match or re.match(r"^#{1,6}\s", line):
            heading = match.group(1) if match else clean
            if heading.casefold() in {"references", "bibliography"}:
                flush()
                stopped = True
                continue
            if not stopped:
                flush()
                nested = re.match(r"^\d+\.\d", clean) or clean.startswith("### ")
                if not nested:
                    parent = heading
                title = f"{parent} — {heading}" if nested and parent else heading
        elif _CAPTION.match(line) and len(captions) < MAX_CAPTIONS:
            captions.append(Section(line.split(":", 1)[0].split(". ", 1)[0][:60], excerpt(line)))
        elif not stopped:
            # Never accumulate more than we will put in a research note.
            if sum(len(piece) + 1 for piece in body) < EXCERPT_CHARS:
                body.append(line[:EXCERPT_CHARS + 1])
    flush()
    return _select_sections(sections) + captions


def _require(module: str, extra: str):
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise BackendError(f"{module} not installed; install pptv01[{extra}]") from exc


def _grobid(pdf: bytes, base_url: str) -> list[Section]:
    try:
        response = httpx.post(base_url.rstrip("/") + "/api/processFulltextDocument",
                              files={"input": ("paper.pdf", pdf, "application/pdf")}, timeout=90)
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        raise BackendError(f"GROBID extraction failed ({type(exc).__name__})") from exc
    ns = {"t": "http://www.tei-c.org/ns/1.0"}
    results: list[Section] = []
    for div in root.findall(".//t:body//t:div", ns):
        title = div.findtext("t:head", default="", namespaces=ns).strip()
        body = excerpt(" ".join("".join(p.itertext()) for p in div.findall("t:p", ns)))
        if title and body and title.casefold() != "abstract":
            results.append(Section(title, body))
    results = _select_sections(results)
    for fig in root.findall(".//t:figure", ns)[:MAX_CAPTIONS]:
        desc = fig.find("t:figDesc", ns)
        if desc is not None and (text := excerpt(" ".join(desc.itertext()))):
            results.append(Section(fig.findtext("t:head", default="Figure or table", namespaces=ns), text))
    return results


def parse_pdf(pdf: bytes) -> list[Section]:
    grobid = os.environ.get("PPTV01_GROBID_URL", "").strip()
    mode = os.environ.get("PPTV01_PAPER_PARSER", "").strip().lower() or ("grobid" if grobid else "pypdf")
    try:
        if mode == "grobid":
            if not grobid:
                raise BackendError("PPTV01_PAPER_PARSER=grobid requires PPTV01_GROBID_URL")
            sections = _grobid(pdf, grobid)
        elif mode == "pypdf":
            reader = _require("pypdf", "paper").PdfReader(io.BytesIO(pdf))
            sections = split_text("\n".join(page.extract_text() or "" for page in reader.pages[:MAX_PAGES]))
        elif mode == "pdfplumber":
            with _require("pdfplumber", "paper-pdfplumber").open(io.BytesIO(pdf)) as doc:
                sections = split_text("\n".join(page.extract_text() or "" for page in doc.pages[:MAX_PAGES]))
        elif mode == "docling":
            convert = _require("docling.document_converter", "paper-docling").DocumentConverter()
            stream = _require("docling.datamodel.base_models", "paper-docling").DocumentStream
            result = convert.convert(stream(name="paper.pdf", stream=io.BytesIO(pdf)), max_num_pages=MAX_PAGES)
            sections = split_text(result.document.export_to_markdown())
        else:
            raise BackendError("PPTV01_PAPER_PARSER must be pypdf, pdfplumber, docling or grobid")
    except BackendError:
        raise
    except Exception as exc:
        raise BackendError(f"{mode} PDF extraction failed ({type(exc).__name__})") from exc
    if not sections:
        raise BackendError(f"{mode} found no extractable PDF text")
    return sections
