# Task Files

One file per task, `T-001.md` to `T-052.md`, expanded in Phase 4 from the index in
`docs/plan/milestones.md`.

Each file contains:

| Section | Content |
|---|---|
| ID and title | Matches the index |
| Requirement IDs | Copied from `docs/spec/requirements.md`, no additions |
| Dependencies | Task IDs plus external prerequisites |
| Files to create or modify | Exact paths |
| Contracts touched | `docs/spec/contracts/*` entries, or `none` |
| Tests to write first | Test path plus the failing assertion, including edge cases |
| Steps | Failing test, run it, implement, run it, commit |
| Acceptance command | One command whose output proves the task |
| Definition of done | The seven items in `milestones.md` section 7 |
| Size | Half a day or less, otherwise split |

Status: not yet expanded. The index in `docs/plan/milestones.md` is authoritative until Phase 4
produces these files, and no implementation task starts before its file exists.
