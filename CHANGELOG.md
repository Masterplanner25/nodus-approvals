# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.3.0] — 2026-12-06

**Calls that worked can now raise.** Each used to record the decision:
- `approve()` / `deny()` by an approver the request's rule doesn't list in
  `approver_ids` raises `ApproverNotAllowed` (#6);
- `approve()` / `deny()` for an unknown id raises `UnknownApprovalRequest`;
- for an already-decided or expired request, they raise `ApprovalNotPending`
  (#7);
- `InMemoryApprovalStore.resolve()` for an already-resolved id raises
  `ApprovalNotPending` (#7).

All of these tighten what gets approved and loosen nothing. Under the README's
Compatibility rules, that makes this a minor release.

### Fixed

- **#6: `ApprovalRule.approver_ids` was never enforced.** `approve()` and `deny()`
  accepted any `approver_id` and resolved the request, so a rule written to restrict
  who may approve didn't: any caller, the requester included, could decide any
  pending request. Now:
  - **The check.** Both go through one path that checks the approver against the
    matched rule's `approver_ids` and raises `ApproverNotAllowed` (a
    `PermissionError`, exported) for anyone else. The request stays pending. An
    empty list still accepts anyone.
  - **Fixed at creation.** `check()` records the list on the request, in `metadata`
    under `"nodus_approvals.approver_ids"`, so a policy edited before the decision
    doesn't change who may decide.
  - **Older requests.** A request without that record (saved by 0.2.0, or by a store
    that drops `metadata`) is checked against the current policy.

- **#7: `approve()` / `deny()` decided requests that didn't exist, or overwrote a
  decision.** They wrote a result for any id, so a never-created id got an approved
  result that `poll()` returned, and a later call replaced an earlier decision: a
  denied request could be approved. Now the gate's shared decision path refuses:
  - an unknown id (`UnknownApprovalRequest`, a `KeyError`);
  - an already-decided or expired request (`ApprovalNotPending`, a `ValueError`).

  Nothing is recorded, and a decision is final. Checking then writing is two steps,
  so `InMemoryApprovalStore.resolve()` also refuses a second result under its lock:
  of two racing decisions exactly one lands. The store protocol's `resolve()`
  docstring asks shared stores to do the same.

### Added

- **`ApproverNotAllowed`** (#6), **`UnknownApprovalRequest`** and
  **`ApprovalNotPending`** (#7), exported from `nodus_approvals`, and defined in
  the new `nodus_approvals.errors` so the gate and the stores raise the same ones.
- **`py.typed`.** The package already had type hints, but without this marker mypy
  and other type checkers ignored them in an installed copy.
- **PyPI metadata.** Adds classifiers (Python 3.11–3.13, `Topic :: Security`,
  `Typing :: Typed`), keywords, and Changelog and Issues links. `license` is now the
  SPDX expression `"MIT"` rather than the deprecated `{ text = ... }` table.
- **README: "Compatibility".** Lists the store protocol, what callers rely on, and
  which changes break existing code or loosen what gets approved.

### Changed

- **`SECURITY.md`: 0.2.x is the supported version.** It still listed only 0.1.x.

---

## [0.2.0] — 2026-09-23

### Added

- **`ApprovalPolicy.require_for_effects(manifests, effects)`** — build a policy
  from what each tool *declares* rather than from a list of tool names. A tool
  whose manifest declares a gated effect requires approval because of what it
  declares, so there is no allowlist to keep in step; everything else is
  auto-approved. The effect vocabulary is the caller's — the coarse
  `nodus_lang_schema.VALID_EFFECTS` or a finer `fs.read` / `fs.write` split —
  and nothing is validated against a fixed set.

  The policy is a **snapshot** of the manifests at the call; rebuild it wherever
  the tool set changes.

  It **never returns a policy that gates nothing**. An effect that no manifest
  declares raises `ValueError`, because a typo (`"fs.wrte"`) is otherwise
  indistinguishable from "nothing needs approval" and the two have opposite
  consequences. Since every requested effect must be one some manifest declares,
  at least one tool always matches — the empty-policy case is unreachable by
  construction rather than guarded against. To pass a standard vocabulary to a
  registry that may not use all of it, intersect with `declared_effects()` first
  and call `allow_all()` when the result is empty.

- **`declared_effects(manifests)`** — the effect vocabulary a set of manifests
  uses. The escape hatch above, and a way to inspect what a registry declares.

- **`tools_with_effects(manifests, effects)`** — the matching tool names alone,
  in manifest order with repeats dropped, for logging what a gate will stop or
  asserting that a newly registered tool is covered.

- **15 tests** in `tests/test_policy_effects.py`. The six that constrain the
  refusal behaviour were falsified against the naive
  `require_for(*names) if names else allow_all()` implementation first, and are
  red against it.

### Fixed

- **Docs described an `ApprovalPolicy.evaluate()` that has never existed**, and
  gave its no-match fallback as `DENY`. The method is `resolve()` and the
  fallback is `REQUIRE` — an unrecognised action asks a human rather than being
  refused outright. Corrected in `README.md` and in the 0.1.0 entry below, which
  carried the same two errors.

---

## [0.1.0] — 2026-05-30

Initial release.

### Added

- **ApprovalMode** — `AUTO | DENY | REQUIRE | PAIRING` constants.

- **ApprovalRule** — `action_pattern` (fnmatch), `mode`, optional `approver_ids`.

- **ApprovalPolicy** — ordered rules; `resolve(action)` returns the first
  matching rule. Falls back to REQUIRE when no pattern matches.

- **ApprovalRequest** — pending action approval record. Fields: `id`, `action`,
  `requester_id`, `context`, `created_at`, `expires_at`, `metadata`;
  `ApprovalRequest.create(...)` fills in `id` and `created_at`.

- **ApprovalResult** — decision record. Fields: `request_id`, `approved`,
  `approver_id`, `timestamp`, `reason`.

- **ApprovalStore** (protocol) + **InMemoryApprovalStore** — thread-safe
  dict-backed store. `save`, `get`, `resolve`, `get_result`, `pending`,
  `expire_old`.

- **ApprovalGate** — full request lifecycle.
  `ApprovalGate(policy, store)`.
  `check(action, requester_id, context?)` — evaluates policy and returns an
  `ApprovalResult` for AUTO/DENY; for REQUIRE/PAIRING it saves a pending
  request and returns `None` (the id is `gate.last_request_id`).
  `approve(request_id, approver_id, reason?)` — records approval.
  `deny(request_id, approver_id, reason?)` — records denial.
  `poll(request_id)` — returns current `ApprovalResult | None`.

- **`generate_code(length)`** — cryptographically random numeric code via
  `secrets`.

- **PairingEntry** — one pending/approved pairing. Fields: `code`, `peer_id`,
  `created_at`, `expires_at`, `approved`.

- **PairingStore** — code exchange lifecycle. `issue(peer_id, ttl_seconds=300)`
  → code string. `validate(code)` → `PairingEntry | None` (None if expired or
  not found). `approve(code)` → `bool`, marks pairing as approved.
  `is_approved(peer_id)`, `expire_old()`.

  *(This entry was corrected on 2026-12-05 against the 0.1.0 code, which the
  current modules still match: it had listed an `ApprovalResult.pending` field,
  `list_pending` / `list_by_requester`, a pending result from `check()`, and
  `approver_id` / `issued_at` on pairing, none of which existed.)*

- **32 tests** across four test files (gate, pairing, policy, store).

- **No required dependencies** — pure stdlib.

[0.3.0]: https://github.com/Masterplanner25/nodus-approvals/releases/tag/v0.3.0
[0.2.0]: https://github.com/Masterplanner25/nodus-approvals/releases/tag/v0.2.0
[0.1.0]: https://pypi.org/project/nodus-approvals/0.1.0/
