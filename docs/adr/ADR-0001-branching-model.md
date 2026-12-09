# ADR-0001: Branch and Release Model

- Status: Accepted
- Date: 2026-12-09

## Context

Fresh repository, single maintainer now, small team later. Needs a production branch that stays
deployable, a place to validate releases before production, and an integration branch where
short-lived feature work lands without blocking others.

## Decision

Three long-lived branches with a strict promotion path:

- `main` — production only, never pushed to directly.
- `staging` — pre-release validation, mirrors what is about to ship.
- `develop` — integration branch and the default branch; all feature branches start here.

Short-lived branches use prefixes `feat/`, `fix/`, `chore/`, `docs/`, `exp/` and are deleted
after merge. Work flows `feature -> develop -> staging -> main`, with releases tagged `vX.Y.Z`
on `main`.

## Alternatives

- **Trunk-based with feature flags.** Lower branch overhead, but requires CI maturity and flags
  we do not have yet; a staging gate is cheaper right now.
- **`main` + short-lived branches only.** Removes a layer, but loses a stable integration point
  for multiple contributors and complicates release rehearsals.
- **Per-developer long-lived branches.** Merge conflicts and unclear source of truth; rejected.

## Consequences

Benefits: `main` remains deployable, staging catches integration regressions, contributors are
not blocked by each other.

Trade-offs: three-way merges and back-merges after hotfixes; drift risk if `staging` sits idle.

Future: revisit toward trunk-based once CI, automated tests, and feature flagging exist. Enable
branch protection on all three branches as soon as more than one person pushes.

## Evidence

- `CONTRIBUTING.md` — operational rules for the model.
- GitHub branches `main`, `staging`, `develop` exist; `develop` is the default branch.
