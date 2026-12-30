"""Shared vector access and the identical embedding model for both services."""

def make_vector_store(client, settings, async_client):
    from llama_index.vector_stores.mongodb import MongoDBAtlasVectorSearch
    return MongoDBAtlasVectorSearch(
        client, async_mongodb_client=async_client, db_name=settings.database, collection_name=settings.vector_collection,
        vector_index_name=settings.vector_index,
    )


def make_embedding_model(settings):
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding
    return HuggingFaceEmbedding(model_name=settings.embedding_model, normalize=True,
                                device="cpu", max_length=512, embed_batch_size=16,
                                trust_remote_code=False)


