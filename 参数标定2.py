import argparse
import re
from pathlib import Path

import pandas as pd
import statsmodels.api as sm


SURVEY_FILE_PATTERN = "*按文本*空铁出行选择偏好调查*.xlsx"
AIR_CHOICES = ("飞机", "民航")

OD_CONFIGS = [
    {
        "uid": "cs_sh",
        "name": "长沙-上海",
        "questions": range(5, 13),
        "invalid_questions": {12},
    },
    {
        "uid": "sh_gy",
        "name": "上海-贵阳",
        "questions": range(13, 21),
        "invalid_questions": {20},
    },
]


def find_latest_survey_file(pattern=SURVEY_FILE_PATTERN):
    files = sorted(Path(".").glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"未找到问卷数据表: {pattern}")
    return files[0]


def parse_sp_column(column_name):
    nums = re.findall(r"\d+\.?\d*", str(column_name))
    if len(nums) < 5:
        return None

    question_num = int(float(nums[0]))
    air_price, air_time, rail_price, rail_time = map(float, nums[1:5])
    return {
        "Question_Num": question_num,
        "Air_Price": air_price,
        "Air_Time": air_time,
        "Rail_Price": rail_price,
        "Rail_Time": rail_time,
        "Delta_P": air_price - rail_price,
        "Delta_T": air_time - rail_time,
    }


def is_air_choice(value):
    text = str(value)
    return any(choice in text for choice in AIR_CHOICES)


def build_long_data(df_orig, questions=None):
    question_set = set(questions) if questions is not None else None
    sp_columns = df_orig.columns[10:26]
    rows = []

    for _, row in df_orig.iterrows():
        user_id = row.iloc[0]
        for col in sp_columns:
            attrs = parse_sp_column(col)
            if attrs is None:
                continue

            question_num = attrs["Question_Num"]
            if question_set is not None and question_num not in question_set:
                continue

            rows.append(
                {
                    "User_ID": user_id,
                    "Question_Num": question_num,
                    "Choice": 1 if is_air_choice(row[col]) else 0,
                    "Choice_Text": str(row[col]).strip(),
                    **attrs,
                }
            )

    return pd.DataFrame(rows)


def drop_invalid_users(df_long, invalid_questions):
    invalid_users = df_long[
        df_long["Question_Num"].isin(invalid_questions) & (df_long["Choice"] == 0)
    ]["User_ID"].unique()
    df_clean = df_long[~df_long["User_ID"].isin(invalid_users)].copy()
    return df_clean, sorted(invalid_users)


def drop_single_mode_users(df_long):
    choice_span = df_long.groupby("User_ID")["Choice"].agg(["min", "max"])
    all_air_users = choice_span[
        (choice_span["min"] == 1) & (choice_span["max"] == 1)
    ].index.tolist()
    all_rail_users = choice_span[
        (choice_span["min"] == 0) & (choice_span["max"] == 0)
    ].index.tolist()
    single_mode_users = sorted(set(all_air_users) | set(all_rail_users))
    df_clean = df_long[~df_long["User_ID"].isin(single_mode_users)].copy()
    return df_clean, sorted(all_air_users), sorted(all_rail_users)


def apply_drop_rules(df_long, invalid_questions):
    df_clean, invalid_users = drop_invalid_users(df_long, invalid_questions)
    df_clean, all_air_users, all_rail_users = drop_single_mode_users(df_clean)
    removed_users = sorted(set(invalid_users) | set(all_air_users) | set(all_rail_users))
    return {
        "df_clean": df_clean,
        "removed_users": removed_users,
        "invalid_question_users": invalid_users,
        "all_air_users": all_air_users,
        "all_rail_users": all_rail_users,
    }


def run_logit(df_model):
    df_model = df_model.copy()
    df_model["Delta_P_100"] = df_model["Delta_P"] / 100
    x = sm.add_constant(df_model[["Delta_P_100", "Delta_T"]])
    y = df_model["Choice"]
    return sm.Logit(y, x).fit(disp=False)


def extract_result(result):
    beta_p = result.params["Delta_P_100"]
    beta_t = result.params["Delta_T"]
    vot = abs((beta_t / beta_p) * 100) if beta_p != 0 else float("nan")
    return {
        "const": result.params["const"],
        "beta_p": beta_p,
        "beta_t": beta_t,
        "vot": vot,
        "p_const": result.pvalues["const"],
        "p_beta_p": result.pvalues["Delta_P_100"],
        "p_beta_t": result.pvalues["Delta_T"],
        "pseudo_r2": result.prsquared,
        "llf": result.llf,
        "llnull": result.llnull,
        "llr_pvalue": result.llr_pvalue,
        "aic": result.aic,
        "bic": result.bic,
    }


def format_p(value):
    return "<0.001" if value < 0.001 else f"{value:.3f}"


def make_model_specs(df_all):
    bad_all_questions = set().union(*(cfg["invalid_questions"] for cfg in OD_CONFIGS))
    all_drop = apply_drop_rules(df_all, bad_all_questions)

    specs = [
        {
            "uid": "overall_no_drop",
            "scope": "总体",
            "model_name": "总体模型（不剔除）",
            "df_raw": df_all,
            "df_model": df_all,
            "invalid_users": [],
            "invalid_question_users": [],
            "all_air_users": [],
            "all_rail_users": [],
        },
        {
            "uid": "overall_drop",
            "scope": "总体",
            "model_name": "总体模型（剔除）",
            "df_raw": df_all,
            "df_model": all_drop["df_clean"],
            "invalid_users": all_drop["removed_users"],
            "invalid_question_users": all_drop["invalid_question_users"],
            "all_air_users": all_drop["all_air_users"],
            "all_rail_users": all_drop["all_rail_users"],
        },
    ]

    for cfg in OD_CONFIGS:
        df_od = df_all[df_all["Question_Num"].isin(cfg["questions"])].copy()
        od_drop = apply_drop_rules(df_od, cfg["invalid_questions"])
        specs.extend(
            [
                {
                    "uid": f"{cfg['uid']}_no_drop",
                    "scope": cfg["name"],
                    "model_name": "分 OD 模型（不剔除）",
                    "df_raw": df_od,
                    "df_model": df_od,
                    "invalid_users": [],
                    "invalid_question_users": [],
                    "all_air_users": [],
                    "all_rail_users": [],
                },
                {
                    "uid": f"{cfg['uid']}_drop",
                    "scope": cfg["name"],
                    "model_name": "分 OD 模型（剔除）",
                    "df_raw": df_od,
                    "df_model": od_drop["df_clean"],
                    "invalid_users": od_drop["removed_users"],
                    "invalid_question_users": od_drop["invalid_question_users"],
                    "all_air_users": od_drop["all_air_users"],
                    "all_rail_users": od_drop["all_rail_users"],
                },
            ]
        )

    return specs


def summarize_model(spec):
    result = run_logit(spec["df_model"])
    values = extract_result(result)
    return {
        "uid": spec["uid"],
        "scope": spec["scope"],
        "model_name": spec["model_name"],
        "raw_obs": len(spec["df_raw"]),
        "model_obs": len(spec["df_model"]),
        "raw_users": spec["df_raw"]["User_ID"].nunique(),
        "model_users": spec["df_model"]["User_ID"].nunique(),
        "invalid_user_count": len(spec["invalid_users"]),
        "invalid_users": ", ".join(map(str, spec["invalid_users"])),
        "invalid_question_user_count": len(spec.get("invalid_question_users", [])),
        "all_air_user_count": len(spec.get("all_air_users", [])),
        "all_air_users": ", ".join(map(str, spec.get("all_air_users", []))),
        "all_rail_user_count": len(spec.get("all_rail_users", [])),
        "all_rail_users": ", ".join(map(str, spec.get("all_rail_users", []))),
        "air_share": spec["df_model"]["Choice"].mean(),
        **values,
    }


def print_summary(summary):
    print("\n" + "=" * 88)
    print(f"{summary['scope']} | {summary['model_name']}")
    print(
        "样本: "
        f"原始观测 {summary['raw_obs']}，建模观测 {summary['model_obs']}；"
        f"原始受访者 {summary['raw_users']}，建模受访者 {summary['model_users']}；"
        f"剔除 {summary['invalid_user_count']} 人"
        f"（无效题 {summary['invalid_question_user_count']}，"
        f"全选民航 {summary['all_air_user_count']}，"
        f"全选高铁 {summary['all_rail_user_count']}）"
    )
    if summary["invalid_users"]:
        print(f"剔除受访者 ID: {summary['invalid_users']}")
    if summary["all_air_users"]:
        print(f"全选民航受访者 ID: {summary['all_air_users']}")
    if summary["all_rail_users"]:
        print(f"全选高铁受访者 ID: {summary['all_rail_users']}")
    print(f"民航选择占比: {summary['air_share']:.2%}")
    print(
        "参数: "
        f"const={summary['const']:.6f}, "
        f"beta_p={summary['beta_p']:.6f}, "
        f"beta_t={summary['beta_t']:.6f}, "
        f"VOT={summary['vot']:.2f} 元/小时"
    )
    print(
        "检验: "
        f"p_const={format_p(summary['p_const'])}, "
        f"p_beta_p={format_p(summary['p_beta_p'])}, "
        f"p_beta_t={format_p(summary['p_beta_t'])}, "
        f"Pseudo R2={summary['pseudo_r2']:.3f}, "
        f"LLR p-value={format_p(summary['llr_pvalue'])}"
    )


def print_cal4_defaults(summary_df):
    print("\n" + "=" * 88)
    print("可复制到份额计算/cal4 的模型默认值:")
    for _, row in summary_df.iterrows():
        print(
            f"{row['scope']} | {row['model_name']}: "
            "{"
            f"\"const\": {row['const']:.6f}, "
            f"\"beta_p\": {row['beta_p']:.6f}, "
            f"\"beta_t\": {row['beta_t']:.6f}, "
            f"\"vot\": {row['vot']:.6f}"
            "}"
        )


def main():
    parser = argparse.ArgumentParser(description="空铁 SP 问卷参数标定")
    parser.add_argument("--file", type=Path, help="指定问卷 Excel 文件；默认读取最新综合问卷")
    parser.add_argument("--output-dir", type=Path, default=Path("."), help="结果输出目录")
    parser.add_argument("--no-excel", action="store_true", help="只在终端输出，不写 Excel")
    args = parser.parse_args()

    survey_file = args.file if args.file else find_latest_survey_file()
    df_orig = pd.read_excel(survey_file)
    df_all = build_long_data(df_orig)

    if df_all.empty:
        raise ValueError("没有解析到 SP 题数据，请检查问卷列位置和题干格式。")

    print(f"问卷文件: {survey_file}")
    print(f"原始受访者: {len(df_orig)} 人")
    print(f"长表观测: {len(df_all)} 条")

    summaries = []
    for spec in make_model_specs(df_all):
        summary = summarize_model(spec)
        summaries.append(summary)
        print_summary(summary)

    summary_df = pd.DataFrame(summaries)
    print_cal4_defaults(summary_df)

    if not args.no_excel:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        long_path = args.output_dir / "参数标定_长表.xlsx"
        summary_path = args.output_dir / "参数标定_回归结果汇总.xlsx"
        df_all.to_excel(long_path, index=False)
        summary_df.to_excel(summary_path, index=False)
        print("\n已输出:")
        print(f"- {long_path}")
        print(f"- {summary_path}")


if __name__ == "__main__":
    main()
