"""Command line: ingest subtitles, build the index, and ask Holly questions."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from .answer import Answerer, format_answer
from .config.settings import Settings, load_settings
from .ingest import ingest_corpus
from .ollama import ChatModel, Embedder, OllamaClient, OllamaError
from .quotes.database import Quote, QuoteDatabase, Session
from .quotes.selector import QuoteSelector
from .retrieval import IndexNotBuiltError, Retriever, build_index
from .store import Store

PACKAGED_QUOTES = Path(__file__).parent / "quotes" / "quotes.json"
HISTORY_TURNS = 6  # chat messages (user + assistant) carried into the next question


class OllamaLike(Embedder, ChatModel, Protocol):
    """Anything that can embed, chat, ping and pull (OllamaClient, or a test double)."""

    def ping(self) -> bool: ...

    def pull(self, model: str) -> None: ...


ClientFactory = Callable[[Settings], OllamaLike]


class UserError(Exception):
    """A problem the user can fix; reported as one line, no traceback."""


def _default_client(settings: Settings) -> OllamaLike:
    return OllamaClient(settings.ollama.host, timeout=settings.ollama.timeout_seconds)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reddwarf", description="Ask Holly about Red Dwarf, answered from the show's dialogue."
    )
    parser.add_argument("--config", help="YAML file overriding the default settings")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="load subtitle files into the local database")
    ingest.add_argument("--subs-dir", help="folder of .srt files (default from settings)")
    sub.add_parser("index", help="embed dialogue chunks with the local embedding model")
    ask = sub.add_parser("ask", help="ask one question")
    ask.add_argument("question")
    ask.add_argument("--bookends", action="store_true", help="wrap the answer in two quotes")
    chat = sub.add_parser("chat", help="interactive conversation with Holly")
    chat.add_argument("--bookends", action="store_true", help="wrap answers in two quotes")
    sub.add_parser("stats", help="show what's in the database")
    sub.add_parser("check", help="check that Ollama is reachable")
    pull = sub.add_parser("pull", help="download models into Ollama")
    pull.add_argument("models", nargs="+")
    return parser


def _open_store(settings: Settings, require_chunks: bool = False) -> Store:
    store = Store(settings.paths.db_path)
    if require_chunks and store.count_chunks() == 0:
        store.close()
        raise UserError(
            f"No dialogue in {settings.paths.db_path} yet. Run `make ingest` (after `make data`)."
        )
    return store


def _cmd_ingest(settings: Settings, subs_dir: str | None) -> None:
    store = _open_store(settings)
    try:
        r = settings.retrieval
        report = ingest_corpus(
            Path(subs_dir or settings.paths.subs_dir),
            store,
            max_chars=r.chunk_max_chars,
            overlap=r.chunk_overlap,
            scene_gap_ms=r.scene_gap_ms,
        )
    finally:
        store.close()
    noun = "episode" if report.episodes == 1 else "episodes"
    print(f"✓ Ingested {report.episodes} {noun} as {report.chunks} dialogue chunks")
    for path in report.skipped:
        print(f"⚠ Skipped (not an episode file): {path}", file=sys.stderr)


def _cmd_index(settings: Settings, client: OllamaLike) -> None:
    store = _open_store(settings, require_chunks=True)
    model = settings.ollama.embed_model

    def progress(done: int, total: int) -> None:
        print(f"\r  embedding {done}/{total}", end="", file=sys.stderr, flush=True)

    try:
        count = build_index(store, client, model, progress=progress)
    finally:
        store.close()
    if count:
        print(file=sys.stderr)
    print(f"✓ Indexed {count} new chunks with {model}")


def _bookends(settings: Settings, session: Session) -> tuple[Quote, Quote]:
    path = settings.paths.quotes_path or PACKAGED_QUOTES
    return QuoteSelector(QuoteDatabase.from_json(path)).get_quote_pair(session)


def _answerer(settings: Settings, store: Store, client: OllamaLike) -> Answerer:
    retriever = Retriever(store, client, settings.ollama.embed_model)
    return Answerer(
        retriever,
        client,
        settings.ollama.chat_model,
        temperature=settings.ollama.temperature,
        k=settings.retrieval.k,
        think=settings.ollama.think,
    )


def _cmd_ask(settings: Settings, client: OllamaLike, question: str, bookends: bool) -> None:
    store = _open_store(settings, require_chunks=True)
    try:
        answer = _answerer(settings, store, client).ask(question)
    finally:
        store.close()
    quotes = _bookends(settings, Session()) if bookends else None
    print(format_answer(answer, quotes))


def _cmd_chat(settings: Settings, client: OllamaLike, bookends: bool) -> None:
    store = _open_store(settings, require_chunks=True)
    answerer = _answerer(settings, store, client)
    session = Session()
    history: list[dict[str, str]] = []
    print("Holly online. Ask away (type 'quit' to leave).")
    try:
        while True:
            try:
                question = input("\nYou> ").strip()
            except EOFError:
                print()
                break
            if question.lower() in {"quit", "exit", ":q"}:
                break
            if not question:
                continue
            try:
                answer = answerer.ask(question, history)
            except (OllamaError, IndexNotBuiltError) as exc:
                # One failed question shouldn't end the conversation.
                print(f"✗ {exc}", file=sys.stderr)
                continue
            quotes = _bookends(settings, session) if bookends else None
            print("\n" + format_answer(answer, quotes))
            history += [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer.text},
            ]
            history = history[-HISTORY_TURNS:]
    finally:
        store.close()


def _cmd_check(settings: Settings, client: OllamaLike) -> None:
    if not client.ping():
        raise UserError(
            f"Can't reach Ollama at {settings.ollama.host}. Start it with `ollama serve` "
            "(or `brew services start ollama`), or set OLLAMA_HOST."
        )
    print(f"✓ Ollama is running at {settings.ollama.host}")


def _cmd_pull(client: OllamaLike, models: Sequence[str]) -> None:
    for model in models:
        print(f"⬇ Pulling {model} (large models take a while)...", flush=True)
        client.pull(model)
        print(f"✓ {model}")


def _cmd_stats(settings: Settings) -> None:
    store = _open_store(settings)
    try:
        model = settings.ollama.embed_model
        ids, _ = store.embedding_matrix(model)
        print(f"Database: {settings.paths.db_path}")
        print(f"Episodes: {store.count_episodes()}")
        print(f"Chunks: {store.count_chunks()}")
        print(f"Indexed for {model}: {len(ids)}")
    finally:
        store.close()


def main(argv: Sequence[str] | None = None, client_factory: ClientFactory | None = None) -> int:
    """Run the CLI; returns the process exit code."""
    args = _parser().parse_args(argv)
    try:
        settings = load_settings(args.config)
        make_client = client_factory or _default_client
        if args.command == "ingest":
            _cmd_ingest(settings, args.subs_dir)
        elif args.command == "index":
            _cmd_index(settings, make_client(settings))
        elif args.command == "ask":
            _cmd_ask(settings, make_client(settings), args.question, args.bookends)
        elif args.command == "chat":
            _cmd_chat(settings, make_client(settings), args.bookends)
        elif args.command == "check":
            _cmd_check(settings, make_client(settings))
        elif args.command == "pull":
            _cmd_pull(make_client(settings), args.models)
        else:
            _cmd_stats(settings)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        print(
            f"✗ Invalid setting ({problems}). Check REDDWARF_* variables and --config.",
            file=sys.stderr,
        )
        return 1
    except (UserError, OllamaError, IndexNotBuiltError, FileNotFoundError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    return 0
