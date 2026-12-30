# The sample report of the repository

Date: 2026-12-30
Status: Proposed

## Context

Specification section 6 stated that the repository shows a mockup until a verification pair passes. The pair of run 3 and run 4 passed on 2026-12-25 ([`evidence/2026-12-25-the-second-run-of-the-new-pair.md`](../../evidence/2026-12-25-the-second-run-of-the-new-pair.md)). The reason for the mockup therefore ended, and no source stated what takes its place, where it goes, or which run it shows.

Two sources differed. Section 12 of the specification asked the repository for a labeled mockup report. The done condition of the first release asked for one real report in place of the mockup.

The repository held no report of a run. [`evidence/README.md`](../../evidence/README.md) kept run records and reports out of `evidence/`. [`host/tests/data/`](../../host/tests/data/README.md) held the records of run 1 and run 2 as test data, and no source stated whether another record belongs in the repository.

A report cannot stand alone. Every number in it links to the run record beside it ([`2026-11-16-the-drift-band-and-the-record-link-of-a-report.md`](./2026-11-16-the-drift-band-and-the-record-link-of-a-report.md)), so a report without its record holds links that do not open.

A report in the repository was also not a page that a reader can open. GitHub shows the source text of an HTML file, and its raw address serves the file as `text/plain`. The mockup had the same limit. GitHub Pages was off for this repository on 2026-12-30.

If nothing was decided, the README would keep a mockup in place of a result that reproduced, and a reader who followed its link would meet source text.

## Alternatives considered

For the artifact:

- Keep the mockup alone, which shows placeholders although a pair passed.
- Keep the mockup beside the real report, which maintains two pages that show the same sections.
- Replace the mockup with one real report and its record.

For the run:

- Run 4, which is the quieter run. The visits of 1 of its 28 swept conditions disagree `[derived]`.
- Both runs, which lets a reader compute the verdict with `bolis pair`. It adds a second record, and the evidence file already states the verdict and both hashes.
- Run 3. The visits of 4 of its 28 swept conditions disagree `[derived]`, so the report shows how Bolis treats a loss that did not repeat.

For the place in the repository:

- `evidence/`, whose files state the provenance of a session and are never edited. The report changes when the report builder changes.
- `host/tests/data/`, which holds test data that a reader of the README does not look for.
- A release asset, which no pull request reviews and which does not exist before the first release.
- `docs/sample-report/`, which holds the sample alone.

For the way a reader opens the report:

- A link to the file on GitHub, which shows source text.
- A picture of the report with links to download both files, which needs no setting. The picture has no links, and it becomes stale without a failed test.
- GitHub Pages from the `docs/` folder of `main`, which needs no workflow. It publishes every file of `docs/`.
- GitHub Pages from a workflow that uploads the sample folder, which publishes nothing else. It needs a second workflow and a setting of the repository.

## Decision

**The sample.** The repository holds one sample report, which is the report of run 3, and the run record of run 3. They replace the mockup.

**The place.** `docs/sample-report/` holds three files: `bolis-3.json`, `bolis-3.html`, and `README.md`. The two files of the run keep the names that the host gives them, so every record link resolves.

**The record.** `bolis-3.json` is the unedited file of the run. Its SHA-256 is `32217dbb077b484ffb57f932717afabd2f42037493a39f44f219728f72999cf0`, as [the evidence file of the run](../../evidence/2026-12-24-the-fill-check-on-a-node-and-the-first-run-of-the-new-pair.md) states. Git changes no line ending of the file, and a host test compares the hash.

**The report.** `bolis-3.html` is the output of the report builder for that record, with no manual edit. A host test builds the report from the record and compares it with the file. A change to the report builder that changes the page therefore updates the file in the same pull request.

**The text beside the report.** The report states no verdict on the pair ([`2026-11-18-the-verification-pair-in-a-report.md`](./2026-11-18-the-verification-pair-in-a-report.md)). `docs/sample-report/README.md` states that the pair passed and links to the evidence. It also states two limits:

- The result that reproduced is that no variable moved loss, on one bench, with one pair of ESP32-S3 nodes, at one baseline.
- The margin is narrow. In run 4, 2 more lost packets in one visit give another verdict `[derived]`.

**The published page.** GitHub Pages serves the sample. A workflow of its own uploads `docs/sample-report/` and no other directory, after a push to `main` that changes that directory, or after a manual start. That workflow alone holds the permission to write to Pages, and `checks.yml` keeps its read permission. The root `README.md` links to the published report and to `docs/sample-report/README.md`.

**The mockup.** `docs/mockup-report.html`, `host/src/bolis/mockup.py`, and `host/tests/test_mockup.py` leave the repository.

**Other run records.** A run record enters the repository as the sample or as test data in `host/tests/data/`. Every other record and report of a bench session stays outside, and its evidence file states the hash of the record.

**A later sample.** Another run replaces the sample only if it belongs to a verification pair that passed. A later pair that fails is published as a log entry, and it does not bring the mockup back.

This record amends two records, and each one keeps `Status: Accepted`:

- [`2026-10-01-reproducibility-verification.md`](./2026-10-01-reproducibility-verification.md), in the sentence that the mockup stays in place if the pair fails. The definition of a verification pair does not change.
- [`2026-11-18-the-verification-pair-in-a-report.md`](./2026-11-18-the-verification-pair-in-a-report.md), in the consequences that describe the mockup. The statement of the pair in a report does not change.

## Consequences

- A reader opens a real report from the README and follows each number to its record.
- The sample shows a run in which no variable moved loss. It does not show how a report names a variable.
- A reader who opens the published report from another link does not see the verdict or its margin. The report states that it gives no verdict.
- The run record of run 3 is public, with its start time, its end time, and its declared geometry. Git keeps the file in its history after a later removal.
- Pages needs one setting outside the repository: its source is GitHub Actions. The workflow fails until that setting exists, so the setting comes before the merge.
- The published page depends on GitHub. The host CLI stays offline, and the report makes no network request.
- The address of the published report holds the run ID, so a later sample has another address.
- The redesign of the report changes the sample again.
- The host package no longer carries the mockup module.
- Sections 6 and 12 of the specification, section 8 of [`docs/design.md`](../design.md), `evidence/README.md`, and the root `README.md` change together with the files, after this record reaches `Accepted`. The next version of the thinkbook follows.
- The change that adds the files does not merge while this record carries `Proposed`.
- Watch whether a person who did not run the sweep opens the report from the README and states its result.
