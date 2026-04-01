"""Generic DataUpdateCoordinator for AI Usage Tracker.

One coordinator instance per config entry (= per provider).
The coordinator is provider-agnostic – it delegates all API logic
to the corresponding provider class.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_API_KEY, CONF_PROVIDER, DEFAULT_UPDATE_INTERVAL, DOMAIN
from .providers import get_provider
from .providers.base import ProviderUsageData

_LOGGER = logging.getLogger(__name__)


class AIUsageCoordinator(DataUpdateCoordinator):
    """Single generic coordinator – works with every registered provider.

    Stored in hass.data[DOMAIN][entry.entry_id].
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        provider_id   = entry.data[CONF_PROVIDER]
        self.provider = get_provider(provider_id)
        self.api_key  = entry.data[CONF_API_KEY]

        # Which model IDs to expose as individual sensors.
        # Empty list → all models (aggregated, no per-model sensors).
        self.tracked_models: list[str] = entry.data.get("tracked_models", [])

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{provider_id}",
            update_interval=timedelta(seconds=DEFAULT_UPDATE_INTERVAL),
        )

    # ------------------------------------------------------------------
    # Data update
    # ------------------------------------------------------------------

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch fresh usage data from the provider API."""
        try:
            async with aiohttp.ClientSession() as session:
                total, by_model = await self.provider.fetch_usage(
                    session, self.api_key
                )
        except PermissionError as err:
            raise UpdateFailed(str(err)) from err
        except RuntimeError as err:
            raise UpdateFailed(str(err)) from err
        except aiohttp.ClientError as err:
            raise UpdateFailed(
                f"Netzwerkfehler beim Abrufen von {self.provider.PROVIDER_NAME}: {err}"
            ) from err

        _LOGGER.debug(
            "%s: %d input, %d output tokens, $%.4f today",
            self.provider.PROVIDER_NAME,
            total.input_tokens,
            total.output_tokens,
            total.cost_usd,
        )

        return {
            "total":    total,
            "by_model": by_model,
        }

    # ------------------------------------------------------------------
    # Convenience accessors used by sensor entities
    # ------------------------------------------------------------------

    @property
    def total(self) -> ProviderUsageData | None:
        """Return the aggregated usage data for today."""
        if self.data is None:
            return None
        return self.data["total"]

    @property
    def by_model(self) -> dict[str, ProviderUsageData]:
        """Return per-model usage data."""
        if self.data is None:
            return {}
        return self.data["by_model"]

    def model_data(self, model_id: str) -> ProviderUsageData | None:
        """Return usage data for a specific model, or None."""
        return self.by_model.get(model_id)
