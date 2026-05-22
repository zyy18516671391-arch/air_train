import re
from pathlib import Path

import pandas as pd
import statsmodels.api as sm


AIR_CHOICE = "\u98de\u673a"
SURVEY_FILE_PATTERN = "*101_101.xlsx"

OD_CONFIGS = [
    {"name": "\u957f\u6c99-\u4e0a\u6d77", "uid": "cs_sh", "questions": range(5, 13)},
    {"name": "\u4e0a\u6d77-\u8d35\u9633", "uid": "sh_gy", "questions": range(13, 21)},
]


def find_survey_file():
    files = sorted(Path(".").glob(SURVEY_FILE_PATTERN))
    if not files:
        raise FileNotFoundError(f"\u672a\u627e\u5230\u95ee\u5377\u6587\u4ef6: {SURVEY_FILE_PATTERN}")
    return files[0]


def build_long_data(df_orig, questions):
    rows = []
    sp_columns = df_orig.columns[10:26]
    questions = set(questions)

    for _, row in df_orig.iterrows():
        user_id = row.iloc[0]
        for col in sp_columns:
            nums = re.findall(r"\d+\.?\d*", str(col))
            if len(nums) < 5:
                continue

            question_num = int(float(nums[0]))
            if question_num not in questions:
                continue

            p_air, t_air, p_rail, t_rail = map(float, nums[1:5])
            rows.append(
                {
                    "User_ID": user_id,
                    "Question_Num": question_num,
                    "Choice": 1 if AIR_CHOICE in str(row[col]) else 0,
                    "Delta_P": p_air - p_rail,
                    "Delta_T": t_air - t_rail,
                }
            )

    return pd.DataFrame(rows)


def run_logit(df_clean):
    df_clean = df_clean.copy()
    df_clean["Delta_P_100"] = df_clean["Delta_P"] / 100
    x = sm.add_constant(df_clean[["Delta_P_100", "Delta_T"]])
    y = df_clean["Choice"]
    return sm.Logit(y, x).fit()


def print_result(name, uid, df_clean, result):
    beta_p = result.params["Delta_P_100"]
    beta_t = result.params["Delta_T"]
    const = result.params["const"]
    vot = abs((beta_t / beta_p) * 100) if beta_p != 0 else None

    print("\n" + "=" * 80)
    print(f"OD: {name} ({uid})")
    print("\u6570\u636e\u5904\u7406: \u4e0d\u5254\u9664\u65e0\u6548\u6837\u672c")
    print(f"\u6709\u6548\u89c2\u6d4b\u6570: {len(df_clean)}")
    print(f"\u53d7\u8bbf\u8005\u6570: {df_clean['User_ID'].nunique()}")
    print("\n===== \u4e8c\u5143 Logit \u56de\u5f52\u7ed3\u679c =====")
    print(result.summary())
    print("\n===== \u7f51\u9875\u9ed8\u8ba4\u8f93\u5165\u503c =====")
    print(f"const = {const:.6f}")
    print(f"beta_p = {beta_p:.6f}")
    print(f"beta_t = {beta_t:.6f}")
    if vot is not None:
        print(f"VOT = {vot:.6f} \u5143/\u5c0f\u65f6")


def main():
    survey_file = find_survey_file()
    df_orig = pd.read_excel(survey_file)

    print(f"\u95ee\u5377\u6587\u4ef6: {survey_file}")
    print(f"\u539f\u59cb\u53d7\u8bbf\u8005\u6570: {len(df_orig)}")

    for config in OD_CONFIGS:
        df_long = build_long_data(df_orig, config["questions"])
        result = run_logit(df_long)
        print_result(config["name"], config["uid"], df_long, result)


if __name__ == "__main__":
    main()
