"""Account polling and persistent breach deduplication."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import TypeAlias

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Breach, RateLimited, XONClient, XONError, XONUnreachable
from .baseline import Baseline, evaluate
from .const import DOMAIN, SIGNAL_BREACH

_LOGGER = logging.getLogger(__name__)
SCAN_INTERVAL = timedelta(hours=12)


def baseline_store(hass: HomeAssistant, entry_id: str) -> Store:
    """Open the private, per-entry baseline store."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}", private=True, atomic_writes=True)


class XONCoordinator(DataUpdateCoordinator[tuple[Breach, ...]]):
    """Poll one account and publish only new, eligible breaches."""

    def __init__(
        self, hass: HomeAssistant, entry: XONConfigEntry, client: XONClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.entry = entry
        self._client = client
        self._store = baseline_store(hass, entry.entry_id)
        self._baseline: Baseline | None = None
        self._device_id: str | None = None
        self._closed = False
        self._startup_snapshot: tuple[Breach, ...] | None = None
        self._commit_lock = asyncio.Lock()

    @property
    def client_diagnostics(self) -> dict[str, object]:
        """Expose non-sensitive client diagnostics."""
        return self._client.diagnostics

    @property
    def baseline_info(self) -> dict[str, object]:
        """Expose non-sensitive baseline metadata for diagnostics."""
        if self._baseline is None:
            return {"initialized": False, "start_date": None, "seen_count": 0}
        return {
            "initialized": True,
            "start_date": self._baseline.start_date.isoformat(),
            "seen_count": len(self._baseline.seen),
        }

    async def _async_setup(self) -> None:
        """Load this account's persisted history once."""
        try:
            stored = await self._store.async_load()
            if stored is not None:
                self._baseline = Baseline.from_storage(stored)
        except (OSError, ValueError, HomeAssistantError):
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="baseline_load_failed",
            ) from None

    async def _async_update_data(self) -> tuple[Breach, ...]:
        try:
            email = self.entry.data[CONF_EMAIL]
            if self._baseline is None:
                breaches = tuple(
                    Breach(name) for name in await self._client.async_get_matches(email)
                )
            else:
                breaches = await self._client.async_get_breaches(email)
        except RateLimited as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                translation_placeholders={"retry_after": str(round(err.retry_after))},
                retry_after=err.retry_after,
            ) from None
        except (XONUnreachable, XONError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from None

        async with self._commit_lock:
            if not self._closed and not self.hass.is_stopping:
                if self._baseline is None or self._device_id is not None:
                    await self._async_commit(breaches)
                else:
                    self._startup_snapshot = breaches
        return breaches

    async def async_enable_alerts(self, device_id: str) -> None:
        """Process the startup snapshot after automation listeners can attach."""
        async with self._commit_lock:
            if self._closed or self.hass.is_stopping:
                return
            self._device_id = device_id
            snapshot, self._startup_snapshot = self._startup_snapshot, None
            if self.last_update_success and snapshot is not None:
                try:
                    await self._async_commit(snapshot)
                except UpdateFailed as err:
                    self.async_set_update_error(err)

    @callback
    def async_stop_alerts(self) -> None:
        """Prevent dispatch by an in-flight poll after unload."""
        self._closed = True

    async def async_finish_unload(self) -> None:
        """Stop dispatch and wait for an in-progress write before removal."""
        self.async_stop_alerts()
        async with self._commit_lock:
            self._startup_snapshot = None

    async def _async_commit(self, breaches: tuple[Breach, ...]) -> None:
        updated, alerts = evaluate(self._baseline, breaches, datetime.now(UTC).date())
        if updated == self._baseline:
            return
        try:
            await self._store.async_save(updated.as_storage())
        except (OSError, ValueError, HomeAssistantError):
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="baseline_save_failed",
            ) from None
        self._baseline = updated
        if self._closed or self.hass.is_stopping or self._device_id is None:
            return
        for breach in alerts:
            async_dispatcher_send(self.hass, SIGNAL_BREACH, self._device_id, breach)


XONConfigEntry: TypeAlias = ConfigEntry[XONCoordinator]
