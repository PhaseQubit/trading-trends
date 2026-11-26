"""Compare engine output with the reference implementation.
"""
import json
import sys
from pathlib import Path

import polars as pl


def compare(engine_dir, ref_dir):
    e = pl.read_parquet(Path(engine_dir) / "ema.parquet")
    r = pl.read_parquet(Path(ref_dir) / "ema.parquet")
    j = e.join(r, on=["symbol", "window_start"], how="full", suffix="_ref", coalesce=True)
    missing = j.filter(pl.col("ema38").is_null() | pl.col("ema38_ref").is_null()).height
    both = j.drop_nulls(["ema38", "ema38_ref"])

    def rel(a, b):
        return ((pl.col(a) - pl.col(b)).abs() / pl.col(b).abs().clip(lower_bound=1e-12)).max()

    errs = both.select(close=rel("close", "close_ref"), ema38=rel("ema38", "ema38_ref"),
                       ema100=rel("ema100", "ema100_ref")).row(0, named=True)
    key = ["symbol", "window_start", "advice"]
    ea = pl.read_parquet(Path(engine_dir) / "advisories.parquet").select(key)
    ra = pl.read_parquet(Path(ref_dir) / "advisories.parquet").select(key)
    res = {
        "ema_rows_engine": e.height, "ema_rows_reference": r.height,
        "ema_rows_unmatched": missing,
        "max_rel_error": {k: (v or 0.0) for k, v in errs.items()},
        "advisories_engine": ea.height, "advisories_reference": ra.height,
        "advisories_only_engine": ea.join(ra, on=key, how="anti").height,
        "advisories_only_reference": ra.join(ea, on=key, how="anti").height,
    }
    res["identical"] = (missing == 0 and res["advisories_only_engine"] == 0
                        and res["advisories_only_reference"] == 0
                        and max(res["max_rel_error"].values()) < 1e-9)
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("engine_dir")
    ap.add_argument("reference_dir")
    ap.add_argument("--out", help="write the comparison as JSON")
    ap.add_argument("--scope", default="", help="description of the compared data, for the report")
    a = ap.parse_args()
    res = compare(a.engine_dir, a.reference_dir) | {"scope": a.scope}
    print(json.dumps(res, indent=2))
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=2))
    sys.exit(0 if res["identical"] else 1)
