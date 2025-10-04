
EQUITY_INDEXES = [
    "SP500",        # S&P 500 - for US ticker testing
    "DAX",          # DAX 40 (Germany) - for international ticker testing
    "DJIA",         # Dow Jones Industrial Average
    "NASDAQ100",    # Nasdaq-100
    "EUROSTOXX50",  # EURO STOXX 50
    "FTSE100",      # FTSE 100 (London)
    "NIKKEI225",    # Nikkei 225 (Tokyo)
    "HSI",          # Hang Seng Index (Hong Kong)
]

SECTOR_ETFS = [
    "XLK", "XLF", "XLU", "XLI", "XLY", "XLP", "XLV", "XLE", "XLB", "XLC", "XLRE"
]

BENCHMARK_TICKERS = [
    "SPY",      # S&P 500 ETF
    "^GSPC",    # S&P 500 Index
    "^NDX",     # Nasdaq 100 Index
    "^RUT",     # Russell 2000 Index
    "^VIX",     # CBOE Volatility Index
    "DX-Y.NYB",     # US Dollar Index
    "^FVX",     # Treasury Yield 5 Years
] + SECTOR_ETFS


CROSS_ASSET_TICKERS = {
    "Crude Oil": "CL=F",
    "Gold": "GC=F",
    "Natural Gas": "NG=F",
    "10-Year Treasury": "^TNX",
    "30-Year Treasury": "^TYX",
    "Bitcoin": "BTC-USD",
    "Ethereum": "ETH-USD",
}
