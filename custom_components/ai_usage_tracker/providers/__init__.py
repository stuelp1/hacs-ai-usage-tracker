"""Provider registry for AI Usage Tracker.

To add a new provider, import it here and append to PROVIDER_CLASSES.
"""
from __future__ import annotations

from .anthropic import AnthropicProvider
from .deepseek import DeepSeekProvider
from .gemini import GeminiProvider
from .openai import OpenAIProvider

# ── Provider registry ──────────────────────────────────────────────────────
# Add new providers here. Order determines display order in the config flow.
PROVIDER_CLASSES = [
    AnthropicProvider,
    OpenAIProvider,
    DeepSeekProvider,
    GeminiProvider,
    # MistralProvider,   ← example: create providers/mistral.py and add here
    # CohereProvider,
]

# Convenience dict: provider_id → class
PROVIDERS: dict = {p.PROVIDER_ID: p for p in PROVIDER_CLASSES}


def get_provider(provider_id: str):
    """Return a provider class by its ID. Raises KeyError if not found."""
    return PROVIDERS[provider_id]


def provider_options() -> dict[str, str]:
    """Return {provider_id: display_name} for use in selectors."""
    return {p.PROVIDER_ID: p.PROVIDER_NAME for p in PROVIDER_CLASSES}
