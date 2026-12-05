"""Baixa candles diários e salva em data/<mercado>/<ATIVO>.csv (date,high,low,close).

Uso:  python scripts/fetch.py crypto
      python scripts/fetch.py stocks
Somente biblioteca padrão do Python.
"""
import csv
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (hilo-alertas)"}

CRYPTO = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "DOT",
          "LTC", "TRX", "BCH", "XLM", "HBAR", "NEAR", "ATOM", "UNI", "AAVE", "SUI",
          "APT", "ARB", "OP", "INJ", "TON", "PEPE", "SHIB", "FET", "RENDER", "ETC"]
STOCKS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM", "V",
          "MA", "UNH", "XOM", "LLY", "COST", "NFLX", "AMD", "PLTR", "KO", "PEP", "WMT",
          "DIS", "BA", "INTC", "ORCL", "CRM", "ADBE", "QCOM", "MU", "COIN", "MSTR",
          "UBER", "SHOP", "HOOD", "SPY", "QQQ", "IWM", "GLD"]
B3 = ["PETR4", "PETR3", "VALE3", "ITUB4", "BBDC4", "BBAS3", "B3SA3", "ABEV3", "WEGE3", "RENT3",
      "SUZB3", "PRIO3", "ELET3", "RADL3", "EQTL3", "GGBR4", "CSAN3", "LREN3", "MGLU3", "BPAC11",
      "ITSA4", "VIVT3", "RAIL3", "EMBR3", "HAPV3", "CMIG4", "SBSP3", "TOTS3", "KLBN11", "UGPA3",
      "CPLE6", "VBBR3", "ENEV3", "CYRE3", "AZZA3", "BOVA11", "SMAL11", "IVVB11"]


def get_json(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def save(market, sym, rows):
    path = os.path.join(ROOT, "data", market, f"{sym}.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "high", "low", "close"])
        w.writerows(rows)


def fetch_crypto(sym):
    now_ms = int(time.time() * 1000)
    start, rows = 1502928000000, []
    while True:
        url = ("https://data-api.binance.vision/api/v3/klines?symbol="
               f"{sym}USDT&interval=1d&limit=1000&startTime={start}")
        k = get_json(url)
        if not isinstance(k, list) or not k:
            break
        for c in k:
            if int(c[6]) > now_ms:  # candle ainda aberto
                continue
            d = datetime.fromtimestamp(c[0] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            rows.append([d, c[2], c[3], c[4]])
        start = int(k[-1][0]) + 86400000
        if len(k) < 1000:
            break
    return rows


def fetch_stock(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=10y&interval=1d"
    j = get_json(url)
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    tz = r["meta"].get("gmtoffset", 0)
    rows = []
    for i, ts in enumerate(r["timestamp"]):
        h, l, c = q["high"][i], q["low"][i], q["close"][i]
        if h is None or l is None or c is None:
            continue
        d = datetime.fromtimestamp(ts + tz, tz=timezone.utc).strftime("%Y-%m-%d")
        rows.append([d, round(h, 4), round(l, 4), round(c, 4)])
    return rows


def save_fx():
    """Dólar (USD/BRL) diário em data/fx/USDBRL.csv."""
    try:
        rows = fetch_stock("BRL=X")
        if len(rows) > 100:
            os.makedirs(os.path.join(ROOT, "data", "fx"), exist_ok=True)
            save("fx", "USDBRL", rows)
    except Exception as e:  # noqa: BLE001
        print("fx falhou:", e)


def save_cdi():
    """CDI diário (% ao dia) do Banco Central (SGS série 12) em data/fx/CDI.csv."""
    try:
        j = get_json("https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados/ultimos/500?formato=json")
        rows = []
        for r in j:
            dd, mm, yy = r["data"].split("/")
            rows.append([f"{yy}-{mm}-{dd}", r["valor"]])
        if len(rows) > 100:
            os.makedirs(os.path.join(ROOT, "data", "fx"), exist_ok=True)
            with open(os.path.join(ROOT, "data", "fx", "CDI.csv"), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["date", "value"])
                w.writerows(rows)
    except Exception as e:  # noqa: BLE001
        print("cdi falhou:", e)


def main():
    market = sys.argv[1]
    save_fx()
    save_cdi()
    os.makedirs(os.path.join(ROOT, "data", market), exist_ok=True)
    syms = {"crypto": CRYPTO, "stocks": STOCKS, "b3": B3}[market]
    ok, fail = 0, []
    for s in syms:
        try:
            if market == "crypto":
                rows = fetch_crypto(s)
            elif market == "b3":
                rows = fetch_stock(s + ".SA")
            else:
                rows = fetch_stock(s)
            if len(rows) < 100:
                raise ValueError(f"poucos candles ({len(rows)})")
            save(market, s, rows)
            ok += 1
        except Exception as e:  # noqa: BLE001
            fail.append(f"{s}: {e}")
        time.sleep(0.3)
    status = {"market": market, "updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "ok": ok, "failed": fail}
    with open(os.path.join(ROOT, "data", market, "_status.json"), "w") as f:
        json.dump(status, f, indent=1)
    print(json.dumps(status, indent=1))
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
