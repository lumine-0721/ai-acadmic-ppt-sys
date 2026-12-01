"""Produce non-contract exports without modifying the source presentation."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from .markdown import write_text
from .pdf import write_pdf


def _sha(path: Path) -> str:
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def export_run(run_dir: Path, to: str = "pdf,md,notes") -> Path:
    formats = {x.strip() for x in to.split(",")}
    if not formats <= {"pdf", "md", "notes"}:
        raise ValueError("--to accepts a comma-separated selection of pdf,md,notes")
    root = run_dir.resolve(strict=True)
    source = root / "deck.pptx"
    before = _sha(source)
    dest = root / "exports"
    if dest.resolve() != dest:
        raise ValueError("exports must be a real directory inside the run")
    with TemporaryDirectory(prefix=".pptv01-export-", dir=root) as tmp:
        stage = Path(tmp)
        method = write_pdf(source, stage / "deck.pdf") if "pdf" in formats else None
        if formats & {"md", "notes"}:
            write_text(source, stage, formats)
        if _sha(source) != before:
            raise ValueError("source deck changed during export; outputs not published")
        files = sorted(p.relative_to(stage) for p in stage.rglob("*") if p.is_file())
        stamp = datetime.now(timezone.utc).isoformat()
        manifest = {
            "deck_sha256": before, "generated_at": stamp,
            "files": [{"path": f.as_posix(), "sha256": _sha(stage / f), "generated_at": stamp,
                       "method": method if f.name == "deck.pdf" else "python-pptx"} for f in files],
        }
        m = Path("manifest.json")
        (stage / m).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for f in [*files, m]:
            target = dest / f
            if target.resolve() != target or (target.exists() and not target.is_file()):
                raise ValueError(f"unexpected output destination for {f}")
        for f in [*files, m]:
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            (stage / f).replace(dest / f)
    return dest / "manifest.json"
