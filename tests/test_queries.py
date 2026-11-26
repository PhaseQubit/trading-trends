"""Unit tests with expected values worked out by hand."""
import pytest

from trend.engine import FACTOR_38, FACTOR_100, WINDOW_MS, TrendEngine
from trend.reader import read_events

MINUTE = 60_000
MONDAY = 1_636_329_600_000   # 08-11-2021 00:00:00 in milliseconds


def run(trades, lateness_ms=0):
    engine = TrendEngine(lateness_ms)
    for symbol, minute, price in trades:
        engine.add_trade(symbol, MONDAY + int(minute * MINUTE), price, arrived_at=0)
    engine.finish()
    return engine


def closes_of(engine, symbol):
    return [row[2] for row in engine.ema_results if row[0] == symbol]


def ema(closes, factor):
    value = 0.0
    for close in closes:
        value = close * factor + value * (1 - factor)
    return value


def test_first_window():
    engine = run([("A.FR", 1, 10.0), ("A.FR", 3, 12.0)])
    symbol, start, close, ema38, ema100 = engine.ema_results[0]
    assert close == 12.0
    assert ema38 == pytest.approx(12.0 * 2 / 39)
    assert ema100 == pytest.approx(12.0 * 2 / 101)
    assert [(a[2], a[6]) for a in engine.advice_results] == [("buy", True)]


def test_ema_and_crossovers():
    closes = [100] * 80 + [50] * 20 + [200] * 20
    engine = run([("A.FR", 5 * i + 1, c) for i, c in enumerate(closes)])
    for i in range(len(closes)):
        assert engine.ema_results[i][3] == pytest.approx(ema(closes[:i + 1], FACTOR_38))
        assert engine.ema_results[i][4] == pytest.approx(ema(closes[:i + 1], FACTOR_100))
    advice = [((a[1] - MONDAY) // WINDOW_MS, a[2]) for a in engine.advice_results]
    assert advice[0] == (0, "buy")
    assert [a for _, a in advice] == ["buy", "sell", "buy"]
    assert 80 <= advice[1][0] < 100 <= advice[2][0]


def test_window_is_calculated_when_next_window_starts():
    engine = TrendEngine()
    engine.add_trade("A.FR", MONDAY + 1 * MINUTE, 10.0, 0)
    engine.add_trade("A.FR", MONDAY + 4 * MINUTE, 11.0, 0)
    assert engine.ema_results == []
    engine.add_trade("B.NL", MONDAY + 5 * MINUTE, 1.0, 0)
    assert len(engine.ema_results) == 1
    assert engine.ema_results[0][2] == 11.0


def test_close_is_latest_trading_time_not_latest_arrival():
    engine = run([("A.FR", 2, 10.0), ("A.FR", 4, 11.0), ("A.FR", 3, 12.0)])
    assert closes_of(engine, "A.FR") == [11.0]


def test_late_trade_is_dropped_or_kept_with_lateness():
    trades = [("A.FR", 1, 10.0), ("B.FR", 6, 5.0), ("A.FR", 2, 99.0)]
    engine = run(trades)
    assert engine.late_trades == 1
    assert closes_of(engine, "A.FR") == [10.0]
    engine = run(trades, lateness_ms=2 * MINUTE)
    assert engine.late_trades == 0
    assert closes_of(engine, "A.FR") == [99.0]


def test_symbol_without_trades_keeps_its_ema():
    engine = run([("A.FR", 1, 10.0), ("B.FR", 6, 1.0), ("A.FR", 11, 20.0)])
    rows = [r for r in engine.ema_results if r[0] == "A.FR"]
    assert len(rows) == 2
    assert rows[1][3] == pytest.approx(ema([10.0, 20.0], FACTOR_38))


def test_equal_emas_count_as_crossover():
    engine = TrendEngine()
    engine.ema38["A.FR"] = engine.ema100["A.FR"] = 10.0
    engine.add_trade("A.FR", MONDAY + 1 * MINUTE, 20.0, 0)
    engine.finish()
    assert [(a[2], a[6]) for a in engine.advice_results] == [("buy", False)]


def test_only_subscribed_symbols_are_reported():
    engine = TrendEngine(is_subscribed=lambda s: s == "A.FR")
    for symbol in ("A.FR", "B.FR"):
        engine.add_trade(symbol, MONDAY + MINUTE, 10.0, 0)
    engine.finish()
    assert [r[0] for r in engine.ema_results] == ["A.FR"]
    assert "B.FR" in engine.ema38


def test_reader_parses_the_debs_csv_format(tmp_path):
    header = ("ID,SecType,Date,Time,Ask,Ask volume,Bid,Bid volume,Ask time,Day's high ask,Close,"
              "Currency,Day's high ask time,Day's high,ISIN,Auction price,Day's low ask,Day's low,"
              "Day's low ask time,Open,Nominal value,Last,Last volume,Trading time,Total volume,"
              "Mid price,Trading date,Profit,Current price,Related indices,Day high bid time, Day "
              "low bid time,Open Time, Last trade time, Close Time, Day high Time, Day low Time,"
              "Bid time,Auction Time")
    columns = header.split(",")

    def line(**values):
        return ",".join(values.get(c, "") for c in columns)

    text = "\n".join([
        "# comment", "#", header, "#'Unique ID','...'",
        line(ID="X.ETR", SecType="E", Date="08-11-2021", Time="09:00:00.5000", Last="12.5",
             **{"Trading time": "08:59:59.1234", "Trading date": "08-11-2021"}),
        line(ID="X.ETR", SecType="E", Date="08-11-2021", Time="09:00:01.000", Bid="12.4"),
        line(ID="Y.FR", SecType="I", Date="08-11-2021", Time="09:00:02.000"),
    ]) + "\n"
    file = tmp_path / "debs2022-gc-trading-day-08-11-21.csv"
    file.write_text(text)
    rows = [row for batch in read_events([file]) for row in batch.iter_rows()]
    assert [r[0] for r in rows] == ["X.ETR", "X.ETR", "Y.FR"]
    assert rows[0][2] == 12.5 and rows[1][2] is None
    assert rows[0][3] == MONDAY + 8 * 3_600_000 + 59 * MINUTE + 59_123
