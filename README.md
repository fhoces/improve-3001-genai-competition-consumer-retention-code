# Improvement of "Competition in Generative AI: Evidence from Consumer Demand" (Egan, Russel, Shi and Yao)

NBER Working Paper 35953, October 2026; read here in the edition of Harvard Business School Working Paper 27-037 (16 October 2026).

**What was improved, and how it was checked: see the report, [IMPROVEMENT-REPORT.md](IMPROVEMENT-REPORT.md).**

This repository holds one improvement made by the census of quantitative analyses of AI and the US economy: Python code, written from the paper
by the census project, that goes from card transactions as the paper describes them to the retention curves by provider of its Figure 5a, with
tests on made-up card data. It was never run on the authors' data. Everything is in `improved/`. It holds none of the authors' materials and no
input data.

## Where to get the original materials

- **The paper**: NBER Working Paper 35953, https://doi.org/10.3386/w35953 (the NBER PDF could not be opened for this work); Harvard Business
  School Working Paper 27-037, https://www.hbs.edu/faculty/Pages/item.aspx?num=69649 (the edition read). The authors published no code and no
  data for it. Section 2 of the report lists the places searched.
- **Card transactions** (Fiserv panel, January 2021 to April 2026): private. The paper does not say how they can be obtained.
- **The list of merchant names by provider** (Appendix A.1 gives two examples): not printed. A user supplies it as `merchant_patterns.tsv`
  (columns provider, pattern, rule with include or exclude).
- **The minimum Google amount** (Appendix A.1): not printed. A user sets it with `--set google_min_amount=<dollars>`.

## Running

Python 3.11 with pandas 2.2 and numpy 1.26. From `improved/`:

    python3 test/make_madeup.py madeup                     # made-up card data, about 80 MB
    python3 code/run_all.py madeup/inputs --out out/madeup --set google_min_amount=18
    python3 test/test_all.py code madeup                   # hand cases and the made-up panel
    python3 test/planted.py code madeup                    # 15 planted errors, each must fail
    python3 test/test_all.py code none                     # hand cases only, a few seconds

With real data, the inputs folder holds `transactions/` (card files, one row per transaction) and `merchant_patterns.tsv`. Every choice the
paper leaves open is a named switch in `code/settings.json`, listed with its place in the paper in `out/choices.tsv`.
