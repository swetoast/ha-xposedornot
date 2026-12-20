"""XposedOrNot for Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.start import async_at_started

from .api import XONClient
from .const import CONF_LABEL, DOMAIN
from .coordinator import XONConfigEntry, XONCoordinator, baseline_store

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR, Platform.BUTTON)


@callback
def async_get_client(hass: HomeAssistant) -> XONClient:
    """Reuse a single client and its per-IP rate limiter across config entries."""
    client: XONClient | None = hass.data.get(DOMAIN)
    if client is None:
        client = XONClient(async_get_clientsession(hass))
        hass.data[DOMAIN] = client
    return client


async def async_setup_entry(hass: HomeAssistant, entry: XONConfigEntry) -> bool:
    """Set up one monitored account."""
    coordinator = XONCoordinator(hass, entry, async_get_client(hass))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        entry_type=dr.DeviceEntryType.SERVICE,
        name=entry.data.get(CONF_LABEL, "Monitored account"),
        manufacturer="XposedOrNot",
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def async_started(_: HomeAssistant) -> None:
        await coordinator.async_enable_alerts(device.id)

    @callback
    def async_keep_polling() -> None:
        """Keep monitoring even when entities are disabled."""

    entry.async_on_unload(coordinator.async_add_listener(async_keep_polling))
    entry.async_on_unload(async_at_started(hass, async_started))
    entry.async_on_unload(coordinator.async_stop_alerts)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: XONConfigEntry) -> bool:
    """Unload the account's entities and listeners."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_finish_unload()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: XONConfigEntry) -> None:
    """Remove saved history when the account is removed."""
    await baseline_store(hass, entry.entry_id).async_remove()
