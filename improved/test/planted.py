"""Planted errors: each one changes one line (T12: two lines) of a copy of code/retention.py; the tests must fail for every one.
Usage: python3 test/planted.py <code folder> <made-up folder> [<out file>]
"""
import os
import shutil
import subprocess
import sys
import tempfile

PLANTS = [
    ("T1 a refund counted as a payment",
     'pay = flagged[(flagged["amount"] > 0) & (flagged["amount"] < s["max_amount"])]',
     'pay = flagged[(flagged["amount"] < s["max_amount"])]'),
    ("T2 a gap of one month read as churn (continuous spell)",
     'if s["retention_rule"] == "continuous":', 'if True:'),
    ("T3 cohorts by calendar year of the first payment",
     'first = pm.groupby(["provider", "consumer_id"])["month"].min().rename("cohort").reset_index()',
     'first = (pm.groupby(["provider", "consumer_id"])["month"].min() // 12 * 12).rename("cohort").reset_index()'),
    ("T4 the share over all consumers instead of the cohort's payers",
     'n_cohort = len(elig)', 'n_cohort = kept["consumer_id"].nunique()'),
    ("T5 the $50 filter left out",
     'pay = flagged[(flagged["amount"] > 0) & (flagged["amount"] < s["max_amount"])]',
     'pay = flagged[(flagged["amount"] > 0)]'),
    ("T6 the 20-transaction rule left out",
     'kept = activity[activity["n_txn"] >= s["min_txn_per_month"]][["consumer_id", "month"]]',
     'kept = activity[["consumer_id", "month"]]'),
    ("T7 the Google adjacent-month rule left out",
     'if s["google_adjacent"] != "off":', 'if False:'),
    ("T8 the exclude patterns ignored",
     'hits[prov] = has_inc & ~has_exc', 'hits[prov] = has_inc'),
    ("T9 an average of cohort rates instead of pooled counts",
     '"retention_pct": round(100.0 * n_still / n_cohort, 4) if n_cohort else np.nan',
     '"retention_pct": round(100.0 * (still.groupby(still["consumer_id"].map(dict(zip(elig["consumer_id"], elig["cohort"])))).size()'
     '.reindex(elig["cohort"].unique()).fillna(0) / elig.groupby("cohort").size().reindex(elig["cohort"].unique())).mean(), 4) if n_cohort else np.nan'),
    ("T10 cohorts not yet observed M months kept",
     'elig = cp[cp["cohort"] + M <= last]', 'elig = cp'),
    # Added at the second check (29 December 2026); each passed the hand cases before the second hand case was added.
    ("T11 cohort key without the provider (first payment to any provider)",
     'first = pm.groupby(["provider", "consumer_id"])["month"].min().rename("cohort").reset_index()',
     'first = pm.groupby(["provider", "consumer_id"])["month"].min().rename("cohort").reset_index(); '
     'first["cohort"] = first.groupby("consumer_id")["cohort"].transform("min")'),
    ("T12 sample count by card instead of by consumer",
     [('counts.append(ch.groupby(["consumer_id", "month"]).size())',
       'counts.append(ch.groupby(["consumer_id", "month", "card_id"]).size().groupby(level=[0, 1]).max())'),
      ('TXN_COLS = ["consumer_id", "txn_date", "amount", "merchant_name"]',
       'TXN_COLS = ["consumer_id", "card_id", "txn_date", "amount", "merchant_name"]')]),
    ("T13 a name of two providers given to the first one", 'one = n_hit == 1', 'one = n_hit >= 1'),
    ("T14 Google curve from the calendar month after the first paying month",
     'second = gm.groupby("consumer_id")["month"].nsmallest(2).groupby(level=0).max()',
     'second = gm.groupby("consumer_id")["month"].min() + 1'),
    ("T15 merchant names not normalized",
     '.str.replace(r"[^A-Z0-9]+", " ", regex=True).str.strip())', '.str.strip())'),
]


def main():
    code_dir = os.path.abspath(sys.argv[1])
    madeup = sys.argv[2] if sys.argv[2] == "none" else os.path.abspath(sys.argv[2])  # "none": hand cases only
    here = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(code_dir, "retention.py")).read()
    out, all_ok = [], True
    for item in PLANTS:
        name = item[0]
        pairs = item[1] if len(item) == 2 else [(item[1], item[2])]   # one change, or a list of changes
        if any(src.count(old) != 1 for old, _ in pairs):
            out.append(f"NOT PLANTED  {name}: line not found once"); all_ok = False; continue
        mod = src
        for old, new in pairs:
            mod = mod.replace(old, new)
        with tempfile.TemporaryDirectory() as tmp:
            cd = os.path.join(tmp, "code"); shutil.copytree(code_dir, cd, ignore=shutil.ignore_patterns("__pycache__"))
            open(os.path.join(cd, "retention.py"), "w").write(mod)
            r = subprocess.run([sys.executable, os.path.join(here, "test_all.py"), cd, madeup], capture_output=True, text=True,
                               env=dict(os.environ))
            failed = [l for l in r.stdout.splitlines() if l.startswith("FAILED")]
            hand = sum(1 for l in failed if " hand " in f" {l} ")
            made = sum(1 for l in failed if "made-up" in l)
            caught = r.returncode != 0
            all_ok &= caught
            err = "" if r.returncode in (0, 1) else f" (stopped with an error: {r.stderr.strip().splitlines()[-1][:80] if r.stderr.strip() else r.returncode})"
            out.append(f"{'caught' if caught else 'MISSED'}  {name}: failed checks, hand cases {hand}, made-up panel {made}{err}")
    out.append("EVERY PLANTED ERROR CAUGHT" if all_ok else "SOME PLANTED ERRORS NOT CAUGHT")
    text = "\n".join(out) + "\n"
    if len(sys.argv) > 3:
        open(sys.argv[3], "w").write(text)
    print(text, end="")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
