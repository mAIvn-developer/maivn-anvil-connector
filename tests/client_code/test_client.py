from __future__ import annotations


def test_client_forwards_only_action_and_parameters():
    from maivn_anvil_connector.client import MaivnClient

    calls = []
    client = MaivnClient(call=lambda *a, **kw: calls.append((a, kw)))
    client.call("items.list", limit=2)
    client.status()
    assert calls == [
        (("maivn_call_action", "items.list"), {"limit": 2}),
        (("maivn_connector_status",), {}),
    ]
