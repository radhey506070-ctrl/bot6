"""Thin Upstox v2 REST client: instruments master + market quotes (read-only)."""
import io
import time
from pathlib import Path

import pandas as pd
import requests

BASE = "https://api.upstox.com/v2"
INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/complete.csv.gz"
CACHE_DIR = Path(".cache")
CACHE_FILE = CACHE_DIR / "instruments.csv.gz"
BATCH = 100  # instrument keys per quotes request


class UpstoxClient:
    def __init__(self, access_token: str):
        if not access_token:
            raise SystemExit("UPSTOX_ACCESS_TOKEN missing. Run: python auth.py")
        self.s = requests.Session()
        self.s.headers.update({
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
        })

    def quotes(self, instrument_keys):
        """Return {instrument_token: quote_dict} (quote has last_price and depth)."""
        out = {}
        for i in range(0, len(instrument_keys), BATCH):
            batch = instrument_keys[i:i + BATCH]
            r = self.s.get(f"{BASE}/market-quote/quotes",
                           params={"instrument_key": ",".join(batch)}, timeout=15)
            if r.status_code == 401:
                raise SystemExit("Access token expired (Upstox tokens reset daily). Run: python auth.py")
            r.raise_for_status()
            for key, q in r.json().get("data", {}).items():
                out[q.get("instrument_token", key)] = q
        return out


def load_instruments() -> pd.DataFrame:
    """NSE_EQ + BSE_EQ instruments, cached for 24h."""
    CACHE_DIR.mkdir(exist_ok=True)
    fresh = CACHE_FILE.exists() and (time.time() - CACHE_FILE.stat().st_mtime) < 86400
    if not fresh:
        r = requests.get(INSTRUMENTS_URL, timeout=60)
        r.raise_for_status()
        CACHE_FILE.write_bytes(r.content)
    df = pd.read_csv(io.BytesIO(CACHE_FILE.read_bytes()), compression="gzip")
    return df[df["exchange"].isin(["NSE_EQ", "BSE_EQ"])]


def build_pairs(symbols):
    """Match NSE and BSE listings of the same stock via ISIN (part after '|' in instrument_key)."""
    df = load_instruments()
    nse = df[df["exchange"] == "NSE_EQ"].drop_duplicates("tradingsymbol").set_index("tradingsymbol")
    bse = df[df["exchange"] == "BSE_EQ"].copy()
    bse["isin"] = bse["instrument_key"].str.split("|").str[1]
    bse = bse.drop_duplicates("isin").set_index("isin")

    pairs, missing = [], []
    for sym in symbols:
        if sym not in nse.index:
            missing.append(sym)
            continue
        nse_key = nse.loc[sym, "instrument_key"]
        isin = nse_key.split("|")[1]
        if isin not in bse.index:
            missing.append(sym)
            continue
        pairs.append({"symbol": sym, "nse_key": nse_key, "bse_key": bse.loc[isin, "instrument_key"]})
    return pairs, missing
