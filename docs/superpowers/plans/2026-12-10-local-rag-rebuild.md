# Red Dwarf Local RAG Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A fully local Red Dwarf chatbot: ingest the show's subtitles into SQLite, search them, and answer as Holly via Ollama with episode citations — driven by a working Makefile.

**Architecture:** `.srt` files → cues → scene chunks → SQLite (FTS5 + embedding BLOBs). Query = hybrid keyword + vector search (reciprocal rank fusion) → prompt with numbered excerpts → Ollama chat → answer + sources. Ollama is reached over HTTP with the stdlib; everything else is pure Python + numpy.

**Tech Stack:** Python 3.12 (uv), sqlite3/FTS5, numpy, pydantic v2, PyYAML, Ollama (`nomic-embed-text`, `llama3.2:3b`), pytest, ruff, mypy, GNU make.

**Spec:** `docs/superpowers/specs/2026-12-10-local-rag-design.md`

## Global Constraints

- Subtitle source: `https://github.com/science-room/reddwarfsubs.git`, cloned to `data/reddwarfsubs` (git-ignored). Never commit `.srt` files.
- No network at query time except the local Ollama server. No torch, transformers, bitsandbytes, fastapi, uvicorn.
- Runtime deps limited to: `pydantic>=2.5`, `pyyaml>=6.0`, `numpy>=1.26`.
- Default models: embed `nomic-embed-text`, chat `llama3.2:3b`. Default Ollama host `http://localhost:11434`.
- Python `>=3.10`; Makefile pins the venv to 3.12.
- Every `make` target runs from the repo root with no activated venv.
- `make test` (coverage ≥ 80%) and `make lint` (ruff + mypy --strict on `src/`) must pass. Tests never need a running Ollama.
- README must credit `science-room/reddwarfsubs` and its upstream (`cappsyco/reddwarfsubs`, The Smega-Drive).

## Review Focus

1. Ollama not running, or a model not pulled → one-line fix-it message (`ollama serve` / `ollama pull <model>`), exit code 1, no traceback. → Task 5 test `test_connection_refused_message`, `test_missing_model_message`; Task 7 test `test_cli_reports_ollama_error`.
2. Questions containing FTS5 syntax (`Rimmer's`, `"smeg"`, `AND`, `*`, `-`, `(`) must not crash keyword search. → Task 4 test `test_keyword_search_tolerates_fts_syntax`.
3. Re-running `make ingest` / `make index` is idempotent; switching embed model indexes under the new model. → Task 4 `test_ingest_twice_replaces`, Task 6 `test_build_index_only_embeds_missing`.
4. SRT oddities: BOM, CRLF, malformed blocks, cues that are only stage directions. → Task 3 tests.
5. `OLLAMA_HOST` set the way Ollama itself accepts it (`127.0.0.1:11434`, `0.0.0.0`) without a scheme. → Task 2 `test_ollama_host_normalised`.

---

### Task 1: Toolchain, cleanup and Makefile core

**Files:**
- Modify: `pyproject.toml`, `makefile`, `common/mk/core.mk`, `common/mk/reddwarf.mk`, `common/mk/git.mk`, `common/mk/specify.mk`, `.gitignore`, `tests/conftest.py`
- Delete: `src/reddwarf/model/`, `src/reddwarf/monitoring/`, `requirements.txt`, `requirements-dev.txt`, `tests/fixtures/test_prompts.py`

- [ ] **Step 1:** `pyproject.toml`: deps per Global Constraints; dev = pytest, pytest-cov, mypy, ruff, black, isort, pre-commit, types-pyyaml; drop pytest-asyncio and `asyncio_mode`; move ruff `select` under `[tool.ruff.lint]`; add `[project.scripts] reddwarf = "reddwarf.cli:main"`; add `[tool.setuptools.package-data] reddwarf = ["py.typed", "config/*.yaml", "quotes/*.json"]`.
- [ ] **Step 2:** Delete the torch-era modules/files listed above; strip `test_config`, `mock_model`, `mock_tokenizer` from `tests/conftest.py`.
- [ ] **Step 3:** `core.mk`: `.DEFAULT_GOAL := help`; single `help` that greps `## ` across `$(MAKEFILE_LIST)`; load `.env` only if present and export its keys; include reddwarf/git/specify mk files once; delete broken `xargs` target and per-file `help-*`/`all` targets.
- [ ] **Step 4:** `reddwarf.mk` core targets: `install` (stamp file `$(VENV)/.installed` depending on `pyproject.toml`; recreates `.venv` if its Python isn't `$(PYTHON_VERSION)`; uses `uv` if present else `python$(PYTHON_VERSION) -m venv`), `test`, `lint`, `format`, `clean` (caches only), `distclean` (also `.venv`, `data/`), `pre-commit-install`, `pre-commit-run`. All tools invoked as `$(VENV)/bin/python -m …`. Remove `run`, `docker-*`, `test-integration/contract/performance`, `venv`, `setup` (setup returns in Task 7).
- [ ] **Step 5:** `specify-clean` / `specify-clean-all` refuse unless `CONFIRM=yes`.
- [ ] **Step 6:** Verify: `make` prints one sorted help list; `make test` builds `.venv` (3.12) and the existing quote tests pass; `make lint` passes on remaining code (fix the 2 ruff errors in `config/settings.py` only if Task 2 isn't done first — Task 2 rewrites it).
- [ ] **Step 7:** Commit `build: rebuild Makefile and toolchain around uv + Python 3.12`.

### Task 2: Settings for Ollama and local paths

**Files:** Modify `src/reddwarf/config/settings.py`, `src/reddwarf/config/defaults.yaml`; Test `tests/unit/test_settings.py`

**Interfaces — Produces:**
```python
class OllamaSettings(BaseModel): host: str = "http://localhost:11434"; chat_model: str = "llama3.2:3b"; embed_model: str = "nomic-embed-text"; temperature: float = 0.7 (0..2); timeout_seconds: float = 120 (>0)
class RetrievalSettings(BaseModel): k: int = 6 (1..20); chunk_max_chars: int = 800 (>=100); chunk_overlap: int = 2 (>=0); scene_gap_ms: int = 8000 (>=0)
class PathSettings(BaseModel): subs_dir: str = "data/reddwarfsubs"; db_path: str = "data/reddwarf.db"; quotes_path: str | None = None  # None = packaged quotes.json
class Settings(BaseModel): ollama; retrieval; paths   # validate_assignment=True
def load_settings(config_path: str | None = None) -> Settings
def normalise_host(host: str) -> str
```
Env overrides: `OLLAMA_HOST`, `REDDWARF_CHAT_MODEL`, `REDDWARF_EMBED_MODEL`, `REDDWARF_TEMPERATURE`, `REDDWARF_K`, `REDDWARF_SUBS_DIR`, `REDDWARF_DB_PATH`.

- [ ] **Step 1: Failing tests**
  - `test_defaults_load`: `load_settings().ollama.chat_model == "llama3.2:3b"` and `.retrieval.k == 6`
  - `test_env_overrides(monkeypatch)`: set `REDDWARF_CHAT_MODEL=qwen2.5:7b`, `REDDWARF_K=3` → reflected
  - `test_custom_config_merges(tmp_path)`: yaml `{ollama: {embed_model: x}}` keeps other defaults
  - `test_missing_config_raises`: `FileNotFoundError`
  - `test_invalid_k_rejected(monkeypatch)`: `REDDWARF_K=0` → `pydantic.ValidationError`
  - `test_ollama_host_normalised`: `normalise_host("127.0.0.1:11434") == "http://127.0.0.1:11434"`, `normalise_host("0.0.0.0") == "http://localhost:11434"`, `normalise_host("http://h:1/") == "http://h:1"`
- [ ] **Step 2:** Run `make test` → new tests FAIL.
- [ ] **Step 3:** Implement. `0.0.0.0` (any port, default 11434) maps to `localhost`; missing port → 11434; strip trailing `/`.
- [ ] **Step 4:** `make test` → PASS. `make lint` clean.
- [ ] **Step 5:** Commit `feat(config): settings for Ollama models and local data paths`.

### Task 3: SRT parsing and episode metadata

**Files:** Create `src/reddwarf/corpus/__init__.py`, `src/reddwarf/corpus/srt.py`, `src/reddwarf/corpus/episodes.py`; Test `tests/unit/test_srt.py`, `tests/unit/test_episodes.py`; fixture `tests/fixtures/subs/01 - Series I/01-01 The End.srt` (≈12 hand-written cues — invented dialogue, not copied from the source).

**Interfaces — Produces:**
```python
@dataclass(frozen=True) class Cue: start_ms: int; end_ms: int; text: str
def parse_srt(text: str) -> list[Cue]
def format_timestamp(ms: int) -> str          # 65_040 -> "00:01:05"
@dataclass(frozen=True) class Episode: series: int; series_label: str; number: int; title: str
    @property code -> str                      # "01-01"
def episode_from_path(path: Path) -> Episode | None
```

- [ ] **Step 1: Failing tests**
  - `test_parse_basic`: two blocks → 2 cues, `start_ms == 1_000`, text joined with a space across wrapped lines
  - `test_parse_strips_bom_and_crlf`
  - `test_parse_removes_stage_directions`: `(DRAMATIC "2001"-TYPE MUSIC)` alone → cue dropped; `Hello (SIGHS) there` → `"Hello there"`; `(whispering) hi` keeps lowercase parenthetical
  - `test_parse_song_markers`: `# To Ganymede and Titan #` → `"To Ganymede and Titan"`
  - `test_parse_dialogue_turns`: `- I'm only humming!\n- Well, don't.` → `"I'm only humming!\nWell, don't."`
  - `test_parse_skips_malformed_blocks`: block with no `-->` line ignored, others kept
  - `test_format_timestamp`: `format_timestamp(3_723_000) == "01:02:03"`
  - `test_episode_from_path`: `01 - Series I/01-01 The End.srt` → `Episode(1, "Series I", 1, "The End")`, `.code == "01-01"`; `09 - Back to Earth/09-02 Back To Earth - Part 2.srt` → series 9, label `"Back to Earth"`, title `"Back To Earth - Part 2"`; `random/notes.srt` → `None`
- [ ] **Step 2:** `make test` → FAIL.
- [ ] **Step 3:** Implement. Stage direction = parenthesised text containing no lowercase letters. Remove `#` characters. Lines starting `-` begin a new turn; continuation lines join the previous turn with a space; turns join with `\n`. Drop cues empty after cleaning.
- [ ] **Step 4:** `make test` → PASS; `make lint` clean.
- [ ] **Step 5:** Commit `feat(corpus): parse subtitle files and episode metadata`.

### Task 4: Chunking, SQLite store and ingest

**Files:** Create `src/reddwarf/corpus/chunker.py`, `src/reddwarf/store.py`, `src/reddwarf/ingest.py`; Test `tests/unit/test_chunker.py`, `tests/unit/test_store.py`, `tests/unit/test_ingest.py`

**Interfaces — Consumes:** `Cue`, `Episode`, `parse_srt`, `episode_from_path`, `format_timestamp` (Task 3). **Produces:**
```python
@dataclass(frozen=True) class Chunk: episode: Episode; start_ms: int; end_ms: int; text: str
def chunk_cues(cues: Sequence[Cue], episode: Episode, max_chars: int = 800, overlap: int = 2, scene_gap_ms: int = 8000) -> list[Chunk]

@dataclass(frozen=True) class StoredChunk: id: int; chunk: Chunk
    @property citation -> str   # "Series I · The End (01-01) @ 00:01:05"
class Store:
    def __init__(self, path: str | Path) -> None            # ":memory:" ok; creates parent dir + schema
    def reset(self) -> None
    def add_chunks(self, chunks: Sequence[Chunk]) -> int
    def count_chunks(self) -> int
    def count_episodes(self) -> int
    def chunks_missing_embeddings(self, model: str) -> list[StoredChunk]
    def set_embeddings(self, model: str, items: Sequence[tuple[int, Sequence[float]]]) -> None
    def embedding_matrix(self, model: str) -> tuple[list[int], "np.ndarray"]   # rows L2-normalised float32; (0, 0) shape when none
    def keyword_search(self, query: str, limit: int) -> list[int]
    def get_chunks(self, ids: Sequence[int]) -> list[StoredChunk]            # same order as ids
    def close(self) -> None

@dataclass(frozen=True) class IngestReport: episodes: int; chunks: int; skipped: list[Path]
def ingest_corpus(subs_dir: Path, store: Store, max_chars: int = 800, overlap: int = 2, scene_gap_ms: int = 8000) -> IngestReport
```
Schema: `chunks(id, series, series_label, episode_number, title, start_ms, end_ms, text)`, external-content FTS5 `chunks_fts(text)`, `embeddings(chunk_id, model, vector BLOB, PRIMARY KEY(chunk_id, model))`.

- [ ] **Step 1: Failing tests**
  - `test_chunk_respects_max_chars`: 20 cues of 100 chars, max 450 → every chunk ≤ 450 chars, all cue texts covered
  - `test_chunk_overlap_on_size_break`: second chunk starts with the last 2 cues of the first
  - `test_chunk_breaks_on_gap_without_overlap`: 10 s gap → new chunk, no overlap
  - `test_chunk_single_long_cue`: one 2000-char cue → one chunk
  - `test_store_roundtrip`: add 3 chunks → `count_chunks() == 3`; `get_chunks([3, 1])` returns ids in that order; `citation` format as above
  - `test_keyword_search_finds_phrase`: chunk with "gazpacho soup" ranks first for `"gazpacho"`
  - `test_keyword_search_tolerates_fts_syntax`: queries `Rimmer's`, `"smeg"`, `AND`, `*`, `-x`, `(` don't raise (empty list allowed)
  - `test_embeddings_per_model`: `set_embeddings("a", …)` → `chunks_missing_embeddings("b")` still lists all; matrix rows unit-norm
  - `test_ingest_fixture_corpus`: fixture dir → `episodes == 1`, `chunks > 0`, a non-episode `.srt` path lands in `skipped`
  - `test_ingest_twice_replaces`: second ingest leaves the same `count_chunks()`
  - `test_ingest_missing_dir`: `FileNotFoundError` whose message contains `make data`
- [ ] **Step 2:** `make test` → FAIL.
- [ ] **Step 3:** Implement. Keyword query sanitising: extract `\w+` tokens (keep apostrophes inside words by splitting them), wrap each in double quotes, join with ` OR `; empty → `[]`; order by `bm25`. Ingest reads files `utf-8-sig`, `errors="replace"`, walks `sorted(subs_dir.rglob("*.srt"))`, calls `store.reset()` first.
- [ ] **Step 4:** `make test` → PASS; `make lint` clean.
- [ ] **Step 5:** Commit `feat(store): chunk subtitles into a searchable SQLite store`.

### Task 5: Ollama client

**Files:** Create `src/reddwarf/ollama.py`; Test `tests/unit/test_ollama.py` (uses a `http.server` on `127.0.0.1:0` in a thread — no real Ollama)

**Interfaces — Produces:**
```python
class OllamaError(RuntimeError): ...
class Embedder(Protocol):  def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]: ...
class ChatModel(Protocol): def chat(self, model: str, messages: Sequence[Mapping[str, str]], *, temperature: float) -> str: ...
class OllamaClient:  # satisfies both
    def __init__(self, host: str = "http://localhost:11434", timeout: float = 120.0) -> None
    def ping(self) -> bool                                  # GET /api/version
    def embed(...)                                          # POST /api/embed {"model","input"} -> body["embeddings"]
    def chat(...)                                           # POST /api/chat {"model","messages","stream":false,"options":{"temperature"}} -> body["message"]["content"]
```
- [ ] **Step 1: Failing tests** — `test_embed_posts_and_parses`, `test_chat_posts_and_parses` (assert request JSON incl. `"stream": false`), `test_ping_false_when_down`, `test_connection_refused_message` (message contains `ollama serve` and the host), `test_missing_model_message` (server returns 404 `{"error":"model \"x\" not found, try pulling it first"}` → message contains `ollama pull x`).
- [ ] **Step 2:** `make test` → FAIL.
- [ ] **Step 3:** Implement with `urllib.request`; map `URLError` → connection message, `HTTPError` → include server `error` field.
- [ ] **Step 4:** `make test` → PASS; `make lint` clean.
- [ ] **Step 5:** Commit `feat(ollama): minimal stdlib client for embeddings and chat`.

### Task 6: Indexing and hybrid retrieval

**Files:** Create `src/reddwarf/retrieval.py`; Test `tests/unit/test_retrieval.py` (fake `Embedder` mapping texts to deterministic bag-of-words vectors)

**Interfaces — Consumes:** `Store`, `StoredChunk` (Task 4), `Embedder` (Task 5). **Produces:**
```python
class IndexNotBuiltError(RuntimeError): ...
def build_index(store: Store, embedder: Embedder, model: str, batch_size: int = 64, progress: Callable[[int, int], None] | None = None) -> int
class Retriever:
    def __init__(self, store: Store, embedder: Embedder, embed_model: str) -> None
    def search(self, query: str, k: int = 6) -> list[StoredChunk]
```
- [ ] **Step 1: Failing tests** — `test_build_index_embeds_all`, `test_build_index_only_embeds_missing` (second call returns 0; new model name embeds all again), `test_search_prefers_relevant_chunk`, `test_search_keyword_rescues_rare_word` (rare token the fake embedder ignores still found via FTS), `test_search_without_index_raises` (`IndexNotBuiltError`, message contains `make index`), `test_search_returns_at_most_k`.
- [ ] **Step 2:** `make test` → FAIL.
- [ ] **Step 3:** Implement. Candidates = top 30 by cosine (matrix @ normalised query) and top 30 keyword; score = Σ `1/(60 + rank)`; return top k.
- [ ] **Step 4:** `make test` → PASS; `make lint` clean.
- [ ] **Step 5:** Commit `feat(retrieval): hybrid keyword + vector search`.

### Task 7: Holly answers, CLI and Makefile run targets

**Files:** Create `src/reddwarf/answer.py`, `src/reddwarf/cli.py`, `src/reddwarf/__main__.py`; Modify `common/mk/reddwarf.mk`; Test `tests/unit/test_answer.py`, `tests/unit/test_cli.py` (fakes for embedder/chat injected through a `client_factory` parameter)

**Interfaces — Consumes:** `Retriever`, `build_index` (6), `OllamaClient`, `OllamaError`, `ChatModel` (5), `Store`, `ingest_corpus` (4), `load_settings` (2), `QuoteDatabase`, `QuoteSelector`, `Session` (existing). **Produces:**
```python
HOLLY_SYSTEM_PROMPT: str
@dataclass(frozen=True) class Answer: text: str; sources: list[StoredChunk]
def build_messages(question: str, sources: Sequence[StoredChunk], history: Sequence[Mapping[str, str]] = ()) -> list[dict[str, str]]
class Answerer:
    def __init__(self, retriever: Retriever, chat: ChatModel, model: str, temperature: float = 0.7, k: int = 6) -> None
    def ask(self, question: str, history: Sequence[Mapping[str, str]] = ()) -> Answer
def format_answer(answer: Answer, bookends: tuple[Quote, Quote] | None = None) -> str
def main(argv: Sequence[str] | None = None, client_factory: Callable[[Settings], OllamaClient] | None = None) -> int
```
CLI: `reddwarf [--config PATH] {ingest [--subs-dir], index, ask QUESTION [--bookends], chat [--bookends], stats}`.

- [ ] **Step 1: Failing tests**
  - `test_build_messages_numbers_excerpts`: system prompt first; user message contains `[1] Series I · The End (01-01) @ …` and the question; history inserted between
  - `test_system_prompt_rules`: prompt mentions Holly, answering only from excerpts, citing `[n]`, and that subtitles have no speaker names
  - `test_answerer_passes_sources`: fake chat receives retrieved text; `Answer.sources` == retrieved
  - `test_format_answer_sources_and_bookends`: output has `Sources:` lines; with bookends, opening quote first line, closing quote last
  - `test_cli_ingest_and_stats(tmp_path, capsys)`: fixture subs → exit 0, stats prints episode/chunk counts
  - `test_cli_index_then_ask(tmp_path, capsys)`: fake client → answer printed with sources
  - `test_cli_ask_before_index`: exit 1, stderr contains `make index`
  - `test_cli_reports_ollama_error`: fake raising `OllamaError("…ollama serve…")` → exit 1, message on stderr, no traceback
  - `test_cli_chat_loop(monkeypatch)`: inputs `["hi", "quit"]` → one answer, exit 0
- [ ] **Step 2:** `make test` → FAIL.
- [ ] **Step 3:** Implement `answer.py`, `cli.py`, `__main__.py`.
- [ ] **Step 4:** `reddwarf.mk` run targets: `ollama-check` (installed? serving at `$(OLLAMA_HOST)`? else print `brew install ollama` / `ollama serve`), `models` (`ollama pull` both), `data` (clone `--depth 1` or `git pull --ff-only`), `ingest`, `index`, `ask` (requires `Q`, passed via environment, not interpolated into the shell line), `chat`, `stats`, `setup` (= install → data → models → ingest → index, run sequentially via `$(MAKE)`).
- [ ] **Step 5:** `make test` → PASS (coverage ≥ 80%); `make lint` clean; `make ask` with no `Q` prints usage and exits non-zero.
- [ ] **Step 6:** Commit `feat(cli): Holly answers grounded in the subtitle database`.

### Task 8: Docs, attribution and loose ends

**Files:** Modify `README.md`, `.devcontainer/devcontainer.json`, `scripts/extract_quotes.py`, `IMPLEMENTATION_PROGRESS.md`, `specs/001-reddwarf-llm/spec.md`

- [ ] **Step 1:** README rewrite: what it is, requirements (macOS/Linux, Ollama, uv), `make setup` / `make ask Q=…` / `make chat`, configuration table (env vars from Task 2), how it works, **Data & attribution** section crediting `https://github.com/science-room/reddwarfsubs` plus upstream `cappsyco/reddwarfsubs` and The Smega-Drive, noting subtitles are fetched not bundled and Red Dwarf © Grant Naylor Productions. Remove `Makefile.reddwarf`, Docker, FastAPI references.
- [ ] **Step 2:** devcontainer: Python 3.12 image, `containerEnv.OLLAMA_HOST = http://host.docker.internal:11434`, `postCreateCommand: make install`.
- [ ] **Step 3:** `extract_quotes.py`: default `--subs-dir data/reddwarfsubs`; stop guessing the character from an addressed name (it credits the line to the person spoken to) — use `"Unknown"`.
- [ ] **Step 4:** Add a "Superseded by `docs/superpowers/specs/2026-12-10-local-rag-design.md`" banner to `IMPLEMENTATION_PROGRESS.md` and `specs/001-reddwarf-llm/spec.md`.
- [ ] **Step 5:** End-to-end check on a real machine: `make setup`, then `make ask Q="Why does Rimmer hate gazpacho soup?"` returns an in-character answer citing Me² (Series I), where the gazpacho story is told.
- [ ] **Step 6:** Commit `docs: README with setup, usage and reddwarfsubs attribution`.
