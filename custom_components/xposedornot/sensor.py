"""Sensor platform for XposedOrNot."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_LABEL, DOMAIN
from .coordinator import XONConfigEntry, XONCoordinator


def _device_info(entry: XONConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        entry_type=DeviceEntryType.SERVICE,
        name=entry.data.get(CONF_LABEL, "Monitored account"),
        manufacturer="XposedOrNot",
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XONConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for a monitored account."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            XONBreachCountSensor(coordinator, entry),
            XONLatestBreachDateSensor(coordinator, entry),
        ]
    )


class XONBreachCountSensor(CoordinatorEntity[XONCoordinator], SensorEntity):
    """Number of known breaches associated with the monitored account."""

    _attr_has_entity_name = True
    _attr_translation_key = "known_breaches"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XONCoordinator, entry: XONConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_known_breaches"
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self) -> int:
        """Return the number of known breaches."""
        return len(self.coordinator.data) if self.coordinator.data is not None else 0


class XONLatestBreachDateSensor(CoordinatorEntity[XONCoordinator], SensorEntity):
    """Date of the most recent known breach with catalog metadata."""

    _attr_has_entity_name = True
    _attr_translation_key = "latest_breach_date"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: XONCoordinator, entry: XONConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_latest_breach_date"
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self) -> datetime | None:
        """Return the latest incident date as a UTC midnight timestamp."""
        if not self.coordinator.data:
            return None
        dates = [
            breach.incident_date
            for breach in self.coordinator.data
            if breach.incident_date is not None
        ]
        if not dates:
            return None
        latest = max(dates)
        return datetime(latest.year, latest.month, latest.day, tzinfo=UTC)
