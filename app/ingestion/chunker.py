from dataclasses import dataclass

from app.core.utils import sha256_hash

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    content: str
    content_hash: str
    start_char: int
    end_char: int


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[TextChunk]:
    if not text:
        return []

    chunks: list[TextChunk] = []
    start = 0
    chunk_index = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))
        content = text[start:end]
        chunks.append(
            TextChunk(
                chunk_index=chunk_index,
                content=content,
                content_hash=sha256_hash(content),
                start_char=start,
                end_char=end,
            )
        )
        if end == len(text):
            break
        start = end - chunk_overlap
        chunk_index += 1

    return chunks
