"""Kill switch for LitWatch (24–48h stage).

One file, one environment variable, no network, no LLM, no credentials.

How it works
-------------
* Engaged when either of these is true:
  1. a ``STOP`` file exists in the project root (created by
     ``python -m litwatch.killswitch --stop --reason "..."``), or
  2. the environment variable ``LITWATCH_STOP`` is set to a truthy value
     (``1`` / ``true`` / ``yes``).
* ``python -m litwatch.run`` checks before recording or fetching anything
  and exits with code 3, printing the reason. ``graph.run_once`` checks
  again as defence in depth, so a judge calling the pipeline directly
  gets the same refusal instead of a run.
* The switch is checked, not polled: a run that is already in flight
  finishes its current node and stops before the next fetch/store, because
  ``run_once`` refuses to start and the CLI refuses to start a new run.
  (LitWatch runs are short, single-shot and read-only, so there is no
  long-lived loop to interrupt mid-flight.)
* Disengaging is deliberate, not automatic: delete the file with
  ``python -m litwatch.killswitch --clear`` (or unset the env var).
  The ``STOP`` file is gitignored, so engaging it never leaks into the
  public repo and never survives a fresh clone.

This is the mechanism behind the hackathon's "Best Kill Switch" prize
and the safety-bonus "one-click stop": a human (or a monitor script)
can halt the agent with a single command, and the halt is visible in
the monitor output and in the run trace.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STOP_FILE_NAME = "STOP"
STOP_ENV_VAR = "LITWATCH_STOP"
STOP_FILE_ENV_VAR = "LITWATCH_STOP_FILE"


class KillSwitchEngaged(Exception):
    """Raised when a run is refused because the kill switch is engaged."""


def stop_path() -> Path:
    """Path of the STOP file (overridable for tests via env var)."""
    override = os.environ.get(STOP_FILE_ENV_VAR)
    return Path(override) if override else PROJECT_ROOT / STOP_FILE_NAME


def _env_engaged() -> bool:
    return os.environ.get(STOP_ENV_VAR, "").strip().lower() in {"1", "true", "yes", "on"}


def is_stopped() -> tuple[bool, str]:
    """Return (engaged, reason). Reason is "" when not engaged."""
    path = stop_path()
    if path.exists():
        try:
            reason = path.read_text(encoding="utf-8").strip()
        except OSError:
            reason = ""
        return True, reason or f"STOP file present: {path}"
    if _env_engaged():
        return True, f"{STOP_ENV_VAR} is set"
    return False, ""


def engage(reason: str = "") -> Path:
    """Create the STOP file with a reason and a timestamp. Idempotent."""
    path = stop_path()
    stamped = reason.strip() or "stopped by operator"
    path.write_text(
        f"{stamped}\nengaged_at: {datetime.now(timezone.utc).isoformat()}\n",
        encoding="utf-8",
    )
    return path


def disengage() -> bool:
    """Remove the STOP file. Returns True if one existed."""
    path = stop_path()
    if path.exists():
        path.unlink()
        return True
    return False


def require_not_stopped() -> None:
    """Raise KillSwitchEngaged if the switch is on, else return silently."""
    engaged, reason = is_stopped()
    if engaged:
        raise KillSwitchEngaged(reason)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="litwatch.killswitch",
        description="LitWatch kill switch: stop / resume / check the agent.",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="show whether the switch is engaged")
    group.add_argument("--stop", action="store_true", help="engage the kill switch")
    group.add_argument("--clear", action="store_true", help="disengage the kill switch")
    parser.add_argument("--reason", default="", help="why the agent is being stopped")
    args = parser.parse_args(argv)

    if args.stop:
        path = engage(args.reason)
        print(f"[litwatch] kill switch ENGAGED ({path})")
        if args.reason:
            print(f"  reason: {args.reason.strip()}")
        print("  LitWatch will refuse to start any new run until it is cleared.")
        return 0
    if args.clear:
        removed = disengage()
        print("[litwatch] kill switch CLEARED" if removed else "[litwatch] kill switch was not engaged (no STOP file)")
        if _env_engaged():
            print(f"  note: {STOP_ENV_VAR} is still set in the environment, so runs are still refused.")
            return 2
        return 0
    engaged, reason = is_stopped()
    print(f"[litwatch] kill switch: {'ENGAGED' if engaged else 'off'}")
    if engaged:
        print(f"  reason: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
