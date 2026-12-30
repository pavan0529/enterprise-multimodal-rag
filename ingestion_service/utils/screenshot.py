from pathlib import Path
import pymupdf as fitz


def render_pages(pdf: Path, directory: Path, dpi: int, max_pages: int):
    """Yield (one-based page number, image path). Never renumber filtered pages."""
    directory.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf) as document:
        if document.needs_pass:
            raise ValueError("Password-protected PDFs are not supported")
        if len(document) > max_pages:
            raise ValueError("PDF exceeds configured page limit; no pages processed")
        for i, page in enumerate(document, 1):
            if page.rect.width * page.rect.height * (dpi / 72) ** 2 > 25_000_000:
                raise ValueError("Page exceeds 25 megapixel render safety limit")
            image = directory / f"page_{i:04d}.png"
            page.get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csRGB).save(image)
            yield i, image
