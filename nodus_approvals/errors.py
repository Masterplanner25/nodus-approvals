"""Exceptions raised when deciding an approval request.

In their own module so the gate and the stores raise the same ones: the gate
checks before writing, and a store refuses a second write under its lock, so a
caller sees ``ApprovalNotPending`` whichever of the two stopped it.
"""
from __future__ import annotations


class UnknownApprovalRequest(KeyError):
    """``approve()`` or ``deny()`` was given a request id the store has no
    request for. Nothing is recorded."""

    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        super().__init__(request_id)

    def __str__(self) -> str:
        return f"no approval request {self.request_id!r}"


class ApprovalNotPending(ValueError):
    """``approve()`` or ``deny()`` was given a request that is no longer
    pending: already decided, or expired. Nothing is recorded, and an earlier
    decision stands."""

    def __init__(self, request_id: str, why: str) -> None:
        self.request_id = request_id
        self.why = why
        super().__init__(f"approval request {request_id!r} is not pending: {why}")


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
