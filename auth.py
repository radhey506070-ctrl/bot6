"""Daily Upstox login helper. Saves UPSTOX_ACCESS_TOKEN into .env."""
import os
import webbrowser
from pathlib import Path
from urllib.parse import quote, urlparse, parse_qs

import requests
from dotenv import load_dotenv, set_key

load_dotenv()
cid = os.getenv("UPSTOX_API_KEY")
secret = os.getenv("UPSTOX_API_SECRET")
redirect = os.getenv("UPSTOX_REDIRECT_URI")
if not (cid and secret and redirect):
    raise SystemExit("Fill UPSTOX_API_KEY, UPSTOX_API_SECRET, UPSTOX_REDIRECT_URI in .env first.")

url = ("https://api.upstox.com/v2/login/authorization/dialog"
       f"?client_id={cid}&redirect_uri={quote(redirect, safe='')}&response_type=code")
print("Open this URL, log in, then copy the full URL you get redirected to:\n", url)
webbrowser.open(url)

pasted = input("\nPaste redirected URL (or just the code): ").strip()
code = parse_qs(urlparse(pasted).query).get("code", [pasted])[0]

r = requests.post(
    "https://api.upstox.com/v2/login/authorization/token",
    headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
    data={"code": code, "client_id": cid, "client_secret": secret,
          "redirect_uri": redirect, "grant_type": "authorization_code"},
    timeout=15,
)
r.raise_for_status()
token = r.json()["access_token"]

env_path = Path(".env")
env_path.touch(exist_ok=True)
set_key(str(env_path), "UPSTOX_ACCESS_TOKEN", token)
print("Token saved to .env (valid until Upstox's daily reset).")
