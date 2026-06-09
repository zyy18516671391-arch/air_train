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
                "const": -0.323927,
                "beta_p": -0.517697,
                "beta_t": -0.454036,
            },
            "总体模型（剔除）": {
                "const": 0.272111,
                "beta_p": -0.878474,
                "beta_t": -0.740613,
            },
            "分 OD 模型（不剔除）": {
                "const": -0.761188,
                "beta_p": -0.574018,
                "beta_t": -0.676371,
            },
            "分 OD 模型（剔除）": {
                "const": -0.160095,
                "beta_p": -0.882920,
                "beta_t": -0.966658,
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
                "const": -0.323927,
                "beta_p": -0.517697,
                "beta_t": -0.454036,
            },
            "总体模型（剔除）": {
                "const": 0.272111,
                "beta_p": -0.878474,
                "beta_t": -0.740613,
            },
            "分 OD 模型（不剔除）": {
                "const": 0.553036,
                "beta_p": -0.413454,
                "beta_t": -0.222950,
            },
            "分 OD 模型（剔除）": {
                "const": 1.150259,
                "beta_p": -0.926162,
                "beta_t": -0.474941,
            },
        },
    },
}


MODEL_OPTIONS = [
    {
        "label": "默认",
        "model_name": "总体模型（剔除）",
        "scope": "两条 OD 合并样本",
        "filter": "剔除异常受访者",
        "usage": "论文主模型，正式预测优先使用。",
    },
    {
        "label": "备用1",
        "model_name": "总体模型（不剔除）",
        "scope": "两条 OD 合并样本",
        "filter": "保留全部受访者",
        "usage": "用于检查剔除处理对总体模型的影响。",
    },
    {
        "label": "备用2",
        "model_name": "分 OD 模型（剔除）",
        "scope": "当前 OD 单独样本",
        "filter": "剔除异常受访者",
        "usage": "用于观察不同 OD 的异质性，不作为主预测模型。",
    },
    {
        "label": "备用3",
        "model_name": "分 OD 模型（不剔除）",
        "scope": "当前 OD 单独样本",
        "filter": "保留全部受访者",
        "usage": "用于对照分 OD 剔除口径的稳健性。",
    },
]

MODEL_STATS = {
    "overall_no_drop": {
        "vot": 87.703129,
        "pseudo_r2": 0.177779,
        "model_obs": 2160,
        "model_users": 135,
    },
    "overall_drop": {
        "vot": 84.306809,
        "pseudo_r2": 0.335497,
        "model_obs": 1568,
        "model_users": 98,
    },
    "cs_sh_no_drop": {
        "vot": 117.830945,
        "pseudo_r2": 0.152047,
        "model_obs": 1080,
        "model_users": 135,
    },
    "cs_sh_drop": {
        "vot": 109.484298,
        "pseudo_r2": 0.269060,
        "model_obs": 808,
        "model_users": 101,
    },
    "sh_gy_no_drop": {
        "vot": 53.923707,
        "pseudo_r2": 0.062174,
        "model_obs": 1080,
        "model_users": 135,
    },
    "sh_gy_drop": {
        "vot": 51.280559,
        "pseudo_r2": 0.202438,
        "model_obs": 920,
        "model_users": 115,
    },
}


st.set_page_config(layout="wide", page_title="空铁市场分担率计算系统")
st.title("空铁市场分担率计算系统")
st.caption("基于二元 Logit 模型，进行空铁分担率预测与现实市场份额校准。")


def reset_session_value(key, default_value):
    st.session_state[key] = default_value


def input_with_reset(label, default_value, key, step=None, fmt=None):
    """带独立重置按钮的数字输入框。"""
    if key not in st.session_state:
        st.session_state[key] = default_value

    c1, c2 = st.columns([10, 1])
    with c1:
        kwargs = {"key": key}
        if step is not None:
            kwargs["step"] = step
        if fmt is not None:
            kwargs["format"] = fmt
        value = st.number_input(label, **kwargs)
    with c2:
        st.write("")
        st.button(
            "↺",
            key=f"rst_{key}",
            help=f"恢复默认值: {default_value}",
            on_click=reset_session_value,
            args=(key, default_value),
        )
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


def model_name_from_label(label):
    for option in MODEL_OPTIONS:
        if option["label"] == label:
            return option["model_name"]
    return MODEL_OPTIONS[0]["model_name"]


def model_stats_key(uid, model_name):
    if model_name == "总体模型（不剔除）":
        return "overall_no_drop"
    if model_name == "总体模型（剔除）":
        return "overall_drop"
    if model_name == "分 OD 模型（不剔除）":
        return f"{uid}_no_drop"
    return f"{uid}_drop"


def get_model_stats(uid, model_name):
    return MODEL_STATS[model_stats_key(uid, model_name)]


def render_model_explanation(uid, data, selected_label, selected_model_name, selected_model):
    rows = []
    for option in MODEL_OPTIONS:
        model_name = option["model_name"]
        model = data["models"][model_name]
        stats = get_model_stats(uid, model_name)
        rows.append(
            {
                "显示名称": option["label"],
                "原始模型": model_name,
                "样本范围": option["scope"],
                "处理口径": option["filter"],
                "论文用途": option["usage"],
                "ASC": f"{model['const']:.6f}",
                "beta_p": f"{model['beta_p']:.6f}",
                "beta_t": f"{model['beta_t']:.6f}",
                "VOT": f"{stats['vot']:.2f}",
                "Pseudo R²": f"{stats['pseudo_r2']:.3f}",
                "样本量": f"{stats['model_obs']} 条观测 / {stats['model_users']} 人",
            }
        )

    selected_stats = get_model_stats(uid, selected_model_name)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        f"当前选择：{selected_label} = {selected_model_name}；"
        f"ASC={selected_model['const']:.6f}，"
        f"beta_p={selected_model['beta_p']:.6f}，"
        f"beta_t={selected_model['beta_t']:.6f}，"
        f"VOT={selected_stats['vot']:.2f} 元/小时，"
        f"Pseudo R²={selected_stats['pseudo_r2']:.3f}，"
        f"样本量={selected_stats['model_obs']} 条观测 / {selected_stats['model_users']} 人。"
    )


def fmt_pct(value):
    return f"{value:.2%}"


def fmt_pct_delta(value):
    return f"{value:+.2%}"


def fmt_point_delta(value):
    return f"{value * 100:+.2f} 个百分点"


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


def scenario_title(use_air_price, use_rail_price, use_rail_speed):
    enabled_count = sum([use_air_price, use_rail_price, use_rail_speed])
    if enabled_count == 0:
        return "基准情景"
    if enabled_count > 1:
        return "综合情景分析"
    if use_air_price:
        return "民航票价敏感性"
    if use_rail_price:
        return "高铁票价敏感性"
    return "高铁提速敏感性"


def scenario_summary(use_air_price, air_rate, use_rail_price, rail_rate, use_rail_speed, speed_rate):
    parts = []
    if use_air_price:
        parts.append(f"民航票价 {air_rate:+.0f}%")
    if use_rail_price:
        parts.append(f"高铁票价 {rail_rate:+.0f}%")
    if use_rail_speed:
        parts.append(f"高铁时间缩短 {speed_rate:.0f}%")
    return "；".join(parts) if parts else "未启用变化，显示基准情景"


def render_share_compare_chart(base_p_air, base_p_rail, scenario_p_air, scenario_p_rail):
    chart_rows = []
    for scenario, air_share, rail_share in [
        ("基准", base_p_air * 100, base_p_rail * 100),
        ("当前", scenario_p_air * 100, scenario_p_rail * 100),
    ]:
        start = 0
        for mode, share in [("民航", air_share), ("高铁", rail_share)]:
            end = start + share
            chart_rows.append(
                {
                    "情景": scenario,
                    "方式": mode,
                    "起点": start,
                    "终点": end,
                    "标签位置": start + share / 2,
                    "标签": f"{mode} {share:.1f}%",
                    "分担率": share,
                }
            )
            start = end

    chart_df = pd.DataFrame(chart_rows)
    bars = (
        alt.Chart(chart_df)
        .mark_bar(size=34, cornerRadius=4)
        .encode(
            x=alt.X("起点:Q", title=None, scale=alt.Scale(domain=[0, 100])),
            x2="终点:Q",
            y=alt.Y("情景:N", title=None, sort=["基准", "当前"]),
            color=alt.Color(
                "方式:N",
                title=None,
                scale=alt.Scale(domain=["民航", "高铁"], range=["#2563eb", "#16a34a"]),
            ),
            tooltip=[
                "情景:N",
                "方式:N",
                alt.Tooltip("分担率:Q", format=".2f"),
            ],
        )
    )
    labels = (
        alt.Chart(chart_df)
        .mark_text(color="white", fontSize=13, fontWeight="bold")
        .encode(
            x="标签位置:Q",
            y=alt.Y("情景:N", sort=["基准", "当前"]),
            text="标签:N",
        )
    )
    st.altair_chart((bars + labels).properties(height=190), width="stretch")


def render_sensitivity_analysis(
    uid,
    od_label,
    model_label,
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

        top1, top2, top3, top4 = st.columns(4)
        top1.metric("当前 OD", od_label)
        top2.metric("模型版本", model_label)
        top3.metric("RP修正后 ASC", f"{asc:.6f}")
        top4.metric("基准民航分担率", fmt_pct(p_air))

        select_col, control_col = st.columns([0.8, 1.2])
        with select_col:
            st.markdown("##### 情景选择")
            use_air_price = st.checkbox("民航票价变化", key=f"sens_air_price_{uid}")
            use_rail_price = st.checkbox("高铁票价变化", key=f"sens_rail_price_{uid}")
            use_rail_speed = st.checkbox("高铁提速", key=f"sens_rail_speed_{uid}")

        with control_col:
            st.markdown("##### 情景参数")
            air_price_change_pct = 0
            rail_price_change_pct = 0
            rail_time_reduction_pct = 0
            if use_air_price:
                air_price_change_pct = st.slider(
                    "民航票价变化率 (%)",
                    min_value=-50,
                    max_value=50,
                    value=0,
                    step=5,
                    key=f"sens_air_price_rate_{uid}",
                )
            if use_rail_price:
                rail_price_change_pct = st.slider(
                    "高铁票价变化率 (%)",
                    min_value=-50,
                    max_value=50,
                    value=0,
                    step=5,
                    key=f"sens_rail_price_rate_{uid}",
                )
            if use_rail_speed:
                rail_time_reduction_pct = st.slider(
                    "高铁时间缩短率 (%)",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=5,
                    key=f"sens_rail_speed_rate_{uid}",
                )
            if not (use_air_price or use_rail_price or use_rail_speed):
                st.caption("勾选左侧情景后，可用 5% 步长滑块进行实时试算。")

        scenario_air_price = air_price * (1 + air_price_change_pct / 100)
        scenario_rail_price = rail_price * (1 + rail_price_change_pct / 100)
        scenario_rail_time = rail_time * (1 - rail_time_reduction_pct / 100)
        scenario_price_delta = scenario_air_price - scenario_rail_price
        scenario_time_delta = air_time - scenario_rail_time
        _, scenario_p_air, scenario_p_rail = share_from_asc(
            asc, beta_p, beta_t, scenario_price_delta, scenario_time_delta
        )
        air_share_delta = scenario_p_air - p_air

        title = scenario_title(use_air_price, use_rail_price, use_rail_speed)
        st.markdown(f"##### {title}")
        st.caption(
            scenario_summary(
                use_air_price,
                air_price_change_pct,
                use_rail_price,
                rail_price_change_pct,
                use_rail_speed,
                rail_time_reduction_pct,
            )
        )

        if abs(air_share_delta) < 0.00005:
            st.info("民航份额基本不变")
        elif air_share_delta > 0:
            st.success(f"民航份额上升 {fmt_point_delta(air_share_delta)}")
        else:
            st.warning(f"民航份额下降 {fmt_point_delta(air_share_delta)}")

        result1, result2, result3, result4 = st.columns(4)
        result1.metric(
            "基准民航分担率",
            fmt_pct(p_air),
        )
        result2.metric(
            "当前民航分担率",
            fmt_pct(scenario_p_air),
            fmt_point_delta(air_share_delta),
        )
        result3.metric(
            "民航变化",
            fmt_point_delta(air_share_delta),
        )
        result4.metric(
            "当前高铁分担率",
            fmt_pct(scenario_p_rail),
            fmt_point_delta(scenario_p_rail - p_rail),
        )

        render_share_compare_chart(p_air, p_rail, scenario_p_air, scenario_p_rail)
        st.caption(
            f"当前情景下，民航分担率为 {fmt_pct(scenario_p_air)}，"
            f"较基准变化 {fmt_point_delta(air_share_delta)}。"
        )


def render_calculator(uid):
    data = OD_DATA[uid]
    city1 = data["city1"]
    city2 = data["city2"]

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
            model_labels = [option["label"] for option in MODEL_OPTIONS]
            model_key = f"model_{uid}"
            if st.session_state.get(model_key) not in model_labels:
                st.session_state[model_key] = MODEL_OPTIONS[0]["label"]
            model_label = st.selectbox(
                "模型版本",
                model_labels,
                index=0,
                key=model_key,
            )
            model_name = model_name_from_label(model_label)
            model = data["models"][model_name]
            sync_model_defaults(uid, model_label, model)
            with st.expander("查看模型说明"):
                render_model_explanation(uid, data, model_label, model_name, model)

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
    default_observed_share_pct = rounded_share_pct(data["real_p_air"])

    asc = const_input
    observed_share_pct = None
    if mode == CALIBRATE_MODE:
        slider_key = f"observed_share_{uid}"
        if previous_mode != CALIBRATE_MODE or slider_key not in st.session_state:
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
                        help=f"恢复到默认现实份额：{default_observed_share_pct}%",
                        on_click=reset_session_value,
                        args=(slider_key, default_observed_share_pct),
                    ):
                        pass
                with slider_col:
                    observed_share_pct = st.slider(
                        "基准观测民航份额 (%)",
                        min_value=1,
                        max_value=99,
                        step=1,
                        key=slider_key,
                        help="用于 RP 修正常数项 ASC。",
                    )
                st.caption(f"复位值来自默认现实民航份额：{default_observed_share_pct}%")
                observed_share = observed_share_pct / 100
                asc = calibrated_asc(
                    observed_share, beta_p, beta_t, price_delta, time_delta
                )
                st.metric("校准后 ASC", f"{asc:.6f}")
                st.caption(f"当前现实民航份额：{observed_share_pct}%")
        with cal_right:
            with st.expander("查看 ASC 随真实份额变化曲线"):
                st.markdown("#### ASC 随真实份额变化")
                render_asc_curve(
                    beta_p, beta_t, price_delta, time_delta, observed_share_pct
                )

    u_air, p_air, p_rail = share_from_asc(asc, beta_p, beta_t, price_delta, time_delta)

    with st.container(border=True):
        st.markdown("#### 计算结果")
        r1, r2 = st.columns(2)
        r1.success(f"### 民航分担率 {fmt_pct(p_air)}")
        r2.success(f"### 高铁分担率 {fmt_pct(p_rail)}")

        with st.expander("查看模型计算细节"):
            render_share_formula(u_air, p_air, p_rail)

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
        model_label,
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
