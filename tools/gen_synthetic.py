"""Makes fake tick data in exactly the same CSV format as the real data set.
Useful for testing without downloading 30 GB.
"""
import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

HEADER = ("ID,SecType,Date,Time,Ask,Ask volume,Bid,Bid volume,Ask time,Day's high ask,Close,"
          "Currency,Day's high ask time,Day's high,ISIN,Auction price,Day's low ask,Day's low,"
          "Day's low ask time,Open,Nominal value,Last,Last volume,Trading time,Total volume,"
          "Mid price,Trading date,Profit,Current price,Related indices,Day high bid time, Day low "
          "bid time,Open Time, Last trade time, Close Time, Day high Time, Day low Time,Bid time,"
          "Auction Time").split(",")
COL = {name: i for i, name in enumerate(HEADER)}


def clock(ms):
    seconds, ms = divmod(ms, 1000)
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}.{ms:03d}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/synthetic")
    parser.add_argument("--days", type=int, default=3)
    parser.add_argument("--events", type=int, default=2_000_000, help="events per day")
    parser.add_argument("--symbols", type=int, default=5504)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    random.seed(args.seed)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    symbols = []
    for i in range(args.symbols):
        exchange = random.choices(["FR", "NL", "ETR"], weights=[55, 28, 17])[0]
        sectype = "I" if random.random() < 0.1 else "E"
        symbols.append((f"S{i:06d}.{exchange}", sectype))
    price = [random.uniform(5, 500) for _ in symbols]
    weights = [1 / (rank + 1) ** 1.1 for rank in range(args.symbols)]
    random.shuffle(weights)

    for day_number in range(args.days):
        day = date(2021, 11, 8) + timedelta(days=day_number)
        day_text = day.strftime("%d-%m-%Y")
        times = [random.randint(8 * 3600_000, 17 * 3600_000 + 30 * 60_000) if random.random() < 0.95
                 else random.randint(0, 24 * 3600_000 - 1) for _ in range(args.events)]
        times.sort()
        who = random.choices(range(args.symbols), weights=weights, k=args.events)

        path = Path(args.out) / f"debs2022-gc-trading-day-{day:%d-%m-%y}.csv"
        with open(path, "w", newline="") as f:
            f.write("# Synthetic data in the layout of the DEBS 2022 Grand Challenge data set\n#\n")
            f.write(",".join(HEADER) + "\n")
            f.write("#'Unique ID','Security Type (E)quity/(I)ndex',...\n")
            writer = csv.writer(f, lineterminator="\n")
            for t, s in zip(times, who):
                row = [""] * len(HEADER)
                row[COL["ID"]], row[COL["SecType"]] = symbols[s]
                row[COL["Date"]], row[COL["Time"]] = day_text, clock(t)
                kind = random.random()
                if kind < 0.2:
                    price[s] *= math.exp(random.gauss(0, 0.0015))
                    delay = random.randint(1000, 120_000) if random.random() < 0.001 else random.randint(0, 199)
                    row[COL["Last"]] = f"{price[s]:.4f}"
                    row[COL["Trading time"]] = clock(max(0, t - delay))
                    row[COL["Trading date"]] = day_text
                elif kind < 0.7:
                    row[COL["Bid"]] = f"{price[s] * 0.999:.4f}"
                    row[COL["Ask"]] = f"{price[s] * 1.001:.4f}"
                writer.writerow(row)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
