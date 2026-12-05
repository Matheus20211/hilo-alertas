"""HiLo Activator — mesma lógica da planilha ANÁLISE_HILO_ACTIVATOR_v3_1.

linhaAlta[t] = média das máximas dos P candles anteriores (sem incluir t)
linhaBaixa[t] = média das mínimas dos P candles anteriores
estado[t] = COMPRA se fech >= linhaAlta; VENDA se fech <= linhaBaixa; senão mantém.
Sempre posicionado: cada virada fecha a operação anterior no fechamento do dia.

Uso:
  python scripts/hilo.py recalibrate          -> grava config/periods.json
  python scripts/hilo.py alert crypto|stocks  -> imprime JSON com viradas e quase-viradas
"""
import csv
import glob
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P_MIN, P_MAX, MIN_OPS = 5, 60, 20


def load(market, sym):
    with open(os.path.join(ROOT, "data", market, f"{sym}.csv")) as f:
        r = csv.DictReader(f)
        return [(x["date"], float(x["high"]), float(x["low"]), float(x["close"])) for x in r]


def states(rows, P):
    """Lista de estados ('C','V','') do mais antigo ao mais novo."""
    n = len(rows)
    hs = [0.0] * (n + 1)
    ls = [0.0] * (n + 1)
    for i, (_, h, l, _) in enumerate(rows):
        hs[i + 1] = hs[i] + h
        ls[i + 1] = ls[i] + l
    st, prev = [], ""
    for t in range(n):
        a = max(0, t - P)
        cnt = t - a
        if cnt == 0:
            st.append("")
            prev = ""
            continue
        hi = (hs[t] - hs[a]) / cnt
        lo = (ls[t] - ls[a]) / cnt
        c = rows[t][3]
        s = "C" if c >= hi else ("V" if c <= lo else prev)
        st.append(s)
        prev = s
    return st


def backtest(rows, P):
    st = states(rows, P)
    eq, wins, losses = 1.0, [], []
    entry, side = None, ""
    for t in range(len(rows)):
        s = st[t]
        if s != side:
            c = rows[t][3]
            if entry is not None and side in ("C", "V"):
                k = (c - entry) / entry if side == "C" else (entry - c) / entry
                eq *= 1 + k
                (wins if k > 0 else losses).append(k) if k != 0 else None
            entry, side = (c if s else None), s
    ops = len(wins) + len(losses)
    if not wins or not losses:
        return None
    aw, al = sum(wins) / len(wins), sum(losses) / len(losses)
    return {"P": P, "payoff": round(abs(aw / al), 3), "ops": ops,
            "acc": round(100 * len(wins) / ops, 1), "ret_pct": round((eq - 1) * 100, 1),
            "avg_win": round(aw * 100, 2), "avg_loss": round(al * 100, 2)}


def best_period(rows):
    cands = []
    for P in range(P_MIN, P_MAX + 1):
        r = backtest(rows, P)
        if r and r["ops"] >= MIN_OPS and r["ret_pct"] > 0:
            cands.append(r)
    return max(cands, key=lambda r: r["payoff"]) if cands else None


def symbols(market):
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "data", market, "*.csv")))


def recalibrate():
    os.makedirs(os.path.join(ROOT, "config"), exist_ok=True)
    path = os.path.join(ROOT, "config", "periods.json")
    old = {}
    if os.path.exists(path):
        with open(path) as f:
            old = json.load(f)
    out = {"updated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "rules": f"P {P_MIN}-{P_MAX}, >= {MIN_OPS} operacoes, resultado > 0, maior payoff",
           "previous": {m: {s: v["P"] for s, v in old.get(m, {}).items()} for m in ("crypto", "stocks")}}
    for m in ("crypto", "stocks"):
        out[m] = {}
        for s in symbols(m):
            b = best_period(load(m, s))
            if b:
                out[m][s] = b
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({m: {s: v["P"] for s, v in out[m].items()} for m in ("crypto", "stocks")}))


def alert(market):
    with open(os.path.join(ROOT, "config", "periods.json")) as f:
        cfg = json.load(f)[market]
    flips, near, last_dates = [], [], set()
    for s, info in cfg.items():
        try:
            rows = load(market, s)
        except FileNotFoundError:
            continue
        P = info["P"]
        st = states(rows, P)
        d, _, _, c = rows[-1]
        last_dates.add(d)
        cur, prv = st[-1], st[-2]
        win = rows[-P:]
        trig = (sum(x[2] for x in win) / len(win)) if cur == "C" else (sum(x[1] for x in win) / len(win))
        dist = (c / trig - 1) * 100 if cur == "C" else (trig / c - 1) * 100
        item = {"sym": s, "P": P, "payoff": info["payoff"], "date": d, "close": c,
                "state": "COMPRA" if cur == "C" else "VENDA",
                "next_flip_to": "VENDA" if cur == "C" else "COMPRA",
                "flip_level": round(trig, 8), "dist_pct": round(dist, 2)}
        if cur != prv and prv:
            flips.append(item)
        near.append(item)
    latest = max(last_dates) if last_dates else None
    stale = sorted({x["sym"] for x in near if x["date"] != latest})
    flips = [x for x in flips if x["date"] == latest]
    near = [x for x in near if x["date"] == latest]
    last_dates = {latest} if latest else set()
    near.sort(key=lambda x: x["dist_pct"])
    flips.sort(key=lambda x: (x["state"] != "COMPRA", x["sym"]))
    print(json.dumps({"market": market, "last_candle_dates": sorted(last_dates),
                      "stale_ignored": stale, "flips": flips, "nearest": near[:5], "all": near}, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "recalibrate":
        recalibrate()
    else:
        alert(sys.argv[2])
