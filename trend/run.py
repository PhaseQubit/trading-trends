
import argparse
import gc
import json
import os
import time
import zlib
from pathlib import Path


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="folder with the CSV files")
    parser.add_argument("--out", required=True, help="folder for the results")
    parser.add_argument("--max-files", type=int, help="only use the first N days")
    parser.add_argument("--exchanges", help="only these exchanges, e.g. FR or FR,NL")
    parser.add_argument("--subscribe", default="all",
                        help="which symbols get results: all, sample:0.1 (10%%), "
                             "SYM1,SYM2 or a .txt file with one symbol per line")
    parser.add_argument("--lateness-ms", type=int, default=0,
                        help="extra time to wait for late trades before a window is calculated")
    parser.add_argument("--batch-rows", type=int, default=50_000, help="rows per batch")
    parser.add_argument("--threads", type=int, help="CPU threads used for reading")
    parser.add_argument("--time-field", choices=["trading", "system"], default="trading")
    return parser.parse_args()


def make_subscription(spec):
    """Returns a function that says if a symbol is subscribed."""
    if spec == "all":
        return lambda symbol: True
    if spec.startswith("sample:"):
        # a fixed pseudo-random share of symbols (the same symbols in every run)
        share = float(spec.split(":")[1])
        return lambda symbol: zlib.crc32(symbol.encode()) % 1000 < share * 1000
    if spec.endswith(".txt"):
        symbols = set(Path(spec).read_text().split())
    else:
        symbols = set(spec.split(","))
    return lambda symbol: symbol in symbols


def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    return values[round(p / 100 * (len(values) - 1))]


def main():
    args = parse_arguments()
    gc.disable()
    if args.threads:
        os.environ["POLARS_MAX_THREADS"] = str(args.threads)
    import polars as pl
    from .engine import TrendEngine
    from .monitor import Monitor
    from .reader import find_csv_files, read_events

    files = find_csv_files(args.data, args.max_files)
    exchanges = args.exchanges.split(",") if args.exchanges else None
    engine = TrendEngine(args.lateness_ms, make_subscription(args.subscribe))
    symbol_types = {}
    events = trades = 0
    reading_seconds = engine_seconds = 0.0
    progress = []

    monitor = Monitor()
    monitor.start()
    start = time.perf_counter()
    batches = read_events(files, args.batch_rows, exchanges, args.time_field)

    while True:
        asked_at = time.perf_counter()
        batch = next(batches, None)
        got_at = time.perf_counter()
        reading_seconds += got_at - asked_at
        if batch is None:
            break

        events += batch.height
        batch = batch.filter((pl.col("price") > 0) & pl.col("time_ms").is_not_null())
        trades += batch.height
        for symbol, sectype, price, time_ms in batch.iter_rows():
            if symbol not in symbol_types:
                symbol_types[symbol] = sectype
            engine.add_trade(symbol, time_ms, price, asked_at)

        engine_seconds += time.perf_counter() - got_at
        progress.append((time.perf_counter() - start, events))

    engine.finish()
    seconds = time.perf_counter() - start
    monitor.stop()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    as_datetime = pl.col("window_start").cast(pl.Datetime("ms"))
    pl.DataFrame(engine.ema_results, orient="row",
                 schema=["symbol", "window_start", "close", "ema38", "ema100"]
                 ).with_columns(as_datetime).write_parquet(out / "ema.parquet")
    pl.DataFrame(engine.advice_results, orient="row",
                 schema=["symbol", "window_start", "advice", "close", "ema38", "ema100", "first_window"]
                 ).with_columns(as_datetime).write_parquet(out / "advisories.parquet")
    pl.DataFrame(engine.window_log, orient="row", schema=["window_start", "symbols", "latency_ms"]
                 ).with_columns(as_datetime).write_parquet(out / "windows.parquet")
    pl.DataFrame({"symbol": list(symbol_types), "sectype": list(symbol_types.values())}
                 ).write_parquet(out / "symbols.parquet")
    pl.DataFrame(progress, orient="row", schema=["seconds", "events"]).write_parquet(out / "progress.parquet")
    pl.DataFrame(monitor.samples, orient="row",
                 schema=["seconds", "cpu_percent", "memory_mb", "gpu_percent", "gpu_memory_mb"]
                 ).write_parquet(out / "resources.parquet")
    latencies = [row[2] for row in engine.window_log]
    cpu = [s[1] for s in monitor.samples] or [0]
    memory = [s[2] for s in monitor.samples] or [0]
    gpu = [s[3] for s in monitor.samples if s[3] is not None]
    gpu_memory = [s[4] for s in monitor.samples if s[4] is not None]
    advice = engine.advice_results
    metrics = {
        "data": args.data,
        "files": [f.name for f in files],
        "settings": vars(args),
        "threads": pl.thread_pool_size(),
        "events": events,
        "trades": trades,
        "late_trades": engine.late_trades,
        "symbols": len(engine.ema38),
        "windows": len(engine.window_log),
        "ema_rows": len(engine.ema_results),
        "buy": sum(1 for a in advice if a[2] == "buy"),
        "sell": sum(1 for a in advice if a[2] == "sell"),
        "advice_not_first_window": sum(1 for a in advice if not a[6]),
        "seconds": seconds,
        "reading_seconds": reading_seconds,
        "engine_seconds": engine_seconds,
        "events_per_second": events / seconds,
        "trades_per_second": trades / seconds,
        "latency_ms_median": percentile(latencies, 50),
        "latency_ms_p99": percentile(latencies, 99),
        "latency_ms_max": max(latencies, default=None),
        "cpu_percent_mean": sum(cpu) / len(cpu),
        "memory_mb_max": max(memory),
        "gpu_percent_mean": sum(gpu) / len(gpu) if gpu else None,
        "gpu_memory_mb_max": max(gpu_memory) if gpu_memory else None,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    for key in ("events", "trades", "late_trades", "symbols", "buy", "sell", "seconds",
                "events_per_second", "latency_ms_median", "latency_ms_p99", "cpu_percent_mean",
                "memory_mb_max", "gpu_percent_mean"):
        print(f"{key:20s} {metrics[key]}")


if __name__ == "__main__":
    main()
