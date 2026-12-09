

from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import pytest

from cyrates.parsing.extractor import CurrencyExtractor
from cyrates.parsing.prettyprint import display_as_image, display_btc_chart, display_dxy_chart

MOCK_TABLE_HTML = """
<table>
<tr><th>Букв. код</th><th>Единиц</th><th>Валюта</th><th>Курс</th></tr>
<tr><td>USD</td><td>1</td><td>Доллар США</td><td>93,25</td></tr>
<tr><td>EUR</td><td>1</td><td>Евро</td><td>98,40</td></tr>
</table>
"""

@pytest.fixture
def extractor():
    return CurrencyExtractor()

def test_format_crypto_price_low(extractor):
    assert extractor.format_crypto_price(88.88) == "88.9 $"
    assert extractor.format_crypto_price(88.85) == "88.9 $"
    assert extractor.format_crypto_price(88.84) == "88.8 $"
    assert extractor.format_crypto_price(2.25) == "2.3 $"


def test_format_crypto_price_mid(extractor):
    assert extractor.format_crypto_price(100.0) == "100 $"
    assert extractor.format_crypto_price(154.5, "₽") == "155 ₽"
    assert extractor.format_crypto_price(999.4) == "999 $"


def test_format_crypto_price_high(extractor):
    assert extractor.format_crypto_price(999.5) == "1 000 $"
    assert extractor.format_crypto_price(1000.0) == "1 000 $"
    assert extractor.format_crypto_price(1234.56) == "1 235 $"
    assert extractor.format_crypto_price(1234.5) == "1 235 $"
    assert extractor.format_crypto_price(1234.4) == "1 234 $"
    assert extractor.format_crypto_price(1234567.8) == "1 234 568 $"

@patch("cyrates.parsing.extractor.CurrencyExtractor.get_classdata_from_url")
@patch("pandas.read_html")
def test_get_cbr_fiat_rates(mock_read_html, mock_get_classdata, extractor):
    mock_get_classdata.return_value = MOCK_TABLE_HTML
    df_mock = pd.DataFrame({
        "Букв. код": ["USD", "EUR"],
        "Единиц": [1, 1],
        "Валюта": ["Доллар", "Евро"],
        "Курс": ["93,25", "98,40"],
    })
    mock_read_html.return_value = [df_mock]

    df = extractor.get_cbr_fiat_rates(["USD"])
    assert not df.empty
    assert list(df.columns) == ["code", "rate", "source"]
    assert df["code"].iloc[0] == "USD"
    assert df["rate"].iloc[0].endswith("₽")

@patch("requests.get")
def test_get_freedom_fiat_rates(mock_get, extractor):
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = {
        "data": {
            "mobile": [
                {"buyCode": "USD", "sellCode": "RUB", "buyRate": "93,50", "sellRate": "94,00"},
                {"buyCode": "EUR", "sellCode": "RUB", "buyRate": "98,00", "sellRate": "99,00"},
            ]
        }
    }

    df = extractor.get_freedom_fiat_rates()
    assert not df.empty
    assert set(df.columns) == {"code", "rate", "source"}
    assert "USD" in df["code"].values
    assert df["rate"].str.endswith("₽").all()


@patch("requests.get")
def test_get_bybit_crypto_rates_includes_xaut_and_paxg(mock_get, extractor):
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = {
        "result": {
            "list": [
                {"symbol": "BTCUSDT", "lastPrice": "50000.0"},
                {"symbol": "XAUTUSDT", "lastPrice": "3760.5"},
                {"symbol": "PAXGUSDT", "lastPrice": "3755.2"},
            ]
        }
    }

    df = extractor.get_bybit_crypto_rates()
    assert set(df["crypto"]) == {"BTC", "XAUT", "PAXG"}
    assert (df["source"] == "bybit").all()


@patch("requests.get")
def test_get_binance_crypto_rates_includes_xaut_and_paxg(mock_get, extractor):
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = [
        {"symbol": "BTCUSDT", "price": "50000.0"},
        {"symbol": "XAUTUSDT", "price": "3761.0"},
        {"symbol": "PAXGUSDT", "price": "3755.0"},
    ]

    df = extractor.get_binance_crypto_rates()
    assert set(df["crypto"]) == {"BTC", "XAUT", "PAXG"}
    assert (df["source"] == "binance").all()


@patch("cyrates.parsing.extractor.CurrencyExtractor.get_classdata_from_url")
def test_get_rbc_crypto_rates_includes_xaut_and_paxg(mock_get_classdata, extractor):
    def fake_tag(url, _cls):
        prices = {
            "btcusd": "\n50 000,00\n",
            "xautusd": "\n3 760,00\n",
            "paxgusd": "\n3 755,00\n",
        }
        coin = url.rsplit("/", 1)[-1]
        if coin not in prices:
            return None
        tag = Mock()
        tag.get_text.return_value = prices[coin]
        return tag

    mock_get_classdata.side_effect = fake_tag

    df = extractor.get_rbc_crypto_rates()
    assert set(df["crypto"]) == {"BTC", "XAUT", "PAXG"}
    assert (df["source"] == "rbc").all()


def test_get_crypto_rates_order(extractor):
    binance_df = pd.DataFrame(
        [
            ("TON", "1.60 $", "binance"),
            ("PAXG", "3 755 $", "binance"),
            ("BTC", "50 000 $", "binance"),
            ("XAUT", "3 760 $", "binance"),
            ("SOL", "62.00 $", "binance"),
            ("ETH", "1 500 $", "binance"),
        ],
        columns=["crypto", "price", "source"],
    )
    empty_df = pd.DataFrame(columns=["crypto", "price", "source"])

    with (
        patch.object(extractor, "get_bybit_crypto_rates", return_value=empty_df),
        patch.object(extractor, "get_rbc_crypto_rates", return_value=empty_df),
        patch.object(extractor, "get_binance_crypto_rates", return_value=binance_df),
    ):
        df = extractor.get_crypto_rates()

    assert list(df["crypto"]) == ["BTC", "ETH", "SOL", "PAXG", "XAUT", "TON"]


def test_get_fiat_rates_order(extractor):
    cbr_df = pd.DataFrame(
        [
            ("TRY", "2.50 ₽", "cbr"),
            ("KZT", "5.10 ₽", "cbr"),
            ("AED", "25.00 ₽", "cbr"),
            ("EUR", "98.40 ₽", "cbr"),
            ("USD", "93.25 ₽", "cbr"),
            ("CNY", "13.00 ₽", "cbr"),
        ],
        columns=["code", "rate", "source"],
    )
    freedom_df = pd.DataFrame(
        [
            ("KGS", "1.1 ₽", "freedom"),
            ("TJS", "0.1 ₽", "freedom"),
            ("UZS", "155 ₽", "freedom"),
            ("USD", "85.7 ₽", "freedom"),
        ],
        columns=["code", "rate", "source"],
    )

    with (
        patch.object(extractor, "get_cbr_fiat_rates", return_value=cbr_df),
        patch.object(extractor, "get_freedom_fiat_rates", return_value=freedom_df),
    ):
        df = extractor.get_fiat_rates()

    assert list(df["code"][:3]) == ["USD", "EUR", "KZT"]
    assert set(df["code"][3:]) == {"AED", "CNY", "TRY"}
    assert set(df["code"]).isdisjoint({"KGS", "TJS", "UZS"})


def test_display_as_image_replaces_nan_with_empty_string():
    df = pd.DataFrame(
        {
            "crypto": ["BTC", "PAXG"],
            "binance": ["50 000 $", "3 755 $"],
            "bybit": ["50 001 $", np.nan],
            "rbc": [np.nan, None],
        }
    )

    with patch("matplotlib.axes.Axes.table") as mock_table:
        mock_table.return_value.get_celld.return_value = {}
        buf = display_as_image(df)

    assert buf.getvalue()
    cell_text = mock_table.call_args.kwargs["cellText"]
    assert cell_text[0].tolist() == ["BTC", "50 000 $", "50 001 $", ""]
    assert cell_text[1].tolist() == ["PAXG", "3 755 $", "", ""]


@patch("requests.get", side_effect=RuntimeError("network down"))
def test_crypto_and_fiat_sources_do_not_crash_on_failure(_mock_get, extractor):
    crypto_df = extractor.get_crypto_rates()
    assert list(crypto_df["crypto"]) == ["BTC", "ETH", "SOL", "PAXG", "XAUT", "TON"]
    assert list(crypto_df.columns) == ["crypto", "binance", "bybit", "rbc"]
    assert crypto_df[["binance", "bybit", "rbc"]].isna().all().all()
    assert display_as_image(crypto_df).getvalue()

    fiat_df = extractor.get_fiat_rates()
    assert list(fiat_df["code"][:3]) == ["USD", "EUR", "KZT"]
    assert list(fiat_df.columns) == ["code", "cbr", "freedom"]
    assert fiat_df[["cbr", "freedom"]].isna().all().all()
    assert display_as_image(fiat_df).getvalue()


def test_format_p2p_price(extractor):
    assert extractor.format_p2p_price(0.9365, "€") == "0.937 €"
    assert extractor.format_p2p_price(88.15, "₽") == "88.2 ₽"
    assert extractor.format_p2p_price(483.79, "₸") == "484 ₸"


def test_get_p2p_rates_structure_and_median(extractor):
    def fake_bybit(fiat, payment, amount="", limit=5):
        if fiat == "EUR":
            assert amount == "500"
            return [0.936, 0.937, 0.945, 0.946, 0.946]
        assert amount == ""
        return [479.0, 480.0, 480.0, 483.79, 484.0]

    def fake_htx(currency_id, payment, amount="", limit=5):
        assert amount == ""
        return [85.0, 85.4, 85.9, 86.0, 86.0]

    with (
        patch.object(extractor, "get_bybit_p2p_prices", side_effect=fake_bybit),
        patch.object(extractor, "get_htx_p2p_prices", side_effect=fake_htx),
    ):
        df = extractor.get_p2p_rates()

    assert list(df.columns) == ["pair", "filter", "top 5", "median"]
    assert len(df) == 3
    assert df.loc[0, "pair"] == "EUR / Wise (Bybit)"
    assert df.loc[0, "filter"] == "≥ 500 €"
    assert df.loc[0, "top 5"] == "0.936 €\n0.937 €\n0.945 €\n0.946 €\n0.946 €"
    assert df.loc[0, "median"] == "0.945 €"
    assert df.loc[1, "pair"] == "RUB / T-Bank (HTX)"
    assert df.loc[1, "filter"] == "all"
    assert df.loc[1, "median"] == "85.9 ₽"
    assert df.loc[2, "pair"] == "KZT / Freedom (Bybit)"
    assert df.loc[2, "filter"] == "all"
    assert df.loc[2, "median"] == "480 ₸"
    assert display_as_image(df).getvalue()


@patch("requests.post", side_effect=RuntimeError("bybit down"))
@patch("requests.get", side_effect=RuntimeError("htx down"))
def test_get_p2p_rates_does_not_crash_on_failure(_mock_get, _mock_post, extractor):
    df = extractor.get_p2p_rates()
    assert len(df) == 3
    assert df[["top 5", "median"]].isna().all().all()
    assert display_as_image(df).getvalue()


@patch("requests.get")
def test_get_btc_history_and_charts_all_periods(mock_get, extractor):
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = [
        [1764115200000 + i * 86400000, "0", "0", "0", str(50000 + i * 100)] for i in range(30)
    ]

    for period in ("14d", "30d", "1y"):
        df = extractor.get_btc_history(period=period)
        assert not df.empty
        assert list(df.columns) == ["date", "price"]
        assert display_btc_chart(df, period=period).getvalue()


@patch("requests.get")
def test_get_btc_all_time_and_halving_chart(mock_get, extractor):
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = {
        "values": [
            {"x": 1325376000, "y": 5.0},
            {"x": 1467936000, "y": 650.0},
            {"x": 1589155200, "y": 8700.0},
            {"x": 1713571200, "y": 64000.0},
            {"x": 1765238400, "y": 50000.0},
        ]
    }

    df = extractor.get_btc_history(period="all")
    assert len(df) == 5
    assert display_btc_chart(df, period="all").getvalue()


@patch("requests.get")
def test_get_dxy_history_and_chart(mock_get, extractor):
    base_ts = 1764115200
    mock_get.return_value = Mock(status_code=200)
    mock_get.return_value.json.return_value = {
        "chart": {
            "result": [
                {
                    "timestamp": [base_ts + i * 86400 for i in range(25)],
                    "indicators": {"quote": [{"close": [103.5 + i * 0.08 for i in range(25)]}]},
                }
            ]
        }
    }

    df = extractor.get_dxy_history(days=30)
    assert len(df) == 25
    assert list(df.columns) == ["date", "price"]
    assert display_dxy_chart(df).getvalue()


@patch("requests.get", side_effect=RuntimeError("all down"))
def test_get_btc_and_dxy_failure_render_fallback_charts(_mock_get, extractor):
    btc_df = extractor.get_btc_history(period="all")
    assert btc_df.empty
    assert display_btc_chart(btc_df, period="all").getvalue()

    dxy_df = extractor.get_dxy_history(days=30)
    assert dxy_df.empty
    assert display_dxy_chart(dxy_df).getvalue()


def test_display_as_image_equal_width_cols():
    df = pd.DataFrame(
        {
            "code": ["USD", "EUR"],
            "cbr": ["82.8 ₽", "89.8 ₽"],
            "freedom": ["85.7 ₽", "93.1 ₽"],
        }
    )

    from matplotlib.axes import Axes

    recorded_tables = []
    real_table = Axes.table

    def spy_table(self, *args, **kwargs):
        tbl = real_table(self, *args, **kwargs)
        recorded_tables.append(tbl)
        return tbl

    with patch.object(Axes, "table", spy_table):
        buf = display_as_image(df, equal_width_cols=["cbr", "freedom"])

    assert buf.getvalue()
    cells = recorded_tables[0].get_celld()
    assert cells[(0, 1)].get_width() == pytest.approx(cells[(0, 2)].get_width())
    assert cells[(1, 1)].get_width() == pytest.approx(cells[(1, 2)].get_width())




