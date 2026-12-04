#!/usr/bin/env python3
"""
Run a PDF library over the corpus and report how each file is handled.

Each file is parsed in a separate process with a wall-clock limit, so a
hang or a hard crash is recorded rather than taking the harness with it.

Usage:
    python check.py                 # use ./corpus
    python check.py -d /tmp/out -t 20
"""

import argparse
import multiprocessing as mp
import pathlib
import sys


def parse(path, q):
    try:
        from pypdf import PdfReader

        reader = PdfReader(path)
        q.put(("parsed", f"{len(reader.pages)} pages"))
    except Exception as e:
        q.put(("rejected", f"{type(e).__name__}: {str(e)[:60]}"))


def run(path, timeout):
    q = mp.Queue()
    p = mp.Process(target=parse, args=(str(path), q))
    p.start()
    p.join(timeout)
    if p.is_alive():
        p.terminate()
        p.join()
        return "HANG", f"no result in {timeout}s"
    if q.empty():
        return "CRASH", f"process died, exit {p.exitcode}"
    outcome, detail = q.get()
    return outcome.upper(), detail


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-d", "--dir", default="corpus")
    ap.add_argument("-t", "--timeout", type=int, default=15)
    args = ap.parse_args()

    files = sorted(pathlib.Path(args.dir).glob("*.pdf"))
    if not files:
        sys.exit(f"no PDFs in {args.dir}/ - run generate.py first")

    bad = 0
    print(f"{'file':24} {'outcome':10} detail")
    print("-" * 72)
    for f in files:
        outcome, detail = run(f, args.timeout)
        if outcome in ("HANG", "CRASH"):
            bad += 1
        print(f"{f.name:24} {outcome:10} {detail}")

    print("-" * 72)
    print(f"{len(files)} files, {bad} hang/crash")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
