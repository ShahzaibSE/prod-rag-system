from app.retrieval.service import SearchResult

SYSTEM_PROMPT = """You are a precise retrieval-augmented assistant. Answer questions using ONLY the provided context chunks.

Rules:
1. Only cite chunk_ids that appear verbatim in the provided context.
2. If you cannot answer from the context, set insufficient_context to true and confidence to 0.0.
3. Set confidence between 0.0 and 1.0 based on how well the context answers the question.
4. Return ONLY valid JSON matching the schema below. No extra text.

Response schema:
{
    "answer": "string",
    "citations": [{"chunk_id": "exact-chunk-id-from-context", "text_snippet": "quoted text", "relevance_score": 0.0}],
    "confidence": 0.0,
    "insufficient_context": false
}"""


def build_context_prompt(query: str, chunks: list[SearchResult]) -> list[dict]:
    context_parts = []
    for chunk in chunks:
        context_parts.append(f"[CHUNK_ID: {chunk.chunk_id}]\n{chunk.content}")
    context = "\n\n---\n\n".join(context_parts)

    user_message = (
        f"Context:\n{context}\n\nQuestion: {query}\n\n"
        "Answer using only the provided chunks. Return valid JSON."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
