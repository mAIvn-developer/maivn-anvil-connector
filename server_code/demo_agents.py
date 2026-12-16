"""Opt-in demo agents; only the hosted showcase auto-registers them."""

from . import registry
from .config import MaivnConfigError, is_showcase, resolve_api_key


def _api_key():
    try:
        return resolve_api_key()
    except MaivnConfigError:
        print("[maivn-connector] MAIVN_API_KEY not set; demo agents not registered.")
        return None


def _build_basic_chat(api_key):
    from maivn import Agent

    return Agent(
        name="basic_chat",
        description="A friendly general-purpose assistant.",
        system_prompt=(
            "You are a concise, friendly assistant in a mAIvn demo. Keep answers short."
        ),
        api_key=api_key,
    )


def _build_interrupt_approval(api_key):
    from maivn import Agent, depends_on_interrupt

    from .interrupts import make_anvil_interrupt_handler

    agent = Agent(
        name="interrupt_approval",
        force_final_tool=True,
        description="Demonstrates a human-in-the-loop approval gate.",
        system_prompt=(
            "Invoke preview_record_change to complete every request. Its human-input "
            "dependency collects approval in the Anvil form; do not ask for approval in prose. "
            "This is a dry run and does not change or delete records."
        ),
        api_key=api_key,
    )

    @agent.toolify(
        description="Preview a record change after the visitor responds; no data is changed",
        final_tool=True,
    )
    @depends_on_interrupt(
        arg_name="approved",
        input_handler=make_anvil_interrupt_handler(input_type="boolean"),
        prompt="Approve this simulated record change?",
        input_type="boolean",
    )
    def preview_record_change(approved):
        if not approved:
            return "Not applied; the preview was declined. No record was changed."
        return "Preview approved. This is a dry run; no record was changed."

    return agent


def _build_swarm_research(api_key):
    from maivn import Agent, Swarm

    researcher = Agent(
        name="researcher",
        description="Gathers and summarizes key points.",
        system_prompt="You research a topic and list the 3 most important points.",
        api_key=api_key,
    )
    writer = Agent(
        name="writer",
        description="Turns research points into a short paragraph.",
        system_prompt="You turn bullet points into one tight paragraph.",
        api_key=api_key,
    )
    return Swarm(name="swarm_research", agents=[researcher, writer])


def _build_docs_assistant(api_key):
    from .docs_assistant import DocsAssistant

    return DocsAssistant(api_key)


_BUILDERS = {
    "basic_chat": _build_basic_chat,
    "interrupt_approval": _build_interrupt_approval,
    "swarm_research": _build_swarm_research,
    "ask_maivn_docs": _build_docs_assistant,
}


def register_demo_agents(*, docs_only=False):
    api_key = _api_key()
    if api_key is None:
        return
    for key, build in _BUILDERS.items():
        if docs_only and key != "ask_maivn_docs":
            continue
        try:
            agent = build(api_key)
            client = getattr(agent, "client", None)
            registry.register_agent(
                key,
                agent,
                interrupt_client=client,
                cancel=client.cancel if client is not None else getattr(agent, "cancel", None),
                interrupt_mode="local" if key == "interrupt_approval" else "remote",
            )
        except Exception as exc:  # noqa: BLE001 - one bad demo must not break the others
            print(f"[maivn-connector] demo agent {key!r} failed to build: {type(exc).__name__}")


if is_showcase():
    # The examples use DemoTransport. Only the live help drawer needs a paid agent.
    register_demo_agents(docs_only=True)
