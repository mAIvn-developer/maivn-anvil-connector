# pyright: basic
"""Deterministic, local transport for the interactive showcase.

Skulpt-safe (no annotations/typing). Each example is a scripted run that emits
the same event kinds a real agent does, so every component can be tried with no
key, server, model or external action.
"""

import json

HOME_QUESTION = "How do I add chat?"
HOME_ANSWER = (
    "Add a panel with your registered agent’s key.\n\n"
    '```python\nchat = MaivnChatPanel(\n    agent_key="support")\nself.add_component(chat)\n```'
)

_BASIC_ANSWER = (
    "### From an Anvil form to an AI app\n\n"
    "Build a support assistant, a document workflow, or a team of agents.\n\n"
    "1. Register your agent in an Anvil Server Module.\n"
    "2. Add **MaivnChatPanel** to your form.\n"
    "3. Let the connector handle streaming, approvals, and cancellation.\n\n"
    "```python\n"
    "from maivn_anvil_connector.components.MaivnChatPanel "
    "import MaivnChatPanel\n\n"
    'self.add_component(MaivnChatPanel(agent_key="support"))\n'
    "```\n\n"
    "The **integration guide** includes the setup and Python examples. "
    "For a real answer about your app, open **Ask mAIvn**.\n\n"
    "Demo: this is a prepared response, with no model call."
)

# Each question scenario: the question as the server describes it, then a function
# that turns the person's answer into the demo's closing reply and result.
_QUESTIONS = {
    "interrupt_approval": {
        "control": "boolean",
        "kind": "tool_approval",
        "prompt": "Approve this simulated action?",
        "explanation": "The agent wants to run the cleanup tool on last quarter's drafts.",
    },
    "question_choice": {
        "control": "choice",
        "kind": "agent_followup",
        "prompt_source": "agent_generated",
        "header": "Report format",
        "prompt": "How detailed should the summary be?",
        "allow_other": True,
        "options": [
            {"label": "Short", "description": "Three bullet points.", "value": "short"},
            {"label": "Detailed", "description": "A page with every finding.", "value": "detailed"},
            {"label": "Table", "description": "One row per finding.", "value": "table"},
        ],
    },
    "question_multi": {
        "control": "multi",
        "kind": "agent_followup",
        "header": "Sources",
        "prompt": "Which sources should the research use?",
        "explanation": "Choose any number.",
        "allow_other": True,
        "options": [
            {"label": "Help center", "description": "Published articles.", "value": "help"},
            {"label": "Tickets", "description": "The last 90 days.", "value": "tickets"},
            {"label": "Release notes", "description": "This year.", "value": "releases"},
        ],
    },
    "question_form": {
        "control": "form",
        "kind": "tool_argument",
        "header": "Booking details",
        "prompt": "What should the agent book?",
        "fields": [
            {"name": "city", "label": "City", "type": "string", "required": True},
            {"name": "nights", "label": "Nights", "type": "integer", "required": True},
            {"name": "plan", "label": "Room", "type": "choice", "choices": ["Standard", "Suite"]},
            {"name": "breakfast", "label": "Breakfast included", "type": "boolean"},
        ],
    },
    "question_number": {
        "control": "integer",
        "kind": "tool_argument",
        "prompt": "How many results should the agent return?",
        "explanation": "Between 1 and 20.",
        "minimum": 1,
        "maximum": 20,
    },
    "question_json": {
        "control": "json",
        "kind": "tool_argument",
        "prompt": "Which fields should the report include?",
        "explanation": 'Enter JSON, for example {"fields": ["account", "renewal_date"]}.',
    },
    "question_text": {
        "control": "text",
        "kind": "agent_followup",
        "prompt": "What should the agent focus on?",
    },
    "question_private": {
        "control": "text",
        "kind": "tool_argument",
        "is_private": True,
        "header": "Private answer",
        "prompt": "Enter the reference number for your account.",
        "explanation": "It reaches the tool only; the transcript records that you answered.",
    },
}


def _closing(example, answer):
    if example == "interrupt_approval":
        decision = "approved" if str(answer).lower() in ("yes", "true", "approve") else "declined"
        return f"Demo: You {decision} the simulated action. No real action was taken.", None
    if example == "question_private":
        return "Demo: Your answer reached the tool and was not shown or stored here.", None
    try:
        result = (
            json.loads(answer)
            if example in ("question_multi", "question_form", "question_json")
            else None
        )
    except ValueError:
        result = None
    if result is not None:
        return "Demo: Here is the answer the agent received.", {"answer": result}
    return "Demo: The agent received your answer: " + str(answer), None


_ACTIVITY = [
    (
        "task_list_updated",
        {
            "message": "Planned 3 steps",
            "items": [
                {"id": "1", "title": "Search the help center", "status": "in_progress"},
                {"id": "2", "title": "Compare with recent tickets", "status": "pending"},
                {"id": "3", "title": "Write the summary", "status": "pending"},
            ],
        },
    ),
    (
        "system_tool_start",
        {"tool_name": "search_help_center", "tool_id": "t1", "status": "running"},
    ),
    (
        "system_tool_complete",
        {"tool_name": "search_help_center", "tool_id": "t1", "status": "completed"},
    ),
    (
        "agent_assignment",
        {"message": "Writer is preparing the summary", "assignment": {"name": "writer"}},
    ),
    (
        "task_list_updated",
        {
            "message": "2 of 3 steps done",
            "items": [
                {"id": "1", "title": "Search the help center", "status": "completed"},
                {"id": "2", "title": "Compare with recent tickets", "status": "completed"},
                {"id": "3", "title": "Write the summary", "status": "in_progress"},
            ],
        },
    ),
]


class DemoTransport:
    def __init__(self, example):
        self.example = example
        self._rows = []
        self._seq = 0
        self._waiting = False

    def _emit(self, kind, data):
        self._seq += 1
        self._rows.append({"seq": self._seq, "kind": kind, "payload": {"data": data}})

    def _stream(self, answer, result=None, extra=None):
        # The preview replays a short deterministic stream, one chunk per demo poll.
        count = 6 if self.example == "home" else 2
        for i in range(count):
            chunk = answer[len(answer) * i // count : len(answer) * (i + 1) // count]
            self._emit("assistant_chunk", {"text": chunk})
        words = len(answer.split())
        final = {
            "response": answer,
            # Illustrative counts, so the run details can be tried without a key.
            "token_usage": {
                "input_tokens": 1180,
                "output_tokens": words * 2,
                "total_tokens": 1180 + words * 2,
            },
        }
        if result is not None:
            final["result"] = result
        final.update(extra or {})
        self._emit("final", final)

    def _start(self, messages):
        last = messages[-1] if messages else {}
        example = self.example
        if last.get("attachments"):
            self._emit(
                "final",
                {
                    "response": (
                        "Demo: this example cannot analyze files. "
                        "Connect your own agent to work with attachments."
                    )
                },
            )
        elif example == "home" and last.get("content") == HOME_QUESTION:
            self._stream(HOME_ANSWER)
        elif example in _QUESTIONS:
            self._waiting = True
            spec = dict(_QUESTIONS[example], interrupt_id="demo-" + example)
            self._emit("interrupt_required", spec)
        elif example == "swarm_research":
            self._emit("agent_assignment", {"message": "Demo: researcher assigned"})
            self._emit("status_message", {"message": "Demo: writer preparing a summary"})
            self._stream(
                "Demo: A researcher gathers the key points, and a writer turns them "
                "into a concise summary. Connect your own swarm to research a real topic."
            )
        elif example == "agent_activity":
            for kind, data in _ACTIVITY:
                self._emit(kind, data)
            self._stream(
                "Demo: The agent planned three steps, searched the help center and handed "
                "the writing to a second agent. Open **Activity** to follow each step."
            )
        elif example == "structured_output":
            self._stream(
                "Demo: Here are the three accounts most likely to renew.",
                {
                    "accounts": [
                        {"name": "Northwind", "renewal_odds": 0.92, "seats": 40},
                        {"name": "Contoso", "renewal_odds": 0.81, "seats": 12},
                        {"name": "Fabrikam", "renewal_odds": 0.77, "seats": 25},
                    ],
                    "generated_at": 1795600000,
                    "complete": True,
                },
            )
        elif example == "run_error":
            self._emit("assistant_chunk", {"text": "Demo: Starting the import…"})
            # The server sends only an explained code, never raw error text.
            self._emit(
                "error",
                {
                    "message": "Too many requests right now.",
                    "next": "Wait a moment, then try again. (Demo: nothing was changed.)",
                    "code": "rate_limited",
                },
            )
        elif example == "returned_files":
            self._emit("system_tool_start", {"tool_name": "export_csv", "tool_id": "x1"})
            self._emit("system_tool_complete", {"tool_name": "export_csv", "tool_id": "x1"})
            self._emit(
                "artifact.available",
                {
                    "label": "File ready",
                    "artifact_id": "demo-file",
                    "revision": 1,
                    "custody": "ordinary",
                },
            )
            self._stream("Demo: The renewal list is ready to download below.")
        elif example == "private_data":
            self._emit(
                "enrichment",
                {
                    "message": "Private values masked before the model saw them",
                    "enrichment": {
                        "phase": "redaction_applied",
                        "message": "Private values masked before the model saw them",
                        "redaction": {"count": 2},
                    },
                },
            )
            self._stream(
                "Demo: I updated the record for **Jordan Lee** and confirmed the card ending "
                "**4242**. The model only ever saw placeholders for both.",
                extra={"private_values": 2},
            )
        else:
            self._stream(_BASIC_ANSWER)

    def call(self, name, **params):
        if name == "maivn_start_session":
            if params.get("session_id") is None:
                self._rows = []
                self._seq = 0
            self._waiting = False
            self._start(params.get("messages") or [])
            return {"session_id": "demo", "session_secret": "local"}
        if name == "maivn_drain_events":
            after = params.get("after_seq", 0)
            for row in self._rows:
                if row["seq"] > after:
                    return [row]
            return []
        if name == "maivn_submit_interrupt":
            expected = "demo-" + str(self.example)
            if self._waiting and params.get("interrupt_id") == expected:
                self._waiting = False
                text, result = _closing(self.example, params.get("response", ""))
                self._stream(text, result)
            return None
        if name == "maivn_session_file":
            if params.get("artifact_id") != "demo-file":
                raise ValueError("Unknown file")
            details = {"filename": "renewals.csv", "mime_type": "text/csv", "size_bytes": 74}
            if params.get("download"):
                import anvil

                details["file"] = anvil.BlobMedia(
                    content_type="text/csv",
                    content=b"account,renewal_odds\nNorthwind,0.92\nContoso,0.81\nFabrikam,0.77\n",
                    name="renewals.csv",
                )
            return details
        if name == "maivn_cancel_session":
            self._waiting = False
            return {"remote_cancelled": True}
        raise ValueError("Unknown demo operation")
