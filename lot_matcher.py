#!/usr/bin/env python3
"""Match crypto sales to purchase lots, oldest lot first (FIFO).

Each (account, asset) pair is matched on its own. Records tool only:
not tax, legal or investment advice.
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal as D, InvalidOperation

CENT = D("0.01")


class InputError(Exception):
    pass


def read_csv(path, required):
    try:
        f = open(path, newline="", encoding="utf-8-sig")
    except FileNotFoundError:
        raise InputError(f"file not found: {path}")
    with f:
        reader = csv.DictReader(f)
        names = [n.strip() for n in (reader.fieldnames or [])]
        missing = [c for c in required if c not in names]
        if missing:
            raise InputError(f"{path}: missing column(s): {', '.join(missing)}")
        rows = []
        for line, raw in enumerate(reader, start=2):
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            if any(row.values()):
                rows.append((line, row))
        return rows


def to_date(path, line, text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{path} line {line}: date '{text}' must look like 2026-08-04")


def to_decimal(path, line, name, text, allow_zero):
    try:
        n = D(text)
    except InvalidOperation:
        raise InputError(f"{path} line {line}: {name} '{text}' is not a number")
    if not n.is_finite():
        raise InputError(f"{path} line {line}: {name} '{text}' is not a number")
    if n < 0 or (n == 0 and not allow_zero):
        need = "zero or more" if allow_zero else "more than zero"
        raise InputError(f"{path} line {line}: {name} must be {need}")
    return n


def held_more_than_a_year(acquired, sold):
    """True when the sale date is after the one-year anniversary of the purchase date."""
    try:
        anniversary = acquired.replace(year=acquired.year + 1)
    except ValueError:  # purchase on Feb 29: use Mar 1 (the later date, so the safer choice)
        anniversary = date(acquired.year + 1, 3, 1)
    return sold > anniversary


def load_lots(path):
    lots = defaultdict(list)
    for line, r in read_csv(path, ["account", "asset", "date", "units", "cost_usd"]):
        units = to_decimal(path, line, "units", r["units"], allow_zero=False)
        lots[(r["account"], r["asset"].upper())].append({
            "date": to_date(path, line, r["date"]),
            "units": units,
            "left": units,
            "cost": to_decimal(path, line, "cost_usd", r["cost_usd"], allow_zero=True),
            "line": line,
        })
    return lots


def load_sales(path):
    sales = []
    for line, r in read_csv(path, ["account", "asset", "date", "units", "proceeds_usd"]):
        sales.append({
            "account": r["account"],
            "asset": r["asset"].upper(),
            "date": to_date(path, line, r["date"]),
            "units": to_decimal(path, line, "units", r["units"], allow_zero=False),
            "proceeds": to_decimal(path, line, "proceeds_usd", r["proceeds_usd"], allow_zero=True),
            "line": line,
        })
    return sales


def match_sales(lots, sales):
    """Return (rows, problems). A sale is matched completely or not at all."""
    rows, problems, blocked = [], [], {}
    for s in sorted(sales, key=lambda x: (x["date"], x["line"])):
        key = (s["account"], s["asset"])
        label = f"{s['date']} {s['account']} {s['asset']}"
        if key in blocked:
            problems.append(
                f"SKIPPED {label}: the sale on {blocked[key]} has missing purchase records, "
                "so later results for this account and asset would be wrong"
            )
            continue
        usable = sorted(
            (l for l in lots.get(key, []) if l["date"] <= s["date"] and l["left"] > 0),
            key=lambda l: (l["date"], l["line"]),
        )
        need, pieces = s["units"], []
        for lot in usable:
            if need == 0:
                break
            take = min(need, lot["left"])
            pieces.append((lot, take, lot["cost"] * take / lot["units"]))
            need -= take
        if need > 0:
            blocked[key] = s["date"]
            problems.append(
                f"STOP {label}: {need} of {s['units']} units have no purchase lot dated on or "
                "before the sale. Fix your records first."
            )
            continue
        for lot, take, _ in pieces:
            lot["left"] -= take
        total = s["proceeds"].quantize(CENT, ROUND_HALF_UP)
        given = D(0)
        for i, (lot, take, basis) in enumerate(pieces):
            if i == len(pieces) - 1:
                proceeds = total - given
            else:
                proceeds = (total * take / s["units"]).quantize(CENT, ROUND_HALF_UP)
                given += proceeds
            basis = basis.quantize(CENT, ROUND_HALF_UP)
            rows.append({
                "sale_date": s["date"].isoformat(),
                "account": s["account"],
                "asset": s["asset"],
                "units": take,
                "acquired": lot["date"].isoformat(),
                "days_held": (s["date"] - lot["date"]).days,
                "proceeds_usd": proceeds,
                "basis_usd": basis,
                "gain_usd": proceeds - basis,
                "term": "long" if held_more_than_a_year(lot["date"], s["date"]) else "short",
            })
    return rows, problems


FIELDS = ["sale_date", "account", "asset", "units", "acquired", "days_held",
          "proceeds_usd", "basis_usd", "gain_usd", "term"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="FIFO lot matcher for crypto sales (records tool, not tax advice).")
    ap.add_argument("buys", help="CSV: account,asset,date,units,cost_usd")
    ap.add_argument("sells", help="CSV: account,asset,date,units,proceeds_usd")
    ap.add_argument("-o", "--out", default="matched.csv", help="output CSV (default matched.csv)")
    args = ap.parse_args(argv)
    try:
        rows, problems = match_sales(load_lots(args.buys), load_sales(args.sells))
    except InputError as e:
        sys.exit(f"ERROR: {e}")

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    for r in rows:
        print(f"{r['sale_date']} {r['account']} {r['asset']}: {r['units']} units from lot {r['acquired']}: "
              f"proceeds {r['proceeds_usd']}, basis {r['basis_usd']}, gain {r['gain_usd']} ({r['term']}-term)")
    for term in ("short", "long"):
        total = sum((r["gain_usd"] for r in rows if r["term"] == term), D(0))
        print(f"Total {term}-term gain/loss (matched sales only): {total}")
    for p in problems:
        print(p)
    print(f"Wrote {len(rows)} matched rows to {args.out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
