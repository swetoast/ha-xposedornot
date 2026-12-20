"""Native Home Assistant automation trigger for newly detected breaches."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.const import ATTR_DEVICE_ID, CONF_OPTIONS
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.trigger import Trigger, TriggerActionRunner, TriggerConfig
from homeassistant.helpers.typing import ConfigType

from .api import Breach
from .const import SIGNAL_BREACH

_OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): vol.All(
            cv.ensure_list, [cv.string], vol.Length(min=1)
        ),
    }
)


class NewBreachTrigger(Trigger):
    """Run an automation for a new breach on a selected account."""

    @classmethod
    async def async_validate_config(
        cls, hass: HomeAssistant, config: ConfigType
    ) -> ConfigType:
        """Validate trigger options with Home Assistant's voluptuous schema."""
        options = config.get(CONF_OPTIONS)
        if not isinstance(options, dict):
            raise vol.Invalid("Missing trigger options")
        validated = dict(config)
        validated[CONF_OPTIONS] = _OPTIONS_SCHEMA(options)
        return validated

    def __init__(self, hass: HomeAssistant, config: TriggerConfig) -> None:
        super().__init__(hass, config)
        options = config.options or {}
        self._device_ids = frozenset(options.get(ATTR_DEVICE_ID, ()))

    async def async_attach_runner(
        self,
        run_action: TriggerActionRunner,
        did_not_trigger: Any = None,
    ) -> CALLBACK_TYPE:
        """Listen for breach detections and return the unsubscribe callback."""

        @callback
        def async_detected(device_id: str, breach: Breach) -> None:
            if device_id not in self._device_ids or breach.incident_date is None:
                return
            run_action(
                {
                    ATTR_DEVICE_ID: device_id,
                    "breach_id": breach.name,
                    "breach_title": breach.name,
                    "breach_date": breach.incident_date.isoformat(),
                    "added_at": breach.added_at.isoformat() if breach.added_at else None,
                    "data_classes": list(breach.data_classes),
                },
                "New breach detected",
            )

        return async_dispatcher_connect(self._hass, SIGNAL_BREACH, async_detected)


async def async_get_triggers(hass: HomeAssistant) -> dict[str, type[Trigger]]:
    """Register the purpose-specific trigger with Home Assistant."""
    return {"new_breach_detected": NewBreachTrigger}
