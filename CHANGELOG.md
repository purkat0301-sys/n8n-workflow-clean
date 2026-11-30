# Changelog

Dates are Asia/Shanghai.

## [0.2.0] - 2026-11-30
- `--scrub-pin-data`: the `pin-data` step keeps pinned data and masks it instead of removing it. Emails become numbered `@example.com` addresses (the same address keeps the same number), phone numbers become `PHONE-n` (values under phone-like keys, and `+` international numbers in text), and token shapes, Bearer values and random-looking values under secret-like keys become the placeholder. Ids, amounts, dates and other text are unchanged; the result is idempotent.
- `eval/run_eval.py --scrub-pin-data`; docs/EVAL.md has the gitleaks counts for this mode (51 findings left, against 38 when pinned data is removed). 7 new tests (56 in total).

## [0.1.0] - 2026-11-29
- Six named steps: `pin-data`, `static-data`, `ids`, `credential-ids`, `active`, `secrets`.
- Stdout, `--write`, `--out DIR` and `--check` modes; `--skip`, `--placeholder`, `--indent`.
- Idempotent; structure (nodes, types, connections) is never changed. Evaluation against gitleaks in docs/EVAL.md.
