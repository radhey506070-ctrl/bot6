"""Approximate intraday equity cost model (INR). Verify rates with Upstox's charges page."""

BROKERAGE_FLAT = 20.0          # Rs per executed order
BROKERAGE_PCT_CAP = 0.001      # or 0.1% of turnover, whichever is lower
STT_SELL_PCT = 0.00025         # 0.025% on sell side (intraday)
TXN_PCT = {"NSE": 0.0000297, "BSE": 0.0000375}
SEBI_PCT = 0.000001
STAMP_BUY_PCT = 0.00003
GST_PCT = 0.18


def _brokerage(turnover: float) -> float:
    return min(BROKERAGE_FLAT, turnover * BROKERAGE_PCT_CAP)


def round_trip_cost(buy_price, sell_price, qty, buy_ex, sell_ex):
    buy_val, sell_val = buy_price * qty, sell_price * qty
    brokerage = _brokerage(buy_val) + _brokerage(sell_val)
    stt = sell_val * STT_SELL_PCT
    txn = buy_val * TXN_PCT[buy_ex] + sell_val * TXN_PCT[sell_ex]
    sebi = (buy_val + sell_val) * SEBI_PCT
    stamp = buy_val * STAMP_BUY_PCT
    gst = (brokerage + txn + sebi) * GST_PCT
    return brokerage + stt + txn + sebi + stamp + gst
