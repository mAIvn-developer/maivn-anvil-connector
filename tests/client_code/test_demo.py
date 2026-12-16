from __future__ import annotations

from maivn_anvil_connector.demo import DemoTransport
from maivn_anvil_connector.session import MaivnSession


def run_demo(example, response=None):
    transport = DemoTransport(example)
    session = MaivnSession("demo", transport.call, example=example)
    events = []
    session.on("*", events.append)
    session.start([{"role": "user", "content": "Hello"}])
    for _ in range(10):
        session.pump_once()
        interrupts = [e for e in events if e.kind == "interrupt_required"]
        if interrupts and response is not None:
            session.submit_interrupt(interrupts[0].payload["data"]["interrupt_id"], response)
            response = None
        if session.is_done:
            break
    return events, session


def test_basic_and_swarm_are_explicit_demo_and_finish():
    for example in ("basic_chat", "swarm_research"):
        events, session = run_demo(example)
        assert session.is_done
        assert len([e for e in events if e.kind == "assistant_chunk"]) >= 2
        assert "demo" in events[-1].text.lower()
        if example == "swarm_research":
            assert any(e.kind == "agent_assignment" for e in events)


def test_approval_waits_and_reports_choice():
    for answer in ("yes", "no"):
        events, session = run_demo("interrupt_approval", answer)
        assert session.is_done
        assert any(e.kind == "interrupt_required" for e in events)
        assert ("approved" if answer == "yes" else "declined") in events[-1].text.lower()


def test_demo_attachment_does_not_claim_analysis():
    session = MaivnSession("demo", DemoTransport("basic_chat").call)
    events = []
    session.on("*", events.append)
    session.start([{"role": "user", "content": "What is this?", "attachments": ["file"]}])
    session.pump_once()
    assert session.is_done
    assert "cannot analyze files" in events[-1].text


def test_demo_continues_with_monotonic_events():
    session = MaivnSession("demo", DemoTransport("basic_chat").call)
    events = []
    session.on("*", events.append)
    for text in ("first", "second"):
        session.start([{"role": "user", "content": text}])
        for _ in range(5):
            session.pump_once()
    assert sum(event.kind == "final" for event in events) == 2
    assert len({event.seq for event in events}) == len(events)


def test_every_question_scenario_asks_and_finishes():
    answers = {
        "question_choice": "short",
        "question_multi": '["help", "tickets"]',
        "question_form": '{"city": "Oslo", "nights": 2}',
        "question_number": "5",
        "question_text": "Costs",
        "question_private": "12345",
    }
    for example, answer in answers.items():
        events, session = run_demo(example, answer)
        question = next(e for e in events if e.kind == "interrupt_required")
        assert question.payload["data"]["control"]
        assert session.is_done and events[-1].kind == "final"
        assert "12345" not in events[-1].text


def test_structured_activity_and_error_scenarios():
    events, _ = run_demo("structured_output")
    assert events[-1].payload["data"]["result"]["accounts"]
    events, _ = run_demo("agent_activity")
    assert {"task_list_updated", "system_tool_start", "system_tool_complete"} <= {
        e.kind for e in events
    }
    events, session = run_demo("run_error")
    assert session.is_done and events[-1].kind == "error"


def test_demo_restart_after_cancel_drains_only_new_turn_events():
    session = MaivnSession("demo", DemoTransport("interrupt_approval").call)
    events = []
    session.on("*", events.append)
    session.start([{"role": "user", "content": "first"}])
    session.pump_once()
    session.cancel()

    session.start([{"role": "user", "content": "second", "attachments": ["file"]}])
    session.pump_once()

    assert session.is_done
    assert [event.kind for event in events] == ["interrupt_required", "final"]
    assert "cannot analyze files" in events[-1].text
