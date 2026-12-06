# Contributing to nodus-approvals

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-approvals.git
cd nodus-approvals
pip install -e ".[dev]"
```

## Running tests

```bash
pytest tests/ -q
```

## Code style

- Python 3.11+
- No required external dependencies (stdlib only)
- Type hints on all public functions

## Approval rules are security rules

This package decides whether an agent action runs. When changing it:

- **A policy factory never returns a policy that gates nothing.**
  `require_for_effects` raises for an effect no manifest declares, an empty set,
  a bare string where a collection is meant, and a gated manifest with no usable
  name. A typo there would otherwise look like "nothing needs approval". Keep
  that property in any new factory.
- **Test a refusal against the naive implementation.** Each refusal test should
  fail against the obvious version that lacks the check, as the six in
  `tests/test_policy_effects.py` were shown to.
- **The no-match fallback is `REQUIRE`.** A change that lets something through
  that was held or refused before must say so in the PR and the CHANGELOG.

Read [Compatibility](README.md#compatibility) in the README before changing the
store protocol or what `check()` returns: other code implements and calls them.

## Submitting changes

`main` is protected. Every change goes through a pull request, including the
maintainer's.

1. Fork the repo, or create a branch from `main`.
2. Add tests for any new behaviour.
3. Add an entry under `## [Unreleased]` in `CHANGELOG.md`, in the same PR.
4. Open a pull request saying what changes and why.
5. CI (`.github/workflows/ci.yml`) runs two jobs:
   - **`test`**:
     - pytest on Python 3.11, 3.12 and 3.13;
     - builds the wheel and sdist and checks them with `twine check`;
     - installs the wheel in a clean venv and checks that a `REQUIRE` action
       waits for an approval.
   - **`dependents`**: claudecodenodus's approval tests against your branch.

   The PR can merge only when `test` passes and the branch is up to date with
   `main`. Use "Update branch" on the PR if it falls behind. `dependents` isn't
   required, but a failure there usually means a breaking change.
