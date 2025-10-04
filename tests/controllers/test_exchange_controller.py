import json

from jesse.controllers.exchange_controller import get_exchange_supported_symbols, drivers, driver_names
from jesse.enums import exchanges as exchange_enums
from jesse.modes.import_candles_mode.drivers.interface import CandleExchange
from jesse.services.redis import sync_redis


class DummyDriver(CandleExchange):
    def __init__(self) -> None:
        super().__init__('Dummy', count=1, rate_limit_per_second=1, backup_exchange_class=None)
        self.received_queries = []

    def fetch(self, symbol: str, start_timestamp: int, timeframe: str) -> list:
        return []

    def get_starting_time(self, symbol: str) -> int:
        return None

    def get_available_symbols(self, query=None) -> list:
        self.received_queries.append(query)
        return ['AAPL'] if query else ['BTC-USD']


def test_get_exchange_supported_symbols_uses_query(monkeypatch):
    dummy = DummyDriver()
    monkeypatch.setitem(drivers, 'Dummy', lambda: dummy)
    monkeypatch.setattr('jesse.controllers.exchange_controller.driver_names', driver_names + ['Dummy'])

    cache = {}

    def fake_get(key):
        return cache.get(key)

    def fake_setex(key, ttl, value):
        cache[key] = value

    monkeypatch.setattr(sync_redis, 'get', fake_get)
    monkeypatch.setattr(sync_redis, 'setex', fake_setex)

    response = get_exchange_supported_symbols('Dummy', '  foo ')
    payload = json.loads(response.body)

    assert payload['data'] == ['AAPL']
    assert dummy.received_queries == ['foo']
    assert 'exchange-symbols:Dummy:foo' in cache

    # second call should hit cache and avoid calling driver again
    dummy.received_queries.clear()
    response_cached = get_exchange_supported_symbols('Dummy', 'foo')
    payload_cached = json.loads(response_cached.body)
    assert payload_cached['data'] == ['AAPL']
    assert dummy.received_queries == []


def test_get_exchange_supported_symbols_handles_yahoo_alias(monkeypatch):
    dummy = DummyDriver()
    monkeypatch.setitem(drivers, exchange_enums.YAHOO_FINANCE, lambda: dummy)

    cache = {}

    def fake_get(key):
        return cache.get(key)

    def fake_setex(key, ttl, value):
        cache[key] = value

    monkeypatch.setattr(sync_redis, 'get', fake_get)
    monkeypatch.setattr(sync_redis, 'setex', fake_setex)

    response = get_exchange_supported_symbols('YAHOO', 'plug')
    payload = json.loads(response.body)

    assert payload['data'] == ['AAPL']
    assert dummy.received_queries == ['plug']
    assert 'exchange-symbols:Yahoo Finance:plug' in cache
