# pyright: basic, reportMissingModuleSource=false
from ..guide import EXAMPLES
from ..shell import PageShell
from ..showcase import build_example
from ._anvil_designer import Example_InterruptApprovalTemplate

_SERVER = EXAMPLES["interrupt_example"].strip()


class Example_InterruptApproval(Example_InterruptApprovalTemplate, PageShell):
    def __init__(self, **properties):
        self.init_components(**properties)
        build_example(
            self,
            agent_key="approval",
            example="interrupt_approval",
            title="Human-in-the-loop approval",
            description="Approve or decline a cleanup request. No files change in this demo.",
            server=_SERVER,
            prompt="Preview the cleanup of last quarter's drafts.",
        )
