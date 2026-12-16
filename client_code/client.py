"""Browser-side client for explicitly registered connector actions."""

import anvil.server


class MaivnClient:
    def __init__(self, call=None):
        self._call = call if call is not None else anvil.server.call

    def call(self, action, **params):
        return self._call("maivn_call_action", action, **params)

    def status(self):
        return self._call("maivn_connector_status")
