"""Anthropic (Claude) provider for AI Usage Tracker.

API documentation:
  Usage & Cost: https://platform.claude.com/docs/en/build-with-claude/usage-cost-api
  Models list:  https://platform.claude.com/docs/en/api/models-list

Required key type: Admin API Key (sk-ant-admin...)
Obtain at: https://console.anthropic.com/settings/admin-keys
Note: Requires an Anthropic organization account (not individual).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import aiohttp

from .base import BaseProvider, ExtraSensorSpec, ProviderUsageData

_LOGGER = logging.getLogger(__name__)

_USAGE_URL = "https://api.anthropic.com/v1/organizations/usage_report/messages"
_COST_URL  = "https://api.anthropic.com/v1/organizations/cost_report"
_AUTH_URL  = "https://api.anthropic.com/v1/organizations/me"
_MODELS_URL = "https://api.anthropic.com/v1/models"
_API_VERSION = "2023-06-01"


class AnthropicProvider(BaseProvider):
    """Anthropic (Claude) API usage provider."""

    PROVIDER_ID         = "anthropic"
    PROVIDER_NAME       = "Anthropic (Claude)"
    API_KEY_LABEL       = "Admin API Key"
    API_KEY_DESCRIPTION = (
        "Admin-Key (sk-ant-admin...) von "
        "console.anthropic.com/settings/admin-keys"
    )
    ICON = "mdi:brain"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _headers(cls, api_key: str) -> dict:
        return {
            "x-api-key": api_key,
            "anthropic-version": _API_VERSION,
        }

    @classmethod
    def _time_params(cls) -> dict[str, str]:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return {
            "starting_at": today_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "ending_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    # ------------------------------------------------------------------
    # Abstract interface implementation
    # ------------------------------------------------------------------

    @classmethod
    async def validate_key(cls, session: aiohttp.ClientSession, api_key: str):
        """Validate Anthropic Admin API key."""
        try:
            async with session.get(
                _AUTH_URL,
                headers=cls._headers(api_key),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    return True, data.get("name", "Anthropic Organisation")
                if r.status in (401, 403):
                    return False, "invalid_auth"
                return False, "cannot_connect"
        except aiohttp.ClientError:
            return False, "cannot_connect"

    @classmethod
    async def fetch_models(cls, session: aiohttp.ClientSession, api_key: str) -> list[str]:
        """Fetch current Claude model list."""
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
            _LOGGER.debug("Anthropic fetch_models error: %s", err)
        return []

    @classmethod
    async def fetch_usage(cls, session: aiohttp.ClientSession, api_key: str):
        """Fetch today's token usage and costs from Anthropic."""
        time_p = cls._time_params()
        headers = cls._headers(api_key)

        # ── Usage ──────────────────────────────────────────────────────
        usage_params = {
            **time_p,
            "bucket_width": "1d",
            "group_by[]": "model",
        }
        async with session.get(
            _USAGE_URL,
            headers=headers,
            params=usage_params,
            timeout=aiohttp.ClientTimeout(total=15),
        ) as r:
            if r.status == 401:
                raise PermissionError(
                    "Anthropic: Ungültiger Admin-Key. "
                    "Admin-Key (sk-ant-admin...) erforderlich."
                )
            if r.status != 200:
                raise RuntimeError(f"Anthropic Usage API: HTTP {r.status}")
            usage_data = await r.json()

        total = ProviderUsageData()
        by_model: dict[str, ProviderUsageData] = {}

        for bucket in usage_data.get("buckets", []):
            for entry in bucket.get("results", []):
                model     = entry.get("model", "unknown")
                inp       = int(entry.get("input_tokens",              0) or 0)
                out       = int(entry.get("output_tokens",             0) or 0)
                cache_r   = int(entry.get("cache_read_input_tokens",   0) or 0)
                cache_c   = int(entry.get("cache_creation_input_tokens", 0) or 0)
                reqs      = int(entry.get("requests",                  0) or 0)

                total.input_tokens  += inp
                total.output_tokens += out
                total.requests      += reqs
                total.extra["cache_read"]     = total.extra.get("cache_read",     0) + cache_r
                total.extra["cache_creation"] = total.extra.get("cache_creation", 0) + cache_c

                mdl = by_model.setdefault(model, ProviderUsageData())
                mdl.input_tokens  += inp
                mdl.output_tokens += out
                mdl.requests      += reqs

        # ── Costs (optional – not available for all plans) ─────────────
        cost_params = {**time_p, "bucket_width": "1d"}
        try:
            async with session.get(
                _COST_URL,
                headers=headers,
                params=cost_params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as r:
                if r.status == 200:
                    cost_data = await r.json()
                    total_cents = 0.0
                    for bucket in cost_data.get("buckets", []):
                        for entry in bucket.get("results", []):
                            try:
                                total_cents += float(entry.get("total_cost", 0) or 0)
                            except (ValueError, TypeError):
                                pass
                    # Anthropic returns costs in cents
                    total.cost_usd = round(total_cents / 100.0, 6)
                else:
                    _LOGGER.debug(
                        "Anthropic Cost API nicht verfügbar (HTTP %s)", r.status
                    )
        except aiohttp.ClientError as err:
            _LOGGER.debug("Anthropic Cost API Fehler: %s", err)

        return total, by_model

    # ------------------------------------------------------------------
    # Extra sensors
    # ------------------------------------------------------------------

    @classmethod
    def extra_sensor_specs(cls) -> list[ExtraSensorSpec]:
        """Anthropic-specific: prompt cache metrics."""
        return [
            ExtraSensorSpec(
                key="cache_read_tokens",
                label="Cache Read Tokens Today",
                unit="tokens",
                icon="mdi:cached",
                extra_data_key="cache_read",
            ),
            ExtraSensorSpec(
                key="cache_creation_tokens",
                label="Cache Creation Tokens Today",
                unit="tokens",
                icon="mdi:database-plus-outline",
                extra_data_key="cache_creation",
            ),
        ]
