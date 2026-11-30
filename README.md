> **About to commit or share an n8n workflow export? Start here.**
> n8n-workflow-clean removes what should not leave your instance (pinned sample data, run state, instance ids, hard-coded secrets) and leaves everything that makes the workflow work. Offline, no dependencies, `--check` for CI.

<div align="center">

# n8n-workflow-clean

**Make n8n workflow exports safe to commit, review and share.**

[![CI](https://github.com/purkat0301-sys/n8n-workflow-clean/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/n8n-workflow-clean/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/check.svg" alt="n8n-workflow-clean --check listing the nine changes it would make to an example workflow" width="900">

<sub>Real output on the made-up workflow in <a href="examples">examples/</a>, made with <a href="https://github.com/purkat0301-sys/readme-shots">readme-shots</a>. Pairs with <a href="https://github.com/purkat0301-sys/n8n-workflow-lint">n8n-workflow-lint</a> (find problems) and <a href="https://github.com/purkat0301-sys/n8n-workflow-diff">n8n-workflow-diff</a> (review changes).</sub>

</div>

---

## Why

An n8n export is more than the workflow. It carries the data you pinned while testing (often real customer rows), the state the last
run left behind, ids that only exist on your instance, and whatever you pasted into an HTTP header while trying something out. All of that lands in git
or in a shared template unless someone remembers to remove it by hand.

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/n8n-workflow-clean

n8n-workflow-clean flow.json > flow.clean.json   # one file to stdout, changes listed on stderr
n8n-workflow-clean workflows/ --write            # clean every workflow under a folder in place
n8n-workflow-clean workflows/ --check            # CI: exit 1 if anything would change
```

Files in a folder that are not workflows are ignored. `--out DIR` writes cleaned copies elsewhere, and `-` reads stdin.

## What it does

Each step has a name; `--skip pin-data,active` switches steps off.

| Step | What changes |
|---|---|
| `pin-data` | Removes `pinData` (saved sample output). With `--scrub-pin-data` it keeps it and masks emails, phone numbers and secrets inside |
| `static-data` | Removes `staticData` (cursors, last-seen ids and other run state) |
| `ids` | Removes the workflow `id`, `versionId`, `meta.instanceId`, timestamps, owner and project info, and each node's `webhookId` |
| `credential-ids` | Keeps a credential's type and name, drops its instance-specific id |
| `active` | Sets `active` to `false`, so importing a file never starts triggers on its own |
| `secrets` | Replaces hard-coded secrets in node parameters with `REPLACE_ME` (`--placeholder` to change it): known token shapes, `Authorization` and `x-api-key` style header and query pairs, `apiKey`/`password`/`token` fields, `://user:password@`, and `api_key=...` in URLs and code |

It does not touch node order, positions, parameters other than the secret ones, expressions or connections. Expressions (`={{ ... }}`), placeholders and short values are left alone, and cleaning an already clean file changes nothing. Every change is listed with its location and kind, never with the secret itself.

## Keep sample data, without the personal data

Templates often need their pinned sample output to make sense. `--scrub-pin-data` keeps it and masks what should not be shared:

- emails become `email-1@example.com`, `email-2@example.com`, ... (the same address always gets the same number)
- phone numbers become `PHONE-1`, `PHONE-2`, ...: values under phone-like keys, and `+` international numbers in text
- token shapes, Bearer values and random-looking values under keys such as `password`, `apiKey`, `sessionKey`, `cart_token` become `REPLACE_ME`

Ids, amounts, dates and other text are left as they are, so review the result before you publish: names, addresses and anything without a recognisable shape stay visible. Removing pinned data (the default) is still the safer choice.

## Use it in CI or pre-commit

```yaml
- run: pip install git+https://github.com/purkat0301-sys/n8n-workflow-clean
- run: n8n-workflow-clean workflows/ --check
```

Exit codes: `0` nothing to change, `1` `--check` found changes, `2` unreadable input or nothing to clean.

## What was measured

[docs/EVAL.md](docs/EVAL.md) has the numbers. gitleaks, a third-party scanner, decides what counts as a finding; nobody here labelled anything. On 10,439 public community workflows (used for measurement only, not included here):

- gitleaks reported **398** findings in the original files and **38** after cleaning (90% fewer). Cleaning with only the `secrets` step leaves 117; with only `pin-data`, 96. They remove different findings.
- On every one of the 10,439 workflows, node names, node types and connections were identical after cleaning, and a second pass changed nothing.
- The 38 findings that remain are listed by rule in the EVAL file. We did not review them one by one: some are free text that matches a broad scanner pattern, and some are secrets this tool misses. This is an in-sample result, because the patterns were corrected while looking at the same files; it is not a prediction for yours.
- With `--scrub-pin-data` (pinned data kept and masked) gitleaks reported **51** findings after cleaning instead of 38, because some pinned values have no shape this tool recognises.
- 56 unit tests, on Python 3.10 to 3.13.

## Limits

- It reads files, not a running n8n. It cannot know which credential or webhook URL is sensitive for you.
- Secret detection is pattern based, so it misses secrets with no recognisable shape. Review the diff before you publish; `n8n-workflow-diff` is built for that.
- Webhook paths stay as they are. A guessable or secret-looking path is a design question, not something to rewrite.
- Cleaning pinned data also removes the sample output that some templates use to explain themselves. Use `--scrub-pin-data` to keep it with emails, phone numbers and secrets masked, or `--skip pin-data` to keep it untouched, and review it first. Scrubbing does not find names, postal addresses or secrets with no recognisable shape.
- It formats output as 2-space JSON like the n8n editor's download; the original formatting is not kept.

## Compared with other options

- General secret scanners such as [gitleaks](https://github.com/gitleaks/gitleaks) find secrets in any file and can fail a CI run, but they do not rewrite a workflow or know about `pinData` and instance ids. We use gitleaks here as the measuring stick, not as a competitor.
- [n8n-workflow-lint](https://github.com/purkat0301-sys/n8n-workflow-lint) (ours) reports hard-coded secrets and sensitive pinned data without changing anything. Use it to find, and this tool to fix.
- A GitHub search on 2026-11-29 for n8n sanitize and n8n export clean found repositories that describe their own workflows as "sanitized", and no tool for it. That is a search result, not a guarantee that none exists.

## Develop

```bash
python -m pip install -r requirements-dev.txt -e .
python -m pytest
```

Dependencies are pinned in `requirements-dev.txt`, and the workflow actions are pinned to commit SHAs. Plan: [ROADMAP.md](ROADMAP.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE).
