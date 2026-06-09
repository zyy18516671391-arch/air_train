import pandas as pd
import re

# 1. 读取原始Excel数据 (请确保文件名与你本地的文件名一致)
file_path = '355427672_按文本_空铁出行选择偏好调查_107_107.xlsx'
df = pd.read_excel(file_path, engine='openpyxl')

# 打印列名以便调试
print("=" * 80)
print("检测到的列名（共{}列）:".format(len(df.columns)))
for i, col in enumerate(df.columns):
    print(f"  {i}: '{col}'")
print("=" * 80)

# 清理列名：去除首尾空格
df.columns = df.columns.str.strip()

# 2. 定义正则表达式，用于精准提取复杂表头中的属性数值
plane_pattern = re.compile(r'✈️.*?飞机.*?票价(\d+)元.*?总时间([\d\.]+)小时.*?接驳([\d\.]+)小时.*?疲劳度(\d+)')
train_pattern = re.compile(r'🚄.*?高铁.*?票价(\d+)元.*?总时间([\d\.]+)小时.*?接驳([\d\.]+)小时.*?疲劳度(\d+)')

# 准备存储列表（仅保留每题一行的差值数据）
diff_format_data = []

# 动态识别基本信息列
expected_basic_cols = ['序号', '性别', '年龄', '月收入', '出行目的']
available_basic_cols = [col for col in expected_basic_cols if col in df.columns]

if not available_basic_cols:
    print("\n⚠ 警告：未找到预期的基本信息列！")
    print(f"   期望的列: {expected_basic_cols}")
    print("   请根据上面打印的实际列名，修改下面的列名配置\n")
    raise KeyError(f"未找到任何预期列。实际列名见上方输出")
else:
    missing = [col for col in expected_basic_cols if col not in available_basic_cols]
    if missing:
        print(f"\n⚠ 部分列缺失: {missing}")
    print(f"✓ 找到的基本信息列: {available_basic_cols}")

# 找到最后一个基本信息列的索引
basic_col_indices = [df.columns.get_loc(col) for col in available_basic_cols]
last_basic_idx = max(basic_col_indices)
choice_cols = df.columns[last_basic_idx + 1:]

print(f"✓ 基本信息列范围: 0-{last_basic_idx}")
print(f"✓ 选择题列数量: {len(choice_cols)}")
print("-" * 80)

success_count = 0
skip_count = 0

for index, row in df.iterrows():
    respondent_id = row['序号'] if '序号' in df.columns else row.iloc[0]

    for task_idx, col_name in enumerate(choice_cols):
        # 解析题干中的属性水平
        plane_match = plane_pattern.search(str(col_name))
        train_match = train_pattern.search(str(col_name))

        if plane_match and train_match:
            try:
                # 提取飞机属性 (转为浮点数计算)
                p_price = float(plane_match.group(1))
                p_time = float(plane_match.group(2))
                p_transfer = float(plane_match.group(3))
                p_fatigue = float(plane_match.group(4))

                # 提取高铁属性
                t_price = float(train_match.group(1))
                t_time = float(train_match.group(2))
                t_transfer = float(train_match.group(3))
                t_fatigue = float(train_match.group(4))

                # 获取用户实际选择 (目标变量 Y)
                user_choice = str(row[col_name])
                plane_chosen = 1 if '飞机' in user_choice else 0

                # ==========================================
                # 仅生成：差值数据 (每题1行)，只保留关键信息
                # ==========================================
                diff_row = {
                    '问卷编号': respondent_id,
                    '任务编号': task_idx + 1,
                    '选择飞机(Y)': plane_chosen,
                    '票价差值(飞机-高铁)': p_price - t_price,
                    '总时间差值(飞机-高铁)': p_time - t_time,
                    '接驳时间差值(飞机-高铁)': p_transfer - t_transfer,
                    '疲劳度差值(飞机-高铁)': p_fatigue - t_fatigue
                }
                diff_format_data.append(diff_row)
                success_count += 1

            except Exception as e:
                print(f"⚠ 处理第{index + 1}行，第{task_idx + 1}个任务时出错: {e}")
                skip_count += 1
        else:
            # 只在第一行打印前几个不匹配的列名用于调试
            if index == 0 and task_idx < 3:
                print(f"ℹ 列名未匹配正则: '{col_name}'")

# 3. 转换为 DataFrame 并导出为 Excel (xlsx) 文件
if diff_format_data:
    df_diff = pd.DataFrame(diff_format_data)
    output_filename = 'SPSS_差值数据.xlsx'
    df_diff.to_excel(output_filename, index=False, engine='openpyxl')

    print("\n" + "=" * 80)
    print("✓ 数据转换完成！")
    print(f"  - 成功处理: {success_count} 条记录")
    if skip_count > 0:
        print(f"  - 跳过错误: {skip_count} 条记录")
    print(f"  - 输出文件: {output_filename}")
    print(f"  - 数据形状: {df_diff.shape}")
    print(f"  - 包含列: {list(df_diff.columns)}")
    print("=" * 80)
else:
    print("\n" + "!" * 80)
    print("⚠ 警告：没有生成任何数据！")
    print("可能的原因：")
    print("  1. 正则表达式无法匹配列名格式")
    print("  2. 选择题列的范围设置不正确")
    print("  3. 数据格式与预期不符")
    print("请检查上面打印的列名信息，并根据实际情况调整代码")
    print("!" * 80)
