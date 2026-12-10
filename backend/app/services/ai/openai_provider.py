"""OpenAI-compatible LLM provider adapter."""

import json
import httpx

from app.core.config import get_settings
from app.services.ai.base import LLMProvider, LLMProviderError, LLMResponse, SYSTEM_PROMPT


class OpenAIProvider(LLMProvider):
    provider_name = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.openai_api_key
        self.base_url = settings.openai_base_url.rstrip("/")
        self.model_name = settings.llm_model or "gpt-4o-mini"
        self.timeout = settings.llm_timeout_seconds

    def generate(self, context_payload: dict) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("OPENAI_API_KEY is not configured.")
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model_name,
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": json.dumps(context_payload)},
                        ],
                    },
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"OpenAI request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMProviderError(f"OpenAI returned HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Malformed OpenAI response structure.") from exc

        usage = data.get("usage") or {}
        return LLMResponse(
            raw_text=content,
            provider_name=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
        )
