# The site of the user pages

Date: 2026-12-30
Status: Accepted

## Context

The user pages stood in `docs/user/`, and a reader opened them on GitHub. They had no sidebar and no search. GitHub Pages served the sample report alone, because [`2026-12-30-the-sample-report-of-the-repository.md`](./2026-12-30-the-sample-report-of-the-repository.md) limits the upload to `docs/sample-report/`. The top address of the site, `https://fortunelabs-io.github.io/flb-bolis/`, therefore returned a page that states "not found".

If nothing was decided, the project would have a public address without a page, and the guide would stay a folder of files.

## Alternatives considered

For the place:

- The folder on GitHub alone, which needs no tool. It has no sidebar and no search of its own.
- The GitHub wiki, which sits outside pull request review and CI. Search engines index it only from 500 stars on, and the repository had 0.
- GitHub Pages, built from `docs/user/`, which keeps one source and adds the sidebar and the search.

For the generator:

- Material for MkDocs 9.8.3, which is mature. It receives critical fixes only, and its support ends on 2027-05-05.
- Zensical 0.1.8, which the same team maintains as the successor. PyPI lists it as beta. It built the six pages in strict mode, and it reads the same `mkdocs.yml`.

## Decision

**The site.** GitHub Pages serves the user pages at the top of the site. The pages of `docs/user/` stay the only source, and they stay readable on GitHub.

**The generator.** Zensical builds the site. `docs/site/requirements.txt` pins one exact version.

**The build.** `host/tools/build_site.py` adapts a copy of the pages and changes no page of the repository. A broken link between two pages stops the build. The Checks workflow builds the site on a pull request that changes it, and the Pages workflow builds and publishes it from `main`.

**The sample report.** The site also holds `bolis-3.html` and `bolis-3.json` at the addresses that they had before.

**The permissions.** The job that installs the generator holds no write permission. A second job publishes the result.

This record amends [`2026-12-30-the-sample-report-of-the-repository.md`](./2026-12-30-the-sample-report-of-the-repository.md) in the sentence that the workflow uploads `docs/sample-report/` and no other directory. That record keeps `Status: Accepted`.

## Consequences

- A reader opens the guide at the address of the project, with a sidebar and a search.
- A merge to `main` that changes a page changes the public site. The site shows the pages of `main` and not the pages of a release.
- The site makes no request to another server.
- The host package gains no dependency.
- A new page needs an entry in `docs/site/mkdocs.yml`, and a host test reports a missing entry.
- Zensical is a 0.x release, so a new version can change the result. A change of the pin needs a look at the site.
- A return to Material for MkDocs stays possible while it has support, because both tools read the same configuration.
