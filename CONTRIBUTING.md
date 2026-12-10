# Branching and Release Flow

## Long-lived branches

| Branch    | Role        | Deploys to          | Direct pushes |
|-----------|-------------|---------------------|---------------|
| `main`    | production  | prod                | never         |
| `staging` | pre-release | staging / QA        | never         |
| `develop` | integration | dev environment     | small fixes only |

New work branches from `develop`. Code only moves upstream: `feature -> develop -> staging -> main`.

```
feature/x ──┐
            └─> develop ──> staging ──> main
```

## Short-lived feature branches

Naming:

```
feat/<slug>        new capability
fix/<slug>         bug fix
chore/<slug>       tooling, deps, housekeeping
docs/<slug>        documentation only
exp/<slug>         throwaway spike, never merged
```

Rules:

- Branch from `develop`, keep it alive for days, not weeks.
- One concern per branch; rebase on `develop` rather than letting it drift.
- Open a PR into `develop` early, keep it a draft until it is reviewable.
- Delete the branch after merge.

## Promotion

1. `develop` → `staging` PR: integration test gate, no new features added in the PR itself.
2. `staging` → `main` PR: release only. Tag `vX.Y.Z` after merge.
3. Hotfixes branch from `main` as `fix/<slug>`, merge into `main`, then back-merge into `staging` and `develop`.

## Release tagging

```
git tag -a v0.1.0 -m "v0.1.0" && git push origin v0.1.0
```

## Commit messages

`type(scope): summary` - types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `perf`, `ci`.
