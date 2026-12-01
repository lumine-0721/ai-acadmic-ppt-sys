"""Native, read-only PDF conversion with owned Office session cleanup."""
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from pptv01.renderers.protocol import RendererUnavailableError
from pptv01.renderers.powerpoint_com.session import _list_powerpnt_pids, open_powerpoint_session


def _powerpoint(source: Path, target: Path) -> None:
    with open_powerpoint_session(allow_existing_powerpoint=False) as session:
        owned = session.spawned_pids
        with session.step("export:open-read-only"):
            pres = session.track_presentation(session.app.Presentations.Open(str(source), -1, 0, 0))
        try:
            with session.step("export:pdf"):
                pres.SaveAs(str(target), 32)
        finally:
            session.close_presentation(pres)
            del pres
    if owned & _list_powerpnt_pids():
        raise RuntimeError("PDF conversion left a session-owned POWERPNT.EXE running")


def write_pdf(source: Path, target: Path) -> str:
    unavailable = "PowerPoint COM is Windows-only"
    method = ""
    if sys.platform == "win32":
        try:
            _powerpoint(source, target)
            method = "powerpoint_com"
        except RendererUnavailableError as exc:
            unavailable = str(exc)
    if not method:
        binary = shutil.which("soffice") or shutil.which("libreoffice")
        if not binary:
            raise RuntimeError(f"no PDF converter available: {unavailable}; soffice not installed")
        with TemporaryDirectory() as profile:
            proc = subprocess.run(
                [binary, "-env:UserInstallation=" + Path(profile).as_uri(), "--headless",
                 "--convert-to", "pdf", "--outdir", str(target.parent), str(source)],
                capture_output=True, timeout=120, check=False,
            )
        if proc.returncode:
            raise RuntimeError(f"soffice PDF conversion exited {proc.returncode}")
        method = "soffice"
    if not target.is_file():
        raise RuntimeError(f"{method} produced no PDF")
    with target.open("rb") as fp:
        if fp.read(5) != b"%PDF-":
            raise RuntimeError(f"{method} produced invalid PDF output")
    return method
