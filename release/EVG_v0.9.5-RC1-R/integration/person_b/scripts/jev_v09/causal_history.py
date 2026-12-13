"""Causal, release-level observation history for the v0.9 JEV pipeline.

The v0.8.3 release ``decision`` timestamp is an offline decision cutoff, not
an independently measured acquisition timestamp for each signal.  We retain
that distinction in ``decision_ns`` and use the release ``finish`` timestamp
as the time at which the completed release becomes available to later rows.

This first implementation buffers one observation per eligible completed
release (100 Hz nominal), not the ten 1 ms plant substeps within each release.
It never synthesizes samples for skipped release slots.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from types import MappingProxyType
from typing import Mapping


DEFAULT_HISTORY_WINDOW_NS = 1_000_000_000
DEFAULT_MAX_OBSERVATIONS = 100
REQUIRED_HISTORY_FIELDS = ("request_f", "request_r", "soc", "temp")
_UINT64_LIMIT = 1 << 64


def _parse_uint64(value: object, field_name: str, *, allow_zero: bool = False) -> int:
    """Parse an exact non-negative integer without converting through float."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be an integer, not bool")

    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = int(value.strip(), 10)
        except (TypeError, ValueError):
            raise ValueError(f"{field_name} must contain a valid integer") from None
    else:
        raise ValueError(f"{field_name} must be an integer or integer string")

    if parsed < 0 or parsed >= _UINT64_LIMIT:
        raise ValueError(f"{field_name} must be in the uint64 range")
    if parsed == 0 and not allow_zero:
        raise ValueError(f"{field_name} must be greater than zero")
    return parsed


def _finite_values(values: Mapping[str, object]) -> Mapping[str, float]:
    """Copy the four approved release inputs as finite floats."""
    missing = [name for name in REQUIRED_HISTORY_FIELDS if name not in values]
    if missing:
        raise ValueError(f"history values are missing required fields: {missing}")

    normalized: dict[str, float] = {}
    for name in REQUIRED_HISTORY_FIELDS:
        try:
            value = float(values[name])
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be numeric") from None
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
        normalized[name] = value
    return MappingProxyType(normalized)


@dataclass(frozen=True)
class CausalReleaseObservation:
    """One eligible release observation with explicit provenance and availability.

    ``decision_ns`` is the trace's pre-Guardian decision cutoff, not a claim
    that each input signal was acquired at exactly that instant.
    ``available_at_ns`` is the release finish timestamp.  A later decision
    may use this observation only when its finish is strictly before that
    later decision cutoff.
    """

    campaign: str
    prefix: str
    slot: int
    decision_ns: int
    available_at_ns: int
    values: Mapping[str, float]

    @property
    def source_key(self) -> tuple[str, str, int]:
        """Return the campaign/prefix/slot identity; slots need not be consecutive."""
        return (self.campaign, self.prefix, self.slot)

    @classmethod
    def from_release(
        cls,
        row: Mapping[str, object],
        classification: Mapping[str, object],
        *,
        campaign: str,
        prefix: str,
    ) -> CausalReleaseObservation | None:
        """Build history only from a usable, Guardian-called, complete release.

        Incomplete/strict-stop/plant-error releases are conservatively omitted
        from this initial release-level history.  Their raw traces remain
        available for regression and fault analysis.
        """
        if not classification.get("observation_usable", False):
            return None
        if not classification.get("guardian_called", False):
            return None
        if not classification.get("batch_complete", False):
            return None

        # Cross-check raw release flags instead of trusting classification alone.
        called = _parse_uint64(row.get("called"), "called", allow_zero=True)
        completed = _parse_uint64(row.get("completed"), "completed", allow_zero=True)
        if called != 1 or completed != 1:
            return None

        slot = _parse_uint64(row.get("slot"), "slot")
        decision_ns = _parse_uint64(row.get("decision"), "decision")
        finish_ns = _parse_uint64(row.get("finish"), "finish")
        if finish_ns <= decision_ns:
            raise ValueError("finish must be later than decision for a history release")

        validation = classification.get("validation")
        if not isinstance(validation, Mapping):
            raise ValueError("classification must contain a validation mapping")
        values = validation.get("values")
        if not isinstance(values, Mapping):
            raise ValueError("classification validation must contain input values")

        return cls(
            campaign=str(campaign),
            prefix=str(prefix),
            slot=slot,
            decision_ns=decision_ns,
            available_at_ns=finish_ns,
            values=_finite_values(values),
        )


class CausalHistoryBuffer:
    """Bounded one-second history of real release observations.

    The caller appends eligible prior-release observations and asks for a
    snapshot at the current release's ``decision`` cutoff. A buffer is bound
    to one campaign/prefix stream and must be reset at a stream boundary.
    A sample is returned only if both its decision cutoff and its release
    finish are strictly earlier than the current cutoff. Late backfills are
    rejected so an earlier snapshot cannot be changed retroactively.
    """

    def __init__(
        self,
        *,
        window_ns: int = DEFAULT_HISTORY_WINDOW_NS,
        max_observations: int = DEFAULT_MAX_OBSERVATIONS,
    ) -> None:
        if isinstance(window_ns, bool) or not isinstance(window_ns, int) or window_ns <= 0:
            raise ValueError("window_ns must be a positive integer")
        if (
            isinstance(max_observations, bool)
            or not isinstance(max_observations, int)
            or max_observations <= 0
        ):
            raise ValueError("max_observations must be a positive integer")

        self.window_ns = window_ns
        self.max_observations = max_observations
        self._observations: list[CausalReleaseObservation] = []
        self._source_keys: set[tuple[str, str, int]] = set()
        self._stream_key: tuple[str, str] | None = None
        self._last_cutoff_ns: int | None = None

    def __len__(self) -> int:
        return len(self._observations)

    def reset(self) -> None:
        """Clear history at a new campaign/session/trajectory boundary."""
        self._observations.clear()
        self._source_keys.clear()
        self._stream_key = None
        self._last_cutoff_ns = None

    def append(self, observation: CausalReleaseObservation) -> None:
        """Append one real release observation; do not interpolate missing slots."""
        if not isinstance(observation, CausalReleaseObservation):
            raise TypeError("observation must be a CausalReleaseObservation")
        slot = _parse_uint64(observation.slot, "slot")
        decision_ns = _parse_uint64(observation.decision_ns, "decision_ns")
        available_at_ns = _parse_uint64(observation.available_at_ns, "available_at_ns")
        if not str(observation.campaign).strip() or not str(observation.prefix).strip():
            raise ValueError("campaign and prefix must be non-empty")
        stream_key = (str(observation.campaign), str(observation.prefix))
        source_key = (*stream_key, slot)
        if self._stream_key is not None and stream_key != self._stream_key:
            raise ValueError(
                "history buffer cannot mix campaign/prefix streams; call reset() first"
            )
        if source_key in self._source_keys:
            raise ValueError(f"duplicate history observation: {source_key}")
        if self._observations and decision_ns <= self._observations[-1].decision_ns:
            raise ValueError(
                "history observations must have strictly increasing decision-time order"
            )
        if available_at_ns <= decision_ns:
            raise ValueError("available_at_ns must be later than decision_ns")
        # Reject late backfills that would change an earlier snapshot retroactively.
        if self._last_cutoff_ns is not None and available_at_ns < self._last_cutoff_ns:
            raise ValueError(
                "late observation was already available before the latest snapshot cutoff"
            )

        # Bind the buffer only after all validation has passed.
        if self._stream_key is None:
            self._stream_key = stream_key

        # Re-copy values so callers cannot mutate the stored observation through a dict.
        stored = CausalReleaseObservation(
            campaign=str(observation.campaign),
            prefix=str(observation.prefix),
            slot=slot,
            decision_ns=decision_ns,
            available_at_ns=available_at_ns,
            values=_finite_values(observation.values),
        )
        self._observations.append(stored)
        self._source_keys.add(stored.source_key)

        # Keep storage bounded even if the caller ingests a long trace at once.
        while len(self._observations) > self.max_observations:
            removed = self._observations.pop(0)
            self._source_keys.remove(removed.source_key)

    def snapshot(self, cutoff_ns: int) -> tuple[CausalReleaseObservation, ...]:
        """Return available observations in the inclusive one-second window.

        A release finishing exactly at the cutoff is not yet available because
        the requirement is that completion occurs strictly before the cutoff.
        An observation exactly one window old is retained.
        """
        cutoff = _parse_uint64(cutoff_ns, "cutoff_ns")
        if self._last_cutoff_ns is not None and cutoff < self._last_cutoff_ns:
            raise ValueError("snapshot cutoffs must be nondecreasing")
        self._last_cutoff_ns = cutoff

        oldest_allowed = cutoff - self.window_ns
        # Older samples can never become eligible again as time advances.
        retained = [
            item for item in self._observations
            if item.decision_ns >= oldest_allowed
        ]
        retained_keys = {item.source_key for item in retained}
        self._observations = retained
        self._source_keys = retained_keys

        eligible = (
            item for item in self._observations
            if item.decision_ns < cutoff
            and item.available_at_ns < cutoff
            and 0 <= cutoff - item.decision_ns <= self.window_ns
        )
        return tuple(eligible)