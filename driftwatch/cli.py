"""Command-line interface: `driftwatch profile` and `driftwatch compare`."""

from __future__ import annotations

import argparse
import json
import sys

from .compare import SEVERITIES, Thresholds, compare, render_text, worst_severity
from .profile import profile_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="driftwatch",
        description="Profile a dataset and flag drift against a baseline.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    profile = sub.add_parser("profile", help="print a JSON profile of one dataset")
    profile.add_argument("file", help="CSV, JSONL, or JSON array file")

    comp = sub.add_parser("compare", help="compare a new dataset against a baseline")
    comp.add_argument("baseline", help="baseline CSV/JSONL/JSON file")
    comp.add_argument("current", help="new CSV/JSONL/JSON file")
    comp.add_argument("--json", action="store_true", help="emit findings as JSON")
    comp.add_argument(
        "--fail-on", choices=SEVERITIES, default="critical",
        help="exit 1 when a finding at or above this severity exists (default: critical)",
    )
    comp.add_argument("--null-rate-delta", type=float, default=Thresholds.null_rate_delta)
    comp.add_argument("--mean-shift-sigmas", type=float, default=Thresholds.mean_shift_sigmas)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "profile":
            print(json.dumps(profile_file(args.file).to_dict(), indent=2))
            return 0
        thresholds = Thresholds(
            null_rate_delta=args.null_rate_delta,
            mean_shift_sigmas=args.mean_shift_sigmas,
        )
        findings = compare(
            profile_file(args.baseline), profile_file(args.current), thresholds
        )
    except (OSError, ValueError) as exc:
        print(f"driftwatch: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([f.to_dict() for f in findings], indent=2))
    else:
        print(render_text(findings))
    worst = worst_severity(findings)
    if worst is not None and SEVERITIES.index(worst) >= SEVERITIES.index(args.fail_on):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
