# pyright: basic
"""In-app connector guide. Examples are Python source, escaped when rendered."""

from .capabilities import EXAMPLES as CAPABILITY_EXAMPLES
from .capabilities import SECTIONS as CAPABILITY_SECTIONS
from .highlight import code_block
from .styles import WHITE_LABEL_VARIABLES

EXAMPLES = {
    "workflow": """from maivn_anvil_connector.components.MaivnRunPanel import MaivnRunPanel

class RenewalReport(RenewalReportTemplate):
    def __init__(self, **properties):
        self.init_components(**properties)
        self.run = MaivnRunPanel(agent_key="renewals", title="Renewal report")
        self.run.set_event_handler("finished", self.report_ready)
        self.run.set_event_handler("failed", self.report_failed)
        self.add_component(self.run)

    def run_button_click(self, **event_args):
        # Instructions plus structured input; the agent receives the data as JSON.
        self.run.start("Rank the accounts most likely to renew.",
                       data={"quarter": self.quarter_dropdown.selected_value})

    def report_ready(self, result=None, files=None, **event_args):
        self.accounts_grid.items = result["accounts"]

    def report_failed(self, message="", next="", **event_args):
        Notification(message + " " + next).show()
""",
    "components": """from maivn_anvil_connector.components.Composer import Composer
from maivn_anvil_connector.components.MessageList import MessageList
from maivn_anvil_connector.components.InterruptPrompt import InterruptPrompt
from maivn_anvil_connector.components.ActivityFeed import ActivityFeed
from maivn_anvil_connector.components.PromptSuggestions import PromptSuggestions

# Inside your Form's __init__, after init_components:
messages = MessageList(empty_title="How can we help?")
composer = Composer(placeholder="Ask your agent...", allow_attachments=True)
activity = ActivityFeed(expanded=False)
suggestions = PromptSuggestions(suggestions=["Summarize my notes", "Show the next steps"])

def choose_prompt(text, **event_args):
    composer.text = text  # Fills the draft; the person decides when to send.

suggestions.set_event_handler("suggestion", choose_prompt)

def send(text, attachments, **event_args):
    messages.add_user(text, attachments)
    composer.reset()
    # Connect to MaivnSession (next section), or use MaivnChatPanel
    # to wire streaming, cancellation and interrupt responses automatically.

composer.set_event_handler("send", send)
for component in (messages, activity, suggestions, composer):
    self.add_component(component)

approval = InterruptPrompt(spec={
    "prompt": "Approve the next step?", "input_type": "boolean",
})
approval.set_event_handler("answer", lambda value, **e: print(value))
""",
    "published_events": """\
from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel

panel = MaivnChatPanel(agent_key="support")

def handle_event(event, **event_args):
    # Original SDK identity stays available alongside the chat-friendly kind.
    print(event.source_type, event.event_id, event.actor)
    if event.enrichment:
        print(event.enrichment["phase"], event.enrichment["message"])
        print(event.enrichment.get("memory", {}))
    if event.tool:
        print(event.tool.get("name"), event.data.get("progress"))

panel.set_event_handler("event", handle_event)
self.add_component(panel)
# Custom interfaces can subscribe with session.on("*", handle_event).
# The event contains published display data, not private SDK internals.
""",
    "configure": """# In your host app's Server Module, before registering agents:
import anvil.secrets
from maivn_anvil_connector import config

config.configure(api_key=anvil.secrets.get_secret("MAIVN_API_KEY"))
# Read the secret in YOUR app. The dependency never lends its showcase key.
""",
    "interrupt_example": """import anvil.users
from maivn import depends_on_interrupt
from maivn_anvil_connector import gateway
from maivn_anvil_connector.interrupts import make_anvil_interrupt_handler

def can_use_agent():
    return anvil.users.get_user() is not None

agent = gateway.create_agent("approval", authorize=can_use_agent,
                             interrupt_mode="local")

@agent.toolify(description="Preview an action after approval")
@depends_on_interrupt(
    arg_name="approved",
    input_handler=make_anvil_interrupt_handler(input_type="boolean"),
    prompt="Approve the preview?", input_type="boolean",
)
def preview_action(approved):
    if str(approved).lower() not in ("yes", "true", "1"):
        return "Declined. No action was taken."
    return "Approved. This is a preview; no action was taken."
""",
    "ask_setup": """import anvil.users
from maivn_anvil_connector import config, docs_assistant, registry

def can_ask():
    user = anvil.users.get_user()
    return user is not None  # Add your own daily limit here.

assistant = docs_assistant.DocsAssistant(api_key=config.resolve_api_key())
# Choose a cap for your model and budget. The example amount can refuse a run.
registry.register_agent("ask_maivn_docs", assistant, authorize=can_ask,
                        cancel=assistant.cancel, max_expense_usd="0.50")  # Cap on any one answer
""",
    "ask_panel": """from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel

self.add_component(MaivnChatPanel(agent_key="ask_maivn_docs",
                                  empty_title="Ask about mAIvn"))
""",
    "register": """import anvil.users
from maivn_anvil_connector import gateway

def can_use_agents():
    user = anvil.users.get_user()
    return user is not None and user["can_use_agents"] is True

support = gateway.create_agent(
    "support", system_prompt="Help the user clearly and concisely.",
    authorize=can_use_agents, max_expense_usd="0.50",
)
researcher = gateway.create_agent(
    "researcher", system_prompt="Research the topic.", authorize=can_use_agents,
    max_expense_usd="0.50",
)
writer = gateway.create_agent(
    "writer", system_prompt="Summarize the findings.", authorize=can_use_agents,
    max_expense_usd="0.50",
)
gateway.create_swarm("research", agents=[researcher, writer],
                     authorize=can_use_agents, max_expense_usd="0.50")
""",
    "panel": """from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel

self.chat = MaivnChatPanel(agent_key="support")
self.add_component(self.chat)
# To stop from a separate button handler, call self.chat.cancel() there.
""",
    "native_tool": """from anvil.tables import app_tables
from maivn_anvil_connector import gateway

# Use the support agent from the registration example in your server module.
# Add your own user/tenant restrictions to this query.
@support.toolify(description="Count records visible to this agent")
@gateway.on_anvil_server
def count_records():
    return len(list(app_tables.records.search()))

# Return plain values, not lazy Data Table iterators or Row objects.
""",
    "action_server": """import anvil.users
from anvil.tables import app_tables
from maivn_anvil_connector import gateway

# resource_access is a server-only table in the host app, with user and
# resource_id columns. Maintain its rows using your own trusted admin flow.
def can_view_resource(resource_id):
    user = anvil.users.get_user()
    return user is not None and app_tables.resource_access.get(
        user=user, resource_id=resource_id
    ) is not None

def resource_name(resource_id):
    client = gateway.get_client()
    resource = client.resources.get(resource_id)
    return {"name": resource.name}

gateway.register_action("resource_name", resource_name, authorize=can_view_resource)
""",
    "action_client": """from maivn_anvil_connector.client import MaivnClient

client = MaivnClient()
readiness = client.status()
print(readiness["issues"])
result = client.call("resource_name", resource_id="YOUR_RESOURCE_ID")
print(result["name"])
""",
    "session": """import anvil.server
from anvil import Timer
from maivn_anvil_connector.session import MaivnSession

session = MaivnSession("support", call=anvil.server.call)
session.on("*", lambda event: print(event.kind, event.text))
messages = [{"role": "user", "content": "Hello"}]
session.start(messages)
timer = Timer(interval=session.next_interval)
def tick(**event_args):
    interval = session.pump_once()
    timer.interval = 0 if session.is_done else interval
timer.set_event_handler("tick", tick)
self.add_component(timer)
# After completion, append the assistant reply and next user message to messages,
# then call session.start(messages) again to continue this session.
# session.cancel() requests cancellation; stop your timer as well.
""",
    "attachments": """from maivn_anvil_connector.attachments import media_list_to_attachments
from maivn.messages import HumanMessage

def make_message(files):
    attachments = media_list_to_attachments(files)  # Anvil Media objects
    return HumanMessage(content="Describe these files", attachments=attachments)
""",
    "sdk": """from maivn_anvil_connector import gateway

client = gateway.get_client()
resources = client.resources.list()
skills = client.memory.skills.list(query="renewal", limit=4)
insights = client.memory.insights.list(query="renewal", limit=4)
# Replace with an artifact ID your user is authorized to access.
artifact = client.artifacts.get("YOUR_ARTIFACT_ID")
""",
    "jobs": """from maivn import HostedJobOptions, RunOptions
from maivn_contracts.scenarios import ScenarioAgentBinding
from maivn_anvil_connector import gateway

client = gateway.get_client()
job = client.jobs.start(
    ["Summarize the supplied notes."],
    job=HostedJobOptions(
        idempotency_key="YOUR_UNIQUE_REQUEST_KEY", max_steps=4,
        max_duration_seconds=30,
        registered_agent=ScenarioAgentBinding(agent_id="YOUR_AGENT_ID", version=1),
    ),
    options=RunOptions(max_expense_usd="0.50"),
)
status = client.jobs.get(job.session_id)
# client.jobs.cancel(job.session_id)  # only when cancellation is intended
""",
    "triggers": """from maivn import Agent
from maivn_anvil_connector import gateway

scope = Agent(name="trigger-source", client=gateway.get_client())
trigger = (scope.on_manual().key("example-trigger")
           .target("YOUR_REGISTERED_AGENT_ID", version=1)
           .invoke(["Handle the supplied event."]))
# trigger.fire({"subject": "Example"})  # starts work when explicitly called
""",
}
EXAMPLES.update(CAPABILITY_EXAMPLES)

SETUP_STEPS = """<p>Check the <a href="https://github.com/mAIvn-developer/maivn-anvil-connector">connector
 repository</a> for <code>server_code/gateway.py</code> and <code>client_code/guide.py</code>.
 If either is missing, use a matching release or a publisher's dependency token.</p>
<ol>
<li>From the Anvil Start Page, choose <strong>Clone from GitHub</strong> and enter
 <code>https://github.com/mAIvn-developer/maivn-anvil-connector.git</code>.</li>
<li>In your app, select the copy in <strong>Settings &gt; Dependencies &gt; My Apps</strong>.
 Import it as <code>maivn_anvil_connector</code>.</li>
<li>Use Python 3.11 or newer, install <code>maivn==3.3.0</code> on the server and enable
 background tasks.</li>
<li>Enable Data Tables, Secrets and Users. Create <code>maivn_events</code> and
 <code>maivn_io</code> with no client access and full server access.</li>
<li>Add a boolean <code>can_use_agents</code> column to Users. Only a trusted admin or server
 should set it to true for authorized users.</li>
<li>Save <code>MAIVN_API_KEY</code> in your app's Secrets. Call <code>config.configure()</code>
 in a Server Module before registering agents.</li></ol>"""

_SECTIONS = [
    (
        "setup",
        "Set up the app",
        """<p>The examples on this site are simulations. They call no model and need no key.
Real runs use your account, and they can cost money.</p>"""
        + SETUP_STEPS
        + """<p>When you publish your copy, select that published version. If you have a
 dependency token, use <strong>Third Party</strong> instead of cloning.
 Check your plan's background task time limit. <code>maivn-tools==3.1.0</code> is optional.</p>
<p>For the local App Server, put the connector in a folder named
 <code>maivn_anvil_connector</code> beside your app. Map the dependency ID to that folder.</p>
<p>See <a href="https://anvil.works/docs/workflows/version-control/git">Clone from GitHub</a>
 and <a href="https://anvil.works/docs/deployment/dependencies">Anvil app dependencies</a>.
 Add the tables in Data or review the schema if Anvil offers to migrate it.</p>
<p><strong>maivn_events:</strong> session_id (text), seq (number), kind (text), payload
 (simple object), created (date/time).<br><strong>maivn_io:</strong> session_id, interrupt_id,
 prompt, input_type, response and status (text), choices (simple object),
 is_private (boolean).</p>""",
        "configure",
    ),
    (
        "agents",
        "Register agents and swarms",
        """<p>Put this in a server module that loads after calling <code>config.configure()</code>
and before any session starts. The gateway registers each key against your API key and wires up
cancellation and agent questions for you.</p>
<p>Already have an Agent or Swarm? Call <code>config.resolve_api_key()</code> for the key, then
<code>registry.register_agent(key, agent, authorize=callback)</code>. Registrations are open to
anyone by default, so pass <code>authorize=</code> for every key a browser can reach. The example
checks a <code>can_use_agents</code> column on Users in the consuming app. Use the callback
to enforce your user and tenant rules.</p>
<p>Set a per-run spending limit when you register an agent. Pass a dollar amount as a string,
for example <code>max_expense_usd="0.50"</code>. Before each model call, the platform
reserves the maximum cost of the input window and response. The reserve depends on the model
and can exceed the example limit even for a short question. If you see
<code>request_budget_exhausted</code>, check the model and the remaining run budget before
retrying. Choose a model and limit that fit your budget.</p>""",
        "register",
    ),
    (
        "panel",
        "Add the chat panel",
        """<p>Add this to a form method. The panel sends each message, streams the reply and
remembers the conversation for the next turn. <code>cancel()</code> stops the current run.
It brings its own styles, so it looks right in any app. This site passes
<code>demo=True</code>. Leave that out to talk to your registered agent.</p>
<p>Use <strong>Raw</strong> to read the Markdown behind a reply. For structured results,
<strong>Raw JSON</strong> switches just the data between a tree and JSON. Open a reply's run
details to see the activity the agent shared. <strong>Trace</strong> lists events in order
and <strong>Scope</strong> groups them by agent.</p>""",
        "panel",
    ),
    (
        "components",
        "Reusable native components",
        """<p>Once the dependency is added, pick a component from the Toolbox or import it in
Python. Each one brings its own styles, so it works in an app with no mAIvn theme. Where your app
has the shared mAIvn color tokens, the components use them. Otherwise they fall back to a light
theme. Every color, border and font can be yours: see <a href="#white-label">Match your
brand</a>.</p>
<ul><li><strong>MaivnChatPanel.</strong> Set <code>agent_key</code>,
<code>allow_attachments</code>, <code>show_badge</code>, <code>empty_title</code> and
<code>empty_message</code> in the designer. Its <code>event</code> event hands you every event
the run publishes. The connection can't change once a session starts, so make a new panel to
switch agents.</li>
<li><strong>Composer.</strong> The message box. <code>text</code>, <code>placeholder</code>
and <code>allow_attachments</code> are editable. <code>send</code> gives you the text and any
Anvil Media files, and <code>stop</code> asks to cancel. Call <code>set_busy(True)</code> while
work runs and <code>set_busy(False)</code> after. When the agent asks something, call
<code>ask(spec)</code> and the box turns into the answer, as in mAIvn Studio. Choices show as
numbered rows. Use the arrow keys or a number to pick one. For a JSON answer, Enter
adds a line and Ctrl+Enter or ⌘+Enter submits. Text answers go in the same field. The
<code>answer</code> event gives you the value. Call <code>clear_question()</code> after it.
The chat panel already does all of this.</li>
<li><strong>MessageList.</strong> The transcript on its own. It holds user turns and
streaming replies, and it renders errors and structured results too. Its empty-state text is
editable.</li>
<li><strong>InterruptPrompt.</strong> A question as its own card. Give <code>spec</code> a
prompt, an input_type and, if you like, choices. Its <code>answer</code> event gives you what
the person picked or typed. Yes/no answers come back as <code>yes</code> or <code>no</code>,
and nothing is picked in advance.</li>
<li><strong>ActivityFeed.</strong> Call <code>add_event(event)</code> for each event and
<code>reset()</code> to start a new timeline. <code>expanded</code> opens or closes it. It keeps
the latest 100 events on screen. Your handler still gets every one.</li>
<li><strong>PoweredByBadge.</strong> The official partner artwork, bundled, so your app needs
no theme files for it. <code>theme</code> is <code>light</code> or <code>dark</code>. The chat
panel shows the light badge unless you set <code>show_badge=False</code>.</li></ul>
<p>Smaller pieces, for interfaces you assemble yourself:</p>
<ul><li><strong>PromptSuggestions.</strong> Give it a list of strings in
<code>suggestions</code>. Its <code>suggestion</code> event hands you the chosen
<code>text</code>, usually to put in the message box.</li>
<li><strong>SourceList.</strong> Each entry in <code>sources</code> has a title, and can add
a description and a URL.
Its <code>source</code> event hands you the one picked.</li>
<li><strong>RunStatus.</strong> Shows a run's <code>status</code> and <code>detail</code>. Update
both as the run moves from running to waiting to done.</li>
<li><strong>UsageSummary.</strong> Shows the token counts and cost you pass in
<code>usage</code>, for example
<code>client.session_usage(session_id).model_dump(mode="json")</code>
returned by an authorized server action. Counts that aren't complete or settled yet are labelled
as such.</li>
<li><strong>StructuredResult.</strong> Shows a finished run's <code>result</code> as the same tree
the chat panel uses.</li>
<li><strong>SetupStatus.</strong> Shows <code>MaivnClient().status()</code>. Its
<code>refresh</code> event is your cue to fetch a fresh status.</li>
<li><strong>ExampleCards.</strong> Opens the three demos on this site. Set
<code>open_examples=False</code> and handle <code>select</code> to route somewhere else.</li></ul>
<p>Every control sits in the Toolbox under <strong>mAIvn</strong>.</p>
<p>Each event also has an older alias (<code>x-send</code>, <code>x-stop</code>,
<code>x-answer</code>). Handle one or the other for an action, never both. On their own the
controls only draw the interface. Wire them to a session, or to your own server calls.</p>
<button class="maivn-action-link" onclick="anvil.call(this, 'nav', 'ComponentGallery')">
Try the component previews</button>""",
        "components",
    ),
    (
        "workflows",
        "Agent workflows without a chat",
        """<p>Start a run from a button, a form or a timer. People can follow the run and answer
questions as they come up. You can display the result in your own components. Choose how much
of the interface to build yourself.</p>
<ul><li><strong>MaivnRunPanel</strong> shows one run, no chat. You see its status and time,
the agent's plan and tool calls, and any question it asks (with the same answer box as the chat
panel). Then the result, any files and the run details. Call
<code>start(instruction, data=..., attachments=...)</code>. <code>data</code> reaches the agent
as JSON. It raises <code>started</code>, <code>question</code>, <code>finished</code>
(with <code>text</code>, <code>result</code>, <code>files</code> and <code>details</code>),
<code>failed</code> (with <code>message</code>, <code>next</code> and <code>code</code>) and
<code>event</code>. <code>cancel()</code> stops the run. <code>retry()</code> runs the same input
again.</li>
<li><strong>MaivnSession</strong> runs an agent with no interface at all. Subscribe to the events
you care about and draw them however you like. See <a href="#events">Build a custom event
UI</a>.</li>
<li><strong>Server-only work</strong> needs no browser. Start runs from server functions or
background tasks, schedule them as <a href="#jobs">jobs</a>, or fire them from
<a href="#triggers">triggers</a>.</li></ul>
<p>Register the agent on the server as in <a href="#agents">Register agents and swarms</a>.
If your app needs typed fields back, give the agent a structured output.</p>
<button class="maivn-action-link" onclick="anvil.call(this, 'nav', 'ComponentGallery')">
Try a workflow run on the Components page</button>""",
        "workflow",
    ),
    (
        "white-label",
        "Match your brand",
        """<p>To match the components to your app, set CSS variables for colors, borders, corners
and fonts. The components check those variables first, so you never override their selectors.
Put the variables in your app's <code>theme.css</code> (under Assets). On
<code>:root</code> they cover the whole app. On a container they cover only the components
inside it. Anything you leave out keeps its default.</p>
<div class="maivn-code-block"><div class="maivn-code-toolbar">
<span class="maivn-code-language">CSS</span></div>
<pre class="maivn-code"><code>:root {
  --maivn-font: "Your Font", system-ui, sans-serif;
  --maivn-color-surface: #ffffff;
  --maivn-color-text: #1b1b1f;
  --maivn-color-border: #d9d9e3;
  --maivn-color-accent: #5b2be0;
  --maivn-color-on-accent: #ffffff;
  --maivn-color-link: #5b2be0;
  --maivn-radius: 6px;
  --maivn-border-width: 2px;
}</code></pre></div>
<p>To remove the mAIvn mark, set <code>show_badge=False</code> on the chat panel. Wording is
yours too: <code>empty_title</code>, <code>empty_message</code> and the composer's
<code>placeholder</code> are designer properties.</p>
<table><caption>Variables you can set</caption>
<thead><tr><th scope="col">Variable</th><th scope="col">What it changes</th></tr></thead>
<tbody>"""
        + "".join(
            "<tr><td><code>" + name + "</code></td><td>" + description + "</td></tr>"
            for name, description in WHITE_LABEL_VARIABLES
        )
        + "</tbody></table>",
        None,
    ),
    (
        "published-events",
        "Events and enrichments",
        """<p>The connector passes the SDK's events to Anvil through its EventBridge. Each one
arrives as a simple, chat-friendly kind, and it keeps the original type, ID, time, actor and
which session or parent it came from. Memory, privacy and re-evaluation steps come with a short
summary and their counts. Tools, hooks, child agents, files and lifecycle steps keep their public
descriptions.</p>
<p>Listen on the panel's <code>event</code> event. For your own interface, use
<code>MaivnSession.on("*", handler)</code>. To listen for an original SDK type, use
<code>session.on_source("status_message_chunk", handler)</code>. Source listeners hear child
agents too: <code>session.on("final", handler)</code> gets only the main answer, and
<code>on_source("final", handler)</code> gets both.</p>
<p>Besides kind, seq, text, result and payload, each event carries <code>data</code>,
<code>source</code>, <code>source_type</code>, <code>event_id</code>, <code>timestamp</code>,
<code>actor</code>, <code>scope</code>, <code>tool</code>, <code>assignment</code>,
<code>enrichment</code> and <code>replace_content</code>. When text packets are merged, the
originals stay in <code>sources</code>. If <code>replace_content</code> is set, replace the text
you're showing instead of adding to it. That happens when the agent re-evaluates.</p>
<p>Some things never reach the browser: private tool inputs and results, recalled memory,
internal prompts and reasoning. When your interface needs one of those results, fetch it with the
server SDK and expose it through an authorized action. What your app shows of its own output and
of structured results is still yours to control. Child agents' output stays apart from the main
answer.</p>
""",
        "published_events",
    ),
    (
        "native-tools",
        "Run tools that use Anvil services",
        """<p>The SDK runs tools on worker threads, but Data Tables and other Anvil services only
work on Anvil's own server thread. Put <code>@gateway.on_anvil_server</code> directly above a
synchronous tool function, under <code>@agent.toolify()</code>, and the connector runs that tool
back on the background task's thread. Turn query results into plain values there before you
return them. The built-in question handler works the same way.</p>
<p>Check access inside every tool. A record ID the model hands you proves nothing about who may
see it.</p>""",
        "native_tool",
    ),
    (
        "actions",
        "Authorize browser actions",
        """<p>The browser can only call actions you register. Before each call, your
authorization callback runs with the same arguments as the handler. The example assumes a
server-only <code>resource_access</code> table (user and resource_id columns) that a trusted
admin fills in. Add the tenant and ownership checks your app needs.</p>
<p>Whatever an action returns, the browser sees. So return only what that person may see. SDK
objects are turned into plain data on the way out, but that doesn't make internals or secrets
safe to send.</p>""",
        "action_server",
    ),
    (
        "client",
        "Call actions and check readiness",
        """<p>Use this in a form. The readiness check looks at the installed SDK, the Python
version and whether your API key is set. It never shows the key and never calls mAIvn, so a pass
doesn't prove the key works or that a background task can start.</p>""",
        "action_client",
    ),
    (
        "events",
        "Build a custom event UI",
        """<p>Building your own form? Use <code>MaivnSession</code>. Register a handler per
kind, or <code>*</code> for every event. Each event has <code>kind</code>, <code>seq</code>,
<code>text</code>, <code>result</code> and <code>payload</code>. Show only the fields you have
approved for the browser.</p>
<p>Stop the timer when a run fails, not just when it finishes, and offer a retry. Starting the
same session again picks it up where it was. After a cancel, starting again opens a fresh session
that keeps the conversation so far. The example is part of a form method.</p>""",
        "session",
    ),
    (
        "interrupts",
        "Approval and input",
        """<p>When a tool should wait for a person, register the agent with
<code>interrupt_mode="local"</code> and attach an Anvil input handler, as shown. The panel asks
the question and sends back the answer. An approval doesn't show the person was allowed to give
it, so check their access separately. This example only previews the flow.</p>
<p>Questions the platform asks use the default remote mode, and the gateway connects them for
you. Whatever the agent asks, the message box turns into the right control. Approve or deny. Yes
or no. One choice with its descriptions, or several. An "Other" answer when the agent allows one.
A form for an object, a number, JSON, or a private answer that is never shown. Follow-up
questions keep their heading and explanation.</p>
<p>For local questions, pass <code>options</code>, <code>header</code>,
<code>explanation</code>, <code>multi_select</code> or a whole <code>response_schema</code> to
<code>make_anvil_interrupt_handler</code>. The server checks supported schema constraints before
the SDK sees the answer, including nested field types, choices and limits. You can try every kind
on the Components page. The demo approval there is simulated.</p>""",
        "interrupt_example",
    ),
    (
        "media",
        "Files and structured results",
        """<p>The panel takes Anvil Media files and the connector converts them for the SDK on
the server. In your own server code, use the helper below. Check each file's size, type and who
sent it before you process it.</p>
<p>When the agent returns a structured result, it arrives in the final event's
<code>result</code> and the panel shows it. Validate it, and pass on only the fields that person
may see, before you use it anywhere else.</p>""",
        "attachments",
    ),
    (
        "sdk",
        "Use the server SDK",
        """<p><code>gateway.get_client()</code> gives you the full SDK client on the server. It
is not a proxy the browser can call. The example reads resources and memory, then fetches a
file. Check
access before any of it goes back to the browser. SDK calls go to the mAIvn service and can cost
money.</p>
<p>The client has no close method and isn't a context manager, because each call opens and
closes its own connection. Agents and swarms do have <code>close()</code> (SDK 3.0): it shuts
down their MCP servers and any client they created themselves.</p>""",
        "sdk",
    ),
    (
        "jobs",
        "Jobs and triggers",
        """<p>A hosted job needs a registered agent and limits you set yourself. Give each
request its own idempotency key, so a retry can't start the job twice. Checking and cancelling
a job happen on the server. Runs through the connector are still bound by Anvil's background-task
limits.</p>""",
        "jobs",
    ),
    (
        "triggers",
        "Register a manual trigger",
        """<p>This server call creates a trigger for a registered agent, or updates the one
that's there. Registering and firing a trigger both act on the real service. Run this
example in a Server Module. Use a server-only SDK scope and authorize the operator before
calling it from any request handler.</p>""",
        "triggers",
    ),
    (
        "privacy",
        "Private data and storage",
        """<p>Secrets, private values and privileged SDK calls stay on the server. The events the
connector sends are shaped for the browser. What your own actions return is up to you.</p>
<p>For private values the SDK can keep, use <code>LocalVaultConfig</code> with a server directory
that lasts and a callback that returns a 32-byte secret key. Anvil's temporary files don't last,
so they can't hold a vault. Use real storage and key management, or turn private-data storage
off. A local file may be gone after any restart or deploy.</p>
<p>The showcase stores session credentials, conversation events and outputs in server-only
tables. On subsequent use, it cleans up eligible sessions that have been inactive for at least
24 hours. Consumer apps set their own retention policy. When a session is inactive and its
downloads are no longer needed, call <code>tables.delete_session(session_id)</code> from trusted
server code to remove its connector rows.</p>""",
        None,
    ),
    (
        "deploy",
        "Deploy and troubleshoot",
        """<p>Publish a version of the dependency and pick that version in your app. After an
update, go down the list: dependency version, server packages, Python version, table columns and
permissions, the secret, registered keys, Users permissions and your background-task plan. Then
run one real conversation and cancel one, in the environment you're shipping to.</p>
<ul><li><strong>Not ready.</strong> Read <code>MaivnClient().status()["issues"]</code>. It names
the missing package or secret.</li>
<li><strong>Unknown agent.</strong> The registration module didn't load before the run, or the agent
key doesn't match.</li>
<li><strong>Action unavailable.</strong> Check it's registered, the user is signed in, and the
authorization callback gets the arguments and data it expects.</li>
<li><strong>A run fails or hangs.</strong> Check table access, the key, the network, whether a
background task can start and its time limit. Connector run errors log a safe category and
correlation ID.</li>
<li><strong>A file or result is missing.</strong> Check the file's type and size, whether the model
accepts it, and which fields you return to the browser.</li></ul>""",
        None,
    ),
    (
        "ask",
        "Set up Ask mAIvn",
        """<p>Ask mAIvn answers from this guide and a bundled copy of the official mAIvn docs,
and links every answer to the pages it used. You can add it to your own app. It runs on your
<code>MAIVN_API_KEY</code>, so each answer is billed to your account.</p>
<p>Register it in a Server Module that Anvil loads at startup, after calling
<code>config.configure()</code>. <code>can_ask</code> runs before each question. The example
checks sign-in, so add your own daily limit there before opening it to users.</p>"""
        + code_block(EXAMPLES["ask_setup"], side="server")
        + """<p>This demo site has usage limits of its own. They don't carry over to your app. The
bundled docs are a snapshot, so a newer connector version brings newer ones. Check an answer's
links before you rely on it.</p>
<p>Then put a chat panel on any form, with the same key:</p>""",
        "ask_panel",
    ),
] + list(CAPABILITY_SECTIONS)


# The sidebar and the page follow the same order: what someone needs first, first.
GROUPS = (
    ("Get started", ("setup", "agents", "panel")),
    (
        "Build your interface",
        ("components", "workflows", "white-label", "published-events", "events"),
    ),
    ("Agents in your app", ("interrupts", "media", "native-tools", "actions", "client", "privacy")),
    (
        "Server SDK",
        (
            "sdk",
            "jobs",
            "triggers",
            "sdk-capabilities",
            "sdk-knowledge",
            "sdk-artifacts",
            "sdk-jobs",
            "sdk-threads",
            "sdk-triggers",
            "sdk-connections",
        ),
    ),
    ("Ship it", ("deploy", "ask")),
)


# Shorter names for the sidebar, where long titles wrap and slow scanning down.
NAV_LABELS = {
    "native-tools": "Tools that use Anvil services",
    "published-events": "Events and enrichments",
    "client": "Call actions, check readiness",
    "sdk-capabilities": "Choose an integration",
    "sdk-artifacts": "Return files as Anvil Media",
    "sdk-jobs": "Run a bounded job",
    "sdk-threads": "Replay and revise threads",
    "sdk-triggers": "Trigger a deployed agent",
    "sdk-connections": "Publish form fields",
}

_CHEVRON = (
    '<svg class="maivn-guide-chevron" viewBox="0 0 24 24" width="14" height="14" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
    '<path d="m9 18 6-6-6-6"/></svg>'
)


def section_title(title):
    """A section's display title. Titles no longer carry list numbers; any that does loses it."""
    head, dot, rest = title.partition(". ")
    return rest if dot and head.isdigit() else title


def ordered_sections():
    """Every section once, in group order; any section not in a group comes last."""
    by_key = {section[0]: section for section in _SECTIONS}
    grouped = []
    for name, keys in GROUPS:
        grouped.append((name, [by_key[key] for key in keys if key in by_key]))
    placed = {key for _, keys in GROUPS for key in keys}
    rest = [section for section in _SECTIONS if section[0] not in placed]
    if rest:
        grouped.append(("More", rest))
    return grouped


# Filtering hides topics that do not match, and any group left with none.
_SEARCH = (
    'oninput="var q=this.value.toLowerCase().trim();var found=0;'
    "var nav=this.closest('aside').querySelector('nav');"
    "nav.querySelectorAll('a').forEach(a=&gt;{a.hidden=!a.textContent.toLowerCase().includes(q);"
    "if(!a.hidden)found++});"
    "nav.querySelectorAll('.maivn-guide-group').forEach(g=&gt;{"
    "g.hidden=!g.querySelector('a:not([hidden])');if(q)g.open=true});"
    "this.closest('aside').querySelector('[role=status]').hidden=found&gt;0\""
)


def render_guide():
    groups = ordered_sections()
    nav = "".join(
        '<details class="maivn-guide-group" open><summary>'
        + _CHEVRON
        + "<span>"
        + name
        + '</span><span class="maivn-guide-count">'
        + str(len(items))
        + "</span></summary>"
        + "".join(
            f'<a href="#{key}">{NAV_LABELS.get(key) or section_title(title)}</a>'
            for key, title, _, _ in items
        )
        + "</details>"
        for name, items in groups
    )
    parts = [
        '<div class="maivn-guide-layout"><aside class="maivn-guide-sidebar" '
        """onkeydown="if(event.key==='Escape'){const b=this.querySelector('button');
        if(b.offsetWidth){b.setAttribute('aria-expanded','false');b.focus()}}">""",
        '<button type="button" class="maivn-guide-toggle" aria-expanded="false" '
        """aria-controls="guide-topics" onclick="this.setAttribute('aria-expanded',
        this.getAttribute('aria-expanded')!=='true')">"""
        + _CHEVRON
        + "Browse and search topics</button>",
        '<div id="guide-topics">',
        '<div class="maivn-guide-search"><label for="guide-search">Integration guide</label>'
        '<span class="maivn-guide-hint">'
        + str(sum(len(items) for _, items in groups))
        + " topics</span>",
        '<input id="guide-search" type="search" placeholder="Find a topic" autocomplete="off" '
        + _SEARCH
        + "></div>",
        '<p class="maivn-guide-empty" role="status" hidden>No matching topic. '
        "Try another word, or ask mAIvn.</p>",
        '<nav class="maivn-guide-nav" aria-label="Guide sections" '
        """onclick="if(event.target.closest('a'))this.closest('aside')
        .querySelector('button').setAttribute('aria-expanded','false')">""" + nav + "</nav>",
        "<button class=\"maivn-guide-ask\" onclick=\"anvil.call(this, 'nav', 'AskDocs')\">"
        '<img src="_/theme/maivn-brain-v2-light.svg" alt="" width="16" height="16">'
        'Ask mAIvn for help</button></div></aside><article class="maivn-doc">',
        "<h1>Build with mAIvn in Anvil</h1>",
        '<p class="maivn-guide-lead">Set up the connector in Anvil, register an agent '
        "and add a native interface to your form.</p>",
        '<div class="maivn-guide-route"><a href="#setup">Set up the dependency</a>'
        '<a href="#agents">Register an agent</a><a href="#panel">Add your interface</a>'
        '<a href="#sdk-capabilities">Explore all capabilities</a></div>',
    ]
    for name, items in groups:
        for key, title, body, example in items:
            parts.append(
                f'<section id="{key}" data-group="{name}" tabindex="-1">'
                f"<h2>{section_title(title)}</h2>{body}"
            )
            if example:
                parts.append(code_block(EXAMPLES[example]))
            parts.append("</section>")
    parts.append("</article></div>")
    return "".join(parts)
