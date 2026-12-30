"""Exercise the real FastAPI and LangGraph workflow with isolated external services."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from chat_service.core.application import create_app
from chat_service.models.state import AnswerDraft, QueryPlan
from chat_service.services.chat_service import ChatService
from chat_service.services.model_service import ClaudeGateway, ProviderError
from chat_service.utils.citations import INSUFFICIENT, build_sources, evidence_payload
from tests.helpers import settings_for


ROWS = [
    {"row_number": 1, "cells": [{"column": "A", "value": "Quarter"}, {"column": "B", "value": "Fictional revenue INR lakh"}]},
    {"row_number": 5, "cells": [{"column": "A", "value": "Q4"}, {"column": "B", "value": 150}]},
]
VISUAL = {
    "node_id": "p1", "score": 0.91, "text": "Strategy includes AI, automation and cloud.",
    "metadata": {"file_id": "ppt", "file_name": "strategy.pptx", "file_type": "pptx",
                 "source_type": "visual", "page_number": 2,
                 "screenshot_path": "ppt/page_0002.png",
                 "screenshot_url": "http://localhost:8000/screenshots/ppt/page_0002.png"},
}
EXCEL = {
    "node_id": "e1", "score": 0.87, "text": "2026 Q4 fictional sample revenue 150 INR lakh.",
    "metadata": {"file_id": "xlsx", "file_name": "revenue.xlsx", "file_type": "xlsx",
                 "source_type": "excel", "sheet_name": "Revenue", "row_start": 1, "row_end": 5,
                 "row_data": ROWS, "screenshot_url": None},
}


class Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, ordering):
        for field, direction in reversed(ordering):
            self.docs.sort(key=lambda d: d[field], reverse=direction == -1)
        return self

    def limit(self, limit):
        self.docs = self.docs[:limit]
        return self

    def __iter__(self):
        return iter(self.docs)


class FakeCollection:
    def __init__(self):
        self.rows = []
        self.indexes = []

    def create_index(self, keys, name):
        self.indexes.append((keys, name))
        return name

    def find(self, condition, projection=None):
        return Cursor([deepcopy(row) for row in self.rows
                       if all(row.get(key) == value for key, value in condition.items())])

    def insert_one(self, doc):
        self.rows.append(deepcopy(doc))


class FakeMongo:
    def __init__(self):
        self.admin = self
        self.db = {}

    def command(self, name):
        assert name == "ping"
        return {"ok": 1}

    def __getitem__(self, key):
        return self.db.setdefault(key, {})

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class Gateway:
    def __init__(self):
        self.plans = []
        self.responses = []
        self.route = "mixed"
        self.draft = AnswerDraft(status="answered", answer="AI and cloud [1]; fictional Q4 revenue INR 150 lakh [2].")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def plan(self, message, history):
        self.plans.append((message, deepcopy(history)))
        return QueryPlan(route=self.route, query="company question",
                         visual_query="strategy services", excel_query="Q4 revenue")

    def answer(self, message, history, plan, evidence):
        self.responses.append(deepcopy(evidence))
        return self.draft


class Search:
    def __init__(self):
        self.calls = []
        self.hits = {"visual": [VISUAL], "excel": [EXCEL], None: [VISUAL, EXCEL]}
        self.fail_first = set()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def search(self, query, kind):
        self.calls.append((query, kind))
        if kind in self.fail_first:
            self.fail_first.remove(kind)
            return []
        return deepcopy(self.hits[kind])


@pytest.fixture
def setup_chat(tmp_path):
    config = settings_for(tmp_path)
    folder = tmp_path / "screenshots" / "ppt"
    folder.mkdir(parents=True)
    (folder / "page_0002.png").write_bytes(b"image")
    mongo = FakeMongo()
    mongo.db[config.database] = {config.conversation_collection: FakeCollection()}
    gateway, search = Gateway(), Search()
    service = ChatService(config, connector=lambda _: mongo,
                          gateway_factory=lambda _: gateway, search_factory=lambda *_: search)
    app = create_app(config, service)
    with TestClient(app) as client:
        yield client, service, mongo, gateway, search


def ask(client, message="What are the strategy and sample Q4 revenue?", user_id="pavan"):
    return client.post("/chat", json={"user_id": user_id, "message": message})


def test_mixed_chat_returns_visual_and_raw_excel_citations(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    result = ask(client)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["status"] == "answered"
    assert data["answer"].endswith("[2].")
    visual, excel = data["source_nodes"]
    assert visual["source_type"] == "visual"
    assert visual["slide_number"] == 2
    assert visual["screenshot_available"] is True
    assert client.get(visual["screenshot_url"].replace("http://localhost:8000", "")).status_code == 200
    assert excel["source_type"] == "excel"
    assert excel["sheet_name"] == "Revenue"
    assert excel["row_data"] == ROWS
    assert excel["screenshot_url"] is None
    assert search.calls == [("strategy services", "visual"), ("Q4 revenue", "excel")]
    assert gateway.responses[0][1]["raw_rows"] == ROWS
    collection = mongo.db[service.settings.database][service.settings.conversation_collection]
    assert len(collection.rows) == 1
    assert collection.rows[0]["message"] == "What are the strategy and sample Q4 revenue?"
    assert collection.rows[0]["answer"] == data["answer"]
    assert set(mongo.db[service.settings.database]) == {"conversations"}
    assert len(collection.indexes) == 1


def test_persistent_history_followup_and_user_isolation(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    first = ask(client, "What are the strategy and sample Q4 revenue?")
    assert first.status_code == 200
    second = ask(client, "Can you explain that?")
    assert second.status_code == 200
    assert gateway.plans[1][1][0]["role"] == "user"
    assert gateway.plans[1][1][0]["content"] == "What are the strategy and sample Q4 revenue?"
    assert gateway.plans[1][1][1]["role"] == "assistant"
    assert ask(client, "A different question", user_id="other").status_code == 200
    assert gateway.plans[2][1] == []

    # New app/service object with same MongoDB retains conversation state.
    fresh = ChatService(service.settings, connector=lambda _: mongo,
                        gateway_factory=lambda _: gateway, search_factory=lambda *_: search)
    with TestClient(create_app(service.settings, fresh)) as new_client:
        history = new_client.get("/history/pavan").json()
        assert [turn["message"] for turn in history["turns"]] == [
            "What are the strategy and sample Q4 revenue?", "Can you explain that?"]
        assert len(new_client.get("/history/other").json()["turns"]) == 1
        assert new_client.get("/history/unknown").json()["turns"] == []
        assert len(new_client.get("/history/pavan?limit=1").json()["turns"]) == 1
        assert ask(new_client, "And the services?").status_code == 200
        assert any(x["content"] == "Can you explain that?" for x in gateway.plans[-1][1])


def test_visual_and_excel_routes_return_only_cited_sources(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    gateway.route = "visual"
    gateway.draft = AnswerDraft(status="answered", answer="Cloud services [1].")
    result = ask(client, "What does the slide say?").json()
    assert len(result["source_nodes"]) == 1
    assert result["source_nodes"][0]["source_type"] == "visual"
    gateway.route = "excel"
    gateway.draft = AnswerDraft(status="answered", answer="The synthetic Q4 revenue is 150 lakh [1].")
    result = ask(client, "What is the revenue in the worksheet?").json()
    assert result["source_nodes"][0]["source_type"] == "excel"
    assert search.calls == [("strategy services", "visual"), ("Q4 revenue", "excel")]


def test_unfiltered_search_and_citation_renumbering(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    gateway.route = "all"
    gateway.draft = AnswerDraft(status="answered", answer="Revenue is 150 lakh [2].")
    response = ask(client, "What is available?").json()
    assert response["answer"] == "Revenue is 150 lakh [1]."
    assert len(response["source_nodes"]) == 1
    assert response["source_nodes"][0]["citation_id"] == 1
    assert response["source_nodes"][0]["source_type"] == "excel"
    assert search.calls == [("company question", None)]


def test_missing_route_retries_once(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    search.fail_first.add("excel")
    response = ask(client, "Strategy with Q4 figures")
    assert response.status_code == 200
    assert [kind for _, kind in search.calls] == ["visual", "excel", "excel"]
    assert search.calls[-1] == ("Strategy with Q4 figures", "excel")


def test_empty_retrieval_returns_insufficient_without_answer_call(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    search.hits = {"visual": [], "excel": [], None: []}
    response = ask(client).json()
    assert response["status"] == "insufficient"
    assert response["answer"] == INSUFFICIENT
    assert response["source_nodes"] == []
    assert not gateway.responses
    assert len(search.calls) == 4


@pytest.mark.parametrize("answer", ["Invented claim [99].", "No citations.", "Only visual [1]."])
def test_invalid_or_incomplete_mixed_citations_fail_closed(setup_chat, answer):
    client, service, mongo, gateway, search = setup_chat
    gateway.draft = AnswerDraft(status="answered", answer=answer)
    response = ask(client).json()
    assert response["status"] == "insufficient"
    assert response["source_nodes"] == []


def test_partial_answer_when_one_requested_source_missing(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    search.hits["excel"] = []
    gateway.draft = AnswerDraft(status="partial", answer="The strategy includes cloud [1]. I could not find the revenue.")
    response = ask(client).json()
    assert response["status"] == "partial"
    assert len(response["source_nodes"]) == 1
    assert response["source_nodes"][0]["source_type"] == "visual"


def test_greeting_avoids_provider_and_search_and_is_saved(setup_chat):
    client, service, mongo, gateway, search = setup_chat
    response = ask(client, "Hello!").json()
    assert response["status"] == "greeting"
    assert response["source_nodes"] == []
    assert gateway.plans == search.calls == []
    assert client.get("/history/pavan").json()["turns"][0]["message"] == "Hello!"


def test_invalid_request_and_local_origin_policy(setup_chat):
    client, *_ = setup_chat
    assert ask(client, " ").status_code == 422
    assert ask(client, "valid", user_id="../secret").status_code == 422
    assert client.post("/chat", json={"user_id": "pavan"}).status_code == 422
    assert client.get("/history/pavan?limit=51").status_code == 422
    assert client.post("/chat", json={"user_id": "pavan", "message": "hello"},
                       headers={"Origin": "https://evil.example"}).status_code == 403
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/health", "/chat", "/history/{user_id}"}


def test_provider_error_and_database_error_are_sanitized(setup_chat):
    client, service, mongo, gateway, search = setup_chat

    def fail(*_):
        raise ProviderError("private API secret")

    gateway.plan = fail
    response = ask(client)
    assert response.status_code == 502
    assert "private API secret" not in response.text
    assert client.get("/history/pavan").json()["turns"] == []

    def unavailable(_):
        raise ServerSelectionTimeoutError("mongodb+srv://private:secret")

    service.connector = unavailable
    response = ask(client)
    assert response.status_code == 503
    assert "secret" not in response.text


def test_concurrent_same_user_returns_conflict(setup_chat):
    from hashlib import sha256
    client, service, *_ = setup_chat
    lock = service._user_locks[int(sha256(b"pavan").hexdigest()[:8], 16) % 64]
    with lock:
        assert ask(client).status_code == 409


def test_duplicate_page_chunks_and_large_rows_keep_exact_citations(tmp_path):
    config = settings_for(tmp_path)
    duplicate = deepcopy(VISUAL)
    second = deepcopy(VISUAL)
    second["node_id"] = "p2"
    second["text"] = "Second passage."
    large = deepcopy(EXCEL)
    large["metadata"]["row_data"] = [
        {"row_number": i, "cells": [{"column": "A", "value": "Q4 " + "x"*800}]}
        for i in range(1, 31)]
    sources = build_sources([VISUAL, duplicate, second, large], config)
    assert len(sources) == 2
    assert sources[0].text.count("Strategy") == 1
    assert "Second passage." in sources[0].text
    assert len(sources[1].row_data) == 30
    payload = evidence_payload(sources, "Q4")
    assert payload[1]["raw_rows_complete"] is False
    assert len(payload[1]["raw_rows"]) < 30
    assert sources[0].screenshot_available is False


def test_claude_gateway_uses_structured_output_and_no_external_knowledge(tmp_path):
    config = settings_for(tmp_path)
    client = Mock()
    client.messages.create.return_value = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(type="text", text='{"route":"mixed","query":"question","visual_query":"slide","excel_query":"revenue"}')])
    with ClaudeGateway(config, client=client) as gateway:
        plan = gateway.plan("question", [])
        assert plan.route == "mixed"
        payload = client.messages.create.call_args.kwargs
        assert payload["model"] == config.claude_model
        assert payload["thinking"] == {"type": "disabled"}
        assert payload["output_config"]["format"]["type"] == "json_schema"
        assert payload["output_config"]["format"]["schema"]["additionalProperties"] is False
        client.messages.create.return_value = SimpleNamespace(
            stop_reason="end_turn", content=[SimpleNamespace(
                type="text", text='{"status":"answered","answer":"AI strategy [1]."}')])
        draft = gateway.answer("question", [], plan, [{"citation_id": 1, "text": "AI strategy"}])
        assert draft.status == "answered"
        assert "AI strategy" in client.messages.create.call_args.kwargs["messages"][0]["content"]
        client.messages.create.return_value = SimpleNamespace(
            stop_reason="max_tokens", content=[])
        with pytest.raises(ProviderError):
            gateway.plan("question", [])
    client.close.assert_called_once()
