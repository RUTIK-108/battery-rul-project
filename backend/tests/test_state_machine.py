"""Unit tests: battery lifecycle state machine (no database)."""
import pytest

from app.state_machine.machine import (
    TRANSITIONS, InvalidTransitionError, allowed_events, apply_event, can_apply, evaluate_rul,
)
from app.state_machine.states import BatteryEvent as E
from app.state_machine.states import BatteryState as S


@pytest.mark.parametrize("start, event, expected", [
    (S.HEALTHY, E.RUL_BELOW_THRESHOLD, S.MAINTENANCE_REQUIRED),
    (S.MAINTENANCE_REQUIRED, E.MAINTENANCE_STARTED, S.UNDER_MAINTENANCE),
    (S.UNDER_MAINTENANCE, E.MAINTENANCE_COMPLETED, S.AVAILABLE),
    (S.AVAILABLE, E.RUL_ABOVE_THRESHOLD, S.HEALTHY),
    (S.UNDER_MAINTENANCE, E.MAINTENANCE_FAILED, S.MAINTENANCE_REQUIRED),
    (S.FAULT, E.MAINTENANCE_STARTED, S.UNDER_MAINTENANCE),
])
def test_valid_transitions(start, event, expected):
    t = apply_event(start, event)
    assert (t.from_state, t.to_state, t.event) == (start, expected, event)


@pytest.mark.parametrize("state", [S.HEALTHY, S.MAINTENANCE_REQUIRED, S.AVAILABLE])
def test_fault_can_be_raised_from_operational_states(state):
    assert apply_event(state, E.FAULT_DETECTED).to_state == S.FAULT


@pytest.mark.parametrize("start, event", [
    (S.HEALTHY, E.MAINTENANCE_COMPLETED),        # cannot finish maintenance that never started
    (S.HEALTHY, E.MAINTENANCE_STARTED),          # must be flagged first
    (S.FAULT, E.RUL_ABOVE_THRESHOLD),            # a fault is only cleared by maintenance
    (S.UNDER_MAINTENANCE, E.FAULT_DETECTED),     # already off the road
    (S.AVAILABLE, E.MAINTENANCE_COMPLETED),
])
def test_invalid_transitions_are_rejected(start, event):
    assert not can_apply(start, event)
    with pytest.raises(InvalidTransitionError):
        apply_event(start, event)


def test_full_lifecycle_returns_to_healthy():
    state = S.HEALTHY
    for event in (E.RUL_BELOW_THRESHOLD, E.MAINTENANCE_STARTED, E.MAINTENANCE_COMPLETED, E.RUL_ABOVE_THRESHOLD):
        state = apply_event(state, event).to_state
    assert state == S.HEALTHY


def test_every_state_has_a_way_out():
    for state in S:
        assert allowed_events(state), f"{state} is a dead end"


def test_every_transition_targets_a_known_state():
    assert all(target in S for target in TRANSITIONS.values())


@pytest.mark.parametrize("rul, expected", [(10, E.RUL_BELOW_THRESHOLD), (150, E.RUL_BELOW_THRESHOLD),
                                           (150.1, E.RUL_ABOVE_THRESHOLD)])
def test_threshold_is_inclusive_and_configurable(rul, expected):
    assert evaluate_rul(rul, maintenance_threshold=150) == expected
