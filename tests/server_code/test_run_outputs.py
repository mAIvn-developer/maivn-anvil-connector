from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from maivn_anvil_connector import pump, registry, run_errors, session_files, sessions, tables
from maivn_anvil_connector.drain import NotAuthorizedError


def test_errors_are_explained_from_codes_never_from_raw_text() -> None:
    kind, data = pump._project_event(
        "error",
        {"error": "Bearer SECRET leaked", "details": {"error_code": "rate_limited"}},
    )
    assert kind == "error" and data["code"] == "rate_limited"
    assert data["message"] == "Too many requests right now."
    assert "SECRET" not in repr(data)
    assert run_errors.explain("authentication_failed")["next"].startswith("Check the MAIVN_API_KEY")
    assert run_errors.explain(None)["message"] == "The agent run failed."
    assert "code" not in run_errors.explain("<script>")


def test_vault_setup_failure_is_explained_not_generic():
    from maivn_anvil_connector import runner

    class VaultSetupError(Exception):
        pass

    explained = run_errors.explain(runner._error_code(VaultSetupError("raw detail")))
    assert explained["code"] == "vault_setup_failed"
    assert explained["message"].startswith("The server couldn't open its private-data store")
    assert "raw detail" not in str(explained)


def test_final_keeps_usage_counts_and_private_count_only() -> None:
    _, data = pump._project_event(
        "final",
        {
            "response": "Done",
            "token_usage": {"total_tokens": 10, "input_tokens": 7, "cost_usd": 1.5, "x": "y"},
            "private_value_restorations": [{"key": "email", "value": "a@b.c"}],
        },
    )
    assert data["token_usage"] == {"total_tokens": 10, "input_tokens": 7}
    assert data["private_values"] == 1
    assert "a@b.c" not in repr(data)


def test_returned_files_are_projected_as_opaque_ids() -> None:
    kind, data = pump._project_event(
        "artifact.available",
        {"artifact_id": "a1", "revision": 2, "custody": "ordinary", "logical_output_id": "secret"},
    )
    assert kind == "artifact.available"
    assert data == {
        "label": "File ready",
        "artifact_id": "a1",
        "revision": 2,
        "custody": "ordinary",
    }


class _Artifacts:
    def get(self, artifact_id: str, *, revision: int) -> Any:
        return SimpleNamespace(
            display_filename="report.csv", mime_type="text/csv", byte_size=3, sha256="abc"
        )

    def download(self, artifact_id: str, *, revision: int) -> Any:
        return SimpleNamespace(
            filename="report.csv", mime_type="text/csv", size_bytes=3, sha256="abc", content=b"a,b"
        )


def _announce(session_id: str, artifact_id: str, custody: str = "ordinary") -> None:
    tables.append_next_event(
        session_id,
        kind="artifact.available",
        payload={"data": {"artifact_id": artifact_id, "revision": 1, "custody": custody}},
    )


def test_session_file_serves_only_files_its_own_run_announced(monkeypatch: Any) -> None:
    from maivn_anvil_connector import gateway

    registry.reset()
    sessions.reset()
    registry.register_agent("demo", object())
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    sessions.bind_owner("s2", "secret-B", agent_key="demo")
    monkeypatch.setattr(gateway, "get_client", lambda: SimpleNamespace(artifacts=_Artifacts()))
    _announce("s1", "mine")
    _announce("s2", "theirs")
    _announce("s1", "vaulted", custody="vault_private")

    details = session_files.session_file(
        session_id="s1", session_secret="secret-A", artifact_id="mine", revision=1, download=True
    )
    assert details["filename"] == "report.csv" and details["file"].name == "report.csv"
    for artifact_id in ("theirs", "vaulted"):
        with pytest.raises(ValueError):
            session_files.session_file(
                session_id="s1", session_secret="secret-A", artifact_id=artifact_id, revision=1
            )
    with pytest.raises(NotAuthorizedError):
        session_files.session_file(
            session_id="s1", session_secret="wrong", artifact_id="mine", revision=1
        )


def test_a_platform_budget_refusal_is_explained_not_generic() -> None:
    """The platform puts the code at the top of the error payload."""
    kind, explained = pump._project_error("error", {"error_code": "request_budget_exhausted"})
    assert kind == "error"
    assert explained["code"] == "request_budget_exhausted"
    assert explained["message"] == "The request exceeded its spending limit."
    assert "per-run budget" in explained["next"]
    _, quota = pump._project_error("error", {"error_code": "quota_exhausted"})
    assert quota["message"] == "A usage limit was reached."


def test_usage_inside_the_final_output_is_read() -> None:
    usage = {"input_tokens": 900, "output_tokens": 100}
    _, result = pump._project_final("final", {"response": "ok", "output": {"token_usage": usage}})
    assert result["token_usage"] == usage
