import pandas as pd
import statsmodels.api as sm

df = pd.read_excel("SPSS_差值数据.xlsx")

y = df["选择飞机(Y)"]

X = df[[
    "票价差值(飞机-高铁)",
    "总时间差值(飞机-高铁)",
    "接驳时间差值(飞机-高铁)",
    "疲劳度差值(飞机-高铁)"
]]

X = sm.add_constant(X)

model = sm.Logit(y, X)
result = model.fit()

print(result.summary())