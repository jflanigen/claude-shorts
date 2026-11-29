#!/usr/bin/env python3
"""Pre-flight: report the next long-form episode number per series type.

Reads the output directory (RT2K_<TYPE>_<N>.* files), so the number is known before any
rendering. longform_plan.py recomputes it authoritatively when it writes timeline.json.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longform_lib as L  # noqa: E402

DEFAULT_ROOT = "/Users/jfl/Documents/!content/!long/road-to-2k"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--long-root", default=os.environ.get("SHORTS_LONG", DEFAULT_ROOT))
    args = ap.parse_args()
    root = Path(args.long_root).expanduser()
    out = {t: L.episode_number(root / t, t) for t in ("bullet", "blitz", "rapid")}
    print(json.dumps({"action": "longform_episode", "long_root": str(root), "next_episode": out}))


if __name__ == "__main__":
    main()
