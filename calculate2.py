import math

import altair as alt
import pandas as pd
import streamlit as st


PREDICT_MODE = "纯预测"
CALIBRATE_MODE = "现实校准"

OD_DATA = {
    "cs_sh": {
        "city1": "长沙",
        "city2": "上海",
        "air_price": 776.0,
        "rail_price": 512.0,
        "air_time": 5.0,
        "rail_time": 7.0,
        "real_p_air": 0.37,
        "models": {
            "总体模型（不剔除）": {
                "const": -0.280933,
                "beta_p": -0.547041,
                "beta_t": -0.465353,
            },
            "总体模型（剔除）": {
                "const": 0.304762,
                "beta_p": -0.861591,
                "beta_t": -0.693532,
            },
            "分 OD 模型（不剔除）": {
                "const": -0.706396,
                "beta_p": -0.587684,
                "beta_t": -0.669257,
            },
            "分 OD 模型（剔除）": {
                "const": -0.119299,
                "beta_p": -0.847575,
                "beta_t": -0.899348,
            },
        },
    },
    "sh_gy": {
        "city1": "上海",
        "city2": "贵阳",
        "air_price": 926.0,
        "rail_price": 793.0,
        "air_time": 6.0,
        "rail_time": 10.0,
        "real_p_air": 0.93,
        "models": {
            "总体模型（不剔除）": {
                "const": -0.280933,
                "beta_p": -0.547041,
                "beta_t": -0.465353,
            },
            "总体模型（剔除）": {
                "const": 0.304762,
                "beta_p": -0.861591,
                "beta_t": -0.693532,
            },
            "分 OD 模型（不剔除）": {
                "const": 0.584965,
                "beta_p": -0.457840,
                "beta_t": -0.240906,
            },
            "分 OD 模型（剔除）": {
                "const": 1.138347,
                "beta_p": -0.946758,
                "beta_t": -0.471304,
            },
        },
    },
}


st.set_page_config(layout="wide", page_title="空铁市场分担率计算系统")
st.title("空铁市场分担率计算系统")
st.caption("基于票价差、时间差和二元 Logit 模型，进行空铁分担率预测与现实市场份额校准。")


def input_with_reset(label, default_value, key, step=None, fmt=None):
    """带独立重置按钮的数字输入框。"""
    c1, c2 = st.columns([10, 1])
    with c1:
        kwargs = {"key": key}
        if step is not None:
            kwargs["step"] = step
        if fmt is not None:
            kwargs["format"] = fmt
        if key not in st.session_state:
            kwargs["value"] = default_value
        value = st.number_input(label, **kwargs)
    with c2:
        st.write("")
        if st.button("↺", key=f"rst_{key}", help=f"恢复默认值: {default_value}"):
            st.session_state.pop(key, None)
            st.rerun()
    return value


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


def calibrated_asc(share, beta_p, beta_t, base_price_delta, base_time_delta):
    return (
        math.log(share / (1 - share))
        - beta_p * (base_price_delta / 100)
        - beta_t * base_time_delta
    )


def share_from_asc(asc, beta_p, beta_t, price_delta, time_delta):
    u_air = asc + beta_p * (price_delta / 100) + beta_t * time_delta
    p_air, p_rail = logit_share(u_air)
    return u_air, p_air, p_rail


def sync_model_defaults(uid, model_name, model):
    """模型切换时，把参数输入框同步到新模型默认值。"""
    active_key = f"active_model_{uid}"
    if st.session_state.get(active_key) == model_name:
        return

    for param in ("const", "beta_p", "beta_t"):
        st.session_state[f"{param}_{uid}"] = model[param]
    st.session_state[active_key] = model_name


def fmt_pct(value):
    return f"{value:.2%}"


def fmt_pct_delta(value):
    return f"{value:+.2%}"


def rounded_share_pct(value):
    return min(99, max(1, math.floor(value * 100 + 0.5)))


def render_asc_curve(beta_p, beta_t, base_price_delta, base_time_delta, observed_share_pct):
    rows = []
    for share_pct in range(1, 100):
        share = share_pct / 100
        rows.append(
            {
                "真实民航份额 (%)": share_pct,
                "校准后 ASC": calibrated_asc(
                    share, beta_p, beta_t, base_price_delta, base_time_delta
                ),
            }
        )
    curve_df = pd.DataFrame(rows)
    point_df = curve_df[curve_df["真实民航份额 (%)"] == observed_share_pct]

    line = alt.Chart(curve_df).mark_line(color="#2563eb", strokeWidth=3).encode(
        x=alt.X("真实民航份额 (%):Q", scale=alt.Scale(domain=[1, 99])),
        y=alt.Y("校准后 ASC:Q"),
        tooltip=["真实民航份额 (%):Q", alt.Tooltip("校准后 ASC:Q", format=".6f")],
    )
    point = alt.Chart(point_df).mark_point(color="#dc2626", size=110, filled=True).encode(
        x="真实民航份额 (%):Q",
        y="校准后 ASC:Q",
        tooltip=["真实民航份额 (%):Q", alt.Tooltip("校准后 ASC:Q", format=".6f")],
    )

    st.altair_chart((line + point).properties(height=280), width="stretch")


def render_share_formula(u_air, p_air, p_rail):
    st.markdown("##### 分担率公式与结果")
    st.latex(
        r"""
        \begin{aligned}
        U_{air} &= ASC + \beta_p \cdot \frac{\Delta P}{100} + \beta_t \cdot \Delta T,\quad U_{rail}=0 \\
        P_{air} &= \frac{e^{U_{air}}}{e^{U_{air}} + e^{U_{rail}}},\quad P_{rail}=1-P_{air}
        \end{aligned}
        """
    )
    st.caption(f"当前结果：U_air={u_air:.4f}，P_air={p_air:.2%}，P_rail={p_rail:.2%}")


def make_scenario_row(
    od_label,
    model_name,
    asc,
    beta_p,
    beta_t,
    base_p_air,
    scenario_type,
    air_price,
    rail_price,
    air_time,
    rail_time,
    air_price_change_pct=0,
    rail_price_change_pct=0,
    rail_time_reduction_pct=0,
):
    scenario_air_price = air_price * (1 + air_price_change_pct / 100)
    scenario_rail_price = rail_price * (1 + rail_price_change_pct / 100)
    scenario_rail_time = rail_time * (1 - rail_time_reduction_pct / 100)
    price_delta = scenario_air_price - scenario_rail_price
    time_delta = air_time - scenario_rail_time
    _, p_air, p_rail = share_from_asc(asc, beta_p, beta_t, price_delta, time_delta)

    return {
        "OD": od_label,
        "模型版本": model_name,
        "RP修正后ASC": asc,
        "情景类型": scenario_type,
        "民航票价变化率": air_price_change_pct,
        "高铁票价变化率": rail_price_change_pct,
        "高铁时间缩短率": rail_time_reduction_pct,
        "民航票价": scenario_air_price,
        "高铁票价": scenario_rail_price,
        "民航时间": air_time,
        "高铁时间": scenario_rail_time,
        "票价差": price_delta,
        "时间差": time_delta,
        "民航分担率": p_air * 100,
        "高铁分担率": p_rail * 100,
        "民航分担率较基准变化": (p_air - base_p_air) * 100,
    }


def scenario_csv(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def show_scenario_table(df, key):
    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config={
            "RP修正后ASC": st.column_config.NumberColumn(format="%.6f"),
            "民航票价变化率": st.column_config.NumberColumn(format="%+.0f%%"),
            "高铁票价变化率": st.column_config.NumberColumn(format="%+.0f%%"),
            "高铁时间缩短率": st.column_config.NumberColumn(format="%.0f%%"),
            "民航票价": st.column_config.NumberColumn(format="%.1f"),
            "高铁票价": st.column_config.NumberColumn(format="%.1f"),
            "民航时间": st.column_config.NumberColumn(format="%.1f"),
            "高铁时间": st.column_config.NumberColumn(format="%.1f"),
            "票价差": st.column_config.NumberColumn(format="%.1f"),
            "时间差": st.column_config.NumberColumn(format="%.1f"),
            "民航分担率": st.column_config.NumberColumn(format="%.2f%%"),
            "高铁分担率": st.column_config.NumberColumn(format="%.2f%%"),
            "民航分担率较基准变化": st.column_config.NumberColumn(format="%+.2f pct"),
        },
    )
    st.download_button(
        "下载 CSV",
        data=scenario_csv(df),
        file_name=f"{key}.csv",
        mime="text/csv",
        key=f"download_{key}",
    )


def render_line_chart(df, x_field, title, color="#2563eb"):
    base_df = df[df[x_field] == 0]
    line = alt.Chart(df).mark_line(point=True, color=color, strokeWidth=3).encode(
        x=alt.X(f"{x_field}:Q", title=x_field),
        y=alt.Y("民航分担率:Q", title="民航分担率 (%)", scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip(f"{x_field}:Q", format="+.0f"),
            alt.Tooltip("民航分担率:Q", format=".2f"),
            alt.Tooltip("民航分担率较基准变化:Q", format="+.2f"),
        ],
    )
    point = alt.Chart(base_df).mark_point(color="#dc2626", size=120, filled=True).encode(
        x=f"{x_field}:Q",
        y="民航分担率:Q",
        tooltip=[
            alt.Tooltip(f"{x_field}:Q", format="+.0f"),
            alt.Tooltip("民航分担率:Q", format=".2f"),
        ],
    )
    st.altair_chart((line + point).properties(title=title, height=300), width="stretch")


def build_price_sensitivity_df(
    od_label,
    model_name,
    asc,
    beta_p,
    beta_t,
    base_p_air,
    air_price,
    rail_price,
    air_time,
    rail_time,
):
    rates = [-30, -20, -10, 0, 10, 20, 30]
    rows = []
    for rate in rates:
        rows.append(
            make_scenario_row(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                base_p_air,
                "民航票价变化",
                air_price,
                rail_price,
                air_time,
                rail_time,
                air_price_change_pct=rate,
            )
        )
    for rate in rates:
        rows.append(
            make_scenario_row(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                base_p_air,
                "高铁票价变化",
                air_price,
                rail_price,
                air_time,
                rail_time,
                rail_price_change_pct=rate,
            )
        )
    return pd.DataFrame(rows)


def build_speed_sensitivity_df(
    od_label,
    model_name,
    asc,
    beta_p,
    beta_t,
    base_p_air,
    air_price,
    rail_price,
    air_time,
    rail_time,
):
    rows = []
    for rate in [0, 10, 20, 30]:
        rows.append(
            make_scenario_row(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                base_p_air,
                "高铁提速",
                air_price,
                rail_price,
                air_time,
                rail_time,
                rail_time_reduction_pct=rate,
            )
        )
    return pd.DataFrame(rows)


def build_combo_sensitivity_df(
    od_label,
    model_name,
    asc,
    beta_p,
    beta_t,
    base_p_air,
    air_price,
    rail_price,
    air_time,
    rail_time,
    air_price_change_pct,
):
    rows = []
    for speed_rate in [0, 10, 20, 30]:
        for rail_price_rate in [-20, -10, 0, 10, 20]:
            rows.append(
                make_scenario_row(
                    od_label,
                    model_name,
                    asc,
                    beta_p,
                    beta_t,
                    base_p_air,
                    "高铁提速与票价组合",
                    air_price,
                    rail_price,
                    air_time,
                    rail_time,
                    air_price_change_pct=air_price_change_pct,
                    rail_price_change_pct=rail_price_rate,
                    rail_time_reduction_pct=speed_rate,
                )
            )
    return pd.DataFrame(rows)


def render_sensitivity_analysis(
    uid,
    od_label,
    model_name,
    mode,
    asc,
    beta_p,
    beta_t,
    air_price,
    rail_price,
    air_time,
    rail_time,
    p_air,
    p_rail,
):
    with st.container(border=True):
        st.markdown("#### 5. 现实校准敏感性分析")
        if mode != CALIBRATE_MODE:
            st.info("敏感性分析需先启用现实校准。")
            return

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("当前 OD", od_label)
        c2.metric("模型版本", model_name)
        c3.metric("RP修正后 ASC", f"{asc:.6f}")
        c4.metric("基准民航分担率", fmt_pct(p_air))
        st.caption(f"基准高铁分担率：{fmt_pct(p_rail)}")

        price_tab, speed_tab, combo_tab = st.tabs(
            ["票价敏感性", "高铁提速敏感性", "组合情景"]
        )

        with price_tab:
            price_df = build_price_sensitivity_df(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                p_air,
                air_price,
                rail_price,
                air_time,
                rail_time,
            )
            air_df = price_df[price_df["情景类型"] == "民航票价变化"]
            rail_df = price_df[price_df["情景类型"] == "高铁票价变化"]
            left, right = st.columns(2)
            with left:
                render_line_chart(air_df, "民航票价变化率", "民航票价变化 - 民航分担率")
            with right:
                render_line_chart(rail_df, "高铁票价变化率", "高铁票价变化 - 民航分担率")
            show_scenario_table(price_df, f"{uid}_price_sensitivity")

        with speed_tab:
            speed_df = build_speed_sensitivity_df(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                p_air,
                air_price,
                rail_price,
                air_time,
                rail_time,
            )
            render_line_chart(
                speed_df,
                "高铁时间缩短率",
                "高铁时间缩短率 - 民航分担率",
                color="#059669",
            )
            show_scenario_table(speed_df, f"{uid}_rail_speed_sensitivity")

        with combo_tab:
            air_price_change_pct = st.slider(
                "民航票价变化率 (%)",
                min_value=-50,
                max_value=50,
                value=0,
                step=5,
                key=f"combo_air_price_change_{uid}",
            )
            combo_df = build_combo_sensitivity_df(
                od_label,
                model_name,
                asc,
                beta_p,
                beta_t,
                p_air,
                air_price,
                rail_price,
                air_time,
                rail_time,
                air_price_change_pct,
            )
            heatmap = alt.Chart(combo_df).mark_rect().encode(
                x=alt.X("高铁票价变化率:O", title="高铁票价变化率 (%)"),
                y=alt.Y("高铁时间缩短率:O", title="高铁时间缩短率 (%)"),
                color=alt.Color(
                    "民航分担率:Q",
                    title="民航分担率 (%)",
                    scale=alt.Scale(scheme="blues"),
                ),
                tooltip=[
                    alt.Tooltip("高铁时间缩短率:Q", format=".0f"),
                    alt.Tooltip("高铁票价变化率:Q", format="+.0f"),
                    alt.Tooltip("民航票价变化率:Q", format="+.0f"),
                    alt.Tooltip("民航分担率:Q", format=".2f"),
                    alt.Tooltip("民航分担率较基准变化:Q", format="+.2f"),
                ],
            )
            labels = alt.Chart(combo_df).mark_text(color="#111827", fontSize=12).encode(
                x="高铁票价变化率:O",
                y="高铁时间缩短率:O",
                text=alt.Text("民航分担率:Q", format=".1f"),
            )
            st.altair_chart((heatmap + labels).properties(height=320), width="stretch")
            show_scenario_table(combo_df, f"{uid}_combo_sensitivity")


def render_calculator(uid):
    data = OD_DATA[uid]
    city1 = data["city1"]
    city2 = data["city2"]
    base_price_delta = data["air_price"] - data["rail_price"]
    base_time_delta = data["air_time"] - data["rail_time"]

    st.subheader(f"{city1} - {city2}")
    mode_tracker_key = f"last_mode_{uid}"
    previous_mode = st.session_state.get(mode_tracker_key, PREDICT_MODE)

    with st.container(border=True):
        top_left, top_right = st.columns([1.1, 1])
        with top_left:
            mode = st.radio(
                "使用模式",
                [PREDICT_MODE, CALIBRATE_MODE],
                index=0,
                key=f"mode_{uid}",
                horizontal=True,
                help="纯预测直接使用回归 ASC；现实校准根据真实市场份额修正 ASC。",
            )
        with top_right:
            model_name = st.selectbox(
                "回归参数版本",
                list(data["models"].keys()),
                index=1,
                key=f"model_{uid}",
            )
            model = data["models"][model_name]
            sync_model_defaults(uid, model_name, model)

    with st.container(border=True):
        st.markdown("#### 参数与出行条件")
        param_col, air_col, rail_col = st.columns([1.05, 1, 1])
        with param_col:
            st.markdown("**模型参数**")
            const_input = input_with_reset(
                "ASC", model["const"], key=f"const_{uid}", fmt="%.6f"
            )
            beta_p = input_with_reset(
                "票价系数 beta_p", model["beta_p"], key=f"beta_p_{uid}", fmt="%.6f"
            )
            beta_t = input_with_reset(
                "时间系数 beta_t", model["beta_t"], key=f"beta_t_{uid}", fmt="%.6f"
            )
        with air_col:
            st.markdown("**民航 Air**")
            air_price = input_with_reset(
                "全程票价 (元)", data["air_price"], key=f"air_price_{uid}", step=1.0
            )
            air_time = input_with_reset(
                "门到门时间 (小时)", data["air_time"], key=f"air_time_{uid}", step=0.1
            )
        with rail_col:
            st.markdown("**高铁 Rail**")
            rail_price = input_with_reset(
                "全程票价 (元)", data["rail_price"], key=f"rail_price_{uid}", step=1.0
            )
            rail_time = input_with_reset(
                "门到门时间 (小时)", data["rail_time"], key=f"rail_time_{uid}", step=0.1
            )

    price_delta = air_price - rail_price
    time_delta = air_time - rail_time
    base_u_air, base_p_air, base_p_rail = share_from_asc(
        const_input, beta_p, beta_t, price_delta, time_delta
    )
    default_observed_share_pct = rounded_share_pct(base_p_air)

    asc = const_input
    observed_share_pct = None
    if mode == CALIBRATE_MODE:
        slider_key = f"observed_share_{uid}"
        if previous_mode != CALIBRATE_MODE:
            st.session_state[slider_key] = default_observed_share_pct

        cal_left, cal_right = st.columns([1, 1.35])
        with cal_left:
            with st.container(border=True):
                st.markdown("#### 现实份额校准")
                slider_col, reset_col = st.columns([5, 1])
                with reset_col:
                    st.write("")
                    if st.button(
                        "复位",
                        key=f"rst_observed_share_{uid}",
                        help=f"恢复到纯预测结果：{default_observed_share_pct}%",
                    ):
                        st.session_state[slider_key] = default_observed_share_pct
                        st.rerun()
                with slider_col:
                    observed_share_pct = st.slider(
                        "基准观测民航份额 (%)",
                        min_value=1,
                        max_value=99,
                        value=default_observed_share_pct,
                        step=1,
                        key=slider_key,
                        help="用于 RP 修正常数项 ASC。",
                    )
                st.caption(f"复位值来自当前纯预测民航分担率：{default_observed_share_pct}%")
                observed_share = observed_share_pct / 100
                asc = calibrated_asc(
                    observed_share, beta_p, beta_t, base_price_delta, base_time_delta
                )
                st.metric("校准后 ASC", f"{asc:.6f}")
                st.latex(
                    r"ASC_{RP}=\ln\left(\frac{p_{air}}{1-p_{air}}\right)"
                    r"-\beta_p\cdot\frac{\Delta P_0}{100}-\beta_t\cdot\Delta T_0"
                )
                st.caption(
                    f"当前代入：p_air={observed_share_pct}%，"
                    f"Delta_P0={base_price_delta:.1f} 元，Delta_T0={base_time_delta:.1f} 小时"
                )
        with cal_right:
            with st.container(border=True):
                st.markdown("#### ASC 随真实份额变化")
                render_asc_curve(
                    beta_p, beta_t, base_price_delta, base_time_delta, observed_share_pct
                )

    u_air, p_air, p_rail = share_from_asc(asc, beta_p, beta_t, price_delta, time_delta)

    with st.container(border=True):
        st.markdown("#### 计算结果")
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("票价差（民航-高铁）", f"{price_delta:.1f} 元")
        d2.metric("时间差（民航-高铁）", f"{time_delta:.1f} 小时")
        d3.metric("民航相对效用 U_air", f"{u_air:.4f}")
        d4.metric("高铁基准效用 U_rail", "0.0000")

        render_share_formula(u_air, p_air, p_rail)
        r1, r2 = st.columns(2)
        r1.success(f"### 民航分担率 {fmt_pct(p_air)}")
        r2.success(f"### 高铁分担率 {fmt_pct(p_rail)}")

        if mode == CALIBRATE_MODE:
            st.markdown("##### 校准影响")
            before_col, change_col = st.columns(2)
            before_col.info(
                f"**修正前**\n\n民航 {fmt_pct(base_p_air)}  |  高铁 {fmt_pct(base_p_rail)}"
            )
            change_col.warning(
                "**变化幅度**\n\n"
                f"民航 {fmt_pct_delta(p_air - base_p_air)}  |  "
                f"高铁 {fmt_pct_delta(p_rail - base_p_rail)}"
            )

    render_sensitivity_analysis(
        uid,
        f"{city1}-{city2}",
        model_name,
        mode,
        asc,
        beta_p,
        beta_t,
        air_price,
        rail_price,
        air_time,
        rail_time,
        p_air,
        p_rail,
    )

    st.session_state[mode_tracker_key] = mode


tab1, tab2 = st.tabs(["长沙 - 上海", "上海 - 贵阳"])

with tab1:
    render_calculator("cs_sh")

with tab2:
    render_calculator("sh_gy")
