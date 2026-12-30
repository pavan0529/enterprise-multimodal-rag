def connect(settings):
    settings.require("mongo_uri")
    from pymongo import MongoClient
    return MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=10000,
                       connectTimeoutMS=10000, socketTimeoutMS=60000)


def vector_collection(client, settings):
    return client[settings.database][settings.vector_collection]


def vector_index_definition(settings):
    return {"fields": [
        {"type": "vector", "path": "embedding", "numDimensions": settings.embedding_dimensions,
         "similarity": "cosine"},
        {"type": "filter", "path": "metadata.source_type"},
        {"type": "filter", "path": "metadata.file_id"},
        {"type": "filter", "path": "metadata.file_name"},
        {"type": "filter", "path": "metadata.sheet_name"},
    ]}
