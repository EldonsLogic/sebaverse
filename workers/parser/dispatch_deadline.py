"""Offline arithmetic for an issuance-fixed worker dispatch deadline.

The caller supplies trusted UTC timestamps and monotonic samples from one
supervisor epoch. The release and acceptance boundaries must enforce the
deadline themselves and fence stale epochs, clock discontinuities and expired
dispatches.
"""

from dataclasses import InitVar, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Literal, TypeGuard

_MAX_LIFETIME = timedelta(seconds=120)
_MAX_MONOTONIC_NS = 2**63 - 1
_Stage = Literal["staging", "scanner", "parser", "acceptance"]


class DispatchDeadlineError(ValueError):
    """Deadline denial with a fixed, content-free reason code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _is_utc_datetime(value: object) -> TypeGuard[datetime]:
    return type(value) is datetime and value.tzinfo is timezone.utc and value.fold == 0


def _validate_clock(wall: datetime, monotonic_ns: int) -> None:
    if not _is_utc_datetime(wall) or type(monotonic_ns) is not int:
        raise DispatchDeadlineError("invalid_clock")
    if not 0 <= monotonic_ns <= _MAX_MONOTONIC_NS:
        raise DispatchDeadlineError("invalid_clock")


def _nanoseconds(duration: timedelta) -> int:
    seconds = duration.days * 86_400 + duration.seconds
    return seconds * 1_000_000_000 + duration.microseconds * 1_000


@dataclass(frozen=True, slots=True, kw_only=True)
class DispatchDeadline:
    """Freeze the deadline against the earliest applicable authority cutoff."""

    issued_at: datetime
    issued_monotonic_ns: int
    authority_cutoff: InitVar[datetime]
    expires_at: datetime = field(init=False)

    def __post_init__(self, authority_cutoff: datetime) -> None:
        _validate_clock(self.issued_at, self.issued_monotonic_ns)
        if not _is_utc_datetime(authority_cutoff) or authority_cutoff <= self.issued_at:
            raise DispatchDeadlineError("invalid_authority_cutoff")
        lifetime = min(_MAX_LIFETIME, authority_cutoff - self.issued_at)
        object.__setattr__(self, "expires_at", self.issued_at + lifetime)

    @classmethod
    def issue(
        cls, *, issued_at: datetime, issued_monotonic_ns: int, authority_cutoff: datetime,
    ) -> "DispatchDeadline":
        return cls(
            issued_at=issued_at,
            issued_monotonic_ns=issued_monotonic_ns,
            authority_cutoff=authority_cutoff,
        )

    def _checked_expiry(self, expiry: datetime | None) -> datetime:
        if not _is_utc_datetime(expiry) or not self.issued_at < expiry <= self.expires_at:
            raise DispatchDeadlineError("invalid_envelope_expiry")
        return expiry

    def remaining_ns(
        self,
        *,
        stage: _Stage,
        now: datetime,
        now_monotonic_ns: int,
        job_expires_at: datetime | None = None,
        scan_expires_at: datetime | None = None,
    ) -> int:
        """Return the positive budget at this sample or raise a denial.

        Staging uses the dispatch deadline. Scanner checks also require the job
        expiry. Parser and acceptance checks require both envelope expiries.
        Envelopes must already have been verified by the caller. Rollback here
        is measured against issuance. The caller owns subsequent clock history
        and must fence a dispatch once it has expired.
        """
        _validate_clock(now, now_monotonic_ns)
        if now < self.issued_at or now_monotonic_ns < self.issued_monotonic_ns:
            raise DispatchDeadlineError("clock_rollback")
        if type(stage) is not str or stage not in ("staging", "scanner", "parser", "acceptance"):
            raise DispatchDeadlineError("invalid_stage")

        cutoff = self.expires_at
        if stage == "staging":
            if job_expires_at is not None or scan_expires_at is not None:
                raise DispatchDeadlineError("invalid_envelope_expiry")
        else:
            cutoff = self._checked_expiry(job_expires_at)
            if stage == "scanner":
                if scan_expires_at is not None:
                    raise DispatchDeadlineError("invalid_envelope_expiry")
            else:
                cutoff = min(cutoff, self._checked_expiry(scan_expires_at))

        if now >= cutoff:
            raise DispatchDeadlineError("expired")
        elapsed_ns = now_monotonic_ns - self.issued_monotonic_ns
        remaining_ns = min(
            _nanoseconds(cutoff - now),
            _nanoseconds(cutoff - self.issued_at) - elapsed_ns,
        )
        if remaining_ns <= 0:
            raise DispatchDeadlineError("expired")
        return remaining_ns
