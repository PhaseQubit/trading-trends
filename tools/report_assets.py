"""Makes the figures
"""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import polars as pl

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "report" / "figures"
GENERATED = ROOT / "report" / "generated"
MISSING = r"\textbf{??}"

BLUE, ORANGE, GRAY = "#2a78d6", "#eb6834", "#8a8984"
plt.rcParams.update({"font.size": 8, "legend.fontsize": 7, "legend.frameon": False,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e5e0", "savefig.bbox": "tight"})
def read_json(path):
    path = RESULTS / path
    return json.loads(path.read_text()) if path.exists() else {}


def read_experiments():
    path = RESULTS / "bench/summary.csv"
    if not path.exists():
        return {}
    groups = {}
    with open(path) as f:
        for row in csv.DictReader(f):
            groups.setdefault(row["experiment"], []).append(row)
    for rows in groups.values():
        rows.sort(key=lambda r: float(r["value"]) if r["value"].replace(".", "").isdigit() else 0)
    return groups

def whole(x):
    return MISSING if x is None else f"{round(float(x)):,}".replace(",", "{,}")


def millions(x):
    return MISSING if x is None else f"{float(x) / 1e6:.1f}\\,M"


def percent(part, total, decimals=1):
    if part is None or not total:
        return MISSING
    return f"{100 * float(part) / float(total):.{decimals}f}\\%"


def text(value):
    return MISSING if value is None else str(value).replace("_", r"\_").replace("%", r"\%")


#numbers and tables
def make_numbers(data, run, check, hardware, exp):
    events = data.get("events")
    kinds = data.get("by_kind", {})
    exchanges = data.get("by_exchange", {})
    n = {
        "DsDays": whole(data.get("days")),
        "DsEvents": millions(events),
        "DsTrades": millions(kinds.get("trade")),
        "DsTradesPct": percent(kinds.get("trade"), events),
        "DsQuotesPct": percent(kinds.get("quote"), events),
        "DsOtherPct": percent(kinds.get("other"), events),
        "DsShareFR": percent(exchanges.get("FR"), events, 0),
        "DsShareNL": percent(exchanges.get("NL"), events, 0),
        "DsShareETR": percent(exchanges.get("ETR"), events, 0),
        "DsSymbols": whole(data.get("symbols")),
        "DsTopOnePct": percent(data.get("top_1_percent_share_of_trades"), 1, 0),
        "DsTopTenPct": percent(data.get("top_10_percent_share_of_trades"), 1, 0),
        "DsMedianTrades": whole(data.get("median_trades_per_symbol")),
        "DsMaxTrades": whole(data.get("max_trades_per_symbol")),
        "DsPeakRate": whole(data.get("peak_events_per_second")),
        "DsDelayMedian": whole(data.get("delay_ms_median")),
        "DsDelayPNineNine": whole(data.get("delay_ms_p99")),
        "DsOutOfOrder": percent(data.get("out_of_order_share"), 1),
        "MainSeconds": whole(run.get("seconds")),
        "MainEventsPerSec": whole(run.get("events_per_second")),
        "MainTradesPerSec": whole(run.get("trades_per_second")),
        "MainLatMedian": whole(run.get("latency_ms_median")),
        "MainLatPNineNine": whole(run.get("latency_ms_p99")),
        "MainLatMax": whole(run.get("latency_ms_max")),
        "MainCPU": whole(run.get("cpu_percent_mean")),
        "MainMemory": whole(run.get("memory_mb_max")),
        "MainGPU": percent(run.get("gpu_percent_mean"), 100, 0) if run.get("gpu_percent_mean") is not None
        else "no GPU found",
        "MainLate": whole(run.get("late_trades")),
        "MainLatePct": percent(run.get("late_trades"), run.get("trades"), 3),
        "MainWindows": whole(run.get("windows")),
        "MainSymbols": whole(run.get("symbols")),
        "MainEmaRows": millions(run.get("ema_rows")),
        "MainBuy": whole(run.get("buy")),
        "MainSell": whole(run.get("sell")),
        "MainRealAdvice": whole(run.get("advice_not_first_window")),
        "MainThreads": whole(run.get("threads")),
        "MainReadingPct": percent(run.get("reading_seconds"), run.get("seconds"), 0),
        "VerifyRows": whole(check.get("ema_rows_engine")),
        "VerifyAdvice": whole(check.get("advisories_engine")),
        "VerifyDiff": whole(check["ema_rows_unmatched"] + check["advisories_only_engine"]
                            + check["advisories_only_reference"]) if check else MISSING,
        "VerifyScope": text(check.get("scope")),
        "HwCpu": text(hardware.get("cpu")),
        "HwCores": text(hardware.get("cores")),
        "HwRam": text(hardware.get("ram_gb")),
        "HwGpu": text(hardware.get("gpu")),
        "HwOs": text(hardware.get("os")),
        "HwPython": text(hardware.get("python")),
        "HwPolars": text(hardware.get("polars")),
    }
    peak, speed, seconds = data.get("peak_events_per_second"), run.get("events_per_second"), run.get("seconds")
    n["Headroom"] = whole(speed / peak) if peak and speed else MISSING
    n["FasterThanRealTime"] = whole(data["days"] * 86400 / seconds) if data.get("days") and seconds else MISSING

    threads, batch = exp.get("threads", []), exp.get("batch", [])
    n["ThrOne"] = whole(threads[0]["events_per_second"]) if threads else MISSING
    n["ThrMax"] = whole(threads[-1]["events_per_second"]) if threads else MISSING
    n["ThrMaxThreads"] = threads[-1]["value"] if threads else MISSING
    n["Speedup"] = (f"{float(threads[-1]['events_per_second']) / float(threads[0]['events_per_second']):.1f}"
                    if threads else MISSING)
    n["BatchSmall"] = whole(batch[0]["value"]) if batch else MISSING
    n["BatchLarge"] = whole(batch[-1]["value"]) if batch else MISSING
    n["BatchSmallLat"] = whole(batch[0]["latency_ms_median"]) if batch else MISSING
    n["BatchLargeLat"] = whole(batch[-1]["latency_ms_median"]) if batch else MISSING
    n["BatchSmallThr"] = whole(batch[0]["events_per_second"]) if batch else MISSING
    n["BatchLargeThr"] = whole(batch[-1]["events_per_second"]) if batch else MISSING
    return n


def write_table(name, header, rows):
    lines = [r"\begin{tabular}{" + "r" * len(header) + "}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    lines += [" & ".join(row) + r" \\" for row in rows]
    lines += [r"\bottomrule", r"\end{tabular}"]
    (GENERATED / name).write_text("\n".join(lines) + "\n")


def make_tables(exp):
    write_table("tab_exchange.tex", ["Exchange", "Events", "Symbols", "Events/s", "p99 delay (ms)"],
                [[r["value"], millions(r["events"]), whole(r["symbols"]), whole(r["events_per_second"]),
                  whole(r["latency_ms_p99"])] for r in exp.get("exchange", [])])
    write_table("tab_subscribed.tex", ["Subscribed share", "EMA rows saved", "Events/s", "Memory (MB)"],
                [[r["value"], millions(r["ema_rows"]), whole(r["events_per_second"]), whole(r["memory_mb_max"])]
                 for r in exp.get("subscribed", [])])
    write_table("tab_lateness.tex", ["Wait for late trades (s)", "Trades skipped", "Share", "p99 delay (ms)"],
                [[whole(float(r["value"]) / 1000), whole(r["late_trades"]), percent(r["late_trades"], r["trades"], 3),
                  whole(r["latency_ms_p99"])] for r in exp.get("lateness", [])])
    write_table("tab_timefield.tex", ["Time used", "Trades skipped", "p99 delay (ms)"],
                [[r["value"] + " time", whole(r["late_trades"]), whole(r["latency_ms_p99"])]
                 for r in exp.get("timefield", [])])


#Figure 1: the data set
def figure_dataset():
    counts_file = RESULTS / "dataset/symbol_counts.parquet"
    if not counts_file.exists():
        return
    counts = pl.read_parquet(counts_file)
    minutes = pl.read_parquet(RESULTS / "dataset/events_per_minute.parquet")
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(3.3, 3.0), height_ratios=[1.2, 1])
    for kinds, color, label in ((["trade", "quote", "other"], BLUE, "all events"), (["trade"], ORANGE, "trades")):
        per_symbol = (counts.filter(pl.col("kind").is_in(kinds)).group_by("symbol")
                      .agg(pl.col("len").sum())["len"].sort(descending=True).to_list())
        ranks = range(1, len(per_symbol) + 1)
        top.plot(ranks, per_symbol, color=color, label=label)
    top.set(xscale="log", yscale="log", xlabel="symbol rank (1 = busiest)", ylabel="events per symbol")
    top.set_title("(a) Events per symbol, busiest first", loc="left", fontsize=8)
    top.legend()
    times = (minutes["minute"] * 60_000).cast(pl.Datetime("ms")).to_list()
    rate = (minutes["len"] / 60).to_list()
    bottom.plot(times, rate, color=BLUE, lw=0.6)
    bottom.fill_between(times, rate, color=BLUE, alpha=0.15)
    bottom.set(ylabel="events per second", ylim=(0, None))
    bottom.xaxis.set_major_locator(mdates.DayLocator())
    bottom.xaxis.set_major_formatter(mdates.DateFormatter("%a"))
    bottom.set_title("(b) Events arriving over the week", loc="left", fontsize=8)

    fig.tight_layout(h_pad=0.8)
    fig.savefig(FIGURES / "dataset.pdf")
    plt.close(fig)


# Figure 5: speed experiments
def figure_performance(exp):
    if not exp:
        return
    fig, ax = plt.subplots(1, 4, figsize=(7.0, 1.8))
    threads = exp.get("threads", [])
    x = [int(r["value"]) for r in threads]
    y = [float(r["events_per_second"]) / 1e6 for r in threads]
    if x:
        ax[0].plot(x, [y[0] * v / x[0] for v in x], "--", color=GRAY, lw=1, label="perfect scaling")
        ax[0].plot(x, y, "o-", ms=4, color=BLUE, label="measured")
        for xi, yi in zip(x, y):
            ax[0].annotate(f"{yi:.1f}", (xi, yi), xytext=(0, -10), textcoords="offset points",
                           ha="center", fontsize=6)
        ax[0].set(xscale="log", ylim=(0, max(y) * 1.4))
        ax[0].set_xticks(x, [str(v) for v in x])
        ax[0].minorticks_off()
        ax[0].legend(loc="lower right")
    ax[0].set(xlabel="CPU threads", ylabel="million events/s")
    ax[0].set_title("(a) CPU threads", loc="left", fontsize=8)
    days = sorted(exp.get("days", []), key=lambda r: float(r["events"]))
    single = [r for r in exp.get("exchange", []) if r["value"] != "all"]
    ax[1].plot([float(r["events"]) / 1e6 for r in days], [float(r["seconds"]) for r in days],
               "o-", ms=4, color=BLUE, label="1..N days")
    ax[1].plot([float(r["events"]) / 1e6 for r in single], [float(r["seconds"]) for r in single],
               "s", ms=5, color=ORANGE, label="one exchange")
    for r in single:
        ax[1].annotate(r["value"], (float(r["events"]) / 1e6, float(r["seconds"])),
                       xytext=(4, -9), textcoords="offset points", fontsize=6)
    ax[1].set(xlabel="events (millions)", ylabel="run time (s)", xlim=(0, None), ylim=(0, None))
    ax[1].legend(loc="lower right")
    ax[1].set_title("(b) Amount of data", loc="left", fontsize=8)
    batch = exp.get("batch", [])
    x = [int(r["value"]) for r in batch]
    ax[2].plot(x, [float(r["events_per_second"]) / 1e6 for r in batch], "o-", ms=4, color=BLUE)
    ax[2].set(xscale="log", xlabel="batch size (rows)", ylabel="million events/s", ylim=(0, None))
    ax[2].set_title("(c) Batch size: speed", loc="left", fontsize=8)
    ax[3].plot(x, [float(r["latency_ms_median"]) for r in batch], "o-", ms=4, color=BLUE, label="median")
    ax[3].plot(x, [float(r["latency_ms_p99"]) for r in batch], "s-", ms=4, color=ORANGE, label="99%")
    ax[3].set(xscale="log", yscale="log", xlabel="batch size (rows)", ylabel="delay (ms)")
    ax[3].legend(loc="upper left")
    ax[3].set_title("(d) Batch size: delay", loc="left", fontsize=8)

    fig.tight_layout(w_pad=1.2)
    fig.savefig(FIGURES / "perf.pdf")
    plt.close(fig)


#Figure 6: resources during the main run
def figure_resources(run):
    run_dir = RESULTS / "bench/runs/main"
    if not (run_dir / "resources.parquet").exists():
        return
    res = pl.read_parquet(run_dir / "resources.parquet")
    progress = pl.read_parquet(run_dir / "progress.parquet")
    has_gpu = res["gpu_percent"].drop_nulls().len() > 0
    panels = 4 if has_gpu else 3
    fig, ax = plt.subplots(panels, 1, figsize=(3.3, 0.65 * panels + 0.2), sharex=True)
    seconds = res["seconds"].to_list()

    ax[0].plot(progress["seconds"].to_list(), (progress["events"] / 1e6).to_list(), color=BLUE)
    ax[0].set_ylabel("events (M)")
    ax[1].plot(seconds, res["cpu_percent"].to_list(), color=BLUE, lw=1)
    ax[1].fill_between(seconds, res["cpu_percent"].to_list(), color=BLUE, alpha=0.15)
    ax[1].axhline(100 * (run.get("threads") or 1), ls="--", color=GRAY, lw=1)   # all threads busy
    ax[1].set_ylabel("CPU (%)")
    ax[2].plot(seconds, res["memory_mb"].to_list(), color=BLUE)
    ax[2].set_ylabel("RAM (MB)")
    if has_gpu:
        gpu = res["gpu_percent"].fill_null(0).to_list()
        ax[3].plot(seconds, gpu, color=BLUE, lw=1)
        ax[3].fill_between(seconds, gpu, color=BLUE, alpha=0.15)
        ax[3].set_ylabel("GPU (%)")
        if sum(gpu) / len(gpu) < 5:
            ax[3].text(0.5, 0.5, "GPU idle", transform=ax[3].transAxes, ha="center", color=GRAY)
    for a in ax:
        a.set_ylim(bottom=0)
    if has_gpu:
        ax[3].set_ylim(0, 100)
    ax[-1].set_xlabel("seconds since start")
    fig.align_ylabels()
    fig.tight_layout(h_pad=0.4)
    fig.savefig(FIGURES / "resources.pdf")
    plt.close(fig)

def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    GENERATED.mkdir(parents=True, exist_ok=True)
    data = read_json("dataset/stats.json")
    run = read_json("bench/runs/main/metrics.json")
    check = read_json("verify.json")
    hardware = read_json("bench/hardware.json")
    exp = read_experiments()

    numbers = make_numbers(data, run, check, hardware, exp)
    lines = [f"\\newcommand{{\\{name}}}{{{value}}}" for name, value in sorted(numbers.items())]
    (GENERATED / "results.tex").write_text("% made by tools/report_assets.py\n" + "\n".join(lines) + "\n")
    make_tables(exp)

    figure_dataset()
    figure_performance(exp)
    figure_resources(run)
    print(f"wrote {len(numbers)} numbers and the figures to {FIGURES}")


if __name__ == "__main__":
    main()

