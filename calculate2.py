import math

import altair as alt
import pandas as pd
import streamlit as st


PREDICT_PHASE = "predict"
CHOICE_PHASE = "choice"
SENSITIVITY_PHASE = "sensitivity"

OD_DATA = {
    "cs_sh": {
        "city1": "长沙",
        "city2": "上海",
        "air_price": 776.0,
        "rail_price": 527.0,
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
        "rail_price": 787.0,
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
        "tooltip": "总体模型，剔除了在合理性检验题中仍选择高铁的异常受访者。",
    },
    {
        "label": "备用1",
        "model_name": "总体模型（不剔除）",
        "tooltip": "总体模型，保留全部受访者，未做异常受访者剔除。",
    },
    {
        "label": "备用2",
        "model_name": "分 OD 模型（剔除）",
        "tooltip": "当前 OD 模型，剔除了该 OD 合理性检验题中仍选择高铁的异常受访者。",
    },
    {
        "label": "备用3",
        "model_name": "分 OD 模型（不剔除）",
        "tooltip": "当前 OD 模型，保留该 OD 全部受访者，未做异常受访者剔除。",
    },
]


st.set_page_config(layout="wide", page_title="空铁市场分担率计算系统")
st.title("空铁市场分担率计算系统")
st.caption("基于二元 Logit 模型，进行空铁分担率预测与现实市场份额校准。")
st.markdown(
    """
    <style>
    div[data-testid="stCheckbox"] label p {
        font-size: 1.08rem;
        font-weight: 600;
        line-height: 1.35;
    }
    div[data-testid="stCheckbox"] label {
        align-items: center;
    }
    div[data-testid="stCheckbox"] {
        min-height: 3.2rem;
        display: flex;
        align-items: center;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] div[data-testid="stVerticalBlockBorderWrapper"] {
        height: 100%;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] div[data-testid="stVerticalBlockBorderWrapper"] > div {
        height: 100%;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _history_key(key):
    return f"prev_{key}"


def _current_key(key):
    return f"current_{key}"


def set_session_value(key, value):
    current_value = st.session_state.get(key)
    if current_value != value:
        st.session_state[_history_key(key)] = current_value
    st.session_state[key] = value
    st.session_state[_current_key(key)] = value


def reset_session_value(key, default_value):
    set_session_value(key, default_value)


def rollback_session_value(key):
    if _history_key(key) not in st.session_state:
        return
    current_value = st.session_state.get(key)
    previous_value = st.session_state[_history_key(key)]
    st.session_state[key] = previous_value
    st.session_state[_history_key(key)] = current_value
    st.session_state[_current_key(key)] = previous_value


def remember_input_value(key, value):
    current_key = _current_key(key)
    if current_key not in st.session_state:
        st.session_state[current_key] = value
        return
    if st.session_state[current_key] != value:
        st.session_state[_history_key(key)] = st.session_state[current_key]
        st.session_state[current_key] = value


def input_with_reset(label, default_value, key, step=None, fmt=None):
    """带回退和复位按钮的数字输入框。"""
    if key not in st.session_state:
        st.session_state[key] = default_value

    c1, c2, c3 = st.columns([8, 1, 1])
    with c1:
        kwargs = {"key": key}
        if step is not None:
            kwargs["step"] = step
        if fmt is not None:
            kwargs["format"] = fmt
        value = st.number_input(label, **kwargs)
        remember_input_value(key, value)
    with c2:
        st.write("")
        st.button(
            "↶",
            key=f"back_{key}",
            help="回到前一步数值",
            on_click=rollback_session_value,
            args=(key,),
        )
    with c3:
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
        set_session_value(f"{param}_{uid}", model[param])
    st.session_state[active_key] = model_name


def phase_key(uid):
    return f"calibration_phase_{uid}"


def correction_flag_key(uid):
    return f"show_correction_{uid}"


def correction_widget_key(uid):
    return f"show_correction_widget_{uid}"


def applied_key(uid):
    return f"calibration_applied_{uid}"


def locked_snapshot_key(uid):
    return f"locked_sensitivity_{uid}"


def sync_correction_checkbox(uid):
    st.session_state[correction_flag_key(uid)] = st.session_state.get(
        correction_widget_key(uid), False
    )
    if st.session_state[correction_flag_key(uid)]:
        st.session_state[phase_key(uid)] = PREDICT_PHASE


def apply_calibration(uid, calibrated_value):
    set_session_value(f"const_{uid}", calibrated_value)
    st.session_state[phase_key(uid)] = CHOICE_PHASE
    st.session_state[applied_key(uid)] = True
    st.session_state[correction_flag_key(uid)] = False
    st.session_state[correction_widget_key(uid)] = False


def continue_prediction(uid):
    st.session_state[phase_key(uid)] = PREDICT_PHASE
    st.session_state[applied_key(uid)] = False
    st.session_state[correction_flag_key(uid)] = False
    st.session_state[correction_widget_key(uid)] = False


def enter_sensitivity(uid, snapshot):
    st.session_state[locked_snapshot_key(uid)] = snapshot
    st.session_state[phase_key(uid)] = SENSITIVITY_PHASE
    st.session_state[correction_flag_key(uid)] = False
    st.session_state[correction_widget_key(uid)] = False


def exit_sensitivity(uid):
    st.session_state[phase_key(uid)] = CHOICE_PHASE


def model_name_from_label(label):
    for option in MODEL_OPTIONS:
        if option["label"] == label:
            return option["model_name"]
    return MODEL_OPTIONS[0]["model_name"]


def model_tooltip_from_label(label):
    for option in MODEL_OPTIONS:
        if option["label"] == label:
            return option["tooltip"]
    return MODEL_OPTIONS[0]["tooltip"]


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

    st.altair_chart((line + point).properties(height=380), width="stretch")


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
        st.markdown("#### 敏感性分析")
        st.caption("参数已锁定，围绕一键应用后的基准展开。")

        top1, top2, top3, top4 = st.columns(4)
        top1.metric("当前 OD", od_label)
        top2.metric("模型版本", model_label)
        top3.metric("锁定 ASC", f"{asc:.6f}")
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


def render_locked_sensitivity(uid, snapshot):
    st.subheader(f"{snapshot['od_label']} - 敏感性分析")
    with st.container(border=True):
        top_left, top_right = st.columns([3, 1])
        with top_left:
            st.markdown("#### 锁定基准")
            st.caption("参数已锁定，围绕一键应用后的基准展开。")
        with top_right:
            st.button(
                "退出敏感性分析",
                key=f"exit_sensitivity_{uid}",
                on_click=exit_sensitivity,
                args=(uid,),
                use_container_width=True,
            )

        metric_cols = st.columns(4)
        metric_cols[0].metric("模型版本", snapshot["model_label"])
        metric_cols[1].metric("锁定 ASC", f"{snapshot['asc']:.6f}")
        metric_cols[2].metric("民航票价", f"{snapshot['air_price']:.0f} 元")
        metric_cols[3].metric("高铁票价", f"{snapshot['rail_price']:.0f} 元")

        time_cols = st.columns(4)
        time_cols[0].metric("民航时间", f"{snapshot['air_time']:.1f} 小时")
        time_cols[1].metric("高铁时间", f"{snapshot['rail_time']:.1f} 小时")
        time_cols[2].metric("基准民航分担率", fmt_pct(snapshot["p_air"]))
        time_cols[3].metric("基准高铁分担率", fmt_pct(snapshot["p_rail"]))

    render_sensitivity_analysis(
        uid,
        snapshot["od_label"],
        snapshot["model_label"],
        snapshot["asc"],
        snapshot["beta_p"],
        snapshot["beta_t"],
        snapshot["air_price"],
        snapshot["rail_price"],
        snapshot["air_time"],
        snapshot["rail_time"],
        snapshot["p_air"],
        snapshot["p_rail"],
    )


def render_calculator(uid):
    data = OD_DATA[uid]
    city1 = data["city1"]
    city2 = data["city2"]
    od_label = f"{city1}-{city2}"

    if phase_key(uid) not in st.session_state:
        st.session_state[phase_key(uid)] = PREDICT_PHASE
    if correction_flag_key(uid) not in st.session_state:
        st.session_state[correction_flag_key(uid)] = False
    if correction_widget_key(uid) not in st.session_state:
        st.session_state[correction_widget_key(uid)] = False

    if st.session_state.get(phase_key(uid)) == SENSITIVITY_PHASE:
        snapshot = st.session_state.get(locked_snapshot_key(uid))
        if snapshot:
            render_locked_sensitivity(uid, snapshot)
            return
        st.session_state[phase_key(uid)] = PREDICT_PHASE

    st.subheader(f"{city1} - {city2}")

    with st.container(border=True):
        top_left, top_right = st.columns([1, 1])
        with top_left:
            correction_col, correction_help_col = st.columns([8, 1])
            with correction_col:
                st.write("")
                st.checkbox(
                    "现实修正",
                    key=correction_widget_key(uid),
                    on_change=sync_correction_checkbox,
                    args=(uid,),
                )
            with correction_help_col:
                st.write("")
                st.button(
                    "?",
                    key=f"correction_help_{uid}",
                    help="根据现实民航份额预览并应用修正后的 ASC。",
                )
        with top_right:
            model_labels = [option["label"] for option in MODEL_OPTIONS]
            model_key = f"model_{uid}"
            if st.session_state.get(model_key) not in model_labels:
                st.session_state[model_key] = MODEL_OPTIONS[0]["label"]
            model_select_col, model_help_col = st.columns([8, 1])
            with model_select_col:
                model_label = st.selectbox(
                    "模型版本",
                    model_labels,
                    index=0,
                    key=model_key,
                )
            model_name = model_name_from_label(model_label)
            model = data["models"][model_name]
            sync_model_defaults(uid, model_label, model)
            with model_help_col:
                st.write("")
                st.button(
                    "?",
                    key=f"model_help_{uid}",
                    help=model_tooltip_from_label(model_label),
                )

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
    u_air, p_air, p_rail = share_from_asc(
        const_input, beta_p, beta_t, price_delta, time_delta
    )

    show_correction = (
        st.session_state.get(correction_flag_key(uid), False)
        and st.session_state.get(phase_key(uid)) != CHOICE_PHASE
    )
    default_observed_share_pct = rounded_share_pct(data["real_p_air"])

    if show_correction:
        slider_key = f"observed_share_{uid}"
        if slider_key not in st.session_state:
            st.session_state[slider_key] = default_observed_share_pct

        cal_left, cal_right = st.columns([1, 1.35])
        with cal_left:
            with st.container(border=True, height=560):
                st.markdown("#### 现实份额校准")
                slider_col, back_col, reset_col = st.columns([5, 1, 1])
                with slider_col:
                    observed_share_pct = st.slider(
                        "现实民航份额 (%)",
                        min_value=1,
                        max_value=99,
                        step=1,
                        key=slider_key,
                        help="用于修正常数项 ASC。",
                    )
                    remember_input_value(slider_key, observed_share_pct)
                with back_col:
                    st.write("")
                    st.button(
                        "↶",
                        key=f"back_observed_share_{uid}",
                        help="回到前一步数值",
                        on_click=rollback_session_value,
                        args=(slider_key,),
                    )
                with reset_col:
                    st.write("")
                    st.button(
                        "↺",
                        key=f"rst_observed_share_{uid}",
                        help=f"恢复默认值: {default_observed_share_pct}%",
                        on_click=reset_session_value,
                        args=(slider_key, default_observed_share_pct),
                    )

                observed_share = observed_share_pct / 100
                calibrated_value = calibrated_asc(
                    observed_share, beta_p, beta_t, price_delta, time_delta
                )
                metric_col, apply_col = st.columns([2.2, 1])
                with metric_col:
                    st.metric("校准后 ASC", f"{calibrated_value:.6f}")
                    st.caption(f"当前现实民航份额：{observed_share_pct}%")
                with apply_col:
                    st.write("")
                    st.button(
                        "一键应用",
                        key=f"apply_calibration_{uid}",
                        on_click=apply_calibration,
                        args=(uid, calibrated_value),
                        use_container_width=True,
                    )
                st.markdown("##### 校准 ASC 公式")
                st.latex(
                    r"""
                    ASC^*=\ln\left(\frac{P_{air}}{1-P_{air}}\right)
                    -\beta_p\cdot\frac{\Delta P}{100}
                    -\beta_t\cdot\Delta T
                    """
                )
        with cal_right:
            with st.container(border=True, height=560):
                st.markdown("#### ASC 随真实份额变化")
                render_asc_curve(beta_p, beta_t, price_delta, time_delta, observed_share_pct)

    with st.container(border=True):
        st.markdown("#### 计算结果")
        r1, r2 = st.columns(2)
        r1.success(f"### 民航分担率 {fmt_pct(p_air)}")
        r2.success(f"### 高铁分担率 {fmt_pct(p_rail)}")

        with st.expander("查看模型计算细节"):
            render_share_formula(u_air, p_air, p_rail)

    if st.session_state.get(phase_key(uid)) == CHOICE_PHASE:
        snapshot = {
            "od_label": od_label,
            "model_label": model_label,
            "asc": const_input,
            "beta_p": beta_p,
            "beta_t": beta_t,
            "air_price": air_price,
            "rail_price": rail_price,
            "air_time": air_time,
            "rail_time": rail_time,
            "p_air": p_air,
            "p_rail": p_rail,
        }
        with st.container(border=True):
            st.markdown("#### 下一步")
            st.caption("已应用现实修正。可继续预测，或锁定当前参数进入敏感性分析。")
            choice_left, choice_right = st.columns(2)
            with choice_left:
                st.button(
                    "继续预测",
                    key=f"continue_prediction_{uid}",
                    on_click=continue_prediction,
                    args=(uid,),
                    use_container_width=True,
                )
            with choice_right:
                st.button(
                    "敏感性分析",
                    key=f"enter_sensitivity_{uid}",
                    on_click=enter_sensitivity,
                    args=(uid, snapshot),
                    use_container_width=True,
                )


tab1, tab2 = st.tabs(["长沙 - 上海", "上海 - 贵阳"])

with tab1:
    render_calculator("cs_sh")

with tab2:
    render_calculator("sh_gy")
