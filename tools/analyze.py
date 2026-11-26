"""Looks at the data set before we process it: what kinds of events there are, how
busy the symbols and exchanges are, how many events arrive per second, and how
often trades arrive late or out of order.
"""
import argparse
import json
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trend.reader import find_csv_files, to_milliseconds  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", default="results/dataset")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    files = find_csv_files(args.data)

    counts, per_second, per_minute, delays = [], [], [], []
    out_of_order = trades_total = 0
    for file in files:
        print("reading", file.name)
        events = pl.scan_csv(str(file), comment_prefix="#", infer_schema=False).select(
            symbol=pl.col("ID"),
            sectype=pl.col("SecType"),
            exchange=pl.col("ID").str.split(".").list.last(),
            kind=pl.when(pl.col("Last").is_not_null()).then(pl.lit("trade"))
                   .when(pl.col("Bid").is_not_null() | pl.col("Ask").is_not_null()).then(pl.lit("quote"))
                   .otherwise(pl.lit("other")),
            arrival_ms=to_milliseconds("Date", "Time"),
            trade_ms=to_milliseconds("Trading date", "Trading time"),
        )
        counts.append(events.group_by("symbol", "sectype", "exchange", "kind").len()
                      .collect(engine="streaming"))
        per_second.append(events.group_by(second=pl.col("arrival_ms") // 1000).len()
                          .collect(engine="streaming"))
        per_minute.append(events.group_by(minute=pl.col("arrival_ms") // 60_000).len()
                          .collect(engine="streaming"))
        trades = (events.filter((pl.col("kind") == "trade") & pl.col("trade_ms").is_not_null())
                  .select("arrival_ms", "trade_ms").collect(engine="streaming"))
        delays.append(trades["arrival_ms"] - trades["trade_ms"])
        newest_before = trades["trade_ms"].cum_max().shift(1)
        out_of_order += int((trades["trade_ms"] < newest_before).sum())
        trades_total += trades.height

    counts = pl.concat(counts).group_by("symbol", "sectype", "exchange", "kind").agg(pl.col("len").sum())
    counts.write_parquet(out / "symbol_counts.parquet")
    pl.concat(per_minute).group_by("minute").agg(pl.col("len").sum()).sort("minute") \
        .write_parquet(out / "events_per_minute.parquet")
    per_second = pl.concat(per_second).group_by("second").agg(pl.col("len").sum())["len"]
    delays = pl.concat(delays)

    def total_by(column):
        return dict(counts.group_by(column).agg(pl.col("len").sum()).iter_rows())

    trades_per_symbol = (counts.filter(pl.col("kind") == "trade").group_by("symbol")
                         .agg(pl.col("len").sum())["len"].sort(descending=True))

    def share_of_top(fraction):
        top = max(1, int(len(trades_per_symbol) * fraction))
        return trades_per_symbol.head(top).sum() / trades_per_symbol.sum()

    stats = {
        "days": len(files),
        "events": int(counts["len"].sum()),
        "by_kind": total_by("kind"),
        "by_exchange": total_by("exchange"),
        "by_sectype": total_by("sectype"),
        "symbols": counts["symbol"].n_unique(),
        "symbols_with_trades": len(trades_per_symbol),
        "top_1_percent_share_of_trades": share_of_top(0.01),
        "top_10_percent_share_of_trades": share_of_top(0.10),
        "median_trades_per_symbol": float(trades_per_symbol.median()),
        "max_trades_per_symbol": int(trades_per_symbol.max()),
        "peak_events_per_second": int(per_second.max()),
        "p99_events_per_second": float(per_second.quantile(0.99)),
        "delay_ms_median": float(delays.median()),
        "delay_ms_p99": float(delays.quantile(0.99)),
        "delay_ms_p999": float(delays.quantile(0.999)),
        "out_of_order_share": out_of_order / max(trades_total, 1),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
