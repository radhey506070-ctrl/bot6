#!/usr/bin/env python3
"""
NSE vs BSE arbitrage scanner using Upstox live market quotes (read-only, no orders placed).

Uses best bid/ask (top of depth):
  Direction A: buy on NSE at ask, sell on BSE at bid
  Direction B: buy on BSE at ask, sell on NSE at bid
For each stock both NSE and BSE prices (LTP and bid/ask) are shown, plus the
direction with the bigger price gap.

Output is sorted by Gap % (highest first) and colour-highlighted:
  GREEN  = PROFIT    -> gap is still positive after estimated costs
  YELLOW = GAP<COST  -> price gap exists but costs eat it
  GREY   = -         -> no crossed market (no gap)
"""
import argparse
import os
import time
from datetime import datetime

import pandas as pd
from dotenv import load_dotenv

from costs import round_trip_cost
from upstox_client import UpstoxClient, build_pairs

NAN = float("nan")
RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"
GREEN_BG = "\033[1;30;42m"   # bold black text on green
YELLOW = "\033[33m"


def top_of_book(q):
    depth = q.get("depth") or {}
    buy = (depth.get("buy") or [{}])[0]
    sell = (depth.get("sell") or [{}])[0]
    return (buy.get("price") or 0, buy.get("quantity") or 0,
            sell.get("price") or 0, sell.get("quantity") or 0)


def evaluate(symbol, nse_q, bse_q, capital):
    n_bid, n_bq, n_ask, n_aq = top_of_book(nse_q)
    b_bid, b_bq, b_ask, b_aq = top_of_book(bse_q)
    best = None
    # (buy exchange, buy price, buy qty avail, sell exchange, sell price, sell qty avail)
    for be, bp, bqty, se, sp, sqty in (
        ("NSE", n_ask, n_aq, "BSE", b_bid, b_bq),
        ("BSE", b_ask, b_aq, "NSE", n_bid, n_bq),
    ):
        if bp <= 0 or sp <= 0:
            continue
        gap = (sp - bp) / bp * 100
        qty = int(min(capital // bp, bqty, sqty))
        if qty >= 1:
            gross = (sp - bp) * qty
            cost = round_trip_cost(bp, sp, qty, be, se)
            net = gross - cost
            net_pct = net / (bp * qty) * 100
        else:
            gross = cost = net = net_pct = NAN

        if pd.notna(net) and net > 0:
            signal = "PROFIT"
        elif gap > 0:
            signal = "GAP<COST"
        else:
            signal = "-"

        row = {
            "Symbol": symbol,
            "NSE LTP": round(nse_q.get("last_price") or 0, 2),
            "BSE LTP": round(bse_q.get("last_price") or 0, 2),
            "NSE Bid/Ask": f"{n_bid:.2f}/{n_ask:.2f}",
            "BSE Bid/Ask": f"{b_bid:.2f}/{b_ask:.2f}",
            "Gap %": round(gap, 3), "Buy": be, "Buy@": round(bp, 2),
            "Sell": se, "Sell@": round(sp, 2), "Qty": qty,
            "Net Rs": round(net, 2) if pd.notna(net) else NAN,
            "Net %": round(net_pct, 3) if pd.notna(net_pct) else NAN,
            "Signal": signal,
        }
        if best is None or row["Gap %"] > best["Gap %"]:
            best = row
    return best


def scan(client, pairs, capital):
    keys = [p["nse_key"] for p in pairs] + [p["bse_key"] for p in pairs]
    quotes = client.quotes(keys)
    rows = []
    for p in pairs:
        nq, bq = quotes.get(p["nse_key"]), quotes.get(p["bse_key"])
        if not nq or not bq:
            continue
        r = evaluate(p["symbol"], nq, bq, capital)
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


def run_once(client, pairs, args):
    print(f"\n=== NSE vs BSE (Upstox) @ {datetime.now():%H:%M:%S} | "
          f"capital/trade Rs {args.capital:,.0f} | {len(pairs)} pairs | sorted by Gap % ===")
    df = scan(client, pairs, args.capital)
    if df.empty:
        print("No quotes received (market closed or no depth data).")
        return

    df = df.sort_values("Gap %", ascending=False)
    if args.only_profitable:
        df = df[df["Signal"] == "PROFIT"]
    if args.min_gap is not None:
        df = df[df["Gap %"] >= args.min_gap]
    df = df.head(args.top).reset_index(drop=True)
    if df.empty:
        print("Nothing matches the filters right now.")
        return

    df = df[["Symbol", "NSE LTP", "BSE LTP", "NSE Bid/Ask", "BSE Bid/Ask", "Gap %",
             "Buy", "Buy@", "Sell", "Sell@", "Qty", "Net Rs", "Net %", "Signal"]]
    df.insert(0, "#", range(1, len(df) + 1))
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    lines = df.to_string(index=False, na_rep="-").split("\n")
    print(lines[0])
    for line, (_, r) in zip(lines[1:], df.iterrows()):
        if args.no_color:
            print(line)
            continue
        if r["Signal"] == "PROFIT":
            color = GREEN_BG
        elif r["Signal"] == "GAP<COST":
            color = YELLOW
        else:
            color = DIM
        if r["#"] == 1 and r["Signal"] != "-":
            color = BOLD + color
        print(f"{color}{line}{RESET}")
    if not args.no_color:
        print(f"\n{GREEN_BG} PROFIT {RESET} gap survives costs   "
              f"{YELLOW}GAP<COST{RESET} gap exists, costs eat it   "
              f"{DIM}-  no gap{RESET}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--capital", type=float, default=100000, help="max Rs per trade")
    ap.add_argument("--stocks", default="watchlist.txt", help="file of NSE symbols")
    ap.add_argument("--top", type=int, default=25, help="show top N by Gap %% (default 25)")
    ap.add_argument("--min-gap", type=float, default=None, help="only show Gap %% >= this")
    ap.add_argument("--only-profitable", action="store_true", help="hide rows where costs eat the gap")
    ap.add_argument("--no-color", action="store_true", help="disable colour highlighting")
    ap.add_argument("--loop", type=int, default=0, help="refresh every N sec (0 = once)")
    args = ap.parse_args()

    os.system("")  # enables ANSI colours on Windows 10+ terminals
    load_dotenv()
    client = UpstoxClient(os.getenv("UPSTOX_ACCESS_TOKEN"))

    with open(args.stocks) as f:
        symbols = [ln.strip().upper() for ln in f if ln.strip()]
    pairs, missing = build_pairs(symbols)
    if missing:
        print("Skipped (not found on both exchanges):", ", ".join(missing))
    if not pairs:
        raise SystemExit("No valid NSE/BSE pairs found.")

    if args.loop > 0:
        try:
            while True:
                os.system("cls" if os.name == "nt" else "clear")
                run_once(client, pairs, args)
                time.sleep(args.loop)
        except KeyboardInterrupt:
            print("\nStopped.")
    else:
        run_once(client, pairs, args)


if __name__ == "__main__":
    main()
