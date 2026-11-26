Detecting Trading Trends in Financial Tick Data

Course project for **CS-E4780 Scalable Systems and Data Management** (Aalto University, 2026).

The program reads a full week of real stock market data and, for every stock and index,
works out whether its price is trending up or down. When the trend flips, it gives
buy or sell advice. A small web dashboard shows the results.
 
---

## What it does

The data is one week of real market events from Paris, Amsterdam and Frankfurt
(8–14 November 2021): 289 million events for about 5,500 symbols.

 **Query 1:** every 5 minutes, it updates two moving averages of the price for each symbol:
  a short-term one (EMA38) and a long-term one (EMA100).
 
**Query 2:** when the short-term average rises above the long-term one, it says **buy**.
   When it falls below, it says sell.

 **Dashboard:** a web page where you can pick a symbol and see its price, both averages
   and the buy/sell points.

## How it works

```
CSV files ──► Reader ──► Engine ──► Output files ──► Dashboard
```

- **Reader** (`trend/reader.py`) reads the CSV files with Polars.
- **Engine** (`trend/engine.py`) is the heart of the project, about 100 lines of Python.
  It goes through the trades one by one, remembers the last price of each symbol in the
  current 5-minute window, and when a window ends it updates the averages and checks for
  buy/sell signals.
- **Run** (`trend/run.py`) connects everything, measures the speed and saves the results.
- **Monitor** (`trend/monitor.py`) records CPU, memory and GPU use while the program runs.
  
## Getting started

You need **Python 3.10 or newer**. These commands are for Windows; on Mac or Linux use
`python3` and `source .venv/bin/activate`.

```sh
cd C:\projects\trading-trends
python -m venv .venv
.venv\Scripts\activate
python run_all.py setup        
python run_all.py demo
```

To run it on the real data you 30 GB of free disk space:

```sh
python run_all.py download     
python run_all.py all 
```

Or one step at a time:

| Command | What it does |
|---|---|
| `python run_all.py test` | runs the unit tests |
| `python run_all.py analyze` | looks at the data set |
| `python run_all.py bench` | runs all speed experiments|
| `python run_all.py verify` | compares the results with the separate checking program |
| `python run_all.py dashboard` | builds the dashboard|
| `python run_all.py report` | makes the figures and numbers for the report |


## Folders

```
trend/      the program itself (reader, engine, run, monitor)
tests/      unit tests
tools/      helper scripts: data analysis, experiments, checking program, dashboard, figures
report/     the report with its figures
data/       the downloaded data (not in this repository, too big)
results/    everything the runs produce (not in this repository)
```

## Data

DEBS 2022 Grand Challenge Data Set: Trading Data, by Infront Financial Technology GmbH.
https://doi.org/10.5281/zenodo.6382482.
The data is not included in this repository; `python run_all.py download` fetches it.

## Use Of AI
The code, tests and scripts were written with an AI assistant (Claude). I ran all experiments on my own PC with the real data, checked the results and wrote the final report.
