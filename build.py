"""از data/data.csv سیگنال می‌سازد و در docs/signal.json می‌نویسد."""
import json, os
from datetime import datetime, timezone
import pandas as pd
import engine

CSV = os.environ.get("DATA_FILE", "data/data.csv")
OUT = os.environ.get("OUT_FILE", "docs/signal.json")
df = pd.read_csv(CSV, parse_dates=["date"]) if os.path.exists(CSV) else pd.DataFrame()
if len(df) < 60:
    res = {"error": f"داده کافی نیست: {len(df)} روز از حداقل ۶۰ روز", "days": len(df)}
else:
    df = df.sort_values("date").set_index("date")
    bt = engine.backtest(df)
    last = df.iloc[-1]
    res = {**engine.latest_signal(df, bt), "backtest": bt, "days": len(df),
           "prices": {k: float(last[k]) for k in ("gold18", "coin", "usd")}}
ACTION = {"صعودی": "زمان خرید", "خنثی": "صبر کن", "نزولی": "زمان فروش"}
if "signal" in res:
    res["action"] = ACTION[res["signal"]]
    b = res["backtest"]
    base = b["base_up_rate"]
    # نزولی وقتی درست است که قیمت پایین برود: نرخ پایه‌ی آن 100-base است
    hits = [(b.get("صعودی", {}).get("hit_rate_pct"), base, b.get("صعودی", {}).get("signals", 0)),
            (b.get("نزولی", {}).get("hit_rate_pct"), 100 - base, b.get("نزولی", {}).get("signals", 0))]
    ok = all(h is not None and n >= 10 and h >= bs + 5 for h, bs, n in hits)
    if b["n_days"] < 120 or not ok:
        res["reliability"] = "کم"
        res["reliability_note"] = f"بک‌تست فقط روی {b['n_days']} روز است و سیگنال‌ها هنوز بهتر از شانس ثابت نشده‌اند."
    else:
        res["reliability"] = "متوسط"
        res["reliability_note"] = "سیگنال‌ها در بک‌تست از شانس بهتر بوده‌اند، ولی تضمینی نیستند."
res["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1, default=str)
print("wrote", OUT, res.get("signal") or res.get("error"))
