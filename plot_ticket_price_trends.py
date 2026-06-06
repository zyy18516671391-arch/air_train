from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


SOURCE_FILE = Path("票价表.xlsx")
OUTPUT_DIR = Path("output") / "票价波动图"
OD_COLORS = {
    "长沙——上海": "#2563eb",
    "上海——贵阳": "#16a34a",
}


def configure_matplotlib():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 120


def find_source_file():
    if SOURCE_FILE.exists():
        return SOURCE_FILE

    candidates = [
        path
        for path in Path(".").glob("*.xlsx")
        if not path.name.startswith("~$") and path.stat().st_size == 9178
    ]
    if not candidates:
        raise FileNotFoundError("未找到票价表.xlsx")
    return candidates[0]


def load_ticket_prices(path):
    raw = pd.read_excel(path, sheet_name=0)
    lead_columns = list(raw.columns[3:13])
    lead_days = list(range(10, 0, -1))

    base = pd.DataFrame(
        {
            "出发日期": raw.iloc[:, 0],
            "OD": raw.iloc[:, 1],
            "方式": raw.iloc[:, 2],
        }
    )
    base[["出发日期", "OD"]] = base[["出发日期", "OD"]].ffill()

    rows = []
    for row_idx, row in base.iterrows():
        departure_date = pd.to_datetime(row["出发日期"])
        for advance_days, column in zip(lead_days, lead_columns):
            purchase_date = departure_date - pd.Timedelta(days=advance_days)
            rows.append(
                {
                    "出发日期": departure_date,
                    "购票日期": purchase_date,
                    "提前天数": advance_days,
                    "OD": row["OD"],
                    "方式": row["方式"],
                    "票价": raw.loc[row_idx, column],
                }
            )

    long_df = pd.DataFrame(rows)
    return long_df[long_df["方式"] == "飞机"].copy()


def style_axis(ax):
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.grid(True, axis="x", color="#f3f4f6", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#d1d5db")
    ax.spines["bottom"].set_color("#d1d5db")
    ax.tick_params(axis="both", colors="#4b5563")


def plot_lines(data, x_col, title, xlabel, output_path):
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=300)

    for od, od_data in data.groupby("OD", sort=False):
        od_data = od_data.sort_values(x_col)
        ax.plot(
            od_data[x_col],
            od_data["票价"],
            marker="o",
            linewidth=2.4,
            markersize=5,
            color=OD_COLORS.get(od, None),
            label=od,
        )

    ax.set_title(title, fontsize=16, fontweight="bold", pad=16)
    ax.set_xlabel(xlabel, fontsize=12)
    ax.set_ylabel("飞机票价（元）", fontsize=12)
    ax.legend(frameon=False, loc="best", fontsize=11)
    style_axis(ax)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    fig.autofmt_xdate(rotation=30, ha="right")
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def plot_by_departure_date(air_df):
    count = 0
    for departure_date, date_data in air_df.groupby("出发日期"):
        date_text = departure_date.strftime("%Y-%m-%d")
        output_path = OUTPUT_DIR / f"出发日_{date_text}_购票日期波动.png"
        plot_lines(
            date_data,
            "购票日期",
            f"{date_text} 出发航班票价随购票日期变化",
            "购票日期",
            output_path,
        )
        count += 1
    return count


def plot_by_purchase_date(air_df):
    count = 0
    for purchase_date, date_data in air_df.groupby("购票日期"):
        date_text = purchase_date.strftime("%Y-%m-%d")
        output_path = OUTPUT_DIR / f"购票日_{date_text}_不同出发日期票价.png"
        plot_lines(
            date_data,
            "出发日期",
            f"{date_text} 购票时不同出发日期航班票价变化",
            "出发日期",
            output_path,
        )
        count += 1
    return count


def main():
    configure_matplotlib()
    source = find_source_file()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    air_df = load_ticket_prices(source)
    departure_count = plot_by_departure_date(air_df)
    purchase_count = plot_by_purchase_date(air_df)

    print(f"数据源: {source}")
    print(f"出发日期波动图: {departure_count} 张")
    print(f"购票日期对比图: {purchase_count} 张")
    print(f"输出目录: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
