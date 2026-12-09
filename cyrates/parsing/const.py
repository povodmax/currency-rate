class UrlCatalog:
    """Holds URLs for currency data sources."""

    CBR = "https://www.cbr.ru/currency_base/daily"
    RBC = "https://www.rbc.ru/crypto/currency"
    BINANCE = "https://api.binance.com/api/v3/ticker/price"
    BINANCE_KLINES = "https://api.binance.com/api/v3/klines"
    FREEDOM = "https://bankffin.kz/api/exchange-rates/getRates"
    BYBIT = "https://api.bybit.com/v5/market/tickers?category=spot"
    BYBIT_KLINES = "https://api.bybit.com/v5/market/kline"
    BYBIT_P2P = "https://api2.bybit.com/fiat/otc/item/online"
    HTX_P2P = "https://www.htx.com/-/x/otc/v1/data/trade-market"
