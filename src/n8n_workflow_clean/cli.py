"""Command line: n8n-workflow-clean WORKFLOW.json [--write | --out DIR | --check]"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .clean import DEFAULT_PLACEHOLDER, STEPS, Change, clean


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="n8n-workflow-clean", description="Make n8n workflow exports safe to commit or share.")
    p.add_argument("paths", nargs="+", type=Path, help="workflow .json files or folders (searched recursively); use - for stdin")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--write", "-w", action="store_true", help="rewrite the files in place")
    mode.add_argument("--out", type=Path, metavar="DIR", help="write cleaned copies into DIR (same file names)")
    mode.add_argument("--check", action="store_true", help="change nothing; exit 1 if any file would change (for CI and pre-commit)")
    p.add_argument("--skip", default="", help=f"comma-separated steps to skip: {', '.join(STEPS)}")
    p.add_argument("--scrub-pin-data", action="store_true",
                   help="keep pinned data but mask emails, phone numbers and secrets in it (instead of removing it)")
    p.add_argument("--placeholder", default=DEFAULT_PLACEHOLDER, help=f"text that replaces secrets (default: {DEFAULT_PLACEHOLDER})")
    p.add_argument("--indent", type=int, default=2, help="JSON indent for written output (default: 2)")
    p.add_argument("--quiet", "-q", action="store_true", help="do not print the list of changes")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def dump(obj: object, indent: int) -> str:
    return json.dumps(obj, indent=indent, ensure_ascii=False) + "\n"


def _files(paths: list[Path]) -> tuple[list[Path], list[str]]:
    out, errors = [], []
    for path in paths:
        if str(path) == "-":
            out.append(path)
        elif path.is_file():
            out.append(path)
        elif path.is_dir():
            out.extend(sorted(p for p in path.rglob("*.json") if p.is_file()))
        else:
            errors.append(f"not found: {path}")
    return out, errors


def _load(path: Path) -> object:
    text = sys.stdin.read() if str(path) == "-" else path.read_text(encoding="utf-8-sig")
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    bad = skip - set(STEPS)
    if bad:
        print(f"unknown step(s): {', '.join(sorted(bad))}", file=sys.stderr)
        return 2
    if args.scrub_pin_data and "pin-data" in skip:
        print("--scrub-pin-data needs the pin-data step; remove pin-data from --skip", file=sys.stderr)
        return 2
    files, errors = _files(args.paths)
    explicit = {p for p in args.paths if p.is_file() or str(p) == "-"}
    workflows = []
    for f in files:
        try:
            obj = _load(f)
        except (OSError, ValueError) as exc:
            if f in explicit:
                errors.append(f"cannot read {f}: {exc}")
            continue
        if not isinstance(obj, dict) or not isinstance(obj.get("nodes"), list):
            if f in explicit:
                errors.append(f"{f} is not an n8n workflow (no 'nodes' list)")
            continue
        workflows.append((f, obj))
    for e in errors:
        print(e, file=sys.stderr)
    if not workflows:
        if not errors:
            print("no n8n workflow files found", file=sys.stderr)
        return 2
    streaming = not (args.write or args.out or args.check)
    if streaming and len(workflows) > 1:
        print("several files given: use --write, --out DIR or --check", file=sys.stderr)
        return 2
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)

    changed = 0
    report_to = sys.stderr if streaming else sys.stdout
    for f, obj in workflows:
        new, changes = clean(obj, skip, args.placeholder, args.scrub_pin_data)
        text = dump(new, args.indent)
        if changes:
            changed += 1
        if streaming:
            sys.stdout.write(text)
        elif args.write:
            f.write_text(text, encoding="utf-8")
        elif args.out:
            (args.out / f.name).write_text(text, encoding="utf-8")
        if not args.quiet:
            _print_changes(report_to, str(f), changes, args.check)
    summary = f"{len(workflows)} workflow(s), {changed} {'would change' if args.check else 'changed'}"
    print(summary, file=report_to)
    return 1 if args.check and changed else 0


def _print_changes(out, name: str, changes: list[Change], check: bool) -> None:
    if not changes:
        print(f"{name}: already clean", file=out)
        return
    verb = "would" if check else "did"
    print(f"{name}: {len(changes)} change(s) ({verb})", file=out)
    for c in changes:
        print(f"  {c.step:<15} {c.path}: {c.detail}", file=out)
