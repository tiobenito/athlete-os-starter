#!/usr/bin/env python3
"""Garmin Personal API exposes read-only data, not verified workout upload.
This command only previews an exact duration-based draft; it never uploads."""
import argparse
import json
import sys
from pathlib import Path
from common import Config, athlete_today
from safety import load_envelope


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-file", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print exact local structured draft; no upload")
    args = parser.parse_args()
    if not args.dry_run:
        print("Automatic Garmin watch uploads are disabled; no verified official endpoint.", file=sys.stderr)
        return 1
    try:
        config = Config.load()
        envelope = load_envelope(args.from_file, athlete_today(config.timezone))
        steps = envelope.get("steps")
        if not steps:
            raise ValueError("No exact structured steps were supplied; do not guess durations.")
        print(json.dumps({"date": envelope["date"], "title": envelope["session"]["title"],
                          "steps": steps, "pushed_to_watch": False}, indent=2))
        return 0
    except (ValueError, OSError):
        print("No current valid exact structured draft to export.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
