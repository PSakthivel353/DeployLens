"""Google Gemini LLM provider adapter."""

import json
import httpx

from app.core.config import get_settings
from app.services.ai.base import LLMProvider, LLMProviderError, LLMResponse, SYSTEM_PROMPT


class GeminiProvider(LLMProvider):
    provider_name = "gemini"

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.gemini_api_key
        self.model_name = settings.llm_model or "gemini-2.0-flash"
        self.timeout = settings.llm_timeout_seconds

    def generate(self, context_payload: dict) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("GEMINI_API_KEY is not configured.")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent?key={self.api_key}"
        )
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    headers={"Content-Type": "application/json"},
                    json={
                        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                        "contents": [
                            {"role": "user", "parts": [{"text": json.dumps(context_payload)}]}
                        ],
                        "generationConfig": {
                            "temperature": 0.1,
                            "responseMimeType": "application/json",
                        },
                    },
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Gemini request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMProviderError(f"Gemini returned HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            content = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("Malformed Gemini response structure.") from exc

        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            raw_text=content,
            provider_name=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=int(usage.get("promptTokenCount") or 0),
            completion_tokens=int(usage.get("candidatesTokenCount") or 0),
        )
