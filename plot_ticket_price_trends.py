from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


SOURCE_FILE = Path("票价表.xlsx")
OUTPUT_DIR = Path("output") / "票价波动图"
ANALYSIS_FILE = OUTPUT_DIR / "票价波动规律分析.txt"
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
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


def weekday_label(date_value):
    date_value = pd.to_datetime(date_value)
    return WEEKDAYS[date_value.weekday()]


def date_tick_label(date_value):
    date_value = pd.to_datetime(date_value)
    return f"{date_value:%m-%d}\n{weekday_label(date_value)}"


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
    effective_mean_col = raw.columns[13]
    simple_mean_col = raw.columns[14]

    base = pd.DataFrame(
        {
            "出发日期": raw.iloc[:, 0],
            "OD": raw.iloc[:, 1],
            "方式": raw.iloc[:, 2],
        }
    )
    base[["出发日期", "OD"]] = base[["出发日期", "OD"]].ffill()

    rows = []
    summary_rows = []
    for row_idx, row in base.iterrows():
        departure_date = pd.to_datetime(row["出发日期"])
        lead_prices = raw.loc[row_idx, lead_columns]
        simple_mean = float(raw.loc[row_idx, simple_mean_col])
        effective_mean = float(raw.loc[row_idx, effective_mean_col])
        summary_rows.append(
            {
                "出发日期": departure_date,
                "出发周几": weekday_label(departure_date),
                "OD": row["OD"],
                "方式": row["方式"],
                "全10天简单均价": simple_mean,
                "前10至前4天有效窗口均价": effective_mean,
                "均价差_有效窗口减简单": effective_mean - simple_mean,
                "十天最低价": float(lead_prices.min()),
                "十天最高价": float(lead_prices.max()),
                "十天标准差": float(lead_prices.std()),
            }
        )
        for advance_days, column in zip(lead_days, lead_columns):
            purchase_date = departure_date - pd.Timedelta(days=advance_days)
            rows.append(
                {
                    "出发日期": departure_date,
                    "出发周几": weekday_label(departure_date),
                    "购票日期": purchase_date,
                    "购票周几": weekday_label(purchase_date),
                    "提前天数": advance_days,
                    "OD": row["OD"],
                    "方式": row["方式"],
                    "票价": raw.loc[row_idx, column],
                }
            )

    long_df = pd.DataFrame(rows)
    summary_df = pd.DataFrame(summary_rows)
    return (
        long_df[long_df["方式"] == "飞机"].copy(),
        summary_df[summary_df["方式"] == "飞机"].copy(),
    )


def clean_output_dir():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for path in OUTPUT_DIR.glob("*.png"):
        path.unlink()
    if ANALYSIS_FILE.exists():
        ANALYSIS_FILE.unlink()


def style_axis(ax):
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.grid(True, axis="x", color="#f3f4f6", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#d1d5db")
    ax.spines["bottom"].set_color("#d1d5db")
    ax.tick_params(axis="both", colors="#4b5563")


def set_date_ticks(ax, dates):
    dates = [pd.to_datetime(value) for value in sorted(pd.unique(dates))]
    ax.set_xticks(dates)
    ax.set_xticklabels([date_tick_label(value) for value in dates], rotation=0)


def plot_departure_date_lines(air_df):
    count = 0
    for departure_date, date_data in air_df.groupby("出发日期"):
        departure_date = pd.to_datetime(departure_date)
        date_text = departure_date.strftime("%Y-%m-%d")
        weekday = weekday_label(departure_date)
        output_path = OUTPUT_DIR / f"出发日_{date_text}_{weekday}_购票日期波动.png"

        fig, ax = plt.subplots(figsize=(10, 5.5), dpi=300)
        for od, od_data in date_data.groupby("OD", sort=False):
            od_data = od_data.sort_values("购票日期")
            ax.plot(
                od_data["购票日期"],
                od_data["票价"],
                marker="o",
                linewidth=2.4,
                markersize=5,
                color=OD_COLORS.get(od, None),
                label=od,
            )

        ax.set_title(f"{date_text}（{weekday}）出发航班票价随购票日期变化", fontsize=16, fontweight="bold", pad=16)
        ax.set_xlabel("购票日期", fontsize=12)
        ax.set_ylabel("飞机票价（元）", fontsize=12)
        ax.legend(frameon=False, loc="best", fontsize=11)
        style_axis(ax)
        set_date_ticks(ax, date_data["购票日期"])
        fig.tight_layout()
        fig.savefig(output_path, bbox_inches="tight")
        plt.close(fig)
        count += 1
    return count


def plot_departure_mean_line(summary_df):
    mean_df = summary_df.sort_values("出发日期")
    output_path = OUTPUT_DIR / "各出发日_飞机票价均值变化.png"

    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=300)
    for od, od_data in mean_df.groupby("OD", sort=False):
        od_data = od_data.sort_values("出发日期")
        ax.plot(
            od_data["出发日期"],
            od_data["全10天简单均价"],
            marker="o",
            linewidth=2.4,
            markersize=5,
            color=OD_COLORS.get(od, None),
            label=f"{od} 全10天简单均价",
        )
        ax.plot(
            od_data["出发日期"],
            od_data["前10至前4天有效窗口均价"],
            marker="s",
            linestyle="--",
            linewidth=2.0,
            markersize=4.5,
            color=OD_COLORS.get(od, None),
            alpha=0.75,
            label=f"{od} 有效窗口均价",
        )

    ax.set_title("各出发日飞机票价均价口径对比", fontsize=16, fontweight="bold", pad=16)
    ax.set_xlabel("出发日期", fontsize=12)
    ax.set_ylabel("飞机票价均价（元）", fontsize=12)
    ax.legend(frameon=False, loc="best", fontsize=9)
    style_axis(ax)
    set_date_ticks(ax, mean_df["出发日期"])
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return output_path


def money(value):
    return f"{value:.1f} 元"


def write_analysis_text(air_df, summary_df):
    od_summary = air_df.groupby("OD")["票价"].agg(["mean", "min", "max", "std"]).reset_index()
    daily_mean = summary_df.sort_values("出发日期")
    mean_summary = (
        summary_df.groupby("OD")[
            ["全10天简单均价", "前10至前4天有效窗口均价", "均价差_有效窗口减简单"]
        ]
        .mean()
        .reset_index()
    )
    advance_pivot = air_df.pivot_table(
        index=["出发日期", "出发周几", "OD"],
        columns="提前天数",
        values="票价",
        aggfunc="first",
    ).reset_index()
    advance_pivot["前1天较前10天变化"] = advance_pivot[1] - advance_pivot[10]

    lines = [
        "票价波动规律分析",
        "",
        "一、数据口径",
        "本部分基于票价表.xlsx中的飞机票价数据展开分析。表中票价已包含机建燃油费，因此可视为旅客购买机票时面对的实际支付价格口径。数据覆盖长沙—上海、上海—贵阳两个OD对，出发日期为2026年6月1日至2026年6月7日，购票日期由“出发日期-提前天数”换算得到。",
        "本文区分两个均价口径：全10天简单均价指前10天至前1天全部票价的简单平均；前10至前4天有效窗口均价指剔除临近出发前3天后、用于后续预测基准的均价口径。十天逐日票价序列仍用于观察波动和提前购票规律。",
        "",
        "二、总体波动特征（基于十天逐日票价序列）",
    ]

    for _, row in od_summary.iterrows():
        lines.append(
            f"{row['OD']}航线十天逐日票价序列的全样本均值为{money(row['mean'])}，"
            f"最低为{money(row['min'])}，最高为{money(row['max'])}，"
            f"标准差为{money(row['std'])}。"
        )

    higher_vol_od = od_summary.sort_values("std", ascending=False).iloc[0]
    lines.extend(
        [
            f"从标准差看，{higher_vol_od['OD']}的航空票价波动更为显著，说明该OD上的航空价格动态调整程度更高。",
            "",
            "三、出发日期与周几特征",
        ]
    )

    for _, row in mean_summary.iterrows():
        lines.append(
            f"{row['OD']}全10天简单均价平均为{money(row['全10天简单均价'])}，"
            f"前10至前4天有效窗口均价平均为{money(row['前10至前4天有效窗口均价'])}，"
            f"有效窗口均价相对全10天简单均价平均差异为{money(row['均价差_有效窗口减简单'])}。"
        )

    for od, od_data in daily_mean.groupby("OD", sort=False):
        high_simple = od_data.loc[od_data["全10天简单均价"].idxmax()]
        low_simple = od_data.loc[od_data["全10天简单均价"].idxmin()]
        high_effective = od_data.loc[od_data["前10至前4天有效窗口均价"].idxmax()]
        low_effective = od_data.loc[od_data["前10至前4天有效窗口均价"].idxmin()]
        lines.append(
            f"{od}按全10天简单均价看，{high_simple['出发日期']:%Y-%m-%d}（{high_simple['出发周几']}）最高，"
            f"为{money(high_simple['全10天简单均价'])}；{low_simple['出发日期']:%Y-%m-%d}（{low_simple['出发周几']}）最低，"
            f"为{money(low_simple['全10天简单均价'])}。按前10至前4天有效窗口均价看，"
            f"{high_effective['出发日期']:%Y-%m-%d}（{high_effective['出发周几']}）最高，为{money(high_effective['前10至前4天有效窗口均价'])}；"
            f"{low_effective['出发日期']:%Y-%m-%d}（{low_effective['出发周几']}）最低，为{money(low_effective['前10至前4天有效窗口均价'])}。"
        )

    lines.extend(
        [
            "从各出发日均价曲线看，全10天简单均价更容易受到临近出发前1至前3天价格上浮影响；前10至前4天有效窗口均价更适合作为样本外预测输入，能减少临近出发动态涨价对基准票价的扰动。",
            "",
            "四、提前购票规律（基于十天逐日票价序列）",
        ]
    )

    for od, od_data in advance_pivot.groupby("OD", sort=False):
        avg_change = od_data["前1天较前10天变化"].mean()
        max_change = od_data.loc[od_data["前1天较前10天变化"].idxmax()]
        lines.append(
            f"{od}前1天购票价相对前10天平均变化{money(avg_change)}。"
            f"其中最大涨幅出现在{max_change['出发日期']:%Y-%m-%d}（{max_change['出发周几']}）出发日，"
            f"前1天较前10天上涨{money(max_change['前1天较前10天变化'])}。"
        )

    lines.extend(
        [
            "整体上，越临近出发日期，航空票价越容易出现明显上浮，尤其在前1天和前2天附近更为突出。这说明航空票价具有明显的动态定价特征，旅客实际面对的价格并非固定不变，而是受到购票时点和出发日期共同影响。",
            "",
            "五、OD差异与论文启示",
            "长沙—上海航线十天逐日票价波动幅度更大，说明该OD在价格层面的竞争和需求波动更明显；上海—贵阳航线整体票价水平较高，但部分日期波动相对平缓。由于高铁票价在原表中基本稳定，航空侧的动态票价波动与高铁侧的稳定票价形成对照。",
            "因此，在论文后续票价敏感性分析中，可将民航票价变化作为重要情景变量；而用于6月预测的基准票价应采用前10至前4天有效窗口均价，避免全10天简单均价受到临近出发前短期涨价的过度影响。对于高铁，由于票价调整空间较小，更适合结合高铁提速或旅行时间缩短情景进行分析。",
            "",
            "六、可用于论文的表述",
            "票价表明，航空票价随购票日期和出发日期呈现明显波动，而高铁票价相对稳定。全10天简单均价反映旅客在完整提前购票窗口内可能面对的平均价格，前10至前4天有效窗口均价则更适合作为预测和情景分析的基准输入。航空票价在临近出发前通常出现上升，且周五及周末相关出发日期价格波动更为显著。这说明在空铁竞争中，民航并非以固定票价参与竞争，而是通过动态定价调整市场响应；高铁则更多体现为稳定价格和时间服务质量的竞争。因此，后续敏感性分析应重点考察民航票价变化及高铁提速对市场分担率的影响。",
        ]
    )

    ANALYSIS_FILE.write_text("\n".join(lines), encoding="utf-8")
    return ANALYSIS_FILE


def main():
    configure_matplotlib()
    source = find_source_file()
    clean_output_dir()

    air_df, summary_df = load_ticket_prices(source)
    departure_count = plot_departure_date_lines(air_df)
    mean_path = plot_departure_mean_line(summary_df)
    analysis_path = write_analysis_text(air_df, summary_df)

    print(f"数据源: {source}")
    print(f"出发日期波动图: {departure_count} 张")
    print(f"均值图: {mean_path}")
    print(f"分析文本: {analysis_path}")
    print(f"输出目录: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
