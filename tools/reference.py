import argparse
import csv
import gc
import re
from datetime import date
from pathlib import Path

W = 5 * 60 * 1000
A38, A100 = 2 / (1 + 38), 2 / (1 + 100)


def to_ms(d, t):
    dd, mm, yy = d.split("-")
    h, mi, s = t.split(":")
    sec, _, frac = s.partition(".")
    days = date(int(yy), int(mm), int(dd)).toordinal() - date(1970, 1, 1).toordinal()
    return (days * 86_400_000 + int(h) * 3_600_000 + int(mi) * 60_000 + int(sec) * 1000
            + int((frac + "000")[:3]))


def files_in(data_dir, max_files):
    def key(p):
        m = re.search(r"(\d\d)-(\d\d)-(\d\d)\.csv$", p.name)
        return (m.group(3), m.group(2), m.group(1)) if m else (p.name,)
    files = sorted(Path(data_dir).glob("*.csv"), key=key)
    return files[:max_files] if max_files else files


def events(files, exchanges):
    for f in files:
        with open(f, newline="") as fh:
            header = None
            for row in csv.reader(fh):
                if not row or row[0].startswith("#"):
                    continue
                if header is None:
                    header = {name: i for i, name in enumerate(row)}
                    i_id, i_last = header["ID"], header["Last"]
                    i_tt, i_td = header["Trading time"], header["Trading date"]
                    i_d, i_t = header["Date"], header["Time"]
                    continue
                last = row[i_last]
                if not last:
                    continue  # not a price event
                sym = row[i_id]
                if exchanges and sym.rsplit(".", 1)[-1] not in exchanges:
                    continue
                try:
                    price = float(last)
                except ValueError:
                    continue
                if not price > 0:
                    continue
                if row[i_td] and row[i_tt]:
                    ts = to_ms(row[i_td], row[i_tt])
                else:
                    ts = to_ms(row[i_d], row[i_t])
                yield sym, ts, price


def run(files, lateness=0, exchanges=None):
    ema38, ema100 = {}, {}
    open_w = {}
    max_ts = None
    closed = None
    ema_rows, adv_rows = [], []
    late = 0

    def evaluate(w):
        for sym, (_, close) in sorted(open_w.pop(w).items()):
            p38, p100 = ema38.get(sym, 0.0), ema100.get(sym, 0.0)
            e38 = close * A38 + p38 * (1 - A38)
            e100 = close * A100 + p100 * (1 - A100)
            ema38[sym], ema100[sym] = e38, e100
            ema_rows.append((sym, w * W, close, e38, e100))
            if e38 > e100 and p38 <= p100:
                adv_rows.append((sym, w * W, "buy"))
            elif e38 < e100 and p38 >= p100:
                adv_rows.append((sym, w * W, "sell"))

    for sym, ts, price in events(files, exchanges):
        w = ts // W
        if max_ts is not None and w <= (max_ts - lateness) // W - 1:
            late += 1
            continue
        max_ts = ts if max_ts is None else max(max_ts, ts)
        cur = open_w.setdefault(w, {}).get(sym)
        if cur is None or ts >= cur[0]:
            open_w[w][sym] = (ts, price)
        closable = (max_ts - lateness) // W - 1
        if closed is None or closable > closed:
            for ow in sorted(k for k in open_w if k <= closable):
                evaluate(ow)
            closed = closable
    for ow in sorted(open_w):
        evaluate(ow)
    return ema_rows, adv_rows, late


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-files", type=int)
    ap.add_argument("--exchanges")
    ap.add_argument("--lateness-ms", type=int, default=0)
    a = ap.parse_args()
    gc.disable()
    ema_rows, adv_rows, late = run(files_in(a.data, a.max_files), a.lateness_ms,
                                   a.exchanges.split(",") if a.exchanges else None)
    import polars as pl
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dt = pl.col("window_start").cast(pl.Datetime("ms"))
    pl.DataFrame(ema_rows, schema=["symbol", "window_start", "close", "ema38", "ema100"],
                 orient="row").with_columns(dt).write_parquet(out / "ema.parquet")
    pl.DataFrame(adv_rows, schema=["symbol", "window_start", "advice"],
                 orient="row").with_columns(dt).write_parquet(out / "advisories.parquet")
    print(f"reference: {len(ema_rows):,} EMA rows, {len(adv_rows):,} advisories, {late:,} late")


if __name__ == "__main__":
    main()
