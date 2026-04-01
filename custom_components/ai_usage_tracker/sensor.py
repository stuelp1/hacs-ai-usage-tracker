"""Sensor platform for AI Usage Tracker.

Three categories of sensors are created per config entry:

1. Aggregate sensors  – totals across all models for today
   e.g. sensor.anthropic_claude_input_tokens_today

2. Extra sensors      – provider-specific extras (e.g. Anthropic cache tokens)
   e.g. sensor.anthropic_claude_cache_read_tokens_today

3. Per-model sensors  – only created when the user selected specific models
   in the config flow; one set per tracked model
   e.g. sensor.anthropic_claude_claude_opus_4_6_input_tokens_today
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TRACKED_MODELS, DOMAIN
from .coordinator import AIUsageCoordinator
from .providers.base import ExtraSensorSpec, ProviderUsageData


# ---------------------------------------------------------------------------
# Standard sensor descriptions (provider-agnostic)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _StdSensorDesc:
    key: str
    label_suffix: str       # appended to provider name in sensor label
    unit: str
    icon: str
    device_class: str | None = None
    precision: int | None = None


_STANDARD_SENSORS: tuple[_StdSensorDesc, ...] = (
    _StdSensorDesc("input_tokens",  "Input Tokens Today",  "tokens",   "mdi:upload-circle-outline"),
    _StdSensorDesc("output_tokens", "Output Tokens Today", "tokens",   "mdi:download-circle-outline"),
    _StdSensorDesc("requests",      "Requests Today",      "requests", "mdi:api"),
    _StdSensorDesc(
        "cost",
        "Cost Today",
        "USD",
        "mdi:currency-usd",
        device_class=SensorDeviceClass.MONETARY,
        precision=4,
    ),
)


def _slugify(text: str) -> str:
    """Turn model name into a safe HA entity ID part."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create sensor entities for a provider config entry."""
    coordinator: AIUsageCoordinator = hass.data[DOMAIN][entry.entry_id]
    provider   = coordinator.provider
    tracked    = entry.data.get(CONF_TRACKED_MODELS, [])
    entities: list[SensorEntity] = []

    # 1 ── Aggregate sensors (skipped if provider has no usage API) ──────
    if provider.USAGE_API_AVAILABLE:
        for desc in _STANDARD_SENSORS:
            entities.append(
                AggregateUsageSensor(coordinator=coordinator, std_desc=desc)
            )

    # 2 ── Extra / provider-specific sensors (always created) ──────────
    for spec in provider.extra_sensor_specs():
        entities.append(
            ExtraUsageSensor(coordinator=coordinator, spec=spec)
        )

    # 3 ── Per-model sensors (only if usage API available + models selected)
    if provider.USAGE_API_AVAILABLE:
        for model_id in tracked:
            for desc in _STANDARD_SENSORS:
                entities.append(
                    ModelUsageSensor(
                        coordinator=coordinator,
                        model_id=model_id,
                        std_desc=desc,
                    )
                )

    async_add_entities(entities)


# ---------------------------------------------------------------------------
# Shared base
# ---------------------------------------------------------------------------

class _AIUsageSensorBase(CoordinatorEntity, SensorEntity):
    """Shared base for all AI Usage Tracker sensor types."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AIUsageCoordinator,
        unique_suffix: str,
        name: str,
        unit: str,
        icon: str,
        device_class: str | None = None,
        precision: int | None = None,
    ) -> None:
        super().__init__(coordinator)
        provider = coordinator.provider

        self._attr_unique_id              = f"{DOMAIN}_{provider.PROVIDER_ID}_{unique_suffix}"
        self._attr_name                   = name
        self._attr_native_unit_of_measurement = unit
        self._attr_icon                   = icon
        self._attr_state_class            = SensorStateClass.MEASUREMENT
        self._attr_suggested_display_precision = precision

        if device_class:
            self._attr_device_class = device_class

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, provider.PROVIDER_ID)},
            name=f"AI Usage Tracker – {provider.PROVIDER_NAME}",
            manufacturer=provider.PROVIDER_NAME.split(" ")[0],
            model="API Usage Monitor",
        )

    def _fmt(self, value: float | int | None) -> float | int | None:
        """Return value cast to int for token/request counts."""
        if value is None:
            return None
        if self._attr_native_unit_of_measurement in ("tokens", "requests"):
            return int(value)
        return float(value)


# ---------------------------------------------------------------------------
# 1. Aggregate sensor
# ---------------------------------------------------------------------------

class AggregateUsageSensor(_AIUsageSensorBase):
    """Total across all models for one metric."""

    def __init__(
        self,
        coordinator: AIUsageCoordinator,
        std_desc: _StdSensorDesc,
    ) -> None:
        provider = coordinator.provider
        super().__init__(
            coordinator=coordinator,
            unique_suffix=f"total_{std_desc.key}",
            name=f"{provider.PROVIDER_NAME} {std_desc.label_suffix}",
            unit=std_desc.unit,
            icon=std_desc.icon,
            device_class=std_desc.device_class,
            precision=std_desc.precision,
        )
        self._std_desc = std_desc

    @property
    def native_value(self) -> float | int | None:
        total: ProviderUsageData | None = self.coordinator.total
        if total is None:
            return None
        val = getattr(total, self._std_desc.key, None)
        if val is None and self._std_desc.key == "cost":
            val = total.cost_usd
        return self._fmt(val)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Show per-model breakdown as attributes (always available)."""
        attrs: dict[str, Any] = {}
        for model_id, data in self.coordinator.by_model.items():
            safe_id = _slugify(model_id)
            key     = self._std_desc.key
            val     = getattr(data, key, None)
            if val is None and key == "cost":
                val = data.cost_usd
            if val is not None:
                attrs[f"model_{safe_id}"] = self._fmt(val)
        return attrs


# ---------------------------------------------------------------------------
# 2. Extra (provider-specific) sensor
# ---------------------------------------------------------------------------

class ExtraUsageSensor(_AIUsageSensorBase):
    """Sensor for a provider-specific metric (e.g. cache tokens)."""

    def __init__(
        self,
        coordinator: AIUsageCoordinator,
        spec: ExtraSensorSpec,
    ) -> None:
        provider = coordinator.provider
        super().__init__(
            coordinator=coordinator,
            unique_suffix=f"total_{spec.key}",
            name=f"{provider.PROVIDER_NAME} {spec.label}",
            unit=spec.unit,
            icon=spec.icon,
        )
        self._extra_key = spec.extra_data_key

    @property
    def native_value(self) -> int | None:
        total = self.coordinator.total
        if total is None:
            return None
        return int(total.extra.get(self._extra_key, 0))


# ---------------------------------------------------------------------------
# 3. Per-model sensor
# ---------------------------------------------------------------------------

class ModelUsageSensor(_AIUsageSensorBase):
    """One metric for a specific tracked model."""

    def __init__(
        self,
        coordinator: AIUsageCoordinator,
        model_id: str,
        std_desc: _StdSensorDesc,
    ) -> None:
        provider  = coordinator.provider
        model_slug = _slugify(model_id)
        super().__init__(
            coordinator=coordinator,
            unique_suffix=f"model_{model_slug}_{std_desc.key}",
            name=f"{provider.PROVIDER_NAME} [{model_id}] {std_desc.label_suffix}",
            unit=std_desc.unit,
            icon=std_desc.icon,
            device_class=std_desc.device_class,
            precision=std_desc.precision,
        )
        self._model_id  = model_id
        self._std_desc  = std_desc

    @property
    def native_value(self) -> float | int | None:
        data = self.coordinator.model_data(self._model_id)
        if data is None:
            return 0   # model had no traffic today
        key = self._std_desc.key
        val = getattr(data, key, None)
        if val is None and key == "cost":
            val = data.cost_usd
        return self._fmt(val)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"model": self._model_id}
