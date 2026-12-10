"""Test doubles for the Ollama-facing protocols."""

import re
from collections.abc import Mapping, Sequence

# Words the fake embedder "understands"; anything else contributes nothing to the vector.
VOCAB = ["curry", "soup", "gazpacho", "hologram", "computer", "engine", "smeg", "fish", "cat"]


class FakeEmbedder:
    """Deterministic bag-of-words embeddings over VOCAB (plus a constant bias dimension)."""

    def __init__(self) -> None:
        self.embed_calls: list[list[str]] = []

    def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]:
        self.embed_calls.append(list(texts))
        vectors = []
        for text in texts:
            words = re.findall(r"\w+", text.lower())
            vectors.append([float(words.count(w)) for w in VOCAB] + [0.01])
        return vectors


class FakeChat:
    """Records the messages it is sent and returns a canned reply."""

    def __init__(self, reply: str = "Holly here.") -> None:
        self.reply = reply
        self.chat_calls: list[tuple[str, list[dict[str, str]], float]] = []
        self.think_flags: list[bool | None] = []

    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        *,
        temperature: float,
        think: bool | None = None,
    ) -> str:
        self.think_flags.append(think)
        self.chat_calls.append((model, [dict(m) for m in messages], temperature))
        return self.reply
