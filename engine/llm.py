"""LLM access: one OpenAI-compatible chat call that must come back as JSON.

Groq is the default provider because it is free-tier and fast. Anything
OpenAI-compatible works by changing the base URL and model. A stub client is
included so the whole game can be tested without a network call.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import requests

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"


class LLMError(RuntimeError):
    """The provider failed, or answered with something that is not JSON."""


@dataclass
class LLMReply:
    data: dict
    raw: str
    model: str


def _extract_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply, fenced or bare."""
    if not text:
        raise LLMError("empty reply from model")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    if start == -1:
        raise LLMError(f"no JSON object in model reply: {cleaned[:200]!r}")
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                chunk = cleaned[start : i + 1]
                try:
                    return json.loads(chunk)
                except json.JSONDecodeError as exc:
                    raise LLMError(f"model reply was not valid JSON: {exc}") from exc
    raise LLMError("unbalanced JSON in model reply")


def _pause(attempt: int, retry_after: str | None = None) -> None:
    """Short backoff between retries; honours the provider's own hint when given."""
    delay = 1.5 * (attempt + 1)
    if retry_after:
        try:
            delay = max(delay, min(float(retry_after), 8.0))
        except (TypeError, ValueError):
            pass
    time.sleep(delay)


class LLMClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = 60,
        temperature: float = 0.9,
        max_tokens: int = 900,
        reasoning_effort: str | None = "low",
        retries: int = 2,
    ) -> None:
        if not api_key:
            raise LLMError("no API key")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.retries = retries

    def chat_json(self, system: str, user: str) -> LLMReply:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        last_error = "provider call failed"
        for attempt in range(self.retries + 1):
            try:
                resp = requests.post(
                    f"{self.base_url}/chat/completions", json=payload, headers=headers, timeout=self.timeout
                )
            except requests.RequestException as exc:
                last_error = f"provider unreachable: {exc}"
                _pause(attempt)
                continue
            if resp.status_code == 429:
                last_error = "rate limited by the provider"
                _pause(attempt, resp.headers.get("retry-after"))
                continue
            if resp.status_code >= 400:
                last_error = f"provider error {resp.status_code}: {resp.text[:300]}"
                # A truncated or malformed JSON generation is worth one more try
                # with more room to think before the JSON itself.
                if "json_validate_failed" in resp.text or "failed_generation" in resp.text:
                    payload["max_tokens"] = min(int(payload["max_tokens"]) + 400, 2000)
                    _pause(attempt)
                    continue
                raise LLMError(last_error)
            try:
                body = resp.json()
                text = body["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError) as exc:
                last_error = f"unexpected provider response: {exc}"
                _pause(attempt)
                continue
            try:
                return LLMReply(data=_extract_json(text), raw=text, model=self.model)
            except LLMError as exc:
                last_error = str(exc)
                _pause(attempt)
                continue
        raise LLMError(last_error)


class StubLLM:
    """Replays scripted replies so tests and offline demos need no network."""

    def __init__(self, replies: list[dict] | None = None, default: dict | None = None) -> None:
        self.replies = list(replies or [])
        self.default = default or {"reply": "I've nothing to say to that.", "claims": [], "trust": "same"}
        self.calls: list[tuple[str, str]] = []

    def chat_json(self, system: str, user: str) -> LLMReply:
        self.calls.append((system, user))
        data = self.replies.pop(0) if self.replies else self.default
        return LLMReply(data=data, raw=json.dumps(data), model="stub")
