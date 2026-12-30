"""Claude Haiku structured planning and grounded answer generation."""
import json
import logging
from chat_service.models.state import AnswerDraft, QueryPlan
from chat_service.prompts.rag_prompt import PLANNER_PROMPT, ANSWER_PROMPT


log = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    pass


def _schema(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


PLAN_SCHEMA = _schema({
    "route": {"type": "string", "enum": ["all", "visual", "excel", "mixed", "greeting"]},
    "query": {"type": "string"},
    "visual_query": {"type": "string"},
    "excel_query": {"type": "string"},
})
ANSWER_SCHEMA = _schema({
    "status": {"type": "string", "enum": ["answered", "partial", "insufficient"]},
    "answer": {"type": "string"},
})


class ClaudeGateway:
    def __init__(self, settings, client=None):
        self.settings = settings
        self.client = client

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.client is not None:
            try:
                self.client.close()
            except Exception as exc:
                log.warning("Claude client cleanup failed (%s)", type(exc).__name__)

    def _json(self, system, payload, schema, model_type, max_tokens):
        try:
            if self.client is None:
                from anthropic import Anthropic
                self.settings.require("anthropic_key")
                self.client = Anthropic(api_key=self.settings.anthropic_key,
                                        max_retries=0, timeout=120)
            response = self.client.messages.create(
                model=self.settings.claude_model, system=system,
                max_tokens=max_tokens, thinking={"type": "disabled"},
                output_config={"format": {"type": "json_schema", "schema": schema}},
                messages=[{"role": "user", "content": json.dumps(
                    payload, ensure_ascii=False, default=str)}],
            )
            if getattr(response, "stop_reason", None) != "end_turn":
                raise ValueError("Incomplete model output")
            content = "".join(block.text for block in response.content if block.type == "text")
            return model_type.model_validate_json(content)
        except Exception as exc:
            # Do not include provider error bodies, keys or source contents.
            raise ProviderError("Claude request failed") from exc

    def plan(self, message, history):
        return self._json(PLANNER_PROMPT, {"message": message, "history": history},
                          PLAN_SCHEMA, QueryPlan, max_tokens=1024)

    def answer(self, message, history, plan, evidence):
        return self._json(ANSWER_PROMPT, {
            "message": message, "standalone_question": plan.query,
            "route": plan.route, "history": history, "evidence": evidence,
        }, ANSWER_SCHEMA, AnswerDraft, max_tokens=2048)
