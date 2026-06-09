import re
from pathlib import Path

import pandas as pd
import statsmodels.api as sm


AIR_CHOICE = "\u98de\u673a"
SURVEY_FILE_PATTERN = "*101_101.xlsx"

OD_CONFIGS = [
    {
        "name": "\u957f\u6c99-\u4e0a\u6d77",
        "uid": "cs_sh",
        "questions": range(5, 13),
        "invalid_questions": {12},
    },
    {
        "name": "\u4e0a\u6d77-\u8d35\u9633",
        "uid": "sh_gy",
        "questions": range(13, 21),
        "invalid_questions": {20},
    },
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
                    "Choice_Text": str(row[col]).strip(),
                    "Air_Price": p_air,
                    "Air_Time": t_air,
                    "Rail_Price": p_rail,
                    "Rail_Time": t_rail,
                    "Delta_P": p_air - p_rail,
                    "Delta_T": t_air - t_rail,
                }
            )

    return pd.DataFrame(rows)


def drop_invalid_users(df_long, invalid_questions):
    invalid_users = df_long[
        df_long["Question_Num"].isin(invalid_questions) & (df_long["Choice"] == 0)
    ]["User_ID"].unique()
    df_clean = df_long[~df_long["User_ID"].isin(invalid_users)].copy()
    return df_clean, invalid_users


def run_logit(df_clean):
    df_model = df_clean.copy()
    df_model["Delta_P_100"] = df_model["Delta_P"] / 100
    x = sm.add_constant(df_model[["Delta_P_100", "Delta_T"]])
    y = df_model["Choice"]
    return sm.Logit(y, x).fit()


def summarize_result(model_type, model_name, od_name, od_uid, mode, df_raw, df_model, invalid_users, result):
    beta_p = result.params["Delta_P_100"]
    beta_t = result.params["Delta_T"]
    vot = abs((beta_t / beta_p) * 100) if beta_p != 0 else float("nan")

    return {
        "Model_Type": model_type,
        "Model_Name": model_name,
        "OD": od_name,
        "OD_UID": od_uid,
        "Mode": mode,
        "Raw_Obs": len(df_raw),
        "Model_Obs": len(df_model),
        "Raw_Users": df_raw["User_ID"].nunique(),
        "Model_Users": df_model["User_ID"].nunique(),
        "Dropped_Users": len(invalid_users),
        "Dropped_User_IDs": ",".join(map(str, invalid_users)),
        "Air_Share": df_model["Choice"].mean(),
        "const": result.params["const"],
        "beta_p": beta_p,
        "beta_t": beta_t,
        "p_const": result.pvalues["const"],
        "p_beta_p": result.pvalues["Delta_P_100"],
        "p_beta_t": result.pvalues["Delta_T"],
        "Pseudo_R2": result.prsquared,
        "Log_Likelihood": result.llf,
        "LLR_pvalue": result.llr_pvalue,
        "AIC": result.aic,
        "BIC": result.bic,
        "VOT": vot,
    }


def print_result(summary, result):
    print("\n" + "=" * 90)
    print(f"模型类型: {summary['Model_Type']}")
    print(f"模型名称: {summary['Model_Name']}")
    print(f"OD: {summary['OD']} ({summary['OD_UID']})")
    print(f"\u6570\u636e\u5904\u7406: {summary['Mode']}")
    print(f"\u539f\u59cb\u89c2\u6d4b\u6570: {summary['Raw_Obs']}")
    print(f"\u5efa\u6a21\u89c2\u6d4b\u6570: {summary['Model_Obs']}")
    print(f"\u539f\u59cb\u53d7\u8bbf\u8005\u6570: {summary['Raw_Users']}")
    print(f"\u5efa\u6a21\u53d7\u8bbf\u8005\u6570: {summary['Model_Users']}")
    print(f"\u5254\u9664\u53d7\u8bbf\u8005\u6570: {summary['Dropped_Users']}")
    if summary["Dropped_User_IDs"]:
        print(f"\u5254\u9664\u53d7\u8bbf\u8005 ID: {summary['Dropped_User_IDs']}")
    print(f"\u6c11\u822a\u9009\u62e9\u5360\u6bd4: {summary['Air_Share']:.2%}")
    print("\n===== \u4e8c\u5143 Logit \u56de\u5f52\u7ed3\u679c =====")
    print(result.summary())
    print("\n===== \u5173\u952e\u53c2\u6570 =====")
    print(f"const = {summary['const']:.6f} (p={summary['p_const']:.4g})")
    print(f"beta_p = {summary['beta_p']:.6f} (p={summary['p_beta_p']:.4g})")
    print(f"beta_t = {summary['beta_t']:.6f} (p={summary['p_beta_t']:.4g})")
    print(f"Pseudo R2 = {summary['Pseudo_R2']:.6f}")
    print(f"Log-Likelihood = {summary['Log_Likelihood']:.6f}")
    print(f"LLR p-value = {summary['LLR_pvalue']:.4g}")
    print(f"AIC = {summary['AIC']:.6f}")
    print(f"BIC = {summary['BIC']:.6f}")
    print(f"VOT = {summary['VOT']:.6f} \u5143/\u5c0f\u65f6")


def main():
    survey_file = find_survey_file()
    df_orig = pd.read_excel(survey_file)

    od_long_data = []
    summaries = []

    print(f"\u95ee\u5377\u6587\u4ef6: {survey_file}")
    print(f"\u539f\u59cb\u53d7\u8bbf\u8005\u6570: {len(df_orig)}")

    for config in OD_CONFIGS:
        df_long = build_long_data(df_orig, config["questions"])
        df_long.insert(0, "OD_UID", config["uid"])
        df_long.insert(1, "OD", config["name"])
        od_long_data.append((config, df_long))

        mode = "\u6309\u672c OD \u65e0\u6548\u9898\u5254\u9664\u6837\u672c"
        df_model, invalid_users = drop_invalid_users(df_long, config["invalid_questions"])
        result = run_logit(df_model)
        summary = summarize_result(
            "\u5206 OD \u5254\u9664\u5206\u6790",
            f"{config['name']} - {mode}",
            config["name"],
            config["uid"],
            mode,
            df_long,
            df_model,
            invalid_users,
            result,
        )
        summaries.append(summary)
        print_result(summary, result)

    df_all_raw = pd.concat([df_long for _, df_long in od_long_data], ignore_index=True)
    total_invalid_users = (
        df_all_raw[df_all_raw["Question_Num"].isin({12, 20}) & (df_all_raw["Choice"] == 0)]["User_ID"]
        .drop_duplicates()
        .to_numpy()
    )
    df_all_clean = df_all_raw[~df_all_raw["User_ID"].isin(total_invalid_users)].copy()
    total_result = run_logit(df_all_clean)
    total_summary = summarize_result(
        "\u603b\u4f53\u5254\u9664\u5206\u6790",
        "\u4e24\u4e2a OD \u5408\u5e76 - \u7b2c12/20\u9898\u65e0\u6548\u6837\u672c\u5254\u9664",
        "\u603b\u4f53",
        "pooled",
        "\u603b\u4f53\u5254\u9664\u65e0\u6548\u6837\u672c",
        df_all_raw,
        df_all_clean,
        total_invalid_users,
        total_result,
    )
    summaries.insert(0, total_summary)
    print_result(total_summary, total_result)

    long_output = Path("\u6570\u636e\u5904\u7406_\u957f\u8868.xlsx")
    summary_output = Path("\u6570\u636e\u5904\u7406_\u56de\u5f52\u7ed3\u679c\u6c47\u603b.xlsx")

    with pd.ExcelWriter(long_output) as writer:
        df_all_raw.to_excel(writer, sheet_name="\u5168\u90e8\u957f\u8868", index=False)
        df_all_clean.to_excel(writer, sheet_name="\u603b\u4f53\u5254\u9664\u540e\u957f\u8868", index=False)
        for config, df_long in od_long_data:
            df_long.to_excel(writer, sheet_name=config["uid"], index=False)

    summary_columns = [
        "Model_Type",
        "Model_Name",
        "OD",
        "OD_UID",
        "Mode",
        "Raw_Users",
        "Model_Users",
        "Dropped_Users",
        "Raw_Obs",
        "Model_Obs",
        "Air_Share",
        "const",
        "beta_p",
        "beta_t",
        "p_const",
        "p_beta_p",
        "p_beta_t",
        "Pseudo_R2",
        "Log_Likelihood",
        "LLR_pvalue",
        "AIC",
        "BIC",
        "VOT",
        "Dropped_User_IDs",
    ]
    pd.DataFrame(summaries)[summary_columns].to_excel(summary_output, index=False)

    print("\n" + "=" * 90)
    print(f"\u957f\u8868\u6570\u636e\u5df2\u8f93\u51fa: {long_output}")
    print(f"\u56de\u5f52\u7ed3\u679c\u6c47\u603b\u5df2\u8f93\u51fa: {summary_output}")


if __name__ == "__main__":
    main()
