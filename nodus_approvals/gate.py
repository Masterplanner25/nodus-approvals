"""ApprovalGate — check, approve, deny, and poll approval requests."""
from __future__ import annotations

from .policy import ApprovalMode, ApprovalPolicy
from .request import ApprovalRequest, ApprovalResult
from .store import ApprovalStore

# Where check() records the matched rule's approver_ids on a pending request,
# so who may decide it is fixed when it is created, even if the policy changes
# before the decision. Namespaced: request metadata is shared with the host.
APPROVER_IDS_KEY = "nodus_approvals.approver_ids"


class ApproverNotAllowed(PermissionError):
    """``approve()`` or ``deny()`` was called by an approver the request's rule
    does not list in ``approver_ids``. The request stays pending."""

    def __init__(self, request_id: str, approver_id: str, allowed: list[str]) -> None:
        self.request_id = request_id
        self.approver_id = approver_id
        self.allowed = list(allowed)
        super().__init__(
            f"approver {approver_id!r} may not decide request {request_id!r}; "
            f"its rule allows {self.allowed}"
        )


class ApprovalGate:
    """Manage the full lifecycle of approval requests.

    Usage::

        gate = ApprovalGate(
            policy=ApprovalPolicy.require_for("exec.*"),
            store=InMemoryApprovalStore(),
        )

        # Check — returns None if human approval is required
        result = gate.check("exec.bash", requester_id="agent-1", context={"cmd": "ls"})
        if result is None:
            request_id = gate.last_request_id  # or look up via store.pending()
            # ... wait for human to call gate.approve(request_id, "ops-user") ...
        elif result.approved:
            # auto-approved by policy
            ...
    """

    def __init__(self, policy: ApprovalPolicy, store: ApprovalStore) -> None:
        self._policy = policy
        self._store = store
        self._last_request_id: str | None = None

    @property
    def last_request_id(self) -> str | None:
        """ID of the most recently created pending request (convenience accessor)."""
        return self._last_request_id

    def check(
        self,
        action: str,
        requester_id: str,
        context: dict | None = None,
    ) -> ApprovalResult | None:
        """Evaluate *action* against the policy.

        Returns
        -------
        ApprovalResult
            Immediately when mode is ``AUTO`` or ``DENY``.
        None
            When mode is ``REQUIRE`` or ``PAIRING``.  A pending
            ``ApprovalRequest`` is created and saved to the store.
            Call ``approve()`` or ``deny()`` with the request ID to resolve it.
        """
        rule = self._policy.resolve(action)

        if rule.mode == ApprovalMode.AUTO:
            return ApprovalResult(
                request_id="auto",
                approved=True,
                approver_id=None,
                reason="policy:auto",
            )

        if rule.mode == ApprovalMode.DENY:
            return ApprovalResult(
                request_id="deny",
                approved=False,
                approver_id=None,
                reason="policy:deny",
            )

        # REQUIRE or PAIRING — create a pending request, recording who may
        # decide it (#6).
        request = ApprovalRequest.create(
            action=action,
            requester_id=requester_id,
            context=context,
            metadata={APPROVER_IDS_KEY: list(rule.approver_ids)},
        )
        self._store.save(request)
        self._last_request_id = request.id
        return None

    def approve(
        self,
        request_id: str,
        approver_id: str,
        reason: str | None = None,
    ) -> ApprovalResult:
        """Approve a pending request.

        Raises:
            ApproverNotAllowed: The request's rule lists ``approver_ids`` and
                *approver_id* is not one of them. The request stays pending.
        """
        return self._decide(request_id, approver_id, approved=True, reason=reason)

    def deny(
        self,
        request_id: str,
        approver_id: str,
        reason: str | None = None,
    ) -> ApprovalResult:
        """Deny a pending request.

        Raises:
            ApproverNotAllowed: As for :meth:`approve`; an unlisted approver
                can no more deny a request than approve it.
        """
        return self._decide(request_id, approver_id, approved=False, reason=reason)

    def _allowed_approvers(self, request: ApprovalRequest) -> list[str]:
        """The approver_ids of the rule that matched *request*: as recorded by
        check(), or, for a request created without that record (an older
        version, or a store that drops metadata), the current policy's rule."""
        if APPROVER_IDS_KEY in request.metadata:
            return list(request.metadata[APPROVER_IDS_KEY] or [])
        return list(self._policy.resolve(request.action).approver_ids)

    def _decide(
        self,
        request_id: str,
        approver_id: str,
        *,
        approved: bool,
        reason: str | None,
    ) -> ApprovalResult:
        # The one path approve() and deny() share, so neither can skip the
        # check. Through 0.2.0 approver_ids was never read: any caller could
        # decide any request, the requester included (#6).
        request = self._store.get(request_id)
        if request is not None:
            allowed = self._allowed_approvers(request)
            if allowed and approver_id not in allowed:
                raise ApproverNotAllowed(request_id, approver_id, allowed)
        result = ApprovalResult(
            request_id=request_id,
            approved=approved,
            approver_id=approver_id,
            reason=reason,
        )
        self._store.resolve(request_id, result)
        return result

    def poll(self, request_id: str) -> ApprovalResult | None:
        """Return the result for *request_id*, or None if still pending."""
        return self._store.get_result(request_id)
