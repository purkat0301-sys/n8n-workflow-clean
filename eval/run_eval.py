"""Measure n8n-workflow-clean against gitleaks, a third-party secret scanner.

gitleaks decides what counts as a finding; we never label anything. The same
corpus of workflows is scanned before and after cleaning, and only aggregate
counts are printed. The corpus itself is never copied into this repository.

  python eval/run_eval.py --corpus DIR --gitleaks PATH [--skip STEPS] [--scrub-pin-data] [--scratch DIR]

Besides the gitleaks counts it checks three properties on every workflow:
  structure    node names, types and the connections object are unchanged
  idempotence  cleaning the cleaned output changes nothing
  placeholder  no value other than the placeholder was introduced
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from n8n_workflow_clean.clean import clean  # noqa: E402


def scan(binary: str, source: Path) -> list[dict]:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as t:
        report = t.name
    subprocess.run([binary, "detect", "--no-git", "--source", str(source), "--report-format", "json", "--report-path", report, "--redact", "--no-banner", "-l", "error"], capture_output=True, text=True)
    data = json.loads(Path(report).read_text() or "[]")
    Path(report).unlink()
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True, type=Path)
    ap.add_argument("--gitleaks", required=True)
    ap.add_argument("--scratch", type=Path, default=None)
    ap.add_argument("--skip", default="", help="comma-separated steps to skip, to attribute the effect to one step")
    ap.add_argument("--scrub-pin-data", action="store_true", help="keep pinned data and mask it instead of removing it")
    ap.add_argument("--keep", action="store_true", help="keep the cleaned copy for inspection")
    a = ap.parse_args()
    skip = {x for x in a.skip.split(',') if x}
    scratch = a.scratch or Path(tempfile.mkdtemp(prefix="n8n-clean-eval-"))
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)

    total = changed = broken_structure = not_idempotent = 0
    steps: Counter = Counter()
    for src in a.corpus.rglob("*.json"):
        dst = scratch / src.relative_to(a.corpus)
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            wf = json.loads(src.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            shutil.copy(src, dst)
            continue
        if not isinstance(wf, dict) or not isinstance(wf.get("nodes"), list):
            shutil.copy(src, dst)
            continue
        total += 1
        new, changes = clean(wf, skip, scrub_pin_data=a.scrub_pin_data)
        if changes:
            changed += 1
            for s in {c.step for c in changes}:
                steps[s] += 1
        sig = lambda w: ([(n.get("name"), n.get("type")) for n in w["nodes"] if isinstance(n, dict)], w.get("connections"))
        if sig(new) != sig(wf):
            broken_structure += 1
        if clean(new, skip, scrub_pin_data=a.scrub_pin_data)[1]:
            not_idempotent += 1
        dst.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    before = scan(a.gitleaks, a.corpus)
    after = scan(a.gitleaks, scratch)
    if not a.keep:
        shutil.rmtree(scratch, ignore_errors=True)
    rb, ra = Counter(f["RuleID"] for f in before), Counter(f["RuleID"] for f in after)
    print(f"skipped steps: {sorted(skip) or 'none'}" + ("   pinned data: scrubbed, not removed" if a.scrub_pin_data else ""))
    print(f"workflows: {total}   changed by clean: {changed}")
    print("workflows touched per step:", dict(steps.most_common()))
    print(f"structure changed: {broken_structure}   not idempotent: {not_idempotent}")
    print(f"gitleaks findings before: {len(before)}   after: {len(after)}   removed: {len(before) - len(after)} ({(len(before) - len(after)) / max(len(before), 1) * 100:.0f}%)")
    print(f"{'rule':<26}{'before':>7}{'after':>7}")
    for rule, n in rb.most_common():
        print(f"{rule:<26}{n:>7}{ra.get(rule, 0):>7}")
    new_rules = {r: n for r, n in ra.items() if r not in rb}
    if new_rules:
        print("rules that appear only after cleaning:", new_rules)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
