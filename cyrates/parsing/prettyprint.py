from datetime import UTC, datetime
from io import BytesIO

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

matplotlib.use("Agg")

BTC_HALVINGS = [
    (datetime(2012, 11, 28, tzinfo=UTC), "H1\n11.2012"),
    (datetime(2016, 7, 9, tzinfo=UTC), "H2\n07.2016"),
    (datetime(2020, 5, 11, tzinfo=UTC), "H3\n05.2020"),
    (datetime(2024, 4, 20, tzinfo=UTC), "H4\n04.2024"),
]


def _fmt_usd(val: float) -> str:
    if val >= 100:
        return f"{round(val):,}".replace(",", " ") + " $"
    return f"{val:.1f} $"


def _fmt_usd_short(val: float) -> str:
    if val >= 100:
        return f"{round(val):,}".replace(",", " ")
    return f"{val:.1f}"


def display_as_image(df: pd.DataFrame, equal_width_cols: list[str] | None = None) -> BytesIO:
    fig, ax = plt.subplots(figsize=(1, 1), dpi=300)
    ax.axis("tight")
    ax.axis("off")

    cell_text = df.astype(object).where(pd.notna(df), "").values

    table = ax.table(
        cellText=cell_text,
        colLabels=df.columns,
        loc="center",
        cellLoc="right",
    )

    cells = table.get_celld()
    row_line_counts: dict[int, int] = {}
    for (row, col), cell in cells.items():
        cell.set_edgecolor("black")  # black borders
        if row == 0:  # only 1st row - headlines
            cell.set_text_props(weight="bold", color="black")  # bold text
            cell.set_facecolor("#d9edf7")  # light-blue background
        else:
            lines = str(cell.get_text().get_text()).count("\n") + 1
            row_line_counts[row] = max(row_line_counts.get(row, 1), lines)

    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.auto_set_column_width(col=list(range(len(df.columns))))

    for (row, _col), cell in cells.items():
        if row > 0 and row_line_counts.get(row, 1) > 1:
            cell.set_height(cell.get_height() * (row_line_counts[row] * 0.95))

    if equal_width_cols:
        col_indices = [list(df.columns).index(c) for c in equal_width_cols if c in df.columns]
        if len(col_indices) > 1:
            fig.canvas.draw()
            table._autoColumns = []
            max_width = max(cell.get_width() for (_row, col), cell in cells.items() if col in col_indices)
            for (_row, col), cell in cells.items():
                if col in col_indices:
                    cell.set_width(max_width)

    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0.2)
    buffer.seek(0)
    plt.close(fig)

    return buffer


def _save_fig(fig) -> BytesIO:
    fig.tight_layout()
    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0.15)
    buffer.seek(0)
    plt.close(fig)
    return buffer


def display_btc_chart(df: pd.DataFrame, period: str = "14d") -> BytesIO:
    """Render BTC chart for period: '14d', '30d', '1y', or 'all' (with halving lines)."""
    fig, ax = plt.subplots(figsize=(8.5, 4.7), dpi=200)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#fafafa")

    if df.empty:
        ax.axis("off")
        ax.text(0.5, 0.5, "BTC data unavailable", ha="center", va="center", fontsize=14, color="#555555")
        return _save_fig(fig)

    dates = pd.to_datetime(df["date"], utc=True)
    prices = df["price"].astype(float).tolist()
    line_color = "#f7931a"
    first_price, last_price = prices[0], prices[-1]
    pct = ((last_price - first_price) / first_price * 100) if first_price else 0.0
    sign = "+" if pct >= 0 else ""

    if period == "14d":
        x = list(range(len(dates)))
        date_labels = [d.strftime("%d.%m") for d in dates]
        ax.plot(x, prices, color=line_color, linewidth=2.2, marker="o", markersize=5, zorder=3)
        ax.fill_between(x, prices, min(prices) * 0.995, color=line_color, alpha=0.12, zorder=2)

        y_min, y_max = min(prices), max(prices)
        y_span = (y_max - y_min) or (y_max * 0.05) or 1.0
        ax.set_ylim(y_min - y_span * 0.18, y_max + y_span * 0.22)

        for idx, price in enumerate(prices):
            offset_y = 7 if idx % 2 == 0 else -13
            va = "bottom" if offset_y > 0 else "top"
            ax.annotate(
                _fmt_usd_short(price),
                (idx, price),
                textcoords="offset points",
                xytext=(0, offset_y),
                ha="center",
                va=va,
                fontsize=7.5,
                color="#333333",
            )

        ax.set_xticks(x)
        ax.set_xticklabels(date_labels, rotation=35, ha="right", fontsize=8.5)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda val, _: _fmt_usd(val)))
        ax.set_title(
            f"BTC / USDT (14d)   |   {_fmt_usd(last_price)} ({sign}{pct:.1f}%)",
            fontsize=11.5,
            fontweight="bold",
            pad=12,
        )
    elif period == "all":
        ax.plot(dates, prices, color=line_color, linewidth=1.8, zorder=3)
        ax.fill_between(dates, prices, min(prices), color=line_color, alpha=0.10, zorder=2)
        ax.set_yscale("log")

        y_min, y_max = min(prices), max(prices)
        ax.set_ylim(max(0.8, y_min * 0.7), y_max * 3.6)

        min_date, max_date = dates.iloc[0], dates.iloc[-1]
        for h_date, h_label in BTC_HALVINGS:
            if min_date <= h_date <= max_date:
                ax.axvline(h_date, color="#7c3aed", linestyle="--", linewidth=1.2, alpha=0.75, zorder=2)
                ax.annotate(
                    h_label,
                    xy=(h_date, y_max * 3.15),
                    ha="center",
                    va="top",
                    fontsize=7.5,
                    fontweight="bold",
                    color="#6d28d9",
                    bbox={"boxstyle": "round,pad=0.2", "facecolor": "#f5f3ff", "edgecolor": "#c4b5fd", "alpha": 0.9},
                )

        max_idx = max(range(len(prices)), key=lambda i: prices[i])
        ax.scatter([dates.iloc[max_idx]], [prices[max_idx]], color="#16a34a", s=35, zorder=4)
        ax.annotate(
            f"ATH {_fmt_usd(prices[max_idx])}",
            xy=(dates.iloc[max_idx], prices[max_idx]),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=8,
            fontweight="bold",
            color="#15803d",
        )

        ax.axhline(last_price, color=line_color, linestyle=":", linewidth=1.1, alpha=0.65, zorder=2)
        ax.scatter([dates.iloc[-1]], [last_price], color=line_color, s=45, zorder=5)
        ax.annotate(
            _fmt_usd(last_price),
            xy=(dates.iloc[-1], last_price),
            textcoords="offset points",
            xytext=(6, 0),
            ha="left",
            va="center",
            fontsize=8.5,
            fontweight="bold",
            color="white",
            bbox={"boxstyle": "round,pad=0.28", "facecolor": line_color, "edgecolor": "none"},
        )
        ax.set_xlim(min_date, max_date + pd.Timedelta(days=760))

        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.yaxis.set_major_formatter(
            mticker.FuncFormatter(lambda val, _: f"{int(round(val)):,}".replace(",", " ") + " $" if val >= 1 else "")
        )
        ax.yaxis.set_minor_formatter(mticker.NullFormatter())
        ax.set_title(
            f"BTC / USD (All time, log)   |   Now: {_fmt_usd(last_price)}",
            fontsize=11.5,
            fontweight="bold",
            pad=12,
        )
    else:
        marker = "o" if period == "30d" else None
        markersize = 3.5 if period == "30d" else 0
        ax.plot(dates, prices, color=line_color, linewidth=2.0, marker=marker, markersize=markersize, zorder=3)
        ax.fill_between(dates, prices, min(prices) * 0.995, color=line_color, alpha=0.12, zorder=2)

        y_min, y_max = min(prices), max(prices)
        y_span = (y_max - y_min) or (y_max * 0.05) or 1.0
        ax.set_ylim(y_min - y_span * 0.18, y_max + y_span * 0.20)

        max_idx = max(range(len(prices)), key=lambda i: prices[i])
        min_idx = min(range(len(prices)), key=lambda i: prices[i])
        max_ha = "left" if max_idx < len(prices) * 0.15 else "center"
        min_ha = "left" if min_idx < len(prices) * 0.15 else "center"
        ax.scatter([dates.iloc[max_idx]], [prices[max_idx]], color="#16a34a", s=38, zorder=4)
        ax.annotate(
            f"Max {_fmt_usd(prices[max_idx])}",
            xy=(dates.iloc[max_idx], prices[max_idx]),
            textcoords="offset points",
            xytext=(0, 8),
            ha=max_ha,
            fontsize=8,
            fontweight="bold",
            color="#15803d",
        )
        ax.scatter([dates.iloc[min_idx]], [prices[min_idx]], color="#dc2626", s=38, zorder=4)
        ax.annotate(
            f"Min {_fmt_usd(prices[min_idx])}",
            xy=(dates.iloc[min_idx], prices[min_idx]),
            textcoords="offset points",
            xytext=(0, -14),
            ha=min_ha,
            fontsize=8,
            fontweight="bold",
            color="#b91c1c",
        )

        ax.axhline(last_price, color=line_color, linestyle="--", linewidth=1.1, alpha=0.55, zorder=2)
        ax.scatter([dates.iloc[-1]], [last_price], color=line_color, s=50, zorder=5)
        ax.annotate(
            _fmt_usd(last_price),
            xy=(dates.iloc[-1], last_price),
            textcoords="offset points",
            xytext=(6, 0),
            ha="left",
            va="center",
            fontsize=8.5,
            fontweight="bold",
            color="white",
            bbox={"boxstyle": "round,pad=0.28", "facecolor": line_color, "edgecolor": "none"},
        )
        right_pad = pd.Timedelta(days=4 if period == "30d" else 42)
        ax.set_xlim(dates.iloc[0], dates.iloc[-1] + right_pad)

        if period == "30d":
            ax.xaxis.set_major_locator(mdates.DayLocator(interval=4))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
        else:
            ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m.%y"))
        plt.setp(ax.get_xticklabels(), rotation=35, ha="right", fontsize=8.5)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda val, _: _fmt_usd(val)))
        period_label = "30d" if period == "30d" else "1y"
        ax.set_title(
            f"BTC / USDT ({period_label})   |   {_fmt_usd(last_price)} ({sign}{pct:.1f}%)",
            fontsize=11.5,
            fontweight="bold",
            pad=12,
        )

    ax.tick_params(axis="y", labelsize=8.5)
    ax.grid(True, linestyle="--", alpha=0.35, zorder=1)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _save_fig(fig)


def display_dxy_chart(df: pd.DataFrame) -> BytesIO:
    """Render 30-day DXY chart with highlighted current value."""
    fig, ax = plt.subplots(figsize=(8.5, 4.7), dpi=200)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#fafafa")

    if df.empty:
        ax.axis("off")
        ax.text(0.5, 0.5, "DXY data unavailable", ha="center", va="center", fontsize=14, color="#555555")
        return _save_fig(fig)

    dates = pd.to_datetime(df["date"], utc=True)
    prices = df["price"].astype(float).tolist()
    x = list(range(len(prices)))
    date_labels = [d.strftime("%d.%m") for d in dates]

    line_color = "#2563eb"
    y_min, y_max = min(prices), max(prices)
    y_span = (y_max - y_min) or 1.0

    ax.plot(x, prices, color=line_color, linewidth=2.2, marker="o", markersize=4, zorder=3)
    ax.fill_between(x, prices, y_min - y_span * 0.15, color=line_color, alpha=0.10, zorder=2)
    ax.set_ylim(y_min - y_span * 0.22, y_max + y_span * 0.24)

    max_idx = max(range(len(prices)), key=lambda i: prices[i])
    min_idx = min(range(len(prices)), key=lambda i: prices[i])
    max_ha = "left" if max_idx < len(prices) * 0.15 else "center"
    min_ha = "left" if min_idx < len(prices) * 0.15 else "center"
    if max_idx != len(prices) - 1:
        ax.scatter([max_idx], [prices[max_idx]], color="#16a34a", s=38, zorder=4)
        ax.annotate(
            f"Max {prices[max_idx]:.2f}",
            xy=(max_idx, prices[max_idx]),
            textcoords="offset points",
            xytext=(0, 8),
            ha=max_ha,
            fontsize=8,
            fontweight="bold",
            color="#15803d",
        )
    if min_idx != len(prices) - 1:
        ax.scatter([min_idx], [prices[min_idx]], color="#dc2626", s=38, zorder=4)
        ax.annotate(
            f"Min {prices[min_idx]:.2f}",
            xy=(min_idx, prices[min_idx]),
            textcoords="offset points",
            xytext=(0, -14),
            ha=min_ha,
            fontsize=8,
            fontweight="bold",
            color="#b91c1c",
        )

    last_x, last_price = x[-1], prices[-1]
    ax.axhline(last_price, color=line_color, linestyle="--", linewidth=1.2, alpha=0.55, zorder=2)
    ax.scatter([last_x], [last_price], color=line_color, s=160, alpha=0.25, zorder=4)
    ax.scatter([last_x], [last_price], color=line_color, s=55, edgecolor="white", linewidth=1.2, zorder=5)
    ax.annotate(
        f"Now: {last_price:.2f}",
        xy=(last_x, last_price),
        textcoords="offset points",
        xytext=(8, 0),
        ha="left",
        va="center",
        fontsize=9,
        fontweight="bold",
        color="white",
        bbox={"boxstyle": "round,pad=0.32", "facecolor": line_color, "edgecolor": "none"},
    )
    ax.set_xlim(-0.5, last_x + max(2.8, len(prices) * 0.16))

    step = max(1, len(x) // 10)
    tick_indices = list(range(0, len(x), step))
    if tick_indices[-1] != last_x:
        tick_indices.append(last_x)
    ax.set_xticks(tick_indices)
    ax.set_xticklabels([date_labels[i] for i in tick_indices], rotation=35, ha="right", fontsize=8.5)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda val, _: f"{val:.2f}"))
    ax.tick_params(axis="y", labelsize=8.5)
    ax.grid(True, linestyle="--", alpha=0.35, zorder=1)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    first_price = prices[0]
    diff = last_price - first_price
    pct = (diff / first_price * 100) if first_price else 0.0
    sign = "+" if diff >= 0 else ""
    ax.set_title(
        f"DXY — US Dollar Index (30d)   |   Now: {last_price:.2f} ({sign}{diff:.2f} / {sign}{pct:.1f}%)",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    return _save_fig(fig)


def pretty_print(
    df: pd.DataFrame,
    as_what: str,
    equal_width_cols: list[str] | None = None,
) -> BytesIO | str | None:
    """Parameter as_what can be:
    - "text"
    - "image"
    - "btc_chart"
    - "dxy_chart"
    - "markdown"
    - "csv"
    """
    if as_what == "text":
        return df.to_string(index=False)
    elif as_what == "image":
        return display_as_image(df, equal_width_cols=equal_width_cols)
    elif as_what == "btc_chart":
        return display_btc_chart(df)
    elif as_what == "dxy_chart":
        return display_dxy_chart(df)
    else:
        return None
