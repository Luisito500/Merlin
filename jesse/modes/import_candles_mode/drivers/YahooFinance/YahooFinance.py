import math
from typing import Dict, Iterable, List, Optional

import arrow
import requests
import yfinance as yf
import pandas as pd

from .YahooFinance_utils import (
    BENCHMARK_TICKERS,
    CROSS_ASSET_TICKERS,
    EQUITY_INDEXES
)

DEFAULT_EQUITY_TICKERS = BENCHMARK_TICKERS

import jesse.helpers as jh
from jesse.enums import exchanges, timeframes
from jesse.modes.import_candles_mode.drivers.interface import CandleExchange


class YahooFinance(CandleExchange):
    def __init__(self) -> None:
        super().__init__(
            name=exchanges.YAHOO_FINANCE,
            count=200,
            rate_limit_per_second=5,
            backup_exchange_class=None,
            requires_pair_delimiter=False,
            default_import_timeframe=timeframes.DAY_1,
            supported_import_timeframes=(timeframes.DAY_1, timeframes.DAY_1.lower())
        )
        self._search_limit = 25
        self._prefetch_limit = 120
        self._auto_adjust = True
        self._prefetched_symbols: List[str] = []
        self._prefetch_done = False
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Connection": "keep-alive",
        })

    def _fetch_chart(self, symbol: str, start_ts: int, end_ts: int) -> Optional[pd.DataFrame]:
        period1 = max(0, start_ts // 1000)
        period2 = max(period1 + 86400, min(end_ts // 1000, arrow.utcnow().shift(days=1).int_timestamp))
        params = {
            'period1': period1,
            'period2': period2,
            'interval': '1d',
            'includePrePost': 'false',
            'events': 'div,splits',
            'lang': 'en-US',
            'region': 'US',
            'corsDomain': 'finance.yahoo.com',
        }
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        try:
            response = self._session.get(url, params=params, timeout=30)
            response.raise_for_status()
            payload = response.json()
        except Exception:
            return None

        result = (payload.get('chart') or {}).get('result') or []
        if not result:
            return None

        data = result[0]
        print("Data", data)
        timestamps = data.get('timestamp') or []
        quotes = (data.get('indicators') or {}).get('quote') or []
        if not timestamps or not quotes:
            return None
        quote = quotes[0]
        opens = quote.get('open') or []
        highs = quote.get('high') or []
        lows = quote.get('low') or []
        closes = quote.get('close') or []
        volumes = quote.get('volume') or []

        if not (len(timestamps) and len(opens) and len(closes)):
            return None

        frame = pd.DataFrame({
            'Open': opens,
            'High': highs,
            'Low': lows,
            'Close': closes,
            'Volume': volumes,
        }, index=pd.to_datetime(timestamps, unit='s', utc=True))
        return frame.dropna(subset=['Open', 'High', 'Low', 'Close'], how='any')

    @staticmethod
    def _to_ms(ts: pd.Timestamp) -> int:
        # Normalize to UTC and convert to ms
        if ts.tzinfo is not None:
            ts = ts.tz_convert("UTC")
        else:
            ts = ts.tz_localize("UTC")
        return int(ts.timestamp() * 1000)

    def get_starting_time(self, symbol: str) -> Optional[int]:
        """
        Return the earliest timestamp (in ms UTC) for which Yahoo has data
        for this symbol, or None if no data.
        """
        try:
            ticker = yf.Ticker(symbol, session=self._session)
            df = ticker.history(period="max", interval="1d", auto_adjust=self._auto_adjust)
        except Exception:
            return None

        if df is None or df.empty:
            return None

        first_ts = df.index.min()
        return self._to_ms(first_ts)

    def fetch(self, symbol: str, start_timestamp: int, timeframe: str = "1d") -> List[dict]:
        normalized_tf = timeframe.lower()
        if normalized_tf != '1d':
            raise ValueError('Yahoo Finance only supports the 1D timeframe')

        timeframe_minutes = jh.timeframe_to_one_minutes(timeframes.DAY_1)
        timeframe_ms = timeframe_minutes * 60_000
        end_timestamp = start_timestamp + (self.count - 1) * timeframe_ms

        start_dt = arrow.get(start_timestamp / 1000).floor('day').to('UTC')
        end_dt = arrow.get(end_timestamp / 1000).floor('day').to('UTC')

        df = self._fetch_chart(symbol, start_timestamp, end_timestamp)

        if df is None or df.empty:
            start_str = start_dt.format('YYYY-MM-DD')
            end_str = end_dt.shift(days=1).format('YYYY-MM-DD')
            try:
                df = yf.download(
                    tickers=symbol,
                    start=start_str,
                    end=end_str,
                    interval=normalized_tf,
                    progress=False,
                    auto_adjust=self._auto_adjust,
                    prepost=False,
                    threads=False,
                    session=self._session,
                )
            except Exception:
                df = None

        if df is None or df.empty:
            start_str = start_dt.format('YYYY-MM-DD')
            end_str = end_dt.shift(days=1).format('YYYY-MM-DD')
            try:
                ticker = yf.Ticker(symbol, session=self._session)
                df = ticker.history(start=start_str, end=end_str, interval='1d', auto_adjust=self._auto_adjust)
            except Exception:
                df = None

        if df is None or df.empty:
            return []

        if isinstance(df.index, pd.DatetimeIndex):
            if df.index.tz is None:
                df.index = df.index.tz_localize('UTC')
            else:
                df.index = df.index.tz_convert('UTC')

        start_bound = start_dt.datetime
        end_bound = end_dt.datetime
        df = df.loc[(df.index >= start_bound) & (df.index <= end_bound)]
        if len(df) > self.count:
            df = df.iloc[:self.count]

        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        candles: List[dict] = []
        for ts, row in df.iterrows():
            open_val = float(row.get('Open', float('nan')))
            high_val = float(row.get('High', float('nan')))
            low_val = float(row.get('Low', float('nan')))
            close_val = float(row.get('Close', float('nan')))
            volume_raw = row.get('Volume', 0.0)
            volume_val = float(volume_raw) if not pd.isna(volume_raw) else 0.0

            if any(pd.isna(val) for val in (open_val, high_val, low_val, close_val)):
                continue

            candles.append({
                'id': jh.generate_unique_id(),
                'exchange': self.name,
                'symbol': symbol,
                'timeframe': timeframes.DAY_1,
                'timestamp': self._to_ms(ts),
                'open': open_val,
                'high': high_val,
                'low': low_val,
                'close': close_val,
                'volume': volume_val,
            })

        return candles

    @staticmethod
    def get_equity_tickers_from_indexes(index_codes: Optional[List[str]] = None) -> List[str]:
        """Return de-duplicated equity tickers for the given index codes using Yahoo-compatible symbols.
        Falls back to DEFAULT_EQUITY_TICKERS if dynamic retrieval fails or returns nothing."""
        try:
            from .YahooFinaceIndexResolver import get_index_constituents
        except Exception as e:
            # If import fails (e.g., during minimal test environments), fall back
            return DEFAULT_EQUITY_TICKERS.copy()

        codes = index_codes if index_codes is not None else EQUITY_INDEXES
        try:
            syms = get_index_constituents(codes)
            if not syms:
                return DEFAULT_EQUITY_TICKERS.copy()
            return syms
        except Exception:
            return DEFAULT_EQUITY_TICKERS.copy()

    def get_available_symbols(self) -> List[str]:
        equity_tickers = self.get_equity_tickers_from_indexes(EQUITY_INDEXES)
        all_tickers = list(dict.fromkeys(equity_tickers + BENCHMARK_TICKERS + list(CROSS_ASSET_TICKERS.values())))
        all_tickers = list(sorted(set(all_tickers)))
        return all_tickers
