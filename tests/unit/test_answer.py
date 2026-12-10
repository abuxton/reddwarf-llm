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


def test_answerer_orders_sources_in_story_order() -> None:
    ep2 = Episode(series=2, series_label="Series II", number=1, title="Kryten")
    later = StoredChunk(3, Chunk(ep2, 1_000, 2_000, "later episode"))
    end_of_ep1 = StoredChunk(2, Chunk(EP, 90_000, 95_000, "end of episode one"))
    start_of_ep1 = StoredChunk(1, Chunk(EP, 5_000, 9_000, "start of episode one"))

    class FixedRetriever:
        def search(self, query: str, k: int = 6) -> list[StoredChunk]:
            return [later, end_of_ep1, start_of_ep1]

    chat = FakeChat()
    answer = Answerer(FixedRetriever(), chat, "m").ask("q")  # type: ignore[arg-type]

    assert [s.id for s in answer.sources] == [1, 2, 3]
    user = chat.chat_calls[0][1][-1]["content"]
    assert user.index("[1] Series I") < user.index("start of episode one")
    assert user.index("start of episode one") < user.index("[3] Series II")


def test_system_prompt_asks_to_combine_excerpts() -> None:
    prompt = HOLLY_SYSTEM_PROMPT.lower()
    assert "story order" in prompt
    assert "piece the story together" in prompt


def test_answerer_passes_think_flag() -> None:
    store = Store(":memory:")
    store.add_chunks([s.chunk for s in SOURCES])
    embedder, chat = FakeEmbedder(), FakeChat()
    build_index(store, embedder, "e")
    Answerer(Retriever(store, embedder, "e"), chat, "m", think=False).ask("soup")
    assert chat.think_flags == [False]


def _answer_with_reply(reply: str) -> str:
    store = Store(":memory:")
    store.add_chunks([s.chunk for s in SOURCES])
    embedder = FakeEmbedder()
    build_index(store, embedder, "e")
    return Answerer(Retriever(store, embedder, "e"), FakeChat(reply), "m").ask("soup").text


def test_answer_strips_leaked_reasoning() -> None:
    # qwen3 with think=false can still emit its reasoning, closed by a bare </think>.
    leaked = "Hmm, the user asks about soup.\nLet me check [1].\n</think>\nIt was served cold [1]."
    assert _answer_with_reply(leaked) == "It was served cold [1]."


def test_answer_strips_think_block() -> None:
    assert _answer_with_reply("<think>\nreasoning\n</think>\n\nCold soup [1].") == "Cold soup [1]."


def test_answer_without_reasoning_unchanged() -> None:
    assert _answer_with_reply("  Plain answer [2].  ") == "Plain answer [2]."
