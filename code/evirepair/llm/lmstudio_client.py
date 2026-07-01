from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class LMStudioResponse:
    text: str
    model: str
    usage: dict[str, Any]
    raw: dict[str, Any]
    wall_time_sec: float


class LMStudioClient:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:1234/v1",
        timeout: int = 600,
        api_key: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.api_key = api_key

    def list_models(self) -> list[str]:
        payload = self._request("GET", "/models")
        return [row["id"] for row in payload.get("data", [])]

    def chat_completion(
        self,
        *,
        model: str,
        prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        system_prompt: str = "You are a careful repository repair model. Return only a unified diff.",
        extra_body: dict[str, Any] | None = None,
    ) -> LMStudioResponse:
        body = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if extra_body:
            body.update(extra_body)
        started = time.perf_counter()
        payload = self._request("POST", "/chat/completions", body)
        elapsed = time.perf_counter() - started
        choice = payload.get("choices", [{}])[0]
        message = choice.get("message", {})
        return LMStudioResponse(
            text=message.get("content", ""),
            model=payload.get("model", model),
            usage=payload.get("usage", {}),
            raw=payload,
            wall_time_sec=elapsed,
        )

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LM Studio HTTP {exc.code}: {detail}") from exc
