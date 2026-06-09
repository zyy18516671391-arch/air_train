import re
from pathlib import Path

import pandas as pd
import statsmodels.api as sm


AIR_CHOICE = "民航"
OD_FILE_PATTERNS = {
    "cs_sh": {
        "name": "长沙-上海",
        "pattern": "*长沙*上海*100_100.xlsx",
    },
    "sh_gy": {
        "name": "上海-贵阳",
        "pattern": "*上海*贵阳*100_100.xlsx",
    },
}


def find_latest_file(pattern):
    files = sorted(Path(".").glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError(f"未找到匹配文件: {pattern}")
    return files[0]


def parse_sp_attributes(question_text):
    text = str(question_text).replace(" ", "")
    pattern = (
        r"民航[:：]全程票价(?P<air_price>\d+(?:\.\d+)?)元，"
        r"全程耗时(?P<air_time>\d+(?:\.\d+)?)小时[;；]"
        r"高铁[:：]全程票价(?P<rail_price>\d+(?:\.\d+)?)元，"
        r"全程耗时(?P<rail_time>\d+(?:\.\d+)?)小时"
    )
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"无法解析 SP 题目属性: {question_text}")

    return {key: float(value) for key, value in match.groupdict().items()}


def get_question_number(question_text):
    match = re.match(r"\s*(\d+)", str(question_text))
    if not match:
        raise ValueError(f"无法解析题号: {question_text}")
    return int(match.group(1))


def build_long_data(file_path, od_uid, od_name):
    df = pd.read_excel(file_path)
    sp_columns = df.columns[11:23]
    rows = []

    for _, row in df.iterrows():
        respondent_id = row["序号"] if "序号" in df.columns else row.iloc[0]

        for col in sp_columns:
            attrs = parse_sp_attributes(col)
            choice_text = str(row[col]).strip()

            rows.append(
                {
                    "OD_UID": od_uid,
                    "OD": od_name,
                    "File": file_path.name,
                    "User_ID": respondent_id,
                    "Respondent_Key": f"{od_uid}_{respondent_id}",
                    "Question_Num": get_question_number(col),
                    "Choice": 1 if AIR_CHOICE in choice_text else 0,
                    "Choice_Text": choice_text,
                    "Air_Price": attrs["air_price"],
                    "Air_Time": attrs["air_time"],
                    "Rail_Price": attrs["rail_price"],
                    "Rail_Time": attrs["rail_time"],
                    "Delta_P": attrs["air_price"] - attrs["rail_price"],
                    "Delta_T": attrs["air_time"] - attrs["rail_time"],
                }
            )

    return pd.DataFrame(rows)


def run_logit(df_long):
    df_model = df_long.copy()
    df_model["Delta_P_100"] = df_model["Delta_P"] / 100

    x = sm.add_constant(df_model[["Delta_P_100", "Delta_T"]])
    y = df_model["Choice"]
    return sm.Logit(y, x).fit()


def extract_result(result):
    beta_p = result.params["Delta_P_100"]
    beta_t = result.params["Delta_T"]
    vot = abs((beta_t / beta_p) * 100) if beta_p != 0 else float("nan")

    return {
        "const": result.params["const"],
        "beta_p": beta_p,
        "beta_t": beta_t,
        "p_const": result.pvalues["const"],
        "p_beta_p": result.pvalues["Delta_P_100"],
        "p_beta_t": result.pvalues["Delta_T"],
        "pseudo_r2": result.prsquared,
        "llf": result.llf,
        "llnull": result.llnull,
        "llr_pvalue": result.llr_pvalue,
        "aic": result.aic,
        "bic": result.bic,
        "vot": vot,
    }


def print_result(title, df_long, result):
    values = extract_result(result)

    print("\n" + "=" * 90)
    print(title)
    print(f"受访者数: {df_long['Respondent_Key'].nunique()}")
    print(f"有效观测数: {len(df_long)}")
    print(f"民航选择占比: {df_long['Choice'].mean():.2%}")
    print("\n===== 二元 Logistic 回归结果 =====")
    print(result.summary())
    print("\n===== 关键参数 =====")
    print(f"const = {values['const']:.6f} (p={values['p_const']:.4g})")
    print(f"beta_p = {values['beta_p']:.6f} (p={values['p_beta_p']:.4g})")
    print(f"beta_t = {values['beta_t']:.6f} (p={values['p_beta_t']:.4g})")
    print(f"Pseudo R2 = {values['pseudo_r2']:.6f}")
    print(f"Log-Likelihood = {values['llf']:.6f}")
    print(f"LLR p-value = {values['llr_pvalue']:.4g}")
    print(f"AIC = {values['aic']:.6f}")
    print(f"BIC = {values['bic']:.6f}")
    print(f"VOT = {values['vot']:.6f} 元/小时")


def main():
    all_long_data = []

    for od_uid, config in OD_FILE_PATTERNS.items():
        file_path = find_latest_file(config["pattern"])
        df_long = build_long_data(file_path, od_uid, config["name"])
        all_long_data.append(df_long)

        print(f"\n读取文件: {file_path}")
        result = run_logit(df_long)
        print_result(f"OD: {config['name']} ({od_uid})", df_long, result)

    df_all = pd.concat(all_long_data, ignore_index=True)
    pooled_result = run_logit(df_all)
    print_result("合并总体模型（两个 OD 合并）", df_all, pooled_result)

    output_file = Path("5.6_long_data.xlsx")
    df_all.to_excel(output_file, index=False)
    print(f"\n长表数据已输出: {output_file}")


if __name__ == "__main__":
    main()
