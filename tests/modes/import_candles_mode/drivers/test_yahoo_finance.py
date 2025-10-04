import pytest
import pandas as pd

from jesse.enums import timeframes
from jesse.modes.import_candles_mode.drivers.YahooFinance.YahooFinance import YahooFinance


class DummyResponse:
    def __init__(self, payload, status_code=200, reason='OK') -> None:
        self._payload = payload
        self.status_code = status_code
        self.reason = reason
        self.content = str(payload).encode()

    def json(self):
        return self._payload


def test_get_available_symbols_prefetches_for_empty_query(monkeypatch):
    driver = YahooFinance()
    driver._prefetch_limit = 2

    observed_calls = []

    def fake_search_symbols(query, count):
        observed_calls.append((query, count))
        return [f'{query.upper()}1', f'{query.upper()}2']

    monkeypatch.setattr(driver, '_search_symbols', fake_search_symbols)

    symbols = driver.get_available_symbols(None)
    assert symbols  # should not be empty
    assert ('A', 2) in observed_calls
    assert driver.get_available_symbols(None) == symbols  # cached on second call
    assert driver.get_available_symbols('') == symbols


def test_get_available_symbols_deduplicates(monkeypatch):
    driver = YahooFinance()

    def fake_get(url, params=None, timeout=None):
        assert params['q'] == 'aapl'
        payload = {
            'quotes': [
                {'symbol': 'aapl'},
                {'symbol': 'AAPL'},
                {'symbol': 'msft'},
                {'symbol': None},
            ]
        }
        return DummyResponse(payload)

    monkeypatch.setattr(driver._session, 'get', fake_get)

    assert driver.get_available_symbols('aapl') == ['AAPL', 'MSFT']


def test_fetch_transforms_daily_candles(monkeypatch):
    driver = YahooFinance()
    start_timestamp = 1609459200000  # 2021-01-01 00:00:00 UTC

    index = pd.DatetimeIndex([
        pd.Timestamp('2021-01-01T00:00:00Z'),
        pd.Timestamp('2021-01-02T00:00:00Z')
    ])
    data = {
        'Open': [10.0, 11.0],
        'High': [11.0, 12.0],
        'Low': [9.0, 10.0],
        'Close': [10.5, 9.5],
        'Volume': [1000, 0],
    }
    df = pd.DataFrame(data, index=index)

    def fake_download(*args, **kwargs):
        assert kwargs['interval'] == '1d'
        return df

    monkeypatch.setattr('jesse.modes.import_candles_mode.drivers.YahooFinance.YahooFinance.yf.download', fake_download)

    candles = driver.fetch('AAPL', start_timestamp, '1D')

    assert len(candles) == 2
    assert candles[0]['timestamp'] == start_timestamp
    assert pytest.approx(candles[0]['open'], rel=1e-6) == 10.0
    assert pytest.approx(candles[0]['close'], rel=1e-6) == 10.5
    assert pytest.approx(candles[0]['high'], rel=1e-6) == 11.0
    assert pytest.approx(candles[0]['low'], rel=1e-6) == 9.0
    assert pytest.approx(candles[0]['volume'], rel=1e-6) == 1000.0
    assert candles[0]['timeframe'] == timeframes.DAY_1
    assert candles[1]['timestamp'] == 1609545600000
    assert pytest.approx(candles[1]['close'], rel=1e-6) == 9.5


def test_fetch_rejects_non_daily_timeframe():
    driver = YahooFinance()
    with pytest.raises(ValueError):
        driver.fetch('AAPL', 1609459200000, '1h')


def test_yahoo_accepts_dashless_symbols():
    driver = YahooFinance()
    assert driver.requires_pair_delimiter is False
    assert driver.default_import_timeframe == timeframes.DAY_1
