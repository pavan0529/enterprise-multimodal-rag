"""Read-only Atlas readiness checks."""
from shared.db.mongodb import connect, vector_collection


def health_status(settings, connector=connect):
    try:
        with connector(settings) as client:
            client.admin.command("ping")
            collection = vector_collection(client, settings)
            count = collection.count_documents({"embedding.0": {"$exists": True}})
            try:
                indexes = list(collection.list_search_indexes(settings.vector_index))
                index_ready = any(item.get("queryable", False) for item in indexes)
            except Exception:
                index_ready = False
            return 200, {"status": "healthy", "database_connected": True, "vectors_available": count > 0,
                         "vector_count": count, "index_queryable": index_ready,
                         "ready_for_retrieval": count > 0 and index_ready}
    except Exception:
        return 503, {"status": "unavailable", "database_connected": False, "vectors_available": False,
                     "vector_count": 0, "index_queryable": False, "ready_for_retrieval": False}

