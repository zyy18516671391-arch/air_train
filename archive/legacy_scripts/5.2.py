import pandas as pd
import re
import statsmodels.api as sm

# 1. 设置路径
file_path = '360368994_按文本_空铁出行选择偏好调查_101_101.xlsx'

# 2. 读取并转换数据
df_orig = pd.read_excel(file_path)
sp_columns = df_orig.columns[10:26]  # 第5-20题，16道情景题完整保留
processed_rows = []

for index, row in df_orig.iterrows():
    user_id = row['序号']
    for col in sp_columns:
        # 提取所有数字
        nums = re.findall(r'\d+\.?\d*', col)
        # 跳过第一个数字（题号），取后面的4个有效数值：飞机票价、飞机时间、高铁票价、高铁时间
        if len(nums) >= 5:  # 题号+4个有效数值，至少5个数字才是有效题目
            p_air, t_air, p_rail, t_rail = map(float, nums[1:5])  # 跳过题号nums[0]，取nums[1]到nums[4]
            # 因变量：选飞机=1，选高铁=0
            choice = 1 if '飞机' in str(row[col]) else 0
            # 提取题号
            question_num = int(nums[0])

            processed_rows.append({
                'User_ID': user_id,
                'Question_Num': question_num,
                'Choice': choice,
                'Delta_P': p_air - p_rail,  # 价格差：飞机票价 - 高铁票价（元）
                'Delta_T': t_air - t_rail  # 时间差：飞机耗时 - 高铁耗时（小时）
            })

df_long = pd.DataFrame(processed_rows)

# 3. 不做任何样本剔除，直接使用所有101个受访者的全部1616个观测值
df_clean = df_long.copy()

# 4. 量纲优化：价格转为百元单位，解决系数压缩问题
df_clean['Delta_P_100'] = df_clean['Delta_P'] / 100

# 5. 二元Logistic回归
X = df_clean[['Delta_P_100', 'Delta_T']]
X = sm.add_constant(X)  # 加入常数项ASC
Y = df_clean['Choice']

result = sm.Logit(Y, X).fit()

# 6. 结果输出
print(f"\n===== 数据使用说明 =====")
print(f"原始受访者人数：{len(df_orig)} 人")
print(f"最终有效观测值数量：{len(df_clean)} 个")

print("\n===== 二元Logit回归结果 =====")
print(result.summary())

# 7. 测算旅客边际时间价值VOT
beta_p = result.params['Delta_P_100']
beta_t = result.params['Delta_T']
if beta_p != 0:
    # 公式：VOT = |(时间系数/价格系数)*100|，把百元单位转回元
    vot = abs((beta_t / beta_p) * 100)
    print(f"\n===== 核心研究结论 =====")
    print(f">>> 测算的旅客边际时间价值 (VOT): {vot:.2f} 元/小时")
    print(f">>> 票价敏感系数 β_p: {beta_p:.4f}")
    print(f">>> 时间敏感系数 β_t: {beta_t:.4f}")