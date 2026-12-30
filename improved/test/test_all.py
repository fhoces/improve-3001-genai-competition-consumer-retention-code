"""Tests of the retention chain. Usage: python3 test/test_all.py <code folder> <made-up folder or 'none'> [<out file>]

(a) Hand cases: a few consumers with numbers worked by hand (expected counts below, derived in the comments).
(b) Made-up panel: the pipeline on the made-up card files against a separate, simple loop that reads only the
    generator's own record of who held a plan in which month (truth/), never the card files.
Exit code 1 when any check fails. No printed number of the paper is used anywhere here.
"""
import csv
import gzip
import io
import os
import sys
import tempfile
import contextlib

FILL = ["SAFEWAY #1234", "SHELL OIL 57442", "STARBUCKS STORE 01234", "UBER *TRIP", "AMZN Mktp US*2K4LM9TZ3"]
GMIN = 18.0


def ym(s):
    return int(s[:4]) * 12 + int(s[5:7]) - 1


def write_hand_case(folder):
    """Nine consumers, January to June 2024. Every consumer-month has 25 filler rows except D in February (10)."""
    rows = []
    def add(c, d, amt, name):
        rows.append((c, d, amt, name))
    months = ["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"]
    for c in "ABCDEFGHJ":
        for mo in months:
            n = 10 if (c == "D" and mo == "2024-02") else 25
            for k in range(n):
                add(c, f"{mo}-{1 + k % 27:02d}", 5.0 + k, FILL[k % len(FILL)])
    # OpenAI
    add("A", "2024-01-05", 21.60, "OPENAI *CHATGPT SUBSCR"); add("A", "2024-02-05", 21.60, "OPENAI *CHATGPT SUBSCR")
    add("A", "2024-03-09", -21.60, "OPENAI *CHATGPT SUBSCR")                      # refund only in March
    add("B", "2024-01-10", 20.00, "CHATGPT SUBSCRIPTION"); add("B", "2024-03-10", 20.00, "CHATGPT SUBSCRIPTION")
    add("B", "2024-04-10", 20.00, "CHATGPT SUBSCRIPTION")                          # gap in February
    add("C", "2024-02-03", 21.65, "OPENAI"); add("C", "2024-03-03", 216.50, "OPENAI"); add("C", "2024-04-03", 21.65, "OPENAI")
    add("D", "2024-01-20", 20.00, "OPENAI"); add("D", "2024-02-20", 20.00, "OPENAI")   # February has 10 transactions
    add("E", "2024-01-15", 30.00, "OPENAIRE BISTRO"); add("E", "2024-02-15", 30.00, "OPENAIRE BISTRO")  # not OpenAI
    add("J", "2024-01-07", 21.60, "OPENAI"); add("J", "2024-01-08", -21.60, "OPENAI"); add("J", "2024-02-07", 21.60, "OPENAI")
    # Google
    for mo in ("2024-01", "2024-02", "2024-03"):
        add("F", f"{mo}-11", 21.49, "GOOGLE *Google One")                         # AI tier
    add("G", "2024-03-02", 19.99, "GOOGLE *Google One")                            # yearly lower tier, alone
    for mo in months:
        add("G", f"{mo}-04", 9.99, "GOOGLE *Google One")                           # monthly lower tier, below the minimum
    add("G", "2024-05-12", 21.49, "GOOGLE *Gemini"); add("G", "2024-06-12", 21.49, "GOOGLE *Gemini")
    tdir = os.path.join(folder, "transactions"); os.makedirs(tdir)
    with open(os.path.join(tdir, "part-1.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["txn_id", "card_id", "consumer_id", "txn_date", "amount", "merchant_name", "mcc", "merchant_city", "merchant_state"])
        for i, (c, d, amt, name) in enumerate(sorted(rows, key=lambda r: r[1])):
            w.writerow([i + 1, "card" + c, c, d, f"{amt:.2f}", name, 5999, "AUSTIN", "TX"])
    with open(os.path.join(folder, "merchant_patterns.tsv"), "w") as f:
        f.write("provider\tpattern\trule\nOpenAI\tOPENAI\tinclude\nOpenAI\tCHATGPT\tinclude\nOpenAI\tOPENAIRE\texclude\n"
                "Google\tGOOGLE ONE\tinclude\nGoogle\tGEMINI\tinclude\n")


# Worked by hand. OpenAI paying months: A Jan Feb (March holds only a refund); B Jan Mar Apr; C Feb Apr (March is $216.50);
# D Jan (February is outside the sample); J Jan Feb (refund ignored); E none (excluded name). Cohorts: A B D J January, C February.
# Last month June: January cohorts are observed to M = 5, the February cohort to M = 4.
# M: (cohort consumers, still paying)
HAND_OPENAI = {0: (5, 5), 1: (5, 2), 2: (5, 2), 3: (5, 1), 4: (5, 0), 5: (4, 0), 6: (0, 0)}
# Google: F Jan Feb Mar, curve from the second month, February; G May Jun (March alone is dropped; 9.99 under the minimum),
# from June. M = 0: both; M = 1: F (March) only, G not yet observed; M = 2 to 4: F only, not paying; M = 5: none.
HAND_GOOGLE = {0: (2, 2), 1: (1, 1), 2: (1, 0), 3: (1, 0), 4: (1, 0), 5: (0, 0)}


def write_hand_case_2(folder):
    """Added at the second check (29 December 2026): cases the first hand case did not hold.
    Five consumers, January to June 2024, 25 filler rows a month except P in February (10).
    K pays Anthropic before OpenAI (cohort key by provider); L spreads 25 rows over two cards (the sample count is by
    consumer, all cards); N buys from a name of two providers (set aside); P's second Google month falls in a light month
    (the curve starts at the second paying month, not the next calendar month); Q pays at "X.AI LLC" (names are normalized)."""
    rows = []
    def add(c, d, amt, name, card=None):
        rows.append((c, d, amt, name, card or "card" + c))
    months = ["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"]
    for c in "KLNPQ":
        for mo in months:
            n = 10 if (c == "P" and mo == "2024-02") else 25
            for k in range(n):
                card = ("cardL1" if k % 2 == 0 else "cardL2") if c == "L" else None
                add(c, f"{mo}-{1 + k % 27:02d}", 5.0 + k, FILL[k % len(FILL)], card)
    add("K", "2024-01-06", 21.60, "ANTHROPIC"); add("K", "2024-02-06", 21.60, "ANTHROPIC")
    add("K", "2024-03-06", 21.60, "OPENAI"); add("K", "2024-04-06", 21.60, "OPENAI")
    for mo in months:
        add("L", f"{mo}-09", 20.00, "OPENAI *CHATGPT SUBSCR", "cardL1")
    add("N", "2024-01-14", 10.00, "ETSY*PROMPTS CHATGPT CLAUDE")
    for mo in ("2024-01", "2024-02", "2024-03", "2024-04"):
        add("P", f"{mo}-11", 21.49, "GOOGLE *Gemini")
    add("Q", "2024-01-03", 30.00, "X.AI LLC"); add("Q", "2024-02-03", 30.00, "X.AI LLC")
    tdir = os.path.join(folder, "transactions"); os.makedirs(tdir)
    with open(os.path.join(tdir, "part-1.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["txn_id", "card_id", "consumer_id", "txn_date", "amount", "merchant_name", "mcc", "merchant_city", "merchant_state"])
        for i, (c, d, amt, name, card) in enumerate(sorted(rows, key=lambda r: r[1])):
            w.writerow([i + 1, card, c, d, f"{amt:.2f}", name, 5999, "AUSTIN", "TX"])
    with open(os.path.join(folder, "merchant_patterns.tsv"), "w") as f:
        f.write("provider\tpattern\trule\nOpenAI\tOPENAI\tinclude\nOpenAI\tCHATGPT\tinclude\n"
                "Anthropic\tANTHROPIC\tinclude\nAnthropic\tCLAUDE\tinclude\n"
                "Google\tGOOGLE ONE\tinclude\nGoogle\tGEMINI\tinclude\nxAI\tX AI\tinclude\nxAI\tMAX AIR\texclude\n")


# Worked by hand. OpenAI: K Mar Apr (cohort March, observed to M = 3), L Jan to Jun (cohort January); N set aside.
# Anthropic: K Jan Feb. Google: P paying in the sample Jan, Mar, Apr (February is light): curve from March.
# xAI: Q Jan Feb.
HAND2 = {
    "OpenAI": {0: (2, 2), 1: (2, 2), 2: (2, 1), 3: (2, 1), 4: (1, 1), 5: (1, 1), 6: (0, 0)},
    "Anthropic": {0: (1, 1), 1: (1, 1), 2: (1, 0), 5: (1, 0), 6: (0, 0)},
    "Google": {0: (1, 1), 1: (1, 1), 2: (1, 0), 3: (1, 0), 4: (0, 0)},
    "xAI": {0: (1, 1), 1: (1, 1), 2: (1, 0)},
}


def run_pipeline(code_dir, inputs, out, sets):
    sys.path.insert(0, code_dir)
    for mod in ("retention",):
        sys.modules.pop(mod, None)
    import retention
    sys.path.pop(0)
    s = retention.load_settings(os.path.join(code_dir, "settings.json"), sets)
    with contextlib.redirect_stdout(io.StringIO()):
        return retention.run(os.path.join(inputs, "transactions"), os.path.join(inputs, "merchant_patterns.tsv"), s, out)


def table(ret, prov):
    r = ret[ret["provider"] == prov]
    return {int(m): (int(a), int(b), p) for m, a, b, p in zip(r["month"], r["cohort_consumers"], r["still_paying"], r["retention_pct"])}


def compare(name, got, want, lines):
    ok = True
    for M, (den, num) in want.items():
        g = got.get(M)
        pct = round(100.0 * num / den, 4) if den else None
        good = g is not None and g[0] == den and g[1] == num and (den == 0 or abs(g[2] - pct) < 1e-6)
        ok &= good
        if not good or M in (0, 1, 12):
            lines.append(f"{'passed' if good else 'FAILED'}  {name} M={M}: ours {g[:2] if g else None} {g[2] if g else ''}"
                         f" | expected ({den}, {num}) {pct}")
    return ok


def reference(truth_dir, last, max_month, google="Google", min_txn=20):
    """The frozen definition by plain loops, on the generator's record of plans (not on card rows)."""
    kept = set()
    with open(os.path.join(truth_dir, "activity.csv")) as f:
        for r in csv.DictReader(f):
            if int(r["n_txn"]) >= min_txn:
                kept.add((r["consumer_id"], ym(r["month"])))
    months = {}
    with open(os.path.join(truth_dir, "subscribed.csv")) as f:
        for r in csv.DictReader(f):
            months.setdefault((r["provider"], r["consumer_id"]), set()).add(ym(r["month"]))
    res = {}
    for (prov, c), ms in months.items():
        if prov == google:
            ms = {m for m in ms if (m - 1) in ms or (m + 1) in ms}
        paying = sorted(m for m in ms if (c, m) in kept)
        if prov == google:
            if len(paying) < 2:
                continue
            start = paying[1]
        elif paying:
            start = paying[0]
        else:
            continue
        tab = res.setdefault(prov, {M: [0, 0] for M in range(max_month + 1)})
        for M in range(max_month + 1):
            if start + M <= last:
                tab[M][0] += 1
                if (start + M) in paying:
                    tab[M][1] += 1
    return {p: {M: tuple(v) for M, v in t.items()} for p, t in res.items()}


def main():
    code_dir = os.path.abspath(sys.argv[1])
    madeup = sys.argv[2]
    lines, ok = [], True
    with tempfile.TemporaryDirectory() as tmp:
        hc = os.path.join(tmp, "hand"); os.makedirs(hc); write_hand_case(hc)
        sets = [f"google_min_amount={GMIN}", "last_month=2024-06", "max_month=6"]
        ret = run_pipeline(code_dir, hc, os.path.join(tmp, "o1"), sets)
        ok &= compare("hand OpenAI", table(ret, "OpenAI"), HAND_OPENAI, lines)
        ok &= compare("hand Google", table(ret, "Google"), HAND_GOOGLE, lines)
        # switches: refunds netted (J leaves January: cohort February), months outside the sample dropped (D at M=1)
        ret = run_pipeline(code_dir, hc, os.path.join(tmp, "o2"), sets + ["refund_rule=net"])
        ok &= compare("hand OpenAI, refund_rule=net", table(ret, "OpenAI"), {0: (5, 5), 1: (5, 1), 5: (3, 0)}, lines)
        ret = run_pipeline(code_dir, hc, os.path.join(tmp, "o3"), sets + ["inactive_month=drop"])
        ok &= compare("hand OpenAI, inactive_month=drop", table(ret, "OpenAI"), {1: (4, 2), 2: (5, 2)}, lines)
        hc2 = os.path.join(tmp, "hand2"); os.makedirs(hc2); write_hand_case_2(hc2)
        ret = run_pipeline(code_dir, hc2, os.path.join(tmp, "o6"), sets)
        for prov, want in HAND2.items():
            ok &= compare(f"hand 2 {prov}", table(ret, prov), want, lines)
        # missing inputs stop clearly
        try:
            run_pipeline(code_dir, hc, os.path.join(tmp, "o4"), ["last_month=2024-06"])
            lines.append("FAILED  missing google_min_amount did not stop"); ok = False
        except SystemExit as e:
            lines.append(f"passed  missing google_min_amount stops: {str(e)[:70]}")
        if madeup != "none":
            ret = run_pipeline(code_dir, os.path.join(madeup, "inputs"), os.path.join(tmp, "o5"), [f"google_min_amount={GMIN}"])
            ref = reference(os.path.join(madeup, "truth"), ym("2026-04"), 13)
            for prov in ("OpenAI", "Anthropic", "Google", "xAI"):
                ok &= compare(f"made-up {prov}", table(ret, prov), ref[prov], lines)
    lines.append("ALL PASSED" if ok else "SOME FAILED")
    text = "\n".join(lines) + "\n"
    if len(sys.argv) > 3:
        open(sys.argv[3], "w").write(text)
    print(text, end="")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
