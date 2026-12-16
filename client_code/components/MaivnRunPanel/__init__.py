# pyright: basic, reportMissingModuleSource=false
"""An agent workflow run with no chat: start it from code, watch it, answer it, use its result.

Skulpt-safe (no annotations/typing). For work that is not a conversation, such as
a button that drafts a report, a form that books something, or a step in a
larger process. Usage::

    from maivn_anvil_connector.components.MaivnRunPanel import MaivnRunPanel

    run = MaivnRunPanel(agent_key="renewals", title="Renewal report")
    run.set_event_handler("finished", self.report_ready)   # text, result, files, details
    self.add_component(run)
    run.start("Find accounts likely to renew", data={"quarter": "Q3"})

The panel shows the run's state and elapsed time, the agent's plan and activity,
any question it asks (in the same answer control as the chat panel), and then
the result, returned files and run details. Each ``start`` is a new, single run.
"""

import json

from anvil import HtmlTemplate, Timer

from ... import run_controller, run_state
from ...demo import DemoTransport
from ...markdown import escape_html
from ...session import MaivnSession
from ...styles import ensure_styles
from ..ActivityFeed import ActivityFeed
from ..Composer import Composer
from ..MessageList import MessageList
from ._anvil_designer import MaivnRunPanelTemplate

_STATUS = {
    "ready": "Ready",
    "running": "Running",
    "asking": "Needs your answer",
    "done": "Done",
    "failed": "Failed",
    "stopped": "Stopped",
}


_server_call = run_controller.server_call


class _Header(HtmlTemplate):
    def __init__(self, panel):
        super().__init__(html="")
        self._panel = panel

    def stop(self, **event_args):
        self._panel.cancel()

    def run_again(self, **event_args):
        self._panel.retry()


class MaivnRunPanel(MaivnRunPanelTemplate):
    def __init__(
        self,
        agent_key="",
        title="Agent run",
        example=None,
        demo=False,
        show_activity=True,
        **properties,
    ):
        self._agent_key = agent_key
        self._title = title or "Agent run"
        self._example = example
        self._demo = bool(demo)
        self._show_activity = bool(show_activity)
        self._session = None
        self._header = None
        self._clock = None
        self._output = None
        self._feed = None
        self._run = None
        self._starting = False
        self._stopping = False
        self._cancel_requested = False
        self._status = "ready"
        self._last_input = None
        self._prompts = []
        self.text = ""
        self.result = None
        self.files = []
        self.details = {}
        self.init_components(
            agent_key=agent_key,
            title=title,
            example=example,
            demo=demo,
            show_activity=show_activity,
            **properties,
        )
        ensure_styles(self)
        self._header = _Header(self)
        self._feed = ActivityFeed()
        self._composer = Composer(allow_attachments=False)
        self._composer.visible = False
        self._composer.set_event_handler("x-answer", self._on_answer)
        self._composer.set_event_handler("x-stop", lambda **e: self.cancel())
        self._output = MessageList(empty_message="")
        self._output.set_event_handler("x-action", self._on_action)
        self._timer = Timer(interval=0)
        self._timer.set_event_handler("tick", self._on_tick)
        # Browser-only clock, so "Running · 12 s" counts smoothly between server polls.
        self._clock = Timer(interval=0)
        self._clock.set_event_handler("tick", lambda **e: self._render_header())
        for component in (
            self._header,
            self._feed,
            self._composer,
            self._output,
            self._timer,
            self._clock,
        ):
            self.add_component(component)
        self._render_header()

    # MARK: properties

    @property
    def agent_key(self):
        return self._agent_key

    @agent_key.setter
    def agent_key(self, value):
        self._agent_key = value

    @property
    def title(self):
        return self._title

    @title.setter
    def title(self, value):
        self._title = value or "Agent run"
        self._render_header()

    @property
    def example(self):
        return self._example

    @example.setter
    def example(self, value):
        self._example = value

    @property
    def demo(self):
        return self._demo

    @demo.setter
    def demo(self, value):
        self._demo = bool(value)

    @property
    def show_activity(self):
        return self._show_activity

    @show_activity.setter
    def show_activity(self, value):
        self._show_activity = bool(value)
        if self._feed is not None:
            self._feed.visible = self._show_activity and self._feed.has_content
            if self._status == "done":
                self._output.set_reply_activity(
                    self._feed.snapshot() if self._show_activity else None
                )

    @property
    def status(self):
        """ready, running, asking, done, failed or stopped."""
        return self._status

    @property
    def busy(self):
        return self._status in ("running", "asking")

    # MARK: running

    def start(self, instruction="", data=None, attachments=None):
        """Start a new run. ``data`` (a dict) reaches the agent as JSON after the instruction."""
        if self.busy:
            raise RuntimeError("A run is already in progress")
        content = str(instruction or "")
        if data is not None:
            content += "\n\nInput:\n```json\n" + json.dumps(data, indent=2) + "\n```"
        if not content.strip() and not attachments:
            raise ValueError("Give the run an instruction, data or attachments")
        self._last_input = (instruction, data, attachments)
        message = {"role": "user", "content": content}
        if attachments:
            message["attachments"] = list(attachments)
        transport = DemoTransport(self._example) if self._demo else None
        call = transport.call if transport is not None else _server_call
        session = MaivnSession(agent_key=self._agent_key, call=call, example=self._example)
        self._session = session
        run_controller.listen(
            session,
            (
                ("final", self._on_final),
                ("error", self._on_error),
                ("cancelled", self._on_closed),
                ("session_end", self._on_closed),
                ("interrupt_required", self._on_interrupt),
                ("*", lambda event: self._on_event(event) if self._session is session else None),
            ),
        )
        self.text, self.result, self.files, self.details = "", None, [], {}
        self._prompts = []
        self._feed.reset()
        self._output.clear()
        self._run = run_state.new_run()
        self._starting = True
        self._cancel_requested = False
        self._set_status("running")
        try:
            session.start(messages=[message])
        except Exception as exc:
            self._starting = False
            if self._cancel_requested:
                self._report_stop(run_controller.STOP_UNCONFIRMED)
            else:
                message, next_step = run_state.start_failure(exc)
                self._fail({"message": message, "next": next_step})
            return
        self._starting = False
        if self._cancel_requested:
            self.cancel()
            return
        self._timer.interval = session.next_interval
        self.raise_event("started")

    def retry(self):
        """Run the last input again."""
        if self._last_input is not None and not self.busy:
            instruction, data, attachments = self._last_input
            self.start(instruction, data, attachments)

    def cancel(self):
        if self._starting:
            self._cancel_requested = True
            return
        if not self.busy or self._stopping:
            return
        self._report_stop(self._stop_session())

    def _stop_session(self):
        self._stopping = True
        self._timer.interval = 0
        try:
            return run_controller.stop_message(self._session)
        finally:
            self._stopping = False

    def _report_stop(self, message):
        self._timer.interval = 0
        self._clear_question()
        self._run = None
        if message != run_controller.STOP_CONFIRMED:
            self._output.add_notice(message)
        self._set_status("stopped")
        self.raise_event("failed", message=message, next="", code="cancelled")

    def _on_tick(self, **event_args):
        run = self._run
        if run is None or self._starting or self._stopping:
            return
        next_step = run_controller.poll_once(self._session, self._timer, lambda: self._run is run)
        if next_step:
            self._fail({"message": "Could not retrieve the run.", "next": next_step})

    # MARK: events

    def _on_event(self, event):
        run_state.track(self._run, event, self._session)
        if self._show_activity and event.kind not in ("assistant_chunk", "assistant_update"):
            self._feed.add_event(event)
        self.raise_event("event", event=event)

    def _on_final(self, event):
        run = self._run
        details = run_state.details(run, event)
        files = run_state.describe_files(run, self._session)
        if self._run is not run or self._stopping:
            return
        self._timer.interval = 0
        self.details, self.files = details, files
        self.text, self.result = event.text, event.result
        self._output.finalize_assistant(
            self.text,
            self.result,
            self.details,
            self.files,
            activity=self._feed.snapshot() if self._show_activity else None,
        )
        self._run = None
        self._clear_question()
        self._set_status("done")
        self.raise_event(
            "finished", text=self.text, result=self.result, files=self.files, details=self.details
        )

    def _on_error(self, event):
        self._fail(dict(event.data, message=event.text))

    def _on_closed(self, event):
        if event.kind == "cancelled":
            self._report_stop(run_controller.STOP_CONFIRMED)
        else:
            self._fail({"message": "The run ended before a result arrived.", "next": "Try again."})

    def _fail(self, data):
        self._timer.interval = 0
        self._run = None
        self._clear_question()
        message = data.get("message") or "The agent run failed."
        self._output.add_error(message, data.get("next"), retry=True)
        self._set_status("failed")
        self.raise_event(
            "failed", message=message, next=data.get("next") or "", code=data.get("code") or ""
        )

    def _on_interrupt(self, event):
        if run_controller.enqueue_question(self._prompts, event):
            self._ask(self._prompts[0])

    def _ask(self, spec):
        self._composer.visible = True
        self._composer.ask(spec)
        self._set_status("asking")
        self.raise_event("question", spec=spec)

    def _on_answer(self, value="", **event_args):
        if self._session is None or not self._prompts or self._stopping:
            return
        spec = self._prompts[0]

        def is_current():
            return not self._stopping and bool(self._prompts) and self._prompts[0] is spec

        if not run_controller.send_answer(self._session, self._composer, spec, value, is_current):
            return
        if not is_current():
            return
        self._output.add_interrupt_answer(
            str(spec.get("prompt") or "Input required"),
            "Response submitted"
            if spec.get("is_private")
            else run_state.readable_answer(spec, value),
        )
        self._prompts.pop(0)
        if self._prompts:
            self._ask(self._prompts[0])
        else:
            self._clear_question()
            self._set_status("running")

    def _clear_question(self):
        self._prompts = []
        self._composer.clear_question()
        self._composer.visible = False

    def _on_action(self, action="", **event_args):
        if action == "retry":
            self.retry()
        elif action == "download" and self._session is not None:
            run_controller.download_file(self._session, event_args.get("file") or {}, self._output)

    # MARK: presentation

    def _set_status(self, status):
        self._status = status
        if self._clock is not None:
            self._clock.interval = 0.5 if status == "running" else 0
        self._render_header()

    def _render_header(self):
        if self._header is None:
            return  # The designer sets properties before the parts exist.
        status = self._status
        seconds = int(run_state.elapsed(self._run)) if self._run is not None else None
        label = _STATUS.get(status, status)
        if seconds is not None and status == "running":
            label += " · " + str(seconds) + " s"
        if status in ("running", "asking"):
            action = (
                '<button type="button" class="maivn-run-action" '
                "onclick=\"anvil.call(this, 'stop')\">Stop</button>"
            )
        # Failures already offer a retry next to the explanation in the transcript.
        elif status in ("done", "stopped") and self._last_input is not None:
            action = (
                '<button type="button" class="maivn-run-action" '
                "onclick=\"anvil.call(this, 'run_again')\">Run again</button>"
            )
        else:
            action = ""
        self._header.html = (
            '<header class="maivn-run-header"><h3>'
            + escape_html(self._title)
            + '</h3><span class="maivn-run-status" data-status="'
            + status
            + '" role="status">'
            + escape_html(label)
            + "</span>"
            + action
            + "</header>"
        )
        self._output.visible = status != "ready"
