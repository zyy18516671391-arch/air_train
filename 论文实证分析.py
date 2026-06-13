from pathlib import Path
import math

import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


APRIL_FILE = Path("4月RP校准基准表.xlsx")
JUNE_FILE = Path("6月预测结果表.xlsx")
OUTPUT_FILE = Path("论文实证分析结果.xlsx")
FIGURE_DIR = Path("output") / "敏感性分析"
SUMMARY_LABEL = "所有日期均值"
MAIN_MODEL = {
    "模型": "总体模型（剔除）",
    "ASC": 0.272111,
    "beta_p": -0.878474,
    "beta_t": -0.740613,
}
RATE_RANGE = list(range(-50, 51, 5))
SPEED_RANGE = list(range(0, 51, 5))
OD_ORDER = ["长沙-上海", "上海-贵阳"]
OD_COLORS = {"长沙-上海": "#2563eb", "上海-贵阳": "#16a34a"}
JUNE_REAL_SHARES = {"长沙-上海": 0.32, "上海-贵阳": 0.97}


def configure_matplotlib():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def clean_col(value):
    return str(value).replace("\n", "").replace(" ", "").replace("_", "")


def find_col(columns, *tokens):
    normalized = {column: clean_col(column) for column in columns}
    for column, name in normalized.items():
        if all(token in name for token in tokens):
            return column
    raise KeyError(f"未找到包含 {tokens} 的列")


def normalize_od(value):
    return str(value).replace("——", "-").strip()


def logit_share(u_air, u_train=0.0):
    try:
        exp_air = math.exp(u_air)
        exp_train = math.exp(u_train)
        p_air = exp_air / (exp_air + exp_train)
    except OverflowError:
        p_air = 1.0 if u_air > u_train else 0.0
    return p_air, 1.0 - p_air


def calibrated_asc(share, beta_p, beta_t, price_delta, time_delta):
    return math.log(share / (1 - share)) - beta_p * (price_delta / 100) - beta_t * time_delta


def predict_share(asc, beta_p, beta_t, price_delta, time_delta):
    u_air = asc + beta_p * (price_delta / 100) + beta_t * time_delta
    p_air, p_rail = logit_share(u_air)
    return u_air, p_air, p_rail


def load_april_calibration():
    df = pd.read_excel(APRIL_FILE, sheet_name=0)
    price_delta_col = find_col(df.columns, "票价差", "民航减高铁")
    time_delta_col = find_col(df.columns, "时间差", "民航减高铁")
    share_col = find_col(df.columns, "真实民航份额")
    rows = []
    for _, row in df.iterrows():
        od = normalize_od(row["OD"])
        price_delta = float(row[price_delta_col])
        time_delta = float(row[time_delta_col])
        real_share = float(row[share_col])
        asc = calibrated_asc(real_share, MAIN_MODEL["beta_p"], MAIN_MODEL["beta_t"], price_delta, time_delta)
        u_air, check_air, check_rail = predict_share(
            asc, MAIN_MODEL["beta_p"], MAIN_MODEL["beta_t"], price_delta, time_delta
        )
        rows.append(
            {
                "OD": od,
                "校准日期": row["日期"],
                "4月民航票价": row[find_col(df.columns, "民航票价")],
                "4月高铁票价": row[find_col(df.columns, "高铁票价")],
                "4月票价差_民航减高铁": price_delta,
                "4月时间差_民航减高铁": time_delta,
                "4月真实民航份额": real_share,
                "4月真实高铁份额": 1 - real_share,
                "主模型原ASC": MAIN_MODEL["ASC"],
                "校准ASC": asc,
                "校准回代U_air": u_air,
                "校准回代民航份额": check_air,
                "校准回代高铁份额": check_rail,
                "beta_p": MAIN_MODEL["beta_p"],
                "beta_t": MAIN_MODEL["beta_t"],
            }
        )
    return pd.DataFrame(rows)


def load_june_baseline():
    df = pd.read_excel(JUNE_FILE, sheet_name="按日期预测结果")
    date_col = find_col(df.columns, "出发日期")
    price_delta_col = find_col(df.columns, "票价差", "民航减高铁")
    time_delta_col = find_col(df.columns, "时间差", "民航减高铁")
    pred_col = find_col(df.columns, "预测民航份额")
    baseline = df[df[date_col].astype(str).str.strip() == SUMMARY_LABEL].copy()
    if baseline.empty:
        raise ValueError("6月预测结果表.xlsx 中未找到“所有日期均值”行")
    baseline["OD"] = baseline["OD"].map(normalize_od)
    baseline["OD排序"] = baseline["OD"].map({od: i for i, od in enumerate(OD_ORDER)})
    baseline = baseline.sort_values("OD排序").drop(columns=["OD排序"])
    return baseline, {
        "air_price": find_col(df.columns, "民航普通均价"),
        "rail_price": find_col(df.columns, "高铁普通均价"),
        "price_delta": price_delta_col,
        "air_time": find_col(df.columns, "民航门到门时间"),
        "rail_time": find_col(df.columns, "高铁门到门时间"),
        "time_delta": time_delta_col,
        "table_pred_air": pred_col,
        "real_air": find_col(df.columns, "真实民航份额"),
        "error_air": find_col(df.columns, "预测误差", "民航份额"),
    }


def update_june_validation_source():
    wb = load_workbook(JUNE_FILE)
    ws = wb["按日期预测结果"]
    headers = {clean_col(cell.value): cell.column for cell in ws[1]}
    date_col = next(col for name, col in headers.items() if "出发日期" in name)
    od_col = next(col for name, col in headers.items() if name == "OD")
    real_col = next(col for name, col in headers.items() if "真实民航份额" in name)
    error_col = next(col for name, col in headers.items() if "预测误差" in name and "民航份额" in name)
    pred_col = next(col for name, col in headers.items() if "预测民航份额" in name)

    updated = set()
    for row_idx in range(2, ws.max_row + 1):
        date_value = ws.cell(row_idx, date_col).value
        od = normalize_od(ws.cell(row_idx, od_col).value)
        if str(date_value).strip() == SUMMARY_LABEL:
            if od not in JUNE_REAL_SHARES:
                raise ValueError(f"未知OD汇总行: {od}")
            real_share = JUNE_REAL_SHARES[od]
            predicted_share = float(ws.cell(row_idx, pred_col).value)
            ws.cell(row_idx, real_col).value = real_share
            ws.cell(row_idx, error_col).value = predicted_share - real_share
            ws.cell(row_idx, real_col).number_format = "0.00%"
            ws.cell(row_idx, error_col).number_format = "0.00%"
            updated.add(od)
        else:
            ws.cell(row_idx, real_col).value = None
            ws.cell(row_idx, error_col).value = None

    if updated != set(JUNE_REAL_SHARES):
        raise ValueError(f"6月汇总行不完整，已更新: {sorted(updated)}")
    wb.save(JUNE_FILE)


def build_june_prediction(calibration_df, baseline_df, cols):
    rows = []
    asc_map = dict(zip(calibration_df["OD"], calibration_df["校准ASC"]))
    for _, row in baseline_df.iterrows():
        od = row["OD"]
        asc = float(asc_map[od])
        price_delta = float(row[cols["price_delta"]])
        time_delta = float(row[cols["time_delta"]])
        u_air, p_air, p_rail = predict_share(
            asc, MAIN_MODEL["beta_p"], MAIN_MODEL["beta_t"], price_delta, time_delta
        )
        rows.append(
            {
                "OD": od,
                "民航普通均价": float(row[cols["air_price"]]),
                "高铁普通均价": float(row[cols["rail_price"]]),
                "票价差_民航减高铁": price_delta,
                "民航门到门时间": float(row[cols["air_time"]]),
                "高铁门到门时间": float(row[cols["rail_time"]]),
                "时间差_民航减高铁": time_delta,
                "4月校准ASC": asc,
                "U_air": u_air,
                "模型重算民航份额": p_air,
                "模型重算高铁份额": p_rail,
                "表内预测民航份额": row[cols["table_pred_air"]],
                "表内预测高铁份额": 1 - float(row[cols["table_pred_air"]]),
                "6月真实民航份额": row[cols["real_air"]],
                "6月真实高铁份额": 1 - float(row[cols["real_air"]]),
                "预测误差_预测减真实": row[cols["error_air"]],
            }
        )
    return pd.DataFrame(rows)


def build_validation(june_df):
    rows = []
    errors = []
    for _, row in june_df.iterrows():
        predicted = float(row["表内预测民航份额"])
        actual = float(row["6月真实民航份额"])
        error = predicted - actual
        errors.append(error)
        rows.append(
            {
                "OD": row["OD"],
                "预测民航份额": predicted,
                "真实民航份额": actual,
                "预测误差_预测减真实": error,
                "绝对误差": abs(error),
                "误差方向": "高估" if error > 0 else "低估" if error < 0 else "无误差",
            }
        )

    mae = sum(abs(value) for value in errors) / len(errors)
    rmse = math.sqrt(sum(value**2 for value in errors) / len(errors))
    for row in rows:
        row["两OD_MAE"] = mae
        row["两OD_RMSE"] = rmse
        row["验证说明"] = "仅有两个OD，MAE和RMSE只作描述性验证"
    return pd.DataFrame(rows), mae, rmse


def build_current_asc(june_df):
    rows = []
    for _, row in june_df.iterrows():
        real_share = float(row["6月真实民航份额"])
        price_delta = float(row["票价差_民航减高铁"])
        time_delta = float(row["时间差_民航减高铁"])
        asc = calibrated_asc(
            real_share,
            MAIN_MODEL["beta_p"],
            MAIN_MODEL["beta_t"],
            price_delta,
            time_delta,
        )
        u_air, check_air, check_rail = predict_share(
            asc,
            MAIN_MODEL["beta_p"],
            MAIN_MODEL["beta_t"],
            price_delta,
            time_delta,
        )
        rows.append(
            {
                "OD": row["OD"],
                "数据期间": "2026-06-01至2026-06-07整体",
                "民航普通均价": row["民航普通均价"],
                "高铁普通均价": row["高铁普通均价"],
                "票价差_民航减高铁": price_delta,
                "民航门到门时间": row["民航门到门时间"],
                "高铁门到门时间": row["高铁门到门时间"],
                "时间差_民航减高铁": time_delta,
                "6月真实民航份额": real_share,
                "6月真实高铁份额": 1 - real_share,
                "4月历史校准ASC": row["4月校准ASC"],
                "6月当前ASC": asc,
                "beta_p": MAIN_MODEL["beta_p"],
                "beta_t": MAIN_MODEL["beta_t"],
                "回代U_air": u_air,
                "回代民航份额": check_air,
                "回代高铁份额": check_rail,
            }
        )
    return pd.DataFrame(rows)


def scenario_row(od, scenario, variable, value, asc, air_price, rail_price, air_time, rail_time):
    price_delta = air_price - rail_price
    time_delta = air_time - rail_time
    _, p_air, p_rail = predict_share(
        asc, MAIN_MODEL["beta_p"], MAIN_MODEL["beta_t"], price_delta, time_delta
    )
    return {
        "OD": od,
        "情景": scenario,
        "变量": variable,
        "变量取值": value,
        "民航票价": air_price,
        "高铁票价": rail_price,
        "民航门到门时间": air_time,
        "高铁门到门时间": rail_time,
        "票价差_民航减高铁": price_delta,
        "时间差_民航减高铁": time_delta,
        "情景民航份额": p_air,
        "情景高铁份额": p_rail,
    }


def build_sensitivity_tables(current_asc_df):
    air_rows = []
    rail_rows = []
    speed_rows = []
    combo_rows = []
    for _, base in current_asc_df.iterrows():
        od = base["OD"]
        asc = float(base["6月当前ASC"])
        air_price = float(base["民航普通均价"])
        rail_price = float(base["高铁普通均价"])
        air_time = float(base["民航门到门时间"])
        rail_time = float(base["高铁门到门时间"])
        base_air_share = float(base["6月真实民航份额"])

        for rate in RATE_RANGE:
            scenario = scenario_row(
                od,
                "民航票价变化",
                "民航票价变化率",
                rate,
                asc,
                air_price * (1 + rate / 100),
                rail_price,
                air_time,
                rail_time,
            )
            scenario["基准民航份额"] = base_air_share
            scenario["民航份额变化"] = scenario["情景民航份额"] - base_air_share
            air_rows.append(scenario)

            scenario = scenario_row(
                od,
                "高铁票价变化",
                "高铁票价变化率",
                rate,
                asc,
                air_price,
                rail_price * (1 + rate / 100),
                air_time,
                rail_time,
            )
            scenario["基准民航份额"] = base_air_share
            scenario["民航份额变化"] = scenario["情景民航份额"] - base_air_share
            rail_rows.append(scenario)

        for rate in SPEED_RANGE:
            scenario = scenario_row(
                od,
                "高铁提速",
                "高铁时间缩短率",
                rate,
                asc,
                air_price,
                rail_price,
                air_time,
                rail_time * (1 - rate / 100),
            )
            scenario["基准民航份额"] = base_air_share
            scenario["民航份额变化"] = scenario["情景民航份额"] - base_air_share
            speed_rows.append(scenario)

        for air_rate in RATE_RANGE:
            for speed_rate in SPEED_RANGE:
                scenario = scenario_row(
                    od,
                    "民航票价变化+高铁提速",
                    "民航票价变化率/高铁时间缩短率",
                    f"{air_rate}/{speed_rate}",
                    asc,
                    air_price * (1 + air_rate / 100),
                    rail_price,
                    air_time,
                    rail_time * (1 - speed_rate / 100),
                )
                scenario["民航票价变化率"] = air_rate
                scenario["高铁时间缩短率"] = speed_rate
                scenario["基准民航份额"] = base_air_share
                scenario["民航份额变化"] = scenario["情景民航份额"] - base_air_share
                combo_rows.append(scenario)

    return (
        pd.DataFrame(air_rows),
        pd.DataFrame(rail_rows),
        pd.DataFrame(speed_rows),
        pd.DataFrame(combo_rows),
    )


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
                if isinstance(cell.value, float) and ("份额" in header or "误差" in header):
                    cell.number_format = "0.00%"
                elif isinstance(cell.value, float):
                    cell.number_format = "0.0000"
        for column in ws.columns:
            width = max((len(str(cell.value)) for cell in column if cell.value is not None), default=0)
            ws.column_dimensions[get_column_letter(column[0].column)].width = min(max(width + 3, 10), 28)
    wb.save(path)


def write_outputs(cal_df, june_df, validation_df, current_asc_df, air_df, rail_df, speed_df, combo_df):
    with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
        cal_df.to_excel(writer, sheet_name="4月校准ASC", index=False)
        june_df.to_excel(writer, sheet_name="6月预测份额", index=False)
        validation_df.to_excel(writer, sheet_name="误差验证", index=False)
        current_asc_df.to_excel(writer, sheet_name="6月当前ASC", index=False)
        air_df.to_excel(writer, sheet_name="民航票价敏感性", index=False)
        rail_df.to_excel(writer, sheet_name="高铁票价敏感性", index=False)
        speed_df.to_excel(writer, sheet_name="高铁提速敏感性", index=False)
        combo_df.to_excel(writer, sheet_name="组合敏感性", index=False)
    style_workbook(OUTPUT_FILE)


def plot_line(df, variable_col, title, x_label, output_name):
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=300)
    for od, od_data in df.groupby("OD", sort=False):
        od_data = od_data.sort_values(variable_col)
        ax.plot(
            od_data[variable_col],
            od_data["情景民航份额"] * 100,
            marker="o",
            linewidth=2.2,
            markersize=4,
            color=OD_COLORS.get(od),
            label=od,
        )
    ax.axhline(50, color="#9ca3af", linewidth=1, linestyle="--")
    ax.set_title(title, fontsize=15, fontweight="bold")
    ax.set_xlabel(x_label)
    ax.set_ylabel("民航份额（%）")
    ax.grid(True, color="#e5e7eb", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    path = FIGURE_DIR / output_name
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_validation(validation_df):
    fig, ax = plt.subplots(figsize=(8.8, 5.2), dpi=300)
    x = list(range(len(validation_df)))
    width = 0.34
    predicted = validation_df["预测民航份额"] * 100
    actual = validation_df["真实民航份额"] * 100
    bars_pred = ax.bar(
        [value - width / 2 for value in x],
        predicted,
        width,
        color="#2563eb",
        label="模型预测",
    )
    bars_actual = ax.bar(
        [value + width / 2 for value in x],
        actual,
        width,
        color="#f59e0b",
        label="真实份额",
    )
    ax.bar_label(bars_pred, labels=[f"{value:.2f}%" for value in predicted], padding=3, fontsize=10)
    ax.bar_label(bars_actual, labels=[f"{value:.2f}%" for value in actual], padding=3, fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels(validation_df["OD"])
    ax.set_ylim(0, 108)
    ax.set_ylabel("民航份额（%）")
    ax.set_title("6月模型预测与真实民航份额对比", fontsize=15, fontweight="bold")
    ax.grid(True, axis="y", color="#e5e7eb", linewidth=0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    path = FIGURE_DIR / "6月预测与真实份额对比.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_combo_heatmaps(combo_df):
    paths = []
    for od, od_data in combo_df.groupby("OD", sort=False):
        pivot = od_data.pivot_table(
            index="高铁时间缩短率",
            columns="民航票价变化率",
            values="情景民航份额",
            aggfunc="first",
        ).sort_index(ascending=True)
        fig, ax = plt.subplots(figsize=(9, 5.5), dpi=300)
        image = ax.imshow(pivot.values * 100, aspect="auto", origin="lower", cmap="YlGnBu")
        ax.set_xticks(range(len(pivot.columns)))
        ax.set_xticklabels([f"{value:g}" for value in pivot.columns], rotation=45)
        ax.set_yticks(range(len(pivot.index)))
        ax.set_yticklabels([f"{value:g}" for value in pivot.index])
        ax.set_title(f"{od} 组合情景民航份额", fontsize=15, fontweight="bold")
        ax.set_xlabel("民航票价变化率（%）")
        ax.set_ylabel("高铁时间缩短率（%）")
        cbar = fig.colorbar(image, ax=ax)
        cbar.set_label("民航份额（%）")
        fig.tight_layout()
        path = FIGURE_DIR / f"{od}_组合情景热力图.png"
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        paths.append(path)
    return paths


def plot_single_factor_summary(air_df, rail_df, speed_df):
    panels = [
        (air_df, "民航票价变化率", "民航票价变化"),
        (rail_df, "高铁票价变化率", "高铁票价变化"),
        (speed_df, "高铁时间缩短率", "高铁时间缩短"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), dpi=300, sharey=True)
    for ax, (frame, x_label, title) in zip(axes, panels):
        for od, od_data in frame.groupby("OD", sort=False):
            od_data = od_data.sort_values("变量取值")
            ax.plot(
                od_data["变量取值"],
                od_data["情景民航份额"] * 100,
                marker="o",
                linewidth=2,
                markersize=3.5,
                color=OD_COLORS.get(od),
                label=od,
            )
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel(f"{x_label}（%）")
        ax.grid(True, color="#e5e7eb", linewidth=0.7)
        ax.axvline(0, color="#9ca3af", linewidth=0.8, linestyle="--")
    axes[0].set_ylabel("民航份额（%）")
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.92))
    fig.suptitle("三类单因素敏感性结果", fontsize=16, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.84])
    path = FIGURE_DIR / "三类单因素敏感性汇总.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_combo_summary(combo_df):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=300, sharex=True, sharey=True)
    image = None
    for ax, od in zip(axes, OD_ORDER):
        od_data = combo_df[combo_df["OD"] == od]
        pivot = od_data.pivot_table(
            index="高铁时间缩短率",
            columns="民航票价变化率",
            values="情景民航份额",
            aggfunc="first",
        ).sort_index(ascending=True)
        image = ax.imshow(pivot.values * 100, aspect="auto", origin="lower", cmap="YlGnBu", vmin=0, vmax=100)
        ax.set_xticks(range(0, len(pivot.columns), 2))
        ax.set_xticklabels([f"{value:g}" for value in pivot.columns[::2]], rotation=45)
        ax.set_yticks(range(0, len(pivot.index), 2))
        ax.set_yticklabels([f"{value:g}" for value in pivot.index[::2]])
        ax.set_title(od, fontweight="bold")
        ax.set_xlabel("民航票价变化率（%）")
    axes[0].set_ylabel("高铁时间缩短率（%）")
    cax = fig.add_axes([0.91, 0.20, 0.018, 0.58])
    cbar = fig.colorbar(image, cax=cax)
    cbar.set_label("民航份额（%）")
    fig.suptitle("民航票价变化与高铁提速组合情景", fontsize=16, fontweight="bold")
    fig.subplots_adjust(left=0.08, right=0.88, bottom=0.18, top=0.84, wspace=0.14)
    path = FIGURE_DIR / "两OD组合情景热力图汇总.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def write_figures(validation_df, air_df, rail_df, speed_df, combo_df):
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    for path in FIGURE_DIR.glob("*.png"):
        path.unlink()
    paths = [
        plot_validation(validation_df),
        plot_line(
            air_df,
            "变量取值",
            "民航票价变化敏感性",
            "民航票价变化率（%）",
            "民航票价敏感性曲线.png",
        ),
        plot_line(
            rail_df,
            "变量取值",
            "高铁票价变化敏感性",
            "高铁票价变化率（%）",
            "高铁票价敏感性曲线.png",
        ),
        plot_line(
            speed_df,
            "变量取值",
            "高铁提速敏感性",
            "高铁时间缩短率（%）",
            "高铁提速敏感性曲线.png",
        ),
    ]
    paths.extend(plot_combo_heatmaps(combo_df))
    paths.append(plot_single_factor_summary(air_df, rail_df, speed_df))
    paths.append(plot_combo_summary(combo_df))
    return paths


def main():
    configure_matplotlib()
    update_june_validation_source()
    calibration_df = load_april_calibration()
    baseline_df, cols = load_june_baseline()
    june_df = build_june_prediction(calibration_df, baseline_df, cols)
    validation_df, mae, rmse = build_validation(june_df)
    current_asc_df = build_current_asc(june_df)
    air_df, rail_df, speed_df, combo_df = build_sensitivity_tables(current_asc_df)
    write_outputs(
        calibration_df,
        june_df,
        validation_df,
        current_asc_df,
        air_df,
        rail_df,
        speed_df,
        combo_df,
    )
    figure_paths = write_figures(validation_df, air_df, rail_df, speed_df, combo_df)

    print(f"主模型: {MAIN_MODEL['模型']}")
    print(f"输出Excel: {OUTPUT_FILE}")
    print(f"两OD MAE: {mae * 100:.2f} 个百分点")
    print(f"两OD RMSE: {rmse * 100:.2f} 个百分点")
    for _, row in current_asc_df.iterrows():
        print(f"{row['OD']} 6月当前ASC: {row['6月当前ASC']:.6f}")
    print(f"输出图表: {len(figure_paths)} 张，目录 {FIGURE_DIR}")


if __name__ == "__main__":
    main()
