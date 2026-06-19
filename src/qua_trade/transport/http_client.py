from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class HttpClientError(Exception):
    """Base error for candidate HTTP calls."""


class HttpTimeoutError(HttpClientError):
    """Raised when a candidate endpoint exceeds the configured timeout."""


class HttpStatusError(HttpClientError):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body}")
        self.status = status
        self.body = body


@dataclass(frozen=True)
class HttpClient:
    base_url: str
    timeout_sec: float = 5.0

    def get_json(self, path: str) -> dict[str, Any]:
        request = urllib.request.Request(self._url(path), method="GET")
        return self._open_json(request)

    def post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        request = urllib.request.Request(
            self._url(path),
            data=body,
            headers={"content-type": "application/json", "accept": "application/json"},
            method="POST",
        )
        return self._open_json(request)

    def _url(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"

    def _open_json(self, request: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                raw = response.read().decode("utf-8")
        except TimeoutError as exc:
            raise HttpTimeoutError(str(exc)) from exc
        except socket.timeout as exc:
            raise HttpTimeoutError(str(exc)) from exc
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise HttpStatusError(exc.code, body) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, socket.timeout):
                raise HttpTimeoutError(str(exc.reason)) from exc
            raise HttpClientError(str(exc)) from exc

        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise HttpClientError("expected JSON object response")
        return parsed

