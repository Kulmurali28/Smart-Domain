import voyageai
from config import settings
from database import get_api_key

_voyage_client = None


def get_voyage_client(api_key: str | None = None):
    global _voyage_client
    if api_key and api_key != settings.VOYAGE_API_KEY:
        return voyageai.AsyncClient(api_key=api_key)
    if _voyage_client is None and settings.VOYAGE_API_KEY:
        _voyage_client = voyageai.AsyncClient(api_key=settings.VOYAGE_API_KEY)
    return _voyage_client


async def _resolve_embedding_keys(user_id: str = "") -> tuple[str, str]:
    voyage_key = ""
    openai_key = ""
    if user_id and user_id != "system":
        voyage_key = (await get_api_key(user_id, "voyage")) or ""
        openai_key = (await get_api_key(user_id, "openai")) or ""
    voyage_key = voyage_key or settings.VOYAGE_API_KEY
    openai_key = openai_key or settings.OPENAI_API_KEY
    return voyage_key, openai_key


async def get_embedding(text: str, user_id: str = "") -> list[float]:
    """
    Get embedding for a single text string.
    Used for query embedding at search time.
    """
    return (await get_embeddings_batch([text], user_id=user_id))[0]


async def get_embeddings_batch(
    texts: list[str],
    input_type: str = "document",
    user_id: str = "",
) -> list[list[float]]:
    """
    Get embeddings for multiple texts.
    input_type: "document" for ingestion,
                "query" for search queries
    """
    if not texts:
        return []

    voyage_key, openai_key = await _resolve_embedding_keys(user_id)

    # Primary: Voyage AI
    if voyage_key:
        client = get_voyage_client(voyage_key)
        if client:
            try:
                all_embeddings = []
                batch_size = 32
                for i in range(0, len(texts), batch_size):
                    batch = texts[i:i + batch_size]
                    result = await client.embed(
                        batch,
                        model=settings.DEFAULT_EMBED_MODEL or "voyage-3",
                        input_type=input_type,
                    )
                    all_embeddings.extend(result.embeddings)
                return all_embeddings
            except Exception as e:
                print(f"Voyage AI embedding failed: {e}")

    # Fallback: OpenAI
    if openai_key:
        try:
            from openai import AsyncOpenAI
            oai = AsyncOpenAI(api_key=openai_key)
            all_embeddings = []
            batch_size = 32
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                response = await oai.embeddings.create(
                    input=batch,
                    model="text-embedding-3-small",
                )
                all_embeddings.extend([item.embedding for item in response.data])
            return all_embeddings
        except Exception as e:
            print(f"OpenAI embedding failed: {e}")

    raise RuntimeError(
        "No embedding provider available. "
        "Set VOYAGE_API_KEY or OPENAI_API_KEY in environment variables or Settings."
    )


async def get_query_embedding(query: str, user_id: str = "") -> list[float]:
    """Special method for query embedding (different input_type)."""
    result = await get_embeddings_batch([query], input_type="query", user_id=user_id)
    return result[0]
