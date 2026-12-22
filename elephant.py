#!/usr/bin/env python3
"""Entry point so `el` works from a clone without installation: python3 elephant.py …"""
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent


def cannot_start(e):
    """el broke before its first line, so no refusal of its own can speak (feedback 2026-12-18: an import traceback, and the
    agent blamed Python). The usual cause is a clone half updated: one file new, its neighbour old. Said here, exit 1."""
    frames = [f for f in traceback.extract_tb(e.__traceback__) if str(HERE) in f.filename]
    where = " (%s:%s)" % (Path(frames[-1].filename).name, frames[-1].lineno) if frames else ""
    clone = "'%s'" % str(HERE).replace("'", "'\\''")
    sys.stderr.write(
        "el: ERROR [exit 1] el cannot start — its own files do not load together: %s: %s%s · Python %s (el runs on 3.9 and newer) · nothing was written\n"
        "  recovery: an update of the clone may be running or cut short — run the command again; the same error? "
        "git -C %s status, then git -C %s pull\n"
        "  still the same: tell the owner, with this line — el feedback cannot run either\n"
        % (type(e).__name__, " ".join(str(e).split())[:200], where, sys.version.split()[0], clone, clone))
    return 1


sys.path.insert(0, str(HERE))
try:
    from elephant.main import main  # noqa: E402
except Exception as e:  # noqa: BLE001 — whatever keeps el from loading is said, never a bare traceback
    sys.exit(cannot_start(e))

main()
