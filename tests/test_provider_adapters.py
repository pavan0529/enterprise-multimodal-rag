import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from ingestion_service.services.classifier_service import ClaudeClassifier
from ingestion_service.services.parser_service import LlamaParser
from ingestion_service.utils.cache import ResponseCache


class RecordingMessages:
    def __init__(self, text):
        self.text = text
        self.calls = []
    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


class RecordingParse:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []
    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(markdown=SimpleNamespace(pages=self.pages))


class ProviderTests(unittest.TestCase):
    def test_classifier_sends_png_and_strict_yes_no(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            image = root / "page.png"
            image.write_bytes(b"test bytes")
            messages = RecordingMessages('{"decision": "YES"}')
            classifier = ClaudeClassifier.__new__(ClaudeClassifier)
            classifier.client = SimpleNamespace(messages=messages)
            classifier.model = "claude-haiku-5-5"
            classifier.cache = ResponseCache(root / "cache")
            self.assertTrue(classifier.useful(image))
            self.assertTrue(classifier.useful(image))
            self.assertEqual(len(messages.calls), 1)
            payload = messages.calls[0]["messages"][0]["content"][0]["source"]
            self.assertEqual(payload["media_type"], "image/png")
            self.assertEqual(messages.calls[0]["thinking"], {"type": "disabled"})
            self.assertEqual(messages.calls[0]["output_config"]["format"]["schema"]["properties"]["decision"]["enum"], ["YES", "NO"])
            messages.text = "MAYBE"
            image.write_bytes(b"different")
            with self.assertRaises(ValueError):
                classifier.useful(image)

    def test_parser_uses_v2_sdk_and_cache(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "page.png"
            file.write_bytes(b"testing")
            parsing = RecordingParse([SimpleNamespace(success=True, markdown="# Verified")])
            uploads = []
            def upload(**kwargs):
                uploads.append(kwargs)
                return SimpleNamespace(id="file-1")
            parser = LlamaParser.__new__(LlamaParser)
            parser.client = SimpleNamespace(parsing=parsing, files=SimpleNamespace(create=upload))
            parser.cache = ResponseCache(root / "cache")
            self.assertEqual(parser.markdown(file, "cost_effective"), "# Verified")
            self.assertEqual(parser.markdown(file, "cost_effective"), "# Verified")
            self.assertEqual(len(uploads), 1)
            self.assertEqual(uploads[0]["purpose"], "parse")
            self.assertEqual(parsing.calls[0]["expand"], ["markdown"])
            self.assertEqual(parsing.calls[0]["file_id"], "file-1")

    def test_parser_does_not_cache_failure(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "page.png"
            file.write_bytes(b"testing")
            parsing = RecordingParse([SimpleNamespace(success=False, markdown=None)])
            parser = LlamaParser.__new__(LlamaParser)
            parser.client = SimpleNamespace(parsing=parsing, files=SimpleNamespace(
                create=lambda **_: SimpleNamespace(id="file-1")))
            parser.cache = ResponseCache(root / "cache")
            with self.assertRaises(RuntimeError):
                parser.markdown(file, "cost_effective")
            parsing.pages = [SimpleNamespace(success=True, markdown="Recovered")]
            self.assertEqual(parser.markdown(file, "cost_effective"), "Recovered")
