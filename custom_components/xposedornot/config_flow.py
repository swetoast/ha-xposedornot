"""UI setup and reconfiguration for a keyless, user-authorized account lookup."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import async_get_client
from .api import RateLimited, XONError
from .const import CONF_LABEL, DOMAIN, account_id

_EMAIL = re.compile(r"[^\s@/]+@[^\s@/]+\.[^\s@/.]+")


def _build_schema(default_label: str = "", default_email: str = "") -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_LABEL, default=default_label): TextSelector(),
            vol.Required(CONF_EMAIL, default=default_email): TextSelector(
                TextSelectorConfig(type=TextSelectorType.EMAIL)
            ),
        }
    )


def _validate_inputs(email: str, label: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    if len(email) > 254 or not _EMAIL.fullmatch(email) or not email.isprintable():
        errors[CONF_EMAIL] = "invalid_email"
    if not label or len(label) > 60 or "@" in label or not label.isprintable():
        errors[CONF_LABEL] = "invalid_label"
    return errors


class XONConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure, validate, and reconfigure one monitored email address."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add an account without requesting credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip().lower()
            label = user_input[CONF_LABEL].strip()
            errors = _validate_inputs(email, label)
            if not errors:
                await self.async_set_unique_id(account_id(email))
                self._abort_if_unique_id_configured()
                try:
                    await async_get_client(self.hass).async_get_matches(email)
                except RateLimited:
                    errors["base"] = "rate_limited"
                except XONError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title=label, data={CONF_LABEL: label, CONF_EMAIL: email}
                    )
        return self.async_show_form(
            step_id="user", data_schema=_build_schema(), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Update label or email without deleting the entry or baseline."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip().lower()
            label = user_input[CONF_LABEL].strip()
            errors = _validate_inputs(email, label)
            if not errors:
                new_uid = account_id(email)
                await self.async_set_unique_id(new_uid)
                self._abort_if_unique_id_configured(updates=None)
                if email != entry.data.get(CONF_EMAIL):
                    try:
                        await async_get_client(self.hass).async_get_matches(email)
                    except RateLimited:
                        errors["base"] = "rate_limited"
                    except XONError:
                        errors["base"] = "cannot_connect"
                if not errors:
                    return self.async_update_reload_and_abort(
                        entry,
                        title=label,
                        data={CONF_LABEL: label, CONF_EMAIL: email},
                    )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_schema(
                entry.data.get(CONF_LABEL, ""),
                entry.data.get(CONF_EMAIL, ""),
            ),
            errors=errors,
        )
