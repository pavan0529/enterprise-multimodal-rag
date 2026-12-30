from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.utils.document_converter import convert_to_pdf
from ingestion_service.utils.screenshot import render_pages
from ingestion_service.utils.files import base_metadata


class VisualPipeline:
    def __init__(self, settings, classifier, parser, converter=convert_to_pdf):
        self.settings = settings
        self.classifier = classifier
        self.parser = parser
        self.converter = converter

    def prepare(self, source):
        """Convert and render on the coordinator thread, before remote calls."""
        directory = self.settings.data_dir / "screenshots" / source.file_id
        pdf_path = self.settings.data_dir / "converted" / f"{source.file_id}.pdf"
        pdf = self.converter(source.path, pdf_path)
        return list(render_pages(pdf, directory, self.settings.dpi, self.settings.max_pdf_pages))

    def process(self, source):
        return self.process_prepared(source, self.prepare(source))

    def process_prepared(self, source, pages):
        """Only classify and parse already-rendered images in a worker."""
        result = []
        for page, image in pages:
            if not self.classifier.useful(image):
                image.unlink(missing_ok=True)
                continue
            markdown = self.parser.markdown(image, self.settings.visual_tier)
            relative = image.relative_to(self.settings.data_dir / "screenshots").as_posix()
            metadata = {**base_metadata(source), "source_type": "visual", "page_number": page,
                        "screenshot_url": f"{self.settings.screenshot_base_url}/{relative}",
                        "screenshot_path": relative}
            result.append(KnowledgeUnit(markdown, metadata))
        return result
