"""#7: `approve()` / `deny()` decide only a request that exists and is pending,
and a decision is final.

Each refusal also checks the store afterwards: a refusal that raised but wrote
the result anyway would be no refusal.
"""
import threading
from datetime import datetime, timedelta, timezone

import pytest

from nodus_approvals import (
    ApprovalGate, ApprovalNotPending, ApprovalPolicy, ApprovalRequest, ApprovalResult,
    InMemoryApprovalStore, UnknownApprovalRequest,
)


def _gate(store=None):
    store = store if store is not None else InMemoryApprovalStore()
    return ApprovalGate(ApprovalPolicy.require_for("exec.*"), store), store


def _pending(gate):
    assert gate.check("exec.bash", requester_id="agent-1") is None
    return gate.last_request_id


@pytest.mark.parametrize("decide", ["approve", "deny"])
def test_an_unknown_id_is_refused_and_nothing_is_recorded(decide):
    gate, store = _gate()
    with pytest.raises(UnknownApprovalRequest) as info:
        getattr(gate, decide)("never-created", approver_id="x")
    assert info.value.request_id == "never-created"
    assert isinstance(info.value, KeyError)
    # Through 0.2.0: poll() returned the result written for it.
    assert gate.poll("never-created") is None
    assert store.get_result("never-created") is None


@pytest.mark.parametrize("first, second", [
    ("deny", "approve"), ("approve", "deny"), ("approve", "approve"), ("deny", "deny"),
])
def test_a_decision_is_final(first, second):
    gate, _ = _gate()
    rid = _pending(gate)
    getattr(gate, first)(rid, approver_id="ops", reason="first")
    with pytest.raises(ApprovalNotPending, match="already"):
        getattr(gate, second)(rid, approver_id="someone-else", reason="second")
    # Through 0.2.0 the second call replaced the first.
    result = gate.poll(rid)
    assert (result.approved, result.approver_id, result.reason) == (first == "approve", "ops", "first")


@pytest.mark.parametrize("decide", ["approve", "deny"])
def test_an_expired_request_is_refused(decide):
    gate, store = _gate()
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    old = ApprovalRequest.create(action="exec.bash", requester_id="agent-1", expires_at=past)
    store.save(old)
    with pytest.raises(ApprovalNotPending, match="expired"):
        getattr(gate, decide)(old.id, approver_id="ops")
    assert store.get_result(old.id) is None


def test_the_store_refuses_a_second_result_itself():
    store = InMemoryApprovalStore()
    req = ApprovalRequest.create(action="exec.bash", requester_id="agent-1")
    store.save(req)
    store.resolve(req.id, ApprovalResult(request_id=req.id, approved=False, approver_id="ops"))
    with pytest.raises(ApprovalNotPending, match="already denied"):
        store.resolve(req.id, ApprovalResult(request_id=req.id, approved=True, approver_id="x"))
    assert store.get_result(req.id).approved is False


class _StaleReads(InMemoryApprovalStore):
    """A store whose reads lag its writes, as a shared store's can: get_result
    always says "no result yet", so the gate's own check passes every time and
    only resolve() stands between two decisions."""

    def get_result(self, request_id):
        return None


def test_when_two_deciders_race_exactly_one_decision_lands():
    store = _StaleReads()
    gate, _ = _gate(store)
    rid = _pending(gate)
    gate.deny(rid, approver_id="ops")
    with pytest.raises(ApprovalNotPending):
        gate.approve(rid, approver_id="someone-else")
    assert store._results[rid].approved is False


def test_many_threads_one_winner():
    gate, store = _gate()
    rid = _pending(gate)
    start = threading.Barrier(8)
    outcomes = []

    def decide(i):
        start.wait()
        try:
            gate.approve(rid, approver_id=f"a{i}")
            outcomes.append("won")
        except ApprovalNotPending:
            outcomes.append("refused")

    threads = [threading.Thread(target=decide, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["refused"] * 7 + ["won"]
    assert store.get_result(rid).approver_id.startswith("a")


def test_a_pending_request_is_still_decided_once():
    gate, _ = _gate()
    rid = _pending(gate)
    assert gate.approve(rid, approver_id="ops").approved is True
    assert gate.poll(rid).approved is True
