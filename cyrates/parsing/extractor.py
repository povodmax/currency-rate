import logging
import os
import re
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO
from statistics import median

import bs4
import pandas as pd
import requests

from cyrates.parsing.const import UrlCatalog

logger = logging.getLogger(__name__)


class CurrencyExtractor:
    """Gets currency data from various sources."""

    CRYPTO_ORDER = ["BTC", "ETH", "SOL", "PAXG", "XAUT", "TON"]
    CRYPTO_SOURCES = ["binance", "bybit", "rbc"]
    FIAT_PRIORITY = ["USD", "EUR", "KZT"]
    DEFAULT_FIAT = ["USD", "EUR", "KZT", "AED", "CNY", "TRY"]
    FIAT_SOURCES = ["cbr", "freedom"]
    EXCLUDED_FIAT = {"KGS", "TJS", "UZS"}
    P2P_TOP_N = 5
    P2P_CONFIGS = [
        {
            "label": "EUR / Wise (Bybit)",
            "source": "bybit",
            "fiat": "EUR",
            "sign": "€",
            "payment": "78",
            "amount": "500",
            "filter_label": "≥ 500 €",
        },
        {
            "label": "RUB / T-Bank (HTX)",
            "source": "htx",
            "currency_id": 11,
            "sign": "₽",
            "payment": 28,
            "amount": "",
            "filter_label": "all",
        },
        {
            "label": "KZT / Freedom (Bybit)",
            "source": "bybit",
            "fiat": "KZT",
            "sign": "₸",
            "payment": "549",
            "amount": "",
            "filter_label": "all",
        },
    ]

    def __init__(self):
        pass

    def get_classdata_from_url(
        self,
        url_adress: str,
        class_we_searching: str,
        timeout: int = 10,
    ) -> bs4.element.Tag | None:
        response = requests.get(url_adress, timeout=timeout)  # get HTML-code for page
        response.raise_for_status()
        soup = bs4.BeautifulSoup(response.content, "html.parser")
        return soup.find(class_=class_we_searching)

    @staticmethod
    def format_price(price: float, currency_sign: str = "$") -> str:
        """Format price with mathematical rounding and thousands separator."""
        value = Decimal(str(price))
        if value >= 100:
            rounded = int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if rounded >= 1000:
                return f"{rounded:,}".replace(",", " ") + f" {currency_sign}"
            return f"{rounded} {currency_sign}"
        rounded = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return f"{rounded:.1f} {currency_sign}"

    @staticmethod
    def format_crypto_price(price: float, currency_sign: str = "$") -> str:
        """Format float price for cryptos with dollar sign and thousands separator."""
        return CurrencyExtractor.format_price(price, currency_sign)

    @staticmethod
    def format_p2p_price(price: float, currency_sign: str) -> str:
        """Format P2P price, keeping 3 decimal places for sub-10 fiat rates like EUR/USDT."""
        value = Decimal(str(price))
        if value < 10:
            rounded = value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            return f"{rounded:.3f} {currency_sign}"
        return CurrencyExtractor.format_price(price, currency_sign)

    def get_cbr_fiat_rates(
        self,
        fiat_list: list[str] = ["USD", "EUR", "KZT", "CNY", "TRY", "AED"],
    ) -> pd.DataFrame:
        try:
            tag_el = self.get_classdata_from_url(UrlCatalog.CBR, "table")
            if not tag_el:
                return pd.DataFrame(columns=["code", "rate", "source"])
            rnm_dict = {
                "Букв. код": "code",
                "Единиц": "num",
                "Валюта": "currency",
                "Курс": "currency_rate",
            }
            html_str = str(tag_el)
            df = pd.read_html(StringIO(html_str), converters={4: str}, thousands=None)[0]  # ✅ фиксано
            df = df.rename(columns=rnm_dict)
            df = df.loc[df["code"].isin(fiat_list)]
            df["currency_rate"] = df["currency_rate"].apply(lambda x: float(x.replace(",", ".")))
            df["currency_rate"] = df.apply(
                lambda row: (row.num / row.currency_rate if row.num > 1 else row.currency_rate),
                axis=1,
            )
            df["rate"] = df["currency_rate"].apply(lambda x: self.format_price(x, "₽"))
            df["source"] = "cbr"
            return df[["code", "rate", "source"]]
        except Exception as e:
            logger.warning("Failed to fetch CBR rates: %s", e)
            return pd.DataFrame(columns=["code", "rate", "source"])

    @staticmethod
    def _to_float(value) -> float:
        s = str(value).strip()
        s = s.replace("\u00a0", "").replace(" ", "")  # NBSP и обычные пробелы

        # если вдруг приходит 12,090.36 (запятая тысяч) — убираем запятые
        if "," in s and "." in s:
            s = s.replace(",", "")
        else:
            # иначе запятая может быть десятичной
            s = s.replace(",", ".")

        # на всякий случай вычищаем валютные знаки и т.п.
        s = re.sub(r"[^0-9\.-]", "", s)
        return float(s)

    def get_freedom_fiat_rates(self) -> pd.DataFrame:
        def extract_non_rub_currency(pair: str) -> str:
            left, right = pair.split(" / ")
            return left if right == "RUB" else right

        try:
            response = requests.get(UrlCatalog.FREEDOM, timeout=10)
            response.raise_for_status()
            data = response.json()

            items = data["data"]["mobile"]

            result = []
            for item in items:
                currency = f"{item['buyCode']} / {item['sellCode']}"
                buy = self._to_float(item["buyRate"])
                sell = self._to_float(item["sellRate"])
                result.append((currency, buy, sell))

            df = pd.DataFrame(result, columns=["currency", "buy", "sell"])
            df = df.loc[df["currency"].str.contains("RUB", na=False)]
            df["code"] = df["currency"].apply(extract_non_rub_currency)
            df["rate"] = df[["buy", "sell"]].max(axis=1).apply(lambda x: self.format_price(x, "₽"))
            df["source"] = "freedom"
            return df[["code", "rate", "source"]]

        except Exception as e:
            logger.warning("Failed to fetch Freedom Bank rates: %s", e)
            return pd.DataFrame(columns=["code", "rate", "source"])

    def get_bybit_crypto_rates(
        self,
        symbols: list[str] = ["BTC", "TON", "SOL", "ETH", "XAUT", "PAXG"],
    ) -> pd.DataFrame:
        """Fetches latest prices for selected crypto symbols from Bybit API."""
        try:
            # mimic a browser request:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/119.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/plain, */*",
                "Connection": "keep-alive",
            }
            response = requests.get(UrlCatalog.BYBIT, headers=headers, timeout=5)
            response.raise_for_status()
            data = response.json()

            result = []
            for item in data.get("result", {}).get("list", []):
                symbol = item["symbol"]  # e.g. "BTCUSDT"
                for coin in symbols:
                    if symbol == f"{coin}USDT":
                        price = float(item["lastPrice"])
                        price_formatted = self.format_crypto_price(price)
                        result.append((coin, price_formatted, "bybit"))

            return pd.DataFrame(result, columns=["crypto", "price", "source"])

        except Exception as e:
            logger.warning("Failed to fetch Bybit rates: %s", e)
            return pd.DataFrame(columns=["crypto", "price", "source"])

    def get_binance_crypto_rates(
        self,
        symbols: list[str] = ["BTC", "ETH", "TON", "SOL", "XAUT", "PAXG"],
    ) -> pd.DataFrame:
        """Fetches latest prices for selected crypto symbols from Binance API."""
        try:
            response = requests.get(UrlCatalog.BINANCE, timeout=5)
            response.raise_for_status()
            data = response.json()

            result = []
            for coin in symbols:
                pair = f"{coin}USDT"
                entry = next((item for item in data if item["symbol"] == pair), None)
                if entry:
                    price = float(entry["price"])
                    price_formatted = self.format_crypto_price(price)
                    result.append((coin, price_formatted, "binance"))

            return pd.DataFrame(result, columns=["crypto", "price", "source"])

        except Exception as e:
            logger.warning("Failed to fetch Binance rates: %s", e)
            return pd.DataFrame(columns=["crypto", "price", "source"])

    def get_rbc_crypto_rates(
        self,
        crypto_list: list[str] = ["btcusd", "ethusd", "tonusd", "solusd", "xautusd", "paxgusd"],
    ) -> pd.DataFrame:
        content = []
        for coin in crypto_list:
            try:
                tag_el = self.get_classdata_from_url(
                    os.path.join(UrlCatalog.RBC, coin),
                    "chart__subtitle js-chart-value",
                )
                if not tag_el:
                    continue

                lines = tag_el.get_text().split("\n")
                if len(lines) < 2:
                    continue

                price_str = lines[1].replace(" ", "").replace(",", ".")
                price = float(price_str)
                price_formatted = self.format_crypto_price(price)

                content.append((coin.replace("usd", "").upper(), price_formatted, "rbc"))
            except Exception:
                continue

        return pd.DataFrame(content, columns=["crypto", "price", "source"])

    def get_crypto_rates(self) -> pd.DataFrame:
        crypto_rates = [
            self.get_bybit_crypto_rates(),
            self.get_rbc_crypto_rates(),
            self.get_binance_crypto_rates(),
        ]
        combined = pd.concat(crypto_rates, ignore_index=True)
        if combined.empty:
            pivoted = pd.DataFrame(index=self.CRYPTO_ORDER, columns=self.CRYPTO_SOURCES)
        else:
            pivoted = combined.pivot(index="crypto", columns="source", values="price")
            all_coins = list(dict.fromkeys([*self.CRYPTO_ORDER, *pivoted.index.tolist()]))
            all_sources = list(dict.fromkeys([*self.CRYPTO_SOURCES, *pivoted.columns.tolist()]))
            pivoted = pivoted.reindex(index=all_coins, columns=all_sources)

        pivoted.index.name = "crypto"
        df = pivoted.reset_index()
        order_map = {code: idx for idx, code in enumerate(self.CRYPTO_ORDER)}
        return (
            df.assign(_order=df["crypto"].map(order_map).fillna(len(order_map)))
            .sort_values(["_order", "crypto"], ascending=[True, True])
            .drop(columns="_order")
            .reset_index(drop=True)
        )

    def get_fiat_rates(self) -> pd.DataFrame:
        fiat_rates = [
            self.get_cbr_fiat_rates(),
            self.get_freedom_fiat_rates(),
        ]
        combined = pd.concat(fiat_rates, ignore_index=True)
        if not combined.empty:
            combined = combined.loc[~combined["code"].isin(self.EXCLUDED_FIAT)]

        if combined.empty:
            pivoted = pd.DataFrame(index=self.DEFAULT_FIAT, columns=self.FIAT_SOURCES)
        else:
            pivoted = combined.pivot(index="code", columns="source", values="rate")
            all_codes = list(dict.fromkeys([*self.DEFAULT_FIAT, *pivoted.index.tolist()]))
            all_sources = list(dict.fromkeys([*self.FIAT_SOURCES, *pivoted.columns.tolist()]))
            pivoted = pivoted.reindex(index=all_codes, columns=all_sources)

        pivoted.index.name = "code"
        df = pivoted.reset_index()
        order_map = {code: idx for idx, code in enumerate(self.FIAT_PRIORITY)}
        return (
            df.assign(_order=df["code"].map(order_map).fillna(len(order_map)))
            .sort_values(["_order", "code"], ascending=[True, True])
            .drop(columns="_order")
            .reset_index(drop=True)
        )

    def get_bybit_p2p_prices(
        self,
        fiat: str,
        payment: str,
        amount: str = "",
        limit: int = P2P_TOP_N,
    ) -> list[float]:
        """Fetch top-N Bybit P2P USDT sell-side prices (price to buy USDT with fiat)."""
        try:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Content-Type": "application/json",
            }
            payload = {
                "tokenId": "USDT",
                "currencyId": fiat,
                "payment": [payment],
                "side": "1",
                "size": str(limit),
                "page": "1",
                "amount": amount,
            }
            response = requests.post(UrlCatalog.BYBIT_P2P, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
            data = response.json()
            items = data.get("result", {}).get("items", []) or []
            return [float(item["price"]) for item in items[:limit] if item.get("price") is not None]
        except Exception as e:
            logger.warning("Failed to fetch Bybit P2P rates (%s, amount=%s): %s", fiat, amount, e)
            return []

    def get_htx_p2p_prices(
        self,
        currency_id: int,
        payment: int,
        amount: str = "",
        limit: int = P2P_TOP_N,
    ) -> list[float]:
        """Fetch top-N HTX P2P USDT sell-side prices (price to buy USDT with fiat)."""
        try:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            }
            params = {
                "coinId": 2,
                "currency": currency_id,
                "tradeType": "sell",
                "currPage": 1,
                "payMethod": payment,
                "acceptOrder": 0,
                "blockType": "general",
                "online": 1,
                "range": 0,
                "amount": amount,
                "onlyTradable": "false",
            }
            response = requests.get(UrlCatalog.HTX_P2P, params=params, headers=headers, timeout=10)
            response.raise_for_status()
            data = response.json()
            items = data.get("data") or []
            return [float(item["price"]) for item in items[:limit] if item.get("price") is not None]
        except Exception as e:
            logger.warning("Failed to fetch HTX P2P rates (currency=%s, amount=%s): %s", currency_id, amount, e)
            return []

    def get_p2p_rates(self) -> pd.DataFrame:
        """Build P2P table with top-5 orders packed as a vertical list and median."""
        rows = []
        for cfg in self.P2P_CONFIGS:
            if cfg["source"] == "bybit":
                prices = self.get_bybit_p2p_prices(cfg["fiat"], cfg["payment"], amount=cfg["amount"])
            else:
                prices = self.get_htx_p2p_prices(cfg["currency_id"], cfg["payment"], amount=cfg["amount"])

            sign = cfg["sign"]
            formatted = [self.format_p2p_price(p, sign) for p in prices[: self.P2P_TOP_N]]
            orders_list = "\n".join(formatted) if formatted else None
            med = self.format_p2p_price(median(prices), sign) if prices else None

            rows.append([cfg["label"], cfg["filter_label"], orders_list, med])

        return pd.DataFrame(rows, columns=["pair", "filter", "top 5", "median"])

    def get_btc_history(self, days: int = 14) -> pd.DataFrame:
        """Fetch daily BTC/USDT close prices for the last N days (Binance primary, Bybit fallback)."""
        try:
            response = requests.get(
                UrlCatalog.BINANCE_KLINES,
                params={"symbol": "BTCUSDT", "interval": "1d", "limit": days},
                timeout=10,
            )
            response.raise_for_status()
            candles = response.json()
            rows = [
                (
                    datetime.fromtimestamp(int(c[0]) / 1000, tz=UTC).strftime("%d.%m"),
                    float(c[4]),
                )
                for c in candles
            ]
            if rows:
                return pd.DataFrame(rows, columns=["date", "price"])
        except Exception as e:
            logger.warning("Failed to fetch BTC history from Binance: %s", e)

        try:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            }
            response = requests.get(
                UrlCatalog.BYBIT_KLINES,
                params={"category": "spot", "symbol": "BTCUSDT", "interval": "D", "limit": days},
                headers=headers,
                timeout=10,
            )
            response.raise_for_status()
            candles = response.json().get("result", {}).get("list", []) or []
            candles_sorted = sorted(candles, key=lambda c: int(c[0]))
            rows = [
                (
                    datetime.fromtimestamp(int(c[0]) / 1000, tz=UTC).strftime("%d.%m"),
                    float(c[4]),
                )
                for c in candles_sorted
            ]
            if rows:
                return pd.DataFrame(rows, columns=["date", "price"])
        except Exception as e:
            logger.warning("Failed to fetch BTC history from Bybit: %s", e)

        return pd.DataFrame(columns=["date", "price"])
