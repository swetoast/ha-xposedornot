"""Pure breach notification policy and storage representation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .api import Breach


@dataclass(frozen=True, slots=True)
class Baseline:
    """The UTC date of the first successful check and every known breach ID."""

    start_date: date
    seen: frozenset[str]

    @classmethod
    def from_storage(cls, data: object) -> Baseline:
        """Read a saved baseline without silently accepting corrupt state."""
        if not isinstance(data, dict):
            raise ValueError("Invalid baseline")
        start = data.get("start_date")
        seen = data.get("known")
        if not isinstance(start, str) or not isinstance(seen, list):
            raise ValueError("Invalid baseline")
        if not all(isinstance(name, str) and name.strip() for name in seen):
            raise ValueError("Invalid breach identifiers")
        return cls(date.fromisoformat(start), frozenset(seen))

    def as_storage(self) -> dict[str, str | list[str]]:
        """Serialize only the data needed to avoid repeat alerts."""
        return {"start_date": self.start_date.isoformat(), "known": sorted(self.seen)}


def evaluate(
    baseline: Baseline | None, breaches: tuple[Breach, ...], today: date
) -> tuple[Baseline, tuple[Breach, ...]]:
    """Baseline silently, then notify only for unseen post-baseline incidents."""
    names = frozenset(breach.name for breach in breaches)
    if baseline is None:
        return Baseline(today, names), ()
    resolved = frozenset(
        breach.name
        for breach in breaches
        if breach.incident_date is not None and breach.incident_date <= today
    )
    alerts = tuple(
        breach
        for breach in breaches
        if breach.name not in baseline.seen
        and breach.incident_date is not None
        and baseline.start_date < breach.incident_date <= today
    )
    return Baseline(baseline.start_date, baseline.seen | resolved), alerts
