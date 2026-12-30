"""Claude Haiku visual classification with a strict two-value JSON schema."""
import json
from base64 import b64encode
from ingestion_service.prompts.classifier_prompt import CLASSIFIER_PROMPT
from ingestion_service.utils.worker_client import WorkerClient


class ClaudeClassifier:
    def __init__(self, settings, cache):
        settings.require("anthropic_key")
        from anthropic import Anthropic
        self.client = WorkerClient(lambda: Anthropic(api_key=settings.anthropic_key, max_retries=0, timeout=120))
        self.model = settings.claude_model
        self.cache = cache

    def close(self):
        self.client.close()

    def useful(self, image):
        content = image.read_bytes()
        # Preserve the exact prompt and cache key from the successful Windows fix.
        prompt = CLASSIFIER_PROMPT.replace(
            "Answer only YES or NO.",
            "Return a JSON object with one decision field: YES or NO.",
        )

        def call():
            response = self.client.messages.create(
                model=self.model,
                max_tokens=256,
                thinking={"type": "disabled"},
                system=prompt,
                output_config={"format": {"type": "json_schema", "schema": {
                    "type": "object",
                    "properties": {"decision": {"type": "string", "enum": ["YES", "NO"]}},
                    "required": ["decision"],
                    "additionalProperties": False,
                }}},
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": b64encode(content).decode("ascii")}},
                    {"type": "text", "text": "Classify this document page."},
                ]}],
            )
            stop_reason = getattr(response, "stop_reason", "end_turn")
            if stop_reason != "end_turn":
                raise ValueError(f"Classification stopped: {stop_reason}")
            answer = "".join(block.text for block in response.content if block.type == "text").strip()
            try:
                result = json.loads(answer)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid classification JSON. Stop reason: {stop_reason}. Text length: {len(answer)}"
                ) from exc
            if (not isinstance(result, dict) or set(result) != {"decision"}
                    or result["decision"] not in ["YES", "NO"]):
                raise ValueError("Invalid classification decision")
            return result["decision"] == "YES"

        return self.cache.get_or_run("classification", content, self.model + prompt + "|structured-v2", call)
