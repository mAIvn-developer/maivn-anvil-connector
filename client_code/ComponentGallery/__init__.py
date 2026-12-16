# pyright: basic, reportMissingModuleSource=false
"""Every reusable control, live, with the code to add it. No server, key or model call."""

from anvil import HtmlTemplate, Label
from anvil.js import get_dom_node

from ..components.ActivityFeed import ActivityFeed
from ..components.Composer import Composer
from ..components.InterruptPrompt import InterruptPrompt
from ..components.MaivnChatPanel import MaivnChatPanel
from ..components.MaivnRunPanel import MaivnRunPanel
from ..components.MessageList import MessageList
from ..components.PoweredByBadge import PoweredByBadge
from ..components.PromptSuggestions import PromptSuggestions
from ..components.RunStatus import RunStatus
from ..components.SetupStatus import SetupStatus
from ..components.SourceList import SourceList
from ..components.StructuredResult import StructuredResult
from ..components.UsageSummary import UsageSummary
from ..demo import _QUESTIONS
from ..events import MaivnEvent
from ..highlight import code_block
from ..shell import PageContent, PageShell
from ..ui import button
from ._anvil_designer import ComponentGalleryTemplate

# One native picker keeps all scenarios accessible without a wall of buttons.
_GROUPS = [
    (
        "Replies and files",
        [
            ("Streaming reply", "basic_chat", "What can I build with mAIvn?"),
            ("Structured result", "structured_output", "Which accounts are likely to renew?"),
            ("Returned file", "returned_files", "Export the renewal list as a CSV."),
        ],
    ),
    (
        "Ask for input",
        [
            ("Approval", "interrupt_approval", "Clean up last quarter's drafts."),
            ("Choice", "question_choice", "Summarize this week's support tickets."),
            ("Multiple choice", "question_multi", "Research why customers churn."),
            ("Form", "question_form", "Book a hotel for the offsite."),
            ("Number", "question_number", "Find similar customers."),
            ("JSON", "question_json", "Prepare a renewal report."),
            ("Private answer", "question_private", "Look up my account status."),
        ],
    ),
    (
        "Activity and exceptions",
        [
            ("Agent activity", "agent_activity", "Summarize what customers ask about most."),
            ("Private data", "private_data", "Update Jordan's card on file."),
            ("Error", "run_error", "Import the new price list."),
        ],
    ),
]
_SCENARIOS = {name: (example, prompt) for _, group in _GROUPS for name, example, prompt in group}
_OPTIONS = "".join(
    '<optgroup label="'
    + label
    + '">'
    + "".join("<option>" + name + "</option>" for name, _, _ in group)
    + "</optgroup>"
    for label, group in _GROUPS
)

# Workflow scenarios: (tab, demo example, instruction, input data).
_WORKFLOWS = [
    ("Report", "structured_output", "Rank the accounts most likely to renew.", {"quarter": "Q3"}),
    ("Approval step", "interrupt_approval", "Archive last quarter's drafts.", {"folder": "drafts"}),
    ("Form step", "question_form", "Book the team offsite.", {"team": "Support", "people": 8}),
    ("File export", "returned_files", "Export the renewal list.", {"format": "csv"}),
    ("Failure", "run_error", "Import the new price list.", {"source": "prices.xlsx"}),
]

_RUN_CODE = """from maivn_anvil_connector.components.MaivnRunPanel import MaivnRunPanel

self.run = MaivnRunPanel(agent_key="renewals", title="Renewal report")
self.run.set_event_handler("finished", self.report_ready)   # text, result, files, details
self.run.set_event_handler("failed", self.report_failed)    # message, next, code
self.add_component(self.run)

def run_button_click(self, **event_args):
    self.run.start("Rank the accounts most likely to renew.", data={"quarter": "Q3"})

def report_ready(self, result=None, **event_args):
    self.accounts_grid.items = result["accounts"]   # Use the typed result in your app"""

# Composer question previews: (tab, question).
_QUESTION_TABS = [
    ("Approval", "interrupt_approval"),
    ("Choice", "question_choice"),
    ("Multiple choice", "question_multi"),
    ("Form", "question_form"),
    ("Number", "question_number"),
    ("JSON", "question_json"),
    ("Text", "question_text"),
    ("Private", "question_private"),
]

_PANEL_CODE = """from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel

panel = MaivnChatPanel(agent_key="support", empty_title="How can we help?")
panel.set_event_handler("event", self.on_agent_event)  # Every published event
self.add_component(panel)"""

_COMPOSER_CODE = """from maivn_anvil_connector.components.Composer import Composer

composer = Composer(placeholder="Ask your agent...")
composer.set_event_handler("send", self.send_message)    # text, attachments
composer.set_event_handler("answer", self.send_answer)   # value
self.add_component(composer)

# When your agent asks something, the box becomes the answer:
composer.ask({"control": "choice", "prompt": "Which format?",
              "options": [{"label": "Short", "description": "Three bullets"}]})"""

_MESSAGES_CODE = """from maivn_anvil_connector.components.MessageList import MessageList

messages = MessageList(empty_message="Your conversation will appear here.")
messages.add_user("How many accounts renew this month?")
messages.update_streaming("Checking the CRM")           # While the reply streams
messages.finalize_assistant("Three accounts renew.", {"count": 3})
self.add_component(messages)"""

_FEED_CODE = """from maivn_anvil_connector.components.ActivityFeed import ActivityFeed

feed = ActivityFeed(expanded=True)
session.on("*", feed.add_event)   # Plans, tool calls, handoffs, memory
self.add_component(feed)"""

_PROMPT_CODE = """from maivn_anvil_connector.components.InterruptPrompt import InterruptPrompt

prompt = InterruptPrompt(spec={"prompt": "Approve?", "input_type": "boolean"})
prompt.set_event_handler("answer", self.send_answer)
self.add_component(prompt)"""

_BADGE_CODE = """from maivn_anvil_connector.components.PoweredByBadge import PoweredByBadge

self.add_component(PoweredByBadge(theme="dark"))"""

# The smaller toolbox controls: (slot, title, one line, code).
_PIECES = [
    (
        "suggestions",
        "PromptSuggestions",
        "Starter questions. Picking one fills the message box.",
        """tips = PromptSuggestions(
    suggestions=["Summarize my notes"])
tips.set_event_handler(
    "suggestion", self.use_prompt)""",
    ),
    (
        "sources",
        "SourceList",
        "Where an answer came from. Picking one hands you that source.",
        """sources = SourceList(sources=[
    {"title": "Guide", "url": URL}])
sources.set_event_handler(
    "source", self.open_source)""",
    ),
    (
        "status",
        "RunStatus",
        "One line on where a run is.",
        """status = RunStatus(
    status="running",
    detail="Searching the help center")""",
    ),
    (
        "usage",
        "UsageSummary",
        "Token counts and cost, from an authorized server action.",
        """usage = UsageSummary(
    usage=anvil.server.call(
        "run_usage", session_id))""",
    ),
    (
        "result",
        "StructuredResult",
        "A finished run's typed result, as a tree.",
        """result = StructuredResult(
    result={"accounts": 3})""",
    ),
    (
        "setup",
        "SetupStatus",
        "Whether the server is ready: Python, SDK, key and tables.",
        """setup = SetupStatus(
    status=MaivnClient().status())
setup.set_event_handler(
    "refresh", self.check_setup)""",
    ),
]

_PIECES_HTML = "".join(
    '<section class="maivn-live" id="c-' + slot + '" aria-labelledby="c-' + slot + '-title">'
    '<header><h2 id="c-' + slot + '-title">' + title + "</h2><p>" + blurb + "</p></header>"
    '<div anvil-slot="piece-' + slot + '"></div><div anvil-slot="piece-' + slot + '-code"></div>'
    "</section>"
    for slot, title, blurb, _ in _PIECES
)

_PAGE = (
    """
<div class="maivn-components-page">
  <header class="maivn-page-head"><h1>Anvil components</h1>
    <p>Try a complete panel or a single control, then copy the Python into your form.
      All runs here are simulated.</p>
  </header>
  <button class="maivn-index-toggle" type="button" aria-expanded="false" aria-controls="controls"
    onclick="this.setAttribute('aria-expanded',this.getAttribute('aria-expanded')!=='true')">
    Jump to a component</button>
  <nav class="maivn-components-index" id="controls" aria-label="Components"
    onclick="if(event.target.closest('a'))this.previousElementSibling
      .setAttribute('aria-expanded','false')">
    <a href="#c-panel">Chat panel</a><a href="#c-run">Workflow run</a>
    <a href="#c-composer">Composer</a>
    <a href="#c-messages">MessageList</a><a href="#c-feed">ActivityFeed</a>
    <a href="#c-prompt">InterruptPrompt</a><a href="#c-badge">PoweredByBadge</a>
    <a href="#c-pieces">Smaller pieces</a>
  </nav>
  <section class="maivn-live" id="c-panel" aria-labelledby="c-panel-title">
    <header class="maivn-scenario">
      <div><h2 id="c-panel-title">MaivnChatPanel</h2>
        <p>Choose a scenario and send the sample request.</p></div>
      <label>Scenario<select onchange="anvil.call(this, 'choose_scenario', this.value)">"""
    + _OPTIONS
    + """</select></label>
    </header>
    <div class="maivn-component-preview">
      <div anvil-slot="panel"></div>
      <div class="maivn-panel-wiring">
        <div anvil-slot="panel-code"></div>
        <h3>Use your own agent</h3>
        <p>Replace <code>support</code> with the key you register in your Server Module.
          The event handler lets your form react as each update arrives.</p>
        <button type="button" class="maivn-action-link"
          onclick="anvil.call(this, 'nav', 'Docs', 'panel')">See the panel setup</button>
      </div>
    </div>
  </section>
  <section class="maivn-live" id="c-run" aria-labelledby="c-run-title">
    <header><h2 id="c-run-title">MaivnRunPanel</h2>
      <p>Start a workflow from a button. Follow its progress, answer questions and inspect
        the result.</p></header>
    <div class="maivn-preview-switches" anvil-slot="run-tabs"></div>
    <div class="maivn-live-actions" anvil-slot="run-actions"></div>
    <div anvil-slot="run"></div><div anvil-slot="run-log"></div>
    <div anvil-slot="run-code"></div>
  </section>
  <section class="maivn-live" id="c-composer" aria-labelledby="c-composer-title">
    <header><h2 id="c-composer-title">Composer</h2>
      <p>Try the message box on its own. It changes in place to fit each kind of question the
      agent asks. For a question with choices, press a number key to pick an answer.</p></header>
    <div class="maivn-preview-switches" anvil-slot="question-tabs"></div>
    <div anvil-slot="composer"></div><div anvil-slot="composer-result"></div>
    <div anvil-slot="composer-code"></div>
  </section>
  <section class="maivn-live" id="c-messages" aria-labelledby="c-messages-title">
    <header><h2 id="c-messages-title">MessageList</h2>
      <p>The transcript on its own. Add each kind of message.</p></header>
    <div class="maivn-live-actions" anvil-slot="message-actions"></div>
    <div anvil-slot="messages"></div><div anvil-slot="messages-code"></div>
  </section>
  <section class="maivn-live" id="c-feed" aria-labelledby="c-feed-title">
    <header><h2 id="c-feed-title">ActivityFeed</h2>
      <p>What the agent is doing right now. Its plan, each tool call from start to finish,
      handoffs between agents, memory use. Send each event to see it.</p></header>
    <div class="maivn-live-actions" anvil-slot="feed-actions"></div>
    <div anvil-slot="feed"></div><div anvil-slot="feed-code"></div>
  </section>
  <div class="maivn-live-pair">
    <section class="maivn-live" id="c-prompt" aria-labelledby="c-prompt-title">
      <header><h2 id="c-prompt-title">InterruptPrompt</h2>
        <p>A question as a separate card, for layouts that keep the message box elsewhere.</p>
      </header>
      <div anvil-slot="prompt"></div><div anvil-slot="prompt-result"></div>
      <div anvil-slot="prompt-code"></div>
    </section>
    <section class="maivn-live" id="c-badge" aria-labelledby="c-badge-title">
      <header><h2 id="c-badge-title">PoweredByBadge</h2>
        <p>The official mark, light and dark. Optional on the chat panel.</p></header>
      <div class="maivn-badge-tiles"><div data-theme="light" anvil-slot="badge-light"></div>
        <div data-theme="dark" anvil-slot="badge-dark"></div></div>
      <div anvil-slot="badge-code"></div>
    </section>
  </div>
  <div id="c-pieces" class="maivn-live-pieces"><h2>Smaller pieces</h2>
    <p>For interfaces you put together yourself. Each one is in the Toolbox too.</p>
    <div class="maivn-live-pair">"""
    + _PIECES_HTML
    + """</div></div>
  <div class="maivn-component-next"><h2>Connect these controls to your agent</h2>
    <p>The guide covers designer properties, events, styling and a custom interface built with
    MaivnSession.</p>
    <button class="maivn-action-primary" onclick="anvil.call(this, 'nav', 'Docs', 'components')">
      Open the component guide</button></div>
</div>"""
)

_STRUCTURED = {
    "accounts": [
        {"name": "Northwind", "renewal_odds": 0.92},
        {"name": "Contoso", "renewal_odds": 0.81},
    ],
    "complete": True,
}


class _Tabs:
    """A row of preview switches, one pressed at a time."""

    def __init__(self, page, slot, names, on_select):
        self._buttons = {}
        for name in names:
            control = button(
                name, lambda name=name, **e: self.select(name, True), role="maivn-preview-tab"
            )
            self._buttons[name] = control
            page.add_component(control, slot=slot)
        self._on_select = on_select

    def select(self, name, notify=False):
        for label, control in self._buttons.items():
            selected = label == name
            control.role = "maivn-preview-tab-active" if selected else "maivn-preview-tab"
            node = get_dom_node(control).querySelector("button")
            if node is not None:
                node.setAttribute("aria-pressed", "true" if selected else "false")
        if notify:
            self._on_select(name)


def _code(html):
    return HtmlTemplate(html=html)


class _GalleryPage(PageContent):
    def __init__(self, on_scenario):
        super().__init__(html=_PAGE)
        self._on_scenario = on_scenario

    def choose_scenario(self, name="", **event_args):
        if name in _SCENARIOS:
            self._on_scenario(name)


class ComponentGallery(ComponentGalleryTemplate, PageShell):
    def __init__(self, anchor=None, **properties):
        self.init_components(**properties)
        self.scroll_on_show(anchor)
        self.page = page = _GalleryPage(self._scenario)
        for slot, source in (
            ("panel-code", _PANEL_CODE),
            ("run-code", _RUN_CODE),
            ("composer-code", _COMPOSER_CODE),
            ("messages-code", _MESSAGES_CODE),
            ("feed-code", _FEED_CODE),
            ("prompt-code", _PROMPT_CODE),
            ("badge-code", _BADGE_CODE),
        ):
            page.add_component(_code(code_block(source, side="client")), slot=slot)

        # Chat panel playground
        self.panel = None
        self._scenario(next(iter(_SCENARIOS)))

        # Workflow run panel
        self.run = None
        self.run_log = Label(text="", role="maivn-preview-answer")
        page.add_component(self.run_log, slot="run-log")
        page.add_component(
            button("Run", lambda **e: self._start_workflow(), role="maivn-btn-primary"),
            slot="run-actions",
        )
        self._run_tabs = _Tabs(page, "run-tabs", [w[0] for w in _WORKFLOWS], self._workflow)
        self._workflow(_WORKFLOWS[0][0])

        # Composer with every question kind
        self.composer = Composer(placeholder="Type a message, or attach a file...")
        self.composer.set_event_handler("send", self._composer_sent)
        self.composer.set_event_handler("answer", self._composer_answered)
        self.composer.set_event_handler("stop", lambda **e: self._composer_stopped())
        self.composer_result = Label(text="", role="maivn-preview-answer")
        page.add_component(self.composer, slot="composer")
        page.add_component(self.composer_result, slot="composer-result")
        self._question_tabs = _Tabs(
            page, "question-tabs", ["Message"] + [t[0] for t in _QUESTION_TABS], self._question
        )
        self._question("Message")

        # MessageList
        self.messages = MessageList(empty_message="Add a message to see it here.")
        self._streamed = ""
        for name, handler in (
            ("Your message", lambda **e: self.messages.add_user("How many accounts renew?")),
            ("Stream a reply", self._stream_step),
            ("Reply", lambda **e: self.messages.finalize_assistant("**Three** accounts renew.")),
            ("Structured result", self._structured),
            ("Error", lambda **e: self.messages.add_error("The run failed. Please try again.")),
            ("Clear", self._clear_messages),
        ):
            page.add_component(
                button(name, handler, role="maivn-btn-ghost"), slot="message-actions"
            )
        page.add_component(self.messages, slot="messages")

        # ActivityFeed
        self.feed = ActivityFeed(expanded=True)
        self._seq = 0
        for name, handler in (
            ("Plan", self._feed_plan),
            (
                "Start a tool",
                lambda **e: self._feed("system_tool_start", "Searching", tool_id="t1"),
            ),
            (
                "Finish the tool",
                lambda **e: self._feed("system_tool_complete", "Search done", tool_id="t1"),
            ),
            (
                "Hand off",
                lambda **e: self._feed("agent_assignment", "Writer is drafting the answer"),
            ),
            ("Use memory", self._feed_memory),
            ("Reset", lambda **e: self._reset_feed()),
        ):
            page.add_component(button(name, handler, role="maivn-btn-ghost"), slot="feed-actions")
        page.add_component(self.feed, slot="feed")

        # InterruptPrompt and the badge
        self.prompt = InterruptPrompt(
            spec={"prompt": "Approve the next step?", "input_type": "boolean"}
        )
        self.prompt_result = Label(
            text="Choose a response, then send it.", role="maivn-preview-answer"
        )
        self.prompt.set_event_handler("answer", self._prompt_answered)
        page.add_component(self.prompt, slot="prompt")
        page.add_component(self.prompt_result, slot="prompt-result")
        page.add_component(PoweredByBadge(theme="light"), slot="badge-light")
        page.add_component(PoweredByBadge(theme="dark"), slot="badge-dark")

        # The smaller pieces, each with sample data
        for slot, _, _, source in _PIECES:
            page.add_component(_code(code_block(source, side="client")), slot=f"piece-{slot}-code")
        suggestions = PromptSuggestions(
            suggestions=["What can I build with mAIvn?", "How do I add an approval?"]
        )
        page.add_component(suggestions, slot="piece-suggestions")
        page.add_component(
            SourceList(
                sources=[
                    {
                        "title": "Integration guide: Add the chat panel",
                        "description": "Put a complete conversation on any form.",
                        "url": "#panel",
                    }
                ]
            ),
            slot="piece-sources",
        )
        page.add_component(
            RunStatus(status="running", detail="Searching the help center"), slot="piece-status"
        )
        page.add_component(
            UsageSummary(usage={"input_tokens": 840, "output_tokens": 360, "total_tokens": 1200}),
            slot="piece-usage",
        )
        page.add_component(
            StructuredResult(result={"accounts": 3, "renewing": True}), slot="piece-result"
        )
        page.add_component(
            SetupStatus(
                status={
                    "python_supported": True,
                    "sdk_available": True,
                    "sdk_supported": True,
                    "key_configured": True,
                    "tables_ready": True,
                }
            ),
            slot="piece-setup",
        )

        self.add_component(page)
        self.mount_assistant(
            "Components",
            (
                "How do I use the Composer on its own?",
                "How do I restyle these components for my brand?",
                "How do I show an approval prompt from my agent?",
            ),
        )

    # MARK: chat panel

    def _scenario(self, name):
        example, prompt = _SCENARIOS[name]
        if self.panel is not None:
            if self.panel.busy:
                self.panel.cancel()
            self.panel.remove_from_parent()
        self.panel = MaivnChatPanel(
            demo=True,
            example=example,
            allow_attachments=False,
            empty_title=name,
            empty_message="Send the message below to start the simulation.",
        )
        self.panel.set_text(prompt)
        self.page.add_component(self.panel, slot="panel")

    # MARK: workflow run

    def _workflow(self, name):
        self._run_tabs.select(name)
        self._workflow_spec = next(w for w in _WORKFLOWS if w[0] == name)
        if self.run is not None:
            self.run.cancel()
            self.run.remove_from_parent()
        self.run = MaivnRunPanel(demo=True, example=self._workflow_spec[1], title=name)
        for event in ("started", "question", "finished", "failed"):
            self.run.set_event_handler(event, self._logger(event))
        self.page.add_component(self.run, slot="run")
        self.run_log.text = self._workflow_spec[2]

    def _start_workflow(self):
        if self.run is not None and not self.run.busy:
            _, _, instruction, data = self._workflow_spec
            self.run.start(instruction, data=data)

    def _logger(self, name):
        def log(**event_args):
            if event_args.get("code") == "cancelled":
                self.run_log.text = "The workflow stopped. Choose Run again to restart it."
                return
            self.run_log.text = {
                "started": "Your form received the started event.",
                "question": "Your form received a question. Answer it to continue.",
                "finished": "Your form received the result in the finished event.",
                "failed": "Your form received the failed event. This sample always fails.",
            }[name]

        return log

    # MARK: composer

    def _question(self, name):
        self._question_tabs.select(name)
        self.composer_result.text = ""
        if name == "Message":
            self.composer.clear_question()
            self.composer_result.text = "Type a message and send it."
            return
        key = next(q for tab, q in _QUESTION_TABS if tab == name)
        self.composer.ask(dict(_QUESTIONS[key], interrupt_id="preview-" + key))

    def _composer_sent(self, text="", attachments=None, **event_args):
        files = len(attachments or [])
        summary = "The send event returned " + repr(text)
        if files:
            summary += " with " + str(files) + (" file" if files == 1 else " files")
        self.composer_result.text = summary + "."
        self.composer.reset()

    def _composer_answered(self, value="", **event_args):
        private = self.composer.question and self.composer.question.get("is_private")
        self.composer_result.text = (
            "Private answer received." if private else "The answer event returned " + repr(value)
        )

    def _composer_stopped(self):
        self._question("Message")
        self.composer_result.text = "The stop event would cancel the run."

    # MARK: message list

    def _stream_step(self, **event_args):
        words = "The renewal report is ready with three accounts".split()
        count = len(self._streamed.split())
        if count >= len(words):
            self.messages.finalize_assistant(self._streamed + ".")
            self._streamed = ""
            return
        self._streamed = " ".join(words[: count + 3])
        self.messages.update_streaming(self._streamed)

    def _structured(self, **event_args):
        self.messages.finalize_assistant("Here are the likely renewals.", _STRUCTURED)

    def _clear_messages(self, **event_args):
        self._streamed = ""
        self.messages.clear()

    # MARK: activity feed

    def _send_feed(self, kind, text, payload):
        """Number the next sample event and hand it to the feed."""
        self._seq += 1
        self.feed.add_event(MaivnEvent(self._seq, kind, text, None, payload))

    def _feed(self, kind, message, **data):
        payload = dict(data, message=message)
        if "tool_id" in data:
            payload["tool_name"] = "search_help_center"
            payload["status"] = "running" if kind == "system_tool_start" else "completed"
        self._send_feed(
            kind, message, {"data": payload, "source": {"actor": "Assistant", "type": kind}}
        )

    def _feed_plan(self, **event_args):
        done = min(self._seq // 2, 3)
        steps = ["Search the help center", "Compare with tickets", "Write the summary"]
        items = [
            {
                "id": str(i),
                "title": title,
                "status": "completed" if i < done else "in_progress" if i == done else "pending",
            }
            for i, title in enumerate(steps)
        ]
        self._send_feed("task_list_updated", "Plan updated", {"data": {"items": items}})

    def _feed_memory(self, **event_args):
        message = "Relevant memory selected"
        enrichment = {"phase": "memory_retrieved", "message": message, "memory": {"hits": 3}}
        self._send_feed(
            "enrichment",
            message,
            {
                "data": {"message": message, "enrichment": enrichment},
                "source": {"actor": "Assistant", "type": "enrichment"},
            },
        )

    def _reset_feed(self):
        self._seq = 0
        self.feed.reset()

    # MARK: interrupt prompt

    def _prompt_answered(self, value="", **event_args):
        self.prompt_result.text = "You chose " + repr(value) + ". This preview takes no action."
