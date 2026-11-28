#!/usr/bin/env python3
"""Produce transcript_cleaned.json from transcript.json without hand-retyping it.

Mechanical cleanup only: drops filler-only captions and applies optional
word fixes. Timestamps are never changed. Claude can pass extra context-based
fixes (e.g. misheard chess terms) with --fix 'wrong=right'.

Usage:
    python3 clean_transcript.py --input $SHORTS_TMP/transcript.json \
        --output $SHORTS_TMP/transcript_cleaned.json \
        [--fix "night=knight"] [--fix "rook=rook"] [--drop-phrase "you know"]
"""
import argparse
import copy
import json
import re

FILLERS = {"um", "uh", "umm", "uhh", "er", "erm", "hmm", "mm", "mhm"}


def core(text):
    return re.sub(r"[^\w']", "", text).lower()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--fix", action="append", default=[],
                   help="word replacement 'wrong=right' (case-insensitive, whole word)")
    p.add_argument("--drop", action="append", default=[],
                   help="extra standalone words to drop (e.g. 'basically')")
    args = p.parse_args()

    fixes = {}
    for f in args.fix:
        wrong, _, right = f.partition("=")
        fixes[wrong.strip().lower()] = right.strip()
    drops = FILLERS | {d.lower() for d in args.drop}

    with open(args.input) as fh:
        data = json.load(fh)

    cleaned, removed = [], 0
    for cap in data.get("captions", []):
        c = core(cap["text"])
        if c in drops:
            removed += 1
            continue
        cap = dict(cap)
        if c in fixes:
            lead = cap["text"][: len(cap["text"]) - len(cap["text"].lstrip())]
            trail = re.search(r"[^\w']*$", cap["text"]).group(0)
            cap["text"] = f"{lead}{fixes[c]}{trail}"
        cleaned.append(cap)

    out = copy.deepcopy(data)
    out["captions"] = cleaned
    with open(args.output, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps({"captions_in": len(data.get("captions", [])),
                      "captions_out": len(cleaned), "removed": removed,
                      "fixes_applied": list(fixes)}))


if __name__ == "__main__":
    main()
