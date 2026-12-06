"""قیمت‌ها را با ابزار tgju می‌گیرد و ردیف امروز را در data/data.csv ثبت می‌کند."""
import json, os, subprocess, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

BIN = os.environ.get("TGJU_BIN", "tgju")
CSV = os.environ.get("DATA_FILE", "data/data.csv")
WANT = {"gold18": ("gold", "geram18"), "coin": ("coin", "sekee"), "usd": ("currency", "price_dollar_rl")}


def board(m):
    r = subprocess.run([BIN, "get", m, "--format", "json"], capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit(f"tgju {m} failed: {r.stderr[:300]}")
    return json.loads(r.stdout)


def items(o):
    if isinstance(o, dict):
        if "key" in o and "price" in o:
            yield o
        for v in o.values():
            yield from items(v)
    elif isinstance(o, list):
        for v in o:
            yield from items(v)


boards, row = {}, {}
for col, (market, key) in WANT.items():
    boards.setdefault(market, list(items(board(market))))
    found = [i for i in boards[market] if i["key"] == key]
    if not found:
        sys.exit(f"کلید {key} در {market} پیدا نشد. کلیدهای موجود: {[i['key'] for i in boards[market]][:40]}")
    row[col] = found[0]["price"]["value"] / 10  # ریال -> تومان

today = pd.Timestamp(datetime.now(ZoneInfo("Asia/Tehran")).date())
cols = ["date", "gold18", "coin", "usd", "ounce"]
df = pd.read_csv(CSV, parse_dates=["date"]) if os.path.exists(CSV) else pd.DataFrame(columns=cols)
df = df[df["date"] != today]
new = pd.DataFrame([{**row, "date": today, "ounce": None}])[cols]
os.makedirs(os.path.dirname(CSV), exist_ok=True)
pd.concat([df, new]).sort_values("date").to_csv(CSV, index=False)
print("saved", today.date(), row)
