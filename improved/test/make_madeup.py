"""Made-up card transactions shaped like the panel the paper describes (Section 2): one row per transaction with
date, amount, card and cardholder ids, merchant name, MCC and location. Nothing here comes from a printed result:
adoption shares and churn hazards are round arbitrary numbers, and AI payers are oversampled so that every month
to 13 has cohorts.

Writes <out>/inputs/transactions/part-YYYY-MM.csv.gz, <out>/inputs/merchant_patterns.tsv (ours, for these
made-up names), <out>/inputs/consumers.csv, and apart from the inputs <out>/truth/subscribed.csv (who held a plan
below $50 in which month; Google: the AI tier) for the test only.
"""
import argparse
import os
import shutil

import numpy as np
import pandas as pd

FIRST, LAST = 2021 * 12, 2026 * 12 + 3          # January 2021 to April 2026
PLACES = [("SAN FRANCISCO", "CA", 0.0), ("LOS ANGELES", "CA", 0.0), ("SEATTLE", "WA", 0.101), ("AUSTIN", "TX", 0.0825),
          ("HOUSTON", "TX", 0.0825), ("NEW YORK", "NY", 0.08875), ("BROOKLYN", "NY", 0.08875), ("CHICAGO", "IL", 0.0),
          ("BOSTON", "MA", 0.0), ("ATLANTA", "GA", 0.0), ("COLUMBUS", "OH", 0.075), ("PHOENIX", "AZ", 0.056),
          ("DENVER", "CO", 0.0), ("NEWARK", "NJ", 0.06625), ("DETROIT", "MI", 0.0), ("MIAMI", "FL", 0.0)]

# name template, MCC, weight, log mean, log sd, share refunded, local (True: store in the consumer's city)
BACKGROUND = [
    ("SAFEWAY #{n4}", 5411, 7, 3.7, 0.7, 0.01, True), ("KROGER #{n3}", 5411, 7, 3.8, 0.7, 0.01, True),
    ("WHOLEFDS {a3} {n5}", 5411, 3, 3.9, 0.6, 0.01, True), ("TRADER JOE S #{n3}", 5411, 3, 3.6, 0.5, 0.005, True),
    ("SHELL OIL {n8}", 5541, 5, 3.6, 0.4, 0.002, True), ("CHEVRON {n7}", 5541, 4, 3.6, 0.4, 0.002, True),
    ("EXXONMOBIL {n8}", 5541, 3, 3.6, 0.4, 0.002, True), ("STARBUCKS STORE {n5}", 5814, 7, 1.9, 0.4, 0.002, True),
    ("MCDONALD'S F{n5}", 5814, 5, 2.4, 0.4, 0.002, True), ("SQ *{cafe}", 5812, 5, 3.0, 0.6, 0.003, True),
    ("TST* {rest}", 5812, 4, 3.6, 0.5, 0.003, True), ("DOORDASH*{rest}", 5812, 3, 3.5, 0.4, 0.02, False),
    ("UBER *TRIP", 4121, 4, 3.0, 0.6, 0.01, False), ("LYFT *RIDE {wd} {n4}", 4121, 2, 3.0, 0.6, 0.01, False),
    ("AMZN Mktp US*{x9}", 5942, 6, 3.4, 0.9, 0.04, False), ("Amazon.com*{x9}", 5999, 4, 3.5, 0.9, 0.04, False),
    ("TARGET 000{n5}", 5310, 4, 3.8, 0.8, 0.03, True), ("WAL-MART #{n4}", 5311, 4, 3.6, 0.8, 0.03, True),
    ("COSTCO WHSE #{n4}", 5300, 2, 4.8, 0.7, 0.02, True), ("CVS/PHARMACY #{n5}", 5912, 3, 2.9, 0.7, 0.01, True),
    ("WALGREENS #{n5}", 5912, 2, 2.9, 0.7, 0.01, True), ("THE HOME DEPOT #{n4}", 5200, 2, 4.2, 0.9, 0.04, True),
    ("APPLE.COM/BILL", 5818, 3, 1.9, 0.8, 0.01, False), ("GOOGLE *Google Play", 5818, 1.5, 2.2, 0.9, 0.01, False),
    ("GOOGLE *YouTubePremium", 4899, 0.6, 2.6, 0.1, 0.0, False), ("GOOGLE *CLOUD {x6}", 4816, 0.3, 2.5, 1.0, 0.0, False),
    ("COMCAST CABLE COMM", 4899, 0.8, 4.6, 0.2, 0.0, False), ("VERIZON WRLS {n5}", 4814, 0.8, 4.5, 0.2, 0.0, False),
    ("CITY OF {city} PARKING", 7523, 1, 1.8, 0.5, 0.0, True), ("CHIPOTLE {n4}", 5814, 2, 2.6, 0.3, 0.002, True),
    ("BEST BUY {n8}", 5732, 0.6, 4.5, 1.0, 0.05, True), ("AIRBNB * {x10}", 7011, 0.3, 5.5, 0.8, 0.05, False),
    ("DELTA AIR {n10}", 3058, 0.3, 5.8, 0.5, 0.03, False), ("PAYPAL *{shop}", 5999, 2, 3.3, 1.0, 0.03, False),
    ("ETSY*{shop}", 5999, 0.5, 3.2, 0.7, 0.03, False),
    # names that look like AI providers and are not (manual validation drops them)
    ("MAX AIR CONDITIONING", 1711, 0.05, 3.6, 0.5, 0.0, True), ("OPENAIRE BISTRO", 5812, 0.1, 3.4, 0.4, 0.0, True),
    ("CLAUDES BAKERY", 5462, 0.12, 2.5, 0.4, 0.0, True), ("GROKKER YOGA STUDIO", 7997, 0.05, 3.0, 0.2, 0.0, True),
    ("ETSY*PROMPTS CHATGPT CLAUDE", 5999, 0.03, 2.3, 0.3, 0.0, False),
]
CAFES = ["BLUE BOTTLE COFFEE", "RITUAL ROASTERS", "JOE AND THE JUICE", "PHILZ COFFEE", "THE DONUT SHOP", "TACO LOCO"]
RESTS = ["PANDA EXPRESS", "THAI BASIL", "LUIGIS PIZZA", "SUSHI ZEN", "SHAKE SHACK", "CAVA", "SWEETGREEN"]
SHOPS = ["VINTAGEFINDS", "HANDMADEBYJO", "PRINTSHOPCO", "EBAY O*{n10}", "STEAMGAMES", "NINTENDO"]

# provider: launch month, share of consumers who ever adopt, descriptors, base price, price above $50 (other plan),
# churn after month 1, churn after, arbitrary round numbers
SUBS = {
    "OpenAI": (2023 * 12 + 1, 0.45, ["OPENAI *CHATGPT SUBSCR", "CHATGPT SUBSCRIPTION", "OPENAI"], 20.00, 200.00, 0.25, 0.08),
    "Anthropic": (2023 * 12 + 8, 0.25, ["ANTHROPIC", "CLAUDE.AI SUBSCRIPTION", "CLAUDE AI"], 20.00, 100.00, 0.30, 0.10),
    "Google": (2024 * 12 + 1, 0.20, ["GOOGLE *Google One", "GOOGLE *Gemini"], 19.99, None, 0.30, 0.12),
    "xAI": (2025 * 12 + 1, 0.25, ["X.AI LLC", "SUPERGROK", "XAI GROK"], 30.00, 300.00, 0.35, 0.15),
    "Netflix": (FIRST, 0.5, ["NETFLIX.COM"], 15.49, None, 0.05, 0.02),
    "Spotify": (FIRST, 0.4, ["Spotify USA"], 10.99, None, 0.05, 0.03),
    "New York Times": (FIRST, 0.1, ["NYTimes*NYTimes Sub"], 4.00, None, 0.20, 0.05),
}
MCC_SUB = {"OpenAI": 5734, "Anthropic": 5734, "Google": 5818, "xAI": 5734, "Netflix": 4899, "Spotify": 5815, "New York Times": 5994}
PATTERNS = [("OpenAI", "OPENAI", "include"), ("OpenAI", "CHATGPT", "include"), ("OpenAI", "OPENAIRE", "exclude"),
            ("Anthropic", "ANTHROPIC", "include"), ("Anthropic", "CLAUDE", "include"), ("Anthropic", "CLAUDES BAKERY", "exclude"),
            ("Google", "GOOGLE ONE", "include"), ("Google", "GEMINI", "include"),
            ("xAI", "X AI", "include"), ("xAI", "GROK", "include"), ("xAI", "MAX AIR", "exclude"), ("xAI", "GROKKER", "exclude"),
            ("Netflix", "NETFLIX", "include"), ("Spotify", "SPOTIFY", "include"), ("New York Times", "NYTIMES", "include")]


def hexid(rng, n, k):
    return ["".join(r) for r in rng.choice(list("0123456789abcdef"), size=(n, k))]


def fill(tpl, rng, city):
    out = tpl
    for key, k in (("{n3}", 3), ("{n4}", 4), ("{n5}", 5), ("{n7}", 7), ("{n8}", 8), ("{n10}", 10)):
        while key in out:
            out = out.replace(key, "".join(rng.choice(list("0123456789"), k)), 1)
    for key, k in (("{x6}", 6), ("{x9}", 9), ("{x10}", 10)):
        while key in out:
            out = out.replace(key, "".join(rng.choice(list("BCDFHJKLMNPQRSTVWXYZ0123456789"), k)), 1)
    out = out.replace("{a3}", city[:3]).replace("{city}", city).replace("{wd}", rng.choice(["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]))
    out = out.replace("{cafe}", rng.choice(CAFES)).replace("{rest}", rng.choice(RESTS))
    if "{shop}" in out:
        out = fill(out.replace("{shop}", rng.choice(SHOPS)), rng, city)
    return out


def days_in(m):
    return pd.Period(year=m // 12, month=m % 12 + 1, freq="M").days_in_month


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--consumers", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=3001)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    N = a.consumers
    months = np.arange(FIRST, LAST + 1)
    cons = pd.DataFrame({"consumer_id": hexid(rng, N, 12)})
    cons["place"] = rng.integers(0, len(PLACES), N)
    cons["start"] = np.where(rng.random(N) < 0.15, rng.integers(FIRST, LAST - 18, N), FIRST)  # card opened later
    light = rng.random(N) < 0.2
    cons["lam"] = np.where(light, rng.uniform(12, 26, N), rng.uniform(24, 48, N))
    cons["n_cards"] = rng.choice([1, 2, 3], N, p=[0.5, 0.35, 0.15])
    cons["replace"] = np.where(rng.random(N) < 0.3, rng.integers(FIRST + 6, LAST, N), 10 ** 6)
    card_ids = np.array(hexid(rng, N * 6, 16)).reshape(N, 3, 2)

    # stores: a pool of named instances per template and city
    store_names, store_mcc, store_tpl, store_city = [], [], [], []
    for t, (tpl, mcc, *_rest) in enumerate(BACKGROUND):
        local = BACKGROUND[t][6]
        cities = range(len(PLACES)) if local else [-1]
        for c in cities:
            for _ in range(6 if ("{" in tpl) else 1):
                store_names.append(fill(tpl, rng, PLACES[max(c, 0)][0])); store_mcc.append(mcc); store_tpl.append(t); store_city.append(c)
    store_names = np.array(store_names, dtype=object); store_tpl = np.array(store_tpl); store_city = np.array(store_city)
    weights = np.array([b[2] for b in BACKGROUND], float); weights /= weights.sum()

    # background rows, vectorized
    ci, mi = np.meshgrid(np.arange(N), months, indexing="ij")
    ci, mi = ci.ravel(), mi.ravel()
    alive = mi >= cons["start"].to_numpy()[ci]
    ci, mi = ci[alive], mi[alive]
    lam = cons["lam"].to_numpy()[ci] * np.where(rng.random(len(ci)) < 0.05, 0.3, 1.0)  # quiet months
    n = rng.poisson(lam)
    rc, rm = np.repeat(ci, n), np.repeat(mi, n)
    R = len(rc)
    tpl = rng.choice(len(BACKGROUND), R, p=weights)
    home = cons["place"].to_numpy()[rc]
    # pick a store of that template, in the home city when local
    order = np.lexsort((store_city, store_tpl))
    key = store_tpl[order] * 100 + (store_city[order] + 1)
    want = tpl * 100 + np.where(np.array([BACKGROUND[t][6] for t in range(len(BACKGROUND))])[tpl], home + 1, 0)
    lo, hi = np.searchsorted(key, want, "left"), np.searchsorted(key, want, "right")
    sidx = order[lo + (rng.random(R) * (hi - lo)).astype(int)]
    mu = np.array([b[3] for b in BACKGROUND])[tpl]; sd = np.array([b[4] for b in BACKGROUND])[tpl]
    amt = np.round(np.exp(rng.normal(mu, sd)), 2)
    refund = rng.random(R) < np.array([b[5] for b in BACKGROUND])[tpl]
    amt = np.where(refund, -amt, amt)
    dim = np.array([days_in(m) for m in months])
    day = 1 + (rng.random(R) * dim[rm - FIRST]).astype(int)
    bg = pd.DataFrame({"ci": rc, "m": rm, "day": day, "amount": amt, "merchant_name": store_names[sidx],
                       "mcc": np.array(store_mcc)[sidx], "city_i": np.where(store_city[sidx] >= 0, store_city[sidx], home)})

    # subscriptions: a monthly state machine per consumer and provider
    rows, truth = [], []
    ai_any = rng.random(N) < 0.6            # oversampled payers
    annual_g1 = rng.random(N) < 0.06        # Google One lower tier, yearly, 19.99 (no AI)
    monthly_g1 = rng.random(N) < 0.10       # Google One lower tier, monthly, below the minimum
    for i in range(N):
        start = int(cons.at[i, "start"]); place = PLACES[cons.at[i, "place"]]; tax = place[2]
        gday = int(rng.integers(1, 29))
        if annual_g1[i]:
            m0 = int(rng.integers(max(start, FIRST), LAST + 1))
            for m in range(m0, LAST + 1, 12):
                rows.append((i, m, gday, round(19.99 * (1 + tax), 2), "GOOGLE *Google One", 5818, cons.at[i, "place"]))
        if monthly_g1[i]:
            p = float(rng.choice([1.99, 2.99, 9.99])); m0 = int(rng.integers(max(start, FIRST), LAST + 1))
            for m in range(m0, LAST + 1):
                rows.append((i, m, gday, round(p * (1 + tax), 2), "GOOGLE *Google One", 5818, cons.at[i, "place"]))
        for prov, (launch, share, descs, base, high, churn1, churn) in SUBS.items():
            is_ai = prov in ("OpenAI", "Anthropic", "Google", "xAI")
            if is_ai and (not ai_any[i] or rng.random() > share):
                continue
            if not is_ai and rng.random() > share:
                continue
            if prov == "Google" and annual_g1[i]:
                continue
            m = int(rng.integers(max(launch, start), LAST + 1))
            desc = descs[int(rng.integers(0, len(descs)))]
            bday = int(rng.integers(1, 29))
            age, high_left = 0, 0
            annual_plan = is_ai and prov == "Anthropic" and rng.random() < 0.05
            while m <= LAST:
                if annual_plan:
                    rows.append((i, m, bday, round(200.0 * (1 + tax), 2), desc, MCC_SUB[prov], cons.at[i, "place"]))
                    m += 12
                    if rng.random() < 0.5:
                        break
                    continue
                if high is not None and high_left == 0 and age > 0 and rng.random() < 0.01:
                    high_left = int(rng.integers(1, 4))
                price = high if high_left > 0 else base
                if prov == "Netflix" and m >= 2023 * 12:
                    price = 17.99
                if prov == "New York Times" and age >= 12:
                    price = 17.00
                amt = round(price * (1 + tax), 2)
                rows.append((i, m, min(bday, days_in(m)), amt, desc, MCC_SUB[prov], cons.at[i, "place"]))
                if amt < 50:
                    truth.append((i, prov, m))
                if rng.random() < 0.04:  # refund of this charge, same month or the next
                    rm_ = m if rng.random() < 0.4 else m + 1
                    if rm_ <= LAST:
                        rows.append((i, rm_, int(rng.integers(1, 29)), -amt, desc, MCC_SUB[prov], cons.at[i, "place"]))
                high_left = max(high_left - 1, 0)
                age += 1
                if rng.random() < (churn1 if age == 1 else churn):
                    # churned: may come back later
                    m += 1
                    while m <= LAST and rng.random() > 0.02:
                        m += 1
                    age = 0
                    continue
                m += 2 if rng.random() < 0.04 else 1      # a month skipped, then paying again
    sub = pd.DataFrame(rows, columns=["ci", "m", "day", "amount", "merchant_name", "mcc", "city_i"])
    sub = sub[sub["m"] >= cons["start"].to_numpy()[sub["ci"]]]
    df = pd.concat([bg, sub], ignore_index=True)

    # cards: slot 0 holds the subscriptions; a replaced card gets a new id
    slot = np.where(df.index >= len(bg), 0, (rng.random(len(df)) * cons["n_cards"].to_numpy()[df["ci"]]).astype(int))
    era = (df["m"].to_numpy() >= cons["replace"].to_numpy()[df["ci"]]).astype(int)
    df["card_id"] = card_ids[df["ci"].to_numpy(), slot, era]
    df["consumer_id"] = cons["consumer_id"].to_numpy()[df["ci"]]
    df["txn_date"] = [f"{m // 12:04d}-{m % 12 + 1:02d}-{d:02d}" for m, d in zip(df["m"], df["day"])]
    df["merchant_city"] = [PLACES[c][0] for c in df["city_i"]]
    df["merchant_state"] = [PLACES[c][1] for c in df["city_i"]]
    df = df.sample(frac=1.0, random_state=a.seed).sort_values("txn_date", kind="stable").reset_index(drop=True)
    df["txn_id"] = np.arange(1, len(df) + 1) + 7_000_000_000

    inp = os.path.join(a.out, "inputs"); tdir = os.path.join(inp, "transactions"); trd = os.path.join(a.out, "truth")
    for d in (tdir, trd):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)
    cols = ["txn_id", "card_id", "consumer_id", "txn_date", "amount", "merchant_name", "mcc", "merchant_city", "merchant_state"]
    for m, g in df.groupby("m", sort=True):
        g[cols].to_csv(os.path.join(tdir, f"part-{m // 12:04d}-{m % 12 + 1:02d}.csv.gz"), index=False, float_format="%.2f")
    pd.DataFrame(PATTERNS, columns=["provider", "pattern", "rule"]).to_csv(os.path.join(inp, "merchant_patterns.tsv"), sep="\t", index=False)
    demo = pd.DataFrame({"consumer_id": cons["consumer_id"],
                         "age_group": rng.choice(["18-24", "25-34", "35-44", "45-54", "55-64", "65+"], N),
                         "income_group": rng.choice(["<50k", "50k-100k", "100k-200k", ">200k", ""], N, p=[.15, .3, .3, .16, .09])})
    demo.to_csv(os.path.join(inp, "consumers.csv"), index=False)
    t = pd.DataFrame(truth, columns=["ci", "provider", "m"]).drop_duplicates()
    t = t[t["m"] >= cons["start"].to_numpy()[t["ci"]]]
    t["consumer_id"] = cons["consumer_id"].to_numpy()[t["ci"]]
    t["month"] = [f"{m // 12:04d}-{m % 12 + 1:02d}" for m in t["m"]]
    t[["consumer_id", "provider", "month"]].to_csv(os.path.join(trd, "subscribed.csv"), index=False)
    act = df.groupby(["consumer_id", "m"]).size().rename("n_txn").reset_index()
    act["month"] = [f"{m // 12:04d}-{m % 12 + 1:02d}" for m in act["m"]]
    act[["consumer_id", "month", "n_txn"]].to_csv(os.path.join(trd, "activity.csv"), index=False)
    print(f"rows {len(df)}, consumers {N}, merchants {df['merchant_name'].nunique()}, refunds {(df['amount'] < 0).sum()}, "
          f"truth rows {len(t)}")


if __name__ == "__main__":
    main()
