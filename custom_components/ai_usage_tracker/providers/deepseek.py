"""DeepSeek provider for AI Usage Tracker.

API documentation:  https://api-docs.deepseek.com/
API base URL:       https://api.deepseek.com  (OpenAI-compatible: /v1/...)
Authentication:     Authorization: Bearer {api_key}
Obtain key at:      https://platform.deepseek.com/api_keys

Usage tracking note
-------------------
DeepSeek does NOT expose a public aggregate token-usage API (as of 2025).
Aggregate token/request sensors are therefore not available.

What IS available:
  • Account balance  – remaining credits in USD and CNY
  • Model list       – current available models

If DeepSeek adds a usage API in the future, set USAGE_API_AVAILABLE = True
and implement fetch_usage() to return real data.
"""
from __future__ import annotations

import logging

import aiohttp

from .base import BaseProvider, ExtraSensorSpec, ProviderUsageData

_LOGGER = logging.getLogger(__name__)

_MODELS_URL  = "https://api.deepseek.com/v1/models"
_BALANCE_URL = "https://api.deepseek.com/user/balance"


class DeepSeekProvider(BaseProvider):
    """DeepSeek API provider (balance sensor, no aggregate usage API)."""

    PROVIDER_ID         = "deepseek"
    PROVIDER_NAME       = "DeepSeek"
    API_KEY_LABEL       = "API Key"
    API_KEY_DESCRIPTION = (
        "API-Key von platform.deepseek.com/api_keys"
    )
    ICON = "mdi:robot-outline"

    # DeepSeek has no public aggregate usage endpoint → disable standard sensors
    USAGE_API_AVAILABLE = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _headers(cls, api_key: str) -> dict:
        return {"Authorization": f"Bearer {api_key}"}

    # ------------------------------------------------------------------
    # Interface implementation
    # ------------------------------------------------------------------

    @classmethod
    async def validate_key(cls, session: aiohttp.ClientSession, api_key: str):
        """Validate DeepSeek API key via models endpoint."""
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    return True, "DeepSeek"
                if r.status in (401, 403):
                    return False, "invalid_auth"
                return False, "cannot_connect"
        except aiohttp.ClientError:
            return False, "cannot_connect"

    @classmethod
    async def fetch_models(cls, session: aiohttp.ClientSession, api_key: str) -> list[str]:
        """Return available DeepSeek models."""
        try:
            async with session.get(
                _MODELS_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    return sorted(m["id"] for m in data.get("data", []))
        except aiohttp.ClientError as err:
            _LOGGER.debug("DeepSeek fetch_models error: %s", err)
        return []

    @classmethod
    async def fetch_usage(cls, session: aiohttp.ClientSession, api_key: str):
        """Fetch account balance.

        Returns dummy UsageData (zeros) plus balance in extra dict.
        The standard token sensors are skipped (USAGE_API_AVAILABLE=False);
        balance is exposed via extra_sensor_specs().
        """
        total = ProviderUsageData()
        by_model: dict = {}

        try:
            async with session.get(
                _BALANCE_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    # Response: {"is_available": true, "balance_infos": [...]}
                    for info in data.get("balance_infos", []):
                        currency = info.get("currency", "").upper()
                        if currency == "USD":
                            total.extra["balance_usd"] = float(
                                info.get("total_balance", 0) or 0
                            )
                        elif currency == "CNY":
                            total.extra["balance_cny"] = float(
                                info.get("total_balance", 0) or 0
                            )
                else:
                    _LOGGER.debug("DeepSeek balance API: HTTP %s", r.status)
        except aiohttp.ClientError as err:
            _LOGGER.debug("DeepSeek balance API error: %s", err)

        return total, by_model

    # ------------------------------------------------------------------
    # Extra sensors – balance only
    # ------------------------------------------------------------------

    @classmethod
    def extra_sensor_specs(cls) -> list[ExtraSensorSpec]:
        """Expose account balance as sensors."""
        return [
            ExtraSensorSpec(
                key="balance_usd",
                label="Account Balance (USD)",
                unit="USD",
                icon="mdi:currency-usd",
                extra_data_key="balance_usd",
            ),
            ExtraSensorSpec(
                key="balance_cny",
                label="Account Balance (CNY)",
                unit="CNY",
                icon="mdi:currency-cny",
                extra_data_key="balance_cny",
            ),
        ]
