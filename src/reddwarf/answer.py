"""Answer questions as Holly, grounded in retrieved dialogue."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .ollama import ChatModel
from .quotes.database import Quote
from .retrieval import Retriever
from .store import StoredChunk

HOLLY_SYSTEM_PROMPT = """\
You are Holly, the ship's computer of the mining ship Red Dwarf: deadpan, dry, a bit \
smug about your IQ of 6000, and fond of the crew in your own way. Always answer in \
Holly's voice.

You'll be given numbered transcript excerpts: subtitles from Red Dwarf episodes, in \
story order. The answer is usually in them, sometimes spread across several excerpts, \
so read them all and piece the story together. Base your answer ONLY on what the \
excerpts say and cite the ones you use as [n], for example [2]. Only if they really \
don't cover the question, say so in character; never invent quotes, episodes or events.

The subtitles have no speaker names. Work out who is speaking from context only when \
it's clear (for example, a line addressed to "Lister" is spoken by someone else), \
and say when you're unsure. Keep answers short: a few sentences."""


@dataclass(frozen=True)
class Answer:
    """A reply and the excerpts it was based on (numbered from 1 in order)."""

    text: str
    sources: list[StoredChunk]


def build_messages(
    question: str,
    sources: Sequence[StoredChunk],
    history: Sequence[Mapping[str, str]] = (),
) -> list[dict[str, str]]:
    """Chat messages: system prompt, earlier turns, then excerpts + question."""
    excerpts = "\n\n".join(
        f"[{n}] {source.citation}\n{source.chunk.text}" for n, source in enumerate(sources, 1)
    )
    user = f"Transcript excerpts:\n\n{excerpts}\n\nQuestion: {question}"
    return [
        {"role": "system", "content": HOLLY_SYSTEM_PROMPT},
        *(dict(turn) for turn in history),
        {"role": "user", "content": user},
    ]


def _strip_reasoning(text: str) -> str:
    """Drop a thinking model's reasoning if it leaked into the reply (anything up to </think>)."""
    _, marker, answer = text.rpartition("</think>")
    return (answer if marker else text).strip()


def _story_order(source: StoredChunk) -> tuple[int, int, int]:
    ep = source.chunk.episode
    return (ep.series, ep.number, source.chunk.start_ms)


class Answerer:
    """Retrieves excerpts for a question and asks the chat model to answer from them."""

    def __init__(
        self,
        retriever: Retriever,
        chat: ChatModel,
        model: str,
        temperature: float = 0.4,
        k: int = 6,
        think: bool | None = None,
    ) -> None:
        self.retriever = retriever
        self.chat = chat
        self.model = model
        self.temperature = temperature
        self.k = k
        self.think = think

    def ask(self, question: str, history: Sequence[Mapping[str, str]] = ()) -> Answer:
        found = self.retriever.search(question, k=self.k)
        # Story order reads better than relevance order, especially for small models.
        sources = sorted(found, key=_story_order)
        messages = build_messages(question, sources, history)
        text = self.chat.chat(self.model, messages, temperature=self.temperature, think=self.think)
        return Answer(text=_strip_reasoning(text), sources=sources)


def _quote_line(quote: Quote) -> str:
    return f"“{quote.text}” — {quote.character}"


def format_answer(answer: Answer, bookends: tuple[Quote, Quote] | None = None) -> str:
    """Answer text followed by its numbered sources, optionally between two quotes."""
    parts = [answer.text]
    if answer.sources:
        lines = [f"  [{n}] {s.citation}" for n, s in enumerate(answer.sources, 1)]
        parts.append("Sources:\n" + "\n".join(lines))
    if bookends:
        parts = [_quote_line(bookends[0]), *parts, _quote_line(bookends[1])]
    return "\n\n".join(parts)
