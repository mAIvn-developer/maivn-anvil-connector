# pyright: basic
"""SDK capability reference and server recipes; importing this module does no SDK work."""

from .markdown import escape_html

_OPERATOR_POLICY = """import anvil.secrets
import anvil.users
from maivn_anvil_connector import gateway

# Set MAIVN_ADMIN_EMAIL to one trusted project operator's login email.
# This grants project-wide access. Customer apps need their own ownership policy.
def project_operator(**params):
    user = anvil.users.get_user()
    return user is not None and user["email"] == anvil.secrets.get_secret("MAIVN_ADMIN_EMAIL")

"""

EXAMPLES = {
    "capability_knowledge": """import anvil.users
from maivn_anvil_connector import gateway

def signed_in(**params):
    return anvil.users.get_user() is not None

def search_knowledge(query):
    # Derive the customer subject on the server; never accept it from a browser.
    subject = anvil.users.get_user().get_id()
    client = gateway.get_client()
    memory = client.memory.for_user(subject)
    resources = client.resources.for_user(subject)
    skills = client.skills.for_user(subject)
    return {
        "resources": [{"id": item.resource_id, "name": item.name}
                      for item in resources.list(query=query, limit=5)],
        "authored_skills": [{"id": item.memory_id, "name": item.name}
                            for item in skills.list(query=query, limit=5)],
        "memory_skills": [{"id": item.memory_id, "name": item.name}
                          for item in memory.skills.list(query=query, limit=5)],
        "insights": [{"id": item.memory_id, "type": item.insight_type}
                     for item in memory.insights.list(query=query, limit=5)],
    }

gateway.register_action("knowledge.search", search_knowledge, authorize=signed_in)
""",
    "capability_artifacts": _OPERATOR_POLICY
    + """import anvil

def download_artifact(artifact_id, revision):
    client = gateway.get_client()
    metadata = client.artifacts.get(artifact_id, revision=revision)
    download = client.artifacts.download(artifact_id, revision=revision)
    if download.sha256 != metadata.sha256 or download.size_bytes != metadata.byte_size:
        raise ValueError("Artifact download did not match its revision metadata")
    return {
        "artifact_id": metadata.artifact_id,
        "revision": metadata.revision,
        "file": anvil.BlobMedia(content_type=download.mime_type,
                               content=download.content, name=download.filename),
    }

gateway.register_action("artifacts.download", download_artifact, authorize=project_operator)
""",
    "capability_jobs": _OPERATOR_POLICY
    + """from maivn import HostedJobOptions, RunOptions
from maivn_contracts.scenarios import ScenarioAgentBinding

def start_job(agent_id, request_key, text):
    client = gateway.get_client()
    job = HostedJobOptions(
        idempotency_key=request_key, max_steps=4, max_duration_seconds=30.0,
        registered_agent=ScenarioAgentBinding(agent_id=agent_id, version=1),
    )
    status = client.jobs.start([text], job=job, options=RunOptions(max_expense_usd="0.50"))
    return {"session_id": status.session_id, "state": status.state}

def job_status(session_id):
    status = gateway.get_client().jobs.get(session_id)
    return {"state": status.state, "steps_used": status.steps_used,
            "terminal_reason": status.terminal_reason}

def cancel_job(session_id):
    status = gateway.get_client().jobs.cancel(session_id)
    return {"state": status.state, "terminal_reason": status.terminal_reason}

gateway.register_action("jobs.start", start_job, authorize=project_operator)
gateway.register_action("jobs.status", job_status, authorize=project_operator)
gateway.register_action("jobs.cancel", cancel_job, authorize=project_operator)
""",
    "capability_threads": _OPERATOR_POLICY
    + """from contextlib import closing
from itertools import islice
from maivn import RunOptions
from maivn_anvil_connector import registry

def thread_state(thread_id):
    state = gateway.get_client().get_thread(thread_id)
    return {"status": state.status, "message_count": len(state.history),
            "checkpoint_ids": [item.checkpoint_id for item in state.checkpoints]}

def revise_thread(thread_id, checkpoint_id, text):
    # Requires the support agent registered in the setup guide. Its tools,
    # resources and execution defaults are preserved on the revised path.
    scope = registry.resolve_agent("support")
    return scope.time_travel_thread(
        thread_id, checkpoint_id=checkpoint_id, message=[text],
        options=RunOptions(max_expense_usd="0.50"),
    )

def replay_positions(thread_id, after_position=0):
    # Server-only metadata replay. For a live thread, consume in a background
    # task; reaching 100 events is a page bound, not a time limit.
    client = gateway.get_client()
    options = RunOptions(resume_from_position=after_position)
    with closing(client.thread_events(thread_id, options=options)) as events:
        return [{"position": event.position, "type": event.event_type}
                for event in islice(events, 100)]

gateway.register_action("threads.state", thread_state, authorize=project_operator)
gateway.register_action("threads.revise", revise_thread, authorize=project_operator)
""",
    "capability_triggers": _OPERATOR_POLICY
    + """from maivn import Agent

def register_manual_trigger(agent_id, key):
    scope = Agent(name="trigger-source", client=gateway.get_client())
    trigger = (scope.on_manual().key(key).target(agent_id, version=1)
               .invoke(["Handle the supplied event."]))
    # invoke() registers the trigger. fire(payload) explicitly starts work.
    # The returned Trigger also supports history(), replay(), pause(), resume().
    return {"scenario_id": trigger.scenario_id, "trigger_id": trigger.trigger_id,
            "status": trigger.status}

gateway.register_action("triggers.register", register_manual_trigger, authorize=project_operator)
""",
    "capability_connections": _OPERATOR_POLICY
    + """
from maivn.connection_events import FormPublisher

def publish_form(submission_id, subject):
    # Create a saved Form connection first. Copy its receiver URL, connection
    # ID and signing secret into these three host App Secrets.
    publisher = FormPublisher(
        receiver_url=anvil.secrets.get_secret("MAIVN_FORM_RECEIVER_URL"),
        connection_id=anvil.secrets.get_secret("MAIVN_FORM_CONNECTION_ID"),
        secret=anvil.secrets.get_secret("MAIVN_FORM_SIGNING_SECRET"),
    )
    # Reuse submission_id after an uncertain response; do not mint a new retry ID.
    receipt = publisher.submit("support-request", submission_id, {"subject": subject})
    return {"accepted": receipt.accepted, "delivery_id": receipt.delivery_id}

gateway.register_action("connections.submit_form", publish_form, authorize=project_operator)
""",
}

CAPABILITIES = (
    (
        "Chat and files",
        "Drop-in components",
        "MaivnChatPanel, Composer, MessageList",
        "Streaming conversation, Anvil Media inputs, structured results, stop and input controls.",
    ),
    (
        "Events and enrichments",
        "Drop-in components",
        "MaivnSession, ActivityFeed, EventBridge",
        "Published lifecycle events, identities, progress and safe enrichment counters.",
    ),
    (
        "Agents and swarms",
        "Configure on the server",
        "gateway.create_agent / create_swarm",
        "Model routing, memory policy, cycle caps (max_cycles), resources and authored skills.",
    ),
    (
        "Tools and MCP",
        "Configure on the server",
        "toolify, mcp_servers, dependency decorators",
        "Local tools, approvals, dependencies, re-evaluation, and hooks that can block a call.",
    ),
    (
        "Privacy",
        "Configure on the server",
        "PrivateData, LocalVaultConfig, preview_redaction",
        "Private values, redaction preview/approval and durable vault setup stay on the server.",
    ),
    (
        "Memory, Resources and Skills",
        "Authorized server actions",
        "client.memory / resources / skills",
        "Knowledge kept per customer. Skills you write are separate from skills memory learns.",
    ),
    (
        "Artifacts",
        "Authorized server actions",
        "client.artifacts / private_artifacts",
        "Details and downloads. Private artifacts go through the separate vault workflow.",
    ),
    (
        "Threads",
        "Authorized server actions",
        "get_thread, thread_events, time_travel_thread",
        "Inspect saved state, replay streams and create a new path from a checkpoint.",
    ),
    (
        "Jobs",
        "Authorized server actions",
        "client.jobs.start / get / cancel",
        "Bounded detached jobs with idempotency, duration, step and expense limits.",
    ),
    (
        "Triggers and Connections",
        "Configure server execution",
        "on_manual, cron, on_connection, FormPublisher",
        "Schedules and saved-connection events. Registering a trigger doesn't fire it.",
    ),
    (
        "Decisions",
        "Server SDK",
        "maivn.decisions",
        "Categorical decisions, images, matching and flows with local authorization and fallback.",
    ),
    (
        "Usage and Telemetry",
        "Server SDK",
        "session_usage, maivn.telemetry",
        "Usage receipts and metadata listeners, with optional OpenTelemetry.",
    ),
    (
        "Project administration",
        "Developer Portal / service API",
        "Service administration",
        "Billing and connection setup have no client.billing or client.connections facade.",
    ),
)


def _coverage_html():
    rows = "".join(
        "<tr>" + "".join("<td>" + escape_html(value) + "</td>" for value in row) + "</tr>"
        for row in CAPABILITIES
    )
    return (
        "<p>The connector includes controls for chat and agent activity. Configure the rest of "
        "the agent on the server. For SDK features without a panel, the browser can call only "
        "the actions you authorize.</p>"
        "<table><caption>What the mAIvn SDK can do, and where it fits</caption><thead><tr>"
        '<th scope="col">Capability</th><th scope="col">Integration</th>'
        '<th scope="col">Entry point</th><th scope="col">What it covers</th>'
        "</tr></thead><tbody>" + rows + "</tbody></table>"
        "<p>The recipes below go in your app's Server Modules, after the connector is configured. "
        "Loading the recipes registers the actions. The first service call happens when someone "
        "runs an action. Those calls can cost money, so set your own usage limits.</p>"
        "<p>The operator recipes use the Users email column and one App Secret, "
        "<code>MAIVN_ADMIN_EMAIL</code>, which gives a single operator access to the whole "
        "project. They need no extra tables. For actions customers use, check ownership and "
        "tenant for every ID they send. A project API key or a signed-in user is not that "
        "check.</p>"
        "<p>The SDK Client has no public close method. If you stop reading a stream early, "
        "close it with <code>contextlib.closing</code> (<code>aclosing</code> for async "
        "streams). That doesn't cancel a detached job. Call <code>client.jobs.cancel</code> for "
        "that. Serving sessions work as async context managers and have <code>stop()</code>. "
        "Run long-lived workers in a process you control.</p>"
    )


SECTIONS = [
    ("sdk-capabilities", "Choose the right integration", _coverage_html(), None),
    (
        "sdk-knowledge",
        "Search customer knowledge",
        """<p>The action works out which customer is asking from the signed-in Anvil user. Use
that same fixed ID when you store the customer's knowledge and when you run their agent. It
returns names and IDs, never the content it found. Uploading and attaching resources, and writing
skills, go through the same server objects. From a form, call
<code>MaivnClient().call("knowledge.search", query="renewal")</code>.</p>""",
        "capability_knowledge",
    ),
    (
        "sdk-artifacts",
        "Return an ordinary artifact as Anvil Media",
        """<p>The operator picks one exact revision of an ordinary artifact. The action downloads
it, checks the bytes and hands back Anvil Media. No signed link is ever published. Artifacts kept
private in a vault use <code>client.private_artifacts</code> instead, which has its own proof and
custody steps.</p>""",
        "capability_artifacts",
    ),
    (
        "sdk-jobs",
        "Start, inspect and cancel a bounded job",
        """<p>Point the job at a registered agent version and give each request a key that stays
the same when you retry it. The limits below are only an example. A detached job can't run tools
that live in your SDK code, and closing the browser doesn't stop it. If people need to come back
to a job later, store its ID in your app, along with who may see it.</p>""",
        "capability_jobs",
    ),
    (
        "sdk-threads",
        "Inspect, replay and revise a thread",
        """<p>Thread and checkpoint IDs come from the service's run history. They aren't the
sequence numbers in the connector's tables. Revising a thread starts a new branch of the run,
which can cost money. The example reuses the registered support agent so its tools and resources
stay the same. Replay here returns only metadata. For a full replay on screen, stream it through
a background task and the connector's event adapter.</p>""",
        "capability_threads",
    ),
    (
        "sdk-triggers",
        "Register a trigger for a deployed agent",
        """<p>A trigger points at an agent version that already exists. Registering it doesn't
host your Python tools or start the agent, so keep that agent's worker or webhook running. The
SDK can also fire triggers on a cron, an interval or a set time, or from a webhook or a saved
connection. A trigger object has methods for its lifecycle and history, and to fire or replay
it. Offer your users only the ones they're allowed to use.</p>""",
        "capability_triggers",
    ),
    (
        "sdk-connections",
        "Publish selected form fields from the server",
        """<p>Set up a saved Form connection in the Developer Portal or through the service API,
then add the three App Secrets named in the example. The form ID has to match the form your
trigger listens for. The publisher signs the fields you choose on the server. An accepted receipt
means mAIvn took the delivery, not that the agent has finished. Database, file, email and other
outside sources each need their own connection, set up where they can run.</p>""",
        "capability_connections",
    ),
]


def render_recipe(key):
    return '<pre class="maivn-code"><code>' + escape_html(EXAMPLES[key]) + "</code></pre>"


def render_capabilities():
    return "".join(
        '<section id="'
        + escape_html(key)
        + '"><h2>'
        + escape_html(title)
        + "</h2>"
        + body
        + (render_recipe(recipe) if recipe else "")
        + "</section>"
        for key, title, body, recipe in SECTIONS
    )
