"""موتور سیگنال طلا: شاخص‌ها + دلیل‌ها + بک‌تست.
ورودی: CSV با ستون‌های date, gold18, coin, usd  (ounce اختیاری)
قیمت‌ها به تومان؛ gold18 = هر گرم طلای ۱۸ عیار، coin = سکه امامی، usd = دلار آزاد.
"""
import sys, json
import numpy as np
import pandas as pd

HORIZON = 5  # سیگنال برای چند روز آینده ارزیابی شود
WEIGHTS = {"rsi": 0.20, "macd": 0.20, "trend": 0.20, "usd": 0.25, "bubble": 0.15}
COIN_GRAMS_18K = 8.133 * 0.9 / 0.75  # معادل ۱۸ عیار سکه امامی


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def features(df):
    g = df["gold18"]
    f = pd.DataFrame(index=df.index)
    f["rsi"] = rsi(g)
    macd = g.ewm(span=12, adjust=False).mean() - g.ewm(span=26, adjust=False).mean()
    f["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    f["sma20"], f["sma50"] = g.rolling(20).mean(), g.rolling(50).mean()
    f["usd_chg7"] = df["usd"].pct_change(7) * 100
    f["bubble"] = (df["coin"] / (g * COIN_GRAMS_18K) - 1) * 100
    f["bubble_avg"] = f["bubble"].rolling(90, min_periods=30).mean()
    return f


def score_row(r, g):
    """هر عامل: (امتیاز -1..+1, متن دلیل). امتیاز مثبت = صعودی."""
    out = {}
    # RSI: اشباع خرید => احتمال اصلاح، اشباع فروش => احتمال برگشت
    s = np.clip((50 - r.rsi) / 25, -1, 1)
    out["rsi"] = (s, f"RSI برابر {r.rsi:.0f} است" + (" (اشباع خرید)" if r.rsi > 70 else " (اشباع فروش)" if r.rsi < 30 else ""))
    # MACD
    s = 1.0 if r.macd_hist > 0 else -1.0
    out["macd"] = (s, "هیستوگرام MACD " + ("مثبت است (مومنتوم صعودی)" if s > 0 else "منفی است (مومنتوم نزولی)"))
    # روند: SMA20 نسبت به SMA50
    gap = (r.sma20 / r.sma50 - 1) * 100
    out["trend"] = (float(np.clip(gap / 3, -1, 1)), f"میانگین ۲۰روزه {abs(gap):.1f}٪ " + ("بالاتر" if gap > 0 else "پایین‌تر") + " از میانگین ۵۰روزه")
    # دلار آزاد
    out["usd"] = (float(np.clip(r.usd_chg7 / 4, -1, 1)), f"دلار آزاد در ۷ روز گذشته {r.usd_chg7:+.1f}٪ تغییر کرده")
    # حباب سکه نسبت به میانگین ۹۰روزه: حباب بالاتر از معمول = فشار نزولی
    dev = r.bubble - r.bubble_avg
    out["bubble"] = (float(np.clip(-dev / 3, -1, 1)), f"حباب سکه {r.bubble:.1f}٪ است ({dev:+.1f} نسبت به میانگین ۹۰روزه)")
    return out


def decide(parts):
    total = sum(WEIGHTS[k] * v[0] for k, v in parts.items())
    label = "صعودی" if total > 0.15 else "نزولی" if total < -0.15 else "خنثی"
    return total, label


def backtest(df):
    f = features(df)
    fwd = df["gold18"].shift(-HORIZON) / df["gold18"] - 1
    rows = []
    for i in range(len(df) - HORIZON):
        r = f.iloc[i]
        if r.isna().any():
            continue
        total, label = decide(score_row(r, df["gold18"]))
        rows.append((df.index[i], label, total, fwd.iloc[i]))
    bt = pd.DataFrame(rows, columns=["date", "label", "score", "fwd"]).set_index("date")
    res = {"n_days": len(bt), "base_up_rate": round(float((bt.fwd > 0).mean()) * 100, 1)}
    for lab, up in (("صعودی", True), ("نزولی", False)):
        s = bt[bt.label == lab]
        if len(s):
            hit = (s.fwd > 0) if up else (s.fwd < 0)
            res[lab] = {"signals": len(s), "hit_rate_pct": round(float(hit.mean()) * 100, 1),
                        "avg_fwd_return_pct": round(float(s.fwd.mean()) * 100, 2)}
    return res


def latest_signal(df, bt):
    f = features(df)
    r = f.iloc[-1]
    parts = score_row(r, df["gold18"])
    total, label = decide(parts)
    return {
        "date": str(df.index[-1].date()), "signal": label, "score": round(total, 2),
        "reasons": [{"factor": k, "impact": round(WEIGHTS[k] * v[0], 3), "text": v[1]} for k, v in parts.items()],
        "history": bt.get(label, "سابقه‌ای برای این سیگنال نیست"),
        "disclaimer": "این خروجی توصیه‌ی مالی نیست و تضمینی برای درست‌بودن ندارد.",
    }


if __name__ == "__main__":
    df = pd.read_csv(sys.argv[1], parse_dates=["date"]).sort_values("date").set_index("date")
    bt = backtest(df)
    print(json.dumps({"backtest": bt, "latest": latest_signal(df, bt)}, ensure_ascii=False, indent=2, default=str))
