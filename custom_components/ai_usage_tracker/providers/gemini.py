"""Google Gemini provider for AI Usage Tracker.

API documentation:  https://ai.google.dev/api/rest
API base URL:       https://generativelanguage.googleapis.com
Authentication:     x-goog-api-key: {api_key}   (or ?key= query param)
Obtain key at:      https://aistudio.google.com/app/apikey

Usage tracking note
-------------------
Google AI Studio (Gemini API) does NOT expose a public aggregate
token-usage or cost API for standard API keys (as of 2025).

  • Vertex AI users can access usage via Google Cloud Billing APIs,
    but those require OAuth / service-account credentials – out of
    scope for a simple API-key integration.
  • AI Studio keys have rate-limit info per request but no dashboard API.

Aggregate token/request sensors are therefore not available here.
Set USAGE_API_AVAILABLE = True and implement fetch_usage() once
Google exposes a suitable endpoint.

What IS available:
  • Model list – GET /v1beta/models (filtered to gemini-* and learnlm-*)
"""
from __future__ import annotations

import logging

import aiohttp

from .base import BaseProvider, ExtraSensorSpec, ProviderUsageData

_LOGGER = logging.getLogger(__name__)

_BASE_URL   = "https://generativelanguage.googleapis.com"
_MODELS_URL = f"{_BASE_URL}/v1beta/models"

# Only show these model families in the picker (skip embedding / AQA models)
_KEEP_PREFIXES = (
    "models/gemini-",
    "models/learnlm-",
)


def _is_generation_model(model_name: str) -> bool:
    """Return True for generative Gemini models."""
    return any(model_name.startswith(p) for p in _KEEP_PREFIXES)


class GeminiProvider(BaseProvider):
    """Google Gemini API provider (model listing only, no aggregate usage API)."""

    PROVIDER_ID         = "gemini"
    PROVIDER_NAME       = "Google Gemini"
    API_KEY_LABEL       = "Gemini API Key"
    API_KEY_DESCRIPTION = (
        "API-Key von aistudio.google.com/app/apikey"
    )
    ICON = "mdi:google"

    # No public aggregate usage endpoint for AI Studio keys
    USAGE_API_AVAILABLE = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _headers(cls, api_key: str) -> dict:
        return {"x-goog-api-key": api_key}

    # ------------------------------------------------------------------
    # Interface implementation
    # ------------------------------------------------------------------

    @classmethod
    async def validate_key(cls, session: aiohttp.ClientSession, api_key: str):
        """Validate Gemini API key via models list endpoint."""
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    return True, "Google AI Studio"
                if r.status in (400, 401, 403):
                    return False, "invalid_auth"
                return False, "cannot_connect"
        except aiohttp.ClientError:
            return False, "cannot_connect"

    @classmethod
    async def fetch_models(cls, session: aiohttp.ClientSession, api_key: str) -> list[str]:
        """Return available Gemini generative models.

        The API returns model names like 'models/gemini-1.5-pro-latest'.
        We strip the 'models/' prefix for readability.
        """
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                params={"pageSize": 100},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    return sorted(
                        m["name"].replace("models/", "")
                        for m in data.get("models", [])
                        if _is_generation_model(m.get("name", ""))
                    )
        except aiohttp.ClientError as err:
            _LOGGER.debug("Gemini fetch_models error: %s", err)
        return []

    @classmethod
    async def fetch_usage(cls, session: aiohttp.ClientSession, api_key: str):
        """No aggregate usage API available – returns empty data."""
        # When USAGE_API_AVAILABLE=False, the coordinator still calls fetch_usage
        # for a clean data refresh cycle, but sensor.py won't create token sensors.
        return ProviderUsageData(), {}

    # ------------------------------------------------------------------
    # Extra sensors – none yet; override when Gemini adds a usage API
    # ------------------------------------------------------------------

    @classmethod
    def extra_sensor_specs(cls) -> list[ExtraSensorSpec]:
        return []
