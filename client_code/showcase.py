# pyright: basic
"""Shared layout for the runnable examples and their source."""

from anvil.js import window

from .components.MaivnChatPanel import MaivnChatPanel
from .guide import EXAMPLES
from .highlight import code_block
from .markdown import escape_html
from .shell import PageContent

_EXAMPLE = """
<div class="maivn-example">
  <header class="maivn-page-head">
    <button type="button" class="maivn-back-link"
      onclick="anvil.call(this, 'nav', 'Home', 'home-examples')">All examples</button>
    <h1>{title}</h1>
    <p>{description}</p>
  </header>
  <div class="maivn-example-layout">
    <section class="maivn-example-preview" aria-labelledby="example-preview-title">
      <header class="maivn-demo-heading">
        <img src="_/theme/maivn-brain-v2-light.svg" alt="" width="22" height="22">
        <h2 id="example-preview-title">Try it here</h2>
        <span class="maivn-simulation">Simulated</span>
      </header>
      <div anvil-slot="preview"></div>
    </section>
    <section class="maivn-example-source" aria-labelledby="example-source-title">
      <details class="maivn-source"{expanded}>
        <summary id="example-source-title">Python source</summary>
        <p>After setup, add the panel in your form’s <code>__init__</code> after
          <code>self.init_components()</code>. Keep the API key in a Server Module.</p>
        {client}
        {server}
      </details>
      <button type="button" class="maivn-action-link"
        onclick="anvil.call(this, 'nav', 'Docs')">Read the integration guide</button>
    </section>
  </div>
</div>
"""


def _client_source(agent_key):
    return (
        "from maivn_anvil_connector.components.MaivnChatPanel import (\n"
        "    MaivnChatPanel,\n"
        ")\n\n"
        f'chat = MaivnChatPanel(agent_key="{agent_key}")\n'
        "self.add_component(chat)"
    )


def _server_source(server):
    return EXAMPLES["configure"].strip() + "\n\n" + server.strip()


def build_example(form, agent_key, example, title, description, server, prompt):
    """Populate the page with a runnable panel and the Server Module and Form source."""
    page = PageContent(
        html=_EXAMPLE.format(
            title=escape_html(title),
            description=escape_html(description),
            expanded=" open" if getattr(window, "innerWidth", 0) >= 1040 else "",
            server=code_block(_server_source(server), side="server"),
            client=code_block(_client_source(agent_key), side="client"),
        )
    )
    panel = MaivnChatPanel(
        agent_key=agent_key,
        example=example,
        demo=True,
        show_badge=False,
        empty_title="Send the sample message",
        empty_message="Edit the text below or send it as written. The reply is simulated.",
    )
    panel.set_text(prompt)
    page.add_component(panel, slot="preview")
    form.add_component(page)
    form.mount_assistant(
        "Example: " + title,
        (
            "How do I build this with my own agent?",
            "Explain the source for this example.",
            "What should I check before going live?",
        ),
    )
