"""Abstract base class for AI Usage Tracker providers.

HOW TO ADD A NEW PROVIDER
==========================
1. Create a new file, e.g. `providers/gemini.py`
2. Subclass BaseProvider and implement all abstract methods
3. Register it in `providers/__init__.py` by adding it to PROVIDER_CLASSES

That's it. The config flow, coordinator, and sensors all adapt automatically.

Example skeleton::

    # providers/gemini.py
    from .base import BaseProvider, ProviderUsageData, ExtraSensorSpec
    import aiohttp

    class GeminiProvider(BaseProvider):
        PROVIDER_ID   = "gemini"
        PROVIDER_NAME = "Google Gemini"
        API_KEY_LABEL = "Gemini API Key"
        API_KEY_DESCRIPTION = "From aistudio.google.com/app/apikey"
        ICON = "mdi:google"

        @classmethod
        async def validate_key(cls, session, api_key):
            ...

        @classmethod
        async def fetch_usage(cls, session, api_key):
            ...

        @classmethod
        async def fetch_models(cls, session, api_key):
            ...
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import aiohttp


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass
class ProviderUsageData:
    """Standardized usage payload returned by every provider."""

    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0
    cost_usd: float = 0.0

    # Provider-specific extra metrics keyed by a short slug, e.g.
    # {"cache_read": 500, "cache_creation": 200}
    extra: dict[str, int | float] = field(default_factory=dict)


@dataclass
class ExtraSensorSpec:
    """Metadata for a provider-specific extra sensor (beyond the standard four)."""

    key: str                          # unique within provider, e.g. "cache_read_tokens"
    label: str                        # display name, e.g. "Cache Read Tokens Today"
    unit: str                         # unit of measurement, e.g. "tokens"
    icon: str                         # MDI icon, e.g. "mdi:cached"
    extra_data_key: str               # key in ProviderUsageData.extra


# ---------------------------------------------------------------------------
# Abstract base provider
# ---------------------------------------------------------------------------

class BaseProvider(ABC):
    """Abstract base class every provider must implement.

    Class attributes (override in subclass)
    ----------------------------------------
    PROVIDER_ID           : str  – unique slug, e.g. "anthropic"
    PROVIDER_NAME         : str  – display name, e.g. "Anthropic (Claude)"
    API_KEY_LABEL         : str  – label for key field in UI
    API_KEY_DESCRIPTION   : str  – help text shown below the field
    ICON                  : str  – MDI icon string
    USAGE_API_AVAILABLE   : bool – False when provider has no aggregate usage API;
                                   standard token/request sensors are then omitted
                                   and only extra_sensor_specs() sensors are shown.
    """

    PROVIDER_ID: str = ""
    PROVIDER_NAME: str = ""
    API_KEY_LABEL: str = "API Key"
    API_KEY_DESCRIPTION: str = ""
    ICON: str = "mdi:brain"

    # Set to False for providers that have no public aggregate usage/token API.
    # Standard sensors (input_tokens, output_tokens, requests, cost) will be
    # omitted; only extra_sensor_specs() sensors are created.
    USAGE_API_AVAILABLE: bool = True

    # ------------------------------------------------------------------
    # Abstract interface – every provider must implement these
    # ------------------------------------------------------------------

    @classmethod
    @abstractmethod
    async def validate_key(
        cls,
        session: aiohttp.ClientSession,
        api_key: str,
    ) -> tuple[bool, str | None]:
        """Validate an API key.

        Returns:
            (True, org_display_name)  when valid
            (False, "invalid_auth")   when key is wrong
            (False, "cannot_connect") on network error
        """

    @classmethod
    @abstractmethod
    async def fetch_usage(
        cls,
        session: aiohttp.ClientSession,
        api_key: str,
    ) -> tuple[ProviderUsageData, dict[str, ProviderUsageData]]:
        """Fetch today's usage.

        Returns:
            (total_usage, per_model_usage)

        per_model_usage maps model-id → ProviderUsageData.
        """

    # ------------------------------------------------------------------
    # Optional overrides
    # ------------------------------------------------------------------

    @classmethod
    async def fetch_models(
        cls,
        session: aiohttp.ClientSession,
        api_key: str,
    ) -> list[str]:
        """Return list of model IDs available for this API key.

        Return an empty list if the provider API doesn't expose this.
        The config flow will then skip the model-selection step.
        """
        return []

    @classmethod
    def extra_sensor_specs(cls) -> list[ExtraSensorSpec]:
        """Return provider-specific extra sensor definitions.

        Override to expose additional metrics like cache tokens.
        """
        return []
