# Task Files

54 task files, `T-001.md` to `T-054.md`, one per row of the index in `docs/plan/milestones.md`.
27 tasks per person.

Each file contains: ID, title, milestone, owner, size, requirement IDs, dependencies, contracts
touched, files to create or modify, tests to write first with the assertion each test makes, the
TDD steps, the acceptance command, the definition of done, and notes.

Rules

1. The index in `milestones.md` owns requirement mapping and dependencies. If a task file and the
   index disagree, the index wins and the file is corrected.
2. No implementation starts before its task file exists.
3. A task that cannot finish in half a day is split, and the split is recorded in the index.
4. `T-052` is the release task and depends on every other task in its milestone set.
5. Bonus requirements `BON-01` to `BON-07` are intentionally absent, per assumption A-10.

## File map

| Milestone | Tasks |
|---|---|
| M0 | T-001 to T-006 |
| M1 | T-007 to T-014, T-053, T-054 |
| M2 | T-015 to T-023 |
| M3 | T-024 to T-030 |
| M4 | T-031 to T-036 |
| M5 | T-037 to T-044 |
| M6 | T-045 to T-052 |
