"""Streamlit dashboard for the NSE vs BSE arbitrage scanner (runs in a browser tab)."""
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv, set_key

from scanner import scan
from upstox_client import UpstoxClient, build_pairs

load_dotenv()
st.set_page_config(page_title="NSE vs BSE Arbitrage Scanner", layout="wide")
st.title("NSE vs BSE Arbitrage Scanner")

DEFAULT_WATCHLIST = Path("watchlist.txt").read_text() if Path("watchlist.txt").exists() else "RELIANCE\nTCS"
COLUMNS = ["Symbol", "NSE LTP", "BSE LTP", "NSE Bid/Ask", "BSE Bid/Ask", "Gap %",
           "Buy", "Buy@", "Sell", "Sell@", "Qty", "Net Rs", "Net %", "Signal"]


# ---------------------------------------------------------------- login
def login_url(cid, redirect):
    return ("https://api.upstox.com/v2/login/authorization/dialog"
            f"?client_id={cid}&redirect_uri={quote(redirect, safe='')}&response_type=code")


def exchange_code(cid, secret, redirect, pasted):
    code = parse_qs(urlparse(pasted).query).get("code", [pasted.strip()])[0]
    r = requests.post(
        "https://api.upstox.com/v2/login/authorization/token",
        headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        data={"code": code, "client_id": cid, "client_secret": secret,
              "redirect_uri": redirect, "grant_type": "authorization_code"},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


with st.sidebar:
    st.header("Upstox login")
    cid = os.getenv("UPSTOX_API_KEY") or st.text_input("API key")
    secret = os.getenv("UPSTOX_API_SECRET") or st.text_input("API secret", type="password")
    redirect = os.getenv("UPSTOX_REDIRECT_URI") or st.text_input("Redirect URI", "https://127.0.0.1:5000/")

    if cid and redirect:
        st.markdown(f"**1.** [Open Upstox login]({login_url(cid, redirect)})")
        st.caption("After login the page may show an error. That is fine: copy the full URL from the address bar.")
        pasted = st.text_input("**2.** Paste redirected URL (or code)")
        if st.button("Connect") and pasted and secret:
            try:
                st.session_state["token"] = exchange_code(cid, secret, redirect, pasted)
                Path(".env").touch(exist_ok=True)
                set_key(".env", "UPSTOX_ACCESS_TOKEN", st.session_state["token"])
                st.success("Connected")
            except Exception as e:
                st.error(f"Login failed: {e}")

    st.divider()
    st.header("Scanner settings")
    capital = st.number_input("Capital per trade (Rs)", 10000, 10_000_000, 100000, step=10000)
    top = st.slider("Show top N by Gap %", 5, 100, 25)
    min_gap = st.number_input("Min Gap % (0 = show all)", 0.0, 10.0, 0.0, step=0.05)
    only_profit = st.checkbox("Only profitable after costs", False)
    refresh = st.selectbox("Auto refresh", [0, 3, 5, 10, 30], index=2,
                           format_func=lambda x: "off" if x == 0 else f"every {x}s")
    watchlist = st.text_area("Watchlist (NSE symbols, one per line)", DEFAULT_WATCHLIST, height=200)

token = st.session_state.get("token") or os.getenv("UPSTOX_ACCESS_TOKEN")
if not token:
    st.info("Sidebar mein Upstox login complete karo (roz ek baar, token daily expire hota hai).")
    st.stop()

symbols = tuple(s.strip().upper() for s in watchlist.splitlines() if s.strip())


@st.cache_data(ttl=3600, show_spinner="Loading NSE/BSE instrument list...")
def get_pairs(symbols):
    return build_pairs(list(symbols))


pairs, missing = get_pairs(symbols)
if missing:
    st.caption("Skipped (not on both exchanges): " + ", ".join(missing))
if not pairs:
    st.error("No valid NSE/BSE pairs found.")
    st.stop()

client = UpstoxClient(token)


def row_style(row):
    if row["Signal"] == "PROFIT":
        css = "background-color:#c8e6c9;color:#000;font-weight:bold"
    elif row["Signal"] == "GAP<COST":
        css = "background-color:#fff3cd;color:#000"
    else:
        css = "color:#888"
    return [css] * len(row)


@st.fragment(run_every=refresh if refresh else None)
def live_table():
    try:
        df = scan(client, pairs, capital)
    except SystemExit as e:
        st.error(str(e))
        return
    except Exception as e:
        st.error(f"Could not fetch quotes: {e}")
        return
    if df.empty:
        st.warning("No quotes received (market closed or no depth data). Market hours: 9:15 to 15:30 IST.")
        return

    df = df.sort_values("Gap %", ascending=False)
    if only_profit:
        df = df[df["Signal"] == "PROFIT"]
    if min_gap > 0:
        df = df[df["Gap %"] >= min_gap]
    df = df.head(top).reset_index(drop=True)[COLUMNS]
    df.index = df.index + 1

    c1, c2, c3 = st.columns(3)
    c1.metric("Pairs scanned", len(pairs))
    c2.metric("Profitable after costs", int((df["Signal"] == "PROFIT").sum()))
    c3.metric("Updated", datetime.now().strftime("%H:%M:%S"))

    if df.empty:
        st.info("Nothing matches the filters right now.")
        return
    styled = df.style.apply(row_style, axis=1).format(
        {"Gap %": "{:.3f}", "Net %": "{:.3f}", "Net Rs": "{:.2f}", "NSE LTP": "{:.2f}",
         "BSE LTP": "{:.2f}", "Buy@": "{:.2f}", "Sell@": "{:.2f}"}, na_rep="-")
    st.dataframe(styled, use_container_width=True, height=min(900, 40 + 35 * len(df)))
    st.caption("Green = profitable after costs | Yellow = gap exists but costs eat it | Grey = no gap. "
               "Read-only scanner: no orders are placed.")


live_table()
