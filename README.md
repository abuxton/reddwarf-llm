# Red Dwarf LLM 🚀

> *"Everybody's dead, Dave."* — Holly

Ask Holly, the ship's computer, about *Red Dwarf* and get answers drawn from the
show's own dialogue. Everything runs on your machine: the subtitles live in a local
SQLite database, and a local model (via [Ollama](https://ollama.com)) does the
searching and the talking. No cloud APIs, no GPU required.

```console
$ make ask Q="Why does Rimmer hate gazpacho soup?"
A question that requires some careful analysis. According to the transcripts, Rimmer's
aversion to gazpacho soup stems from his embarrassing experience at the Captain's Table,
where he was served gazpacho soup for the first time and didn't know it was meant to be
served cold. [...] This experience led to him never eating at the Captain's Table again,
effectively ending his career. [3], [4]

Sources:
  [1] Series I · Me2 (01-06) @ 00:09:35
  [2] Series I · Me2 (01-06) @ 00:14:00
  [3] Series I · Me2 (01-06) @ 00:24:50
  [4] Series I · Me2 (01-06) @ 00:26:10
  ...
```

The default chat model is `qwen2.5:7b` (about 4.7 GB, comfortable on a 16 GB+ Mac). On a
smaller machine, use the lighter `llama3.2:3b` (about 2 GB). It's quicker, but muddles more
details: `make models ask CHAT_MODEL=llama3.2:3b Q="..."`.

Tested on a 32 GB Apple Silicon Mac with the same four questions:

| Model | Size | Typical answer time | Notes |
|---|---|---|---|
| `llama3.2:3b` | 2 GB | ~5 s | Fast; often misreads the excerpts |
| `qwen2.5:7b` (default) | 4.7 GB | 4–7 s | Good balance; still muddles some details |
| `qwen3:30b-a3b` | 18 GB | 15–80 s | Most precise on detail, but slow, and can be misled by alternate-universe episodes |

## How it works

1. **`make data`** fetches every episode's subtitles from
   [science-room/reddwarfsubs](https://github.com/science-room/reddwarfsubs) into
   `data/reddwarfsubs` (git-ignored, never committed here).
2. **`make ingest`** parses the `.srt` files and groups the lines into scene-sized
   chunks in `data/reddwarf.db`, with a full-text keyword index.
3. **`make index`** has a local embedding model (`nomic-embed-text`) turn each chunk
   into a vector, so questions can match by meaning as well as by exact words.
4. **`make ask` / `make chat`** find the most relevant chunks (keyword and meaning
   search, merged), hand them to a local chat model (`qwen2.5:7b`) with Holly's
   persona, and print the answer with numbered sources: episode and timestamp.

The subtitles don't say who is speaking, so sources are cited by episode and time.
Holly is told to say when she isn't sure who said what.

## Requirements

- macOS or Linux, about 6 GB free disk for models + data (8 GB+ RAM; 16 GB+ recommended)
- [Ollama](https://ollama.com/download): `brew install ollama`
- [uv](https://docs.astral.sh/uv/) (`brew install uv`) **or** Python 3.12 on your PATH
- `git` and `make`

## Quick start

```bash
ollama serve            # in another terminal (or: brew services start ollama)
make setup              # venv + subtitles + models + ingest + index (first run: a few minutes)
make ask Q="What happened to the rest of the crew?"
make chat               # interactive; type 'quit' to leave
```

Add `BOOKENDS=1` to wrap answers in a classic Red Dwarf quote at each end:
`make ask Q="..." BOOKENDS=1`.

Run `make` on its own to list every target. The main ones:

| Target | What it does |
|---|---|
| `make setup` | Everything below, in order |
| `make install` | Create `.venv` (Python 3.12) and install the package |
| `make data` | Clone or update the subtitles in `data/reddwarfsubs` |
| `make models` | `ollama pull` the chat and embedding models |
| `make ingest` | Load the subtitles into `data/reddwarf.db` |
| `make index` | Embed the dialogue (only what's new for the current model) |
| `make ask Q="..."` | Ask one question |
| `make chat` | Talk to Holly |
| `make stats` | Episodes, chunks and indexed count |
| `make test` / `make lint` / `make format` | Tests with coverage, ruff + mypy, black + isort |
| `make clean` / `make distclean` | Remove caches / also remove `.venv` and `data/` |

You don't need to activate the virtualenv; every target uses `.venv` directly. The
CLI is also available as `.venv/bin/python -m reddwarf {ingest,index,ask,chat,stats}`.

## Configuration

Set these in your shell, on the `make` command line, or in a `.env` file at the repo root.
Start from the commented template, which lists every setting with its default:

```bash
cp .env.example .env    # then uncomment what you want to change
```


| Variable | Default | Purpose |
|---|---|---|
| `REDDWARF_CHAT_MODEL` (or `CHAT_MODEL`) | `qwen2.5:7b` | Ollama model that writes the answers. `llama3.2:3b` is lighter and faster for 8 GB machines. |
| `REDDWARF_EMBED_MODEL` (or `EMBED_MODEL`) | `nomic-embed-text` | Ollama embedding model. Changing it needs `make index` again. |
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama is listening |
| `REDDWARF_K` | `6` | Excerpts given to the model per question |
| `REDDWARF_THINK` | *(model default)* | `false` asks thinking models (e.g. `qwen3`) to skip their reasoning step. Not every model honours it; any reasoning that leaks into the reply is stripped. |
| `REDDWARF_TIMEOUT` | `120` | Seconds to wait for an answer. Raise it for big models, which are slow the first time they load. |
| `REDDWARF_TEMPERATURE` | `0.4` | Model creativity, 0–2 (lower sticks closer to the dialogue) |
| `REDDWARF_SUBS_DIR` | `data/reddwarfsubs` | Subtitle folder |
| `REDDWARF_DB_PATH` | `data/reddwarf.db` | SQLite database |

Chunk sizes and the rest live in [`src/reddwarf/config/defaults.yaml`](src/reddwarf/config/defaults.yaml);
pass your own YAML with `python -m reddwarf --config my.yaml ...`.

## Project layout

```
src/reddwarf/
├── corpus/        # .srt parsing, episode metadata, chunking
├── store.py       # SQLite: chunks, FTS5 keyword index, embeddings
├── ingest.py      # subtitle folder -> store
├── ollama.py      # tiny Ollama HTTP client (standard library only)
├── retrieval.py   # indexing + hybrid keyword/vector search
├── answer.py      # Holly's prompt, answers, source formatting
├── cli.py         # python -m reddwarf ...
├── quotes/        # a few verified classic quotes for BOOKENDS=1
└── config/        # settings + defaults.yaml
common/mk/         # the Makefile, split by topic (included from ./makefile)
```

Design and plan: [`docs/superpowers/specs/2026-12-10-local-rag-design.md`](docs/superpowers/specs/2026-12-10-local-rag-design.md),
[`docs/superpowers/plans/2026-12-10-local-rag-rebuild.md`](docs/superpowers/plans/2026-12-10-local-rag-rebuild.md).

## Troubleshooting

- **"Can't reach Ollama"**: start it with `ollama serve` (or `brew services start ollama`).
  `make ollama-check` tests the connection.
- **"didn't answer within 120 s"**: the model is running but slow; raise `REDDWARF_TIMEOUT`.
- **"Ollama doesn't have the model"**: `make models` (or `ollama pull <model>`).
- **"No dialogue in data/reddwarf.db yet"**: `make data ingest`.
- **"No search index"**: `make index` (needed again after changing the embedding model).
- **Devcontainer**: Ollama runs on the host; the container points at it through
  `OLLAMA_HOST=http://host.docker.internal:11434`.

## Data and attribution

The dialogue comes from **[science-room/reddwarfsubs](https://github.com/science-room/reddwarfsubs)**,
a collection of complete, word-for-word subtitles for every episode. Its README credits
the original collection, [cappsyco/reddwarfsubs](https://github.com/cappsyco/reddwarfsubs),
created to power [The Smega-Drive](https://smegadrive.ganymede.tv). Thanks to everyone
who transcribed and corrected them. Corrections to the subtitles belong upstream.

The subtitles are downloaded by `make data` for local use and are not included in this
repository. *Red Dwarf* is © Grant Naylor Productions; this is an unofficial fan
project for fun and learning.

## License

DBAD (Don't Be A Dick) — see [LICENSE](LICENSE).
