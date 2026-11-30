"""CLI: python -m reference.rcf validate <exchange.json> [--json]."""
from __future__ import annotations

import argparse
import json
import sys

from .validation import BundleSyntaxError, Finding, Report, load_bundle, validate_bundle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate RCF 0.2/0.3 exchange fixtures (not real-world truth)")
    parser.add_argument("command", choices=["validate"])
    parser.add_argument("bundle")
    parser.add_argument("--json", action="store_true", help="machine-readable findings")
    args = parser.parse_args(argv)
    try:
        report = validate_bundle(load_bundle(args.bundle))
    except (OSError, ValueError, json.JSONDecodeError, BundleSyntaxError) as exc:
        report = Report((Finding("invalid", "bundle", f"unable to read strict JSON: {exc}"),))
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(f"RCF exchange: {report.status}")
        for finding in report.findings:
            print(f"{finding.kind}: {finding.path}: {finding.message}")
    return 0 if report.accepted else 1


if __name__ == "__main__":
    sys.exit(main())
