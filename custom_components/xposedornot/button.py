"""Button platform for XposedOrNot."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    """Set up the manual refresh button for an account."""
    async_add_entities([XONRefreshButton(entry.runtime_data, entry)])


class XONRefreshButton(CoordinatorEntity[XONCoordinator], ButtonEntity):
    """Trigger an immediate check for the monitored account."""

    _attr_has_entity_name = True
    _attr_translation_key = "refresh"

    def __init__(self, coordinator: XONCoordinator, entry: XONConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_refresh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=entry.data.get(CONF_LABEL, "Monitored account"),
            manufacturer="XposedOrNot",
        )

    async def async_press(self) -> None:
        """Request a coordinator refresh."""
        await self.coordinator.async_request_refresh()
