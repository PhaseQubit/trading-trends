"""Query 1 (EMA per symbol over 5-minute windows) and Query 2 (buy/sell advice).

Rules from the project description:
  - windows are 5 minutes long, do not overlap, and the first one starts at midnight
  - Close = the last trade price of a symbol in a window
  - EMA_new = Close * 2/(1+j) + EMA_old * (1 - 2/(1+j)),  j = 38 or 100,  EMA starts at 0
  - buy  when EMA38 goes from <= EMA100 (previous window) to >  EMA100 (this window)
  - sell when EMA38 goes from >= EMA100 (previous window) to <  EMA100 (this window)
 - a window is calculated when the next window starts

my choices:
  -"time" means the trading time of the trade.
  - a symbol without trades in a window keeps its old EMA and gets no advice
  - a trade that arrives after its window was already calculated is "late":
    we count it and skip it.
"""
import time

WINDOW_MS = 5 * 60 * 1000
FACTOR_38 = 2 / (1 + 38)
FACTOR_100 = 2 / (1 + 100)


class TrendEngine:
    def __init__(self, lateness_ms=0, is_subscribed=None):
        self.lateness_ms = lateness_ms                  # how long we wait for late trades
        self.is_subscribed = is_subscribed or (lambda symbol: True)

        self.ema38 = {}
        self.ema100 = {}
        self.open_windows = {}
        self.newest_time = None
        self.last_closed = None

        self.ema_results = []
        self.advice_results = []
        self.window_log = []
        self.late_trades = 0

    def add_trade(self, symbol, time_ms, price, arrived_at):
        window = time_ms // WINDOW_MS

        if self.last_closed is not None and window <= self.last_closed:
            self.late_trades += 1
            return

        # remember the latest trade of this symbol in this window
        trades = self.open_windows.setdefault(window, {})
        previous = trades.get(symbol)
        if previous is None or time_ms >= previous[0]:
            trades[symbol] = (time_ms, price)

        #calculate every window that has ended
        if self.newest_time is None or time_ms > self.newest_time:
            self.newest_time = time_ms
            closable = (time_ms - self.lateness_ms) // WINDOW_MS - 1
            if self.last_closed is None or closable > self.last_closed:
                for w in sorted(self.open_windows):
                    if w <= closable:
                        self.calculate_window(w, arrived_at)
                self.last_closed = closable

    def finish(self):
        for w in sorted(self.open_windows):
            self.calculate_window(w, time.perf_counter())

    def calculate_window(self, window, arrived_at):
        trades = self.open_windows.pop(window)
        window_start = window * WINDOW_MS

        for symbol in sorted(trades):
            close = trades[symbol][1]
            old38 = self.ema38.get(symbol, 0.0)
            old100 = self.ema100.get(symbol, 0.0)

            new38 = close * FACTOR_38 + old38 * (1 - FACTOR_38)
            new100 = close * FACTOR_100 + old100 * (1 - FACTOR_100)
            self.ema38[symbol] = new38
            self.ema100[symbol] = new100

            if not self.is_subscribed(symbol):
                continue
            self.ema_results.append((symbol, window_start, close, new38, new100))

            advice = None
            if new38 > new100 and old38 <= old100:
                advice = "buy"
            elif new38 < new100 and old38 >= old100:
                advice = "sell"
            if advice:
                first_window = old38 == 0 and old100 == 0
                self.advice_results.append(
                    (symbol, window_start, advice, close, new38, new100, first_window))

        latency_ms = (time.perf_counter() - arrived_at) * 1000
        self.window_log.append((window_start, len(trades), latency_ms))
