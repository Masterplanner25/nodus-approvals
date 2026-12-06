# nodus-approvals — Claude instructions

## What this is, and where it sits

Human-in-the-loop approval: `ApprovalPolicy` (ordered fnmatch rules, first match wins;
`resolve()` falls back to `REQUIRE`), `ApprovalGate` (`check` / `approve` / `deny` /
`poll`), `InMemoryApprovalStore`, and `PairingStore` (6-digit peer-pairing codes). Since
0.2.0, `ApprovalPolicy.require_for_effects()` builds a policy from what tools *declare*.
Pure stdlib. Published to **PyPI** as `nodus-approvals`.

It does **not** depend on `nodus-lang` and is **not** a registered dependent (absent
from `tools/nodus_lang_dependents.json` in `C:\dev\Coding Language`). Its effect
vocabulary is the caller's: it mentions `nodus_lang_schema.VALID_EFFECTS` in docs but
imports nothing from nodus-lang.

Who uses it: `claudecodenodus` (`C:\dev\claudecodenodus`, `requirements.txt` pins
`nodus-approvals>=0.2.0`) imports `ApprovalGate`, `ApprovalPolicy` and
`nodus_approvals.request.ApprovalRequest` / `ApprovalResult`. It asked for
`require_for_effects` (issue #1) and replaced its own `src/policy.py` with it. Its
`src/approval_store.py` implements the `ApprovalStore` protocol. `nodus-agent`'s
`AgentExecutor` used to take an `approvals=` argument and never call it; nodus-agent
0.2.0 removed it (its #2), so nothing there uses this package.

## Running and testing

```powershell
cd C:\dev\nodus-approvals
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
```

The language repo's `.venv` has this package installed editable.

**CI** (`.github/workflows/ci.yml`, since 2026-12-06) has two jobs:
- **`test`**, the required status check on `main` (branches up to date, applied to
  admins). It runs pytest on Python 3.11, 3.12 and 3.13, the versions the classifiers
  list; a new classifier needs a matching version in the job. It builds the wheel and
  sdist and runs `twine check`. From `/tmp`, it installs the wheel and checks that it
  ships `py.typed` and `LICENSE`, and that a `REQUIRE` action is held until
  `approve()`. If the job is renamed, the protection rule has to change with it.
- **`dependents`**, not required. It clones claudecodenodus, installs its
  `requirements.txt` and then this checkout over it, and runs its approval-related
  tests (`test_approval_api`, `test_runtime`, `test_exactly_once`, `test_cross_process`,
  `test_memory`; about 40 s, offline).

Ruff is not configured here and
`ruff check .` reports unused imports (`pairing.py`, `tests/test_gate.py`).

That `.venv`'s editable install was made at 0.1.0, so `pip show nodus-approvals` reports
0.1.0 while the code it loads is this checkout. The metadata is stale; the code is not.

## Rules (each from this repo's history)

- **A policy factory never returns a policy that gates nothing.** `require_for_effects`
  raises `ValueError` for an effect no manifest declares, an empty effect set, a bare
  string where a collection is meant, and a manifest that declares a gated effect but has
  no usable name. A typo like `"fs.wrte"` is otherwise indistinguishable from "nothing
  needs approval". The escape hatch is explicit: intersect with `declared_effects()`,
  then `allow_all()` if empty. Keep that property in any new factory.
- **Falsify refusal tests against the naive implementation.** The six refusal tests in
  `tests/test_policy_effects.py` were run against
  `require_for(*names) if names else allow_all()` first and are red against it
  (CHANGELOG 0.2.0). Do the same for a new one.
- **The no-match fallback is `REQUIRE`, and the method is `resolve()`.** 0.2.0 corrected
  docs that described an `evaluate()` that never existed, with a `DENY` fallback.
- **Code against `nodus_approvals/`, and run an example before documenting it.** Until
  2026-12-05 the README and the 0.1.0 CHANGELOG entry described a `store`-less
  `ApprovalGate`, a `.pending` result, `list_pending()` and a `PairingStore` with
  constructor arguments, none of which ever existed.

## Version: one place

`pyproject.toml` (`version =`). There is no `__version__` in the package. The README's
**Status** line and `llms.txt` repeat it in prose; both say 0.3.0 today.

## Release

Published on PyPI (0.1.0, 0.2.0, 0.3.0). 0.2.0 went: feature PR, then a `release/0.2.0` PR
(#3), upload, then tag `v0.2.0` and its GitHub release. There is no `v0.1.0` tag;
`CHANGELOG.md` links 0.1.0 to its PyPI page.

1. `CHANGELOG.md` `[Unreleased]` → `[X.Y.Z] — date`; bump `pyproject.toml`, the README
   Status line and `llms.txt`.
2. Run the suite. PR to `main` and merge it (`main` requires a PR).
3. Clear `dist/` (it holds the 0.2.0 build), then `python -m build` from a clean tree and
   `python -m twine check dist/*`.
4. `python -m twine upload dist/*` (account-scoped token in `~/.pypirc`).
   **Never write a token into any file in any repo.**
5. Tag `vX.Y.Z` and create the GitHub release **only after** the upload succeeds.
6. `pip install nodus-approvals==X.Y.Z` in a fresh venv to confirm. PyPI's JSON API and
   simple index lag for minutes after an upload; that is not a failed upload.

**SemVer:** 0.2.0 was a minor for an added factory; 0.3.0 a minor because `approve()` /
`deny()` calls that used to succeed now raise (#6, #7).

## Repo mechanics

- **Default branch is `main`**, the only branch on origin.
- Branch, PR, the user merges. Commit with the
  `Co-Authored-By: Claude <model you are running> <noreply@anthropic.com>` trailer.
- A commit or PR body with `fix`/`close`/`resolve` before `#N` closes issue N on merge,
  even after "not". Only use them for issues the change resolves.
- `CHANGELOG.md` entries go in `[Unreleased]` in the same PR as the change.
- `Session Handoff Summary.md` at the root is gitignored: local notes on where work
  stopped, replaced each session, never committed.
- Write files containing backslashes with the editor tools, not shell heredocs.
