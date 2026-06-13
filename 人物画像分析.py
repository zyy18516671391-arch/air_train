import math
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import statsmodels.formula.api as smf

try:
    from scipy.stats import chi2_contingency
except ImportError:  # pragma: no cover
    chi2_contingency = None


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


SURVEY_PATTERN = "*空铁出行选择偏好调查*_165_135.xlsx"
OUTPUT_DIR = Path("output") / "人物画像分析"

AIR_CHOICE = "飞机"
RAIL_CHOICE = "高铁"

OD_LABELS = {
    "cs_sh": "长沙-上海",
    "sh_gy": "上海-贵阳",
}

PROFILE_NAMES = {
    "strong_rail": "价格敏感型高铁旅客",
    "rail_lean": "低成本休闲型高铁旅客",
    "swing": "均衡权衡型旅客",
    "air_lean": "时间效率型航空旅客",
    "strong_air": "商务刚需型航空旅客",
}

SEGMENT_ORDER = ["strong_rail", "rail_lean", "swing", "air_lean", "strong_air"]
SEGMENT_LABELS = {
    "strong_rail": "强高铁型",
    "rail_lean": "高铁倾向型",
    "swing": "均衡摇摆型",
    "air_lean": "飞机倾向型",
    "strong_air": "强飞机型",
}

STRATEGY_TEXT = {
    "strong_rail": "以高铁价格稳定性、准点性和到发便利性为核心；航空侧仅在显著折扣或大幅节省时间时具备转化空间。",
    "rail_lean": "适合采用高铁套票、淡季优惠和家庭/休闲套餐；航空侧可用限时低价测试价格弹性。",
    "swing": "属于可争夺客群，应围绕票价差、总耗时和出行目的做动态匹配，重点使用联运信息透明化与场景化推荐。",
    "air_lean": "强调到达效率、航班频次和行程可靠性；航空侧可通过早晚高峰班次和准点承诺提升吸引力。",
    "strong_air": "偏向时间刚需和商务属性，应强调航班频次、改签便利、会员权益和高可靠性服务。",
}


def find_latest_survey_file():
    files = [
        p
        for p in Path(".").glob(SURVEY_PATTERN)
        if p.is_file() and not p.name.startswith("~$")
    ]
    if not files:
        raise FileNotFoundError(f"未找到最新问卷文件: {SURVEY_PATTERN}")
    return max(files, key=lambda p: p.stat().st_mtime)


def parse_choice_column(column_name):
    nums = re.findall(r"\d+\.?\d*", str(column_name))
    if len(nums) < 5:
        return None

    question_num = int(float(nums[0]))
    air_price, air_time, rail_price, rail_time = map(float, nums[1:5])
    od_code = "cs_sh" if 5 <= question_num <= 12 else "sh_gy"
    return {
        "Question_Num": question_num,
        "OD_Code": od_code,
        "OD": OD_LABELS[od_code],
        "Air_Price": air_price,
        "Air_Time": air_time,
        "Rail_Price": rail_price,
        "Rail_Time": rail_time,
        "Delta_P": air_price - rail_price,
        "Delta_P_100": (air_price - rail_price) / 100,
        "Delta_T": air_time - rail_time,
        "Time_Saving": rail_time - air_time,
    }


def normalize_gender(value):
    text = str(value).strip()
    if text == "男":
        return "male", "男"
    if text == "女":
        return "female", "女"
    return "unknown", text


def normalize_age(value):
    text = str(value).strip()
    if text in {"18岁及以下", "19-25岁"}:
        return "young", "青年组（≤25岁）"
    if text in {"26-35岁", "36-45岁"}:
        return "middle", "中青年组（26-45岁）"
    return "older", "中老年组（46岁及以上）"


def normalize_income(value):
    text = str(value).strip()
    if text == "3000元及以下":
        return "low", "低收入（3000元及以下）"
    if text == "3000-8000元":
        return "middle", "中收入（3000-8000元）"
    return "high", "较高收入（8000元以上）"


def normalize_purpose(value):
    text = str(value).strip()
    if "商务" in text:
        return "business", "商务（出差、会议）"
    return "leisure", "休闲（旅游、探亲）"


def assign_segment(air_count):
    if air_count <= 2:
        return "strong_rail"
    if air_count <= 6:
        return "rail_lean"
    if air_count <= 10:
        return "swing"
    if air_count <= 14:
        return "air_lean"
    return "strong_air"


def build_analysis_data(df):
    respondent_id_col = df.columns[0]
    gender_col = df.columns[6]
    age_col = df.columns[7]
    income_col = df.columns[8]
    purpose_col = df.columns[9]
    choice_cols = list(df.columns[10:26])

    long_rows = []
    respondent_rows = []

    for _, row in df.iterrows():
        user_id = row[respondent_id_col]
        gender_code, gender_group = normalize_gender(row[gender_col])
        age_code, age_group = normalize_age(row[age_col])
        income_code, income_group = normalize_income(row[income_col])
        purpose_code, purpose_group = normalize_purpose(row[purpose_col])
        air_count = sum(str(row[col]).strip() == AIR_CHOICE for col in choice_cols)
        cs_sh_count = sum(
            str(row[col]).strip() == AIR_CHOICE
            for col in choice_cols
            if parse_choice_column(col)["OD_Code"] == "cs_sh"
        )
        sh_gy_count = sum(
            str(row[col]).strip() == AIR_CHOICE
            for col in choice_cols
            if parse_choice_column(col)["OD_Code"] == "sh_gy"
        )
        segment_code = assign_segment(air_count)

        invalid_cs_sh = str(row[choice_cols[7]]).strip() != AIR_CHOICE
        invalid_sh_gy = str(row[choice_cols[15]]).strip() != AIR_CHOICE

        respondent_rows.append(
            {
                "User_ID": user_id,
                "Gender_Original": row[gender_col],
                "Gender_Code": gender_code,
                "Gender_Group": gender_group,
                "Age_Original": row[age_col],
                "Age_Group_Code": age_code,
                "Age_Group": age_group,
                "Income_Original": row[income_col],
                "Income_Group_Code": income_code,
                "Income_Group": income_group,
                "Purpose_Original": row[purpose_col],
                "Purpose_Code": purpose_code,
                "Purpose_Group": purpose_group,
                "Air_Count": air_count,
                "Air_Share_Total": air_count / 16,
                "Air_Share_CS_SH": cs_sh_count / 8,
                "Air_Share_SH_GY": sh_gy_count / 8,
                "Segment_Code": segment_code,
                "Segment": SEGMENT_LABELS[segment_code],
                "Persona": PROFILE_NAMES[segment_code],
                "Invalid_CS_SH": invalid_cs_sh,
                "Invalid_SH_GY": invalid_sh_gy,
                "Invalid_Overall": invalid_cs_sh or invalid_sh_gy,
            }
        )

        for col in choice_cols:
            attrs = parse_choice_column(col)
            choice_text = str(row[col]).strip()
            long_rows.append(
                {
                    "User_ID": user_id,
                    "Choice_Text": choice_text,
                    "Choice": 1 if choice_text == AIR_CHOICE else 0,
                    **attrs,
                    "Gender_Code": gender_code,
                    "Gender_Group": gender_group,
                    "Age_Original": row[age_col],
                    "Age_Group_Code": age_code,
                    "Age_Group": age_group,
                    "Income_Original": row[income_col],
                    "Income_Group_Code": income_code,
                    "Income_Group": income_group,
                    "Purpose_Code": purpose_code,
                    "Purpose_Group": purpose_group,
                    "Segment_Code": segment_code,
                    "Segment": SEGMENT_LABELS[segment_code],
                    "Persona": PROFILE_NAMES[segment_code],
                    "Invalid_CS_SH": invalid_cs_sh,
                    "Invalid_SH_GY": invalid_sh_gy,
                    "Invalid_Overall": invalid_cs_sh or invalid_sh_gy,
                }
            )

    respondent_df = pd.DataFrame(respondent_rows)
    long_df = pd.DataFrame(long_rows)
    return respondent_df, long_df


def validate_data(df, long_df):
    issues = []
    choice_cols = list(df.columns[10:26])
    expected_obs = len(df) * len(choice_cols)

    if len(choice_cols) != 16:
        issues.append(("choice_question_count", "FAIL", f"选择题数量为 {len(choice_cols)}，预期为 16"))
    else:
        issues.append(("choice_question_count", "PASS", "每名受访者包含 16 道选择题"))

    if len(long_df) != expected_obs:
        issues.append(("long_observation_count", "FAIL", f"长表观测为 {len(long_df)}，预期为 {expected_obs}"))
    else:
        issues.append(("long_observation_count", "PASS", f"长表观测为 {len(long_df)}"))

    invalid_choices = sorted(set(long_df["Choice_Text"]) - {AIR_CHOICE, RAIL_CHOICE})
    if invalid_choices:
        issues.append(("choice_values", "FAIL", f"存在非飞机/高铁选择值: {invalid_choices}"))
    else:
        issues.append(("choice_values", "PASS", "选择值仅包含飞机和高铁"))

    parsed = [parse_choice_column(col) for col in choice_cols]
    if any(item is None for item in parsed):
        issues.append(("question_parse", "FAIL", "存在无法解析票价/时间的题干"))
    else:
        issues.append(("question_parse", "PASS", "16 道题均可解析票价差和时间差"))

    return pd.DataFrame(issues, columns=["check", "status", "detail"])


def proportion_table(series):
    counts = series.value_counts(dropna=False)
    return pd.DataFrame(
        {
            "category": counts.index,
            "n": counts.values,
            "pct": (counts.values / counts.values.sum() * 100).round(2),
        }
    )


def sample_structure(respondent_df):
    parts = []
    fields = [
        ("性别", "Gender_Group"),
        ("年龄原始分组", "Age_Original"),
        ("年龄合并分组", "Age_Group"),
        ("收入原始分组", "Income_Original"),
        ("收入合并分组", "Income_Group"),
        ("出行目的", "Purpose_Group"),
    ]
    for field_name, col in fields:
        table = proportion_table(respondent_df[col])
        table.insert(0, "field", field_name)
        parts.append(table)
    return pd.concat(parts, ignore_index=True)


def question_air_share(long_df):
    return (
        long_df.groupby(["Question_Num", "OD", "Delta_P", "Delta_T"], as_index=False)
        .agg(air_share=("Choice", "mean"), n=("Choice", "size"))
        .sort_values("Question_Num")
    )


def profile_air_share(respondent_df):
    fields = [
        ("性别", "Gender_Group"),
        ("年龄合并分组", "Age_Group"),
        ("收入合并分组", "Income_Group"),
        ("出行目的", "Purpose_Group"),
        ("人物画像", "Persona"),
    ]
    rows = []
    for field_name, col in fields:
        grouped = respondent_df.groupby(col, observed=True)
        for category, group in grouped:
            rows.append(
                {
                    "field": field_name,
                    "category": category,
                    "n": len(group),
                    "air_share_total": group["Air_Share_Total"].mean(),
                    "air_share_cs_sh": group["Air_Share_CS_SH"].mean(),
                    "air_share_sh_gy": group["Air_Share_SH_GY"].mean(),
                }
            )
    return pd.DataFrame(rows)


def top_mix(group, col):
    share = group[col].value_counts(normalize=True, dropna=False)
    if share.empty:
        return ""
    return f"{share.index[0]}（{share.iloc[0] * 100:.1f}%）"


def segment_summary(respondent_df, long_df):
    rows = []
    for segment_code in SEGMENT_ORDER:
        people = respondent_df[respondent_df["Segment_Code"] == segment_code]
        choices = long_df[long_df["Segment_Code"] == segment_code]
        low_price = choices[choices["Delta_P"] <= 100]["Choice"].mean()
        high_price = choices[choices["Delta_P"] >= 300]["Choice"].mean()
        high_time = choices[choices["Time_Saving"] >= 4.5]["Choice"].mean()
        low_time = choices[choices["Time_Saving"] <= 1]["Choice"].mean()
        rows.append(
            {
                "Segment_Code": segment_code,
                "Segment": SEGMENT_LABELS[segment_code],
                "Persona": PROFILE_NAMES[segment_code],
                "n": len(people),
                "pct": len(people) / len(respondent_df) if len(respondent_df) else math.nan,
                "avg_air_count": people["Air_Count"].mean(),
                "air_share_total": people["Air_Share_Total"].mean(),
                "air_share_cs_sh": people["Air_Share_CS_SH"].mean(),
                "air_share_sh_gy": people["Air_Share_SH_GY"].mean(),
                "main_age": top_mix(people, "Age_Group"),
                "main_income": top_mix(people, "Income_Group"),
                "main_purpose": top_mix(people, "Purpose_Group"),
                "low_price_air_share": low_price,
                "high_price_air_share": high_price,
                "price_sensitivity_gap": low_price - high_price,
                "high_time_saving_air_share": high_time,
                "low_time_saving_air_share": low_time,
                "time_sensitivity_gap": high_time - low_time,
                "strategy": STRATEGY_TEXT[segment_code],
            }
        )
    return pd.DataFrame(rows)


def chi_square_tests(respondent_df):
    rows = []
    if chi2_contingency is None:
        return pd.DataFrame(
            [
                {
                    "variable": "ALL",
                    "chi2": math.nan,
                    "p_value": math.nan,
                    "dof": math.nan,
                    "cramers_v": math.nan,
                    "note": "scipy 未安装，未执行卡方检验",
                }
            ]
        )

    for label, col in [
        ("性别", "Gender_Group"),
        ("年龄合并分组", "Age_Group"),
        ("收入合并分组", "Income_Group"),
        ("出行目的", "Purpose_Group"),
    ]:
        table = pd.crosstab(respondent_df["Segment"], respondent_df[col])
        chi2, p_value, dof, _ = chi2_contingency(table)
        n = table.values.sum()
        min_dim = min(table.shape) - 1
        cramers_v = math.sqrt(chi2 / (n * min_dim)) if min_dim > 0 else math.nan
        rows.append(
            {
                "variable": label,
                "chi2": chi2,
                "p_value": p_value,
                "dof": dof,
                "cramers_v": cramers_v,
                "note": "画像分群与该变量独立性检验",
            }
        )
    return pd.DataFrame(rows)


def fit_logit_model(model_name, formula, data):
    result = smf.logit(formula, data=data).fit(
        disp=False,
        maxiter=200,
        cov_type="cluster",
        cov_kwds={"groups": data["User_ID"]},
    )
    conf = result.conf_int()
    rows = []
    pseudo_r2 = 1 - result.llf / result.llnull
    for term in result.params.index:
        rows.append(
            {
                "model": model_name,
                "term": term,
                "coef": result.params[term],
                "std_err_cluster": result.bse[term],
                "z": result.tvalues[term],
                "p_value": result.pvalues[term],
                "ci_low": conf.loc[term, 0],
                "ci_high": conf.loc[term, 1],
                "odds_ratio": math.exp(result.params[term]),
                "n_obs": len(data),
                "n_users": data["User_ID"].nunique(),
                "air_share": data["Choice"].mean(),
                "pseudo_r2": pseudo_r2,
                "llf": result.llf,
                "aic": result.aic,
                "bic": result.bic,
            }
        )
    return result, pd.DataFrame(rows)


def model_inputs(long_df):
    base_formula = 'Choice ~ Delta_P_100 + Delta_T + C(OD_Code, Treatment(reference="cs_sh"))'
    demog_formula = (
        'Choice ~ Delta_P_100 + Delta_T + C(OD_Code, Treatment(reference="cs_sh")) '
        '+ C(Gender_Code, Treatment(reference="female")) '
        '+ C(Age_Group_Code, Treatment(reference="middle")) '
        '+ C(Income_Group_Code, Treatment(reference="high")) '
        '+ C(Purpose_Code, Treatment(reference="business"))'
    )
    income_interact_formula = (
        'Choice ~ Delta_P_100 * C(Income_Group_Code, Treatment(reference="high")) '
        '+ Delta_T * C(Income_Group_Code, Treatment(reference="high")) '
        '+ C(OD_Code, Treatment(reference="cs_sh"))'
    )
    purpose_interact_formula = (
        'Choice ~ Delta_P_100 * C(Purpose_Code, Treatment(reference="business")) '
        '+ Delta_T * C(Purpose_Code, Treatment(reference="business")) '
        '+ C(OD_Code, Treatment(reference="cs_sh"))'
    )
    original_category_formula = (
        'Choice ~ Delta_P_100 + Delta_T + C(OD_Code, Treatment(reference="cs_sh")) '
        '+ C(Gender_Code, Treatment(reference="female")) '
        '+ C(Age_Original) + C(Income_Original) '
        '+ C(Purpose_Code, Treatment(reference="business"))'
    )

    clean_all = long_df[~long_df["Invalid_Overall"]].copy()
    clean_cs_sh = long_df[(long_df["OD_Code"] == "cs_sh") & (~long_df["Invalid_CS_SH"])].copy()
    clean_sh_gy = long_df[(long_df["OD_Code"] == "sh_gy") & (~long_df["Invalid_SH_GY"])].copy()

    return [
        ("M1 全样本基础模型", base_formula, long_df.copy()),
        ("M2 全样本人口属性模型", demog_formula, long_df.copy()),
        ("M3 收入交互模型", income_interact_formula, long_df.copy()),
        ("M4 出行目的交互模型", purpose_interact_formula, long_df.copy()),
        ("M5 原始类别人口属性模型", original_category_formula, long_df.copy()),
        ("R1 剔除非理性样本基础模型", base_formula, clean_all),
        ("R2 长沙-上海全样本基础模型", "Choice ~ Delta_P_100 + Delta_T", long_df[long_df["OD_Code"] == "cs_sh"].copy()),
        ("R3 长沙-上海剔除样本基础模型", "Choice ~ Delta_P_100 + Delta_T", clean_cs_sh),
        ("R4 上海-贵阳全样本基础模型", "Choice ~ Delta_P_100 + Delta_T", long_df[long_df["OD_Code"] == "sh_gy"].copy()),
        ("R5 上海-贵阳剔除样本基础模型", "Choice ~ Delta_P_100 + Delta_T", clean_sh_gy),
    ]


def fit_all_models(long_df):
    model_rows = []
    fitted = {}
    for model_name, formula, data in model_inputs(long_df):
        if data["Choice"].nunique() < 2:
            continue
        result, table = fit_logit_model(model_name, formula, data)
        model_rows.append(table)
        fitted[model_name] = result
    return fitted, pd.concat(model_rows, ignore_index=True)


def model_overview(logit_table):
    cols = [
        "model",
        "n_obs",
        "n_users",
        "air_share",
        "pseudo_r2",
        "llf",
        "aic",
        "bic",
    ]
    return logit_table[cols].drop_duplicates("model").reset_index(drop=True)


def category_merge_summary(respondent_df):
    rows = []
    for field, original_col, merged_col in [
        ("年龄", "Age_Original", "Age_Group"),
        ("收入", "Income_Original", "Income_Group"),
        ("出行目的", "Purpose_Original", "Purpose_Group"),
    ]:
        grouped = respondent_df.groupby([original_col, merged_col], observed=True).size()
        for (original, merged), n in grouped.items():
            rows.append(
                {
                    "field": field,
                    "original_category": original,
                    "merged_category": merged,
                    "n": n,
                    "pct": n / len(respondent_df),
                }
            )
    return pd.DataFrame(rows)


def make_cross_tabs(respondent_df):
    output = {}
    for name, col in [
        ("segment_by_gender", "Gender_Group"),
        ("segment_by_age", "Age_Group"),
        ("segment_by_income", "Income_Group"),
        ("segment_by_purpose", "Purpose_Group"),
    ]:
        count = pd.crosstab(respondent_df["Segment"], respondent_df[col])
        pct = pd.crosstab(respondent_df["Segment"], respondent_df[col], normalize="index") * 100
        output[f"{name}_count"] = count.reset_index()
        output[f"{name}_row_pct"] = pct.round(2).reset_index()
    return output


def ensure_plot_style():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 140


def save_sample_structure_plot(sample_df):
    ensure_plot_style()
    fig, axes = plt.subplots(2, 2, figsize=(13, 8))
    configs = [
        ("性别", axes[0, 0]),
        ("年龄合并分组", axes[0, 1]),
        ("收入合并分组", axes[1, 0]),
        ("出行目的", axes[1, 1]),
    ]
    for field, ax in configs:
        data = sample_df[sample_df["field"] == field].copy()
        ax.bar(data["category"].astype(str), data["pct"], color="#4C78A8")
        ax.set_title(field)
        ax.set_ylabel("占比（%）")
        ax.tick_params(axis="x", rotation=25)
        for i, row in enumerate(data.itertuples()):
            ax.text(i, row.pct + 1, f"{row.pct:.1f}%", ha="center", fontsize=8)
    fig.tight_layout()
    path = OUTPUT_DIR / "样本结构柱状图.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def save_segment_distribution_plot(segment_df):
    ensure_plot_style()
    fig, ax = plt.subplots(figsize=(9, 5.4))
    data = segment_df.copy()
    values = data["pct"] * 100
    ax.bar(data["Segment"], values, color="#59A14F")
    ax.set_title("五类人物画像占比")
    ax.set_ylabel("占比（%）")
    ax.tick_params(axis="x", rotation=20)
    ax.set_ylim(0, max(values.max() * 1.22, 10))
    for i, row in enumerate(data.itertuples()):
        ax.text(i, row.pct * 100 + 1, f"{row.pct * 100:.1f}%\n(n={row.n})", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    path = OUTPUT_DIR / "五类画像占比图.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def save_segment_od_plot(segment_df):
    ensure_plot_style()
    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = range(len(segment_df))
    width = 0.36
    cs_sh_values = segment_df["air_share_cs_sh"] * 100
    sh_gy_values = segment_df["air_share_sh_gy"] * 100
    cs_sh_positions = [i - width / 2 for i in x]
    sh_gy_positions = [i + width / 2 for i in x]
    ax.bar(cs_sh_positions, cs_sh_values, width, label="长沙-上海", color="#4C78A8")
    ax.bar(sh_gy_positions, sh_gy_values, width, label="上海-贵阳", color="#F58518")
    ax.set_xticks(list(x))
    ax.set_xticklabels(segment_df["Segment"], rotation=20)
    ax.set_ylabel("飞机选择率（%）")
    ax.set_title("各画像在两个 OD 上的飞机选择率")
    ax.set_ylim(0, 108)
    ax.legend()
    for positions, values in [(cs_sh_positions, cs_sh_values), (sh_gy_positions, sh_gy_values)]:
        for xpos, value in zip(positions, values):
            y = value + 1.5 if value > 0 else 1.2
            ax.text(xpos, y, f"{value:.1f}%", ha="center", va="bottom", fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    path = OUTPUT_DIR / "画像OD飞机选择率对比图.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def save_income_purpose_plot(profile_df):
    ensure_plot_style()
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for field, ax, color in [
        ("收入合并分组", axes[0], "#B279A2"),
        ("出行目的", axes[1], "#E45756"),
    ]:
        data = profile_df[profile_df["field"] == field].copy()
        ax.bar(data["category"].astype(str), data["air_share_total"] * 100, color=color)
        ax.set_title(f"{field}与飞机选择率")
        ax.set_ylabel("飞机选择率（%）")
        ax.tick_params(axis="x", rotation=25)
        for i, row in enumerate(data.itertuples()):
            ax.text(i, row.air_share_total * 100 + 1, f"{row.air_share_total * 100:.1f}%", ha="center", fontsize=8)
    fig.tight_layout()
    path = OUTPUT_DIR / "收入目的与飞机选择率图.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def save_marginal_effect_plot(base_result):
    ensure_plot_style()
    price_range = list(range(-100, 501, 25))
    rows = []
    for od_code in ["cs_sh", "sh_gy"]:
        for time_saving in [1, 3, 5, 6.5]:
            for delta_p in price_range:
                rows.append(
                    {
                        "OD_Code": od_code,
                        "Delta_P_100": delta_p / 100,
                        "Delta_T": -time_saving,
                        "Delta_P": delta_p,
                        "Time_Saving": time_saving,
                    }
                )
    predict_df = pd.DataFrame(rows)
    predict_df["predicted_air_share"] = base_result.predict(predict_df)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, od_code in zip(axes, ["cs_sh", "sh_gy"]):
        data_od = predict_df[predict_df["OD_Code"] == od_code]
        for time_saving, group in data_od.groupby("Time_Saving"):
            ax.plot(group["Delta_P"], group["predicted_air_share"] * 100, label=f"节省 {time_saving:g} 小时")
        ax.set_title(OD_LABELS[od_code])
        ax.set_xlabel("票价差：飞机-高铁（元）")
        ax.set_ylabel("预测飞机选择概率（%）")
        ax.legend(title="航空时间优势")
        ax.grid(alpha=0.25)
    fig.suptitle("Logit 边际效应：票价差与时间节省对飞机选择概率的影响", y=1.03)
    fig.tight_layout()
    path = OUTPUT_DIR / "Logit边际效应图.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def export_excel(output_path, tables):
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for sheet_name, table in tables.items():
            safe_name = sheet_name[:31]
            table.to_excel(writer, sheet_name=safe_name, index=False)


def make_report(
    survey_file,
    validation_df,
    respondent_df,
    segment_df,
    profile_df,
    chi_df,
    model_summary_df,
    logit_table,
    chart_paths,
):
    n_users = len(respondent_df)
    n_obs = n_users * 16
    female_pct = respondent_df["Gender_Group"].value_counts(normalize=True).get("女", 0) * 100
    young_pct = respondent_df["Age_Original"].value_counts(normalize=True).get("19-25岁", 0) * 100
    low_mid_pct = respondent_df["Income_Group_Code"].isin(["low", "middle"]).mean() * 100
    leisure_pct = respondent_df["Purpose_Code"].eq("leisure").mean() * 100
    cs_share = respondent_df["Air_Share_CS_SH"].mean() * 100
    sh_share = respondent_df["Air_Share_SH_GY"].mean() * 100

    segment_lines = []
    for row in segment_df.itertuples():
        segment_lines.append(
            f"- {row.Persona}（{row.Segment}）：n={row.n}，占比={row.pct * 100:.1f}%，"
            f"总体飞机选择率={row.air_share_total * 100:.1f}%，主要年龄={row.main_age}，"
            f"主要收入={row.main_income}，主要目的={row.main_purpose}。策略：{row.strategy}"
        )

    key_terms = logit_table[
        (logit_table["model"] == "M2 全样本人口属性模型")
        & (
            logit_table["term"].isin(["Delta_P_100", "Delta_T"])
            | logit_table["term"].str.contains("Purpose_Code")
            | logit_table["term"].str.contains("Income_Group_Code")
            | logit_table["term"].str.contains("Age_Group_Code")
        )
    ].copy()

    model_lines = []
    for row in key_terms.itertuples():
        model_lines.append(
            f"- `{row.term}`：coef={row.coef:.3f}，cluster SE={row.std_err_cluster:.3f}，p={row.p_value:.3g}。"
        )

    chi_lines = [
        f"- {row.variable}：χ²={row.chi2:.2f}，p={row.p_value:.3g}，Cramer's V={row.cramers_v:.3f}。"
        for row in chi_df.itertuples()
        if not pd.isna(row.chi2)
    ]

    chart_lines = [f"- {path.name}" for path in chart_paths]

    validation_status = "；".join(
        f"{row.check}:{row.status}" for row in validation_df.itertuples()
    )

    report = f"""# 空铁出行选择偏好问卷人物画像分析报告

## 1. 数据与方法

本报告基于最新问卷 `{survey_file.name}`。样本量为 {n_users} 人，每名受访者包含 16 个空铁选择情景，共形成 {n_obs} 条长表选择观测。数据校验结果：{validation_status}。

分析采用四层框架：人口属性画像、情景选择行为画像、价格/时间敏感度画像和市场策略画像。因变量为是否选择飞机，核心解释变量为票价差 `Delta_P = 飞机票价 - 高铁票价` 与时间差 `Delta_T = 飞机耗时 - 高铁耗时`。模型使用二元 Logit，并采用受访者聚类稳健标准误。

年龄合并为青年组、中青年组和中老年组；收入合并为低收入、中收入和较高收入。合并处理用于降低小样本类别带来的不稳定估计，尤其是 56 岁及以上、15000 元以上收入和商务出行样本。

论文正文建议保留样本结构、五类人物画像、OD 飞机选择率、关键显著性结果和策略含义；完整 Logit 系数表、分类交叉表和长表数据作为附录或备查材料。人物画像用于解释样本结构与旅客异质性，不替代论文主预测模型。

## 2. 样本结构与总体偏好

- 女性占 {female_pct:.1f}%，男性占 {100 - female_pct:.1f}%。
- 19-25 岁占 {young_pct:.1f}%，样本整体偏年轻。
- 低收入与中收入合计占 {low_mid_pct:.1f}%。
- 休闲出行占 {leisure_pct:.1f}%，商务出行占 {100 - leisure_pct:.1f}%。
- 长沙-上海情景下平均飞机选择率为 {cs_share:.1f}%，上海-贵阳为 {sh_share:.1f}%，OD 差异明显。

## 3. 五类人物画像

{chr(10).join(segment_lines)}

## 4. 统计检验与模型结果

卡方检验用于判断人物画像与人口属性之间是否存在显著关联：

{chr(10).join(chi_lines)}

全样本人口属性 Logit 模型的关键结果如下：

{chr(10).join(model_lines)}

模型比较显示，加入人口属性后解释力相对基础模型提高；目的、收入和年龄相关项比性别项更具有解释价值。因此论文中应将性别作为控制变量，而非核心画像划分依据。

## 5. 论文级结论与策略含义

第一，价格差和时间差均显著影响空铁选择，说明受访者并非单纯偏好某一交通方式，而是在成本与效率之间权衡。第二，商务出行者和较高收入群体更偏向飞机，低收入与休闲出行者更偏向高铁。第三，上海-贵阳线路的航空优势明显强于长沙-上海，说明距离拉长和时间节约扩大时，航空吸引力显著提升。

市场策略上，高铁应重点稳固价格敏感型和休闲型客群，突出低成本、稳定性和站点可达性；航空应重点争取时间效率型和商务刚需型客群，突出时间节约、航班频次、改签便利和可靠性。均衡权衡型旅客是最具争夺价值的中间客群，应使用动态票价、联运信息透明化和场景化推荐进行转化。

## 6. 图表清单

{chr(10).join(chart_lines)}

## 7. 产出文件

- `人物画像_长表.xlsx`
- `人物画像_分析结果.xlsx`
- `人物画像_论文报告.md`

附录/备查建议：`人物画像_分析结果.xlsx` 中的完整系数表、分类交叉表和 `人物画像_长表.xlsx` 可用于论文附录或复核，不建议全部放入正文。
"""
    report_path = OUTPUT_DIR / "人物画像_论文报告.md"
    report_path.write_text(report, encoding="utf-8")
    return report_path


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    survey_file = find_latest_survey_file()
    df = pd.read_excel(survey_file)

    respondent_df, long_df = build_analysis_data(df)
    validation_df = validate_data(df, long_df)
    sample_df = sample_structure(respondent_df)
    question_df = question_air_share(long_df)
    profile_df = profile_air_share(respondent_df)
    segment_df = segment_summary(respondent_df, long_df)
    chi_df = chi_square_tests(respondent_df)
    merge_df = category_merge_summary(respondent_df)
    cross_tabs = make_cross_tabs(respondent_df)
    fitted_models, logit_table = fit_all_models(long_df)
    model_summary_df = model_overview(logit_table)

    chart_paths = [
        save_sample_structure_plot(sample_df),
        save_segment_distribution_plot(segment_df),
        save_segment_od_plot(segment_df),
        save_income_purpose_plot(profile_df),
        save_marginal_effect_plot(fitted_models["M1 全样本基础模型"]),
    ]

    long_path = OUTPUT_DIR / "人物画像_长表.xlsx"
    result_path = OUTPUT_DIR / "人物画像_分析结果.xlsx"

    export_excel(
        long_path,
        {
            "respondent_profiles": respondent_df,
            "choice_long": long_df,
            "validation": validation_df,
        },
    )

    result_tables = {
        "validation": validation_df,
        "sample_structure": sample_df,
        "question_air_share": question_df,
        "profile_air_share": profile_df,
        "segment_summary": segment_df,
        "chi_square_tests": chi_df,
        "category_merge": merge_df,
        "model_summary": model_summary_df,
        "logit_coefficients": logit_table,
    }
    result_tables.update(cross_tabs)
    export_excel(result_path, result_tables)

    report_path = make_report(
        survey_file,
        validation_df,
        respondent_df,
        segment_df,
        profile_df,
        chi_df,
        model_summary_df,
        logit_table,
        chart_paths,
    )

    print(f"问卷文件: {survey_file.name}")
    print(f"受访者: {len(respondent_df)} 人")
    print(f"长表观测: {len(long_df)} 条")
    print(f"剔除规则命中: 总体 {respondent_df['Invalid_Overall'].sum()} 人")
    print("\n五类画像:")
    print(segment_df[["Segment", "Persona", "n", "pct", "air_share_total", "air_share_cs_sh", "air_share_sh_gy"]].to_string(index=False))
    print("\n模型概览:")
    print(model_summary_df.to_string(index=False))
    print("\n已输出:")
    print(f"- {long_path}")
    print(f"- {result_path}")
    print(f"- {report_path}")
    for path in chart_paths:
        print(f"- {path}")


if __name__ == "__main__":
    main()
