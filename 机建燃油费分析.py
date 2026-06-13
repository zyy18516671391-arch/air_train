from pathlib import Path
import math

import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


TICKET_FILE = Path("票价表.xlsx")
EMPIRICAL_FILE = Path("论文实证分析结果.xlsx")
OUTPUT_FILE = Path("机建燃油费分析结果.xlsx")
FIGURE_DIR = Path("output") / "机建燃油费专题"

FEE_STAGES = [
    {"调整日期": "2026-01-05", "阶段": "1月低位", "机建费": 50, "燃油附加费": 20, "合计附加费": 70},
    {"调整日期": "2026-04-05", "阶段": "4月上调", "机建费": 50, "燃油附加费": 120, "合计附加费": 170},
    {"调整日期": "2026-05-16", "阶段": "5月高位", "机建费": 50, "燃油附加费": 170, "合计附加费": 220},
    {"调整日期": "2026-06-05", "阶段": "6月回落", "机建费": 50, "燃油附加费": 150, "合计附加费": 200},
]
SCENARIO_FEES = [70, 170, 220, 200]
OD_ORDER = ["长沙-上海", "上海-贵阳"]
OD_COLORS = {"长沙-上海": "#2563eb", "上海-贵阳": "#16a34a"}

ENERGY_BACKGROUND = [
    {
        "来源": "EIA 2026年6月短期能源展望",
        "指标": "Brent现货均价",
        "时期": "2026年2月",
        "数值": 71,
        "单位": "美元/桶",
        "说明": "3月至4月国际油价快速上涨前的基准",
        "网址": "https://www.eia.gov/outlooks/steo/report/petro_prod.php",
    },
    {
        "来源": "EIA 2026年6月短期能源展望",
        "指标": "Brent现货均价",
        "时期": "2026年4月",
        "数值": 117,
        "单位": "美元/桶",
        "说明": "供应中断背景下明显上升",
        "网址": "https://www.eia.gov/outlooks/steo/report/petro_prod.php",
    },
    {
        "来源": "EIA 2026年6月短期能源展望",
        "指标": "Brent现货均价",
        "时期": "2026年5月",
        "数值": 107,
        "单位": "美元/桶",
        "说明": "较4月回落但仍处高位",
        "网址": "https://www.eia.gov/outlooks/steo/report/petro_prod.php",
    },
    {
        "来源": "IATA 2026年航空燃油简报",
        "指标": "全球航空煤油均价",
        "时期": "2026年1月附近",
        "数值": 96,
        "单位": "美元/桶",
        "说明": "年初水平",
        "网址": "https://www.iata.org/en/iata-repository/pressroom/presentations/media-briefing-jet-fuel-update-agm-2026/",
    },
    {
        "来源": "IATA 2026年航空燃油简报",
        "指标": "全球航空煤油均价",
        "时期": "2026年4月",
        "数值": 188,
        "单位": "美元/桶",
        "说明": "约为年初的两倍",
        "网址": "https://www.iata.org/en/iata-repository/pressroom/presentations/media-briefing-jet-fuel-update-agm-2026/",
    },
    {
        "来源": "IATA 2026年航空燃油简报",
        "指标": "全球航空煤油均价",
        "时期": "2026年5月",
        "数值": 158,
        "单位": "美元/桶",
        "说明": "高位回落但供应风险仍在",
        "网址": "https://www.iata.org/en/iata-repository/pressroom/presentations/media-briefing-jet-fuel-update-agm-2026/",
    },
]


def configure_matplotlib():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def normalize_od(value):
    return str(value).replace("——", "-").strip()


def surcharge_for_purchase_date(value):
    date_value = pd.Timestamp(value)
    if date_value >= pd.Timestamp("2026-06-05"):
        return 200
    if date_value >= pd.Timestamp("2026-05-16"):
        return 220
    if date_value >= pd.Timestamp("2026-04-05"):
        return 170
    return 70


def logit_share(asc, beta_p, beta_t, price_delta, time_delta):
    utility = asc + beta_p * (price_delta / 100) + beta_t * time_delta
    if utility >= 0:
        share = 1 / (1 + math.exp(-utility))
    else:
        exp_utility = math.exp(utility)
        share = exp_utility / (1 + exp_utility)
    return utility, share


def load_ticket_detail():
    raw = pd.read_excel(TICKET_FILE, sheet_name=0)
    raw = raw[raw.iloc[:, 0].astype(str).str.strip() != "所有日期均值"].copy()
    with pd.option_context("future.no_silent_downcasting", True):
        raw.iloc[:, [0, 1]] = raw.iloc[:, [0, 1]].ffill()
    lead_columns = [column for column in raw.columns if str(column).startswith("前") and str(column).endswith("天")]

    rows = []
    for _, row in raw[raw.iloc[:, 2].astype(str).str.strip() == "飞机"].iterrows():
        departure_date = pd.Timestamp(row.iloc[0])
        od = normalize_od(row.iloc[1])
        for column in lead_columns:
            advance_days = int(str(column).removeprefix("前").removesuffix("天"))
            purchase_date = departure_date - pd.Timedelta(days=advance_days)
            total_fare = float(row[column])
            actual_surcharge = surcharge_for_purchase_date(purchase_date)
            base_fare = total_fare - actual_surcharge
            if base_fare <= 0:
                raise ValueError(f"扣除附加费后的基础票价异常: {od} {purchase_date:%Y-%m-%d}")
            rows.append(
                {
                    "OD": od,
                    "出发日期": departure_date,
                    "提前天数": advance_days,
                    "购票日期": purchase_date,
                    "含附加费民航票价": total_fare,
                    "按购票日期映射的附加费": actual_surcharge,
                    "扣除附加费后的基础票价": base_fare,
                }
            )
    detail = pd.DataFrame(rows).sort_values(["OD", "出发日期", "提前天数"], ascending=[True, True, False])
    expected_rows = len(OD_ORDER) * 7 * 10
    if len(detail) != expected_rows:
        raise ValueError(f"购票日期映射应有{expected_rows}条，实际{len(detail)}条")
    return detail


def build_counterfactual(detail):
    current = pd.read_excel(EMPIRICAL_FILE, sheet_name="6月当前ASC")
    current["OD"] = current["OD"].map(normalize_od)
    base_prices = detail.groupby("OD", as_index=False).agg(
        基础票价均值=("扣除附加费后的基础票价", "mean"),
        样本内平均附加费=("按购票日期映射的附加费", "mean"),
        样本内含附加费票价均值=("含附加费民航票价", "mean"),
    )
    merged = current.merge(base_prices, on="OD", how="left", validate="one_to_one")

    rows = []
    for _, base in merged.iterrows():
        for stage, surcharge in zip(FEE_STAGES, SCENARIO_FEES):
            air_price = float(base["基础票价均值"]) + surcharge
            price_delta = air_price - float(base["高铁普通均价"])
            utility, air_share = logit_share(
                float(base["6月当前ASC"]),
                float(base["beta_p"]),
                float(base["beta_t"]),
                price_delta,
                float(base["时间差_民航减高铁"]),
            )
            rows.append(
                {
                    "OD": base["OD"],
                    "阶段": stage["阶段"],
                    "情景附加费": surcharge,
                    "固定基础票价": base["基础票价均值"],
                    "情景民航总票价": air_price,
                    "高铁普通均价": base["高铁普通均价"],
                    "票价差_民航减高铁": price_delta,
                    "时间差_民航减高铁": base["时间差_民航减高铁"],
                    "6月当前ASC": base["6月当前ASC"],
                    "U_air": utility,
                    "反事实民航份额": air_share,
                    "相对6月真实份额变化": air_share - float(base["6月真实民航份额"]),
                    "口径说明": "基础票价固定；仅替换长途航线机建费与燃油附加费合计，不重复加收",
                }
            )
    return pd.DataFrame(rows), merged


def style_workbook(path):
    wb = load_workbook(path)
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin = Side(style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                header = str(ws.cell(1, cell.column).value)
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = border
                if isinstance(cell.value, float) and ("份额" in header or "变化" in header):
                    cell.number_format = "0.00%"
                elif isinstance(cell.value, float):
                    cell.number_format = "0.0000"
        for column in ws.columns:
            width = max((len(str(cell.value)) for cell in column if cell.value is not None), default=0)
            ws.column_dimensions[get_column_letter(column[0].column)].width = min(max(width + 3, 11), 42)
    wb.save(path)


def write_workbook(detail, counterfactual, baseline):
    fee_df = pd.DataFrame(FEE_STAGES)
    energy_df = pd.DataFrame(ENERGY_BACKGROUND)
    note_df = pd.DataFrame(
        [
            {
                "项目": "反事实口径",
                "说明": "票价表中的民航票价已包含机建燃油费。分析先按购票日期扣除当期附加费，再固定基础票价并替换70、170、220、200元附加费，避免重复加收。",
            },
            {
                "项目": "解释边界",
                "说明": "该结果只表示附加费变化在模型中的价格效应，不证明附加费是市场份额变化的唯一原因。",
            },
            {
                "项目": "适用范围",
                "说明": "长沙—上海和上海—贵阳均按800公里以上国内航线标准处理。",
            },
        ]
    )
    with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
        fee_df.to_excel(writer, sheet_name="费用阶段", index=False)
        counterfactual.to_excel(writer, sheet_name="反事实结果", index=False)
        baseline.to_excel(writer, sheet_name="基础票价核对", index=False)
        detail.to_excel(writer, sheet_name="购票日期附加费映射", index=False)
        energy_df.to_excel(writer, sheet_name="国际能源背景", index=False)
        note_df.to_excel(writer, sheet_name="口径说明", index=False)
    style_workbook(OUTPUT_FILE)


def plot_fee_stages():
    frame = pd.DataFrame(FEE_STAGES)
    labels = [f"{row['调整日期'][5:]}\n{row['阶段']}" for _, row in frame.iterrows()]
    x = range(len(frame))
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=300)
    ax.bar(x, frame["机建费"], color="#94a3b8", label="机建费")
    ax.bar(x, frame["燃油附加费"], bottom=frame["机建费"], color="#f59e0b", label="燃油附加费")
    ax.plot(x, frame["合计附加费"], color="#1d4ed8", marker="o", linewidth=2.3, label="合计费用")
    for idx, value in enumerate(frame["合计附加费"]):
        ax.text(idx, value + 6, f"{value}元", ha="center", va="bottom", fontsize=10)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 250)
    ax.set_ylabel("单程费用（元/人）")
    ax.set_title("2026年长途国内航线机建费与燃油附加费变化", fontsize=15, fontweight="bold")
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.legend(frameon=False, ncol=3, loc="upper left")
    fig.tight_layout()
    path = FIGURE_DIR / "2026年长途航线机建燃油费变化.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_counterfactual(counterfactual):
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=300)
    labels = [f"{row['阶段']}\n{row['情景附加费']}元" for _, row in counterfactual[counterfactual["OD"] == OD_ORDER[0]].iterrows()]
    x = list(range(len(labels)))
    for od, group in counterfactual.groupby("OD", sort=False):
        group = group.set_index("阶段").loc[[stage["阶段"] for stage in FEE_STAGES]].reset_index()
        values = group["反事实民航份额"] * 100
        ax.plot(x, values, marker="o", linewidth=2.4, markersize=6, color=OD_COLORS[od], label=od)
        for idx, value in enumerate(values):
            ax.text(idx, value + (1.5 if od == "长沙-上海" else -2.5), f"{value:.1f}%", ha="center", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 104)
    ax.set_ylabel("模型民航份额（%）")
    ax.set_title("仅替换附加费时的模型民航份额（反事实）", fontsize=15, fontweight="bold")
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.legend(frameon=False)
    ax.text(
        0.01,
        0.02,
        "注：固定基础票价、时间和6月当前ASC，仅替换机建费与燃油附加费合计。",
        transform=ax.transAxes,
        fontsize=9,
        color="#4b5563",
    )
    fig.tight_layout()
    path = FIGURE_DIR / "附加费反事实民航份额.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_energy_background():
    periods = ["年初\n(EIA为2月)", "4月", "5月"]
    brent = [71, 117, 107]
    jet_fuel = [96, 188, 158]
    x = list(range(len(periods)))
    width = 0.34

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=300)
    brent_bars = ax.bar(
        [value - width / 2 for value in x],
        brent,
        width,
        color="#64748b",
        label="Brent现货均价（EIA）",
    )
    fuel_bars = ax.bar(
        [value + width / 2 for value in x],
        jet_fuel,
        width,
        color="#7c3aed",
        label="全球航空煤油均价（IATA）",
    )
    for bars in (brent_bars, fuel_bars):
        for bar in bars:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 4,
                f"{bar.get_height():.0f}",
                ha="center",
                va="bottom",
                fontsize=10,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(periods)
    ax.set_ylim(0, 215)
    ax.set_ylabel("美元/桶")
    ax.set_title("2026年国际原油与航空燃油价格背景", fontsize=15, fontweight="bold")
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.legend(frameon=False, loc="upper left")
    ax.text(
        0.01,
        0.02,
        "来源：EIA 2026年6月《短期能源展望》；IATA 2026年航空燃油简报。",
        transform=ax.transAxes,
        fontsize=9,
        color="#4b5563",
    )
    fig.tight_layout()
    path = FIGURE_DIR / "国际能源价格背景对比.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def main():
    configure_matplotlib()
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    for path in FIGURE_DIR.glob("*.png"):
        path.unlink()

    detail = load_ticket_detail()
    counterfactual, baseline = build_counterfactual(detail)
    write_workbook(detail, counterfactual, baseline)
    paths = [plot_fee_stages(), plot_energy_background(), plot_counterfactual(counterfactual)]

    print(f"购票日期映射记录: {len(detail)} 条")
    print(f"输出Excel: {OUTPUT_FILE}")
    for path in paths:
        print(f"输出图表: {path}")


if __name__ == "__main__":
    main()
