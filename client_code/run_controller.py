# pyright: basic, reportMissingModuleSource=false
"""The run plumbing the chat panel and the workflow run panel have in common.

Skulpt-safe (no annotations/typing). Each panel keeps its own state and its own
reaction to an event; this holds only the steps that are the same in both.
"""

import anvil.server

from . import run_state


def server_call(fn, **kwargs):
    with anvil.server.no_loading_indicator:
        return anvil.server.call(fn, **kwargs)


def listen(session, handlers):
    """Attach ``(event name, handler)`` pairs to ``session``, in order."""
    for name, handler in handlers:
        session.on(name, handler)


STOP_UNCONFIRMED = "Stopped here. The agent may still be running."
STOP_CONFIRMED = "The run was stopped."


def poll_once(session, timer, is_current, on_done=None):
    """Schedule the next poll or return a recovery hint for the current run."""
    try:
        interval = session.pump_once()
    except Exception:
        if not is_current():
            return None
        timer.interval = 0
        stopped = session.recover_or_cancel()
        if stopped is not None and is_current():
            if stopped:
                return "The run was stopped. Retrying starts a new run."
            return STOP_UNCONFIRMED + " Retrying starts a new run."
        interval = session.next_interval
    if is_current():
        # Reassigning the same interval restarts Anvil's timer after the RPC.
        # Keep a running timer on its existing cadence. The session guards
        # against overlapping polls while a previous request is in flight.
        target = 0 if session.is_done else interval
        if timer.interval != target:
            timer.interval = target
        if session.is_done and on_done is not None:
            on_done()
    return None


def stop_message(session):
    """Detach the local run and report whether its remote stop was confirmed."""
    try:
        result = session.cancel()
    except Exception:
        result = None
    if isinstance(result, dict) and result.get("finished"):
        return "The run had already ended."
    confirmed = isinstance(result, dict) and result.get("remote_cancelled") is True
    return STOP_CONFIRMED if confirmed else STOP_UNCONFIRMED


def enqueue_question(prompts, event):
    """Queue the question ``event`` carries; True when it is the only one waiting.

    The data is copied as it arrives, so data that is not a mapping raises here
    rather than being shown as an empty question.
    """
    data = event.payload.get("data", {}) if isinstance(event.payload, dict) else {}
    prompts.append(dict(data))
    return len(prompts) == 1


def send_answer(session, composer, spec, value, is_current=None):
    """Send the answer to ``spec``; False (with the reason shown) if it did not go."""
    composer.set_answering(True)
    try:
        session.submit_interrupt(interrupt_id=str(spec.get("interrupt_id")), response=value)
    except Exception as exc:
        if is_current is None or is_current():
            message = "Could not send your answer. Please try again."
            wrapped = getattr(anvil.server, "AnvilWrappedError", None)
            if wrapped is not None and isinstance(exc, wrapped):
                reason = str(exc).strip()
                if reason.startswith("Invalid interrupt answer"):
                    message = reason
            composer.set_answering(False)
            composer.show_question_error(message)
        return False
    return True


def download_file(session, file, transcript):
    """Download a returned file, or show that it could not be downloaded."""
    if not file or not file.get("artifact_id"):
        return  # Nothing was named, so there is nothing to fetch or to fail.
    try:
        run_state.download(session, file)
    except Exception:
        transcript.add_error(
            "The file could not be downloaded.", "Try again in a moment.", retry=False
        )
