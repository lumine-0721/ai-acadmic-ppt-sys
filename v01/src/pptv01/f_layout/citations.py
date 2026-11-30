"""Standardized academic citations (CSL-JSON + GB/T 7714-2015 / APA) for Stage F & G.

Rules:
- Every cited entry MUST come strictly from verified sources acquired during the run:
  D-stage reference assets (``assets/A###.csl.json`` / ``assets/A###.json``) and
  B-stage ``research_brief.json`` notes referenced by ``SlidePage.source_refs``.
- Zero fabricated fields: missing authors/year/venue/DOI are omitted rather than invented.
- Numbering ``[1]``, ``[2]``, ... follows strict first-appearance order across the deck.
- Optional ``citeproc-py`` (BSD-2-Clause) renders official vendored CSL styles from
  ``v01/third_party/csl/`` (``CC BY-SA 3.0``, unmodified); when ``citeproc-py`` is not
  installed or cannot load, honestly degrades to ``formatter="fallback_minimal"``.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from pptv01.contracts import (
    AssetRecord,
    AssetRegistry,
    AssetStatus,
    AssetType,
    ResearchNote,
    ResearchRecord,
    SlideAssetMapping,
    SlidePlan,
    UserInputRequest,
    UserInputRequests,
    UserRequestKind,
    UserRequestStatus,
    load_contract,
)

_LOG = logging.getLogger(__name__)

ENV_CITATION_STYLE = "PPTV01_CITATION_STYLE"
DEFAULT_CITATION_STYLE = "gbt7714"
CITATIONS_ARTIFACT = "citations.json"

STYLE_FILES: dict[str, str] = {
    "gbt7714": "china-national-standard-gb-t-7714-2015-numeric.csl",
    "apa": "apa.csl",
}

_WORK_TYPE_MAP: dict[str, str] = {
    "journal-article": "article-journal",
    "article": "article-journal",
    "article-journal": "article-journal",
    "proceedings-article": "paper-conference",
    "conference-paper": "paper-conference",
    "book": "book",
    "monograph": "book",
    "book-chapter": "chapter",
    "posted-content": "article",
    "preprint": "article",
    "report": "report",
    "dataset": "dataset",
    "webpage": "webpage",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LEADING_NUM_RE = re.compile(r"^\s*(?:\[\d+\]|\d+[.)])\s*")


def csl_dir() -> Path:
    """Return the vendored CSL style directory ``v01/third_party/csl``."""
    return Path(__file__).resolve().parents[3] / "third_party" / "csl"


def get_citation_style(env: Mapping[str, str] | None = None) -> str:
    """Resolve ``PPTV01_CITATION_STYLE`` (``gbt7714`` default | ``apa``)."""
    source = os.environ if env is None else env
    raw = str(source.get(ENV_CITATION_STYLE, "") or "").strip().lower()
    if not raw or raw in ("gbt7714", "gb/t7714", "gb-t-7714", "gb7714", "numeric"):
        return "gbt7714"
    if raw in ("apa", "apa7"):
        return "apa"
    _LOG.warning(
        "Unrecognized %s=%r; falling back to default %r",
        ENV_CITATION_STYLE,
        raw,
        DEFAULT_CITATION_STYLE,
    )
    return DEFAULT_CITATION_STYLE


def parse_author_name(raw: str) -> dict[str, str]:
    """Convert an author string into a CSL name object without inventing parts."""
    text = str(raw or "").strip()
    if not text:
        return {}
    if _CJK_RE.search(text):
        return {"literal": text}
    if "," in text:
        family, given = [part.strip() for part in text.split(",", 1)]
        if family and given:
            return {"family": family, "given": given}
        return {"literal": text}
    parts = text.split()
    if len(parts) >= 2:
        return {"given": " ".join(parts[:-1]), "family": parts[-1]}
    return {"literal": text}


def _parse_iso_date_parts(raw: Any) -> list[int] | None:
    if isinstance(raw, datetime):
        return [raw.year, raw.month, raw.day]
    text = str(raw or "").strip()
    if not text:
        return None
    m = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", text)
    if not m:
        return None
    parts = [int(m.group(1))]
    if m.group(2):
        parts.append(int(m.group(2)))
    if m.group(3):
        parts.append(int(m.group(3)))
    return parts


def reference_record_to_csl_json(asset_id: str, rec: Mapping[str, Any]) -> dict[str, Any]:
    """Build a CSL-JSON object strictly from an acquired D-stage reference record."""
    raw_type = str(rec.get("type") or "").strip().lower()
    venue = str(rec.get("venue") or "").strip()
    csl_type = _WORK_TYPE_MAP.get(raw_type, "article-journal" if venue else "document")

    item: dict[str, Any] = {
        "id": str(asset_id).strip(),
        "type": csl_type,
    }
    title = str(rec.get("title") or "").strip()
    if title:
        item["title"] = title

    raw_authors = rec.get("authors")
    if isinstance(raw_authors, list):
        authors = [parsed for a in raw_authors if (parsed := parse_author_name(str(a)))]
        if authors:
            item["author"] = authors
    elif isinstance(raw_authors, str) and raw_authors.strip():
        authors = [parsed for a in raw_authors.split(",") if (parsed := parse_author_name(a))]
        if authors:
            item["author"] = authors

    year = rec.get("year")
    if isinstance(year, int) and 1000 <= year <= 2999:
        item["issued"] = {"date-parts": [[year]]}
    elif isinstance(year, str) and year.strip().isdigit():
        y_int = int(year.strip())
        if 1000 <= y_int <= 2999:
            item["issued"] = {"date-parts": [[y_int]]}

    if venue:
        item["container-title"] = venue
    elif rec.get("source"):
        src_name = str(rec.get("source") or "").strip()
        if src_name:
            item["publisher"] = src_name

    doi = str(rec.get("doi") or "").strip()
    if doi:
        item["DOI"] = doi

    url = str(rec.get("url") or "").strip()
    if url:
        item["URL"] = url

    acc_parts = _parse_iso_date_parts(rec.get("retrieved_at"))
    if acc_parts:
        item["accessed"] = {"date-parts": [acc_parts]}

    return item


def research_note_to_csl_json(note: ResearchNote) -> dict[str, Any]:
    """Construct a CSL-JSON object on the fly for a Stage B ``ResearchNote``."""
    raw_dt = (note.doc_type or "").strip().lower()
    if note.kind == "reference" and raw_dt in _WORK_TYPE_MAP:
        csl_type = _WORK_TYPE_MAP[raw_dt]
    else:
        csl_type = "webpage"

    item: dict[str, Any] = {
        "id": note.note_id,
        "type": csl_type,
        "title": note.title.strip(),
        "URL": str(note.source_url).strip(),
    }
    if note.source_name.strip():
        item["container-title"] = note.source_name.strip()
    acc_parts = _parse_iso_date_parts(note.retrieved_at)
    if acc_parts:
        item["accessed"] = {"date-parts": [acc_parts]}
    return item


def _format_author_list(item: Mapping[str, Any], *, max_authors: int = 3) -> str:
    authors = item.get("author")
    if not isinstance(authors, list) or not authors:
        return ""
    names: list[str] = []
    for a in authors[:max_authors]:
        if not isinstance(a, Mapping):
            continue
        if a.get("literal"):
            names.append(str(a["literal"]).strip())
        else:
            fam = str(a.get("family") or "").strip()
            giv = str(a.get("given") or "").strip()
            if fam and giv:
                names.append(f"{fam}, {giv}")
            elif fam or giv:
                names.append(fam or giv)
    if not names:
        return ""
    suffix = " et al." if len(authors) > max_authors else ""
    return ", ".join(names) + suffix


def _extract_year(item: Mapping[str, Any]) -> str:
    issued = item.get("issued")
    if isinstance(issued, Mapping):
        dp = issued.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
            return str(dp[0][0])
    return ""


def _extract_accessed(item: Mapping[str, Any]) -> str:
    acc = item.get("accessed")
    if isinstance(acc, Mapping):
        dp = acc.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
            parts = dp[0]
            if len(parts) >= 3:
                return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
            return "-".join(str(p) for p in parts)
    return ""


def format_fallback_minimal(item: Mapping[str, Any]) -> str:
    """Honest minimal citation string: ``作者. 标题. 来源, 年. DOI/URL`` (no fabricated fields)."""
    author_s = _format_author_list(item)
    title_s = str(item.get("title") or "").strip()
    source_s = str(item.get("container-title") or item.get("publisher") or "").strip()
    year_s = _extract_year(item)
    doi_s = str(item.get("DOI") or "").strip()
    url_s = str(item.get("URL") or "").strip()
    acc_s = _extract_accessed(item)

    segments: list[str] = []
    if author_s:
        segments.append(author_s.rstrip("."))
    if title_s:
        segments.append(title_s.rstrip("."))
    src_year = ""
    if source_s and year_s:
        src_year = f"{source_s}, {year_s}"
    elif source_s:
        src_year = source_s
    elif year_s:
        src_year = year_s
    if src_year:
        segments.append(src_year.rstrip("."))

    locator = ""
    if doi_s:
        locator = f"https://doi.org/{doi_s}" if not doi_s.lower().startswith("http") else doi_s
    elif url_s:
        locator = url_s
    if locator:
        if acc_s and item.get("type") == "webpage":
            segments.append(f"{locator} (accessed {acc_s})")
        else:
            segments.append(locator)

    if not segments:
        return str(item.get("id") or "unknown")
    return ". ".join(segments) + "."


def format_short_citation(number: int, item: Mapping[str, Any], *, style: str = DEFAULT_CITATION_STYLE) -> str:
    """Short bottom-anchored slide citation ``[n] ...`` preserving R8-L footer readability."""
    authors = item.get("author")
    first_author = ""
    if isinstance(authors, list) and authors:
        a0 = authors[0]
        if isinstance(a0, Mapping):
            first_author = str(a0.get("family") or a0.get("literal") or a0.get("given") or "").strip()
            if first_author and len(authors) > 1:
                first_author = f"{first_author} et al."
    year_s = _extract_year(item)
    title_s = str(item.get("title") or "").strip()
    source_s = str(item.get("container-title") or item.get("publisher") or "").strip()

    label = first_author or source_s or title_s[:36]
    if len(label) > 36:
        label = label[:35].rstrip() + "…"

    if style == "apa":
        if label and year_s:
            return f"[{number}] ({label}, {year_s})"
        if title_s:
            short_t = title_s[:42] + ("…" if len(title_s) > 42 else "")
            return f"[{number}] ({short_t})"
        return f"[{number}] {label or item.get('id', '')}"

    # Default GB/T 7714-2015 numeric short form
    if first_author and year_s:
        return f"[{number}] {first_author} ({year_s})"
    if title_s:
        short_t = title_s[:42] + ("…" if len(title_s) > 42 else "")
        yr = f" ({year_s})" if year_s else ""
        return f"[{number}] {short_t}{yr}"
    return f"[{number}] {label or item.get('id', '')}"


def format_csl_bibliography(
    csl_items: Sequence[dict[str, Any]],
    *,
    style: str = DEFAULT_CITATION_STYLE,
) -> tuple[str, str, dict[str, str]]:
    """Render CSL-JSON entries via optional ``citeproc-py``, else ``fallback_minimal``.

    Returns ``(formatter_name, csl_filename, {item_id: rendered_text_without_number_prefix})``.
    """
    eff_style = style if style in STYLE_FILES else DEFAULT_CITATION_STYLE
    csl_filename = STYLE_FILES[eff_style]
    csl_path = csl_dir() / csl_filename

    if not csl_items:
        try:
            import citeproc  # noqa: F401

            return ("citeproc-py", csl_filename, {})
        except Exception:
            return ("fallback_minimal", csl_filename, {})

    try:
        from citeproc import Citation, CitationItem, CitationStylesBibliography, CitationStylesStyle, formatter
        from citeproc.source.json import CiteProcJSON

        if not csl_path.is_file():
            raise FileNotFoundError(f"vendored CSL style missing: {csl_path}")

        bib_source = CiteProcJSON(list(csl_items))
        bib_style = CitationStylesStyle(str(csl_path), validate=False)
        bibliography = CitationStylesBibliography(bib_style, bib_source, formatter.plain)
        for item in csl_items:
            bibliography.register(Citation([CitationItem(str(item["id"]))]))

        rendered_list = [str(entry).strip() for entry in bibliography.bibliography()]
        if len(rendered_list) != len(csl_items):
            raise RuntimeError(
                f"citeproc bibliography length mismatch: {len(rendered_list)} != {len(csl_items)}"
            )
        rendered: dict[str, str] = {}
        for item, line in zip(csl_items, rendered_list):
            clean = _LEADING_NUM_RE.sub("", " ".join(line.split())).strip()
            rendered[str(item["id"])] = clean or format_fallback_minimal(item)
        return ("citeproc-py", csl_filename, rendered)
    except Exception as exc:  # noqa: BLE001
        _LOG.debug("citeproc-py unavailable or failed (%s); using fallback_minimal", exc)
        rendered = {str(item["id"]): format_fallback_minimal(item) for item in csl_items}
        return ("fallback_minimal", csl_filename, rendered)


@dataclass(frozen=True)
class CitationEntry:
    number: int
    key: str
    source_type: str  # "reference_asset" | "research_note" | "user_reference"
    asset_id: str | None
    source_ref: str | None
    csl_item: dict[str, Any]
    short: str
    full: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "key": self.key,
            "source_type": self.source_type,
            "asset_id": self.asset_id,
            "source_ref": self.source_ref,
            "csl_item": self.csl_item,
            "short": self.short,
            "full": self.full,
        }


@dataclass(frozen=True)
class DeckCitations:
    run_id: str
    style: str
    csl_file: str
    formatter: str  # "citeproc-py" | "fallback_minimal"
    entries: list[CitationEntry] = field(default_factory=list)
    per_page_numbers: dict[str, list[int]] = field(default_factory=dict)
    per_page_short: dict[str, list[str]] = field(default_factory=dict)
    per_page_full: dict[str, list[str]] = field(default_factory=dict)
    deck_bibliography: list[str] = field(default_factory=list)

    def to_artifact_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "style": self.style,
            "csl_file": self.csl_file,
            "formatter": self.formatter,
            "entries": [e.to_dict() for e in self.entries],
            "per_page": {pid: list(nums) for pid, nums in self.per_page_numbers.items()},
            "deck_bibliography": list(self.deck_bibliography),
        }


def _load_reference_csl_item(
    run_dir: Path,
    asset: AssetRecord | None,
    req: UserInputRequest | None,
    fallback_id: str,
) -> dict[str, Any] | None:
    rel_path = ""
    if req and req.status is UserRequestStatus.provided and req.provided:
        rel_path = req.provided.file
    elif asset and asset.file_path:
        rel_path = asset.file_path

    # 1. Prefer companion assets/A###.csl.json emitted by Stage D
    if rel_path:
        p = run_dir / rel_path
        csl_candidate = p.with_suffix(".csl.json") if p.suffix.lower() == ".json" else Path(str(p) + ".csl.json")
        if csl_candidate.is_file():
            try:
                loaded = json.loads(csl_candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and loaded.get("id"):
                    return loaded
            except (OSError, json.JSONDecodeError):
                pass
        # 2. Fall back to Stage D reference JSON record (assets/A###.json)
        if p.is_file() and p.suffix.lower() == ".json":
            try:
                rec = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(rec, dict):
                    return reference_record_to_csl_json(fallback_id, rec)
            except (OSError, json.JSONDecodeError):
                pass

    # 3. Minimal record strictly from AssetRecord / UserInputRequest metadata
    if asset is not None:
        rec: dict[str, Any] = {
            "title": asset.identifier or asset.notes or asset.asset_id,
            "source": asset.source_name or "",
            "url": asset.source_url or "",
            "doi": asset.identifier if (asset.identifier and "/" in asset.identifier) else "",
            "authors": [a.strip() for a in (asset.author or "").split(",") if a.strip()],
            "retrieved_at": asset.retrieved_at.isoformat() if asset.retrieved_at else "",
        }
        return reference_record_to_csl_json(asset.asset_id, rec)
    if req and req.provided:
        return reference_record_to_csl_json(
            req.request_id,
            {"title": req.need, "source": req.provided.source, "url": ""},
        )
    return None


def _load_research_notes_by_id(run_dir: Path) -> dict[str, ResearchNote]:
    rb_path = run_dir / "research_brief.json"
    if not rb_path.is_file():
        return {}
    try:
        rec = load_contract(ResearchRecord, rb_path)
        return {n.note_id: n for n in rec.notes}
    except Exception:  # noqa: BLE001
        return {}


def build_deck_citations(
    run_id: str,
    slide_plan: SlidePlan,
    mapping: SlideAssetMapping,
    reg: AssetRegistry | None,
    uir: UserInputRequests | None,
    run_dir: Path,
    *,
    env: Mapping[str, str] | None = None,
) -> DeckCitations:
    """Build deck-ordered ``[1]..[N]`` citations from real Stage D references & Stage B notes."""
    run_dir = Path(run_dir)
    style = get_citation_style(env)
    reg_by_id = {a.asset_id: a for a in reg.assets} if reg else {}
    uir_by_id = {r.request_id: r for r in uir.requests} if uir else {}
    notes_by_id = _load_research_notes_by_id(run_dir)

    ordered_keys: list[str] = []
    meta_by_key: dict[str, tuple[str, str | None, str | None, dict[str, Any]]] = {}
    canonical_by_locator: dict[str, str] = {}
    per_page_keys: dict[str, list[str]] = {}

    def _locator_fingerprint(csl_item: Mapping[str, Any]) -> str:
        doi = str(csl_item.get("DOI") or "").strip().lower()
        if doi:
            doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
            return f"doi:{doi}"
        url = str(csl_item.get("URL") or "").strip().lower().rstrip("/")
        if url:
            if "doi.org/" in url:
                return "doi:" + url.split("doi.org/", 1)[1]
            return f"url:{url}"
        return ""

    def _register(
        page_id: str,
        key: str,
        source_type: str,
        asset_id: str | None,
        source_ref: str | None,
        csl_item: dict[str, Any],
    ) -> None:
        fp = _locator_fingerprint(csl_item)
        if fp and fp in canonical_by_locator:
            canon_key = canonical_by_locator[fp]
            page_list = per_page_keys.setdefault(page_id, [])
            if canon_key not in page_list:
                page_list.append(canon_key)
            return
        if key not in meta_by_key:
            ordered_keys.append(key)
            item_copy = dict(csl_item)
            item_copy["id"] = key
            meta_by_key[key] = (source_type, asset_id, source_ref, item_copy)
            if fp:
                canonical_by_locator[fp] = key
        page_list = per_page_keys.setdefault(page_id, [])
        if key not in page_list:
            page_list.append(key)

    for page in slide_plan.pages:
        pid = page.page_id
        per_page_keys.setdefault(pid, [])

        # 1. Accepted reference assets mapped to this page
        for m in mapping.mappings:
            if m.page_id != pid or not m.accepted:
                continue
            asset = reg_by_id.get(m.asset_id) if m.asset_id else None
            req = uir_by_id.get(m.request_id) if m.request_id else None
            is_ref = False
            if req and req.status is UserRequestStatus.provided and req.kind is UserRequestKind.reference:
                is_ref = True
            elif (
                asset
                and asset.status in (AssetStatus.acquired, AssetStatus.drawn, AssetStatus.substituted)
                and asset.type is AssetType.reference
            ):
                is_ref = True
            if not is_ref:
                continue
            ref_id = m.asset_id or m.request_id or "ref"
            csl_item = _load_reference_csl_item(run_dir, asset, req, ref_id)
            if csl_item is None:
                continue
            src_type = "user_reference" if (req and not asset) else "reference_asset"
            _register(pid, ref_id, src_type, m.asset_id, None, csl_item)

        # 2. Research notes cited via page.source_refs (Stage B research_brief.json)
        for sref in page.source_refs:
            note = notes_by_id.get(sref)
            if note is None:
                continue
            _register(pid, sref, "research_note", None, sref, research_note_to_csl_json(note))

    ordered_csl_items = [meta_by_key[k][3] for k in ordered_keys]
    formatter_name, csl_filename, rendered_by_key = format_csl_bibliography(ordered_csl_items, style=style)

    entries: list[CitationEntry] = []
    entry_by_key: dict[str, CitationEntry] = {}
    for idx, key in enumerate(ordered_keys, start=1):
        src_type, aid, sref, csl_item = meta_by_key[key]
        short_s = format_short_citation(idx, csl_item, style=style)
        full_body = rendered_by_key.get(key) or format_fallback_minimal(csl_item)
        full_s = f"[{idx}] {full_body}"
        ent = CitationEntry(
            number=idx,
            key=key,
            source_type=src_type,
            asset_id=aid,
            source_ref=sref,
            csl_item=csl_item,
            short=short_s,
            full=full_s,
        )
        entries.append(ent)
        entry_by_key[key] = ent

    per_page_numbers: dict[str, list[int]] = {}
    per_page_short: dict[str, list[str]] = {}
    per_page_full: dict[str, list[str]] = {}
    for page in slide_plan.pages:
        pid = page.page_id
        keys = per_page_keys.get(pid, [])
        per_page_numbers[pid] = [entry_by_key[k].number for k in keys]
        per_page_short[pid] = [entry_by_key[k].short for k in keys]
        per_page_full[pid] = [entry_by_key[k].full for k in keys]

    deck_bibliography = [e.full for e in entries]
    return DeckCitations(
        run_id=run_id,
        style=style,
        csl_file=csl_filename,
        formatter=formatter_name,
        entries=entries,
        per_page_numbers=per_page_numbers,
        per_page_short=per_page_short,
        per_page_full=per_page_full,
        deck_bibliography=deck_bibliography,
    )


def write_citations_artifact(deck_citations: DeckCitations, run_dir: Path) -> Path:
    """Persist non-contract ``<run_dir>/citations.json``."""
    out = Path(run_dir) / CITATIONS_ARTIFACT
    out.write_text(
        json.dumps(deck_citations.to_artifact_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return out


def load_citations_artifact(run_dir: Path) -> dict[str, Any] | None:
    """Load ``<run_dir>/citations.json`` when present and valid JSON."""
    p = Path(run_dir) / CITATIONS_ARTIFACT
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def append_citation_notes(
    note_lines: list[str],
    *,
    citations_data: Mapping[str, Any] | None,
    page_id: str,
    is_last_slide: bool,
    page_sources: list[str] | None = None,
) -> None:
    """Append per-page full references (and full deck bibliography on the last slide) to speaker notes."""
    if not citations_data:
        return
    entries = citations_data.get("entries")
    if not isinstance(entries, list) or not entries:
        return
    by_num: dict[int, Mapping[str, Any]] = {}
    for ent in entries:
        if isinstance(ent, Mapping) and isinstance(ent.get("number"), int):
            by_num[int(ent["number"])] = ent

    per_page = citations_data.get("per_page")
    page_nums: list[int] = []
    if isinstance(per_page, Mapping):
        raw_nums = per_page.get(page_id)
        if isinstance(raw_nums, list):
            page_nums = [int(n) for n in raw_nums if isinstance(n, int) and int(n) in by_num]

    if page_nums:
        page_entries = [str(by_num[n].get("full") or "").strip() for n in page_nums]
        page_entries = [x for x in page_entries if x]
        if page_entries:
            note_lines.append("参考文献（本页引用）：")
            note_lines.extend(page_entries)
        if page_sources is not None:
            for n in page_nums:
                csl = by_num[n].get("csl_item")
                if isinstance(csl, Mapping):
                    url = str(csl.get("URL") or "").strip()
                    doi = str(csl.get("DOI") or "").strip()
                    if url:
                        page_sources.append(url)
                    elif doi:
                        page_sources.append(f"https://doi.org/{doi}")

    if is_last_slide:
        deck_bib = citations_data.get("deck_bibliography")
        if not isinstance(deck_bib, list) or not deck_bib:
            deck_bib = [str(e.get("full") or "").strip() for e in entries if isinstance(e, Mapping)]
        deck_bib = [str(x).strip() for x in deck_bib if str(x).strip()]
        if deck_bib:
            style = str(citations_data.get("style") or DEFAULT_CITATION_STYLE)
            fmt = str(citations_data.get("formatter") or "fallback_minimal")
            note_lines.append(f"全 deck 参考文献表（style={style}, formatter={fmt}）：")
            note_lines.extend(deck_bib)
