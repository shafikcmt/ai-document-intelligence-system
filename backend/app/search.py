"""Task 5: keyword filtering + semantic search.
Embeddings: hashed character/word n-gram vectors (dependency-free, deterministic, offline).
In production swap `embed()` for a model and store in pgvector; cosine ranking stays the same."""
import hashlib
import json
import math
import re

DIM = 512


def embed(text: str) -> list[float]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    grams = toks + [a + "_" + b for a, b in zip(toks, toks[1:])]
    grams += [t[i:i + 3] for t in toks if len(t) > 3 for i in range(len(t) - 2)]
    v = [0.0] * DIM
    for g in grams:
        h = int(hashlib.md5(g.encode()).hexdigest(), 16)
        v[h % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


def doc_vector_json(text: str) -> str:
    return json.dumps([round(x, 4) for x in embed(text[:20000])])
