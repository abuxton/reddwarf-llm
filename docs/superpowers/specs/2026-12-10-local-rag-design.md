# Red Dwarf LLM — Local RAG Rebuild (Design)

**Date:** 2026-12-10 · **Status:** Agreed (user opted out of further questions; calls below are Claude's, correctable)

## Intent

A Red Dwarf chatbot that runs entirely on the user's Mac. You ask it a question; it
searches a local database of the show's dialogue and answers in character (as Holly),
grounded in what it found and citing the episodes. The Makefile sets the whole thing
up and runs it.

The existing code never answered anything: it only picked random quotes to bookend a
model that was never built (Phase 3 of `specs/001-reddwarf-llm` was 0/37). This design
supersedes that spec's "bookend" approach as the core; bookends survive as an option.

## Goals

- All local at query time: no network calls except to a local Ollama server.
- Ingest every episode of `science-room/reddwarfsubs` (74 `.srt` files, Series I–XII
  plus Back to Earth, ~2.6 MB) into a local SQLite database.
- Answers grounded in retrieved dialogue, with citations: episode + timestamp.
- One-command setup: `make setup`, then `make ask Q="..."` or `make chat`.
- Makefile that works without manually activating a venv; `make test` and `make lint` pass.
- README credits `science-room/reddwarfsubs` and its upstream (cappsyco/reddwarfsubs,
  The Smega-Drive).

## Non-goals

- Fine-tuning or training a model.
- HTTP API / FastAPI server, Docker image (dropped from the Makefile; can return later).
- Speaker attribution: the subtitles carry **no speaker labels**, so chunks are cited by
  episode and time, not by character.

## Anti-goals

- Committing the subtitle files into this repo (the source repo has no licence file;
  fetch them into git-ignored `data/` instead).
- Answers that invent quotes or episodes not in the retrieved excerpts.
- Requiring CUDA, bitsandbytes, torch, or multi-GB Hugging Face downloads.

## Approaches considered

1. **Ollama + SQLite hybrid search (chosen).** Ollama is already installed, uses the Mac
   GPU via Metal, and serves both embeddings and chat. SQLite FTS5 gives exact-phrase
   keyword search (good for catchphrases); numpy cosine over stored embeddings gives
   semantic search; results merged by reciprocal rank fusion. Tiny dependency set.
2. **Keep transformers/torch (existing design).** Heavy installs, slow on Mac, bitsandbytes
   quantization doesn't work on Apple Silicon; would still need a vector store.
3. **llama.cpp directly.** Not installed; more plumbing than Ollama for no gain here.

## Decided how

- Python 3.12 via `uv`; package `reddwarf` under `src/`; CLI `python -m reddwarf`
  (`ingest`, `index`, `ask`, `chat`, `stats`).
- Defaults: embed model `nomic-embed-text`, chat model `qwen2.5:7b`; both overridable.
  (Originally `llama3.2:3b`; changed after end-to-end testing showed the 3B model
  misreading correct excerpts. `llama3.2:3b` remains the documented light option.)
- Ollama spoken to over its HTTP API using the standard library (no client package).
- Chunking: subtitle cues grouped into scene-ish windows (≤800 chars, break on ≥8 s gap,
  2-cue overlap on size breaks).
- Remove torch-era modules (`model/`, `monitoring/`) and deps (torch, transformers,
  bitsandbytes, fastapi, uvicorn).

## Left to the builder

Prompt wording, exact citation formatting, CLI cosmetics.
