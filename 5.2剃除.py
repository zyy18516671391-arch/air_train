import pandas as pd
import re
import statsmodels.api as sm

# 1. 设置路径
file_path = '360368994_按文本_空铁出行选择偏好调查_101_101.xlsx'

# 2. 读取并转换数据
df_orig = pd.read_excel(file_path)
sp_columns = df_orig.columns[10:26]  # 第5-20题，16道SP情景题完整保留
processed_rows = []

for index, row in df_orig.iterrows():
    user_id = row['序号']
    for col in sp_columns:
        # 提取题目内所有数字
        nums = re.findall(r'\d+\.?\d*', col)
        # 跳过第一个数字（题号），取后4个有效数值：飞机票价、飞机耗时、高铁票价、高铁耗时
        if len(nums) >= 5:
            p_air, t_air, p_rail, t_rail = map(float, nums[1:5])
            # 因变量编码：选飞机=1，选高铁=0
            choice = 1 if '飞机' in str(row[col]) else 0
            question_num = int(nums[0])

            processed_rows.append({
                'User_ID': user_id,
                'Question_Num': question_num,
                'Choice': choice,
                'Delta_P': p_air - p_rail,  # 核心自变量：票价差（飞机-高铁，单位：元）
                'Delta_T': t_air - t_rail  # 核心自变量：时间差（飞机-高铁，单位：小时）
            })

df_long = pd.DataFrame(processed_rows)

# 3. 无效样本剔除：剔除第12题、第20题选高铁的无效受访者
# 剔除逻辑：两道题均为飞机「票价不劣于高铁+耗时显著更短」的绝对占优情景，选高铁为无效乱填，剔除该受访者全部数据
# 步骤1：定位无效受访者ID
bad_user_12 = df_long[(df_long['Question_Num'] == 12) & (df_long['Choice'] == 0)]['User_ID'].unique()
bad_user_20 = df_long[(df_long['Question_Num'] == 20) & (df_long['Choice'] == 0)]['User_ID'].unique()
# 合并去重，得到所有无效受访者
bad_users_all = list(set(bad_user_12) | set(bad_user_20))

# 步骤2：剔除无效受访者，保留有效样本
df_clean = df_long[~df_long['User_ID'].isin(bad_users_all)].copy()

# 4. 量纲优化：票价差转为百元单位，避免系数压缩，提升解读性
df_clean['Delta_P_100'] = df_clean['Delta_P'] / 100

# 5. 二元Logistic回归建模
X = df_clean[['Delta_P_100', 'Delta_T']]
X = sm.add_constant(X)  # 加入常数项（航空固有偏好ASC）
Y = df_clean['Choice']

result = sm.Logit(Y, X).fit()

# 6. 结果输出
print(f"\n===== 样本清洗结果 =====")
print(f"原始受访者总人数：{len(df_orig)} 人")
print(f"剔除无效受访者人数：{len(bad_users_all)} 人")
print(f"最终有效受访者人数：{len(df_orig) - len(bad_users_all)} 人")
print(f"最终有效观测值数量：{len(df_clean)} 个")
print(f"剔除的无效受访者ID：{bad_users_all}")

print("\n===== 二元Logit回归结果 =====")
print(result.summary())

# 7. 旅客边际时间价值（VOT）测算
beta_p = result.params['Delta_P_100']
beta_t = result.params['Delta_T']
if beta_p != 0:
    # 公式：VOT = |(时间系数/票价系数)*100|，将百元单位转回元，得到元/小时
    vot = abs((beta_t / beta_p) * 100)
    print(f"\n===== 核心研究结论 =====")
    print(f">>> 测算的旅客边际时间价值 (VOT): {vot:.2f} 元/小时")
    print(f">>> 票价敏感系数 β_p: {beta_p:.4f}")
    print(f">>> 时间敏感系数 β_t: {beta_t:.4f}")