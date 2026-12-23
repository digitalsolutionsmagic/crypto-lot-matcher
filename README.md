# crypto-lot-matcher

A small free Python script that matches your crypto sales to your purchase lots, **oldest lot first (FIFO)**, one account at a time, and tells you when a purchase record is missing.

It exists for one boring problem: a broker's Form 1099-DA shows gross proceeds for a sale, but the cost basis is only as good as the purchase records behind it. This script shows you, row by row, which lot each sale used, the proceeds and basis for each piece, the holding period, and where your records have a hole.

> Records tool only. Not tax, legal or investment advice. It does not file anything and it does not know your full situation. Check the result with a tax professional before you rely on it.

## Quick start

Python 3.8 or newer, no packages to install.

```
python3 lot_matcher.py sample/buys.csv sample/sells.csv -o matched.csv
```

Output for the sample files (fictional data):

```
2026-08-04 Exchange-A BTC: 0.5 units from lot 2025-05-20: proceeds 1550.00, basis 1250.00, gain 300.00 (long-term)
2026-08-04 Exchange-A BTC: 0.5 units from lot 2026-03-01: proceeds 1550.00, basis 1300.00, gain 250.00 (short-term)
2026-09-01 Exchange-A ETH: 1.5 units from lot 2026-01-10: proceeds 5400.00, basis 4500.00, gain 900.00 (short-term)
2026-09-18 Wallet-B BTC: 0.2 units from lot 2026-02-02: proceeds 640.00, basis 560.00, gain 80.00 (short-term)
Total short-term gain/loss (matched sales only): 1230.00
Total long-term gain/loss (matched sales only): 300.00
Wrote 4 matched rows to matched.csv
```

A sale that draws on two lots is split into two rows, so each piece gets its own holding period.

## Input files

`buys.csv`

| column | meaning |
| --- | --- |
| account | the exchange account or wallet this lot sits in |
| asset | ticker, for example BTC |
| date | purchase date, `YYYY-MM-DD` |
| units | how many units you bought |
| cost_usd | total cost in USD (add fees here if your preparer agrees) |

`sells.csv`

| column | meaning |
| --- | --- |
| account | the account the sale happened in |
| asset | ticker |
| date | sale date, `YYYY-MM-DD` |
| units | how many units you sold |
| proceeds_usd | total proceeds in USD (subtract fees here if your preparer agrees) |

The output file `matched.csv` has one row per lot piece: `sale_date, account, asset, units, acquired, days_held, proceeds_usd, basis_usd, gain_usd, term`.

## When a purchase record is missing

If a sale needs more units than your earlier purchases in that account contain, the script stops that account and asset instead of guessing:

```
STOP 2026-09-18 Exchange-A BTC: 0.3 of 0.8 units have no purchase lot dated on or before the sale. Fix your records first.
SKIPPED 2026-10-02 Exchange-A BTC: the sale on 2026-09-18 has missing purchase records, so later results for this account and asset would be wrong
```

Try it with `sample/sells_missing_lot.csv`. The exit code is 1 when anything was stopped, so you can use it in a script.

## What it does and does not do

- Matches FIFO, per `account` and `asset`. Lots in one account are never used for a sale in another.
- Only uses lots dated on or before the sale date.
- "Long" means the sale date is after the one-year anniversary of the purchase date. A purchase on 29 February uses 1 March as the anniversary, so check that edge case by hand.
- Does **not** support specific identification, other lot methods, or fee columns.
- Does **not** follow transfers between your own wallets. Enter a transferred lot in the destination account as a purchase with its original date and original cost.
- Does **not** fetch prices and does **not** handle income events such as staking or airdrops.

For how brokers report from 2025 on, read the IRS [Instructions for Form 1099-DA](https://www.irs.gov/instructions/i1099da) and Notice 2026-20 (temporary relief on identifying units held in broker custody).

## Tests

```
python3 -m unittest -v test_lot_matcher
```

## A paid kit, if you want one

I also sell a spreadsheet kit for the same job: the **1099-DA Basis Rebuilder**, with a lot-by-lot workbook and a checklist. Disclosure: I am the seller. It is paid in USDC on Base through a Payaion link, so it only suits people who already hold USDC. Details: https://throbbing-water-9fc1.digitalsolutionsmagic.workers.dev/products/1099-da-cost-basis/

The script in this repo is free under the MIT license and works without the kit.
