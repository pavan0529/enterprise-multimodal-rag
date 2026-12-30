from shared.db.mongodb import vector_collection, vector_index_definition


from shared.db.vector_store import make_vector_store, make_embedding_model


def ensure_search_index(client, settings):
    from pymongo.errors import CollectionInvalid
    from pymongo.operations import SearchIndexModel
    db = client[settings.database]
    if settings.vector_collection not in db.list_collection_names():
        try:
            db.create_collection(settings.vector_collection)
        except CollectionInvalid:
            pass
    collection = vector_collection(client, settings)
    existing = list(collection.list_search_indexes(settings.vector_index))
    definition = vector_index_definition(settings)
    if existing:
        actual = existing[0].get("latestDefinition", {}).get("fields", [])
        wanted = definition["fields"]
        if actual and not all(any(all(item.get(k) == v for k, v in field.items()) for item in actual) for field in wanted):
            raise RuntimeError("Existing vector index has incompatible fields. Use a new index name or review Atlas manually.")
        return {"name": settings.vector_index, "created": False,
                "queryable": bool(existing[0].get("queryable"))}
    collection.create_search_index(SearchIndexModel(
        definition=definition, name=settings.vector_index, type="vectorSearch"))
    return {"name": settings.vector_index, "created": True, "queryable": False}
