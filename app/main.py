"""CLI entrypoint: run-once or schedule."""

from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="X News - fetch news, summarize, post to X")
    parser.add_argument(
        "command",
        choices=["run-once", "schedule"],
        help="run-once: single pipeline run; schedule: run on cron/interval",
    )
    args = parser.parse_args()
    if args.command == "run-once":
        from app.pipeline import run_once
        run_once()
    elif args.command == "schedule":
        from app.scheduler import run_scheduler
        run_scheduler()
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
