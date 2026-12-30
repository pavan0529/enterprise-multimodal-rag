"""Persistent MongoDB history, with LlamaIndex's bounded conversation memory."""
from datetime import datetime, timezone
from uuid import uuid4

from chat_service.schemas.chat import ConversationTurn


class MongoConversationStore:
    """One document per completed turn; writes are atomic and never trim old history."""

    def __init__(self, client, settings):
        if settings.conversation_collection in {settings.vector_collection, settings.manifest_collection}:
            raise ValueError("Conversation collection must be separate")
        self.collection = client[settings.database][settings.conversation_collection]
        self.settings = settings

    def ensure_index(self):
        self.collection.create_index(
            [("user_id", 1), ("created_at", -1), ("_id", -1)],
            name="user_history_order",
        )

    def recent(self, user_id, limit):
        # Return the newest turns in chronological order.
        rows = list(self.collection.find({"user_id": user_id})
                    .sort([("created_at", -1), ("_id", -1)]).limit(limit))
        turns = []
        for row in reversed(rows):
            if row["created_at"].tzinfo is None:
                row["created_at"] = row["created_at"].replace(tzinfo=timezone.utc)
            turns.append(ConversationTurn.model_validate(row))
        return turns

    def memory(self, user_id):
        from llama_index.core.llms import ChatMessage
        from llama_index.core.memory import ChatMemoryBuffer

        # Read just text for memory, not the stored raw rows/citation metadata.
        rows = list(self.collection.find({"user_id": user_id}, {"message": 1, "answer": 1})
                    .sort([("created_at", -1), ("_id", -1)])
                    .limit(self.settings.chat_history_turns))
        messages = []
        for turn in reversed(rows):
            messages.extend([ChatMessage(role="user", content=turn["message"]),
                             ChatMessage(role="assistant", content=turn["answer"])])
        # The persisted MongoDB turns are the backing store; only recent messages
        # that fit the LlamaIndex token budget are passed to the planner/LLM.
        memory = ChatMemoryBuffer.from_defaults(
            chat_history=messages, token_limit=self.settings.chat_memory_tokens)
        return [{"role": item.role.value, "content": item.content or ""}
                for item in memory.get()]

    def save_turn(self, user_id, message, answer, status, sources):
        turn = ConversationTurn(user_id=user_id, message_id=uuid4().hex,
                                message=message, answer=answer, status=status,
                                source_nodes=sources, created_at=datetime.now(timezone.utc))
        self.collection.insert_one({"_id": turn.message_id, **turn.model_dump()})
        return turn
