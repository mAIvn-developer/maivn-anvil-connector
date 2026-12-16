# pyright: basic, reportMissingModuleSource=false
from ..shell import PageShell
from ..showcase import build_example
from ._anvil_designer import Example_BasicChatTemplate

_SERVER = "\n".join(
    [
        "import anvil.users",
        "from maivn_anvil_connector import gateway",
        "",
        "def can_use_agents():",
        "    return anvil.users.get_user() is not None",
        "",
        "gateway.create_agent(",
        '    "basic_chat", system_prompt="You are concise and friendly.",',
        "    authorize=can_use_agents,",
        ")",
    ]
)


class Example_BasicChat(Example_BasicChatTemplate, PageShell):
    def __init__(self, **properties):
        self.init_components(**properties)
        build_example(
            self,
            agent_key="basic_chat",
            example="basic_chat",
            title="Basic streaming chat",
            description="Watch a single agent stream a reply with formatted text and Python code.",
            server=_SERVER,
            prompt="What can I build with mAIvn?",
        )
