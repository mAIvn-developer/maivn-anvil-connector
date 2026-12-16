# pyright: basic, reportMissingModuleSource=false
"""Anvil connector landing page."""

from ..components.MaivnChatPanel import MaivnChatPanel
from ..demo import HOME_ANSWER, HOME_QUESTION
from ..shell import PageContent, PageShell
from ._anvil_designer import HomeTemplate

_PAGE = """
<div class="maivn-home">
  <section class="maivn-home-hero" aria-labelledby="home-title">
    <div class="maivn-home-intro">
      <h1 id="home-title">Build AI apps. <span>Stay in Anvil.</span></h1>
      <p>Add streaming chat, approval steps and teams of AI agents to your Anvil forms
        with a few lines of Python.</p>
      <div class="maivn-home-actions">
        <a class="maivn-action-primary" href="#home-demo"
          onclick="const field=document.querySelector('#home-demo textarea');
            if(field){event.preventDefault();field.focus({preventScroll:true});
            field.closest('#home-demo').scrollIntoView({block:'nearest'})}">Try the chat
          <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
            stroke-linejoin="round"><path d="M4 12h16m-7-7 7 7-7 7"/></svg></a>
        <button type="button" class="maivn-action-link"
          onclick="anvil.call(this, 'nav', 'Docs')">Read the guide</button>
      </div>
    </div>
    <section class="maivn-home-demo" id="home-demo" tabindex="-1" aria-labelledby="home-demo-title">
      <header class="maivn-demo-heading">
        <img src="_/theme/maivn-brain-v2-light.svg" alt="" width="22" height="22">
        <h2 id="home-demo-title">Simulated chat</h2>
        <button type="button" class="maivn-replay" onclick="anvil.call(this, 'replay')">
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 4v6h6M3 10a9 9 0 1 1 2 8"/></svg>Replay</button>
      </header>
      <div anvil-slot="demo"></div>
    </section>
  </section>
  <section class="maivn-home-examples" id="home-examples" tabindex="-1"
    aria-labelledby="examples-title">
    <div>
      <h2 id="examples-title">See the Python in action</h2>
      <p>Run a simulation alongside the code that powers it. No API key needed.</p>
    </div>
    <div class="maivn-example-list">
      <button type="button" onclick="anvil.call(this, 'nav', 'Example_BasicChat')">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Z
            M7 9h10M7 13h6"/></svg>
        <strong>Streaming chat</strong><span>Watch a response arrive as it’s written.</span>
      </button>
      <button type="button" onclick="anvil.call(this, 'nav', 'Example_InterruptApproval')">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 2 4 5v6c0 5 4 9 8 11 4-2 8-6 8-11V5ZM8.5 11.5l2.5 2.5 5-5"/></svg>
        <strong>Human approval</strong><span>Decide whether an agent can proceed.</span>
      </button>
      <button type="button" onclick="anvil.call(this, 'nav', 'Example_SwarmResearch')">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="5" r="3"/>
          <circle cx="5" cy="18" r="3"/><circle cx="19" cy="18" r="3"/>
          <path d="M12 8v3M5 15v-4h14v4"/></svg>
        <strong>Research swarm</strong><span>Follow the handoff from researcher to writer.</span>
      </button>
    </div>
  </section>
  <section class="maivn-home-capabilities" aria-labelledby="capabilities-title">
    <div>
      <h2 id="capabilities-title">Choose how to build</h2>
      <p>Start with a complete panel, or assemble an interface from the Anvil Toolbox.</p>
    </div>
    <div class="maivn-capability-list">
      <div><h3>Drop in a panel</h3><p>Chat and workflow panels handle live activity, files
        and questions while a run is in progress.</p></div>
      <div><h3>Build with individual controls</h3><p>Combine a composer, messages, activity
        and other controls with the same session API.</p></div>
      <button type="button" class="maivn-action-link"
        onclick="anvil.call(this, 'nav', 'ComponentGallery')">Browse the components</button>
    </div>
  </section>
  <section class="maivn-home-next" aria-labelledby="home-next-title">
    <div><h2 id="home-next-title">Connect your own agent</h2><p>Add the dependency,
      configure your key and register an agent in Python.</p></div>
    <div class="maivn-home-actions">
      <button type="button" class="maivn-action-primary"
        onclick="anvil.call(this, 'nav', 'Docs')">Read the integration guide</button>
      <a href="https://developer.maivn.io/signup?utm_source=anvil&amp;utm_medium=connector&amp;utm_campaign=anvil_dependency"
        target="_blank" rel="noopener noreferrer">Create a developer account</a>
    </div>
  </section>
</div>
""".strip()


class _Explore(PageContent):
    def __init__(self):
        super().__init__(html=_PAGE)
        self.panel = MaivnChatPanel(
            demo=True,
            example="home",
            allow_attachments=False,
            show_badge=False,
        )
        self.panel.load_history(
            [
                {"role": "user", "content": HOME_QUESTION},
                {"role": "assistant", "content": HOME_ANSWER},
            ]
        )
        self.add_component(self.panel, slot="demo")

    def replay(self, **event_args):
        self.panel.retry()


class Home(HomeTemplate, PageShell):
    def __init__(self, anchor=None, **properties):
        self.init_components(**properties)
        self.scroll_on_show(anchor)
        page = _Explore()
        self.panel = page.panel
        self.add_component(page)
        self.mount_assistant(
            "Explore",
            (
                "What can I build with mAIvn in Anvil?",
                "How do I connect my first agent?",
                "Should I use the chat panel or build my own interface?",
            ),
        )
