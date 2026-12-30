"""Chat operations; ingestion is never imported or called."""
import logging
from threading import Lock
from hashlib import sha256

from shared.db.mongodb import connect
from chat_service.schemas.chat import ChatResponse, HistoryResponse
from chat_service.services.history_service import MongoConversationStore
from chat_service.services.model_service import ClaudeGateway
from chat_service.services.retrieval_service import AtlasSearch, EmbeddingProvider
from chat_service.services.rag_workflow import build_workflow


log = logging.getLogger(__name__)


class ChatBusyError(RuntimeError):
    pass


class ChatService:
    def __init__(self, settings, connector=connect, gateway_factory=ClaudeGateway,
                 search_factory=AtlasSearch):
        self.settings = settings
        self.connector = connector
        self.gateway_factory = gateway_factory
        self.search_factory = search_factory
        self.embeddings = EmbeddingProvider(settings)
        self._user_locks = [Lock() for _ in range(64)]
        self._index_lock = Lock()
        self._history_index_ready = False

    def _store(self, client):
        store = MongoConversationStore(client, self.settings)
        with self._index_lock:
            if not self._history_index_ready:
                store.ensure_index()
                self._history_index_ready = True
        return store

    def chat(self, user_id, message):
        # Preserve turn order in this single local service process.
        lock = self._user_locks[int(sha256(user_id.encode()).hexdigest()[:8], 16) % 64]
        if not lock.acquire(blocking=False):
            raise ChatBusyError("A chat request is already running; retry shortly.")
        try:
            self.settings.require("mongo_uri")
            with self.connector(self.settings) as client:
                client.admin.command("ping")
                store = self._store(client)
                history = store.memory(user_id)
                with self.gateway_factory(self.settings) as model, \
                        self.search_factory(client, self.settings, self.embeddings) as search:
                    graph = build_workflow(self.settings, model, search)
                    result = graph.invoke({"message": message, "history": history},
                                          config={"recursion_limit": 10})
                turn = store.save_turn(user_id, message, result["answer"],
                                       result["status"], result["source_nodes"])
                log.info("Chat result: %s, %d citations", turn.status, len(turn.source_nodes))
                return ChatResponse.model_validate(turn.model_dump())
        finally:
            lock.release()

    def history(self, user_id, limit):
        self.settings.require("mongo_uri")
        with self.connector(self.settings) as client:
            client.admin.command("ping")
            store = self._store(client)
            return HistoryResponse(user_id=user_id, turns=store.recent(user_id, limit))
