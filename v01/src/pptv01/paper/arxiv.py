"""Minimal arXiv Atom/PDF client; only arXiv hosts are requested."""

from __future__ import annotations

import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable
from urllib.parse import urlsplit

import httpx

from pptv01.retrieval.backends import DEFAULT_CONTACT, BackendError

API = "https://export.arxiv.org/api/query"
ABS = "https://arxiv.org/abs/"
PDF = "https://arxiv.org/pdf/"
MAX_PAPERS = 3
_MAX_PDF = 32 * 1024 * 1024
_ID = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z][a-z0-9.-]*/\d{7})(?:v[1-9]\d*)?", re.I | re.ASCII)
_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_lock = threading.Lock()
_next_request = 0.0


def normalize_id(raw: str) -> str:
    value = raw.strip()
    if value.lower().startswith("arxiv:"):
        value = value[6:].strip()
    url = urlsplit(value)
    if (url.scheme in ("http", "https") and url.netloc.lower() in {"arxiv.org", "www.arxiv.org"}
            and url.path.startswith("/abs/") and not url.query and not url.fragment):
        value = url.path[5:].rstrip("/")
    if _ID.fullmatch(value):
        return value
    if value.lower().endswith(".pdf") or "\\" in value:
        raise ValueError("--paper does not accept local PDF paths: research source URLs must be HTTP(S); use an arXiv ID or abs URL")
    raise ValueError("--paper expects an arXiv ID (e.g. arXiv:1706.03762) or https://arxiv.org/abs/<id>")


def paper_ids(values: Iterable[str]) -> tuple[str, ...]:
    ids = tuple(normalize_id(value) for value in values)
    if len(ids) > MAX_PAPERS:
        raise ValueError("--paper accepts at most 3 papers")
    if len(set(ids)) != len(ids):
        raise ValueError("--paper was repeated for the same arXiv ID")
    return ids


@dataclass(frozen=True)
class Paper:
    id: str
    title: str
    summary: str
    authors: tuple[str, ...]
    published: datetime | None
    primary_category: str
    pdf_url: str
    license_url: str


def _entry_text(entry: ET.Element, key: str) -> str:
    return " ".join((entry.findtext(f"a:{key}", default="", namespaces=_NS) or "").split())


def _unversioned(value: str) -> str:
    return re.sub(r"v\d+$", "", value)


def _parse_feed(blob: bytes, requested: str) -> Paper:
    root = ET.fromstring(blob)
    for entry in root.findall("a:entry", _NS):
        try:
            ident = normalize_id(_entry_text(entry, "id"))
        except ValueError:
            continue
        if requested not in (ident, _unversioned(ident)):
            continue
        title, summary = _entry_text(entry, "title"), _entry_text(entry, "summary")
        if not title or not summary:
            raise BackendError("arXiv entry lacks a title or abstract")
        links = entry.findall("a:link", _NS)
        pdf_url = PDF + ident
        license_url = ""
        for link in links:
            href = link.get("href", "")
            url = urlsplit(href)
            if (link.get("title") == "pdf" and url.scheme in ("http", "https")
                    and url.netloc.lower() in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
                    and url.path.removesuffix(".pdf") == "/pdf/" + ident and not url.query and not url.fragment):
                pdf_url = "https://arxiv.org" + url.path
            elif link.get("rel") == "license" and url.scheme in ("https", "http") and url.hostname:
                license_url = href
        category = entry.find("arxiv:primary_category", _NS)
        published = _entry_text(entry, "published")
        authors = tuple(name for a in entry.findall("a:author", _NS) if (name := _entry_text(a, "name")))
        return Paper(ident, title, summary, authors, datetime.fromisoformat(published) if published else None,
                     category.get("term", "") if category is not None else "", pdf_url, license_url)
    raise BackendError(f"arXiv returned no entry for {requested}")


class ArxivClient:
    def __init__(self, *, contact: str = DEFAULT_CONTACT, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            transport=transport, timeout=40, limits=httpx.Limits(max_connections=1),
            headers={"User-Agent": f"pptv01-paper/0.1 ({contact})"},
        )

    @classmethod
    def from_env(cls) -> ArxivClient:
        return cls(contact=os.environ.get("PPTV01_RESEARCH_CONTACT", "").strip() or DEFAULT_CONTACT)

    def __enter__(self) -> ArxivClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self._http.close()

    def _get(self, url: str, limit: int, **kwargs: object) -> bytes:
        global _next_request
        try:
            with _lock:
                delay = _next_request - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                _next_request = time.monotonic() + 3.0
                with self._http.stream("GET", url, **kwargs) as response:
                    response.raise_for_status()
                    buf = bytearray()
                    for block in response.iter_bytes():
                        buf.extend(block)
                        if len(buf) > limit:
                            raise BackendError("arXiv response exceeded the download limit")
                    return bytes(buf)
        except httpx.HTTPStatusError as exc:
            raise BackendError(f"arXiv HTTP {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise BackendError(f"arXiv request failed ({type(exc).__name__})") from exc

    def fetch(self, ident: str) -> tuple[Paper, bytes]:
        ident = normalize_id(ident)
        xml = self._get(API, 1024 * 1024, params={"id_list": ident})
        try:
            paper = _parse_feed(xml, ident)
        except (ET.ParseError, ValueError) as exc:
            raise BackendError("invalid arXiv Atom entry") from exc
        pdf = self._get(paper.pdf_url, _MAX_PDF)
        if not pdf.startswith(b"%PDF-"):
            raise BackendError("arXiv PDF download did not return a PDF")
        return paper, pdf
