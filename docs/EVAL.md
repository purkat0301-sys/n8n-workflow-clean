# What was measured

Run on 2026-11-29 with `eval/run_eval.py`. The measuring stick is **gitleaks 8.30.1**, a third-party secret scanner. gitleaks decides what counts as a finding; nothing was labelled by hand.
The corpus is 10,439 public community n8n workflow files from a third-party repository that publishes no license. It was used for measurement only: it is not in this repository, nothing was copied from it, and only aggregate counts are published.

The same files are scanned before and after cleaning with the default gitleaks rules. Two more properties are checked on every workflow:
the node names, node types and `connections` object are unchanged, and cleaning the cleaned output a second time changes nothing.

## All steps on

```
skipped steps: none
workflows: 10439   changed by clean: 10304
workflows touched per step: {'ids': 9907, 'pin-data': 9808, 'credential-ids': 6800, 'active': 801, 'static-data': 230, 'secrets': 159}
structure changed: 0   not idempotent: 0
gitleaks findings before: 398   after: 38   removed: 360 (90%)
rule                       before  after
generic-api-key               163     15
linkedin-client-id            145      4
jwt                            33      8
linkedin-client-secret         24      5
gcp-api-key                    12      0
airtable-api-key                6      2
aws-access-token                5      2
curl-auth-header                3      0
algolia-api-key                 2      0
twitter-api-key                 2      2
hubspot-api-key                 1      0
discord-client-id               1      0
curl-auth-user                  1      0
```

## Which step does the work

The same measurement with steps switched off (`--skip`). Compare the `after` lines with the 398 findings before cleaning.

```
skipped steps: ['active', 'credential-ids', 'ids', 'pin-data', 'static-data']
workflows: 10439   changed by clean: 159
workflows touched per step: {'secrets': 159}
structure changed: 0   not idempotent: 0
gitleaks findings before: 398   after: 117   removed: 281 (71%)
rule                       before  after
generic-api-key               163     79
linkedin-client-id            145      4
jwt                            33     18
linkedin-client-secret         24      5
gcp-api-key                    12      0
airtable-api-key                6      2
aws-access-token                5      5
curl-auth-header                3      0
algolia-api-key                 2      0
twitter-api-key                 2      2
hubspot-api-key                 1      1
discord-client-id               1      1
curl-auth-user                  1      0
----
skipped steps: ['active', 'credential-ids', 'ids', 'secrets', 'static-data']
workflows: 10439   changed by clean: 9808
workflows touched per step: {'pin-data': 9808}
structure changed: 0   not idempotent: 0
gitleaks findings before: 398   after: 96   removed: 302 (76%)
rule                       before  after
generic-api-key               163     53
linkedin-client-id            145      4
jwt                            33     19
linkedin-client-secret         24      5
gcp-api-key                    12      8
airtable-api-key                6      2
aws-access-token                5      2
curl-auth-header                3      0
algolia-api-key                 2      1
twitter-api-key                 2      2
hubspot-api-key                 1      0
discord-client-id               1      0
curl-auth-user                  1      0
----
```

Reading it: on its own, the `secrets` step takes the count from 398 to 117, and `pin-data` alone from 398 to 96. They remove different findings, and together they leave 38. The `ids`, `credential-ids`, `active` and `static-data` steps are not about scanner findings (they remove instance ids, credential ids, the active flag and run state), so this measurement says nothing about them beyond "structure unchanged".

## Pinned data kept and scrubbed (`--scrub-pin-data`, added 2026-11-30)

Run on 2026-11-30 on the same corpus with the same gitleaks 8.30.1: all steps on, but pinned data kept and masked instead of removed.

```
skipped steps: none   pinned data: scrubbed, not removed
workflows: 10439   changed by clean: 10092
workflows touched per step: {'ids': 9907, 'credential-ids': 6800, 'active': 801, 'pin-data': 261, 'static-data': 230, 'secrets': 159}
structure changed: 0   not idempotent: 0
gitleaks findings before: 398   after: 51   removed: 347 (87%)
rule                       before  after
generic-api-key               163     26
linkedin-client-id            145      4
jwt                            33      8
linkedin-client-secret         24      5
gcp-api-key                    12      0
airtable-api-key                6      2
aws-access-token                5      2
curl-auth-header                3      0
algolia-api-key                 2      0
twitter-api-key                 2      2
hubspot-api-key                 1      1
discord-client-id               1      1
curl-auth-user                  1      0
```

Reading it: keeping the pinned data leaves 51 findings instead of 38, so removing pinned data stays the safer default. The rule for keys that end in token / secret / key / hash (for example `sessionKey`, `cart_token`) was added after a first run on this corpus left 81 findings, so this is an in-sample number as well. gitleaks does not look for email addresses or phone numbers, so this run says nothing about how well those are masked; the unit tests cover the shapes listed in the README.

## What remains

38 findings remain after cleaning, across 13 rules. gitleaks was run with its own redaction, so the values are not in the report, and the 38 were not reviewed one by one. By rule and by the shape of the line they are:
key-like field names holding a value this tool does not recognise (`outputKey`, `websiteKey`, `sessionKey`, `userKey`, `teamKey`), 8 JWT-shaped strings, a few `aws-access-token` and `airtable-api-key` matches, and several matches for `linkedin-client-id` and `-secret` or `twitter-api-key` that sit in free text, where the scanner pattern is broader than a real credential.
Some are therefore false positives and some are secrets this tool misses. We have not measured which is which.

## Caveats

- This is an in-sample result. The tool's secret patterns were written and then corrected while looking at the scanner's residual findings on this same corpus (for example, `apikey=` values inside expression URLs were found that way and are now handled, with a test). There is no held-out set, so 38 is not a prediction for your files.
- gitleaks is a pattern scanner. Fewer findings means fewer things it recognises, not that the files are safe.
- Cleaning changed 10,304 of 10,439 workflows, almost all by removing instance ids and pinned data. That is the intended behaviour, and it also means a cleaned workflow loses its sample output.
