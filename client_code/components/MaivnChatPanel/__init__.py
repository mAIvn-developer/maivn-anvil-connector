# pyright: basic, reportMissingModuleSource=false
"""The one-line drop-in: a complete streaming agent chat surface.

Skulpt-safe (no annotations/typing).

Usage in a consuming Anvil app (after adding this app as a dependency)::

    from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel
    self.add_component(MaivnChatPanel(agent_key="support"))

Wires a MessageList transcript, an ActivityFeed, a Composer, and interrupt
prompts to a MaivnSession, polled by an Anvil Timer with adaptive cadence. The
component is theme-agnostic (inherits the host app's theme); the optional
"Powered by mAIvn" badge can be turned off with ``show_badge=False``.
"""

from anvil import Timer

from ... import run_controller, run_state
from ...demo import DemoTransport
from ...session import MaivnSession
from ...styles import ensure_styles
from ..ActivityFeed import ActivityFeed
from ..Composer import Composer
from ..MessageList import MessageList
from ..PoweredByBadge import PoweredByBadge
from ._anvil_designer import MaivnChatPanelTemplate

_CLOCK = 0.5  # Seconds between elapsed-time updates while a run is going.


_server_call = run_controller.server_call


class MaivnChatPanel(MaivnChatPanelTemplate):
    def __init__(
        self,
        agent_key="",
        example=None,
        show_badge=True,
        demo=False,
        allow_attachments=True,
        empty_title="Start a conversation",
        empty_message="Ask a question below to see your agent respond.",
        **properties,
    ):
        self._agent_key = agent_key
        self._example = example
        self._demo = bool(demo)
        self._show_badge = bool(show_badge)
        self._allow_attachments = bool(allow_attachments)
        self._empty_title = empty_title
        self._empty_message = empty_message
        self._session = None
        self._context_provider = None
        self._composer = None
        self._transcript = None
        self._badge = None
        self._transport = DemoTransport(example) if demo else None
        self.init_components(
            agent_key=agent_key,
            example=example,
            show_badge=show_badge,
            demo=demo,
            allow_attachments=allow_attachments,
            empty_title=empty_title,
            empty_message=empty_message,
            **properties,
        )
        ensure_styles(self)

        self._messages = []
        self._retry_turn = None
        self._current_text = ""
        self._painted_text = ""
        self._prompts = []
        self._run = None
        self._starting = False
        self._stopping = False
        self._polling = None
        self._cancel_requested = False

        self._transcript = MessageList(
            empty_title=self._empty_title, empty_message=self._empty_message
        )
        self._transcript.set_event_handler("x-action", self._on_action)
        self._feed = ActivityFeed()
        self._composer = Composer(allow_attachments=self._allow_attachments)
        self._composer.set_event_handler("x-send", self._on_send)
        self._composer.set_event_handler("x-stop", lambda **e: self.cancel())
        self._composer.set_event_handler("x-answer", self._on_answer)
        self._timer = Timer(interval=0)
        self._timer.set_event_handler("tick", self._on_tick)
        # This browser-only timer keeps elapsed time moving between server polls.
        self._clock = Timer(interval=0)
        self._clock.set_event_handler("tick", self._on_clock)
        self.add_component(self._transcript)
        # Activity rides on the message box as an attached strip.
        self._composer.add_component(self._feed, slot="dock")
        self.add_component(self._composer)
        self.add_component(self._timer)
        self.add_component(self._clock)
        self._badge = PoweredByBadge()
        self._badge.visible = self._show_badge
        self.add_component(self._badge)

    def _check_connection_change(self, old, value):
        if self._session is not None and old != value:
            raise ValueError("Cannot change connection settings after a session has started")

    @property
    def agent_key(self):
        return self._agent_key

    @agent_key.setter
    def agent_key(self, value):
        self._check_connection_change(self._agent_key, value)
        self._agent_key = value

    @property
    def example(self):
        return self._example

    @example.setter
    def example(self, value):
        self._check_connection_change(self._example, value)
        self._example = value
        self._transport = DemoTransport(value) if self._demo else None

    @property
    def demo(self):
        return self._demo

    @demo.setter
    def demo(self, value):
        value = bool(value)
        self._check_connection_change(self._demo, value)
        self._demo = value
        self._transport = DemoTransport(self._example) if value else None

    @property
    def show_badge(self):
        return self._show_badge

    @show_badge.setter
    def show_badge(self, value):
        self._show_badge = bool(value)
        if self._badge is not None:
            self._badge.visible = self._show_badge

    @property
    def allow_attachments(self):
        return self._allow_attachments

    @allow_attachments.setter
    def allow_attachments(self, value):
        self._allow_attachments = bool(value)
        if self._composer is not None:
            self._composer.allow_attachments = self._allow_attachments

    @property
    def empty_title(self):
        return self._empty_title

    @empty_title.setter
    def empty_title(self, value):
        self._empty_title = value or ""
        if self._transcript is not None:
            self._transcript.empty_title = self._empty_title

    @property
    def empty_message(self):
        return self._empty_message

    @empty_message.setter
    def empty_message(self, value):
        self._empty_message = value or ""
        if self._transcript is not None:
            self._transcript.empty_message = self._empty_message

    # MARK: conversation history

    @property
    def history(self):
        """Text turns for continuing a thread, excluding stopped and failed requests."""
        return [{"role": m["role"], "content": m["content"]} for m in self._messages]

    def load_history(self, messages):
        """Show and continue a saved conversation. Call before the first message is sent."""
        if self._session is not None:
            raise ValueError("Cannot load history after a session has started")
        self._messages = []
        for message in messages or []:
            role, content = message.get("role"), str(message.get("content") or "")
            if role == "user":
                self._transcript.add_user(content)
            elif role == "assistant":
                self._transcript.finalize_assistant(content)
            else:
                continue
            self._messages.append({"role": role, "content": content})

    @property
    def busy(self):
        """True while a run is in progress."""
        return self._run is not None

    def set_context_provider(self, provider):
        """Send a short note ahead of each question, such as the page the person is on.

        ``provider`` is called when a message is sent and returns text or ``None``. The
        note reaches the agent as ``[Reading: <note>]`` before the question; it is not
        shown in the transcript or kept in ``history``.
        """
        if provider is not None and not callable(provider):
            raise TypeError("provider must be callable")
        self._context_provider = provider

    def send_message(self, text):
        """Send ``text`` as if the person had typed it, unless a run is in progress."""
        if self.busy or not str(text or "").strip():
            return
        self._composer.set_text(text)
        self._on_send()

    def _outgoing(self, messages):
        provider = getattr(self, "_context_provider", None)
        note = provider() if provider is not None else None
        if not note or not messages:
            return messages
        note = " ".join(str(note).split())[:160]
        last = dict(messages[-1])
        last["content"] = "[Reading: " + note + "]\n\n" + str(last.get("content") or "")
        return messages[:-1] + [last]

    # MARK: send + poll loop

    def _on_send(self, **event_args):
        if self.busy:
            return
        text = self._composer.text
        attachments = self._composer.attachments
        if not text.strip() and not attachments:
            return

        turn = {"role": "user", "content": text}
        if attachments:
            turn = {**turn, "attachments": attachments}
        self._begin_run(turn)

    def retry(self):
        """Run the latest message of yours again, replacing the reply it got."""
        if self.busy:
            return
        if not self._messages and self._retry_turn is None:
            return
        if not self._transcript.remove_last_reply():
            return
        if self._retry_turn is None:
            while self._messages and self._messages[-1].get("role") != "user":
                self._messages.pop()
            self._retry_turn = self._messages.pop()
        self._begin_run()

    def _begin_run(self, turn=None):
        """Record a new message once its run starts, keeping a failed start in the box."""
        self._current_text = ""
        self._painted_text = ""
        self._run = run_state.new_run()
        self._composer.set_busy(True)
        self._transcript.show_processing()
        self._clock.interval = _CLOCK

        if self._session is None:
            call = self._transport.call if self._transport is not None else _server_call
            self._session = MaivnSession(
                agent_key=self.agent_key,
                call=call,
                example=self.example,
            )
            run_controller.listen(
                self._session,
                (
                    ("assistant_chunk", self._on_chunk),
                    ("assistant_update", self._on_update),
                    ("final", self._on_final),
                    ("error", self._on_error),
                    ("cancelled", self._on_closed),
                    ("session_end", self._on_closed),
                    ("interrupt_required", self._on_interrupt),
                    ("*", self._on_event),
                ),
            )
        messages = self._messages + [turn if turn is not None else self._retry_turn]
        self._starting = True
        self._cancel_requested = False
        try:
            self._session.start(messages=self._outgoing(messages))
        except Exception as exc:
            if self._cancel_requested:
                self._transcript.add_notice(run_controller.STOP_UNCONFIRMED, retry=turn is None)
            else:
                message, next_step = run_state.start_failure(exc)
                self._transcript.add_error(message, next_step, retry=turn is None)
            self._finish_run()
            return
        finally:
            self._starting = False
        self._messages = messages
        self._run["submitted"] = True
        self._retry_turn = None
        self._feed.reset()
        if turn is not None:
            self._transcript.add_user(turn["content"], turn.get("attachments"))
            self._composer.clear_sent(turn["content"])
        if self._cancel_requested:
            self.cancel()  # Stop was pressed while the run was starting.
            return
        self._timer.interval = self._session.next_interval
        self.raise_event("x-started")

    def _on_tick(self, **event_args):
        run = self._run
        if run is None or self._starting or self._stopping or self._polling is run:
            return

        def is_current():
            # Stop detaches the session before the server acknowledges the request.
            # A poll returning in that window must leave completion to cancel().
            return self._run is run and not self._stopping

        self._polling = run
        try:
            next_step = run_controller.poll_once(
                self._session, self._timer, is_current, self._finish_run
            )
            if next_step:
                self._transcript.add_error("Could not retrieve the run.", next_step, retry=True)
                self._finish_run()
            elif is_current():
                self._paint_text()
        finally:
            if self._polling is run:
                self._polling = None

    def set_text(self, text):
        """Fill the composer without submitting a run."""
        self._composer.set_text(text)

    def cancel(self):
        if self._starting:
            self._cancel_requested = True
            return
        if self._stopping or not (self.busy or self._prompts):
            return
        message = self._stop_session()
        self._transcript.add_notice(message, retry=bool(self._messages))
        self._finish_run()

    def _stop_session(self):
        self._stopping = True
        self._timer.interval = 0
        self._clock.interval = 0
        try:
            self._transcript.show_processing("Stopping…")
            return run_controller.stop_message(self._session)
        finally:
            self._stopping = False

    def _finish_run(self):
        # Keep an unanswered prompt and its files available only to explicit Retry.
        # The transcript still shows the question and any partial reply.
        if self._run and self._run.get("submitted") and self._messages[-1]["role"] == "user":
            self._retry_turn = self._messages.pop()
        if self._run and self._run.get("detach"):
            self._session.detach()
        self._prompts = []
        self._run = None
        self._clock.interval = 0
        self._transcript.hide_processing()
        self._composer.clear_question()
        self._composer.set_busy(False)

    # MARK: event handlers

    def _on_event(self, event):
        self._track(event)
        self._feed.add_event(event)
        self.raise_event("event", event=event)

    def _track(self, event):
        run_state.track(self._run, event, self._session)

    def _on_chunk(self, event):
        if event.replace_content:
            self._current_text = event.text
        else:
            self._current_text += event.text
        if self._polling is None:
            self._paint_text()

    def _on_update(self, event):
        self._current_text = event.text
        if self._polling is None:
            self._paint_text()

    def _paint_text(self):
        if not self._prompts and self._current_text != self._painted_text:
            # A lone heading marker can arrive one poll before its first word.
            if not self._painted_text and not self._current_text.strip().strip("#"):
                return
            self._transcript.update_streaming(self._current_text)
            self._painted_text = self._current_text

    def _on_clock(self, **event_args):
        if self._run is None:
            self._clock.interval = 0
            return
        self._transcript.set_elapsed(run_state.elapsed(self._run))

    def _on_final(self, event):
        run = self._run
        details = run_state.details(run, event)
        files = run_state.describe_files(run, self._session)
        if self._run is not run or self._stopping:
            return
        self._transcript.finalize_assistant(
            event.text, event.result, details, files, activity=self._feed.snapshot()
        )
        self._messages.append({"role": "assistant", "content": event.text})

    def _on_error(self, event):
        self._transcript.add_error(
            event.text or "Something went wrong.", event.data.get("next"), retry=True
        )

    def _on_closed(self, event):
        if event.kind == "cancelled":
            self._transcript.add_notice("The run was stopped.", retry=True)
        else:
            self._transcript.add_error("The run ended before a reply arrived.", retry=True)
        self._run["detach"] = True

    # MARK: message actions

    def _on_action(self, action="", **event_args):
        if action == "retry":
            self.retry()
        elif action == "reuse":
            if not self.busy:
                self._composer.set_text(event_args.get("text") or "")
                self._composer.focus_message()
        elif action == "download":
            self.download(event_args.get("file") or {})

    def download(self, file):
        """Download a file a reply returned, checked against its published details."""
        if self._session is None or not file.get("artifact_id"):
            return
        run_controller.download_file(self._session, file, self._transcript)

    def _on_interrupt(self, event):
        """Agent questions queue up; the composer asks them one at a time, in place."""
        self._paint_text()
        if run_controller.enqueue_question(self._prompts, event):
            self._transcript.pause_streaming()
            self._composer.ask(self._prompts[0])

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
        self._transcript.add_interrupt_answer(
            str(spec.get("prompt") or "Input required"),
            "Response submitted"
            if spec.get("is_private")
            else run_state.readable_answer(spec, value),
        )
        self._painted_text = self._current_text
        self._prompts.pop(0)
        if self._prompts:
            self._composer.ask(self._prompts[0])
        else:
            self._composer.clear_question()
            self._transcript.show_processing()
