"""Single-process simulated evaluation budget. No prices, billing or dispatch.

A future live runner needs independently approved tariffs, conservative reservation
bounds and durable/restart-safe accounting. This ledger authorizes no API calls.
"""
from dataclasses import dataclass
from threading import Lock


def _amount(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError('Invalid budget amount')


@dataclass(frozen=True)
class BudgetState:
    attempts: int
    settled_micro_usd: int
    held_micro_usd: int
    halted: bool


class OfflineBudget:
    """Shared across providers in one synthetic run; uncertain usage stays held."""

    def __init__(self, max_micro_usd, max_requests):
        _amount(max_micro_usd)
        if type(max_requests) is not int or not 1 <= max_requests <= 1000:
            raise ValueError('Invalid request limit')
        self._cap = max_micro_usd
        self._limit = max_requests
        self._lock = Lock()
        self._entries = {}
        self._spent = 0
        self._halted = False

    def reserve(self, command_id, payload_digest, maximum_micro_usd):
        import re
        if not isinstance(command_id, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,96}', command_id):
            raise ValueError('Invalid command identity')
        if not isinstance(payload_digest, str) or not re.fullmatch(r'[0-9a-f]{64}', payload_digest):
            raise ValueError('Invalid payload digest')
        _amount(maximum_micro_usd)
        with self._lock:
            if command_id in self._entries:
                # Never return a second dispatch permission, even for exact replay.
                raise ValueError('Duplicate command')
            held = sum(e[1] for e in self._entries.values() if e[2] in {'held', 'unknown'})
            if self._halted or len(self._entries) >= self._limit or self._spent + held + maximum_micro_usd > self._cap:
                raise ValueError('Budget exhausted')
            self._entries[command_id] = (payload_digest, maximum_micro_usd, 'held')

    def settle(self, command_id, *, outcome, actual_micro_usd=None):
        if outcome not in {'usage', 'not_dispatched', 'unknown'}:
            raise ValueError('Invalid settlement')
        if outcome == 'usage':
            _amount(actual_micro_usd)
        elif actual_micro_usd is not None:
            raise ValueError('Invalid settlement')
        with self._lock:
            entry = self._entries.get(command_id)
            if entry is None or entry[2] not in {'held'}:
                raise ValueError('Settlement unavailable')
            digest, reserved, _ = entry
            if outcome == 'usage':
                self._spent += actual_micro_usd
                if actual_micro_usd > reserved:
                    self._halted = True
            self._entries[command_id] = (digest, reserved, outcome)

    def snapshot(self):
        with self._lock:
            held = sum(e[1] for e in self._entries.values() if e[2] in {'held', 'unknown'})
            return BudgetState(len(self._entries), self._spent, held, self._halted)
