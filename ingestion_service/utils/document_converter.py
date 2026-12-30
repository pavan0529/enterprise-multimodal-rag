"""Office COM automation runs on a logged-in Windows desktop only."""
import sys
from pathlib import Path


def convert_to_pdf(path: Path, target: Path) -> Path:
    extension = path.suffix.lower()
    if extension == ".pdf":
        return path
    if extension not in {".docx", ".pptx"}:
        raise ValueError("Unsupported visual document")
    if sys.platform != "win32":
        raise RuntimeError("DOCX/PPTX conversion needs Windows, pywin32 and desktop Office; run native ingestion.")
    import pythoncom
    from win32com.client import DispatchEx
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    app = document = None
    pythoncom.CoInitialize()
    try:
        if extension == ".docx":
            app = DispatchEx("Word.Application")
            app.DisplayAlerts = 0
            app.Visible = False
            app.AutomationSecurity = 3  # disable macros
            document = app.Documents.Open(str(path.resolve()), ReadOnly=True,
                                          AddToRecentFiles=False, ConfirmConversions=False)
            document.ExportAsFixedFormat(str(target.resolve()), 17)
        else:
            app = DispatchEx("PowerPoint.Application")
            app.AutomationSecurity = 3
            app.DisplayAlerts = 1  # ppAlertsNone
            document = app.Presentations.Open(str(path.resolve()), ReadOnly=True,
                                              Untitled=False, WithWindow=False)
            document.SaveAs(str(target.resolve()), 32)  # ppSaveAsPDF
    finally:
        try:
            if document is not None:
                document.Close()
        finally:
            try:
                if app is not None:
                    app.Quit()
            finally:
                pythoncom.CoUninitialize()
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError("Office conversion did not produce a PDF")
    return target
