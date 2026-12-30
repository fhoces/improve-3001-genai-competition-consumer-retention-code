# Improvement report: Competition in Generative AI

| | |
|---|---|
| Study | Competition in Generative AI: Evidence from Consumer Demand |
| Authors | Mark Egan, Dominic Russel, Claire Shi and Vincent Yao, 2026 |
| Version used | Harvard Business School Working Paper 27-037, 16 October 2026 (https://www.hbs.edu/faculty/Pages/item.aspx?num=69649), the same paper as NBER Working Paper 35953 (https://doi.org/10.3386/w35953). The NBER PDF could not be opened, by script or in a browser, so the two editions were not compared. |
| Census score before | 3 of 7: method described in detail (card transactions of 174 million consumers, subscriptions found by merchant names, retention as the share still paying after a number of months); no code or data published |
| Census score after | 4 of 7: code of ours from the paper, from card transactions to the retention curves of Figure 5a; mark "our code, never run on the authors' data" |
| Date | 29 December 2026 |
| Done by | Claude Opus 5.5, under the census project's improvement protocol |
| Cost | 5.66 dollars at API list prices: 2.95 for the searches, the code and its checks and 2.71 for the second check and this repository |

## 1. Summary
The authors published no code and no data, and their card transactions are private. This repository adds Python code, written from the paper alone, that goes from card transactions as the paper describes them to its retention curves by provider (Figure 5a): a year after their first payment, 20 to 45 percent of customers still pay for the major AI services. The code was tested only on made-up card data, so the new score says the method can now be run by anyone who holds such data, not that the authors' numbers were reproduced.

## 2. What the authors published
The paper, with the data in Section 2, the retention measure in Section 3 and the note of Figure 5, and the way AI transactions are found in Appendix A.1. No code, no list of merchant names, no file behind Figure 5. Places searched at the census intake and reading (25 and 26 December 2026): the NBER page (no link to materials; the PDF and the author pages refused automated requests), the Harvard Business School page (refused automated requests), the authors' personal sites and one author's GitHub account, a chart of the retention curves on an article of the authors' school (no download), Zenodo, Hugging Face, web searches (nothing); OSF and Harvard Dataverse could not be searched. Searched again on 29 December 2026: GitHub repositories (three searches by title and topic), one author's repository list, and DataCite: nothing new.

## 3. What was improved
`code/retention.py` holds the chain. It reads card transaction files in pieces, counts transactions by consumer and month and keeps the months with at least 20 (Section 2), finds AI transactions by merchant name from a list given as an input file, keeps payments above zero and below $50 (footnote 4), applies the Google rules of Appendix A.1 (a minimum amount and a paying month next to it), sets each consumer's cohort at the month of the first payment (for Google, the second, as the note of Figure 5 says), and computes retention at month M as pooled counts over all cohorts observed for at least M months.

`code/settings.json` holds every choice the paper leaves open as a named switch, with its place in the paper. `code/run_all.py` runs the whole chain in one command.

`test/make_madeup.py` writes made-up card data shaped like the panel the paper describes: 2.9 million transactions of 1,500 consumers from January 2021 to April 2026, about 1,700 merchant names with store numbers and order codes, sales tax on subscription prices, refunds, skipped months, several cards per consumer and replaced cards, months below 20 transactions, plans above $50, lower Google One tiers, and names that look like AI providers and are not. Payers of AI services are oversampled, and churn rates are round arbitrary numbers, not taken from the paper.

## 4. How it was checked
Small hand cases with numbers worked by hand, and the full chain on the made-up data against a separate, simple loop that reads only the generator's own record of who held a plan in which month, never the card files. All checks passed: for each of the four providers, every month from 0 to 13 gives the same counts both ways.

Fifteen planted errors, each a change of one or two lines in a copy of the code, were all caught by both sets of tests: a refund counted as a payment; a skipped month read as churn; cohorts by calendar year; the share taken over all consumers; the $50 filter left out; the 20-transaction rule left out; the Google adjacent-month rule left out; the exclude list ignored; an average of cohort rates in place of pooled counts; cohorts not yet observed kept; the cohort set by the first payment to any provider; the 20 transactions counted by card instead of by consumer; a name of two providers given to one of them; the Google curve started at the calendar month after the first payment; merchant names not normalized. A run from a clean copy gave identical files.

A second check by a new agent wrote its own version of the retention step from the paper and the note written before any run, without reading this code, and ran it on the same made-up files: every count, for every provider and every month from 0 to 13, was the same. The last five planted errors above are the checker's; at first the hand cases missed them and only the made-up panel caught them, so a second hand case was added (`test/test_all.py`), and the hand cases alone now catch all fifteen.

## 5. What it does not do
It was never run on the authors' card data, so none of the paper's numbers is reproduced or checked. The retention values it prints on the made-up data mean nothing about AI services. The list of merchant names and the Google minimum amount are not printed in the paper, so a user must supply both; the authors' manual check of the matched names is stood in for by an exclude list. Figure 5b (month-to-month retention), the benchmarks beyond what the same code gives, the counts of payers (Figure 1) and the demand model are not built. The model that wrote this code is made by Anthropic, one of the four providers the paper studies; the code treats all providers alike.

## 6. Choices the paper does not state
Fifteen choices are listed in `out/choices.tsv` with their defaults. The ones that could move the numbers most: a month with fewer than 20 transactions counts as not paying (the other reading drops it at that month); "still paying" means paying in the month M after the first payment, so a skipped month followed by a return counts in the later month (the other reading asks for every month in between); a refund never changes a month that holds a payment (the other reading nets them); the Google minimum amount has no default. All choices were written down before any run.

## 7. How to get the data
The card transactions come from Fiserv and are private; the paper does not say how they can be obtained. The list of merchant names is not printed and would have to come from the authors or be built and checked by the user. The repository holds no data, only the generator of made-up files.

## 8. How to run it
Python 3.11 with pandas 2.2 and numpy 1.26. From the folder `improved/`:

- Made-up data: `python3 test/make_madeup.py madeup`
- The chain: `python3 code/run_all.py madeup/inputs --out out/madeup --set google_min_amount=18` (the inputs folder holds `transactions/` and `merchant_patterns.tsv`; 18 is a value for the made-up data only)
- Tests: `python3 test/test_all.py code madeup` and `python3 test/planted.py code madeup` (with `none` in place of `madeup`, the hand cases only, in a few seconds)

## 9. Files
`code/` the chain and its settings. `test/` the generator of made-up data, the tests and the planted errors. `out/` the checks, the choices and the outputs on made-up data, written to `out/madeup/` by the command above and not kept in this repository, since retention on made-up data says nothing about the providers. `log/frozen.txt` the note written before any code was run. The made-up files themselves (about 80 MB) are not included: `test/make_madeup.py` writes them again, identical in content. There is no `original/` folder: the authors published no code.
