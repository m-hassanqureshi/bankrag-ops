# ADR-0002: Domain and Dataset Snapshot

- Status: Accepted
- Date: 2026-12-10

## Context

Assignment section 4 names an insurance policy corpus. The project brief names banking and fintech
policy Q&A. Both are defensible, but only one corpus can be pinned, chunked, embedded and evaluated
inside the time budget. `docs/spec/assumptions.md` Q-01 and Q-02 held this open and blocked every
evaluation number downstream. The instructor confirmed that any dataset is acceptable, so the
domain is a project decision rather than an external constraint.

The domain also has to support what the requirements already assume: policy coverage, exclusions,
eligibility, and claim or dispute procedures across at least two issuers (DATA-02). Banking and
fintech documents add tables (schedules of charges, profit rates, fee slabs), which exercise
chunking and citation handling rather than only prose (ING-02, QRY-06).

The corpus cannot be a live feed. Evaluation, experiments and the load tests all need the same
bytes on every run, otherwise a score change cannot be attributed to a configuration change.

## Decision

Corpus: banking and fintech policy documents.

| doc_type | Content |
|---|---|
| circular | SBP circulars and directives |
| terms | Bank terms and conditions |
| charges | Schedules of charges, fee slabs, profit rates |
| wallet_terms | Wallet and fintech issuer terms |

The corpus is a frozen snapshot owned by this repository. `data/manifest.csv` is the single source
of documents, with columns `url`, `bank`, `doc_type`, `title`, `retrieval_date`, `sha256`,
`licence`, `local_path`, `doc_id` (DATA-01, DATA-06).

`scripts/download_dataset.py` fetches each manifest URL, computes SHA-256 and refuses to write a
file whose hash differs from the manifest row. Ingestion applies the same guard again and rejects
the file, logging both the expected and the observed hash (ING-11). The parser version and the
snapshot hash are recorded per run so a result points at exact input bytes (DATA-04, ING-01).

The README states the snapshot date and the manifest location (DATA-06, SUB-02). Restricted or
non-redistributable documents are fetched by URL plus checksum and are never committed; only
redistributable files live in the repository (DATA-05). `data/raw/SOURCES.md` records why each
source is or is not committed.

The evaluation set is written against this corpus: at least 50 questions with verified reference
answers and source `doc_id` plus `page`, including unanswerable and irrelevant categories
(DATA-03, EVAL-04).

## Alternatives

- Insurance corpus per assignment section 4. Lowest grading risk on paper, but the whole spec, the
  payload field naming and the evaluation set are already banking-shaped, so switching now rewrites
  DATA-02, DATA-03 and the experiments. Rejected; kept as a candidate only.
- Mixed insurance plus banking as two arms. Doubles corpus work, splits the question budget across
  two domains, and adds a second snapshot to verify for no core-milestone gain. Rejected for core
  scope; may appear later as a single bonus experiment arm if time allows.
- Scraped live pages at query time. No snapshot means no reproducible hash, which breaks DATA-01,
  DATA-04 and EXP-04, and any content change looks like a retrieval regression. Rejected.
- Instructor-curated snapshot if one exists. Preferred if it materialises, because it removes the
  licensing question, but none has been supplied, so the project freezes its own.

## Consequences

Benefits: one domain across spec, corpus, evaluation set and report; tables in charge schedules
force real chunking and citation behaviour instead of prose-only all the way through; the manifest
hash makes every evaluation and load result reproducible and comparable (EXP-04).

Trade-offs: licensing prevents committing some documents, so a clean checkout needs network access
and a working download script before ingestion runs. Grading on a host without that access needs
the fetched files pre-staged. Corpus assembly is now project work, not an inherited artefact.

Risks:
- Document licensing and redistribution. Mitigation: commit only clear licences, keep restricted
  files fetch-only, record `licence` per row, and state the restriction in the README.
- A source URL changes content or disappears. Mitigation: hash mismatch is a hard rejection, not a
  warning, so a silent corpus change cannot enter the index (ING-11).
- Coverage may be thinner than an instructor-curated set. Mitigation: a DATA-02 coverage check
  across two issuers before the snapshot is frozen, and a manifest review before M2 closes.
- The snapshot date and the retrieval dates drift apart if files are fetched at different times.
  Mitigation: one fetch pass writes all rows, and the README states the single snapshot date.

## Evidence

Requirements: DATA-01, DATA-02, DATA-03, DATA-04, DATA-05, DATA-06, ING-11, EXP-01.
Spec: `docs/spec/requirements.md` (DATA block, ING-11, EXP-01), `docs/spec/assumptions.md`
(Q-01, Q-02, A-05, A-12), `docs/spec/instructor-confirmation.md`.
