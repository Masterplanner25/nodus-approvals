"""#6: a rule's `approver_ids` restricts who may decide its requests.

Each refusal test checks that the request is still pending afterwards: a
refusal that raised but recorded the decision anyway would be no refusal.
"""
import pytest

from nodus_approvals import (
    ApprovalGate, ApprovalMode, ApprovalPolicy, ApprovalRequest, ApprovalRule,
    ApproverNotAllowed, InMemoryApprovalStore,
)


def _gate(approver_ids, mode=ApprovalMode.REQUIRE):
    store = InMemoryApprovalStore()
    policy = ApprovalPolicy([ApprovalRule("admin.*", mode, approver_ids=approver_ids)])
    return ApprovalGate(policy, store), store


def _pending(gate, action="admin.drop_db", requester="agent-1"):
    assert gate.check(action, requester_id=requester) is None
    return gate.last_request_id


@pytest.mark.parametrize("decide", ["approve", "deny"])
def test_an_unlisted_approver_is_refused_and_the_request_stays_pending(decide):
    gate, store = _gate(["ops-lead"])
    rid = _pending(gate)
    with pytest.raises(ApproverNotAllowed) as info:
        getattr(gate, decide)(rid, approver_id="someone-else")
    assert (info.value.approver_id, info.value.allowed) == ("someone-else", ["ops-lead"])
    # Through 0.2.0 the decision was recorded.
    assert gate.poll(rid) is None
    assert [r.id for r in store.pending()] == [rid]


def test_the_requester_cannot_approve_its_own_request_unless_listed():
    gate, _ = _gate(["ops-lead"])
    rid = _pending(gate, requester="agent-1")
    with pytest.raises(ApproverNotAllowed):
        gate.approve(rid, approver_id="agent-1")
    assert gate.poll(rid) is None


@pytest.mark.parametrize("decide, approved", [("approve", True), ("deny", False)])
def test_a_listed_approver_decides(decide, approved):
    gate, _ = _gate(["ops-lead", "cto"])
    rid = _pending(gate)
    result = getattr(gate, decide)(rid, approver_id="cto")
    assert (result.approved, result.approver_id) == (approved, "cto")
    assert gate.poll(rid).approved is approved


def test_empty_approver_ids_accepts_anyone():
    gate, _ = _gate([])
    rid = _pending(gate)
    assert gate.approve(rid, approver_id="anyone").approved is True


def test_a_pairing_rule_is_restricted_too():
    gate, _ = _gate(["ops-lead"], mode=ApprovalMode.PAIRING)
    rid = _pending(gate)
    with pytest.raises(ApproverNotAllowed):
        gate.approve(rid, approver_id="someone-else")
    assert gate.approve(rid, approver_id="ops-lead").approved is True


def test_who_may_decide_is_fixed_when_the_request_is_created():
    store = InMemoryApprovalStore()
    strict = ApprovalPolicy([ApprovalRule("admin.*", ApprovalMode.REQUIRE, approver_ids=["ops-lead"])])
    rid = _pending(ApprovalGate(strict, store))
    # The policy is loosened before the decision: the request keeps its rule.
    loose = ApprovalGate(ApprovalPolicy([ApprovalRule("admin.*", ApprovalMode.REQUIRE)]), store)
    with pytest.raises(ApproverNotAllowed):
        loose.approve(rid, approver_id="someone-else")
    assert loose.poll(rid) is None


def test_a_request_without_the_record_falls_back_to_the_current_policy():
    # As saved by 0.2.0, or by a store that drops metadata.
    gate, store = _gate(["ops-lead"])
    old = ApprovalRequest.create(action="admin.drop_db", requester_id="agent-1")
    store.save(old)
    with pytest.raises(ApproverNotAllowed):
        gate.approve(old.id, approver_id="someone-else")
    assert gate.poll(old.id) is None
    assert gate.approve(old.id, approver_id="ops-lead").approved is True


def test_approver_not_allowed_is_a_permission_error():
    assert issubclass(ApproverNotAllowed, PermissionError)
