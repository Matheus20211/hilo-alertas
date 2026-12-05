"""Gráficos simples (PNG) para os e-mails do HiLo.

  python scripts/chart.py asset crypto SOL saida.png [dias=120]
      preço de fechamento + linha HiLo (verde = compra, vermelha = venda)

  python scripts/chart.py compare saida.png serie.csv [BTC] [SPY] [CDI=cdi.csv]
      patrimônio (base 100) x BTC x SPY x CDI no mesmo período.
      serie.csv: colunas date,value (date = AAAA-MM-DD). cdi.csv: date,value (% ao dia).

Visual discreto: linhas finas, grade clara, sem título dentro da imagem.
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from datetime import datetime  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hilo  # noqa: E402

INK, MUTED, GRID = "#1a1a1a", "#7a7a7a", "#e9e9e9"
BLUE, GREEN, RED, GRAY, AMBER = "#257de0", "#0aac23", "#dc3c3d", "#9a9a9a", "#d28e05"


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c9c9c9")
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))


def d(s):
    return datetime.strptime(s, "%Y-%m-%d")


def asset(market, sym, out, days=120):
    rows = hilo.load(market, sym)
    import json
    P = json.load(open(os.path.join(hilo.ROOT, "config", "periods.json")))[market][sym]["P"]
    st = hilo.states(rows, P)
    n = len(rows)
    lines = []
    for t in range(n):
        a = max(0, t - P)
        cnt = t - a
        if cnt == 0:
            lines.append(None)
            continue
        hi = sum(r[1] for r in rows[a:t]) / cnt
        lo = sum(r[2] for r in rows[a:t]) / cnt
        lines.append(lo if st[t] == "C" else hi)
    k = max(0, n - days)
    x = [d(r[0]) for r in rows[k:]]
    c = [r[3] for r in rows[k:]]
    fig, ax = plt.subplots(figsize=(6.4, 2.6), dpi=110)
    ax.plot(x, c, color=BLUE, linewidth=1.6, label="Fechamento")
    for side, col in (("C", GREEN), ("V", RED)):
        ys = [lines[t] if st[t] == side else None for t in range(k, n)]
        ax.step(x, [y if y is not None else float("nan") for y in ys], where="post",
                color=col, linewidth=1.3, linestyle=(0, (4, 2)),
                label="HiLo compra" if side == "C" else "HiLo venda")
    ax.plot([x[-1]], [c[-1]], "o", color=BLUE, markersize=4)
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, labelcolor=MUTED, borderaxespad=0.2)
    ax.set_ylabel(f"{sym} ({'R$' if market == 'b3' else 'US$'})", color=MUTED, fontsize=8)
    fig.tight_layout()
    fig.savefig(out)


def read_series(path):
    with open(path) as f:
        return [(r["date"], float(r["value"])) for r in csv.DictReader(f)]


def compare(out, serie_csv, *bench):
    s = read_series(serie_csv)
    dates = [x[0] for x in s]
    start, end = dates[0], dates[-1]
    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=110)
    base = s[0][1]
    ax.plot([d(a) for a, _ in s], [v / base * 100 for _, v in s], color=INK, linewidth=2.0, label="Sua carteira")
    colors = {"BTC": AMBER, "SPY": BLUE}
    for b in bench:
        if b.startswith("CDI="):
            cdi = [r for r in read_series(b[4:]) if start <= r[0] <= end]
            acc, xs, ys = 100.0, [], []
            for a, v in cdi:
                acc *= 1 + v / 100
                xs.append(d(a))
                ys.append(acc)
            if xs:
                ax.plot(xs, ys, color=GRAY, linewidth=1.2, linestyle=(0, (3, 2)), label="CDI")
            continue
        m = "crypto" if b in ("BTC", "ETH", "SOL") else ("b3" if b in ("BOVA11", "SMAL11", "IVVB11") else "stocks")
        rows = [r for r in hilo.load(m, b) if start <= r[0] <= end]
        if rows:
            b0 = rows[0][3]
            ax.plot([d(r[0]) for r in rows], [r[3] / b0 * 100 for r in rows],
                    color=colors.get(b, GRAY), linewidth=1.2, label=f"Segurar {b}")
    ax.axhline(100, color="#c9c9c9", linewidth=0.8)
    style(ax)
    ax.set_ylabel("Base 100", color=MUTED, fontsize=8)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, labelcolor=MUTED, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(out)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "asset":
        asset(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 120)
    elif cmd == "compare":
        compare(sys.argv[2], sys.argv[3], *sys.argv[4:])
