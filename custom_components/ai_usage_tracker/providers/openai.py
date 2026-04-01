"""OpenAI (GPT) provider for AI Usage Tracker.

API documentation:
  Usage:  https://platform.openai.com/docs/api-reference/usage/completions
  Costs:  https://platform.openai.com/docs/api-reference/usage/costs
  Models: https://platform.openai.com/docs/api-reference/models

Required key type: API Key with usage-read permissions (sk-...)
Obtain at: https://platform.openai.com/api-keys
Note: The API key needs "Read" permission for "Organization > Usage".
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import aiohttp

from .base import BaseProvider, ExtraSensorSpec, ProviderUsageData

_LOGGER = logging.getLogger(__name__)

_USAGE_URL  = "https://api.openai.com/v1/organization/usage/completions"
_COST_URL   = "https://api.openai.com/v1/organization/costs"
_MODELS_URL = "https://api.openai.com/v1/models"

# Models that are NOT chat/completion models and should be excluded
# from the picker (embeddings, TTS, Whisper, image models, etc.)
_EXCLUDE_PREFIXES = (
    "text-embedding",
    "text-search",
    "text-similarity",
    "text-davinci-edit",
    "whisper",
    "tts",
    "dall-e",
    "babbage",
    "davinci",           # legacy base models
    "ada",
    "curie",
    "ft:gpt",            # fine-tuned prefixes
)


def _is_chat_model(model_id: str) -> bool:
    """Return True if model is likely a chat/completion model."""
    return not any(model_id.startswith(p) for p in _EXCLUDE_PREFIXES)


class OpenAIProvider(BaseProvider):
    """OpenAI API usage provider."""

    PROVIDER_ID         = "openai"
    PROVIDER_NAME       = "OpenAI (GPT)"
    API_KEY_LABEL       = "API Key"
    API_KEY_DESCRIPTION = (
        "API-Key (sk-...) von platform.openai.com/api-keys "
        "– Benötigt 'Read' Berechtigung für 'Organization > Usage'"
    )
    ICON = "mdi:robot"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _headers(cls, api_key: str) -> dict:
        return {"Authorization": f"Bearer {api_key}"}

    # ------------------------------------------------------------------
    # Abstract interface implementation
    # ------------------------------------------------------------------

    @classmethod
    async def validate_key(cls, session: aiohttp.ClientSession, api_key: str):
        """Validate OpenAI API key."""
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    return True, "OpenAI Organisation"
                if r.status in (401, 403):
                    return False, "invalid_auth"
                return False, "cannot_connect"
        except aiohttp.ClientError:
            return False, "cannot_connect"

    @classmethod
    async def fetch_models(cls, session: aiohttp.ClientSession, api_key: str) -> list[str]:
        """Fetch available GPT models and filter to chat models only."""
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    return sorted(
                        m["id"] for m in data.get("data", [])
                        if _is_chat_model(m["id"])
                    )
        except aiohttp.ClientError as err:
            _LOGGER.debug("OpenAI fetch_models error: %s", err)
        return []

    @classmethod
    async def fetch_usage(cls, session: aiohttp.ClientSession, api_key: str):
        """Fetch today's token usage and costs from OpenAI."""
        now         = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_time  = int(today_start.timestamp())
        end_time    = int(now.timestamp())
        headers     = cls._headers(api_key)

        # ── Usage ──────────────────────────────────────────────────────
        async with session.get(
            _USAGE_URL,
            headers=headers,
            params={
                "start_time": start_time,
                "end_time": end_time,
                "bucket_width": "1d",
                "group_by[]": "model",
            },
            timeout=aiohttp.ClientTimeout(total=15),
        ) as r:
            if r.status == 401:
                raise PermissionError(
                    "OpenAI: Ungültiger API-Key oder fehlende Usage-Berechtigung."
                )
            if r.status != 200:
                raise RuntimeError(f"OpenAI Usage API: HTTP {r.status}")
            usage_data = await r.json()

        total = ProviderUsageData()
        by_model: dict[str, ProviderUsageData] = {}

        # OpenAI response: {"data": [{"results": [...]}]}
        for bucket in usage_data.get("data", []):
            for entry in bucket.get("results", []):
                model = entry.get("model", "unknown")
                inp   = int(entry.get("input_tokens",       0) or 0)
                out   = int(entry.get("output_tokens",      0) or 0)
                reqs  = int(entry.get("num_model_requests", 0) or 0)

                total.input_tokens  += inp
                total.output_tokens += out
                total.requests      += reqs

                mdl = by_model.setdefault(model, ProviderUsageData())
                mdl.input_tokens  += inp
                mdl.output_tokens += out
                mdl.requests      += reqs

        # ── Costs (optional) ───────────────────────────────────────────
        try:
            async with session.get(
                _COST_URL,
                headers=headers,
                params={"start_time": start_time, "end_time": end_time, "bucket_width": "1d"},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as r:
                if r.status == 200:
                    cost_data = await r.json()
                    total_usd = 0.0
                    for bucket in cost_data.get("data", []):
                        for entry in bucket.get("results", []):
                            amount = entry.get("amount", {}) or {}
                            try:
                                total_usd += float(amount.get("value", 0) or 0)
                            except (ValueError, TypeError):
                                pass
                    total.cost_usd = round(total_usd, 6)
                else:
                    _LOGGER.debug(
                        "OpenAI Cost API nicht verfügbar (HTTP %s)", r.status
                    )
        except aiohttp.ClientError as err:
            _LOGGER.debug("OpenAI Cost API Fehler: %s", err)

        return total, by_model

    # ------------------------------------------------------------------
    # Extra sensors – OpenAI currently has none beyond the standard set
    # ------------------------------------------------------------------

    @classmethod
    def extra_sensor_specs(cls) -> list[ExtraSensorSpec]:
        return []
