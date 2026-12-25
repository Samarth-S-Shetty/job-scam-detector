"""Command line: `python -m scamcheck "Acme Corp"` or `python -m scamcheck -f email.txt`."""

import argparse
import sys
from pathlib import Path

from . import pipeline
from .errors import ScamCheckError


def main() -> int:
    parser = argparse.ArgumentParser(prog="scamcheck", description="Check a job offer for scams.")
    parser.add_argument("company", nargs="?", default="", help="company name")
    parser.add_argument("-f", "--file", type=Path, help="text file holding the job message")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args()
    message = args.file.read_text(encoding="utf-8") if args.file else ""
    if not args.company.strip() and not message.strip():
        parser.error("give a company name or a message file")

    sys.stdout.reconfigure(encoding="utf-8")
    try:
        report = pipeline.run(args.company.strip(), message.strip())
    except ScamCheckError as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.json:
        print(report.model_dump_json(indent=2))
        return 0

    print(f"{report.company or 'Unknown company'}: {report.scam_score}/100 ({report.verdict} risk)")
    print(f"\n{report.summary}")
    for heading, items in (("Red flags", report.red_flags), ("Good signs", report.good_signs)):
        if items:
            print(f"\n{heading}")
            for item in items:
                print(f"- {item.title}: {item.detail}")
    print("\nNext steps")
    for step in report.next_steps:
        print(f"- {step}")
    for note in report.notes:
        print(f"\nNote: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
