# pyright: basic, reportMissingModuleSource=false
"""Clickable glass cards linking to the demo example forms.

Skulpt-safe (no annotations/typing). Each card calls back into ``launch`` via
``anvil.call``; targets are validated against the card list because the call
originates from the DOM.
"""

from anvil import open_form

from ...Example_BasicChat import Example_BasicChat
from ...Example_InterruptApproval import Example_InterruptApproval
from ...Example_SwarmResearch import Example_SwarmResearch
from ...styles import ensure_styles
from ._anvil_designer import ExampleCardsTemplate

_CARDS = [
    {
        "form": "Example_BasicChat",
        "key": "basic_chat",
        "page": Example_BasicChat,
        "tag": "Agent",
        "title": "Basic streaming chat",
        "body": "See a simulated streaming response from one agent.",
    },
    {
        "form": "Example_InterruptApproval",
        "key": "interrupt_approval",
        "page": Example_InterruptApproval,
        "tag": "Interrupts",
        "title": "Human-in-the-loop approval",
        "body": "Try a simulated approval before the run continues.",
    },
    {
        "form": "Example_SwarmResearch",
        "key": "swarm_research",
        "page": Example_SwarmResearch,
        "tag": "Swarm",
        "title": "Multi-agent research swarm",
        "body": "Follow simulated researcher and writer activity.",
    },
]

_CARD = (
    "<button class=\"maivn-card\" onclick=\"anvil.call(this, 'launch', '{form}')\">"
    '<span class="maivn-card-tag">{tag}</span>'
    "<h3>{title}</h3>"
    "<p>{body}</p>"
    '<span class="maivn-card-link">Open demo</span>'
    "</button>"
)


class ExampleCards(ExampleCardsTemplate):
    def __init__(self, open_examples=True, **properties):
        self.open_examples = open_examples
        self.init_components(open_examples=open_examples, **properties)
        ensure_styles(self)
        cards = "".join(_CARD.format(**card) for card in _CARDS)
        self.html = f'<div class="maivn-cards">{cards}</div>'

    def launch(self, form_name="", **event_args):
        for card in _CARDS:
            if card["form"] == form_name:
                self.raise_event("select", example=card["key"])
                if self.open_examples:
                    open_form(card["page"]())
                return
