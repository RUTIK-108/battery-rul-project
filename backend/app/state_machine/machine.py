"""Battery lifecycle state machine — pure logic, no database or HTTP.

The whole lifecycle is one table: (current state, event) -> next state.
Anything not in the table is an invalid transition and raises.

    HEALTHY --RUL low / manual request--> MAINTENANCE_REQUIRED --start--> UNDER_MAINTENANCE
       ^                        ^                          |        |
       |                        +-------- failed ----------+        | completed
       |                                                            v
       +-------------- RUL healthy ----------------------------- AVAILABLE
                                                                    |
    FAULT <-- fault detected (from HEALTHY / MAINTENANCE_REQUIRED / AVAILABLE)
    FAULT --start--> UNDER_MAINTENANCE   (recovery always goes through maintenance)

Keeping this independent of API routes means it can be unit-tested in
microseconds and reused by both the API and the MQTT processor.
"""
from dataclasses import dataclass

from app.state_machine.states import BatteryEvent as E
from app.state_machine.states import BatteryState as S

TRANSITIONS: dict[tuple[S, E], S] = {
    (S.HEALTHY, E.RUL_BELOW_THRESHOLD): S.MAINTENANCE_REQUIRED,
    (S.AVAILABLE, E.RUL_BELOW_THRESHOLD): S.MAINTENANCE_REQUIRED,
    (S.AVAILABLE, E.RUL_ABOVE_THRESHOLD): S.HEALTHY,
    (S.HEALTHY, E.MAINTENANCE_REQUESTED): S.MAINTENANCE_REQUIRED,
    (S.AVAILABLE, E.MAINTENANCE_REQUESTED): S.MAINTENANCE_REQUIRED,
    (S.MAINTENANCE_REQUIRED, E.MAINTENANCE_STARTED): S.UNDER_MAINTENANCE,
    (S.FAULT, E.MAINTENANCE_STARTED): S.UNDER_MAINTENANCE,
    (S.UNDER_MAINTENANCE, E.MAINTENANCE_COMPLETED): S.AVAILABLE,
    (S.UNDER_MAINTENANCE, E.MAINTENANCE_FAILED): S.MAINTENANCE_REQUIRED,
    (S.HEALTHY, E.FAULT_DETECTED): S.FAULT,
    (S.MAINTENANCE_REQUIRED, E.FAULT_DETECTED): S.FAULT,
    (S.AVAILABLE, E.FAULT_DETECTED): S.FAULT,
}


class InvalidTransitionError(Exception):
    def __init__(self, state: S, event: E) -> None:
        self.state, self.event = state, event
        super().__init__(f"Event {event} is not allowed in state {state}")


@dataclass(frozen=True)
class Transition:
    from_state: S
    to_state: S
    event: E


def can_apply(state: S, event: E) -> bool:
    return (S(state), E(event)) in TRANSITIONS


def apply_event(state: S, event: E) -> Transition:
    """Return the transition for `event` in `state`, or raise InvalidTransitionError."""
    state, event = S(state), E(event)
    try:
        return Transition(state, TRANSITIONS[(state, event)], event)
    except KeyError:
        raise InvalidTransitionError(state, event) from None


def allowed_events(state: S) -> list[E]:
    return [e for (s, e) in TRANSITIONS if s == S(state)]


def evaluate_rul(rul_cycles: float, maintenance_threshold: float) -> E:
    """Classify a prediction against the (configurable) maintenance threshold."""
    return E.RUL_BELOW_THRESHOLD if rul_cycles <= maintenance_threshold else E.RUL_ABOVE_THRESHOLD
