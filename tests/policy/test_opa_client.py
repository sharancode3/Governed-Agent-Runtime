"""OPA HTTP client fail-closed and input canonicalization tests."""

from __future__ import annotations

import shutil
import socket
import subprocess  # noqa: S404
import sys
import time
from pathlib import Path

import httpx
import pytest

from app.domain.entities import CanonicalAction, PolicyInput
from app.domain.states import DecisionOutcome, DecisionSource, DomainViolationError, ErrorCode
from app.policy.opa_client import OpaHttpClient, build_opa_input_document


def _sample_policy_input() -> PolicyInput:
    return PolicyInput(
        principal_id="emp_101",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
        policy_bundle_ref="demo-policy-1",
        action_id="act_1",
        canonical_action=CanonicalAction(
            tool="expense.read_claims",
            target={"owner_id": "emp_101"},
            arguments={"status": "all"},
        ),
        action_digest="digest_1",
    )


def _client_with_handler(handler: object) -> OpaHttpClient:
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    http_client = httpx.Client(transport=transport)
    return OpaHttpClient(opa_url="http://opa.local:8181", client=http_client)


def test_build_opa_input_excludes_raw_prose_and_serializes_sorted_canonical_fields() -> None:
    """OPA input includes only canonical trusted identity, profile, and action structure."""
    doc = build_opa_input_document(_sample_policy_input())
    assert doc == {
        "input": {
            "principal": {"id": "emp_101", "roles": ["requester"], "tenant_id": "tenant_demo"},
            "agent": {
                "profile_id": "expense_assistant",
                "profile_version": 1,
                "policy_bundle_ref": "demo-policy-1",
            },
            "action": {
                "id": "act_1",
                "tool": "expense.read_claims",
                "digest": "digest_1",
                "target": {"owner_id": "emp_101"},
                "arguments": {"status": "all"},
            },
            "approval": None,
        }
    }


def test_opa_valid_decision_maps_to_structured_domain_decision() -> None:
    """Valid OPA HTTP 200 decision payload parses into AuthorizationDecision."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/data/gar/expense/decision"
        return httpx.Response(
            200,
            json={
                "result": {
                    "decision": "ALLOW",
                    "reason_code": "REQUESTER_READ_OWNED_CLAIMS",
                    "policy_id": "expense-policy",
                    "policy_version": "demo-policy-1",
                    "obligations": ["audit_redact"],
                }
            },
        )

    opa = _client_with_handler(handler)
    dec = opa.evaluate(
        action_id="act_1",
        input_digest="digest_1",
        policy_input=_sample_policy_input(),
    )
    assert dec.source == DecisionSource.OPA
    assert dec.decision == DecisionOutcome.ALLOW
    assert dec.policy_version == "demo-policy-1"
    assert dec.obligations == ("audit_redact",)


@pytest.mark.parametrize(
    "status_code,json_body,expected_code",
    [
        (200, {}, ErrorCode.POLICY_UNDEFINED),  # HTTP 200 undefined decision (no result key)
        (200, {"result": None}, ErrorCode.POLICY_UNDEFINED),
        (200, {"result": "ALLOW"}, ErrorCode.POLICY_UNDEFINED),
        (200, {"result": {"decision": "PERMIT"}}, ErrorCode.POLICY_UNDEFINED),
        (200, {"result": {"decision": "ALLOW", "reason_code": "OK"}}, ErrorCode.POLICY_UNDEFINED),
        (503, {"error": "unavailable"}, ErrorCode.POLICY_UNAVAILABLE),
    ],
)
def test_opa_undefined_malformed_or_http_error_fails_closed(
    status_code: int,
    json_body: dict[str, object],
    expected_code: ErrorCode,
) -> None:
    """Missing result, malformed fields, unknown enum, and HTTP errors fail closed."""
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=json_body)

    opa = _client_with_handler(handler)
    with pytest.raises(DomainViolationError) as exc_info:
        opa.evaluate(
            action_id="act_1",
            input_digest="digest_1",
            policy_input=_sample_policy_input(),
        )
    assert exc_info.value.code == expected_code


def test_opa_timeout_maps_to_policy_unavailable() -> None:
    """Network timeouts classify as POLICY_UNAVAILABLE dependency failure, never DENY."""
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    opa = _client_with_handler(handler)
    with pytest.raises(DomainViolationError) as exc_info:
        opa.evaluate(
            action_id="act_1",
            input_digest="digest_1",
            policy_input=_sample_policy_input(),
        )
    assert exc_info.value.code == ErrorCode.POLICY_UNAVAILABLE


def test_opa_live_server_allow_and_undefined_path_fail_closed() -> None:
    """Exercise real OPA binary HTTP API for ALLOW and HTTP 200 undefined fail-closed behavior."""
    venv_opa = Path(sys.executable).parent / "opa.exe"
    opa_bin = str(venv_opa) if venv_opa.exists() else shutil.which("opa")
    if opa_bin is None:
        pytest.skip("OPA binary not installed on host")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [opa_bin, "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)

        live_client = OpaHttpClient(opa_url=base_url, policy_path="gar/expense/decision")
        dec = live_client.evaluate(
            action_id="act_1",
            input_digest="digest_1",
            policy_input=_sample_policy_input(),
        )
        assert dec.decision == DecisionOutcome.ALLOW
        assert dec.policy_version == "demo-policy-1"
        live_client.close()

        # Querying an undefined rule path returns HTTP 200 {} -> must fail closed as POLICY_UNDEFINED.
        undef_client = OpaHttpClient(opa_url=base_url, policy_path="gar/expense/nonexistent")
        with pytest.raises(DomainViolationError) as exc_info:
            undef_client.evaluate(
                action_id="act_1",
                input_digest="digest_1",
                policy_input=_sample_policy_input(),
            )
        assert exc_info.value.code == ErrorCode.POLICY_UNDEFINED
        undef_client.close()
    finally:
        proc.terminate()
        proc.wait(timeout=5)
