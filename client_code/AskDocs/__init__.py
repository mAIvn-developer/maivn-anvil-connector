# pyright: basic, reportMissingModuleSource=false
"""Ask mAIvn now lives in a drawer on every page; this form keeps old links working."""

from anvil import open_form

from ._anvil_designer import AskDocsTemplate


class AskDocs(AskDocsTemplate):
    def __init__(self, **properties):
        self.init_components(**properties)
        from ..assistant import drawer

        open_form("Home")
        drawer().open()
