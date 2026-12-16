from __future__ import annotations

from maivn_anvil_connector.poller import CadenceController


def test_active_cadence_when_events_arrive() -> None:
    c = CadenceController(active=0.2, idle=1.0, idle_after=3)
    assert c.next_interval(got_events=True) == 0.2


def test_backs_off_to_idle_after_empty_polls() -> None:
    c = CadenceController(active=0.2, idle=1.0, idle_after=3)
    for _ in range(3):
        c.next_interval(got_events=False)
    assert c.next_interval(got_events=False) == 1.0


def test_resets_to_active_on_new_events() -> None:
    c = CadenceController(active=0.2, idle=1.0, idle_after=2)
    c.next_interval(got_events=False)
    c.next_interval(got_events=False)
    assert c.next_interval(got_events=False) == 1.0
    assert c.next_interval(got_events=True) == 0.2


def test_short_pauses_stay_responsive_but_long_waits_back_off():
    from maivn_anvil_connector.session import MaivnSession

    session = MaivnSession(
        "test", lambda name, **kwargs: "test" if name.endswith("start_session") else []
    )
    session.start([])
    assert [session.pump_once() for _ in range(25)] == [0.2] * 4 + [0.4] * 20 + [1.0]


def test_active_timer_is_not_restarted_after_each_server_round_trip():
    from unittest.mock import Mock, PropertyMock

    from maivn_anvil_connector import run_controller

    timer = Mock()
    interval = PropertyMock(return_value=0.2)
    type(timer).interval = interval
    session = Mock(is_done=False)
    session.pump_once.return_value = 0.2
    run_controller.poll_once(session, timer, lambda: True)
    assert not any(call.args for call in interval.call_args_list)
    session.pump_once.return_value = 0.4
    run_controller.poll_once(session, timer, lambda: True)
    interval.assert_called_with(0.4)
    session.is_done = True
    run_controller.poll_once(session, timer, lambda: True)
    interval.assert_called_with(0)
