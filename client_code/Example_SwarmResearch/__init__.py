# pyright: basic, reportMissingModuleSource=false
from ..guide import EXAMPLES
from ..shell import PageShell
from ..showcase import build_example
from ._anvil_designer import Example_SwarmResearchTemplate

_SERVER = EXAMPLES["register"].strip()


class Example_SwarmResearch(Example_SwarmResearchTemplate, PageShell):
    def __init__(self, **properties):
        self.init_components(**properties)
        build_example(
            self,
            agent_key="research",
            example="swarm_research",
            title="Multi-agent research swarm",
            description="Open the activity feed to follow the handoff from researcher to writer.",
            server=_SERVER,
            prompt="Research how small teams use approval steps, then summarize.",
        )
