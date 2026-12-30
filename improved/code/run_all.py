"""One command for the whole chain: python3 code/run_all.py <inputs folder> [--out <folder>] [--set name=value ...]

The inputs folder holds transactions/ (card transaction files, *.csv or *.csv.gz) and merchant_patterns.tsv.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retention  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs")
    ap.add_argument("--out", default=None)
    ap.add_argument("--settings", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json"))
    ap.add_argument("--set", action="append", default=[], help="override a switch, e.g. google_min_amount=18")
    a = ap.parse_args()
    if not os.path.isdir(a.inputs):
        retention.stop(f"inputs folder not found: {a.inputs}")
    tdir = os.path.join(a.inputs, "transactions")
    if not os.path.isdir(tdir):
        retention.stop("the inputs folder needs a subfolder transactions/ with the card files")
    s = retention.load_settings(a.settings, a.set)
    out = a.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out")
    retention.run(tdir, os.path.join(a.inputs, "merchant_patterns.tsv"), s, out)
    print(open(os.path.join(out, "main.txt")).read(), end="")


if __name__ == "__main__":
    main()
