"""Read actual PowerPoint slide text, hierarchy, tables, images and notes."""
import hashlib
import html
import re
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from pptv01.contracts import ResearchRecord, SlidePlan, load_contract


def _literal(value: str) -> str:
    return re.sub(r"([\\\x60*_\[\]#!|>~-])", r"\\\1", html.escape(value, quote=False)).replace("\n", "<br>")


def _walk(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _walk(shape.shapes)
        else:
            yield shape


def write_text(source: Path, stage: Path, formats: set[str]) -> None:
    deck = Presentation(source)
    plan_path, brief_path = source.parent / "slide_plan.json", source.parent / "research_brief.json"
    pages = load_contract(SlidePlan, plan_path).pages if plan_path.is_file() else []
    if pages and len(pages) != len(deck.slides):
        raise ValueError("slide plan and presentation page counts differ; cannot assign citations")
    refs = {n.note_id: n for n in load_contract(ResearchRecord, brief_path).notes} if brief_path.is_file() else {}
    slides, script = [], ["# 讲者备注"]
    for index, slide in enumerate(deck.slides, 1):
        page = pages[index - 1] if pages else None
        title_shape = slide.shapes.title
        shapes = list(_walk(slide.shapes))
        title = title_shape.text.strip() if title_shape is not None else ""
        if not title:
            title = page.title if page else next((s.text.strip() for s in shapes if s.has_text_frame and s.text.strip()), f"Slide {index}")
        tf = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        note = tf.text.strip() if tf is not None else ""
        if not note and page:
            note = page.speaker_notes or ""
        script.append(f"## {index}. {_literal(title)}\n\n{note or '（无讲者备注）'}")
        if "md" not in formats:
            continue
        body = ["# " + _literal(title)]
        for shape in shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                image = shape.image
                name = f"{hashlib.sha256(image.blob).hexdigest()}.{image.ext}"
                media = stage / "media"
                media.mkdir(exist_ok=True)
                (media / name).write_bytes(image.blob)
                body.append(f"![{_literal(shape.name)}](media/{name})")
            elif shape.has_table:
                rows = [[_literal(cell.text) for cell in row.cells] for row in shape.table.rows]
                if rows:
                    rows.insert(1, ["---"] * len(rows[0]))
                    body.append("\n".join("| " + " | ".join(row) + " |" for row in rows))
            elif shape.has_text_frame and shape.text.strip() != title:
                paras = ["  " * p.level + "- " + _literal(p.text) for p in shape.text_frame.paragraphs if p.text.strip()]
                if paras:
                    body.append("\n".join(paras))
        if page and page.source_refs:
            citations = []
            for key in page.source_refs:
                if key not in refs:
                    raise ValueError(f"missing research note for {page.page_id}: {key}")
                n = refs[key]
                citations.append(f"[{key} · {_literal(n.title)}](<{n.source_url.replace('>', '%3E')}>)")
            body.append("来源：" + "；".join(citations))
        body.append("<!--\n" + html.escape(note).replace("--", "&#45;&#45;") + "\n-->")
        slides.append("\n\n".join(body))
    if "md" in formats:
        (stage / "deck.md").write_text("---\nmarp: true\n---\n\n" + "\n\n---\n\n".join(slides) + "\n", encoding="utf-8")
    if "notes" in formats:
        (stage / "speaker_notes.md").write_text("\n\n".join(script) + "\n", encoding="utf-8")
