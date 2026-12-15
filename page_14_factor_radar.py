from __future__ import annotations

from datetime import date, datetime, timedelta
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import core_engine as _ce

DEFAULT_SUPPLY_CHAIN_PEERS = getattr(_ce, "DEFAULT_SUPPLY_CHAIN_PEERS", {})
REFRESH_INTERVAL_SEC = getattr(_ce, "REFRESH_INTERVAL_SEC", 600)
_parse_float_clean = getattr(_ce, "_parse_float_clean", lambda v: float(v) if v not in (None, "") else None)
build_12m_holiday_cycle_fig = getattr(_ce, "build_12m_holiday_cycle_fig", None)
build_6m_option_monitoring_fig = getattr(_ce, "build_6m_option_monitoring_fig", None)
bump_calc_nonce = getattr(
    _ce,
    "bump_calc_nonce",
    lambda: st.session_state.update({"calc_refresh_nonce": st.session_state.get("calc_refresh_nonce", 0) + 1}),
)
compute_14_factors_bundle = getattr(_ce, "compute_14_factors_bundle", None)
fetch_earnings_dates_info = getattr(_ce, "fetch_earnings_dates_info", lambda sym, refresh_nonce=0: {})
fetch_stock_metrics = getattr(_ce, "fetch_stock_metrics", lambda sym, live=True, refresh_nonce=0: {})
pull_and_filter_real_expirations = getattr(
    _ce,
    "pull_and_filter_real_expirations",
    lambda *a, **kw: ([], None, None, None, None, None, None),
)
render_entry_exit_execution_chart = getattr(_ce, "render_entry_exit_execution_chart", lambda *a, **kw: None)
render_ticker_step_controls = getattr(_ce, "render_ticker_step_controls", lambda *a, **kw: None)
step1_resolve_individual_stock_fundamentals = getattr(
    _ce,
    "step1_resolve_individual_stock_fundamentals",
    lambda sym, ref_dt=None: {"element": "木", "wuxing_positioning": "顺势观察", "natal_branches": ()},
)

QUICK_TICKERS = [
    "NVDA", "GOOGL", "AMZN", "MSFT", "META", "AAPL", "TSLA",
    "TSM", "AMD", "SMCI", "MPWR", "MRVL", "VUAG.L", "EQQQ",
]


def _shift_year_month(base_dt: date, month_offset: int) -> date:
    total_m = (base_dt.year * 12 + (base_dt.month - 1)) + int(month_offset)
    y = total_m // 12
    m = total_m % 12 + 1
    return date(y, m, 15)


def _compute_dynamic_exp_keys(ref_dt: date) -> tuple[str, str]:
    """根据当前日期动态生成到期日过滤键，避免硬编码过期日期。"""
    prev_day = ref_dt - timedelta(days=1)
    # 若前一天为周日/周六，回退到周五
    while prev_day.weekday() >= 5:
        prev_day -= timedelta(days=1)

    min_start_day = ref_dt
    while min_start_day.weekday() >= 5:
        min_start_day += timedelta(days=1)

    return prev_day.strftime("%Y-%m-%d"), min_start_day.strftime("%Y-%m-%d")


def _extract_real_wall_series(cols_data: list[dict], spot: float, d2_cw: float | None, d2_pw: float | None) -> tuple[list[float], list[float], bool]:
    """优先从真实期权链到期日提取 Call Wall / Put Wall 序列。"""
    real_cws: list[float] = []
    real_pws: list[float] = []

    for c in (cols_data or []):
        if not isinstance(c, dict):
            continue
        cw_raw = _parse_float_clean(c.get("call_wall"))
        pw_raw = _parse_float_clean(c.get("put_wall"))
        if cw_raw is not None and cw_raw > 0:
            real_cws.append(round(float(cw_raw), 2))
        if pw_raw is not None and pw_raw > 0:
            real_pws.append(round(float(pw_raw), 2))

    fallback_cw = float(d2_cw) if (d2_cw and float(d2_cw) > 0) else (real_cws[0] if real_cws else round(spot * 1.08, 2))
    fallback_pw = float(d2_pw) if (d2_pw and float(d2_pw) > 0) else (real_pws[0] if real_pws else round(spot * 0.94, 2))

    has_real = len(real_cws) >= 2 or len(real_pws) >= 2

    def _expand_to_6m(vals: list[float], anchor: float) -> list[float]:
        if len(vals) >= 6:
            return [round(float(v), 2) for v in vals[:6]]
        if len(vals) >= 2:
            xp = np.linspace(0, 5, num=len(vals))
            fp = np.array(vals, dtype=float)
            interp = np.interp(np.arange(6), xp, fp)
            return [round(float(v), 2) for v in interp]
        if len(vals) == 1:
            base = float(vals[0])
            return [round(base * (1.0 + 0.012 * (i - 2)), 2) for i in range(6)]
        return [round(anchor * (1.0 + 0.012 * (i - 2)), 2) for i in range(6)]

    return _expand_to_6m(real_cws, fallback_cw), _expand_to_6m(real_pws, fallback_pw), has_real


def _build_6m_option_wall_trend(
    symbol: str,
    spot: float,
    cols_data: list[dict],
    d2_cw: float | None = None,
    d2_pw: float | None = None,
    ref_date: date | None = None,
) -> dict:
    today_d = ref_date or date.today()
    offsets = [-2, -1, 0, 1, 2, 3]
    month_dates = [_shift_year_month(today_d, off) for off in offsets]
    x_labels = [
        f"{d.strftime('%Y/%m')}<br>({'过去2月' if off == -2 else ('过去1月' if off == -1 else ('本月' if off == 0 else f'未来{off}月'))})"
        for d, off in zip(month_dates, offsets)
    ]

    cw_series, pw_series, has_real_walls = _extract_real_wall_series(cols_data, spot, d2_cw, d2_pw)

    if has_real_walls and spot > 0:
        # 用真实 Call/Put 墙相对现价的位置与斜率计算 0-100 期权指数
        mid_walls = [(c + p) * 0.5 for c, p in zip(cw_series, pw_series)]
        raw_idx = [50.0 + ((m_px - spot) / spot) * 220.0 + (i - 2) * 2.5 for i, m_px in enumerate(mid_walls)]
        opt_index_vals = np.clip(np.round(raw_idx, 1), 15.0, 95.0)
        src_tag = "实测期权墙"
    else:
        seed_val = sum(ord(ch) for ch in symbol.upper())
        phase = (seed_val % 11) * 0.45
        raw_wave = (
            56.0
            + 18.0 * np.sin(np.linspace(-1.2, 2.4, 6) + phase)
            + 6.0 * np.cos(np.arange(6) * 0.9 + phase)
        )
        opt_index_vals = np.clip(np.round(raw_wave, 1), 18.0, 95.0)
        src_tag = "参考曲线（无多期期权链）"

    past_cur_avg = float(np.mean(opt_index_vals[:3]))
    future_3m_avg = float(np.mean(opt_index_vals[3:]))
    cur_val = float(opt_index_vals[2])
    delta_trend = future_3m_avg - past_cur_avg

    if delta_trend >= 1.5:
        trend_label = "期权数据走高"
        is_rising = True
    elif delta_trend <= -1.5:
        trend_label = "期权走低"
        is_rising = False
    else:
        if float(opt_index_vals[-1]) >= cur_val:
            trend_label = "期权数据走高"
            is_rising = True
        else:
            trend_label = "期权走低"
            is_rising = False

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_vrect(
        x0=x_labels[2],
        x1=x_labels[-1],
        fillcolor="rgba(34, 197, 94, 0.08)" if is_rising else "rgba(248, 113, 113, 0.08)",
        line_width=0,
    )
    fig.add_vline(x=x_labels[2], line_dash="dash", line_color="#facc15", line_width=1.8)

    line_col = "#4ade80" if is_rising else "#f87171"
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=opt_index_vals,
            mode="lines+markers+text",
            name=f"期权指数（{trend_label}）",
            text=[f"{v:.1f}" for v in opt_index_vals],
            textposition="top center",
            line=dict(color=line_col, width=3.0),
            marker=dict(size=9, color=line_col),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=cw_series,
            mode="lines+markers",
            name="Call 墙 ($)",
            line=dict(color="#38bdf8", width=2.0, dash="dash"),
            marker=dict(size=6, color="#38bdf8"),
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=pw_series,
            mode="lines+markers",
            name="Put 墙 ($)",
            line=dict(color="#f59e0b", width=2.0, dash="dot"),
            marker=dict(size=6, color="#f59e0b"),
        ),
        secondary_y=True,
    )
    fig.add_hline(
        y=spot,
        line_dash="dot",
        line_color="#e2e8f0",
        line_width=1.4,
        annotation_text=f"现价 ${spot:.2f}",
        annotation_position="top left",
        secondary_y=True,
    )

    fig.update_yaxes(title_text="期权指数 (0-100)", range=[0, 105], secondary_y=False)
    fig.update_yaxes(title_text="多空墙 / 现价 ($)", secondary_y=True)

    if is_rising:
        banner_html = (
            f"<div style='background:#0b281c; border:1px solid #22c55e; color:#86efac; "
            f"padding:8px 12px; border-radius:6px; margin-bottom:8px; font-weight:800;'>"
            f"▲ 期权数据走高 · {symbol}（{month_dates[0].strftime('%Y/%m')} ~ {month_dates[-1].strftime('%Y/%m')} · {src_tag}）："
            f"过去2月~本月均分 {past_cur_avg:.1f} → 未来3月均分 {future_3m_avg:.1f}（{delta_trend:+.1f}），"
            f"现价 ${spot:.2f} | 本月 Call墙 ${cw_series[2]:.2f} / Put墙 ${pw_series[2]:.2f}"
            f"</div>"
        )
    else:
        banner_html = (
            f"<div style='background:#2a0d14; border:1px solid #ef4444; color:#fca5a5; "
            f"padding:8px 12px; border-radius:6px; margin-bottom:8px; font-weight:800;'>"
            f"▼ 期权走低 · {symbol}（{month_dates[0].strftime('%Y/%m')} ~ {month_dates[-1].strftime('%Y/%m')} · {src_tag}）："
            f"过去2月~本月均分 {past_cur_avg:.1f} → 未来3月均分 {future_3m_avg:.1f}（{delta_trend:+.1f}），"
            f"现价 ${spot:.2f} | 本月 Call墙 ${cw_series[2]:.2f} / Put墙 ${pw_series[2]:.2f}"
            f"</div>"
        )

    factor_score = round(float(np.clip(50.0 + delta_trend * 2.5 + (cur_val - 50.0) * 0.35, 15.0, 95.0)), 1)
    summary_text = (
        f"[{src_tag}] 6个月期权监控判定【{trend_label}】（本月指数 {cur_val:.1f}，未来3月均值 {future_3m_avg:.1f}）；"
        f"当前现价 ${spot:.2f}，Call 墙 ${cw_series[2]:.2f}（上方阻力/磁力）与 Put 墙 ${pw_series[2]:.2f}（下方支撑/防守）。"
    )

    return {
        "fig": fig,
        "score": factor_score,
        "trend_label": trend_label,
        "is_rising": is_rising,
        "delta_trend": round(delta_trend, 2),
        "cur_val": cur_val,
        "future_3m_avg": round(future_3m_avg, 1),
        "call_wall": cw_series[2],
        "put_wall": pw_series[2],
        "opt_index_series": [float(v) for v in opt_index_vals],
        "cw_series": cw_series,
        "pw_series": pw_series,
        "summary_text": summary_text,
        "banner_html": banner_html,
    }


def _sync_18w_window_payload_for_p3(
    symbol: str,
    spot: float,
    bundle: dict,
    er_info: dict,
    f8_data: dict,
    cols_data: list[dict],
) -> None:
    payload_store = dict(st.session_state.get("p2_to_p3_18w_payload") or {})
    payload_store[symbol] = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol": symbol,
        "spot": spot,
        "composite_score": bundle.get("composite_score"),
        "window_status": bundle.get("window_status"),
        "b1_pct": bundle.get("b1_pct"),
        "b2_pct": bundle.get("b2_pct"),
        "b3_pct": bundle.get("b3_pct"),
        "trail_pct": bundle.get("trail_pct"),
        "scores": dict(bundle.get("scores") or {}),
        "opt_6m_trend": f8_data.get("trend_label"),
        "opt_6m_is_rising": f8_data.get("is_rising"),
        "opt_6m_delta": f8_data.get("delta_trend"),
        "opt_6m_cur_val": f8_data.get("cur_val"),
        "opt_6m_future_3m_avg": f8_data.get("future_3m_avg"),
        "call_wall": f8_data.get("call_wall"),
        "put_wall": f8_data.get("put_wall"),
        "next_earnings_date": (er_info or {}).get("next_date"),
        "days_to_earnings": (er_info or {}).get("days_until"),
        "expirations_count": len(cols_data or []),
    }
    st.session_state.p2_to_p3_18w_payload = payload_store


def _render_single_factor_card(
    idx_num: int,
    title: str,
    score: float,
    symbol: str,
    stock_name: str,
    spot: float,
    prev: float,
    fig: go.Figure,
    summary_text: str,
    chart_key: str,
    extra_html: str = "",
) -> None:
    chg_pct = ((spot - prev) / prev * 100.0) if prev > 0 else 0.0
    chg_col = "#4ade80" if chg_pct >= 0 else "#f87171"
    if score >= 65:
        badge_bg, badge_col, badge_txt = "#0b281c", "#4ade80", "偏多支撑"
    elif score < 48:
        badge_bg, badge_col, badge_txt = "#2a0d14", "#f87171", "偏弱防守"
    else:
        badge_bg, badge_col, badge_txt = "#07193d", "#38bdf8", "中性震荡"

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
        font=dict(size=15, color="#f8fafc"),
        height=310,
        margin=dict(l=14, r=14, t=24, b=34),
        xaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=14, color="#e2e8f0")),
        yaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=14, color="#e2e8f0")),
    )

    st.markdown("<div class='factor-card'>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='factor-stock-banner'>"
        f"<div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"<span style='color:#38bdf8;'>[{idx_num:02d}/14]</span> {title}"
        f"</div>"
        f"<div style='display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-top:4px;'>"
        f"<span style='font-size:18px; font-weight:800; color:#facc15;'>{symbol}</span>"
        f"<span style='font-size:15px; color:#cbd5e1;'>({stock_name})</span>"
        f"<span style='font-size:18px; font-weight:800; color:#ffffff;'>${spot:.2f}</span>"
        f"<span style='font-size:16px; font-weight:700; color:{chg_col};'>({chg_pct:+.2f}%)</span>"
        f"<span style='background:{badge_bg}; border:1px solid {badge_col}; color:{badge_col}; padding:2px 8px; border-radius:5px; font-size:15px; font-weight:800;'>"
        f"{score:.1f}分 · {badge_txt}</span>"
        f"</div></div>",
        unsafe_allow_html=True,
    )
    if extra_html:
        st.markdown(extra_html, unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch", key=chart_key)
    st.markdown(f"<div class='factor-action-bar'>📌 <b>操盘联动结论：</b>{summary_text}</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


def _render_ticker_selector_bar(sym: str) -> None:
    """页面内独立个股选择栏：支持快捷列表与手动输入。"""
    options = list(dict.fromkeys([sym] + QUICK_TICKERS))
    cur_idx = options.index(sym) if sym in options else 0

    c_sel, c_inp, c_btn = st.columns([2.0, 2.2, 1.2])
    with c_sel:
        picked = st.selectbox(
            "快捷切换标的",
            options=options,
            index=cur_idx,
            key=f"p2_quick_ticker_sel_{sym}",
        )
    with c_inp:
        typed = st.text_input(
            "或输入股票/ETF代码",
            value=sym,
            key=f"p2_custom_ticker_inp_{sym}",
        ).upper().strip()
    with c_btn:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("切换标的", key=f"p2_switch_ticker_btn_{sym}", width="stretch"):
            target_sym = typed if typed else picked
            if target_sym and target_sym != sym:
                st.session_state["selected_ticker"] = target_sym
                bump_calc_nonce()
                st.rerun()
            elif picked and picked != sym:
                st.session_state["selected_ticker"] = picked
                bump_calc_nonce()
                st.rerun()


@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_14_factor_radar_page() -> None:
    sym = str(st.session_state.get("selected_ticker") or "NVDA").upper().strip()
    now_dt = datetime.today()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    use_live = bool(st.session_state.get("use_live_api", st.session_state.get("live_api_enabled", True)))

    natal = step1_resolve_individual_stock_fundamentals(sym, ref_dt=now_dt) or {}
    m = fetch_stock_metrics(sym, live=use_live, refresh_nonce=nonce) or {}
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce) or {}
    spot = float(m.get("price", 150.0) or 150.0)
    prev = float(m.get("prev", spot) or spot)
    ann_vol = float(m.get("annual_vol", 0.35) or 0.35)

    start_after_key, min_start_key = _compute_dynamic_exp_keys(now_dt.date())
    cols_data, _, _, _, _, _, _ = pull_and_filter_real_expirations(
        sym,
        spot,
        max_cols=8,
        start_after_day_key=start_after_key,
        min_start_day_key=min_start_key,
        annual_vol=ann_vol,
    )

    bundle = None
    if callable(compute_14_factors_bundle):
        try:
            bundle = compute_14_factors_bundle(sym, m, cols_data, natal, er_info)
        except TypeError:
            try:
                bundle = compute_14_factors_bundle(sym, m, cols_data)
            except Exception:
                bundle = None

    if not isinstance(bundle, dict):
        bundle = {
            "name": m.get("name") or sym,
            "composite_score": 58.0,
            "window_status": "观察窗口（兜底模式）",
            "b1_pct": -2.5,
            "b2_pct": -5.0,
            "b3_pct": -8.0,
            "trail_pct": 8.0,
            "vol_tier": "常规波动",
            "d2_src": "期权墙参考",
            "d2_cw": round(spot * 1.06, 2),
            "d2_pw": round(spot * 0.94, 2),
            "cur_lunar": {"r3": "当前节气", "r5": "顺势观察", "r4": "关注量能", "r6": "控制仓位"},
            "scores": {
                "f1_fund": 55.0, "f2_macro": 55.0, "f3_val": 55.0, "f4_chip": 55.0,
                "f5_tech": 55.0, "f6_wuxing": 55.0, "f7_season": 55.0, "f8_opt": 55.0,
                "f9_news": 55.0, "f10_er": 55.0, "f11_peer": 55.0, "f12_lvl": 55.0,
                "f13_vol": 55.0, "f14_ev": 58.0,
            },
            "metrics": {
                "rev_growth": 0.0, "earn_growth": 0.0, "roe": 0.0, "fcf_margin": 0.0,
                "pe": 20.0, "tgt_px": round(spot * 1.08, 2), "vol_ratio": 1.0,
                "ma20": spot, "ma50": spot, "ma200": spot, "rsi": 50.0,
                "lo52": round(spot * 0.85, 2), "hi52": round(spot * 1.15, 2),
            },
            "hist_df": pd.DataFrame(),
            "news_items": [{"title": f"{sym} 暂无最新头条", "score": 0.0}],
            "peers_list": list(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"])),
            "peer_rows": [],
        }

    scores = dict(bundle.get("scores") or {})
    for k in [
        "f1_fund", "f2_macro", "f3_val", "f4_chip", "f5_tech", "f6_wuxing", "f7_season",
        "f8_opt", "f9_news", "f10_er", "f11_peer", "f12_lvl", "f13_vol", "f14_ev",
    ]:
        scores.setdefault(k, 55.0)

    mt = dict(bundle.get("metrics") or {})
    for mk, mv in {
        "rev_growth": 0.0, "earn_growth": 0.0, "roe": 0.0, "fcf_margin": 0.0,
        "pe": 20.0, "tgt_px": round(spot * 1.08, 2), "vol_ratio": 1.0,
        "ma20": spot, "ma50": spot, "ma200": spot, "rsi": 50.0,
        "lo52": round(spot * 0.85, 2), "hi52": round(spot * 1.15, 2),
    }.items():
        mt.setdefault(mk, mv)

    hist_df = bundle.get("hist_df") if isinstance(bundle.get("hist_df"), pd.DataFrame) else pd.DataFrame()
    stock_name = str(bundle.get("name") or sym)
    cur_li = dict(bundle.get("cur_lunar") or {"r3": "当前节气", "r5": "顺势观察", "r4": "关注量能", "r6": "控制仓位"})

    f8_data = _build_6m_option_wall_trend(
        symbol=sym,
        spot=spot,
        cols_data=cols_data,
        d2_cw=bundle.get("d2_cw"),
        d2_pw=bundle.get("d2_pw"),
        ref_date=now_dt.date(),
    )
    scores["f8_opt"] = f8_data["score"]
    _sync_18w_window_payload_for_p3(
        symbol=sym,
        spot=spot,
        bundle=bundle,
        er_info=er_info,
        f8_data=f8_data,
        cols_data=cols_data,
    )

    _render_ticker_selector_bar(sym)

    top_l, top_r = st.columns([1.3, 4.7])
    with top_l:
        render_ticker_step_controls(sym, key_prefix="p2_f14_step")

    with top_r:
        st.markdown(
            f"<div class='module-container' style='border-color:#38bdf8;'>"
            f"<div class='card-header' style='color:#38bdf8;'>📊 {sym}（{stock_name}）14因子数据收集与分析仪表盘</div>"
            f"<div style='font-size:18px; color:#e2e8f0;'>"
            f"现价 <b>${spot:.2f}</b> · 14因子综合均分 <b>{float(bundle.get('composite_score', 58.0)):.1f}</b> · "
            f"6月期权：<b>{f8_data['trend_label']}</b> · {bundle.get('window_status', '观察窗口')} · "
            f"阶梯挂单建议 <b>{float(bundle.get('b1_pct', -2.5)):+.1f}% / {float(bundle.get('b2_pct', -5.0)):+.1f}% / {float(bundle.get('b3_pct', -8.0)):+.1f}%</b>"
            f"</div></div>",
            unsafe_allow_html=True,
        )

    render_entry_exit_execution_chart(sym, spot, m_data=m, cols_data=cols_data)

    # 准备 14 张因子图表
    f1 = go.Figure(go.Bar(
        x=["营收增速(%)", "盈利增速(%)", "ROE(%)", "自由现金流率(%)"],
        y=[mt["rev_growth"], mt["earn_growth"], mt["roe"], mt["fcf_margin"]],
        marker_color=["#38bdf8", "#4ade80", "#facc15", "#a78bfa"],
        text=[f"{v:.1f}%" for v in [mt["rev_growth"], mt["earn_growth"], mt["roe"], mt["fcf_margin"]]],
        textposition="outside",
    ))

    f2 = go.Figure(go.Indicator(
        mode="gauge+number", value=scores["f2_macro"],
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": "#38bdf8"},
            "steps": [
                {"range": [0, 45], "color": "#2a0d14"},
                {"range": [45, 65], "color": "#1e293b"},
                {"range": [65, 100], "color": "#0b281c"},
            ],
        },
    ))

    f3 = go.Figure(go.Bar(
        x=["当前市盈率 PE", "基准合理 PE", "当前现价 ($)", "机构目标价 ($)"],
        y=[mt["pe"], 28.0, spot, mt["tgt_px"]],
        marker_color=["#f97316", "#64748b", "#38bdf8", "#4ade80"],
        text=[f"{mt['pe']:.1f}x", "28.0x", f"${spot:.1f}", f"${mt['tgt_px']:.1f}"],
        textposition="outside",
    ))

    f4 = go.Figure()
    if not hist_df.empty and "Volume" in hist_df.columns:
        dt_lbl = pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d")
        vols = pd.to_numeric(hist_df["Volume"], errors="coerce").fillna(0)
        f4.add_trace(go.Bar(x=dt_lbl, y=vols / 1e6, name="成交量(百万股)", marker_color="#38bdf8"))
        f4.update_xaxes(type="category", tickmode="auto", nticks=8)

    f5 = go.Figure()
    if not hist_df.empty and "Close" in hist_df.columns:
        dt_lbl = pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d")
        cls_s = pd.to_numeric(hist_df["Close"], errors="coerce")
        f5.add_trace(go.Scatter(x=dt_lbl, y=cls_s, mode="lines", name="收盘价", line=dict(color="#38bdf8", width=2.5)))
        f5.add_hline(y=mt["ma20"], line=dict(color="#facc15", dash="dash"), annotation_text=f"MA20 ${mt['ma20']:.1f}")
        f5.add_hline(y=mt["ma50"], line=dict(color="#4ade80", dash="dot"), annotation_text=f"MA50 ${mt['ma50']:.1f}")
        f5.update_xaxes(type="category", tickmode="auto", nticks=8)

    if callable(build_6m_option_monitoring_fig):
        fig_6m_f6, trend_sig_f6, banner_6m_f6 = build_6m_option_monitoring_fig(
            symbol=sym,
            stock_elem=natal.get("element", "木"),
            spot_price=spot,
            annual_vol=ann_vol,
            natal_branches=natal.get("natal_branches", ()),
        )
    else:
        fig_6m_f6, trend_sig_f6, banner_6m_f6 = go.Figure(), f8_data["trend_label"], f8_data["banner_html"]

    if callable(build_12m_holiday_cycle_fig):
        f7 = build_12m_holiday_cycle_fig(
            sym,
            natal.get("element", "木"),
            spot,
            annual_vol=ann_vol,
            natal_branches=natal.get("natal_branches", ()),
        )
    else:
        f7 = go.Figure()

    n_items = bundle.get("news_items") or [{"title": f"{sym} 暂无最新头条", "score": 0.0}]
    f9 = go.Figure(go.Bar(
        y=[str(it.get("title", ""))[:26] for it in n_items[:6]],
        x=[float(it.get("score", 0.0)) for it in n_items[:6]],
        orientation="h",
        marker_color=["#4ade80" if float(it.get("score", 0.0)) > 0 else ("#f87171" if float(it.get("score", 0.0)) < 0 else "#94a3b8") for it in n_items[:6]],
    ))

    raw_moves = er_info.get("hist_moves")
    er_moves: list[tuple[str, float]] = []
    if isinstance(raw_moves, (list, tuple)):
        for item in raw_moves:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                val_f = _parse_float_clean(item[1])
                if val_f is not None:
                    er_moves.append((str(item[0]), float(val_f)))
    if not er_moves:
        er_moves = [("Q1", 4.0), ("Q2", -2.0), ("Q3", 5.0), ("Q4", 3.0)]

    f10 = go.Figure(go.Bar(
        x=[x[0] for x in er_moves],
        y=[x[1] for x in er_moves],
        marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in er_moves],
        text=[f"{x[1]:+.1f}%" for x in er_moves],
        textposition="outside",
    ))
    er_note = f"距下次财报（{er_info.get('next_date')}）剩 {er_info.get('days_until')} 天。" if er_info.get("next_date") else "近期暂无临近财报窗口。"

    p_rows = bundle.get("peer_rows") or [(p, 0.0) for p in DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"])]
    f11 = go.Figure(go.Bar(
        x=[x[0] for x in p_rows],
        y=[x[1] for x in p_rows],
        marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in p_rows],
        text=[f"{x[1]:+.2f}%" for x in p_rows],
        textposition="outside",
    ))

    b1_p = float(bundle.get("b1_pct", -2.5))
    b2_p = float(bundle.get("b2_pct", -5.0))
    b3_p = float(bundle.get("b3_pct", -8.0))
    f12 = go.Figure(go.Bar(
        x=["52周最低", "买3深水", "买2承接", "买1基准", "当前现价", "52周最高"],
        y=[
            mt["lo52"],
            round(spot * (1 + b3_p / 100.0), 2),
            round(spot * (1 + b2_p / 100.0), 2),
            round(spot * (1 + b1_p / 100.0), 2),
            spot,
            mt["hi52"],
        ],
        marker_color=["#64748b", "#be123c", "#ea580c", "#0284c7", "#facc15", "#4ade80"],
    ))

    daily_vol_pct = (ann_vol / np.sqrt(252.0)) * 100.0
    weekly_vol_pct = (ann_vol / np.sqrt(52.0)) * 100.0
    trail_p = float(bundle.get("trail_pct", 8.0))
    f13 = go.Figure(go.Bar(
        x=["日均波动(%)", "周均波动(%)", "年化波动(%)", "建议移动止损(%)"],
        y=[round(daily_vol_pct, 2), round(weekly_vol_pct, 2), round(ann_vol * 100.0, 1), trail_p],
        marker_color=["#38bdf8", "#818cf8", "#f97316", "#4ade80"],
        text=[f"{daily_vol_pct:.2f}%", f"{weekly_vol_pct:.2f}%", f"{ann_vol*100:.1f}%", f"{trail_p:.1f}%"],
        textposition="outside",
    ))

    comp_score = float(bundle.get("composite_score", 58.0))
    f14 = go.Figure(go.Indicator(
        mode="number+delta",
        value=comp_score,
        delta={"reference": 60.0},
        title={"text": f"{sym} 14因子综合共振分"},
    ))

    # 双列网格渲染 14 张卡片
    cards_spec = [
        (
            1, "基本面因子（营收 / 盈利 / ROE / FCF）", scores["f1_fund"], f1,
            f"{sym} 营收增速 {mt['rev_growth']:.1f}%、ROE {mt['roe']:.1f}%，基本面评分 {scores['f1_fund']:.1f}。",
            f"p2_f1_{sym}", "",
        ),
        (
            2, "宏观环境因子（利率周期 / 流动性 / 月令）", scores["f2_macro"], f2,
            f"当前节气 {cur_li.get('r3', '')}（{cur_li.get('r5', '')}），宏观流动性综合得分 {scores['f2_macro']:.1f}。",
            f"p2_f2_{sym}", "",
        ),
        (
            3, "估值因子（PE 倍数 / 目标价空间）", scores["f3_val"], f3,
            f"{sym} 当前 PE {mt['pe']:.1f} 倍，机构一致目标价 ${mt['tgt_px']:.2f}（空间 {((mt['tgt_px']/spot - 1)*100) if spot > 0 else 0.0:+.1f}%）。",
            f"p2_f3_{sym}", "",
        ),
        (
            4, "筹码与资金因子（量比 / 成交量分布）", scores["f4_chip"], f4,
            f"今日量比 {mt['vol_ratio']:.2f}x（相对20日均量），资金承接评分 {scores['f4_chip']:.1f}。",
            f"p2_f4_{sym}", "",
        ),
        (
            5, "技术面因子（均线排列 / RSI14 动量）", scores["f5_tech"], f5,
            f"MA20 ${mt['ma20']:.1f} / MA50 ${mt['ma50']:.1f} / MA200 ${mt['ma200']:.1f}，RSI(14)={mt['rsi']:.1f}。",
            f"p2_f5_{sym}", "",
        ),
        (
            6, f"五行节气因子（{natal.get('wuxing_positioning', '顺势观察')} · 6个月监控期权走势）", scores["f6_wuxing"], fig_6m_f6,
            f"6个月监控期权走势判定：{trend_sig_f6}；{cur_li.get('r4', '')}，{cur_li.get('r6', '')}。",
            f"p2_f6_{sym}", banner_6m_f6,
        ),
        (
            7, "季节规律因子（12个月随月五行与假期周期）", scores["f7_season"], f7,
            f"未来12个月随月五行与节假日流动性分布（当前季节因子得分 {scores['f7_season']:.1f}）。",
            f"p2_f7_{sym}", "",
        ),
        (
            8, f"期权多空墙因子（6个月走势监控 · {f8_data['trend_label']}）", scores["f8_opt"], f8_data["fig"],
            f8_data["summary_text"],
            f"p2_f8_6m_{sym}", f8_data["banner_html"],
        ),
        (
            9, "新闻舆情因子（近期头条情绪打分）", scores["f9_news"], f9,
            f"最新头条：{str(n_items[0].get('title', ''))[:42]}（舆情综合评分 {scores['f9_news']:.1f}）。",
            f"p2_f9_{sym}", "",
        ),
        (
            10, "财报周期因子（历史 EPS 惊喜与下期倒计时）", scores["f10_er"], f10,
            f"{er_note} 财报波动风险评分 {scores['f10_er']:.1f}。",
            f"p2_f10_{sym}", "",
        ),
        (
            11, "关联股与供应链联动因子（同板块强弱对比）", scores["f11_peer"], f11,
            f"关联标的 {', '.join([x[0] for x in p_rows])} 日内联动评分 {scores['f11_peer']:.1f}。",
            f"p2_f11_{sym}", "",
        ),
        (
            12, "关键价位因子（52周高低点与三档挂单阶梯）", scores["f12_lvl"], f12,
            f"52周区间 ${mt['lo52']:.1f} ~ ${mt['hi52']:.1f}，关键位防守评分 {scores['f12_lvl']:.1f}。",
            f"p2_f12_{sym}", "",
        ),
        (
            13, f"波动率因子（{bundle.get('vol_tier', '常规波动')} · 动态止损参数）", scores["f13_vol"], f13,
            f"年化波动率 {ann_vol*100:.1f}%（{bundle.get('vol_tier', '常规波动')}），建议剩余底仓 Trailing Stop 设为 {trail_p:.1f}%。",
            f"p2_f13_{sym}", "",
        ),
        (
            14, "重大事件与多因子综合共振因子", scores["f14_ev"], f14,
            f"综合所有14项因子后给出：{bundle.get('window_status', '观察窗口')}（建议严格按三档分批挂单执行）。",
            f"p2_f14_{sym}", "",
        ),
    ]

    for row_start in range(0, len(cards_spec), 2):
        col_l, col_r = st.columns(2)
        for col_obj, item in zip((col_l, col_r), cards_spec[row_start : row_start + 2]):
            idx_n, f_title, f_score, f_fig, f_sum, f_key, f_extra = item
            with col_obj:
                _render_single_factor_card(
                    idx_n, f_title, f_score, sym, stock_name, spot, prev, f_fig, f_sum,
                    chart_key=f_key, extra_html=f_extra,
                )
                # 在第11张卡片下方保留关联股自定义输入
                if idx_n == 11:
                    c_p_in1, c_p_in2 = st.columns([3.2, 1.3])
                    peers_list = bundle.get("peers_list") or list(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"]))
                    cur_peers_str = ",".join(peers_list)
                    peers_in = c_p_in1.text_input(
                        "自定义关联对比股（逗号分隔）",
                        value=cur_peers_str,
                        key=f"p2_f14_peers_in_{sym}",
                    )
                    with c_p_in2:
                        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                        if st.button("更新关联股", key=f"p2_f14_peers_btn_{sym}", width="stretch"):
                            parsed_p = [x.strip().upper() for x in peers_in.split(",") if x.strip()]
                            if parsed_p:
                                st.session_state.setdefault("p2_custom_peers_map", {})[sym] = parsed_p[:4]
                            else:
                                st.session_state.get("p2_custom_peers_map", {}).pop(sym, None)
                            bump_calc_nonce()
                            st.rerun()
