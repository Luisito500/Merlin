import logging
from typing import List, Set, Optional
import pandas as pd
import requests
from io import StringIO

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IndexFetcher/1.0; +https://example.com/bot)"
}


def _read_html_tables(url: str) -> list[pd.DataFrame]:
    """Fetches HTML and parses all tables with pandas.read_html using a real User-Agent."""
    resp = requests.get(url, headers=_HEADERS, timeout=20)
    resp.raise_for_status()
    tables = pd.read_html(StringIO(resp.text))
    return tables


def _map_dot_to_dash(symbol: str) -> str:
    """Normalize dot/dash: convert US class share dot (e.g., BRK.B) to dash (BRK-B),
    but keep exchange suffixes like .DE, .PA, .AS, .MI, .BR, .LS, .IR, .VI, .HE, .FI intact."""
    s = symbol.strip()
    if "." not in s:
        return s
    base, _, suffix = s.rpartition(".")
    # If suffix length is 1 (class share), map to dash
    if len(suffix) == 1 and suffix.isalnum():
        return f"{base}-{suffix}"
    # Otherwise keep as-is (exchange suffix)
    return s


def _with_suffix(symbol: str, suffix: str) -> str:
    symbol = symbol.strip()
    # If already contains a suffix/delimiter, return as is
    if any(d in symbol for d in [".", "-", ":"]):
        return symbol
    return f"{symbol}{suffix}"


def _exchange_to_suffix(exchange: Optional[str]) -> Optional[str]:
    if not exchange:
        return None
    ex = str(exchange).lower()
    # Common Yahoo Finance suffixes for European exchanges
    mapping = {
        "xetra": ".DE",
        "frankfurt": ".DE",
        "frankfurt stock exchange": ".DE",
        "six swiss": ".SW",
        "zurich": ".SW",
        "bme": ".MC",
        "bolsa de madrid": ".MC",
        "madrid": ".MC",
        "euronext paris": ".PA",
        "paris": ".PA",
        "euronext amsterdam": ".AS",
        "amsterdam": ".AS",
        "borsa italiana": ".MI",
        "milan": ".MI",
        "euronext brussels": ".BR",
        "brussels": ".BR",
        "euronext lisbon": ".LS",
        "lisbon": ".LS",
        "euronext dublin": ".IR",
        "dublin": ".IR",
        "vienna": ".VI",
        "xetra prime": ".DE",
        # Added Asia mappings
        "tokyo": ".T",
        "jp": ".T",
        "osaka": ".T",
        "hong kong": ".HK",
        "hkex": ".HK",
    }
    for k, v in mapping.items():
        if k in ex:
            return v
    return None


def get_sp500_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    try:
        tables = _read_html_tables(url)
        # Find table that contains a 'Symbol' column
        for tbl in tables:
            cols = [str(c).lower() for c in tbl.columns]
            if any("symbol" in c for c in cols):
                # Newer pages sometimes have a multiindex header; normalize
                df = tbl.copy()
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
                symbol_col = None
                for c in df.columns:
                    if "symbol" in str(c).lower():
                        symbol_col = c
                        break
                if symbol_col is None:
                    continue
                symbols = df[symbol_col].astype(str).map(_map_dot_to_dash).tolist()
                # Some rows can be NaN or notes
                symbols = [s for s in symbols if s and s != "nan"]
                return sorted(set(symbols))
    except Exception as e:
        logger.warning(f"Failed to fetch S&P 500 tickers: {e}")
    return []


def get_djia_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average"
    try:
        tables = _read_html_tables(url)
        # Identify a components table with a Symbol column
        for tbl in tables:
            cols = [str(c).lower() for c in tbl.columns]
            if any("symbol" in c for c in cols):
                df = tbl.copy()
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
                symbol_col = None
                for c in df.columns:
                    if "symbol" in str(c).lower():
                        symbol_col = c
                        break
                if symbol_col is None:
                    continue
                symbols = df[symbol_col].astype(str).map(_map_dot_to_dash).tolist()
                symbols = [s for s in symbols if s and s != "nan"]
                return sorted(set(symbols))
    except Exception as e:
        logger.warning(f"Failed to fetch DJIA tickers: {e}")
    return []


def get_dax_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/DAX"
    candidates: Set[str] = set()
    try:
        tables = _read_html_tables(url)
        for tbl in tables:
            lower_cols = [str(c).lower() for c in tbl.columns]
            if any("ticker" in c or "symbol" in c for c in lower_cols):
                df = tbl.copy()
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
                symbol_col = None
                for c in df.columns:
                    cl = str(c).lower()
                    if "ticker" in cl or "symbol" in cl:
                        symbol_col = c
                        break
                if symbol_col is None:
                    continue
                symbols = (
                    df[symbol_col]
                    .astype(str)
                    .str.extract(r"([A-Za-z0-9.-]+)", expand=False)
                    .dropna()
                    .tolist()
                )
                for s in symbols:
                    s = s.strip()
                    if not s or s == "nan":
                        continue
                    # Yahoo Finance for Germany: add .DE if no suffix yet
                    if ("." not in s) and ("-" not in s):
                        candidates.add(f"{s}.DE")
                    else:
                        candidates.add(s)
        return sorted(candidates)
    except Exception as e:
        logger.warning(f"Failed to fetch DAX tickers: {e}")
    return []


def get_eurostoxx50_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/EURO_STOXX_50"
    out: Set[str] = set()
    try:
        tables = _read_html_tables(url)
        for tbl in tables:
            df = tbl.copy()
            # Normalize columns to strings
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
            cols_low = [str(c).lower() for c in df.columns]

            # Try to find ticker and exchange columns
            ticker_col = None
            exchange_col = None
            for c in df.columns:
                cl = str(c).lower()
                if ticker_col is None and ("ticker" in cl or "symbol" in cl):
                    ticker_col = c
                if exchange_col is None and ("exchange" in cl):
                    exchange_col = c

            if ticker_col is None:
                # skip non-constituent tables
                continue

            tickers = df[ticker_col].astype(str).str.extract(r"([A-Za-z0-9.-]+)", expand=False)
            exchanges = df[exchange_col].astype(str) if exchange_col in df.columns else None

            for i, raw in enumerate(tickers):
                if not isinstance(raw, str) or not raw or raw == "nan":
                    continue
                symbol = raw.strip()
                # Yahoo mapping for dots
                symbol = _map_dot_to_dash(symbol)
                suffix = None
                if exchanges is not None:
                    suffix = _exchange_to_suffix(str(exchanges.iloc[i]))
                if suffix:
                    symbol = _with_suffix(symbol, suffix)
                out.add(symbol)
        # Filter obviously invalid entries
        out = {s for s in out if not s.lower().startswith("isin")}
        return sorted(out)
    except Exception as e:
        logger.warning(f"Failed to fetch EURO STOXX 50 tickers: {e}")
    return []


def get_nasdaq100_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/Nasdaq-100"
    try:
        tables = _read_html_tables(url)
        out: List[str] = []
        for tbl in tables:
            df = tbl.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
            cols_low = [str(c).lower() for c in df.columns]
            if not any("ticker" in c or "symbol" in c for c in cols_low):
                continue
            ticker_col = None
            for c in df.columns:
                if "ticker" in str(c).lower() or "symbol" in str(c).lower():
                    ticker_col = c
                    break
            if ticker_col is None:
                continue
            syms = df[ticker_col].astype(str).str.extract(r"([A-Za-z0-9.-]+)", expand=False).dropna().tolist()
            for s in syms:
                s = s.strip()
                if not s or s == "nan":
                    continue
                out.append(_map_dot_to_dash(s))
            # Filter obviously invalid rows
            out = [s for s in out if s and not s.lower().startswith("isin")]
            if len(out) >= 50:  # sanity: Nasdaq-100 ~100 comps, some tables may be partial
                return sorted(set(out))
        return sorted(set(out))
    except Exception as e:
        logger.warning(f"Failed to fetch NASDAQ-100 tickers: {e}")
        return []


def get_ftse100_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/FTSE_100_Index"
    try:
        tables = _read_html_tables(url)
        out: Set[str] = set()
        for tbl in tables:
            df = tbl.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
            cols_low = [str(c).lower() for c in df.columns]
            # Common column names: EPIC, TIDM, Ticker, Symbol
            ticker_col = None
            for c in df.columns:
                cl = str(c).lower()
                if any(k in cl for k in ["epic", "tidm", "ticker", "symbol"]):
                    ticker_col = c
                    break
            if ticker_col is None:
                continue
            syms = df[ticker_col].astype(str).str.extract(r"([A-Za-z0-9.-]+)", expand=False).dropna().tolist()
            for s in syms:
                s = s.strip()
                if not s or s == "nan":
                    continue
                s = _map_dot_to_dash(s)
                # Append .L if no suffix yet
                if ("." not in s) and ("-" not in s):
                    s = f"{s}.L"
                out.add(s)
        return sorted(out)
    except Exception as e:
        logger.warning(f"Failed to fetch FTSE 100 tickers: {e}")
        return []


def get_nikkei225_tickers() -> List[str]:
    # Prefer official index site; Wikipedia page doesn't expose a clean constituents table
    url = "https://indexes.nikkei.co.jp/en/nkave/index/component?idx=nk225"
    try:
        import requests
        resp = requests.get(url, headers=_HEADERS, timeout=20)
        resp.raise_for_status()
        tables = pd.read_html(StringIO(resp.text))
        out: Set[str] = set()
        for tbl in tables:
            df = tbl.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
            cols_low = [str(c).lower() for c in df.columns]
            if not ("code" in cols_low[0] or any("code" in c for c in cols_low)):
                # skip non-component tables
                continue
            code_col = None
            for c in df.columns:
                if "code" in str(c).lower():
                    code_col = c
                    break
            if code_col is None:
                continue
            codes = df[code_col].astype(str).str.extract(r"([0-9]{1,5})", expand=False).dropna().tolist()
            for s in codes:
                s = s.strip()
                if not s or s == "nan":
                    continue
                s = s.zfill(4)
                if ("." not in s) and ("-" not in s):
                    s = f"{s}.T"
                out.add(s)
        # Nikkei 225 should be 225 names
        return sorted(out)
    except Exception as e:
        logger.warning(f"Failed to fetch Nikkei 225 tickers: {e}")
        return []


def get_hsi_tickers() -> List[str]:
    url = "https://en.wikipedia.org/wiki/Hang_Seng_Index"
    try:
        tables = _read_html_tables(url)
        out: Set[str] = set()
        for tbl in tables:
            df = tbl.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join([str(lvl) for lvl in col if col is not None]) for col in df.columns]
            cols_low = [str(c).lower() for c in df.columns]
            code_col = None
            for c in df.columns:
                cl = str(c).lower()
                if any(k in cl for k in ["code", "ticker", "symbol"]):
                    code_col = c
                    break
            if code_col is None:
                continue
            codes = df[code_col].astype(str).str.extract(r"([0-9]{1,5})", expand=False).dropna().tolist()
            for s in codes:
                s = s.strip()
                if not s or s == "nan":
                    continue
                s = s.zfill(4)
                if ("." not in s) and ("-" not in s):
                    s = f"{s}.HK"
                out.add(s)
        return sorted(out)
    except Exception as e:
        logger.warning(f"Failed to fetch Hang Seng Index tickers: {e}")
        return []


def get_index_constituents(index_codes: List[str]) -> List[str]:
    """
    Return a de-duplicated, sorted list of Yahoo Finance tickers for the given index codes.
    Supported codes: SP500, DJIA, DAX, EUROSTOXX50
    """
    all_syms: Set[str] = set()
    for code in index_codes:
        c = code.strip().upper()
        syms: List[str] = []
        if c in ("SP500", "S&P500", "S&P 500", "SNP500"):
            syms = get_sp500_tickers()
        elif c in ("DJIA", "DOW", "DOWJONES", "DOW JONES"):
            syms = get_djia_tickers()
        elif c == "DAX":
            syms = get_dax_tickers()
        elif c in ("EUROSTOXX50", "EURO STOXX 50", "ESTX50"):
            syms = get_eurostoxx50_tickers()
        elif c in ("NASDAQ100", "NASDAQ-100", "NDX", "NASDAQ"):
            syms = get_nasdaq100_tickers()
        elif c in ("FTSE100", "FTSE 100"):
            syms = get_ftse100_tickers()
        elif c in ("NIKKEI225", "NIKKEI 225", "N225"):
            syms = get_nikkei225_tickers()
        elif c in ("HANGSENG", "HANG SENG", "HSI"):
            syms = get_hsi_tickers()
        else:
            logger.warning(f"Unsupported index code '{code}', skipping.")
            continue

        if not syms:
            logger.warning(f"No constituents found for {code}.")
        all_syms.update(syms)

    # Basic sanity cleanup
    cleaned = []
    for s in all_syms:
        s2 = s.strip()
        if not s2:
            continue
        # Exclude Wikipedia footnotes / placeholders
        if any(x in s2 for x in ["[", "]", "note", "citation"]):
            continue
        cleaned.append(s2)

    return sorted(set(cleaned))
