# nodus-approvals

**Human-in-the-loop approval workflows for Nodus AI systems.**

Policy-driven action gating with auto/deny/require/pairing modes, a full
request lifecycle, and cryptographic peer-pairing codes. No required
external dependencies — pure stdlib.

> **Status:** v0.2.0 — published on [PyPI](https://pypi.org/project/nodus-approvals/).

---

## Install

```bash
pip install nodus-approvals
```

---

## What it provides

| Component | Purpose |
|---|---|
| `ApprovalPolicy` / `ApprovalRule` | fnmatch-pattern rules; first match wins |
| `ApprovalPolicy.require_for_effects` | Gate on what a tool *declares*, not its name |
| `ApprovalRequest` / `ApprovalResult` | Pending action + decision record |
| `InMemoryApprovalStore` | Thread-safe request storage |
| `ApprovalGate` | check / approve / deny / poll lifecycle |
| `PairingStore` / `generate_code` | 6-digit code exchange for peer pairing |

---

## Quick start

```python
from nodus_approvals import (
    ApprovalGate, ApprovalMode, ApprovalPolicy, ApprovalRule, InMemoryApprovalStore,
)

policy = ApprovalPolicy(rules=[
    ApprovalRule(action_pattern="admin.*", mode=ApprovalMode.REQUIRE),
    ApprovalRule(action_pattern="read.*",  mode=ApprovalMode.AUTO),
    ApprovalRule(action_pattern="*",       mode=ApprovalMode.DENY),
])

gate = ApprovalGate(policy=policy, store=InMemoryApprovalStore())

result = gate.check("read.memory", requester_id="u1")
print(result.approved, result.reason)   # True policy:auto

result = gate.check("admin.delete", requester_id="u1")
print(result)                            # None — REQUIRE: a human must decide

request_id = gate.last_request_id        # the pending request just created
print(gate.poll(request_id))             # None — still pending
gate.approve(request_id, approver_id="admin-1")
print(gate.poll(request_id).approved)    # True
```

`check()` returns an `ApprovalResult` only for `AUTO` and `DENY`. For `REQUIRE`
and `PAIRING` it saves a pending `ApprovalRequest` and returns `None`; the new
request's id is `gate.last_request_id` (or find it in `store.pending()`).

---

## Approval modes

| Mode | Behaviour |
|---|---|
| `AUTO` | `check()` returns an approved `ApprovalResult` (`reason="policy:auto"`) |
| `DENY` | `check()` returns a denied `ApprovalResult` (`reason="policy:deny"`) |
| `REQUIRE` | `check()` saves a pending `ApprovalRequest` and returns `None`; it does not block. Resolve it with `approve()` / `deny()` |
| `PAIRING` | Handled exactly like `REQUIRE` by `ApprovalGate`. The gate does not consult a `PairingStore`; pairing codes are a separate API (below) |

---

## ApprovalPolicy

Rules are evaluated in order; the first matching rule wins. Patterns use
`fnmatch` — `*` matches any sequence, `?` matches one character.

```python
policy = ApprovalPolicy(rules=[
    ApprovalRule("payments.*",  ApprovalMode.REQUIRE, approver_ids=["finance"]),
    ApprovalRule("reports.*",   ApprovalMode.AUTO),
    ApprovalRule("*",           ApprovalMode.DENY),
])
print(policy.resolve("payments.refund").mode)   # require
```

`policy.resolve(action)` returns the matching `ApprovalRule`. When no pattern
matches it falls back to `REQUIRE` — an unrecognised action asks a human rather
than proceeding.

**`approver_ids` restricts who may decide.** When a `REQUIRE` or `PAIRING` rule
lists `approver_ids`, `ApprovalGate.approve()` and `deny()` raise
`ApproverNotAllowed` (a `PermissionError`) for anyone else, the requester
included, and the request stays pending. An empty list accepts any approver.
- **Fixed at creation.** The list is recorded on the request when `check()`
  creates it (in `metadata`, under `"nodus_approvals.approver_ids"`), so
  editing the policy afterwards doesn't change who may decide a pending
  request.
- **Older requests.** For a request created without that record, by 0.2.0 or
  by a store that drops `metadata`, the current policy's rule applies.

Through 0.2.0 `approver_ids` was never checked, and any caller could decide any
request (#6).

Factories: `ApprovalPolicy.allow_all()`, `ApprovalPolicy.deny_all()`,
`ApprovalPolicy.require_for(*patterns)` (require for the patterns, auto-approve the
rest), and `require_for_effects` below.

### Gating on effects rather than names

`require_for_effects` builds a policy from what each tool *declares*, so there is
no allowlist of tool names to keep in step:

```python
from nodus_approvals import ApprovalPolicy, declared_effects, tools_with_effects

manifests = [
    {"name": "fs.read_file",  "effects": ["fs.read"]},
    {"name": "fs.write_file", "effects": ["fs.read", "fs.write"]},
    {"name": "math.add",      "effects": []},
]

policy = ApprovalPolicy.require_for_effects(manifests, ["fs.write"])
policy.resolve("fs.write_file").mode   # "require"
policy.resolve("fs.read_file").mode    # "auto"
```

The effect vocabulary is yours — the coarse `nodus_lang_schema.VALID_EFFECTS`
(`pure`, `reads_state`, `writes_state`, `network`, `filesystem`, `spawns_task`)
or a finer split such as `fs.read` / `fs.write`. Nothing here validates against a
fixed set.

Two things to know:

- **The policy is a snapshot.** It is built from the manifests as they are at the
  call. A tool registered afterwards is not covered until you rebuild. This
  removes the allowlist, not the need to notice new tools.
- **It never returns a policy that gates nothing.** An effect no manifest
  declares raises `ValueError`, because a typo (`"fs.wrte"`) is otherwise
  indistinguishable from "nothing needs approval" and the two have opposite
  consequences. To pass a standard vocabulary against a registry that may not use
  all of it, intersect first and decide in the open:

  ```python
  gated = set(MY_VOCABULARY) & declared_effects(manifests)
  policy = ApprovalPolicy.require_for_effects(manifests, gated) if gated \
      else ApprovalPolicy.allow_all()
  ```

`tools_with_effects(manifests, effects)` returns just the names, for logging what
a gate will stop or asserting in a test that a newly registered tool is covered.

---

## ApprovalGate

```python
store = InMemoryApprovalStore()
gate = ApprovalGate(policy=ApprovalPolicy.require_for("exec.*"), store=store)  # store is required

result = gate.check("exec.bash", requester_id="agent-1", context={"cmd": "ls"})
# None — pending. AUTO/DENY return an ApprovalResult with
# request_id ("auto" / "deny"), approved, approver_id (None), timestamp, reason.

request_id = gate.last_request_id
gate.approve(request_id, approver_id="approver-1", reason="looks good")  # -> ApprovalResult
# gate.deny(request_id, approver_id="approver-1", reason="not authorised")
print(gate.poll(request_id).reason)   # looks good  (poll returns None while pending)
```

`approve()` and `deny()` decide only a request that exists and is still
pending, and **a decision is final**. Each raises, and records nothing:

| Raised | When | Is a |
|---|---|---|
| `UnknownApprovalRequest` | no request with that id | `KeyError` |
| `ApprovalNotPending` | the request was already approved or denied, or has expired | `ValueError` |
| `ApproverNotAllowed` | the approver isn't in the rule's `approver_ids` (see above) | `PermissionError` |

A denied request can't later be approved, or the reverse.
`InMemoryApprovalStore.resolve()` also refuses a second result under its lock,
so when two deciders race, exactly one decision lands and the other gets
`ApprovalNotPending`. Through 0.2.0 a result was written for any id, even one
never created, and a later call replaced an earlier decision (#7).

---

## Pairing codes

```python
from nodus_approvals import PairingStore, generate_code

pairing = PairingStore()
code = pairing.issue("peer-abc", ttl_seconds=300)  # e.g. "847291"; replaces any earlier code for the peer
entry = pairing.validate(code)                     # PairingEntry | None
pairing.approve(code)                              # True if the code was found and unexpired
print(pairing.is_approved("peer-abc"))             # True
pairing.expire_old()                               # drops expired entries, returns the count
```

`generate_code(length=6)` produces a cryptographically random numeric code
(`issue()` always uses 6 digits). Expired entries are excluded from `validate`,
`approve` and `is_approved`. A `PairingEntry` has `code`, `peer_id`, `created_at`,
`expires_at` and `approved`.

---

## InMemoryApprovalStore

```python
from nodus_approvals import InMemoryApprovalStore, ApprovalRequest

store = InMemoryApprovalStore()
req = ApprovalRequest.create(action="admin.delete", requester_id="u1")
store.save(req)
store.get(req.id)                    # the ApprovalRequest
store.pending()                      # unresolved, unexpired requests
store.get_result(req.id)             # ApprovalResult | None
store.expire_old()                   # drops expired unresolved requests, returns the count
```

`ApprovalRequest.create(action, requester_id, context=None, *, expires_at=None,
metadata=None)` fills in `id` and `created_at`. The `ApprovalStore` protocol is
`save`, `get`, `resolve`, `get_result`, `pending` and `expire_old`.

---

## Compatibility

Code depends on this package in two ways: callers of the gate and the
policies, and stores that implement the `ApprovalStore` protocol.
claudecodenodus does both, with a durable file-backed store.

**The store protocol** the gate calls: `save(request)`, `get(request_id)`,
`resolve(request_id, result)`, `get_result(request_id)`, `pending()` and
`expire_old()`, over the dataclasses `ApprovalRequest` (`id`, `action`,
`requester_id`, `context`, `created_at`, `expires_at=None`, `metadata={}`) and
`ApprovalResult` (`request_id`, `approved`, `approver_id=None`, `timestamp`,
`reason`).

The gate calls `resolve()` only for a request that exists and has no result,
but checking then writing is two steps. A store shared between processes or
threads should therefore also refuse an already-resolved id in `resolve()`
itself, atomically, by raising `ApprovalNotPending` as `InMemoryApprovalStore`
does. A store that overwrites still works, but two concurrent decisions can then
both succeed.

**What callers rely on:**
- **Rules:** first match wins.
- **No match:** `resolve()` falls back to `REQUIRE`, never to `AUTO`.
- **`check()`'s return:** an `ApprovalResult` for `AUTO` and `DENY`, and `None`
  for `REQUIRE` and `PAIRING`.
- **`require_for_effects()`** refuses inputs that would gate nothing.

**What counts as breaking:**

| Change | Effect on existing code | Kind |
|---|---|---|
| The gate calls a new store method, or a request/result field is added without a default | Every custom store, or construction, breaks | Breaking |
| A field or method removed or renamed | Callers and stores break | Breaking |
| `check()` returns something different for a mode | Callers that test for `None` mis-route | Breaking |
| **Enforcement loosened**: an action, approver or request refused before is now accepted (fallback, `DENY`, approver checks) | Not a compatibility question but a security one | Needs a security note |
| New policy factory, optional argument, or dataclass field with a default at the end | None | Compatible |

Before 1.0, a compatible change takes a patch release and a breaking change a
minor release (0.x → 0.x+1). A breaking change's CHANGELOG entry opens by saying
what breaks, and one that changes what gets approved also says so. CI's
`dependents` job runs claudecodenodus's approval tests against every change.

---

## Design

- **No required dependencies.** Pure stdlib (`fnmatch`, `secrets`, `threading`,
  `dataclasses`, `datetime`, `uuid`).
- **Thread-safe.** `InMemoryApprovalStore` and `PairingStore` use `threading.Lock`.
- **Pluggable storage.** Any class satisfying the `ApprovalStore` protocol works.

---

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -q
```

---

## License

MIT — see [LICENSE](LICENSE).
