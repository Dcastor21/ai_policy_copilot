from functools import lru_cache

from openai import OpenAI

from app.core.config import settings


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    """Create the OpenRouter client on first use, so the app can start without a key."""
    key = settings.openrouter_api_key
    return OpenAI(
        api_key=key.get_secret_value() if key else None,
        base_url=settings.openrouter_base_url,
    )


def generate_answer(query: str, context_chunks: list[str]) -> dict:
    """Generate an answer grounded in the retrieved context."""

    # Join the chunks into a single context block
    context = "\n\n---\n\n".join(context_chunks)

    system_prompt = """You are a helpful policy assistant.
    Answer the user's question ONLY using the context provided below.
    Each excerpt starts with a label naming its document and page, like [Employee Handbook, Page 3].
    The context may come from several documents. If the question names a document or organization, use only that document's excerpts.
    Always cite the page number when referencing information (e.g., "According to [Page 3]...").
    If the answer is not found in the context, say: "I could not find relevant information in the uploaded documents."
    Do not make up information."""

    user_prompt = f"""Context from policy documents:
{context}

Question: {query}

Answer:"""

    response = get_client().chat.completions.create(
        model=settings.llm_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.2,  # Low temperature = more factual, less creative
        max_tokens=800,
        extra_body={
            # OpenRouter-specific: fall back to these models, in order, if the first fails.
            "models": [settings.llm_model, *settings.llm_fallback_models],
            # Reasoning models can spend the whole max_tokens budget "thinking" and
            # return no answer. Lookups from provided context don't need reasoning.
            "reasoning": {"enabled": settings.llm_reasoning},
        },
    )

    # Some free models return no content (e.g. only reasoning); don't 500 on that.
    answer = response.choices[0].message.content or "The model returned an empty answer. Please try again."

    return {
        "answer": answer,
        "source_chunks": context_chunks,  # Return chunks as citations
        # With fallbacks, the model that answered may not be llm_model.
        "model_used": getattr(response, "model", None) or settings.llm_model,
    }
