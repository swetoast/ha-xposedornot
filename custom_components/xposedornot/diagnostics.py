"""Diagnostics support for XposedOrNot."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from .coordinator import XONConfigEntry

TO_REDACT = {CONF_EMAIL}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: XONConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "baseline": coordinator.baseline_info,
        "client": coordinator.client_diagnostics,
        "last_update_success": coordinator.last_update_success,
        "breach_count": len(coordinator.data) if coordinator.data is not None else 0,
    }
