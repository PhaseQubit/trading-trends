
from pathlib import Path

import polars as pl


def find_csv_files(data_dir, max_files=None):
    def date_of(path):
        day, month, year = path.stem.split("-")[-3:]
        return year + month + day

    files = sorted(Path(data_dir).glob("*.csv"), key=date_of)
    if max_files:
        files = files[:max_files]
    return files


def to_milliseconds(date_column, time_column):
    text = pl.col(date_column) + " " + pl.col(time_column)
    return text.str.to_datetime("%d-%m-%Y %H:%M:%S%.f", strict=False).dt.epoch("ms")


def read_events(files, batch_size=50_000, exchanges=None, time_column="trading"):
    query = pl.scan_csv([str(f) for f in files], comment_prefix="#", infer_schema=False)

    if exchanges:
        query = query.filter(pl.col("ID").str.split(".").list.last().is_in(exchanges))

    system_time = to_milliseconds("Date", "Time")
    trading_time = to_milliseconds("Trading date", "Trading time")
    event_time = trading_time.fill_null(system_time) if time_column == "trading" else system_time

    query = query.select(
        symbol=pl.col("ID"),
        sectype=pl.col("SecType"),
        price=pl.col("Last").cast(pl.Float64, strict=False),
        time_ms=event_time,
    )
    return query.collect_batches(chunk_size=batch_size, maintain_order=True)
