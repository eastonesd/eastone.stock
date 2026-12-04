"""東石診股：壓力測試用的歷史總經資料（只用公開資料）。

輸出：
  data/macro/<series>.csv     date,value（每日）
  data/macro/scenarios.json   幾次大跌期間，各資產「高點到低點」的變化

資料來源：FinMind 公開 API（不需金鑰），只取公開市場數據。
"""
import csv
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date

API = "https://api.finmindtrade.com/api/v4/data"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "macro")

SERIES = {
    # 名稱: (dataset, data_id, 數值欄位, 說明)
    "taiex": ("TaiwanStockPrice", "TAIEX", "close", "台股加權指數"),
    "usdtwd": ("TaiwanExchangeRate", "USD", "spot_buy", "美元兌新台幣（即期買入）"),
    "us10y": ("GovernmentBondsYield", "United States 10-Year", "value", "美國 10 年期公債殖利率（%）"),
    "spx": ("USStockPrice", "^GSPC", "Close", "美股 S&P 500"),
}

# 情境期間：(代號, 名稱, 起, 迄, 說明)
SCENARIOS = [
    ("2008", "2008 金融海嘯", "2007-10-01", "2009-03-31", "雷曼倒閉、全球信用凍結"),
    ("2015", "2015 中國股災", "2015-04-01", "2016-02-29", "人民幣貶值、新興市場資金外流"),
    ("2020", "2020 新冠疫情", "2020-01-01", "2020-04-30", "全球封城，一個月內急跌"),
    ("2022", "2022 升息循環", "2022-01-01", "2022-12-31", "美國一年升息 4.25 個百分點，股債雙殺"),
]


def fetch(dataset, data_id, start="2006-01-01"):
    q = urllib.parse.urlencode({"dataset": dataset, "data_id": data_id, "start_date": start})
    for i in range(4):
        try:
            with urllib.request.urlopen(f"{API}?{q}", timeout=60) as r:
                j = json.load(r)
            if j.get("status") == 200:
                return j.get("data") or []
            print(dataset, data_id, "狀態", j.get("status"), j.get("msg"))
        except Exception as e:  # 網路不穩就重試
            print(dataset, data_id, "錯誤", e)
        time.sleep(5 * (i + 1))
    return []


def load(name):
    p = os.path.join(OUT, f"{name}.csv")
    if not os.path.exists(p):
        return {}
    with open(p, newline="", encoding="utf-8") as f:
        return {r["date"]: float(r["value"]) for r in csv.DictReader(f)}


def save(name, rows):
    with open(os.path.join(OUT, f"{name}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "value"])
        for d in sorted(rows):
            w.writerow([d, rows[d]])


def window(rows, a, b):
    return sorted((d, v) for d, v in rows.items() if a <= d <= b)


def peak_trough(rows, a, b):
    """期間內：先高點，再找高點之後的最低點（最大回撤）。"""
    w = window(rows, a, b)
    if len(w) < 5:
        return None
    best = None
    hi_d, hi_v = w[0]
    for d, v in w:
        if v > hi_v:
            hi_d, hi_v = d, v
        dd = v / hi_v - 1
        if best is None or dd < best[0]:
            best = (dd, hi_d, hi_v, d, v)
    dd, hd, hv, ld, lv = best
    return {"from": hd, "to": ld, "high": round(hv, 4), "low": round(lv, 4), "pct": round(dd * 100, 1)}


def change(rows, a, b):
    """期間內從第一天到最極端那天的變化（匯率、利率用）。"""
    w = window(rows, a, b)
    if len(w) < 5:
        return None
    d0, v0 = w[0]
    hi = max(w, key=lambda x: x[1])
    lo = min(w, key=lambda x: x[1])
    return {
        "start": d0, "start_value": round(v0, 4),
        "max": hi[1], "max_date": hi[0], "min": lo[1], "min_date": lo[0],
        "end": w[-1][0], "end_value": round(w[-1][1], 4),
    }


def main():
    os.makedirs(OUT, exist_ok=True)
    data = {}
    for name, (ds, did, col, _) in SERIES.items():
        rows = load(name)
        got = fetch(ds, did)
        for r in got:
            try:
                v = float(r[col])
            except (KeyError, TypeError, ValueError):
                continue
            if v > 0:
                rows[str(r["date"])[:10]] = v
        print(name, "筆數", len(rows), "本次取得", len(got))
        if rows:
            save(name, rows)
        data[name] = rows
        time.sleep(2)

    out = []
    for code, title, a, b, note in SCENARIOS:
        s = {"code": code, "title": title, "from": a, "to": b, "note": note}
        s["taiex"] = peak_trough(data["taiex"], a, b)
        s["spx"] = peak_trough(data["spx"], a, b)
        fx = change(data["usdtwd"], a, b)
        if fx:  # 正值 = 台幣貶值（美元資產換回台幣變多）
            fx["twd_weaken_pct"] = round((fx["max"] / fx["start_value"] - 1) * 100, 1)
        s["usdtwd"] = fx
        r10 = change(data["us10y"], a, b)
        if r10:  # 期間內利率最大升幅與降幅（百分點）
            r10["rise_pt"] = round(r10["max"] - r10["start_value"], 2)
            r10["fall_pt"] = round(r10["min"] - r10["start_value"], 2)
        s["us10y"] = r10
        w = [v for _, v in window(data["taiex"], a, b)]
        if len(w) > 5:  # 迷你走勢圖：期間內台股 48 點，0＝最低、1＝最高
            idx = [round(i * (len(w) - 1) / 47) for i in range(48)]
            lo, hi = min(w), max(w)
            s["spark"] = [round((w[i] - lo) / (hi - lo), 3) for i in idx]
        out.append(s)

    meta = {
        "updated": date.today().isoformat(),
        "source": "FinMind 公開資料（台股加權指數、美元兌新台幣、美國10年期公債殖利率、S&P 500）",
        "series": {k: v[3] for k, v in SERIES.items()},
        "scenarios": out,
    }
    with open(os.path.join(OUT, "scenarios.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
