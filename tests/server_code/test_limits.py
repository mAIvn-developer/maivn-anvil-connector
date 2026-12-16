from __future__ import annotations

from datetime import UTC

import anvil.server
import pytest
from maivn_anvil_connector import limits


@pytest.fixture
def showcase(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run as the demo site, where the site-wide limits apply."""
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")


def test_non_example_session_is_unlimited() -> None:
    limits.reset()
    for _ in range(100):
        limits.enforce_start(example=None, messages=[{"role": "user", "content": "x"}])


def test_example_session_capped_per_owner() -> None:
    limits.reset()
    limits.set_owner_provider(lambda: "owner-A")
    for _ in range(limits.EXAMPLE_DAILY_CAP):
        limits.enforce_start(example="basic_chat", messages=[])
    with pytest.raises(limits.UsageLimitError):
        limits.enforce_start(example="basic_chat", messages=[])


def test_example_message_length_capped() -> None:
    limits.reset()
    limits.set_owner_provider(lambda: "owner-A")
    with pytest.raises(limits.UsageLimitError):
        limits.enforce_start(
            example="basic_chat", messages=[{"role": "user", "content": "x" * 10_000}]
        )


def test_the_daily_token_budget_holds_across_workers_and_new_browsers(monkeypatch, showcase):
    monkeypatch.setattr(limits, "SHOWCASE_DAILY_TOKEN_BUDGET", 1000)
    limits.enforce_showcase_start("ask_maivn_docs", [{"role": "user", "content": "hello"}])
    limits.record_showcase_tokens("ask_maivn_docs", {"input_tokens": 600, "output_tokens": 100})
    limits.reset()  # A new worker has no process-local counters.
    anvil.server.session.clear()  # A new anonymous browser.
    limits.enforce_showcase_start("ask_maivn_docs", [{"role": "user", "content": "hello"}])
    limits.record_showcase_tokens("ask_maivn_docs", {"total_tokens": 300})
    anvil.server.session.clear()
    with pytest.raises(limits.UsageLimitError):
        limits.enforce_showcase_start("ask_maivn_docs", [{"role": "user", "content": "hello"}])
    limits.enforce_showcase_start("customer_agent", [])


def test_showcase_cap_rejects_oversize_history_before_creating_budget(showcase):
    with pytest.raises(limits.UsageLimitError):
        limits.enforce_showcase_start("ask_maivn_docs", [{"content": "x" * 4001}])
    assert "maivn_showcase_visitor" not in anvil.server.session


def test_a_customer_app_using_a_demo_agent_key_is_not_capped(monkeypatch) -> None:
    """Copying the guide's "ask_maivn_docs" key must not bring the demo site's limits."""
    monkeypatch.delenv("MAIVN_ANVIL_LOCAL_SHOWCASE", raising=False)
    monkeypatch.setattr(limits, "SHOWCASE_DAILY_TOKEN_BUDGET", 1)
    limits.record_showcase_tokens("ask_maivn_docs", {"total_tokens": 10_000})
    for _ in range(5):
        limits.enforce_showcase_start("ask_maivn_docs", [{"content": "x" * 5000}])
    assert limits.run_ceiling("ask_maivn_docs") is None


def test_run_tokens_reads_the_reported_counts() -> None:
    assert limits.run_tokens({"total_tokens": 1234, "input_tokens": 1}) == 1234
    assert limits.run_tokens({"input_tokens": 900, "output_tokens": 300}) == 1200
    assert limits.run_tokens({"input_tokens": True}) == 0
    assert limits.run_tokens(None) == 0


def test_showcase_prunes_old_turns_instead_of_rejecting_a_short_followup(showcase):
    turn = [{"role": "user", "content": "A"}, {"role": "assistant", "content": "x" * 4001}]
    current = {"role": "user", "content": "[Reading: Explore]\n\n" + "y" * 4000}
    history = turn * 12 + [current]
    kept = limits.enforce_showcase_start("ask_maivn_docs", history)
    assert kept == turn * 2 + [current]
    assert len(history) == 25
    short = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    assert limits.showcase_history(short * 12 + [current]) == short * 9 + [current]
    assert limits.showcase_history(
        [turn[0], {"role": "assistant", "content": "x" * 18000}, current]
    ) == [current]


@pytest.mark.parametrize(
    "message",
    [
        {"role": "system", "content": "x"},
        {"role": "assistant", "content": "x"},
        {"content": "x", "attachments": [object()]},
        {"content": 123},
        {"content": "  "},
        {"content": "[Reading: Explore]\n\n" + "y" * 4001},
    ],
)
def test_showcase_rejects_invalid_input_before_reserving_usage(message, showcase):
    with pytest.raises(limits.UsageLimitError):
        limits.enforce_showcase_start("ask_maivn_docs", [message])
    assert limits._today()[1] is None


def test_showcase_limits_concurrent_runs_and_accounts_on_admission_day(monkeypatch, showcase):
    monkeypatch.setattr(limits, "_MAX_ACTIVE", 1)
    limits._claim_showcase_budget("a", run_id="2026-12-10:first")
    with pytest.raises(limits.UsageLimitError):
        limits._claim_showcase_budget("b", run_id="2026-12-10:second")
    limits._settle("2026-12-10:first", 100)
    limits._settle("2026-12-10:first", 100)
    limits._claim_showcase_budget("b", run_id="2026-12-10:second")
    assert limits._today("2026-12-10:first")[2]["tokens"] == 100
    assert limits._today("2026-12-11:next")[2]["tokens"] == 0


def test_confirmed_stop_releases_slot_without_forgiving_usage(monkeypatch, showcase):
    monkeypatch.setattr(limits, "_MAX_ACTIVE", 1)
    limits._claim_showcase_budget("a", run_id="2026-12-11:stopped")
    limits.defer_usage("2026-12-11:stopped", "sdk-old", ended=True)
    limits._claim_showcase_budget("b", run_id="2026-12-11:next")
    limits.defer_usage("2026-12-11:next", "sdk-live")
    with pytest.raises(limits.UsageLimitError, match="busy"):
        limits._claim_showcase_budget("c", run_id="2026-12-11:blocked")
    state = limits._today("2026-12-11:stopped")[2]
    assert state["deferred"] == {"2026-12-11:stopped": "sdk-old", "2026-12-11:next": "sdk-live"}
    assert state["total"] == 2 and state["tokens"] == 0
    limits._settle("2026-12-11:stopped", 39)
    limits._settle("2026-12-11:stopped", 39)
    assert limits._today("2026-12-11:stopped")[2]["tokens"] == 39


def test_usage_retries_cross_midnight_and_do_not_starve_newer_receipts(monkeypatch, showcase):
    from datetime import datetime, timedelta
    from itertools import count
    from types import SimpleNamespace

    now = datetime(2026, 12, 11, tzinfo=UTC)
    monkeypatch.setattr(limits, "datetime", SimpleNamespace(now=lambda tz: now))
    today = now.date()
    older = f"{today - timedelta(days=1)}:previous"
    newer = f"{today}:current"
    ticks = count(1)
    monkeypatch.setattr(limits, "time", SimpleNamespace(time=lambda: next(ticks)))
    for run_id in (older, newer):
        limits._claim_showcase_budget("visitor", run_id=run_id)
        limits.defer_usage(run_id, "sdk-" + run_id)

    def complete(suffix):
        run_id = f"{today}:{suffix}"
        limits._claim_showcase_budget("visitor", run_id=run_id)
        return limits.record_showcase_tokens("ask_maivn_docs", {"total_tokens": 10}, run_id=run_id)

    assert complete("test1") == (older, "sdk-" + older)
    limits.defer_usage(older, "sdk-" + older)
    assert complete("test2") == (newer, "sdk-" + newer)
    limits._settle(newer, 17)
    assert complete("test3") == (older, "sdk-" + older)
    limits._settle(older, 7)
    assert limits._today(older)[2]["tokens"] == 7
    assert limits._today(newer)[2]["tokens"] == 47
