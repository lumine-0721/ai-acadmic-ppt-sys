"""Keep explicit arXiv notes outside the relevance filter, with audited query results."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import quote

from pptv01.contracts import (
    ProductionPlan, QueryStatus, RelevanceInfo, ResearchNote, ResearchQueryRecord, ResearchRecord, ResearchStatus,
)
from pptv01.retrieval import BackendError, ResearchProvider

from .arxiv import ABS, ArxivClient
from .parse import Section, excerpt, parse_pdf

LICENSE_FALLBACK = "arXiv non-exclusive license (metadata CC0)"


def _slug(text: str) -> str:
    slug = re.sub(r"[^\w]+", "-", unicodedata.normalize("NFKC", text).casefold()).strip("-")
    return quote(slug or "section", safe="-")


def requested_queries(ids: tuple[str, ...]) -> list[str]:
    return [f"paper:{ident}" for ident in ids]


def paper_queries(record: ResearchRecord) -> list[ResearchQueryRecord]:
    return [q for q in record.queries if q.backend == "arxiv" and q.query.startswith("paper:")]


class PaperResearch:
    def __init__(self, ids: tuple[str, ...], base: ResearchProvider):
        self.ids = ids
        self.base = base

    def research(self, plan: ProductionPlan) -> ResearchRecord:
        notes: list[ResearchNote] = []
        queries: list[ResearchQueryRecord] = []
        with ArxivClient.from_env() as arxiv:
            for ident, query in zip(self.ids, requested_queries(self.ids)):
                stamp = datetime.now(timezone.utc)
                common = {"backend": "arxiv", "topic": plan.topic, "query": query,
                          "lang": "en", "requested_at": stamp}
                try:
                    paper, pdf = arxiv.fetch(ident)
                    sections = parse_pdf(pdf)
                except BackendError as exc:
                    queries.append(ResearchQueryRecord(**common, status=QueryStatus.error, hits=0, error=str(exc)))
                    continue
                anchors: dict[str, int] = {}
                for i, section in enumerate([Section("Abstract", excerpt(paper.summary)), *sections]):
                    slug = _slug(section.title)
                    anchors[slug] = anchors.get(slug, 0) + 1
                    anchor = slug if anchors[slug] == 1 else f"{slug}-{anchors[slug]}"
                    notes.append(ResearchNote(
                        note_id=f"R{len(notes) + 1:03d}", kind="reference",
                        title=f"{paper.title} — {section.title}", text=section.text,
                        source_url=f"{ABS}{ident}" + (f"#{anchor}" if i else ""),
                        source_name="arXiv", backend="arxiv", query=query,
                        license_or_terms=paper.license_url or LICENSE_FALLBACK,
                        doc_type="preprint", retrieved_at=stamp,
                    ))
                queries.append(ResearchQueryRecord(**common, status=QueryStatus.ok, hits=1))
        failed = sum(q.status is QueryStatus.error for q in queries)
        if failed:
            return ResearchRecord(
                run_id=plan.run_id, provider="arxiv", queries=queries, notes=notes,
                status=ResearchStatus.partial if notes else ResearchStatus.failed,
                summary="requested paper input failed: " + "; ".join(f"{q.query}: {q.error}"
                        for q in queries if q.status is QueryStatus.error),
            )
        base = self.base.research(plan)
        rf = base.relevance_filter
        if rf:
            payload = rf.model_dump()
            payload["n_candidates"] += len(notes)
            payload["n_kept"] += len(notes)
            payload["note"] = (rf.note + "; " if rf.note else "") + f"{len(notes)} explicit arXiv notes bypassed filtering"
            rf = RelevanceInfo.model_validate(payload)
        # Base notes are reassigned IDs in order, before any model sees either group.
        all_notes = notes + [ResearchNote.model_validate({**n.model_dump(), "note_id": f"R{len(notes) + i:03d}"})
                             for i, n in enumerate(base.notes, 1)]
        status = ResearchStatus.partial if any(q.status is QueryStatus.error for q in base.queries) else ResearchStatus.ok
        return ResearchRecord(
            run_id=plan.run_id, provider=f"arxiv+{base.provider}", queries=queries + base.queries,
            notes=all_notes, filtered=base.filtered, relevance_filter=rf, status=status,
            summary=f"{len(notes)} explicit arXiv notes; {base.summary}",
        )
