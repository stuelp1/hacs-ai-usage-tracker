"""Multi-step config flow for AI Usage Tracker.

Step 1 (user)     – pick a provider from the dropdown
Step 2 (api_key)  – enter & validate the API key
Step 3 (models)   – select which models to track as individual sensors
                    (skipped if the provider cannot list models)

Each config entry represents exactly one provider, so multiple providers
can be added by running the config flow multiple times.
"""
from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_API_KEY, CONF_PROVIDER, CONF_TRACKED_MODELS, DOMAIN
from .providers import get_provider, provider_options

_LOGGER = logging.getLogger(__name__)


class AIUsageTrackerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the AI Usage Tracker config flow.

    Flow state is kept in _flow_data between steps.
    """

    VERSION = 1

    def __init__(self) -> None:
        self._flow_data: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Step 1 – choose provider
    # ------------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show provider selection."""
        if user_input is not None:
            self._flow_data[CONF_PROVIDER] = user_input[CONF_PROVIDER]
            return await self.async_step_api_key()

        options = [
            SelectOptionDict(value=pid, label=name)
            for pid, name in provider_options().items()
        ]

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PROVIDER): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    # ------------------------------------------------------------------
    # Step 2 – enter & validate API key
    # ------------------------------------------------------------------

    async def async_step_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt for the provider's API key."""
        provider_id = self._flow_data[CONF_PROVIDER]
        provider    = get_provider(provider_id)
        errors: dict[str, str] = {}

        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()

            # Validate key
            async with aiohttp.ClientSession() as session:
                valid, result = await provider.validate_key(session, api_key)

            if not valid:
                errors[CONF_API_KEY] = result or "invalid_auth"
            else:
                self._flow_data[CONF_API_KEY]       = api_key
                self._flow_data["_display_name"]    = result  # org name or None

                # Try to fetch models for step 3
                async with aiohttp.ClientSession() as session:
                    models = await provider.fetch_models(session, api_key)
                self._flow_data["_available_models"] = models

                if models:
                    return await self.async_step_models()
                # Provider cannot list models → create entry with empty list
                return self._create_entry()

        return self.async_show_form(
            step_id="api_key",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={
                "provider_name":        provider.PROVIDER_NAME,
                "api_key_label":        provider.API_KEY_LABEL,
                "api_key_description":  provider.API_KEY_DESCRIPTION,
            },
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Step 3 – select models to track individually
    # ------------------------------------------------------------------

    async def async_step_models(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose which models to expose as separate sensors."""
        available = self._flow_data.get("_available_models", [])

        if user_input is not None:
            # User may select none → track all models aggregated only
            self._flow_data[CONF_TRACKED_MODELS] = user_input.get(
                CONF_TRACKED_MODELS, []
            )
            return self._create_entry()

        options = [SelectOptionDict(value=m, label=m) for m in available]

        return self.async_show_form(
            step_id="models",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_TRACKED_MODELS, default=[]): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            description_placeholders={
                "provider_name": get_provider(
                    self._flow_data[CONF_PROVIDER]
                ).PROVIDER_NAME
            },
        )

    # ------------------------------------------------------------------
    # Helper
    # ------------------------------------------------------------------

    def _create_entry(self) -> ConfigFlowResult:
        """Build and return the config entry."""
        provider_id    = self._flow_data[CONF_PROVIDER]
        provider       = get_provider(provider_id)
        display_name   = self._flow_data.get("_display_name") or provider.PROVIDER_NAME
        tracked_models = self._flow_data.get(CONF_TRACKED_MODELS, [])

        # Prevent duplicate entries for the same provider
        await_unique = f"{DOMAIN}_{provider_id}"
        for existing in self._async_current_entries():
            if existing.data.get(CONF_PROVIDER) == provider_id:
                return self.async_abort(reason="already_configured")

        title = f"{provider.PROVIDER_NAME} – {display_name}"

        return self.async_create_entry(
            title=title,
            data={
                CONF_PROVIDER:        provider_id,
                CONF_API_KEY:         self._flow_data[CONF_API_KEY],
                CONF_TRACKED_MODELS:  tracked_models,
            },
        )
