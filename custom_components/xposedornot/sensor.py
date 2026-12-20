"""Sensor platform for XposedOrNot."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_LABEL, DOMAIN
from .coordinator import XONConfigEntry, XONCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XONConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the known breaches sensor for an account."""
    async_add_entities([XONBreachCountSensor(entry.runtime_data, entry)])


class XONBreachCountSensor(CoordinatorEntity[XONCoordinator], SensorEntity):
    """Number of known breaches associated with the monitored account."""

    _attr_has_entity_name = True
    _attr_translation_key = "known_breaches"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XONCoordinator, entry: XONConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_known_breaches"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=entry.data.get(CONF_LABEL, "Monitored account"),
            manufacturer="XposedOrNot",
        )

    @property
    def native_value(self) -> int:
        """Return the number of known breaches."""
        return len(self.coordinator.data) if self.coordinator.data is not None else 0
