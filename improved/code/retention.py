"""Retention of paid AI subscriptions after first use (Figure 5a of Egan, Russel, Shi and Yao, 2026).

Written by the census project from the paper's description. Never run on the authors' data.
Steps S1 to S8 are those of log/frozen.txt; every open choice is a switch in settings.json.
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

TXN_COLS = ["consumer_id", "txn_date", "amount", "merchant_name"]


def stop(msg):
    sys.exit("STOP: " + msg)


def load_settings(path, overrides=()):
    with open(path) as f:
        raw = json.load(f)
    s = {k: v["value"] for k, v in raw.items() if not k.startswith("_")}
    for item in overrides:
        k, _, v = item.partition("=")
        if k not in s:
            stop(f"unknown setting {k}")
        try:
            s[k] = json.loads(v)
        except ValueError:
            s[k] = v
    return s


def month_index(text):
    """'YYYY-MM...' strings to an integer month count (year * 12 + month - 1)."""
    t = pd.Series(text, dtype="string")
    return (t.str.slice(0, 4).astype(int) * 12 + t.str.slice(5, 7).astype(int) - 1).to_numpy()


def month_label(m):
    return f"{m // 12:04d}-{m % 12 + 1:02d}"


def normalize(names):
    return (pd.Series(names, dtype="string").str.upper()
            .str.replace(r"[^A-Z0-9]+", " ", regex=True).str.strip())


def load_patterns(path):
    """Required input: provider, pattern, rule (include or exclude). Not printed in the paper."""
    if not os.path.exists(path):
        stop(f"missing input {os.path.basename(path)}: the list of merchant-name strings by provider "
             "(Appendix A.1 names examples only; the full list is not printed). Columns: provider, pattern, rule.")
    p = pd.read_csv(path, sep="\t", dtype=str).fillna("")
    for col in ("provider", "pattern", "rule"):
        if col not in p.columns:
            stop(f"{os.path.basename(path)} lacks column {col}")
    if not set(p["rule"]) <= {"include", "exclude"}:
        stop("rule must be include or exclude")
    p["norm"] = normalize(p["pattern"])
    out = {}
    for prov, g in p.groupby("provider", sort=False):
        out[prov] = (list(g.loc[g.rule == "include", "norm"]), list(g.loc[g.rule == "exclude", "norm"]))
    return out


def match_names(norm_names, patterns):
    """S2: provider of each normalized merchant name; '' when none; names matching two providers set aside."""
    hits = {}
    for prov, (inc, exc) in patterns.items():
        has_inc = np.zeros(len(norm_names), bool)
        for pat in inc:
            has_inc |= norm_names.str.contains(pat, regex=False).to_numpy()
        has_exc = np.zeros(len(norm_names), bool)
        for pat in exc:
            has_exc |= norm_names.str.contains(pat, regex=False).to_numpy()
        hits[prov] = has_inc & ~has_exc
    h = pd.DataFrame(hits, index=norm_names.index)
    n_hit = h.sum(axis=1)
    prov = pd.Series("", index=norm_names.index, dtype=object)
    one = n_hit == 1
    prov[one] = h[one].idxmax(axis=1)
    return prov, n_hit > 1


def read_transactions(folder, patterns, chunk_rows):
    """One pass over the card files: activity counts by consumer-month (S1) and the flagged rows (S2)."""
    files = sorted(glob.glob(os.path.join(folder, "*.csv")) + glob.glob(os.path.join(folder, "*.csv.gz")))
    if not files:
        stop(f"no card transaction files (*.csv or *.csv.gz) in {folder}")
    name_cache = {}
    ambiguous = set()
    counts, flagged = [], []
    n_rows = 0
    for fp in files:
        for ch in pd.read_csv(fp, usecols=TXN_COLS, dtype={"consumer_id": str, "txn_date": str,
                                                            "amount": float, "merchant_name": str},
                              chunksize=chunk_rows):
            n_rows += len(ch)
            ch["month"] = month_index(ch["txn_date"])
            counts.append(ch.groupby(["consumer_id", "month"]).size())
            names = ch["merchant_name"].fillna("")
            new = pd.Index(names.unique()).difference(pd.Index(list(name_cache)))
            if len(new):
                nn = pd.Series(list(new))
                prov, amb = match_names(normalize(nn), patterns)
                name_cache.update(dict(zip(nn, prov)))
                ambiguous.update(nn[amb.to_numpy()])
            ch["provider"] = names.map(name_cache)
            flagged.append(ch.loc[ch["provider"] != "", ["consumer_id", "month", "amount", "provider", "merchant_name"]])
    activity = pd.concat(counts).groupby(level=[0, 1]).sum().rename("n_txn").reset_index()
    flagged = pd.concat(flagged, ignore_index=True)
    return activity, flagged, sorted(ambiguous), n_rows


def paying_months(activity, flagged, s):
    """S3 to S5: one row per consumer, provider and paying month inside the sample."""
    pay = flagged[(flagged["amount"] > 0) & (flagged["amount"] < s["max_amount"])]
    g = s["google_provider"]
    if g in set(flagged["provider"]):
        if s["google_min_amount"] is None:
            stop("google_min_amount is not set: Appendix A.1 imposes a minimum amount for Google and does not print it")
        pay = pay[(pay["provider"] != g) | (pay["amount"] >= s["google_min_amount"])]
    if s["refund_rule"] == "net":
        small = flagged[flagged["amount"] < s["max_amount"]]
        net = small.groupby(["consumer_id", "provider", "month"])["amount"].sum()
        pm = pay[["consumer_id", "provider", "month"]].drop_duplicates()
        keep = net.reindex(pd.MultiIndex.from_frame(pm)).to_numpy() > 0
        pm = pm[keep]
    else:
        pm = pay[["consumer_id", "provider", "month"]].drop_duplicates()
    # S4: Google months need a Google paying month next to them
    if s["google_adjacent"] != "off":
        gm = pm[pm["provider"] == g]
        have = set(zip(gm["consumer_id"], gm["month"]))
        adj = np.array([(c, m - 1) in have or (c, m + 1) in have for c, m in zip(gm["consumer_id"], gm["month"])], bool)
        if s["google_adjacent"] == "month":
            keep_g = gm[adj]
        else:
            ok = set(gm.loc[adj, "consumer_id"])
            keep_g = gm[gm["consumer_id"].isin(ok)]
        pm = pd.concat([pm[pm["provider"] != g], keep_g], ignore_index=True)
    # S5: only consumer-months of the sample (at least min_txn_per_month transactions)
    kept = activity[activity["n_txn"] >= s["min_txn_per_month"]][["consumer_id", "month"]]
    pm = pm.merge(kept, on=["consumer_id", "month"], how="inner")
    return pm.sort_values(["provider", "consumer_id", "month"]).reset_index(drop=True), kept


def cohorts(pm, s):
    """S6: the month of first payment of each consumer for each provider (Google: second paying month)."""
    first = pm.groupby(["provider", "consumer_id"])["month"].min().rename("cohort").reset_index()
    g = s["google_provider"]
    if s["google_anchor"] == "second_month":
        gm = pm[pm["provider"] == g]
        second = gm.groupby("consumer_id")["month"].nsmallest(2).groupby(level=0).max()
        n_g = gm.groupby("consumer_id").size()
        second = second[n_g.reindex(second.index) >= 2]
        gfirst = second.rename("cohort").reset_index().assign(provider=g)
        first = pd.concat([first[first["provider"] != g], gfirst[["provider", "consumer_id", "cohort"]]], ignore_index=True)
    return first


def retention(pm, kept, s):
    """S7: pooled share of each cohort still paying M months later."""
    last = int(month_index([s["last_month"]])[0])
    co = cohorts(pm, s)
    pk = pm.merge(co, on=["provider", "consumer_id"])
    pk["k"] = pk["month"] - pk["cohort"]
    pk = pk[pk["k"] >= 0]
    if s["retention_rule"] == "continuous":
        # paying in every month from the cohort month on: the first spell
        pk = pk.sort_values(["provider", "consumer_id", "k"])
        pk["rank"] = pk.groupby(["provider", "consumer_id"]).cumcount()
        pk = pk[pk["k"] == pk["rank"]]
    kept_set = set(zip(kept["consumer_id"], kept["month"]))
    rows = []
    for prov in sorted(co["provider"].unique()):
        cp = co[co["provider"] == prov]
        pp = pk[pk["provider"] == prov]
        for M in range(0, s["max_month"] + 1):
            elig = cp[cp["cohort"] + M <= last]
            if s["inactive_month"] == "drop":
                inside = np.array([(c, m + M) in kept_set for c, m in zip(elig["consumer_id"], elig["cohort"])], bool)
                elig = elig[inside]
            n_cohort = len(elig)
            still = pp[(pp["k"] == M) & pp["consumer_id"].isin(elig["consumer_id"])]
            n_still = still["consumer_id"].nunique()
            rows.append({"provider": prov, "month": M, "cohort_consumers": n_cohort, "still_paying": n_still,
                         "retention_pct": round(100.0 * n_still / n_cohort, 4) if n_cohort else np.nan})
    return pd.DataFrame(rows), co


def run(trans_folder, patterns_path, s, out_dir):
    patterns = load_patterns(patterns_path)
    activity, flagged, ambiguous, n_rows = read_transactions(trans_folder, patterns, s["chunk_rows"])
    pm, kept = paying_months(activity, flagged, s)
    ret, co = retention(pm, kept, s)
    os.makedirs(out_dir, exist_ok=True)
    ret.to_csv(os.path.join(out_dir, "retention.csv"), index=False)
    pd.Series(ambiguous, name="merchant_name", dtype=str).to_csv(os.path.join(out_dir, "ambiguous_merchants.tsv"), sep="\t", index=False)
    by = flagged.groupby(["provider", "merchant_name"]).size().rename("n").reset_index()
    by.to_csv(os.path.join(out_dir, "flagged_merchants.tsv"), sep="\t", index=False)
    m12 = ret[(ret["month"] == 12) & ret["provider"].isin(s["ai_providers"])].set_index("provider")["retention_pct"]
    lines = [f"rows read: {n_rows}", f"consumer-months: {len(activity)}, in the sample: {len(kept)}",
             f"consumers by provider (cohort members): " + ", ".join(f"{p} {n}" for p, n in co.groupby('provider').size().items()),
             "retention at month 12 (percent):"]
    lines += [f"  {p}: {m12.get(p, float('nan')):.1f}" for p in s["ai_providers"]]
    if m12.notna().any():
        lines.append(f"range across the AI providers: {m12.min():.1f} to {m12.max():.1f}")
    with open(os.path.join(out_dir, "main.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    return ret
