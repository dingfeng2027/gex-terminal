from datetime import datetime
import hashlib
import hmac
import os
import streamlit as st

from core_engine import (
    DEFAULT_TICKERS,
    REFRESH_INTERVAL_SEC,
    _parse_float_clean,
    add_persisted_ticker,
    bump_calc_nonce,
    fetch_stock_metrics,
    init_session_state,
    remove_persisted_ticker,
    select_ticker_with_natal_first,
    step1_resolve_individual_stock_fundamentals,
)
from page_stock_analysis import render_stock_analysis
from page_14_factors import render_14_factor_radar_page


# ==================== 页面配置与密码门禁 ====================

st.set_page_config(
    page_title="CAPITAL QUANT v2",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DEFAULT_ACCESS_PASSWORD = "888888"


def _get_expected_password() -> str:
    try:
        secret_pw = st.secrets.get("APP_PASSWORD")
        if secret_pw:
            return str(secret_pw).strip()
    except Exception:
        pass
    env_pw = os.environ.get("CAPITAL_QUANT_PASSWORD", "").strip()
    return env_pw if env_pw else DEFAULT_ACCESS_PASSWORD


def _password_digest(pw: str) -> str:
    return hashlib.sha256(f"CQ_V2_SALT::{pw}".encode("utf-8")).hexdigest()


def render_password_gate() -> None:
    expected_pw = _get_expected_password()
    expected_hash = _password_digest(expected_pw)
    if st.session_state.get("auth_verified_hash") == expected_hash:
        return

    st.markdown(
        """
        <style>
            .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
                background-color: #040d21 !important;
                color: #f8fafc !important;
            }
            [data-testid="stHeader"] {
                background: transparent !important;
                height: 0px !important;
            }
            .auth-shell {
                max-width: 560px;
                margin: 48px auto 16px auto;
                background: #061430;
                border: 2px solid #2563eb;
                border-radius: 12px;
                padding: 26px 22px;
                box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
            }
            .auth-title {
                font-size: 39px;
                font-weight: 800;
                color: #60a5fa;
                margin-bottom: 10px;
                text-align: center;
            }
            .auth-sub {
                font-size: 23px;
                color: #cbd5e1;
                text-align: center;
                line-height: 1.45;
            }
            .stTextInput input {
                background-color: #07193d !important;
                color: #f8fafc !important;
                border: 1.5px solid #3b82f6 !important;
                font-size: 26px !important;
                min-height: 54px !important;
            }
            .stButton > button, button[kind="secondary"], button[kind="primary"] {
                background-color: #1d4ed8 !important;
                color: #ffffff !important;
                border: 1px solid #60a5fa !important;
                border-radius: 8px !important;
                font-weight: 700 !important;
                font-size: 23px !important;
                min-height: 54px !important;
                width: 100% !important;
            }
        </style>
        <div class="auth-shell">
            <div class="auth-title">CAPITAL QUANT v2</div>
            <div class="auth-sub">终端已启用访问密码保护<br>请输入访问密码后进入系统</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, mid_col, _ = st.columns([1, 2, 1])
    with mid_col:
        with st.form("cq_password_form", clear_on_submit=False):
            pwd_input = st.text_input(
                "访问密码",
                type="password",
                placeholder="请输入访问密码",
                label_visibility="collapsed",
            )
            submitted = st.form_submit_button("解锁进入系统", use_container_width=True)
            if submitted:
                if hmac.compare_digest(_password_digest(pwd_input or ""), expected_hash):
                    st.session_state["auth_verified_hash"] = expected_hash
                    st.rerun()
                else:
                    st.error("密码错误，请重新输入。")

    st.stop()


render_password_gate()
init_session_state()


# ==================== 全局深色响应式样式 ====================

st.markdown(
    """
    <style>
        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stMarkdownContainer"] {
            background-color: #040d21 !important;
            color: #f8fafc !important;
            max-width: 100vw !important;
            overflow-x: hidden !important;
            font-size: 21px !important;
        }
        [data-testid="stHeader"] {
            background: transparent !important;
            height: 0px !important;
        }
        .block-container, [data-testid="stMainBlockContainer"] {
            max-width: 100% !important;
            width: 100% !important;
            padding-top: 0.4rem !important;
            padding-bottom: 1.1rem !important;
            padding-left: 0.5rem !important;
            padding-right: 0.5rem !important;
            box-sizing: border-box !important;
        }
        [data-testid="stPlotlyChart"], [data-testid="stPyplot"], iframe {
            max-width: 100% !important;
            width: 100% !important;
            box-sizing: border-box !important;
        }
        .stButton > button, button[kind="secondary"], button[kind="primary"] {
            background-color: #0b2454 !important;
            color: #f8fafc !important;
            border: 1.5px solid #3b82f6 !important;
            border-radius: 8px !important;
            font-weight: 700 !important;
            font-size: clamp(18px, 1.6vw, 23px) !important;
            line-height: 1.2 !important;
            min-height: 48px !important;
            padding: 7px 10px !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
            opacity: 1 !important;
        }
        .stButton > button *,
        .stButton > button p,
        .stButton > button span,
        .stButton > button div,
        button[kind="secondary"] *,
        button[kind="primary"] * {
            color: #f8fafc !important;
            font-size: clamp(18px, 1.6vw, 23px) !important;
            font-weight: 700 !important;
            line-height: 1.2 !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
            opacity: 1 !important;
        }
        .stButton > button:hover, button[kind="secondary"]:hover, button[kind="primary"]:hover {
            background-color: #173a7a !important;
            border-color: #60a5fa !important;
            color: #ffffff !important;
        }
        .stTextInput input, .stNumberInput input {
            background-color: #07193d !important;
            color: #f8fafc !important;
            border: 1.5px solid #2563eb !important;
            font-size: 21px !important;
            min-height: 48px !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"],
        [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        [data-testid="stSelectbox"] [data-baseweb="select"] > div > div,
        [data-testid="stSelectbox"] [data-baseweb="select"] input {
            background-color: #07193d !important;
            background: #07193d !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-size: 21px !important;
            font-weight: 700 !important;
            opacity: 1 !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {
            min-height: 48px !important;
            border: 1.5px solid #60a5fa !important;
            border-radius: 8px !important;
            padding: 2px 10px !important;
        }
        .top-bar {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            background: #061430;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            padding: 10px 14px;
            margin-bottom: 10px;
            width: 100%;
            box-sizing: border-box;
        }
        .brand-title {
            font-size: clamp(26px, 2.6vw, 34px);
            font-weight: 800;
            color: #60a5fa;
            letter-spacing: 0.5px;
            white-space: nowrap;
        }
        .live-badge {
            font-size: clamp(17px, 1.45vw, 20px);
            color: #93c5fd;
            white-space: nowrap;
        }
        .alert-popup-bar {
            background: #2b0b12;
            border: 1.5px solid #ef4444;
            border-radius: 8px;
            padding: 12px 16px;
            margin-bottom: 10px;
            width: 100%;
            box-sizing: border-box;
        }
        .alert-popup-title {
            font-size: clamp(23px, 2.0vw, 29px) !important;
            font-weight: 800 !important;
            color: #fca5a5 !important;
            margin-bottom: 6px !important;
        }
        .alert-popup-body {
            font-size: clamp(19px, 1.7vw, 23px) !important;
            color: #fef2f2 !important;
            line-height: 1.45 !important;
        }
        .alert-calm-bar {
            background: #07193d;
            border: 1px solid #2563eb;
            border-radius: 8px;
            padding: 10px 16px;
            margin-bottom: 10px;
            font-size: clamp(18px, 1.6vw, 22px) !important;
            color: #93c5fd !important;
            line-height: 1.4 !important;
            width: 100%;
            box-sizing: border-box;
        }
        .mw-table-wrap {
            width: 100%;
            max-width: 100%;
            overflow-x: auto;
            background: #061430;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            margin-bottom: 10px;
            box-sizing: border-box;
        }
        table.mw-grid {
            width: 100%;
            max-width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
        }
        table.mw-grid th {
            background: #091d42;
            color: #93c5fd;
            font-size: 15px;
            font-weight: 700;
            padding: 7px 3px;
            text-align: right;
            border-bottom: 1.5px solid #1e3a8a;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        table.mw-grid th:nth-child(1),
        table.mw-grid th:nth-child(2),
        table.mw-grid th:nth-child(12) {
            text-align: left;
        }
        table.mw-grid td {
            background: #07193d;
            color: #ffffff;
            font-size: 16px;
            font-weight: 700;
            padding: 7px 3px;
            text-align: right;
            border-bottom: 1px solid #132c5e;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        table.mw-grid td:nth-child(1),
        table.mw-grid td:nth-child(2),
        table.mw-grid td:nth-child(12) {
            text-align: left;
        }
        table.mw-grid td.mw-sym-price {
            font-size: 20.8px !important;
        }
        table.mw-grid tr:hover td {
            background: #0d275c;
        }
        table.ladder-grid {
            width: 100%;
            border-collapse: collapse;
            background: #07193d;
            color: #f8fafc;
            border: 1px solid #2563eb;
            border-radius: 8px;
            overflow: hidden;
        }
        table.ladder-grid th {
            background: #0b2454;
            color: #93c5fd;
            font-size: 17px;
            font-weight: 700;
            padding: 6px 6px;
            text-align: left;
            border-bottom: 1px solid #1e3a8a;
        }
        table.ladder-grid td {
            background: #07193d;
            color: #f8fafc;
            font-size: 17px;
            font-weight: 700;
            padding: 5px 6px;
            text-align: left;
            border-bottom: 1px solid #132c5e;
        }
        table.ladder-grid tr.ladder-base td {
            background: #173a7a;
            color: #facc15;
        }
        table.ladder-grid tr.ladder-stop td {
            background: #2a0d14;
            color: #fca5a5;
        }
        .module-container {
            background: #061430;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            padding: 10px 12px;
            margin-bottom: 10px;
            width: 100%;
            max-width: 100%;
            box-sizing: border-box;
        }
        .factor-card {
            background: #061430;
            border: 1.5px solid #1e3a8a;
            border-radius: 8px;
            padding: 12px 14px;
            margin-bottom: 12px;
            width: 100%;
            max-width: 100%;
            box-sizing: border-box;
        }
        .factor-stock-banner {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            background: #091d42;
            border-left: 4px solid #38bdf8;
            border-radius: 6px;
            padding: 10px 14px;
            margin-bottom: 10px;
        }
        .factor-action-bar {
            background: #07193d;
            border-top: 1px solid #1e3a8a;
            border-radius: 6px;
            padding: 9px 12px;
            margin-top: 8px;
            font-size: 19px;
            color: #cbd5e1;
            line-height: 1.4;
        }
        .card-header {
            font-size: clamp(23px, 2.0vw, 29px);
            font-weight: 800;
            color: #f8fafc;
            margin-bottom: 6px;
        }
        .metric-box {
            background: #07193d;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            padding: 8px 6px;
            text-align: center;
            box-sizing: border-box;
        }
        .metric-label {
            font-size: 16px;
            color: #93c5fd;
            margin-bottom: 3px;
            font-weight: 700;
        }
        .metric-val {
            font-size: clamp(20px, 1.8vw, 26px);
            font-weight: 800;
            color: #f8fafc;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==================== 顶部导航栏与预警横幅 ====================

def render_top_nav_and_alerts():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    st.markdown(
        f"<div class='top-bar'>"
        f"<div class='brand-title'>CAPITAL QUANT v2</div>"
        f"<div class='live-badge'>实盘行情自动刷新（每 {REFRESH_INTERVAL_SEC // 60} 分钟） · {now_str}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    tickers = st.session_state.get("tickers") or list(DEFAULT_TICKERS)
    drop_thr = float(st.session_state.get("alert_drop_pct", -3.5))
    rsi_thr = float(st.session_state.get("alert_rsi_overbought", 70.0))
    triggered_alerts: list[str] = []
    for sym_a in tickers:
        ma = fetch_stock_metrics(sym_a, live=st.session_state.use_live_api, refresh_nonce=nonce)
        px_a = float(ma.get("price", 0.0) or 0.0)
        pv_a = float(ma.get("prev", px_a) or px_a)
        rs_a = float(ma.get("rsi", 50.0) or 50.0)
        chg_a = ((px_a - pv_a) / pv_a * 100.0) if pv_a > 0 else 0.0
        if chg_a <= drop_thr:
            triggered_alerts.append(f"<b>{sym_a}</b> 日内跌幅 <b>{chg_a:.2f}%</b>（≤ {drop_thr:.1f}%）")
        if rs_a >= rsi_thr:
            triggered_alerts.append(f"<b>{sym_a}</b> RSI(14) <b>{rs_a:.1f}</b>（≥ {rsi_thr:.0f} 超买）")

    if triggered_alerts:
        st.markdown(
            f"<div class='alert-popup-bar'>"
            f"<div class='alert-popup-title'>🚨 盘中实时预警弹窗（共 {len(triggered_alerts)} 项）</div>"
            f"<div class='alert-popup-body'>{' ｜ '.join(triggered_alerts)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<div class='alert-calm-bar'>✅ 预警监控正常：当前自选池无触发跌幅（≤ {drop_thr:.1f}%）或 RSI 超买（≥ {rsi_thr:.0f}）标的。</div>",
            unsafe_allow_html=True,
        )

    pages = ["Market Watch", "Stock Analysis", "14因子图表"]
    cur_page = st.session_state.get("page", "Market Watch")
    c_p1, c_p2, c_p3, c_ref = st.columns([1.5, 1.5, 1.5, 1.2])
    for idx_p, p_name in enumerate(pages):
        btn_col = [c_p1, c_p2, c_p3][idx_p]
        lbl = f"▶ {p_name}" if cur_page == p_name else p_name
        if btn_col.button(lbl, key=f"nav_page_{p_name}", use_container_width=True):
            st.session_state.page = p_name
            st.rerun()
    if c_ref.button("🔄 立即刷新", key="nav_force_refresh", use_container_width=True):
        st.cache_data.clear()
        bump_calc_nonce()
        st.rerun()


# ==================== 页面 1：Market Watch ====================

@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_market_watch():
    tickers = st.session_state.get("tickers") or list(DEFAULT_TICKERS)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))

    ctrl_c1, ctrl_c2, ctrl_c3, ctrl_c4 = st.columns([2.2, 1.0, 1.2, 1.4])
    new_sym_in = ctrl_c1.text_input("添加股票代码", placeholder="输入代码如 NVDA / TSLA / MSFT", key="mw_add_sym_input", label_visibility="collapsed")
    if ctrl_c2.button("➕ 添加", key="mw_add_btn", use_container_width=True):
        added = add_persisted_ticker(new_sym_in)
        if added:
            select_ticker_with_natal_first(added)
            st.rerun()

    drop_in = ctrl_c3.number_input("跌幅预警(%)", min_value=-25.0, max_value=-0.5, value=float(st.session_state.get("alert_drop_pct", -3.5)), step=0.5, format="%.1f", key="mw_alert_drop_in")
    st.session_state["alert_drop_pct"] = float(drop_in)

    rsi_in = ctrl_c4.number_input("RSI超买阈值", min_value=55.0, max_value=90.0, value=float(st.session_state.get("alert_rsi_overbought", 70.0)), step=1.0, format="%.0f", key="mw_alert_rsi_in")
    st.session_state["alert_rsi_overbought"] = float(rsi_in)

    col_widths_css = (
        "<colgroup>"
        "<col style='width:8.5%;'>"
        "<col style='width:9.5%;'>"
        "<col style='width:9.5%;'>"
        "<col style='width:8.5%;'>"
        "<col style='width:9.0%;'>"
        "<col style='width:9.0%;'>"
        "<col style='width:9.0%;'>"
        "<col style='width:7.0%;'>"
        "<col style='width:7.0%;'>"
        "<col style='width:8.0%;'>"
        "<col style='width:7.0%;'>"
        "<col style='width:8.0%;'>"
        "</colgroup>"
    )
    ths_html = (
        "<thead><tr>"
        "<th>代码</th><th>现价</th><th>昨收</th><th>涨跌%</th>"
        "<th>MA20</th><th>MA50</th><th>MA200</th><th>RSI</th>"
        "<th>PE</th><th>市值</th><th>五行</th><th>操盘</th>"
        "</tr></thead>"
    )

    tbody_rows_html = ""
    for sym in tickers:
        m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
        natal = step1_resolve_individual_stock_fundamentals(sym)
        px = float(m.get("price", 0.0) or 0.0)
        pv = float(m.get("prev", px) or px)
        chg_pct = ((px - pv) / pv * 100.0) if pv > 0 else 0.0
        chg_col = "#4ade80" if chg_pct >= 0 else "#f87171"
        ma20_v = float(m.get("ma20", px) or px)
        ma50_v = float(m.get("ma50", px) or px)
        ma200_v = float(m.get("ma200", px) or px)
        rsi_v = float(m.get("rsi", 50.0) or 50.0)
        pe_num = _parse_float_clean(m.get("pe"))
        pe_s = f"{pe_num:.1f}" if pe_num is not None else "—"
        mcap_s = str(m.get("mcap", "—"))
        el_s = natal.get("element", "火")

        if px >= ma20_v >= ma50_v and rsi_v < 72:
            act_s = "偏多顺势"
            act_col = "#4ade80"
        elif px < ma20_v or rsi_v >= 72:
            act_s = "回调挂单"
            act_col = "#fb923c"
        else:
            act_s = "区间观望"
            act_col = "#93c5fd"

        tbody_rows_html += (
            "<tr>"
            f"<td class='mw-sym-price' style='color:#60a5fa;'>{sym}</td>"
            f"<td class='mw-sym-price' style='color:#ffffff;'>${px:.2f}</td>"
            f"<td class='mw-sym-price' style='color:#cbd5e1;'>${pv:.2f}</td>"
            f"<td style='color:{chg_col};'>{chg_pct:+.2f}%</td>"
            f"<td>${ma20_v:.1f}</td>"
            f"<td>${ma50_v:.1f}</td>"
            f"<td>${ma200_v:.1f}</td>"
            f"<td>{rsi_v:.1f}</td>"
            f"<td>{pe_s}</td>"
            f"<td>{mcap_s}</td>"
            f"<td>{el_s}</td>"
            f"<td style='color:{act_col};'>{act_s}</td>"
            "</tr>"
        )

    st.markdown(
        f"<div class='mw-table-wrap'><table class='mw-grid'>{col_widths_css}{ths_html}<tbody>{tbody_rows_html}</tbody></table></div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div style='font-size:18px; color:#93c5fd; font-weight:700; margin-bottom:6px;'>点击下方代码进入个股分析（× 可移除标的）：</div>", unsafe_allow_html=True)
    row_sz = 5
    for r_start in range(0, len(tickers), row_sz):
        chunk = tickers[r_start:r_start + row_sz]
        b_cols = st.columns(row_sz)
        for idx_c in range(row_sz):
            if idx_c < len(chunk):
                s_item = chunk[idx_c]
                c_btn, c_del = b_cols[idx_c].columns([4.2, 0.8])
                if c_btn.button(s_item, key=f"mw_open_{s_item}", use_container_width=True):
                    select_ticker_with_natal_first(s_item, target_page="Stock Analysis")
                    st.rerun()
                if c_del.button("×", key=f"mw_del_{s_item}", use_container_width=True):
                    rem_next = remove_persisted_ticker(s_item)
                    if st.session_state.get("selected_ticker") == s_item:
                        st.session_state.selected_ticker = rem_next
                    st.rerun()


# ==================== 主入口 ====================

def main():
    render_top_nav_and_alerts()
    cur_page = st.session_state.get("page", "Market Watch")
    if cur_page == "Market Watch":
        render_market_watch()
    elif cur_page == "14因子图表":
        render_14_factor_radar_page()
    else:
        render_stock_analysis()


if __name__ == "__main__":
    main()
