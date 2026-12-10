"""Tests for prompt building, answering and output formatting."""

from reddwarf.answer import HOLLY_SYSTEM_PROMPT, Answer, Answerer, build_messages, format_answer
from reddwarf.corpus.chunker import Chunk
from reddwarf.corpus.episodes import Episode
from reddwarf.quotes.database import Quote
from reddwarf.retrieval import Retriever, build_index
from reddwarf.store import Store, StoredChunk
from tests.fakes import FakeChat, FakeEmbedder

EP = Episode(series=1, series_label="Series I", number=1, title="The End")
SOURCES = [
    StoredChunk(1, Chunk(EP, 65_040, 70_000, "The gazpacho soup was cold.")),
    StoredChunk(2, Chunk(EP, 90_000, 95_000, "Another curry, then.")),
]


def test_build_messages_numbers_excerpts() -> None:
    history = [
        {"role": "user", "content": "earlier question"},
        {"role": "assistant", "content": "earlier answer"},
    ]
    messages = build_messages("Why was it cold?", SOURCES, history)
    assert messages[0] == {"role": "system", "content": HOLLY_SYSTEM_PROMPT}
    assert messages[1:3] == history
    user = messages[3]
    assert user["role"] == "user"
    first = "[1] Series I · The End (01-01) @ 00:01:05\nThe gazpacho soup was cold."
    assert first in user["content"]
    assert "[2] Series I · The End (01-01) @ 00:01:30" in user["content"]
    assert user["content"].rstrip().endswith("Why was it cold?")


def test_system_prompt_rules() -> None:
    prompt = HOLLY_SYSTEM_PROMPT.lower()
    assert "holly" in prompt
    assert "only" in prompt and "excerpts" in prompt
    assert "[n]" in prompt
    assert "speaker" in prompt


def test_answerer_passes_sources() -> None:
    store = Store(":memory:")
    store.add_chunks([s.chunk for s in SOURCES])
    embedder, chat = FakeEmbedder(), FakeChat("It was meant to be cold [1].")
    build_index(store, embedder, "e")
    answerer = Answerer(Retriever(store, embedder, "e"), chat, "llama3.2:3b", temperature=0.2, k=2)

    answer = answerer.ask("Tell me about the gazpacho soup")

    assert answer.text == "It was meant to be cold [1]."
    assert answer.sources[0].chunk.text == "The gazpacho soup was cold."
    model, messages, temperature = chat.chat_calls[0]
    assert (model, temperature) == ("llama3.2:3b", 0.2)
    assert "The gazpacho soup was cold." in messages[-1]["content"]


def test_format_answer_sources() -> None:
    out = format_answer(Answer("It was cold [1].", SOURCES))
    assert out.startswith("It was cold [1].")
    assert "Sources:" in out
    assert "[1] Series I · The End (01-01) @ 00:01:05" in out
    assert "[2] Series I · The End (01-01) @ 00:01:30" in out


def test_format_answer_bookends() -> None:
    opening = Quote(1, "Everybody's dead, Dave.", "Holly", "The End", 1)
    closing = Quote(2, "Smoke me a kipper.", "Ace Rimmer", "Dimension Jump", 4)
    lines = format_answer(Answer("Hello.", SOURCES), bookends=(opening, closing)).splitlines()
    assert lines[0] == "“Everybody's dead, Dave.” — Holly"
    assert lines[-1] == "“Smoke me a kipper.” — Ace Rimmer"
