"""Builds the dashboard: one HTML file you can open in any browser.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import polars as pl


def build(run_dir, how_many):
    run_dir = Path(run_dir)
    metrics = json.loads((run_dir / "metrics.json").read_text())
    ema = pl.read_parquet(run_dir / "ema.parquet").with_columns(t=pl.col("window_start").dt.epoch("ms"))
    advice = pl.read_parquet(run_dir / "advisories.parquet").with_columns(t=pl.col("window_start").dt.epoch("ms"))
    sectype = dict(pl.read_parquet(run_dir / "symbols.parquet").iter_rows())
    busiest = ema.group_by("symbol").len().sort(["len", "symbol"], descending=[True, False])
    chosen = set(busiest["symbol"].head(how_many).to_list())

    rows = defaultdict(list)
    for symbol, _, close, ema38, ema100, t in ema.sort("t").iter_rows():
        if symbol in chosen:
            rows[symbol].append((t, close, ema38, ema100))
    advice_of = defaultdict(list)
    for symbol, _, kind, _, _, _, first, t in advice.sort("t").iter_rows():
        if symbol in chosen:
            advice_of[symbol].append((t, kind, first))
    times = sorted({r[0] for symbol_rows in rows.values() for r in symbol_rows})
    position = {t: i for i, t in enumerate(times)}

    symbols = []
    for symbol, symbol_rows in rows.items():
        real_advice = [a for a in advice_of[symbol] if not a[2]]
        last_ema38, last_ema100 = symbol_rows[-1][2], symbol_rows[-1][3]
        symbols.append({
            "id": symbol,
            "ex": symbol.split(".")[-1],
            "type": sectype.get(symbol, "E"),
            "n": len(symbol_rows),
            "x": [position[r[0]] for r in symbol_rows],
            "c": [round(r[1], 6) for r in symbol_rows],
            "s": [round(r[2], 6) for r in symbol_rows],
            "l": [round(r[3], 6) for r in symbol_rows],
            "adv": [[position[t], kind, int(first)] for t, kind, first in advice_of[symbol]],
            "ncross": len(real_advice),
            "last": real_advice[-1][1] if real_advice else None,
            "lastT": real_advice[-1][0] if real_advice else None,
            "gap": (last_ema38 - last_ema100) / last_ema100 * 100 if last_ema100 else 0.0,
        })
    buys, sells = defaultdict(int), defaultdict(int)
    for _, _, kind, _, _, _, first, t in advice.iter_rows():
        if not first:
            (buys if kind == "buy" else sells)[t] += 1
    breadth_times = sorted(set(buys) | set(sells))

    data = {
        "times": times,
        "symbols": symbols,
        "breadth": {"t": breadth_times, "buy": [buys[t] for t in breadth_times],
                    "sell": [sells[t] for t in breadth_times]},
        "kpi": {"events": metrics["events"], "trades": metrics["trades"], "symbols": metrics["symbols"],
                "buy": sum(buys.values()), "sell": sum(sells.values()),
                "throughput": metrics["events_per_second"], "p99": metrics["latency_ms_p99"]},
    }
    page = (Path(__file__).parent / "dashboard_template.html").read_text(encoding="utf-8")
    return page.replace("/*__DATA__*/null", json.dumps(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="results/bench/runs/main")
    parser.add_argument("--out", default="results/dashboard.html")
    parser.add_argument("--symbols", type=int, default=150, help="how many symbols to chart")
    args = parser.parse_args()
    Path(args.out).write_text(build(args.run, args.symbols), encoding="utf-8")
    print("wrote", args.out)
