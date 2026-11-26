"""Runs the performance experiments. Every experiment is one run of trend.run with
different settings.
"""
import argparse
import csv
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import polars as pl
import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from trend.monitor import gpu_name  # noqa: E402
from trend.reader import find_csv_files  # noqa: E402


def save_hardware_info(path):
    info = {"cpu": platform.processor() or platform.machine(),
            "cores": os.cpu_count(),
            "ram_gb": round(psutil.virtual_memory().total / 2**30),
            "gpu": gpu_name(),
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "polars": pl.__version__}
    if Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                info["cpu"] = line.split(":", 1)[1].strip()
                break
    path.write_text(json.dumps(info, indent=2))


def experiments(number_of_days):
    cores = os.cpu_count()
    runs = [("main", "default", [])]
    for threads in (1, 2, 4, 8, 16):
        if threads < cores:
            runs.append(("threads", threads, ["--threads", str(threads)]))
    runs.append(("threads", cores, []))
    for rows in (10_000, 200_000, 1_000_000):
        runs.append(("batch", rows, ["--batch-rows", str(rows)]))
    runs.append(("batch", 50_000, []))
    for exchange in ("ETR", "NL", "FR"):
        runs.append(("exchange", exchange, ["--exchanges", exchange]))
    runs.append(("exchange", "all", []))
    for days in range(1, number_of_days):
        runs.append(("days", days, ["--max-files", str(days)]))
    runs.append(("days", number_of_days, []))
    for share in ("0.01", "0.1", "0.5"):
        runs.append(("subscribed", share, ["--subscribe", "sample:" + share]))
    runs.append(("subscribed", "1.0", []))
    for lateness in (1000, 10_000, 60_000):
        runs.append(("lateness", lateness, ["--lateness-ms", str(lateness)]))
    runs.append(("lateness", 0, []))
    runs.append(("timefield", "trading", []))
    runs.append(("timefield", "system", ["--time-field", "system"]))
    return runs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", default="results/bench")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    save_hardware_info(out / "hardware.json")
    rows = []

    for experiment, value, settings in experiments(len(find_csv_files(args.data))):
        name = "_".join(s.strip("-").replace(",", "+").replace(":", "") for s in settings) or "main"
        run_dir = out / "runs" / name
        metrics_file = run_dir / "metrics.json"
        if metrics_file.exists() and json.loads(metrics_file.read_text())["data"] != args.data:
            metrics_file.unlink()
        if not metrics_file.exists():
            print("running", name, flush=True)
            command = [sys.executable, "-m", "trend.run", "--data", args.data, "--out", str(run_dir)]
            subprocess.run(command + settings, check=True, stdout=subprocess.DEVNULL, cwd=ROOT)

        m = json.loads(metrics_file.read_text())
        rows.append({"experiment": experiment, "value": value, "events": m["events"],
                     "trades": m["trades"], "late_trades": m["late_trades"], "symbols": m["symbols"],
                     "seconds": round(m["seconds"], 2), "events_per_second": round(m["events_per_second"]),
                     "latency_ms_median": round(m["latency_ms_median"], 1),
                     "latency_ms_p99": round(m["latency_ms_p99"], 1), "ema_rows": m["ema_rows"],
                     "cpu_percent_mean": round(m["cpu_percent_mean"]),
                     "memory_mb_max": round(m["memory_mb_max"]), "threads": m["threads"]})
        r = rows[-1]
        print(f"  {experiment:11s} {str(value):>9s} {r['seconds']:8.1f} s {r['events_per_second']:>11,} events/s"
              f"  latency median {r['latency_ms_median']} ms, p99 {r['latency_ms_p99']} ms", flush=True)

    with open(out / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("wrote", out / "summary.csv")


if __name__ == "__main__":
    main()
