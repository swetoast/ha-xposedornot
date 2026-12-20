"""Keyless XposedOrNot v1 email lookup and breach catalog client."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import UTC, date, datetime
from math import isfinite
from time import monotonic
from urllib.parse import quote

from aiohttp import ClientConnectionError, ClientError, ClientSession, ClientTimeout

BASE_URL = "https://api.xposedornot.com/v1"
TIMEOUT = ClientTimeout(total=20)
CATALOG_TTL = 6 * 3600
DEFAULT_RETRY_AFTER = 12 * 3600
MIN_REQUEST_SPACING = 1.0


class XONError(Exception):
    """The provider did not return a usable response."""


class XONUnreachable(XONError):
    """The provider could not be reached."""


class RateLimited(XONError):
    """The shared per-IP request budget is exhausted."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("XposedOrNot rate limit reached")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class Breach:
    """A provider ID with optional catalog metadata."""

    name: str
    incident_date: date | None = None
    added_at: datetime | None = None
    data_classes: tuple[str, ...] = ()


def _valid_id(value: object) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 255
        and value == value.strip()
        and value.isprintable()
    )


def parse_matches(status: int, payload: object) -> tuple[str, ...]:
    """Only a documented no-match response can establish an empty baseline."""
    if (
        status == 404
        and isinstance(payload, dict)
        and payload.get("Error") == "Not found"
        and "email" in payload
        and payload["email"] is None
    ):
        return ()
    if (
        status != 200
        or not isinstance(payload, dict)
        or payload.get("status", "success") != "success"
        or "Error" in payload
    ):
        raise XONError("Invalid XposedOrNot email lookup response")
    groups = payload.get("breaches")
    if not isinstance(groups, list) or not all(
        isinstance(group, list) for group in groups
    ):
        raise XONError("Invalid XposedOrNot match list")
    ids = [name for group in groups for name in group]
    if not all(_valid_id(name) for name in ids):
        raise XONError("Invalid XposedOrNot breach identifier")
    return tuple(sorted(set(ids)))


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        result = datetime.fromisoformat(value)
        return result if result.utcoffset() is not None else None
    except ValueError:
        return None


def _incident_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    if len(value) == 10:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    parsed = _timestamp(value)
    return parsed.date() if parsed else None


def parse_catalog(payload: object) -> dict[str, Breach]:
    """Read exact IDs and incident dates, never infer them from indexing dates."""
    if (
        not isinstance(payload, dict)
        or not isinstance(rows := payload.get("exposedBreaches"), list)
        or not rows
    ):
        raise XONError("Invalid XposedOrNot breach catalog")
    catalog: dict[str, Breach] = {}
    ambiguous: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not _valid_id(name := row.get("breachID")):
            raise XONError("Invalid XposedOrNot catalog identifier")
        exposed = row.get("exposedData")
        classes = (
            tuple(exposed)
            if isinstance(exposed, list)
            and all(isinstance(item, str) for item in exposed)
            else ()
        )
        breach = Breach(
            name,
            _incident_date(row.get("breachedDate")),
            _timestamp(row.get("addedDate")),
            classes,
        )
        if name in catalog and catalog[name] != breach:
            ambiguous.add(name)
        catalog[name] = breach
    for name in ambiguous:
        catalog[name] = Breach(name)
    return catalog


def _positive_seconds(value: object) -> float | None:
    if type(value) not in (int, float, str):
        return None
    if isinstance(value, str) and (not value.isascii() or not value.isdecimal()):
        return None
    try:
        seconds = float(value)
    except (ValueError, OverflowError):
        return None
    return seconds if isfinite(seconds) and seconds > 0 else None


def _retry_after(header: object, payload: object) -> float:
    """Use the longest valid server hint; do not guess a reset timezone."""
    detail = payload.get("detail") if isinstance(payload, dict) else None
    hints = [_positive_seconds(header)]
    if isinstance(detail, dict):
        hints.append(_positive_seconds(detail.get("retry_after")))
        if (reset := _timestamp(detail.get("reset_time"))) is not None:
            hints.append(_positive_seconds((reset - datetime.now(UTC)).total_seconds()))
    return max(
        (max(1.0, hint) for hint in hints if hint is not None),
        default=DEFAULT_RETRY_AFTER,
    )


class RequestBudget:
    """Serialize calls and respect the free endpoint's rolling IP quotas."""

    def __init__(self, hourly: int) -> None:
        self.lock = asyncio.Lock()
        self._hourly = hourly
        self._requests: deque[float] = deque()
        self.blocked_until = 0.0

    def reserve(self) -> None:
        now = monotonic()
        while self._requests and self._requests[0] <= now - 86400:
            self._requests.popleft()
        wait = self.blocked_until - now
        if len(self._requests) >= 100:
            wait = max(wait, self._requests[0] + 86400 - now)
        if len(self._requests) >= self._hourly:
            wait = max(wait, self._requests[-self._hourly] + 3600 - now)
        if wait > 0:
            raise RateLimited(wait)
        self._requests.append(now)

    @property
    def cooldown_remaining(self) -> float:
        """Seconds remaining until the budget is unblocked."""
        return max(0.0, self.blocked_until - monotonic())


class XONClient:
    """Share catalog cache and IP quota across all monitored accounts."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._lookup_budget = RequestBudget(25)
        self._catalog_budget = RequestBudget(50)
        self._catalog_lock = asyncio.Lock()
        self._request_lock = asyncio.Lock()
        self._next_request = 0.0
        self._catalog: dict[str, Breach] = {}
        self._catalog_expires = 0.0

    @property
    def diagnostics(self) -> dict[str, object]:
        """Return non-sensitive rate-limiter and catalog state."""
        return {
            "lookup_cooldown_remaining_s": round(self._lookup_budget.cooldown_remaining, 1),
            "catalog_cooldown_remaining_s": round(self._catalog_budget.cooldown_remaining, 1),
            "catalog_entries_cached": len(self._catalog),
        }

    async def _async_get(
        self, path: str, budget: RequestBudget, *, allow_no_match: bool = False
    ) -> tuple[int, object]:
        async with budget.lock:
            async with self._request_lock:
                if (spacing := self._next_request - monotonic()) > 0:
                    await asyncio.sleep(spacing)
                budget.reserve()
                self._next_request = monotonic() + MIN_REQUEST_SPACING
            try:
                async with self._session.get(
                    f"{BASE_URL}/{path}",
                    headers={
                        "User-Agent": "HomeAssistant-XposedOrNot",
                        "Accept": "application/json",
                    },
                    timeout=TIMEOUT,
                    allow_redirects=False,
                ) as response:
                    if response.status == 429:
                        header = response.headers.get("Retry-After")
                        budget.blocked_until = monotonic() + _retry_after(header, None)
                        try:
                            payload = await response.json()
                        except (ClientError, TimeoutError, ValueError):
                            payload = None
                        retry = _retry_after(header, payload)
                        budget.blocked_until = monotonic() + retry
                        raise RateLimited(retry)
                    if response.status != 200 and not (
                        allow_no_match and response.status == 404
                    ):
                        raise XONError(f"XposedOrNot returned HTTP {response.status}")
                    return response.status, await response.json()
            except (ClientConnectionError, TimeoutError):
                raise XONUnreachable("Could not reach XposedOrNot") from None
            except (ClientError, ValueError):
                raise XONError("Invalid XposedOrNot response") from None

    async def async_get_matches(self, email: str) -> tuple[str, ...]:
        """Look up one authorized address without credentials."""
        status, payload = await self._async_get(
            f"check-email/{quote(email, safe='')}",
            self._lookup_budget,
            allow_no_match=True,
        )
        return parse_matches(status, payload)

    async def async_get_breaches(self, email: str) -> tuple[Breach, ...]:
        """Join account matches to the public catalog by exact provider ID."""
        matches = await self.async_get_matches(email)
        if not matches:
            return ()
        async with self._catalog_lock:
            if monotonic() >= self._catalog_expires:
                _, payload = await self._async_get("breaches", self._catalog_budget)
                self._catalog = parse_catalog(payload)
                self._catalog_expires = monotonic() + CATALOG_TTL
            return tuple(self._catalog.get(name, Breach(name)) for name in matches)
