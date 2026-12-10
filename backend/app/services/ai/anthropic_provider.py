"""Anthropic Claude LLM provider adapter."""

import json
import httpx

from app.core.config import get_settings
from app.services.ai.base import LLMProvider, LLMProviderError, LLMResponse, SYSTEM_PROMPT


class AnthropicProvider(LLMProvider):
    provider_name = "anthropic"

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.anthropic_api_key
        self.model_name = settings.llm_model or "claude-3-5-haiku-latest"
        self.timeout = settings.llm_timeout_seconds

    def generate(self, context_payload: dict) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured.")
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model_name,
                        "max_tokens": 1400,
                        "temperature": 0.1,
                        "system": SYSTEM_PROMPT,
                        "messages": [
                            {"role": "user", "content": json.dumps(context_payload)}
                        ],
                    },
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Anthropic request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMProviderError(f"Anthropic returned HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            content = data["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Malformed Anthropic response structure.") from exc

        usage = data.get("usage") or {}
        return LLMResponse(
            raw_text=content,
            provider_name=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
        )
