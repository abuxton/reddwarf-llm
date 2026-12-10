"""Minimal client for a local Ollama server (standard library only).

API reference: https://github.com/ollama/ollama/blob/main/docs/api.md
"""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class OllamaError(RuntimeError):
    """Ollama is unreachable, a model is missing, or the server returned an error."""


class Embedder(Protocol):
    def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]: ...


class ChatModel(Protocol):
    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        *,
        temperature: float,
        think: bool | None = None,
    ) -> str: ...


class OllamaClient:
    """Talks to Ollama's HTTP API for embeddings and chat."""

    def __init__(self, host: str = "http://localhost:11434", timeout: float = 120.0) -> None:
        self.host = host.rstrip("/")
        self.timeout = timeout

    def ping(self) -> bool:
        """True if the server answers."""
        try:
            self._request("GET", "/api/version")
        except OllamaError:
            return False
        return True

    def pull(self, model: str) -> None:
        """Download a model into Ollama (blocks until done; large models take minutes)."""
        body = self._request(
            "POST", "/api/pull", {"model": model, "stream": False}, model, no_timeout=True
        )
        if body.get("status") != "success":
            raise OllamaError(f"Pulling '{model}' didn't finish: {body!r}")

    def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]:
        body = self._request("POST", "/api/embed", {"model": model, "input": list(texts)}, model)
        try:
            return [[float(x) for x in vec] for vec in body["embeddings"]]
        except (KeyError, TypeError) as exc:
            raise OllamaError(f"Unexpected response from Ollama /api/embed: {body!r}") from exc

    def chat(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        *,
        temperature: float,
        think: bool | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [dict(m) for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }
        if think is not None:
            payload["think"] = think
        body = self._request("POST", "/api/chat", payload, model)
        try:
            return str(body["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise OllamaError(f"Unexpected response from Ollama /api/chat: {body!r}") from exc

    def _request(
        self,
        method: str,
        path: str,
        payload: Any = None,
        model: str | None = None,
        *,
        no_timeout: bool = False,
    ) -> Any:
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(
            self.host + path, data=data, method=method, headers={"Content-Type": "application/json"}
        )
        try:
            wait = None if no_timeout else self.timeout
            with urllib.request.urlopen(req, timeout=wait) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            raise OllamaError(self._http_error_message(exc, model)) from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if isinstance(exc, TimeoutError) or isinstance(
                getattr(exc, "reason", None), TimeoutError
            ):
                raise OllamaError(
                    f"Ollama at {self.host} didn't answer within {self.timeout:g} s. Large "
                    "models can be slow, especially the first time they load: raise the "
                    "limit with REDDWARF_TIMEOUT (seconds)."
                ) from exc
            raise OllamaError(
                f"Can't reach Ollama at {self.host} ({exc}). "
                "Start it with `ollama serve` (or `brew services start ollama`)."
            ) from exc
        except json.JSONDecodeError as exc:
            raise OllamaError(f"Unexpected response from Ollama {path}: not JSON") from exc

    @staticmethod
    def _http_error_message(exc: urllib.error.HTTPError, model: str | None) -> str:
        try:
            detail = str(json.loads(exc.read()).get("error", ""))
        except (json.JSONDecodeError, AttributeError, ValueError):
            detail = ""
        if exc.code == 404 and re.search(r"not found", detail) and model:
            return (
                f"Ollama doesn't have the model '{model}'. "
                f"Fetch it with `make models` (or `ollama pull {model}`)."
            )
        return f"Ollama returned HTTP {exc.code}: {detail or exc.reason}"
