# NSE vs BSE Arbitrage Scanner (Upstox)

Read-only scanner that compares live **best bid/ask** of the same stock on NSE and BSE
via the Upstox API, subtracts estimated intraday costs, and lists gaps that stay
profitable. **It never places orders.**

## Setup

1. Create an app at the Upstox developer portal and note the API key, secret and set a redirect URI.
2. Install:
   ```bash
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cp .env.example .env     # then fill API key, secret, redirect URI
   ```
3. Log in (Upstox access tokens expire daily, so repeat each trading day):
   ```bash
   python auth.py
   ```
4. Scan:
   ```bash
   python scanner.py
   python scanner.py --capital 500000 --loop 5
   python scanner.py --top 10 --only-profitable
   python scanner.py --min-gap 0.1 --stocks mylist.txt
   ```
   Each row shows the stock's **NSE LTP, BSE LTP and bid/ask on both exchanges**.
   Output is sorted by **Gap %** (highest first) and colour-highlighted:
   green = profitable after costs, yellow = gap exists but costs eat it, grey = no gap.
   Use `--no-color` if your terminal shows odd characters.

## Run in the browser from GitHub (Codespaces)

1. Push this repo to GitHub (keep it **private**).
2. GitHub repo > Settings > Secrets and variables > **Codespaces** > add
   `UPSTOX_API_KEY`, `UPSTOX_API_SECRET`, `UPSTOX_REDIRECT_URI`.
3. Repo page > **Code** > **Codespaces** > **Create codespace on main**.
4. Wait for setup. The dashboard opens in a new browser tab (port 8501).
   If not: open the **Ports** tab and click the globe icon next to 8501.
5. In the sidebar: click the Upstox login link, log in, copy the redirected URL,
   paste it and press **Connect**. Repeat daily (token expires).
6. Stop the codespace when done to save your free hours.

Local alternative: `pip install -r requirements.txt && streamlit run app.py`

## How it works
- Downloads the Upstox instruments master (cached 24h) and pairs NSE_EQ / BSE_EQ listings by ISIN.
- Fetches quotes in batches of 100 keys.
- Direction A: buy NSE ask, sell BSE bid. Direction B: the reverse.
- Quantity = min(capital / buy price, top-of-book qty on both sides).
- Costs: brokerage, STT, exchange txn charges, SEBI, stamp duty, GST (see `costs.py`).

## Limitations
- Polling REST quotes is far slower than HFT firms; real gaps in liquid stocks close in milliseconds.
  Expect mostly "no opportunity", and treat anything shown as something to verify manually.
- Only top-of-book depth is used; bigger size will move the price.
- Intraday (MIS) both legs. Short-selling delivery stock is not allowed, so a real execution
  needs both legs to be intraday-eligible and filled together; leg risk is real.
- Cost rates are approximate. Check Upstox's current charges and edit `costs.py`.

## Disclaimer
Educational tool, not financial advice. Trading involves risk of loss.
