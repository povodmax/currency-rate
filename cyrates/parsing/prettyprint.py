from io import BytesIO

import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

matplotlib.use("Agg")


def display_as_image(df: pd.DataFrame) -> BytesIO:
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

    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0.2)
    buffer.seek(0)
    plt.close(fig)

    return buffer


def display_btc_chart(df: pd.DataFrame) -> BytesIO:
    """Render a 14-day daily BTC/USDT line chart as PNG."""
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=200)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#fafafa")

    if df.empty:
        ax.axis("off")
        ax.text(0.5, 0.5, "BTC data unavailable", ha="center", va="center", fontsize=14, color="#555555")
    else:
        dates = df["date"].tolist()
        prices = df["price"].astype(float).tolist()
        x = list(range(len(dates)))

        line_color = "#f7931a"
        ax.plot(x, prices, color=line_color, linewidth=2.2, marker="o", markersize=5, zorder=3)
        ax.fill_between(x, prices, min(prices) * 0.995, color=line_color, alpha=0.12, zorder=2)

        y_min, y_max = min(prices), max(prices)
        y_span = (y_max - y_min) or (y_max * 0.05) or 1.0
        ax.set_ylim(y_min - y_span * 0.18, y_max + y_span * 0.22)

        for idx, price in enumerate(prices):
            label = f"{round(price):,}".replace(",", " ")
            offset_y = 7 if idx % 2 == 0 else -13
            va = "bottom" if offset_y > 0 else "top"
            ax.annotate(
                label,
                (idx, price),
                textcoords="offset points",
                xytext=(0, offset_y),
                ha="center",
                va=va,
                fontsize=7.5,
                color="#333333",
            )

        ax.set_xticks(x)
        ax.set_xticklabels(dates, rotation=35, ha="right", fontsize=8.5)
        ax.yaxis.set_major_formatter(
            mticker.FuncFormatter(lambda val, _: f"{int(round(val)):,}".replace(",", " ") + " $")
        )
        ax.tick_params(axis="y", labelsize=8.5)
        ax.grid(True, linestyle="--", alpha=0.35, zorder=1)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        first_price, last_price = prices[0], prices[-1]
        pct = ((last_price - first_price) / first_price * 100) if first_price else 0.0
        sign = "+" if pct >= 0 else ""
        last_fmt = f"{round(last_price):,}".replace(",", " ")
        ax.set_title(
            f"BTC / USDT ({len(dates)}d)   |   {last_fmt} $ ({sign}{pct:.1f}%)",
            fontsize=11.5,
            fontweight="bold",
            pad=12,
        )

    fig.tight_layout()
    buffer = BytesIO()
    plt.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0.15)
    buffer.seek(0)
    plt.close(fig)
    return buffer


def pretty_print(df: pd.DataFrame, as_what: str) -> BytesIO | str | None:
    """Parameter as_what can be:
    - "text"
    - "image"
    - "btc_chart"
    - "markdown"
    - "csv"
    """
    if as_what == "text":
        return df.to_string(index=False)
    elif as_what == "image":
        return display_as_image(df)
    elif as_what == "btc_chart":
        return display_btc_chart(df)
    else:
        return None
