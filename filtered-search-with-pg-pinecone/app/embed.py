import functools

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

MODEL_ID = "intfloat/e5-base-v2"
DIMENSION = 768


def document_text(title: str, object_name: str, culture: str, medium: str, artist: str, tags: str) -> str:
    parts = [title, object_name, culture, medium, artist, tags.replace("|", ", ")]
    return "passage: " + " ".join(f"{part.strip()}." for part in parts if part.strip())


def query_text(query: str) -> str:
    return f"query: {query.strip()}"


def best_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


@functools.cache
def load_model() -> SentenceTransformer:
    return SentenceTransformer(MODEL_ID, device=best_device())


def embed_texts(texts: list[str], batch_size: int = 64, progress: bool = False) -> np.ndarray:
    vectors = load_model().encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=progress)
    return np.asarray(vectors, dtype=np.float32)


def embed_query(query: str) -> np.ndarray:
    return embed_texts([query_text(query)])[0]
