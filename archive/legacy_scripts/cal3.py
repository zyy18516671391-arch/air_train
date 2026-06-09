import math

import streamlit as st


WORK_HOURS = 1984

OD_DATA = {
    "cs_sh": {
        "city1": "长沙",
        "city2": "上海",
        "income1": 66396,
        "income2": 91987,
        "air_price": 796.0,
        "rail_price": 527.5,
        "air_time": 5.0,
        "rail_time": 7.0,
        "models": {
            "总体模型（不剔除）": {
                "const": 0.0419,
                "beta_p": -0.1827,
                "beta_t": -0.1012,
                "vot": 55.42,
            },
            "总体模型（剔除）": {
                "const": 0.1769,
                "beta_p": -0.3543,
                "beta_t": -0.1499,
                "vot": 42.31,
            },
            "分 OD 模型（不剔除）": {
                "const": 0.092122,
                "beta_p": -0.262882,
                "beta_t": -0.268064,
                "vot": 101.971295,
            },
            "分 OD 模型（剔除）": {
                "const": 0.328149,
                "beta_p": -0.527453,
                "beta_t": -0.504208,
                "vot": 95.592923,
            },
        },
    },
    "sh_gy": {
        "city1": "上海",
        "city2": "贵阳",
        "income1": 91987,
        "income2": 47690,
        "air_price": 946.0,
        "rail_price": 803.0,
        "air_time": 6.0,
        "rail_time": 10.0,
        "models": {
            "总体模型（不剔除）": {
                "const": 0.0419,
                "beta_p": -0.1827,
                "beta_t": -0.1012,
                "vot": 55.42,
            },
            "总体模型（剔除）": {
                "const": 0.1769,
                "beta_p": -0.3543,
                "beta_t": -0.1499,
                "vot": 42.31,
            },
            "分 OD 模型（不剔除）": {
                "const": -0.517329,
                "beta_p": -0.203897,
                "beta_t": -0.200134,
                "vot": 98.154559,
            },
            "分 OD 模型（剔除）": {
                "const": -1.072376,
                "beta_p": -0.392388,
                "beta_t": -0.413923,
                "vot": 105.488123,
            },
        },
    },
}


st.set_page_config(layout="wide", page_title="空铁市场分担率计算系统")
st.title("空铁市场分担率计算系统")
st.markdown("---")


def logit_share(u_air, u_train=0.0):
    if u_air == 0 and u_train == 0:
        return 0.5, 0.5

    try:
        exp_air = math.exp(u_air)
        exp_train = math.exp(u_train)
        p_air = exp_air / (exp_air + exp_train)
    except OverflowError:
        p_air = 1.0 if u_air > u_train else 0.0

    return p_air, 1.0 - p_air


def render_calculator(uid):
    data = OD_DATA[uid]
    city1 = data["city1"]
    city2 = data["city2"]

    st.header(f"1. 模型参数与 VOT - {city1} 到 {city2}")

    model_name = st.selectbox(
        "选择回归参数版本",
        list(data["models"].keys()),
        index=3,
        key=f"model_{uid}",
    )
    model = data["models"][model_name]

    col_coef1, col_coef2, col_coef3, col_coef4 = st.columns(4)
    col_coef1.metric("常数项 ASC", f"{model['const']:.6f}")
    col_coef2.metric("票价系数 beta_p", f"{model['beta_p']:.6f}")
    col_coef3.metric("时间系数 beta_t", f"{model['beta_t']:.6f}")
    col_coef4.metric("回归 VOT", f"{model['vot']:.2f} 元/小时")

    avg_income = (data["income1"] + data["income2"]) / 2
    income_vot = avg_income / WORK_HOURS

    col_income1, col_income2, col_work, col_vot = st.columns(4)
    col_income1.metric(f"{city1}人均可支配收入", f"{data['income1']:.0f} 元/年")
    col_income2.metric(f"{city2}人均可支配收入", f"{data['income2']:.0f} 元/年")
    col_work.metric("年工作小时数", f"{WORK_HOURS} 小时")
    col_vot.metric("收入法 VOT", f"{income_vot:.2f} 元/小时")

    st.markdown("---")
    st.header("2. 出行属性默认值")

    col_air, col_train = st.columns(2)
    with col_air:
        st.subheader("民航 Air")
        with st.container(border=True):
            st.metric("全程票价", f"{data['air_price']:.1f} 元")
            st.metric("门到门全程时间", f"{data['air_time']:.1f} 小时")

    with col_train:
        st.subheader("高铁 Rail")
        with st.container(border=True):
            st.metric("全程票价", f"{data['rail_price']:.1f} 元")
            st.metric("门到门全程时间", f"{data['rail_time']:.1f} 小时")

    price_delta = data["air_price"] - data["rail_price"]
    time_delta = data["air_time"] - data["rail_time"]
    u_air = model["const"] + model["beta_p"] * (price_delta / 100) + model["beta_t"] * time_delta
    p_air, p_train = logit_share(u_air)

    col_delta1, col_delta2 = st.columns(2)
    col_delta1.metric("票价差（民航-高铁）", f"{price_delta:.1f} 元")
    col_delta2.metric("时间差（民航-高铁）", f"{time_delta:.1f} 小时")

    st.markdown("---")
    st.header("3. 模型公式说明")
    st.latex(
        r"""
        \begin{align*}
        \Delta P &= P_{air} - P_{rail} \\
        \Delta T &= T_{air} - T_{rail} \\
        U_{air} &= ASC + \beta_p \cdot \frac{\Delta P}{100} + \beta_t \cdot \Delta T,\quad U_{rail}=0 \\
        P_{air} &= \frac{e^{U_{air}}}{e^{U_{air}} + e^{U_{rail}}},\quad P_{rail}=1-P_{air}
        \end{align*}
        """
    )

    st.markdown("---")
    st.header("4. 计算结果")

    col_u1, col_u2 = st.columns(2)
    col_u1.info(f"民航相对效用 U_air = **{u_air:.4f}**")
    col_u2.info("高铁基准效用 U_rail = **0.0000**")

    col_res1, col_res2 = st.columns(2)
    col_res1.success(f"### 民航分担率 {p_air:.2%}")
    col_res2.success(f"### 高铁分担率 {p_train:.2%}")


tab1, tab2 = st.tabs(["长沙 - 上海", "上海 - 贵阳"])

with tab1:
    render_calculator("cs_sh")

with tab2:
    render_calculator("sh_gy")
