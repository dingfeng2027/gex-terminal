import calendar
import datetime as dt_mod
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import os
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
from matplotlib import font_manager
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    import yfinance as yf
    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False


# ==================== 全局配置、密码门禁与样式 ====================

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
                max-width: 540px;
                margin: 72px auto 18px auto;
                background: #061430;
                border: 2px solid #2563eb;
                border-radius: 12px;
                padding: 28px 26px;
                box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
            }
            .auth-title {
                font-size: 34px;
                font-weight: 800;
                color: #60a5fa;
                margin-bottom: 6px;
                text-align: center;
            }
            .auth-sub {
                font-size: 19px;
                color: #cbd5e1;
                margin-bottom: 20px;
                text-align: center;
                line-height: 1.4;
            }
            .stTextInput input {
                background-color: #07193d !important;
                color: #f8fafc !important;
                border: 1.5px solid #3b82f6 !important;
                font-size: 24px !important;
                min-height: 56px !important;
            }
            .stButton > button, button[kind="secondary"], button[kind="primary"] {
                background-color: #1d4ed8 !important;
                color: #ffffff !important;
                border: 1px solid #60a5fa !important;
                border-radius: 8px !important;
                font-weight: 700 !important;
                font-size: 24px !important;
                min-height: 56px !important;
                width: 100% !important;
            }
            .stButton > button *, button[kind="secondary"] *, button[kind="primary"] * {
                color: #ffffff !important;
                font-size: 24px !important;
                font-weight: 700 !important;
            }
        </style>
        <div class="auth-shell">
            <div class="auth-title">CAPITAL QUANT v2</div>
            <div class="auth-sub">终端已启用访问密码保护<br>请输入访问密码后进入系统</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, mid_col, _ = st.columns([1, 2.2, 1])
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


DARK_THEME = {
    "grid": "#cbd5e1",
    "border": "#94a3b8",
    "divider": "#334155",
    "spot_black": "#0f172a",
    "call_green": "#15803d",
    "put_red": "#b91c1c",
    "mp_blue": "#1d4ed8",
    "call_hi_bg": "#dcfce7",
    "put_hi_bg": "#fee2e2",
    "focus_col_bg": "#fef08a",
}

st.markdown(
    """
    <style>
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
            background-color: #040d21 !important;
            color: #f8fafc !important;
            max-width: 100% !important;
            font-size: 20px !important;
        }
        [data-testid="stHeader"] {
            background: transparent !important;
            height: 0px !important;
        }
        .block-container, [data-testid="stMainBlockContainer"] {
            max-width: 100% !important;
            width: 100% !important;
            padding-top: 0.45rem !important;
            padding-bottom: 1.2rem !important;
            padding-left: 0.65rem !important;
            padding-right: 0.65rem !important;
        }
        /* 按钮外框及内部文字：允许完整显示代码，避免挤扁截断 */
        .stButton > button, button[kind="secondary"], button[kind="primary"] {
            background-color: #0b2454 !important;
            color: #f8fafc !important;
            border: 1px solid #3b82f6 !important;
            border-radius: 6px !important;
            font-weight: 700 !important;
            font-size: 21px !important;
            line-height: 1.2 !important;
            min-height: 54px !important;
            padding: 6px 8px !important;
            white-space: nowrap !important;
            opacity: 1 !important;
        }
        .stButton > button *,
        .stButton > button p,
        .stButton > button span,
        .stButton > button div,
        button[kind="secondary"] *,
        button[kind="primary"] * {
            color: #f8fafc !important;
            font-size: 21px !important;
            font-weight: 700 !important;
            line-height: 1.2 !important;
            white-space: nowrap !important;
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
            border: 1px solid #2563eb !important;
            font-size: 22px !important;
            min-height: 48px !important;
        }

        /* Selectbox 完整放大与高对比（兼容 Streamlit 新版 DOM） */
        [data-testid="stSelectbox"],
        [data-testid="stSelectbox"] > div,
        [data-testid="stSelectbox"] [data-baseweb="select"],
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {
            min-height: 62px !important;
            height: auto !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {
            background-color: #07193d !important;
            border: 2px solid #60a5fa !important;
            border-radius: 8px !important;
            padding: 4px 10px !important;
            display: flex !important;
            align-items: center !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] div,
        [data-testid="stSelectbox"] [data-baseweb="select"] span,
        [data-testid="stSelectbox"] [data-baseweb="select"] input {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-size: 28px !important;
            font-weight: 800 !important;
            line-height: 1.25 !important;
            overflow: visible !important;
            text-overflow: clip !important;
            opacity: 1 !important;
        }
        [data-testid="stSelectbox"] svg {
            width: 24px !important;
            height: 24px !important;
            color: #ffffff !important;
            fill: #ffffff !important;
            flex-shrink: 0 !important;
        }

        /* 弹出下拉菜单放大 */
        div[data-baseweb="popover"] ul,
        div[data-baseweb="popover"] li,
        div[data-baseweb="popover"] li *,
        div[role="listbox"] li,
        div[role="listbox"] li * {
            font-size: 24px !important;
            font-weight: 700 !important;
            line-height: 1.35 !important;
        }

        /* 顶栏时间与标题独立布局 */
        .top-bar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 16px;
            background: #061430;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            padding: 10px 16px;
            margin-bottom: 8px;
            width: 100%;
            box-sizing: border-box;
        }
        .brand-title {
            font-size: 32px;
            font-weight: 800;
            color: #60a5fa;
            letter-spacing: 1px;
            white-space: nowrap;
            flex-shrink: 0;
        }
        .live-badge {
            font-size: 19px;
            color: #93c5fd;
            white-space: nowrap;
            flex-shrink: 0;
            margin-left: auto;
        }

        /* Market Watch 表格 */
        .mw-table-wrap {
            width: 100%;
            overflow-x: auto;
            background: #061430;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            margin-bottom: 10px;
        }
        table.mw-grid {
            width: 100%;
            border-collapse: collapse;
            table-layout: auto;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        table.mw-grid th {
            background: #091d42;
            color: #93c5fd;
            font-size: 16px;
            font-weight: 700;
            padding: 10px 8px;
            text-align: right;
            border-bottom: 2px solid #1e3a8a;
            white-space: nowrap;
        }
        table.mw-grid th:nth-child(1),
        table.mw-grid th:nth-child(2),
        table.mw-grid th:nth-child(3) {
            text-align: left;
        }
        table.mw-grid td {
            background: #07193d;
            color: #ffffff;
            font-size: 19px;
            font-weight: 700;
            padding: 10px 8px;
            text-align: right;
            border-bottom: 1px solid #132c5e;
            white-space: nowrap;
            line-height: 1.2;
        }
        table.mw-grid td:nth-child(1),
        table.mw-grid td:nth-child(2),
        table.mw-grid td:nth-child(3) {
            text-align: left;
        }
        table.mw-grid tr:hover td {
            background: #0d275c;
        }

        /* Stock Analysis 左白右蓝分栏容器 */
        .split-left-white {
            background: #f8fafc;
            color: #0f172a;
            border: 1px solid #cbd5e1;
            border-radius: 8px;
            padding: 8px;
            box-sizing: border-box;
        }
        .split-right-blue {
            background: #07193d;
            color: #f8fafc;
            border: 1px solid #1d4ed8;
            border-radius: 8px;
            padding: 10px;
            box-sizing: border-box;
        }

        /* 右侧百分比阶梯深蓝格子表 */
        table.ladder-grid {
            width: 100%;
            border-collapse: collapse;
            background: #07193d;
            color: #f8fafc;
            border: 1px solid #2563eb;
            border-radius: 6px;
            overflow: hidden;
        }
        table.ladder-grid th {
            background: #0b2454;
            color: #93c5fd;
            font-size: 19px;
            font-weight: 700;
            padding: 8px 10px;
            text-align: left;
            border-bottom: 1px solid #1e3a8a;
        }
        table.ladder-grid td {
            background: #07193d;
            color: #f8fafc;
            font-size: 21px;
            font-weight: 700;
            padding: 7px 10px;
            text-align: left;
            border-bottom: 1px solid #132c5e;
            line-height: 1.25;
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
            padding: 10px;
            margin-bottom: 10px;
            width: 100%;
            box-sizing: border-box;
        }
        .card-header {
            font-size: 26px;
            font-weight: 700;
            color: #f8fafc;
            margin-bottom: 6px;
        }
        .metric-box {
            background: #07193d;
            border: 1px solid #1e3a8a;
            border-radius: 8px;
            padding: 10px 12px;
            text-align: center;
        }
        .metric-label {
            font-size: 18px;
            color: #93c5fd;
            margin-bottom: 3px;
        }
        .metric-val {
            font-size: 30px;
            font-weight: 700;
            color: #f8fafc;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

DEFAULT_TICKERS = [
    "VUAG.L", "EQQQ.L", "NG.L", "NVDA", "MSFT", "GOOGL",
    "AMZN", "META", "TSLA", "TSM", "AMD", "AAPL", "BRK-B", "CEG", "LLY",
]

FALLBACK_DATA: dict[str, dict[str, Any]] = {
    "NVDA": {"name": "NVIDIA Corp", "price": 138.50, "prev": 136.20, "ma20": 135.0, "ma50": 130.0, "ma200": 115.0, "pe": 45.2, "high52": 152.8, "low52": 75.6, "rsi": 56.4, "mcap": "3.40T", "annual_vol": 0.45},
    "MSFT": {"name": "Microsoft Corp", "price": 428.00, "prev": 425.50, "ma20": 422.0, "ma50": 418.0, "ma200": 410.0, "pe": 34.8, "high52": 468.3, "low52": 385.5, "rsi": 53.1, "mcap": "3.18T", "annual_vol": 0.24},
    "AAPL": {"name": "Apple Inc", "price": 234.50, "prev": 233.10, "ma20": 230.0, "ma50": 226.5, "ma200": 212.0, "pe": 35.6, "high52": 237.5, "low52": 164.1, "rsi": 58.0, "mcap": "3.56T", "annual_vol": 0.23},
    "TSLA": {"name": "Tesla Inc", "price": 342.00, "prev": 336.80, "ma20": 325.0, "ma50": 280.0, "ma200": 235.0, "pe": 82.0, "high52": 361.9, "low52": 138.8, "rsi": 64.2, "mcap": "1.09T", "annual_vol": 0.58},
    "AMD": {"name": "Advanced Micro Devices", "price": 139.20, "prev": 141.00, "ma20": 142.5, "ma50": 148.0, "ma200": 152.0, "pe": 48.0, "high52": 227.3, "low52": 121.8, "rsi": 44.5, "mcap": "225B", "annual_vol": 0.48},
    "GOOGL": {"name": "Alphabet Inc", "price": 175.40, "prev": 174.10, "ma20": 172.0, "ma50": 168.0, "ma200": 163.0, "pe": 22.4, "high52": 191.7, "low52": 130.7, "rsi": 54.0, "mcap": "2.15T", "annual_vol": 0.28},
    "AMZN": {"name": "Amazon.com Inc", "price": 206.80, "prev": 204.50, "ma20": 201.0, "ma50": 194.0, "ma200": 185.0, "pe": 41.2, "high52": 212.9, "low52": 151.6, "rsi": 59.3, "mcap": "2.18T", "annual_vol": 0.30},
    "META": {"name": "Meta Platforms", "price": 584.00, "prev": 579.20, "ma20": 575.0, "ma50": 565.0, "ma200": 515.0, "pe": 26.8, "high52": 602.9, "low52": 390.4, "rsi": 55.8, "mcap": "1.47T", "annual_vol": 0.34},
    "TSM": {"name": "Taiwan Semiconductor", "price": 192.30, "prev": 189.70, "ma20": 188.0, "ma50": 182.0, "ma200": 165.0, "pe": 29.5, "high52": 205.8, "low52": 113.8, "rsi": 57.1, "mcap": "997B", "annual_vol": 0.36},
    "BRK-B": {"name": "Berkshire Hathaway B", "price": 468.50, "prev": 466.00, "ma20": 462.0, "ma50": 455.0, "ma200": 430.0, "pe": 21.0, "high52": 478.0, "low52": 378.0, "rsi": 52.4, "mcap": "1.01T", "annual_vol": 0.17},
    "CEG": {"name": "Constellation Energy", "price": 245.60, "prev": 241.20, "ma20": 238.0, "ma50": 230.0, "ma200": 198.0, "pe": 31.4, "high52": 335.0, "low52": 118.0, "rsi": 54.6, "mcap": "76.8B", "annual_vol": 0.46},
    "LLY": {"name": "Eli Lilly & Co", "price": 798.00, "prev": 792.50, "ma20": 805.0, "ma50": 835.0, "ma200": 820.0, "pe": 62.5, "high52": 972.5, "low52": 620.0, "rsi": 43.2, "mcap": "758B", "annual_vol": 0.31},
    "VUAG.L": {"name": "Vanguard S&P 500 UCITS", "price": 86.40, "prev": 85.90, "ma20": 85.0, "ma50": 83.2, "ma200": 78.5, "pe": 24.0, "high52": 88.2, "low52": 68.0, "rsi": 56.0, "mcap": "ETF", "annual_vol": 0.16},
    "EQQQ.L": {"name": "Invesco EQQQ NASDAQ-100", "price": 412.50, "prev": 409.80, "ma20": 405.0, "ma50": 396.0, "ma200": 372.0, "pe": 31.0, "high52": 422.0, "low52": 325.0, "rsi": 57.5, "mcap": "ETF", "annual_vol": 0.22},
    "NG.L": {"name": "National Grid plc", "price": 962.00, "prev": 958.50, "ma20": 955.0, "ma50": 970.0, "ma200": 935.0, "pe": 14.2, "high52": 1054.0, "low52": 820.0, "rsi": 49.0, "mcap": "47.0B", "annual_vol": 0.18},
}

PRESET_STOCK_BIRTHDAYS: dict[str, tuple[str, str]] = {
    "NVDA": ("1993-04-05", "公司成立日"),
    "MSFT": ("1975-04-04", "公司成立日"),
    "AAPL": ("1976-04-01", "公司成立日"),
    "TSLA": ("2003-07-01", "公司成立日"),
    "AMD": ("1969-05-01", "公司成立日"),
    "GOOGL": ("1998-09-04", "公司成立日"),
    "AMZN": ("1994-07-05", "公司成立日"),
    "META": ("2004-02-04", "公司成立日"),
    "TSM": ("1987-02-21", "公司成立日"),
    "BRK-B": ("1955-01-01", "合并基准日"),
    "CEG": ("1999-01-01", "公司成立日"),
    "LLY": ("1876-05-10", "公司成立日"),
    "VUAG.L": ("2019-05-14", "基金成立日"),
    "EQQQ.L": ("2002-12-03", "基金成立日"),
    "NG.L": ("1990-01-01", "公司成立日"),
}

STOCK_ELEMENT_DB: dict[str, str] = {
    "NVDA": "火", "AMD": "火", "TSM": "火", "TSLA": "火", "CEG": "火",
    "MSFT": "金", "AAPL": "金", "EQQQ.L": "金",
    "GOOGL": "木", "META": "木", "AMZN": "木", "LLY": "木",
    "BRK-B": "土", "VUAG.L": "土", "NG.L": "水",
}

MONTH_CFG: dict[int, tuple[str, str, float, float]] = {
    1: ("新年布局", "资金回流", 64.0, 62.0),
    2: ("财报窗口", "波段震荡", 62.0, 60.0),
    3: ("季末调仓", "税务抛压", 56.0, 55.0),
    4: ("财报旺季", "业绩催化", 66.0, 64.0),
    5: ("节前整固", "获利回吐", 60.0, 58.0),
    6: ("年中结算", "机构调仓", 58.0, 57.0),
    7: ("暑期财报", "预期博弈", 63.0, 61.0),
    8: ("淡季防守", "波动收敛", 54.0, 53.0),
    9: ("秋初吸纳", "回撤低吸", 48.0, 50.0),
    10: ("三季财报", "趋势强化", 70.0, 68.0),
    11: ("岁末冲刺", "资金回暖", 68.0, 66.0),
    12: ("圣诞结算", "税务调整", 54.0, 55.0),
}

MONTH_6ROW_SPEC: dict[int, tuple[str, str, str, bool, int, int]] = {
    1: ("土-火/土=顺势月", "新年资金回流-稳步上行", "逢回调分批挂单低吸", False, 55, 72),
    2: ("火-火/土=旺势月", "财报窗口-顺势波段", "顺势持仓·不盲目追高", False, 58, 75),
    3: ("木-木/火=生助月", "季末调仓-注意波动", "控制仓位·逢低接单", False, 50, 68),
    4: ("火-火/木=泄秀月", "财报旺季-分化加剧", "分批止盈·留底仓观察", False, 60, 76),
    5: ("土-火/土=顺势月", "节前整固-区间震荡", "高抛低吸·严控回撤", False, 52, 68),
    6: ("金-火/金=受压月", "年中结算-金克木/火压制", "防冲高回落·设好止损", True, 42, 62),
    7: ("水-火/水=克制月", "暑期财报-水火相激", "轻仓试探·等确认支撑", True, 44, 64),
    8: ("木-火/木=助势月", "淡季防守-低波整理", "耐心等待低吸区间", False, 50, 66),
    9: ("金-火/金=压制月", "秋初吸纳-回撤寻底", "分批挂单接针·保护本金", True, 40, 60),
    10: ("土-火/土=顺势月", "三季财报-顺势推升", "按计划分批兑现利润", False, 62, 78),
    11: ("水-火/水=震荡月", "岁末冲刺-资金博弈", "顺势而为·避免情绪追涨", False, 58, 74),
    12: ("水-火/水=偏弱月", "圣诞结算-年底防守", "落袋为安·保留现金机动", True, 43, 62),
}

NVDA_MONTH_R6_SPEC: dict[int, str] = {
    1: "AI资本开支回暖·逢回撤分批低吸",
    2: "财报预期催化·顺势分批止盈",
    3: "季末调仓波动·等回调挂单接针",
    4: "业绩窗口期·分批兑现部分浮盈",
    5: "算力供应链整固·控制仓位波段",
    6: "年中结算防震荡·严格执行-10%止损",
    7: "暑期波动放大·轻仓观望等确认",
    8: "淡季缩量整理·耐心守关键支撑",
    9: "九月惯性回撤·分批挂单低吸建仓",
    10: "三季财报启动·顺势持有波段推升",
    11: "岁末资金回流·按档位分批锁利",
    12: "年底结算防抛压·降杠杆留机动",
}

ELEMENT_MONTH_R6_SPEC: dict[str, dict[int, str]] = {
    "火": NVDA_MONTH_R6_SPEC,
    "金": {m: "金克木/顺势调整·分批挂单低吸" if m in (6, 9, 12) else "顺势波段·逢高分批止盈" for m in range(1, 13)},
    "土": {m: "稳健吸纳·依托支撑分批建仓" if m in (3, 9, 12) else "顺势持有·分批锁定收益" for m in range(1, 13)},
    "木": {m: "逢低分批布局·严控回撤节奏" if m in (6, 8, 9) else "顺势推升·分批兑现波段" for m in range(1, 13)},
    "水": {m: "防波动回撤·分批挂单等低位" if m in (6, 7, 9) else "顺势跟进·分批止盈留底仓" for m in range(1, 13)},
}

MASTER_CALENDAR: list[tuple[str, str, str, str, float, float]] = [
    ("2026-12", "2026-12-10", "大雪月", "壬水子水", 56.0, 58.0),
    ("2027-01", "2027-01-05", "小寒月", "癸水丑土", 62.0, 64.0),
    ("2027-02", "2027-02-04", "立春月", "甲木寅木", 65.0, 66.0),
    ("2027-03", "2027-03-06", "惊蛰月", "乙木卯木", 58.0, 60.0),
    ("2027-04", "2027-04-05", "清明月", "丙火辰土", 67.0, 68.0),
    ("2027-05", "2027-05-05", "立夏月", "丁火巳火", 66.0, 67.0),
    ("2027-06", "2027-06-06", "芒种月", "戊土午火", 59.0, 60.0),
    ("2027-07", "2027-07-07", "小暑月", "己土未土", 64.0, 65.0),
    ("2027-08", "2027-08-07", "立秋月", "庚金申金", 55.0, 56.0),
    ("2027-09", "2027-09-07", "白露月", "辛金酉金", 49.0, 51.0),
    ("2027-10", "2027-10-08", "寒露月", "壬水戌土", 71.0, 70.0),
    ("2027-11", "2027-11-07", "立冬月", "癸水亥水", 68.0, 67.0),
]


# ==================== DataFrame 去重与安全提取工具 ====================

def _dedupe_columns_safe(df: pd.DataFrame | None) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [
            str(col[0]) if isinstance(col, tuple) and len(col) > 0 else str(col)
            for col in out.columns
        ]
    else:
        out.columns = [str(col) for col in out.columns]
    out = out.loc[:, ~pd.Index(out.columns).duplicated(keep="first")].copy()
    return out


def _extract_date_series_safe(df: pd.DataFrame | None, col_name: str = "Date") -> pd.Series:
    clean_df = _dedupe_columns_safe(df)
    if clean_df.empty:
        return pd.Series(dtype="datetime64[ns]")
    if col_name in clean_df.columns:
        raw_col = clean_df[col_name]
        if isinstance(raw_col, pd.DataFrame):
            raw_col = raw_col.iloc[:, 0]
        return pd.to_datetime(raw_col, errors="coerce")
    if isinstance(clean_df.index, pd.DatetimeIndex):
        return pd.to_datetime(clean_df.index, errors="coerce")
    return pd.Series(pd.NaT, index=clean_df.index)


# ==================== Session State 与本地快照持久化 ====================

def _init_session_state():
    st.session_state.setdefault("page", "Market Watch")
    st.session_state.setdefault("tickers", list(DEFAULT_TICKERS))
    st.session_state.setdefault("selected_ticker", "NVDA")
    st.session_state.setdefault("use_live_api", True)
    st.session_state.setdefault("chart_period", "3个月")
    st.session_state.setdefault("show_walls", True)
    st.session_state.setdefault("calc_refresh_nonce", 0)
    st.session_state.setdefault("energy_num_months", 12)
    st.session_state.setdefault("stock_birthdays", {})
    st.session_state.setdefault("stock_birthday_sources", {})
    st.session_state.setdefault("stock_custom_elements", {})
    st.session_state.setdefault("per_ticker_core_store", {})
    st.session_state.setdefault("opt_persistent_cache", {})
    st.session_state.setdefault("opt_prev_day_snapshot", {})


_init_session_state()

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_BDAY_CACHE_FILE = os.path.join(_BASE_DIR, ".bday_cache.json")
_SNAP_CACHE_FILE = os.path.join(_BASE_DIR, ".opt_snapshot_cache.json")


def _load_json_file(path: str) -> dict[str, Any]:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _save_json_file(path: str, data: dict[str, Any]) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _load_birthday_cache() -> dict[str, Any]:
    return _load_json_file(_BDAY_CACHE_FILE)


def _save_birthday_cache(data: dict[str, Any]) -> None:
    _save_json_file(_BDAY_CACHE_FILE, data)


def _ensure_matplotlib_cjk_font():
    candidates = [
        "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "SimHei",
        "WenQuanYi Micro Hei", "Noto Sans CJK SC", "Arial Unicode MS", "DejaVu Sans",
    ]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            break
    plt.rcParams["axes.unicode_minus"] = False


def _parse_float_clean(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (list, tuple, set, dict, pd.Series, pd.DataFrame, np.ndarray)):
        try:
            if isinstance(val, (pd.Series, np.ndarray)):
                if len(val) == 0:
                    return None
                val = val.iloc[0] if isinstance(val, pd.Series) else val.flat[0]
            elif isinstance(val, (list, tuple)):
                if len(val) == 0:
                    return None
                val = val[0]
            else:
                return None
        except Exception:
            return None
    try:
        if isinstance(val, (int, float, np.number)):
            fv = float(val)
            return fv if np.isfinite(fv) else None
        s = str(val).strip().replace(",", "").replace("$", "").replace("%", "")
        if not s or s.lower() in ("nan", "none", "null", "-", "—"):
            return None
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _parse_birthday_str(b_str: str, sym: str = "") -> tuple[datetime, str]:
    _ = sym
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            dt = datetime.strptime(b_str.strip(), fmt)
            return dt, "精准出生日"
        except Exception:
            continue
    return datetime(2000, 1, 1), "默认基准日"


def auto_find_company_birthday(symbol: str, force_lookup: bool = False) -> tuple[str, str]:
    sym = str(symbol or "").upper().strip()
    if not force_lookup:
        if sym in st.session_state.get("stock_birthdays", {}):
            return (
                st.session_state["stock_birthdays"][sym],
                st.session_state.get("stock_birthday_sources", {}).get(sym, "会话缓存"),
            )
        disk_c = _load_birthday_cache()
        if sym in disk_c and isinstance(disk_c[sym], dict) and disk_c[sym].get("date"):
            b_d = str(disk_c[sym]["date"])
            b_s = str(disk_c[sym].get("source", "本地缓存"))
            st.session_state["stock_birthdays"][sym] = b_d
            st.session_state["stock_birthday_sources"][sym] = b_s
            return b_d, b_s

    if sym in PRESET_STOCK_BIRTHDAYS:
        b_d, b_s = PRESET_STOCK_BIRTHDAYS[sym]
    else:
        b_d, b_s = ("2000-01-01", "默认基准日")

    st.session_state["stock_birthdays"][sym] = b_d
    st.session_state["stock_birthday_sources"][sym] = b_s
    disk_c = _load_birthday_cache()
    disk_c[sym] = {"date": b_d, "source": b_s}
    _save_birthday_cache(disk_c)
    return b_d, b_s


def reset_ticker_isolated_store(symbol: str | None = None) -> None:
    store = st.session_state.setdefault("per_ticker_core_store", {})
    if symbol:
        store.pop(str(symbol).upper().strip(), None)
    else:
        store.clear()


def bump_calc_nonce() -> int:
    st.session_state["calc_refresh_nonce"] = int(st.session_state.get("calc_refresh_nonce", 0)) + 1
    return st.session_state["calc_refresh_nonce"]


def select_ticker_with_natal_first(
    symbol: str,
    target_page: str | None = None,
    manual_bday: str = "",
) -> dict[str, Any]:
    sym = str(symbol or "NVDA").upper().strip()
    if sym not in st.session_state.tickers:
        st.session_state.tickers.append(sym)
    st.session_state.selected_ticker = sym
    if target_page:
        st.session_state.page = target_page
    return step1_resolve_individual_stock_fundamentals(sym, custom_date=manual_bday)


def _render_ticker_step_controls(sym: str, key_prefix: str = "step_ctl") -> None:
    tickers = st.session_state.get("tickers") or list(DEFAULT_TICKERS)
    cur_idx = tickers.index(sym) if sym in tickers else 0
    c_prev, c_sel, c_next = st.columns([0.75, 2.5, 0.75])
    if c_prev.button("◀", key=f"{key_prefix}_prev_{sym}", use_container_width=True):
        prev_sym = tickers[(cur_idx - 1) % len(tickers)]
        select_ticker_with_natal_first(prev_sym)
        st.rerun()
    picked = c_sel.selectbox(
        "标的切换",
        options=tickers,
        index=cur_idx,
        key=f"{key_prefix}_sel_{sym}",
        label_visibility="collapsed",
    )
    if picked and picked != sym:
        select_ticker_with_natal_first(picked)
        st.rerun()
    if c_next.button("▶", key=f"{key_prefix}_next_{sym}", use_container_width=True):
        next_sym = tickers[(cur_idx + 1) % len(tickers)]
        select_ticker_with_natal_first(next_sym)
        st.rerun()


def _render_quick_ticker_bar(sym: str, key_prefix: str = "qbar") -> None:
    """独立全宽快捷选股栏，每行最多5个，不挤扁、不挡下拉框"""
    tickers = st.session_state.get("tickers") or list(DEFAULT_TICKERS)
    quick_syms = tickers[:10]
    for row_start in range(0, len(quick_syms), 5):
        chunk = quick_syms[row_start:row_start + 5]
        cols = st.columns(len(chunk))
        for i_q, q_sym in enumerate(chunk):
            lbl = f"▶ {q_sym}" if q_sym == sym else q_sym
            if cols[i_q].button(lbl, key=f"{key_prefix}_{sym}_{q_sym}", use_container_width=True):
                if q_sym != sym:
                    select_ticker_with_natal_first(q_sym)
                    st.rerun()


# ==================== 行情、财报与期权链引擎 ====================

def _calc_rsi_wilder(closes: pd.Series, period: int = 14) -> float:
    if closes is None or len(closes) < period + 1:
        return 50.0
    deltas = closes.diff().dropna().to_numpy(dtype=float)
    if len(deltas) < period:
        return 50.0
    gains = np.maximum(deltas, 0.0)
    losses = np.maximum(-deltas, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0.0 and avg_gain == 0.0:
        return 50.0
    if avg_loss == 0.0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(float(np.clip(100.0 - (100.0 / (1.0 + rs)), 0.0, 100.0)), 1)


def _format_mcap(val: Any, fallback_str: str = "—") -> str:
    fv = _parse_float_clean(val)
    if fv is None or fv <= 0:
        return fallback_str
    if fv >= 1e12:
        return f"{fv / 1e12:.2f}T"
    if fv >= 1e9:
        return f"{fv / 1e9:.1f}B"
    if fv >= 1e6:
        return f"{fv / 1e6:.1f}M"
    return f"{fv:.0f}"


@st.cache_data(ttl=180, show_spinner=False)
def fetch_stock_metrics(symbol: str, live: bool = True, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    fb = dict(FALLBACK_DATA.get(sym, {
        "name": sym, "price": 150.0, "prev": 149.0, "ma20": 148.0, "ma50": 145.0,
        "ma200": 140.0, "pe": None, "high52": 180.0, "low52": 110.0, "rsi": 50.0,
        "mcap": "—", "annual_vol": 0.35,
    }))
    fb.setdefault("src", "FB")

    if not live or not HAS_YF:
        return fb

    try:
        tkr = yf.Ticker(sym)
        hist = _dedupe_columns_safe(tkr.history(period="1y"))
        if not hist.empty and "Close" in hist:
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if len(closes) >= 2:
                price = round(float(closes.iloc[-1]), 2)
                prev = round(float(closes.iloc[-2]), 2)
                ma20 = round(float(closes.tail(20).mean()), 2)
                ma50 = round(float(closes.tail(50).mean()), 2)
                ma200 = round(float(closes.tail(200).mean()), 2)
                high52 = round(float(closes.tail(252).max()), 2)
                low52 = round(float(closes.tail(252).min()), 2)
                rsi = _calc_rsi_wilder(closes, 14)

                log_rets = np.log(closes / closes.shift(1)).dropna().tail(252)
                if len(log_rets) >= 20:
                    ann_vol = float(log_rets.std(ddof=1) * np.sqrt(252))
                else:
                    ann_vol = float(fb.get("annual_vol", 0.35))
                if not np.isfinite(ann_vol) or ann_vol <= 0:
                    ann_vol = float(fb.get("annual_vol", 0.35))

                info_dict: dict[str, Any] = {}
                try:
                    info_dict = tkr.info or {}
                except Exception:
                    info_dict = {}

                pe_val = _parse_float_clean(info_dict.get("trailingPE") or info_dict.get("forwardPE"))
                name_val = str(info_dict.get("shortName") or info_dict.get("longName") or fb["name"])
                mcap_val = _format_mcap(info_dict.get("marketCap"), fb.get("mcap", "—"))

                return {
                    "name": name_val,
                    "price": price,
                    "prev": prev,
                    "ma20": ma20,
                    "ma50": ma50,
                    "ma200": ma200,
                    "pe": round(pe_val, 1) if pe_val is not None else fb.get("pe"),
                    "high52": high52,
                    "low52": low52,
                    "rsi": rsi,
                    "mcap": mcap_val,
                    "annual_vol": round(ann_vol, 4),
                    "src": "YH",
                }
    except Exception:
        pass

    return fb


@st.cache_data(ttl=180, show_spinner=False)
def fetch_history_ohlc_df(symbol: str, period: str, spot_fallback: float, refresh_nonce: int = 0) -> pd.DataFrame:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    now_dt = datetime.today()

    yf_period_map = {
        "1日": ("1d", "5m"),
        "1星期": ("5d", "30m"),
        "1个月": ("1mo", "1d"),
        "3个月": ("3mo", "1d"),
        "6个月": ("6mo", "1d"),
        "1年": ("1y", "1d"),
        "全部": ("5y", "1wk"),
    }
    p_str, iv_str = yf_period_map.get(period, ("3mo", "1d"))

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            raw_h = _dedupe_columns_safe(yf.Ticker(sym).history(period=p_str, interval=iv_str))
            if not raw_h.empty and "Close" in raw_h:
                keep_cols = [c for c in ("Open", "High", "Low", "Close") if c in raw_h.columns]
                sub = raw_h[keep_cols].copy()
                sub["Close"] = pd.to_numeric(sub["Close"], errors="coerce")
                sub = sub.dropna(subset=["Close"])
                if "High" not in sub.columns:
                    sub["High"] = sub["Close"]
                if "Low" not in sub.columns:
                    sub["Low"] = sub["Close"]

                idx_dt = pd.to_datetime(sub.index, errors="coerce")
                if getattr(idx_dt, "tz", None) is not None:
                    idx_dt = idx_dt.tz_localize(None)
                sub.index = idx_dt
                sub = sub.reset_index()
                first_col = sub.columns[0]
                if first_col != "Date":
                    sub = sub.rename(columns={first_col: "Date"})
                sub = _dedupe_columns_safe(sub)
                if "Date" not in sub.columns:
                    sub["Date"] = idx_dt
                sub["Date"] = pd.to_datetime(sub["Date"], errors="coerce")
                sub = sub.dropna(subset=["Date", "Close"]).reset_index(drop=True)
                if not sub.empty:
                    return sub
        except Exception:
            pass

    n_pts = 30
    days_span = {"1日": 1, "1星期": 7, "1个月": 30, "3个月": 90, "6个月": 180, "1年": 365, "全部": 1095}.get(period, 90)
    dates = [now_dt - timedelta(days=int(days_span * (1 - i / max(1, n_pts - 1)))) for i in range(n_pts)]
    wave = np.sin(np.linspace(0, 3.14, n_pts)) * (spot_fallback * 0.03)
    closes = [round(float(spot_fallback + w), 2) for w in wave]
    closes[-1] = round(float(spot_fallback), 2)
    highs = [round(c * 1.01, 2) for c in closes]
    lows = [round(c * 0.99, 2) for c in closes]
    return pd.DataFrame({"Date": dates, "High": highs, "Low": lows, "Close": closes})


def fetch_history_df(symbol: str, period: str, spot_fallback: float, refresh_nonce: int = 0) -> pd.DataFrame:
    df_all = _dedupe_columns_safe(fetch_history_ohlc_df(symbol, period, spot_fallback, refresh_nonce=refresh_nonce))
    return df_all[["Date", "Close"]].copy()


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_earnings_dates_info(symbol: str, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    sym = str(symbol or "").upper().strip()
    today_d = datetime.today().date()
    dates_set: set[str] = set()
    next_d: dt_mod.date | None = None

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            ed = yf.Ticker(sym).get_earnings_dates(limit=12)
            if ed is not None and not ed.empty:
                for idx_val in ed.index:
                    ts = pd.Timestamp(idx_val)
                    if ts.tzinfo is not None:
                        ts = ts.tz_convert("UTC").tz_localize(None)
                    d_item = ts.date()
                    dates_set.add(d_item.strftime("%Y-%m-%d"))
                    if d_item >= today_d and (next_d is None or d_item < next_d):
                        next_d = d_item
        except Exception:
            pass

    return {
        "dates": sorted(dates_set),
        "next_date": next_d.strftime("%Y-%m-%d") if next_d else None,
        "days_until": (next_d - today_d).days if next_d else None,
    }


def _is_valid_chain_pair(cdf: pd.DataFrame | None, pdf: pd.DataFrame | None) -> bool:
    return (
        isinstance(cdf, pd.DataFrame) and not cdf.empty and "strike" in cdf.columns and "openInterest" in cdf.columns
        and isinstance(pdf, pd.DataFrame) and not pdf.empty and "strike" in pdf.columns and "openInterest" in pdf.columns
    )


def _normalize_option_df(df: pd.DataFrame | None) -> pd.DataFrame:
    clean = _dedupe_columns_safe(df)
    if clean.empty or "strike" not in clean.columns or "openInterest" not in clean.columns:
        return pd.DataFrame(columns=["strike", "openInterest", "impliedVolatility"])
    out = pd.DataFrame()
    out["strike"] = clean["strike"].apply(_parse_float_clean)
    out["openInterest"] = clean["openInterest"].apply(lambda v: max(0.0, _parse_float_clean(v) or 0.0))
    if "impliedVolatility" in clean.columns:
        out["impliedVolatility"] = clean["impliedVolatility"].apply(lambda v: _parse_float_clean(v) or np.nan)
    else:
        out["impliedVolatility"] = np.nan
    out = out.dropna(subset=["strike"]).copy()
    out["strike"] = out["strike"].astype(float)
    out["openInterest"] = out["openInterest"].astype(float)
    return out


@st.cache_data(ttl=180, show_spinner=False)
def fetch_real_option_chain_for_date(
    symbol: str,
    exp_date_str: str | None,
    spot: float,
    refresh_nonce: int = 0,
) -> tuple[str | None, pd.DataFrame, pd.DataFrame]:
    _ = (spot, refresh_nonce)
    sym = str(symbol or "").upper().strip()
    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            tkr = yf.Ticker(sym)
            exps = list(tkr.options or [])
            if exps:
                target_exp = exp_date_str if (exp_date_str and exp_date_str in exps) else exps[0]
                ch = tkr.option_chain(target_exp)
                cdf = _normalize_option_df(ch.calls)
                pdf = _normalize_option_df(ch.puts)
                if _is_valid_chain_pair(cdf, pdf):
                    return target_exp, cdf, pdf
        except Exception:
            pass
    return exp_date_str, pd.DataFrame(columns=["strike", "openInterest"]), pd.DataFrame(columns=["strike", "openInterest"])


def extract_top3_walls(
    cdf: pd.DataFrame | None,
    pdf: pd.DataFrame | None,
    spot: float,
    delta_days: int = 7,
) -> tuple[list[tuple[float, int]], float | None, list[tuple[float, int]], float | None]:
    _ = delta_days
    if not _is_valid_chain_pair(cdf, pdf) or spot <= 0:
        return [], None, [], None

    c_sub = cdf[cdf["strike"] >= spot * 0.96].copy()
    if c_sub.empty:
        c_sub = cdf.copy()
    c_grp = c_sub.groupby("strike", as_index=False)["openInterest"].sum().sort_values("openInterest", ascending=False).head(3)
    c_top = [(float(r["strike"]), int(round(r["openInterest"]))) for _, r in c_grp.iterrows()]
    c_top_sorted = sorted(c_top, key=lambda x: x[0])
    call_wall = _parse_float_clean(c_grp.iloc[0]["strike"]) if not c_grp.empty else None

    p_sub = pdf[pdf["strike"] <= spot * 1.04].copy()
    if p_sub.empty:
        p_sub = pdf.copy()
    p_grp = p_sub.groupby("strike", as_index=False)["openInterest"].sum().sort_values("openInterest", ascending=False).head(3)
    p_bot = [(float(r["strike"]), int(round(r["openInterest"]))) for _, r in p_grp.iterrows()]
    p_bot_sorted = sorted(p_bot, key=lambda x: x[0], reverse=True)
    put_wall = _parse_float_clean(p_grp.iloc[0]["strike"]) if not p_grp.empty else None

    return c_top_sorted, call_wall, p_bot_sorted, put_wall


def _compute_true_max_pain(cdf: pd.DataFrame, pdf: pd.DataFrame, spot: float) -> float | None:
    if not _is_valid_chain_pair(cdf, pdf) or spot <= 0:
        return None

    c_grp = cdf.groupby("strike", as_index=False)["openInterest"].sum()
    p_grp = pdf.groupby("strike", as_index=False)["openInterest"].sum()

    c_strikes = c_grp["strike"].to_numpy(dtype=float)
    c_ois = c_grp["openInterest"].to_numpy(dtype=float)
    p_strikes = p_grp["strike"].to_numpy(dtype=float)
    p_ois = p_grp["openInterest"].to_numpy(dtype=float)

    if len(c_strikes) == 0 and len(p_strikes) == 0:
        return None

    candidates = np.unique(np.concatenate([c_strikes, p_strikes]))
    near_mask = (candidates >= spot * 0.75) & (candidates <= spot * 1.25)
    cand_prices = candidates[near_mask] if np.any(near_mask) else candidates
    if len(cand_prices) == 0:
        return None

    call_payoff = np.maximum(0.0, cand_prices[:, None] - c_strikes[None, :]) @ c_ois if len(c_strikes) else np.zeros_like(cand_prices)
    put_payoff = np.maximum(0.0, p_strikes[None, :] - cand_prices[:, None]) @ p_ois if len(p_strikes) else np.zeros_like(cand_prices)
    total_payout = call_payoff + put_payoff

    min_idx = int(np.argmin(total_payout))
    return round(float(cand_prices[min_idx]), 2)


def _compute_true_expected_move_bounds(
    cdf: pd.DataFrame,
    pdf: pd.DataFrame,
    spot: float,
    dte_days: int,
    fallback_annual_vol: float = 0.35,
) -> tuple[float | None, float | None]:
    if spot <= 0:
        return None, None

    atm_ivs: list[float] = []
    near_ivs: list[float] = []

    for df_x in (cdf, pdf):
        if isinstance(df_x, pd.DataFrame) and not df_x.empty and "impliedVolatility" in df_x.columns:
            sub = df_x[["strike", "impliedVolatility"]].dropna().copy()
            sub = sub[(sub["impliedVolatility"] > 0.03) & (sub["impliedVolatility"] < 4.0)]
            if not sub.empty:
                sub["dist"] = np.abs(sub["strike"] - spot)
                min_dist = float(sub["dist"].min())
                atm_rows = sub[sub["dist"] <= max(min_dist * 1.01, spot * 0.015)]
                atm_ivs.extend([float(v) for v in atm_rows["impliedVolatility"]])
                near_rows = sub[(sub["strike"] >= spot * 0.92) & (sub["strike"] <= spot * 1.08)]
                near_ivs.extend([float(v) for v in near_rows["impliedVolatility"]])

    if atm_ivs:
        sigma = float(np.median(atm_ivs))
    elif near_ivs:
        sigma = float(np.median(near_ivs))
    else:
        sigma = float(fallback_annual_vol)

    t_years = max(int(dte_days), 1) / 365.0
    em_dollar = float(spot) * sigma * np.sqrt(t_years)
    return round(float(spot) + em_dollar, 2), round(max(0.01, float(spot) - em_dollar), 2)


def compute_aggregate_real_walls(combined_by_day: dict[str, dict[str, Any]], spot: float) -> dict[str, Any]:
    c_counter: dict[float, float] = {}
    p_counter: dict[float, float] = {}
    for _, rec in (combined_by_day or {}).items():
        cdf = rec.get("cdf")
        pdf = rec.get("pdf")
        if _is_valid_chain_pair(cdf, pdf):
            for _, r in cdf[cdf["strike"] >= spot * 0.95].iterrows():
                k = float(r["strike"])
                c_counter[k] = c_counter.get(k, 0.0) + float(r["openInterest"])
            for _, r in pdf[pdf["strike"] <= spot * 1.05].iterrows():
                k = float(r["strike"])
                p_counter[k] = p_counter.get(k, 0.0) + float(r["openInterest"])
    top_c = sorted(c_counter.items(), key=lambda x: x[1], reverse=True)[:3]
    top_p = sorted(p_counter.items(), key=lambda x: x[1], reverse=True)[:3]
    return {
        "call_walls": [(k, int(round(v)), k) for k, v in top_c],
        "put_walls": [(k, int(round(v)), k) for k, v in top_p],
    }


def _weekday_cn(dt: datetime) -> str:
    return ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][dt.weekday()]


def _fmt_exp_diff_badge(diff_val: int | None) -> str:
    if diff_val is None:
        return "<span style='color:#64748b;'>—</span>"
    if diff_val > 0:
        return f"<span style='color:#15803d; font-weight:700;'>+{diff_val:,}</span>"
    if diff_val < 0:
        return f"<span style='color:#b91c1c; font-weight:700;'>{diff_val:,}</span>"
    return "<span style='color:#475569;'>0</span>"


def _fmt_em_price_tag(val: float | None, prefix: str) -> str:
    if val is None:
        return ""
    return f"{prefix} ${val:.2f}"


def _evaluate_option_expiration_signal(
    symbol: str,
    spot: float,
    m_data: dict[str, Any],
    cols_data: list[dict[str, Any]],
    earnings_info: dict[str, Any],
) -> dict[str, str]:
    _ = (symbol, m_data, earnings_info)
    c_walls = [float(c["call_wall"]) for c in cols_data if _parse_float_clean(c.get("call_wall")) is not None]
    p_walls = [float(c["put_wall"]) for c in cols_data if _parse_float_clean(c.get("put_wall")) is not None]
    near_cw = min([w for w in c_walls if w >= spot], default=(max(c_walls) if c_walls else spot * 1.05))
    near_pw = max([w for w in p_walls if w <= spot], default=(min(p_walls) if p_walls else spot * 0.95))
    dist_up = ((near_cw - spot) / spot * 100) if spot else 0.0
    dist_dn = ((spot - near_pw) / spot * 100) if spot else 0.0

    if dist_dn <= 2.5 and dist_dn < dist_up:
        return {
            "badge": "🟢 [期权结构偏支撑]",
            "color": "#4ade80",
            "bg": "#0b281c",
            "border": "#22c55e",
            "detail": f"下方主力 Put 墙 ${near_pw:g}（距现价 -{dist_dn:.1f}%），上方 Call 墙 ${near_cw:g}（+{dist_up:.1f}%）",
        }
    if dist_up <= 2.5 and dist_up < dist_dn:
        return {
            "badge": "🟠 [期权结构偏阻力]",
            "color": "#fb923c",
            "bg": "#2c1608",
            "border": "#f97316",
            "detail": f"上方主力 Call 墙 ${near_cw:g}（距现价 +{dist_up:.1f}%），下方 Put 墙 ${near_pw:g}（-{dist_dn:.1f}%）",
        }
    return {
        "badge": "🔵 [期权区间博弈]",
        "color": "#38bdf8",
        "bg": "#07193d",
        "border": "#0284c7",
        "detail": f"主力 Put 墙 ${near_pw:g}（-{dist_dn:.1f}%）与 Call 墙 ${near_cw:g}（+{dist_up:.1f}%）之间运行",
    }


def _collect_multi_source_options(symbol: str) -> tuple[list[str], dict[str, dict[str, Any]], int, str, str]:
    sym = str(symbol or "").upper().strip()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    now_str = datetime.now().strftime("%H:%M:%S")
    combined_by_day: dict[str, dict[str, Any]] = {}
    live_count = 0

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            tkr = yf.Ticker(sym)
            exps = list(tkr.options or [])
            for exp_s in exps[:16]:
                _, cdf, pdf = fetch_real_option_chain_for_date(sym, exp_s, 0.0, refresh_nonce=nonce)
                if _is_valid_chain_pair(cdf, pdf):
                    combined_by_day[exp_s] = {"cdf": cdf, "pdf": pdf}
                    live_count += 1
        except Exception:
            pass

    all_days = sorted(combined_by_day.keys())
    status_msg = f"实时链 {live_count} 期" if live_count > 0 else "本地/基准行情"
    return all_days, combined_by_day, live_count, status_msg, now_str


def _record_and_get_daily_snapshot(
    symbol: str,
    today_exp_strikes: dict[str, dict[str, dict[str, int]]],
    today_walls_by_day: dict[str, dict[str, Any]],
    today_em_by_day: dict[str, dict[str, float]],
    spot: float,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    sym = str(symbol or "").upper().strip()
    today_str = datetime.today().strftime("%Y-%m-%d")

    mem_store = st.session_state.setdefault("opt_prev_day_snapshot", {})
    disk_store = _load_json_file(_SNAP_CACHE_FILE)

    sym_mem = dict(mem_store.get(sym, {})) if isinstance(mem_store.get(sym), dict) else {}
    sym_disk = dict(disk_store.get(sym, {})) if isinstance(disk_store.get(sym), dict) else {}

    merged_sym: dict[str, Any] = {}
    merged_sym.update(sym_disk)
    merged_sym.update(sym_mem)

    prev_dates = sorted([d for d in merged_sym.keys() if d < today_str])
    prev_date_str = prev_dates[-1] if prev_dates else ""
    prev_day_map = merged_sym.get(prev_date_str, {}) if prev_date_str else {}

    today_payload = {
        "spot": round(float(spot), 4),
        "expirations": today_exp_strikes,
        "walls_by_day": today_walls_by_day,
        "em_by_day": today_em_by_day,
    }
    merged_sym[today_str] = today_payload

    kept_dates = sorted(merged_sym.keys())[-20:]
    trimmed_sym = {k: merged_sym[k] for k in kept_dates}

    mem_store[sym] = trimmed_sym
    disk_store[sym] = trimmed_sym
    _save_json_file(_SNAP_CACHE_FILE, disk_store)

    prev_exp_strikes = prev_day_map.get("expirations", {}) if isinstance(prev_day_map, dict) else {}
    return prev_exp_strikes, prev_date_str, merged_sym


def pull_and_filter_3d_1d_4exp(
    symbol: str,
    spot: float,
    n_future_exp: int = 4,
    annual_vol: float = 0.35,
) -> tuple[list[dict[str, Any]], bool, int, str, str, dict[str, Any], str]:
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)
    er_set = set(er_info.get("dates", []))
    today_date = datetime.today().date()

    all_days, combined_by_day, live_count, status_msg, cache_time = _collect_multi_source_options(symbol)
    agg_walls = compute_aggregate_real_walls(combined_by_day, spot)

    hist_df = _dedupe_columns_safe(fetch_history_ohlc_df(symbol, "1个月", spot, refresh_nonce=nonce))
    past_3d_rows: list[tuple[dt_mod.date, float, float, float]] = []
    if not hist_df.empty:
        dt_s = _extract_date_series_safe(hist_df, "Date")
        h_copy = hist_df.copy()
        h_copy["Date"] = dt_s
        h_copy["d_only"] = dt_s.dt.date
        h_copy = h_copy.dropna(subset=["Date", "d_only", "Close"])
        h_copy = h_copy[h_copy["d_only"] < today_date].tail(3)
        for _, r in h_copy.iterrows():
            c_v = float(r["Close"])
            h_v = float(r["High"]) if "High" in r and _parse_float_clean(r["High"]) is not None else round(c_v * 1.012, 2)
            l_v = float(r["Low"]) if "Low" in r and _parse_float_clean(r["Low"]) is not None else round(c_v * 0.988, 2)
            past_3d_rows.append((r["d_only"], round(c_v, 2), round(max(h_v, c_v), 2), round(min(l_v, c_v), 2)))
    while len(past_3d_rows) < 3:
        off_d = today_date - timedelta(days=3 - len(past_3d_rows))
        past_3d_rows.append((off_d, round(spot, 2), round(spot * 1.01, 2), round(spot * 0.99, 2)))

    today_exp_strikes: dict[str, dict[str, dict[str, int]]] = {}
    today_walls_by_day: dict[str, dict[str, Any]] = {}
    today_em_by_day: dict[str, dict[str, float]] = {}

    for d_k in all_days:
        rec = combined_by_day.get(d_k, {})
        c_df_k, p_df_k = rec.get("cdf", pd.DataFrame()), rec.get("pdf", pd.DataFrame())
        if _is_valid_chain_pair(c_df_k, p_df_k):
            dte_k = max(0, (datetime.strptime(d_k, "%Y-%m-%d").date() - today_date).days)
            today_exp_strikes[d_k] = {
                "c": {f"{float(r['strike']):g}": int(round(_parse_float_clean(r.get("openInterest")) or 0)) for _, r in c_df_k.iterrows()},
                "p": {f"{float(r['strike']):g}": int(round(_parse_float_clean(r.get("openInterest")) or 0)) for _, r in p_df_k.iterrows()},
            }
            ct_k, cw_k, pb_k, pw_k = extract_top3_walls(c_df_k, p_df_k, spot, delta_days=dte_k)
            mp_k = _compute_true_max_pain(c_df_k, p_df_k, spot)
            today_walls_by_day[d_k] = {
                "c_top": ct_k,
                "call_wall": cw_k,
                "p_bot": pb_k,
                "put_wall": pw_k,
                "max_pain": mp_k,
            }
            ep_k, em_k = _compute_true_expected_move_bounds(c_df_k, p_df_k, spot, dte_days=dte_k, fallback_annual_vol=annual_vol)
            if ep_k is not None and em_k is not None:
                today_em_by_day[d_k] = {"em_plus": ep_k, "em_minus": em_k}

    prev_exp_map, prev_date_str, merged_sym_snaps = _record_and_get_daily_snapshot(
        symbol=symbol,
        today_exp_strikes=today_exp_strikes,
        today_walls_by_day=today_walls_by_day,
        today_em_by_day=today_em_by_day,
        spot=spot,
    )

    cols_data: list[dict[str, Any]] = []
    has_any_real_data = False

    for d_p, c_p, h_p, l_p in past_3d_rows[-3:]:
        dt_p = datetime(d_p.year, d_p.month, d_p.day)
        d_p_key = d_p.strftime("%Y-%m-%d")
        snap_p = merged_sym_snaps.get(d_p_key, {}) if isinstance(merged_sym_snaps, dict) else {}
        walls_p_map = snap_p.get("walls_by_day", {}) if isinstance(snap_p, dict) else {}

        p_cw: float | None = None
        p_pw: float | None = None
        p_mp: float | None = None
        p_ct_diff: list[tuple[float, int, int | None]] = []
        p_pb_diff: list[tuple[float, int, int | None]] = []
        p_has_chain = False

        if isinstance(walls_p_map, dict) and walls_p_map:
            cand_exp_keys = sorted([k for k in walls_p_map.keys() if k >= d_p_key]) or sorted(walls_p_map.keys())
            if cand_exp_keys:
                w_rec = walls_p_map[cand_exp_keys[0]]
                p_cw = _parse_float_clean(w_rec.get("call_wall"))
                p_pw = _parse_float_clean(w_rec.get("put_wall"))
                p_mp = _parse_float_clean(w_rec.get("max_pain"))
                p_ct_diff = [(float(k), int(oi), None) for k, oi in (w_rec.get("c_top") or [])]
                p_pb_diff = [(float(k), int(oi), None) for k, oi in (w_rec.get("p_bot") or [])]
                if p_cw is not None or p_pw is not None or p_ct_diff or p_pb_diff:
                    p_has_chain = True
                    has_any_real_data = True

        cols_data.append({
            "col_kind": "past_3d",
            "day_key": d_p_key,
            "date": dt_p,
            "date_str": dt_p.strftime("%d/%m"),
            "exp_label": f"前收·{_weekday_cn(dt_p)}",
            "call_wall_px_label": f"CW {p_cw:g}" if p_cw is not None else "—",
            "put_wall_px_label": f"PW {p_pw:g}" if p_pw is not None else "—",
            "is_nearest": False,
            "is_today": False,
            "is_earnings": d_p_key in er_set,
            "delta": (d_p - today_date).days,
            "has_chain": p_has_chain,
            "c_top": p_ct_diff,
            "p_bot": p_pb_diff,
            "call_wall": p_cw,
            "max_pain": p_mp,
            "spot": c_p,
            "high_px": h_p,
            "low_px": l_p,
            "put_wall": p_pw,
            "em_plus": None,
            "em_minus": None,
        })

    today_key = today_date.strftime("%Y-%m-%d")
    dt_t = datetime(today_date.year, today_date.month, today_date.day)
    today_rec = combined_by_day.get(today_key)
    if not today_rec and all_days:
        today_rec = combined_by_day.get(all_days[0])
    t_cdf = today_rec.get("cdf", pd.DataFrame()) if today_rec else pd.DataFrame()
    t_pdf = today_rec.get("pdf", pd.DataFrame()) if today_rec else pd.DataFrame()
    t_has_chain = _is_valid_chain_pair(t_cdf, t_pdf)
    if t_has_chain:
        has_any_real_data = True
        t_c_top, t_cw, t_p_bot, t_pw = extract_top3_walls(t_cdf, t_pdf, spot, delta_days=0)
        t_c_diff = [(k, oi, None) for k, oi in t_c_top]
        t_p_diff = [(k, oi, None) for k, oi in t_p_bot]
        t_mp = _compute_true_max_pain(t_cdf, t_pdf, spot)
        t_emp, t_emm = _compute_true_expected_move_bounds(t_cdf, t_pdf, spot, dte_days=0, fallback_annual_vol=annual_vol)
    else:
        t_c_diff, t_cw, t_p_diff, t_pw, t_mp, t_emp, t_emm = [], None, [], None, None, None, None

    cols_data.append({
        "col_kind": "today_4data",
        "day_key": today_key,
        "date": dt_t,
        "date_str": dt_t.strftime("%d/%m"),
        "exp_label": f"今日·{_weekday_cn(dt_t)}",
        "call_wall_px_label": f"CW {t_cw:g}" if t_cw is not None else "—",
        "put_wall_px_label": f"PW {t_pw:g}" if t_pw is not None else "—",
        "is_nearest": False,
        "is_today": True,
        "is_earnings": today_key in er_set,
        "delta": 0,
        "has_chain": t_has_chain,
        "c_top": t_c_diff,
        "p_bot": t_p_diff,
        "call_wall": t_cw,
        "max_pain": t_mp,
        "spot": spot,
        "put_wall": t_pw,
        "em_plus": t_emp,
        "em_minus": t_emm,
    })

    future_days = [d for d in all_days if d > today_key][:n_future_exp]
    if not future_days:
        future_days = all_days[:n_future_exp]

    for idx_f, d_key in enumerate(future_days):
        exp_date = datetime.strptime(d_key, "%Y-%m-%d").date()
        dt_f = datetime(exp_date.year, exp_date.month, exp_date.day)
        delta_d = max(0, (exp_date - today_date).days)
        rec_f = combined_by_day.get(d_key, {})
        f_cdf = rec_f.get("cdf", pd.DataFrame())
        f_pdf = rec_f.get("pdf", pd.DataFrame())
        f_has = _is_valid_chain_pair(f_cdf, f_pdf)
        if f_has:
            has_any_real_data = True
        prev_rec = prev_exp_map.get(d_key, {}) if isinstance(prev_exp_map, dict) else {}
        prev_c = prev_rec.get("c", {}) if isinstance(prev_rec, dict) else {}
        prev_p = prev_rec.get("p", {}) if isinstance(prev_rec, dict) else {}

        if f_has:
            f_ct, f_cw, f_pb, f_pw = extract_top3_walls(f_cdf, f_pdf, spot, delta_days=delta_d)
            f_mp = _compute_true_max_pain(f_cdf, f_pdf, spot)
            f_cd = [
                (float(k_v), int(oi_v), (int(oi_v) - int(prev_c[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_c else None)
                for k_v, oi_v in f_ct
            ]
            f_pd = [
                (float(k_v), int(oi_v), (int(oi_v) - int(prev_p[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_p else None)
                for k_v, oi_v in f_pb
            ]
            f_emp, f_emm = _compute_true_expected_move_bounds(f_cdf, f_pdf, spot, dte_days=delta_d, fallback_annual_vol=annual_vol)
        else:
            f_cd, f_cw, f_pd, f_pw, f_mp, f_emp, f_emm = [], None, [], None, None, None, None

        cols_data.append({
            "col_kind": "future_exp",
            "day_key": d_key,
            "date": dt_f,
            "date_str": dt_f.strftime("%d/%m"),
            "exp_label": f"剩{delta_d}天·{_weekday_cn(dt_f)}" + (" · 📊财报" if d_key in er_set else ""),
            "call_wall_px_label": f"CW {f_cw:g}" if f_cw is not None else "—",
            "put_wall_px_label": f"PW {f_pw:g}" if f_pw is not None else "—",
            "is_nearest": idx_f == 0,
            "is_today": False,
            "is_earnings": d_key in er_set,
            "delta": delta_d,
            "has_chain": f_has,
            "c_top": f_cd,
            "p_bot": f_pd,
            "call_wall": f_cw,
            "max_pain": f_mp,
            "spot": None,
            "put_wall": f_pw,
            "em_plus": f_emp,
            "em_minus": f_emm,
        })

    return cols_data, has_any_real_data, live_count, status_msg, cache_time, agg_walls, prev_date_str


def pull_and_filter_real_expirations(
    symbol: str,
    spot: float,
    max_cols: int = 8,
    start_after_day_key: str = "2026-12-11",
    min_start_day_key: str = "2026-12-14",
    annual_vol: float = 0.35,
) -> tuple[list[dict[str, Any]], bool, int, str, str, dict[str, Any], str]:
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)
    er_set = set(er_info.get("dates", []))

    today_date = datetime.today().date()
    all_days, combined_by_day, live_count, status_msg, cache_time = _collect_multi_source_options(symbol)
    agg_walls = compute_aggregate_real_walls(combined_by_day, spot)

    ordered_valid_all = sorted([d for d in all_days if d in combined_by_day])
    anchor_after = [d for d in ordered_valid_all if d > start_after_day_key and d >= min_start_day_key]
    if anchor_after:
        sorted_valid_exps = anchor_after[:max_cols]
    else:
        after_1112 = [d for d in ordered_valid_all if d > start_after_day_key]
        sorted_valid_exps = (after_1112 if after_1112 else ordered_valid_all)[:max_cols]

    today_exp_strikes: dict[str, dict[str, dict[str, int]]] = {}
    today_walls_by_day: dict[str, dict[str, Any]] = {}
    today_em_by_day: dict[str, dict[str, float]] = {}

    for d_key in ordered_valid_all:
        rec = combined_by_day.get(d_key, {})
        col_cdf = rec.get("cdf", pd.DataFrame())
        col_pdf = rec.get("pdf", pd.DataFrame())
        if _is_valid_chain_pair(col_cdf, col_pdf):
            dte_k = max(0, (datetime.strptime(d_key, "%Y-%m-%d").date() - today_date).days)
            c_dict: dict[str, int] = {}
            p_dict: dict[str, int] = {}
            for _, r_c in col_cdf.iterrows():
                k_s = f"{float(r_c['strike']):g}"
                c_dict[k_s] = int(round(_parse_float_clean(r_c.get("openInterest")) or 0))
            for _, r_p in col_pdf.iterrows():
                k_s = f"{float(r_p['strike']):g}"
                p_dict[k_s] = int(round(_parse_float_clean(r_p.get("openInterest")) or 0))
            today_exp_strikes[d_key] = {"c": c_dict, "p": p_dict}

            ct_k, cw_k, pb_k, pw_k = extract_top3_walls(col_cdf, col_pdf, spot, delta_days=dte_k)
            mp_k = _compute_true_max_pain(col_cdf, col_pdf, spot)
            today_walls_by_day[d_key] = {
                "c_top": ct_k,
                "call_wall": cw_k,
                "p_bot": pb_k,
                "put_wall": pw_k,
                "max_pain": mp_k,
            }

            ep_v, em_v = _compute_true_expected_move_bounds(col_cdf, col_pdf, spot, dte_days=dte_k, fallback_annual_vol=annual_vol)
            if ep_v is not None and em_v is not None:
                today_em_by_day[d_key] = {"em_plus": ep_v, "em_minus": em_v}

    prev_exp_map, prev_date_str, _ = _record_and_get_daily_snapshot(
        symbol=symbol,
        today_exp_strikes=today_exp_strikes,
        today_walls_by_day=today_walls_by_day,
        today_em_by_day=today_em_by_day,
        spot=spot,
    )

    cols_data: list[dict[str, Any]] = []
    has_any_real_data = False

    for idx_exp, d_key in enumerate(sorted_valid_exps):
        exp_date = datetime.strptime(d_key, "%Y-%m-%d").date()
        dt = datetime(exp_date.year, exp_date.month, exp_date.day)
        wd_cn = _weekday_cn(dt)
        delta_days = (exp_date - today_date).days
        is_nearest = (idx_exp == 0)
        is_er = d_key in er_set

        rec = combined_by_day.get(d_key, {})
        col_cdf = rec.get("cdf", pd.DataFrame())
        col_pdf = rec.get("pdf", pd.DataFrame())
        has_chain = _is_valid_chain_pair(col_cdf, col_pdf)
        if has_chain:
            has_any_real_data = True

        prev_exp_rec = prev_exp_map.get(d_key, {}) if prev_exp_map else {}
        prev_c_dict: dict[str, int] = prev_exp_rec.get("c", {}) if isinstance(prev_exp_rec, dict) else {}
        prev_p_dict: dict[str, int] = prev_exp_rec.get("p", {}) if isinstance(prev_exp_rec, dict) else {}

        base_lbl = "今日到期" if delta_days == 0 else f"剩{max(0, delta_days)}天·{wd_cn}"
        exp_label = base_lbl + (" · 📊财报" if is_er else "")

        if has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = extract_top3_walls(
                col_cdf, col_pdf, spot, delta_days=max(0, delta_days)
            )
            true_mp = _compute_true_max_pain(col_cdf, col_pdf, spot)
            call_wall_px_label = f"CW {call_wall_val:g}" if call_wall_val is not None else "—"
            put_wall_px_label = f"PW {put_wall_val:g}" if put_wall_val is not None else "—"

            c_top_with_diff = [
                (
                    float(k_val),
                    int(cur_oi),
                    (int(cur_oi) - int(prev_c_dict[f"{float(k_val):g}"]))
                    if (prev_c_dict and f"{float(k_val):g}" in prev_c_dict)
                    else None,
                )
                for k_val, cur_oi in c_top_list
            ]
            p_bot_with_diff = [
                (
                    float(k_val),
                    int(cur_oi),
                    (int(cur_oi) - int(prev_p_dict[f"{float(k_val):g}"]))
                    if (prev_p_dict and f"{float(k_val):g}" in prev_p_dict)
                    else None,
                )
                for k_val, cur_oi in p_bot_list
            ]
            em_p_val, em_m_val = _compute_true_expected_move_bounds(
                col_cdf, col_pdf, spot, dte_days=max(0, delta_days), fallback_annual_vol=annual_vol
            )
        else:
            c_top_with_diff, call_wall_val, p_bot_with_diff, put_wall_val = [], None, [], None
            true_mp = None
            call_wall_px_label = "—"
            put_wall_px_label = "—"
            em_p_val, em_m_val = None, None

        cols_data.append({
            "col_kind": "real_exp",
            "day_key": d_key,
            "date": dt,
            "date_str": dt.strftime("%d/%m"),
            "exp_label": exp_label,
            "call_wall_px_label": call_wall_px_label,
            "put_wall_px_label": put_wall_px_label,
            "is_nearest": is_nearest,
            "is_today": False,
            "is_earnings": is_er,
            "delta": delta_days,
            "has_chain": has_chain,
            "c_top": c_top_with_diff,
            "p_bot": p_bot_with_diff,
            "call_wall": call_wall_val,
            "max_pain": true_mp,
            "spot": spot,
            "put_wall": put_wall_val,
            "em_plus": em_p_val,
            "em_minus": em_m_val,
        })

    return cols_data, has_any_real_data, live_count, status_msg, cache_time, agg_walls, prev_date_str


def _render_matrix_style_html(
    symbol: str,
    spot: float,
    cols_data: list[dict[str, Any]],
    agg_walls: dict[str, Any],
    status_msg: str,
    cache_time: str,
    prev_date_str: str,
    title_prefix: str,
    left_top_title: str,
    left_bot_title: str,
    info_note: str,
    earnings_banner_txt: str = "",
) -> tuple[str, int]:
    layout_cols = max(1, len(cols_data))

    all_vals = []
    for c in cols_data:
        for v in [
            c["call_wall"], c["max_pain"], c["spot"],
            c.get("high_px"), c.get("low_px"), c["put_wall"],
            c.get("em_plus"), c.get("em_minus"),
        ]:
            fv = _parse_float_clean(v)
            if fv is not None:
                all_vals.append(fv)
    if not all_vals:
        all_vals = [spot * 0.95, spot, spot * 1.05]

    v_min = min(all_vals)
    v_max = max(all_vals)
    v_span = (v_max - v_min) if v_max != v_min else max(spot * 0.05, 5.0)
    y_low = v_min - v_span * 0.25
    y_high = v_max + v_span * 0.25

    left_axis_w = 112
    col_unit = 180
    total_chart_w = layout_cols * col_unit
    header_h = 82
    top3_h = 156
    em_band_h = 34
    svg_h = 296
    bot3_h = 156
    footer_h = 82

    def val_to_y(v):
        ratio = (v - y_low) / (y_high - y_low)
        return round(svg_h - (ratio * (svg_h - 52) + 26), 1)

    svg_elements = ""
    y_ticks_html = ""
    for t_i in range(6):
        tick_val = y_low + (y_high - y_low) * (t_i / 5)
        ty = val_to_y(tick_val)
        svg_elements += f"<line x1='0' y1='{ty}' x2='{total_chart_w}' y2='{ty}' stroke='{DARK_THEME['grid']}' stroke-width='1' stroke-dasharray='5,4' />"
        y_ticks_html += f"<div style='position:absolute; top:{ty - 11}px; right:6px; font-size:16.5px; font-weight:600; color:#0f172a;'>{tick_val:.1f}</div>"

    spot_y = val_to_y(spot)
    svg_elements += f"<line x1='0' y1='{spot_y}' x2='{total_chart_w}' y2='{spot_y}' stroke='{DARK_THEME['spot_black']}' stroke-width='1.5' />"

    for idx in range(layout_cols):
        x_left = idx * col_unit
        c_item = cols_data[idx] if idx < len(cols_data) else {}
        if c_item.get("is_earnings"):
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='rgba(249, 115, 22, 0.14)' />"
        elif c_item.get("is_today"):
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='{DARK_THEME['focus_col_bg']}' />"
        elif c_item.get("is_nearest"):
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='#ffffff' />"
        elif c_item.get("col_kind") == "past_3d":
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='rgba(148, 163, 184, 0.10)' />"
        svg_elements += f"<line x1='{x_left + col_unit}' y1='0' x2='{x_left + col_unit}' y2='{svg_h}' stroke='{DARK_THEME['border']}' stroke-width='1' stroke-dasharray='5,4' />"

    pts_price, pts_high, pts_low, pts_call, pts_mp, pts_put = [], [], [], [], [], []
    for idx, c in enumerate(cols_data):
        cx = round(idx * col_unit + col_unit / 2, 1)
        is_past_d = (c.get("col_kind") == "past_3d")
        c_spot = _parse_float_clean(c.get("spot"))
        if c.get("col_kind") in ("past_3d", "today_4data") and c_spot is not None:
            py_base = val_to_y(c_spot)
            pts_price.append((cx, py_base, c_spot, is_past_d))
        if is_past_d:
            spot_y_cur = val_to_y(c_spot) if c_spot is not None else (svg_h / 2.0)
            c_high = _parse_float_clean(c.get("high_px"))
            c_low = _parse_float_clean(c.get("low_px"))
            if c_high is not None:
                hy_base = min(val_to_y(c_high), spot_y_cur - 24)
                pts_high.append((cx, round(hy_base, 1), c_high))
            if c_low is not None:
                ly_base = max(val_to_y(c_low), spot_y_cur + 24)
                pts_low.append((cx, round(ly_base, 1), c_low))
        c_cw = _parse_float_clean(c.get("call_wall"))
        c_mp = _parse_float_clean(c.get("max_pain"))
        c_pw = _parse_float_clean(c.get("put_wall"))
        if c_cw is not None:
            pts_call.append((cx, val_to_y(c_cw), c_cw))
        if c_mp is not None:
            pts_mp.append((cx, val_to_y(c_mp), c_mp, is_past_d))
        if c_pw is not None:
            pts_put.append((cx, val_to_y(c_pw), c_pw))

    def draw_polyline(pts, color, width=2.4, dash=""):
        if len(pts) < 2:
            return ""
        p_str = " ".join([f"{x},{y}" for x, y, *_ in pts])
        dash_attr = f"stroke-dasharray='{dash}'" if dash else ""
        return f"<polyline fill='none' stroke='{color}' stroke-width='{width}' {dash_attr} points='{p_str}' />"

    svg_elements += draw_polyline(pts_high, "#16a34a", 1.5, "4,3")
    svg_elements += draw_polyline(pts_low, "#dc2626", 1.5, "4,3")
    svg_elements += draw_polyline(pts_price, DARK_THEME["spot_black"], 2.6, "")
    svg_elements += draw_polyline(pts_call, DARK_THEME["call_green"], 2.4, "")
    svg_elements += draw_polyline(pts_mp, DARK_THEME["mp_blue"], 2.4, "")
    svg_elements += draw_polyline(pts_put, DARK_THEME["put_red"], 2.4, "")

    for hx, hy, h_val in pts_high:
        svg_elements += f"<circle cx='{hx}' cy='{hy}' r='3.5' fill='#22c55e' stroke='#0f172a' stroke-width='1' />"
        svg_elements += f"<text x='{hx}' y='{hy - 13}' text-anchor='middle' font-size='13' font-weight='600' fill='#15803d'>高{h_val:.2f}</text>"

    for lx, ly, l_val in pts_low:
        svg_elements += f"<circle cx='{lx}' cy='{ly}' r='3.5' fill='#ef4444' stroke='#0f172a' stroke-width='1' />"
        svg_elements += f"<text x='{lx}' y='{ly + 20}' text-anchor='middle' font-size='13' font-weight='600' fill='#b91c1c'>低{l_val:.2f}</text>"

    for px_c, py_c, p_val, is_p in pts_price:
        svg_elements += f"<circle cx='{px_c}' cy='{py_c}' r='4.5' fill='{DARK_THEME['spot_black']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{px_c}' y='{py_c - 10}' text-anchor='middle' font-size='15' font-weight='700' fill='{DARK_THEME['spot_black']}'>{p_val:.2f}</text>"

    for cx, cy, val in pts_call:
        svg_elements += f"<circle cx='{cx}' cy='{cy}' r='4.5' fill='{DARK_THEME['call_green']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{cx}' y='{cy - 9}' text-anchor='middle' font-size='16.5' font-weight='700' fill='{DARK_THEME['call_green']}'>{val:g}</text>"

    for mx, my, mval, is_p in pts_mp:
        tx_pos = mx + 28 if is_p else mx
        anchor_attr = "text-anchor='start'" if is_p else "text-anchor='middle'"
        ty_pos = my - 6 if is_p else my - 9
        svg_elements += f"<circle cx='{mx}' cy='{my}' r='4.2' fill='{DARK_THEME['mp_blue']}' stroke='#ffffff' stroke-width='1.2' />"
        svg_elements += f"<text x='{tx_pos}' y='{ty_pos}' {anchor_attr} font-size='15' font-weight='600' fill='{DARK_THEME['mp_blue']}'>{mval:g}</text>"

    for px, py, pval in pts_put:
        svg_elements += f"<circle cx='{px}' cy='{py}' r='4.5' fill='{DARK_THEME['put_red']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{px}' y='{py + 19}' text-anchor='middle' font-size='16.5' font-weight='700' fill='{DARK_THEME['put_red']}'>{pval:g}</text>"

    cache_tag = f" | 缓存:{cache_time}" if cache_time else ""
    status_badge = f"{status_msg}{cache_tag}"
    agg_c_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("call_walls", [])]) or "—"
    agg_p_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("put_walls", [])]) or "—"
    _ = prev_date_str

    cols_html = ""
    if not cols_data:
        cols_html = f"<div style='grid-column: 1 / -1; display:flex; align-items:center; justify-content:center; font-size:20px; font-weight:600; color:#0f172a; background:#ffffff;'>暂未获取到 {symbol} 数据</div>"
    else:
        for c in cols_data:
            is_past_col = (c.get("col_kind") == "past_3d")
            is_today_col = bool(c.get("is_today"))
            is_er_col = bool(c.get("is_earnings"))
            if is_er_col:
                bg_col = "background:#fed7aa;"
            elif is_today_col:
                bg_col = "background:#fef08a;"
            elif c.get("is_nearest"):
                bg_col = "background:#ffffff;"
            elif is_past_col:
                bg_col = "background:#f1f5f9;"
            else:
                bg_col = "background:#ffffff;"

            bg_cell_white = "background:#ffffff;"
            cw_num = _parse_float_clean(c.get("call_wall"))
            pw_num = _parse_float_clean(c.get("put_wall"))

            if not c["has_chain"]:
                c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"
                p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"
            else:
                row_h = top3_h // 3
                c_rows_html = ""
                if c["c_top"]:
                    for k_val, oi_val, diff_val in c["c_top"]:
                        is_max_c = (cw_num is not None and float(k_val) == cw_num)
                        hi_style = f"background:{DARK_THEME['call_hi_bg']}; font-weight:700; color:#0f172a;" if is_max_c else "background:#ffffff; font-weight:600; color:#0f172a;"
                        diff_badge = _fmt_exp_diff_badge(diff_val)
                        c_rows_html += (
                            f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; "
                            f"justify-content:center; padding:0 4px; font-size:16px; line-height:1.18; box-sizing:border-box; {hi_style}'>"
                            f"<div style='display:flex; justify-content:space-between; align-items:center; gap:2px;'>"
                            f"<span style='font-weight:700; font-size:16.5px; color:#0f172a;'>{k_val:g}</span>"
                            f"<span style='color:#94a3b8;'>|</span>"
                            f"<span style='font-size:16px; white-space:nowrap; color:#0f172a;'>{oi_val:,}</span></div>"
                            f"<div style='text-align:right; font-size:14.5px;'>{diff_badge}</div></div>"
                        )
                else:
                    c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"

                p_rows_html = ""
                if c["p_bot"]:
                    for k_val, oi_val, diff_val in c["p_bot"]:
                        is_max_p = (pw_num is not None and float(k_val) == pw_num)
                        hi_style = f"background:{DARK_THEME['put_hi_bg']}; font-weight:700; color:#0f172a;" if is_max_p else "background:#ffffff; font-weight:600; color:#0f172a;"
                        diff_badge = _fmt_exp_diff_badge(diff_val)
                        p_rows_html += (
                            f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; "
                            f"justify-content:center; padding:0 4px; font-size:16px; line-height:1.18; box-sizing:border-box; {hi_style}'>"
                            f"<div style='display:flex; justify-content:space-between; align-items:center; gap:2px;'>"
                            f"<span style='font-weight:700; font-size:16.5px; color:#0f172a;'>{k_val:g}</span>"
                            f"<span style='color:#94a3b8;'>|</span>"
                            f"<span style='font-size:16px; white-space:nowrap; color:#0f172a;'>{oi_val:,}</span></div>"
                            f"<div style='text-align:right; font-size:14.5px;'>{diff_badge}</div></div>"
                        )
                else:
                    p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"

            em_plus_txt = _fmt_em_price_tag(c.get("em_plus"), "EM +")
            em_minus_txt = _fmt_em_price_tag(c.get("em_minus"), "EM -")
            em_plus_bg = "#f0fdf4" if em_plus_txt else "#ffffff"
            em_minus_bg = "#fef2f2" if em_minus_txt else "#ffffff"
            er_badge_html = "<span style='background:#ea580c; color:#ffffff; font-size:12.5px; font-weight:700; padding:1px 5px; border-radius:4px; margin-top:1px;'>📊 财报日</span>" if is_er_col else ""

            cols_html += f"""
                <div style="min-width:0; border-right:1px solid {DARK_THEME['border']}; box-sizing:border-box; display:flex; flex-direction:column; background:#ffffff;">
                    <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:2px 2px; line-height:1.15; box-sizing:border-box; {bg_col}">
                        <span style="font-size:15.5px; font-weight:700; color:#0f172a;">{c['date_str']}</span>
                        <span style="color:#334155; font-size:13px; font-weight:600;">{c['exp_label']}</span>
                        <span style="font-size:14px; font-weight:700; color:#0f172a;">{c['call_wall_px_label']}</span>
                        {er_badge_html}
                    </div>
                    <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; box-sizing:border-box; {bg_cell_white}">{c_rows_html}</div>
                    <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; padding:0 3px; font-size:14px; font-weight:700; color:#15803d; background:{em_plus_bg}; white-space:nowrap; box-sizing:border-box;">{em_plus_txt}</div>
                    <div style="height:{svg_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; background:#ffffff;"></div>
                    <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; padding:0 3px; font-size:14px; font-weight:700; color:#b91c1c; background:{em_minus_bg}; white-space:nowrap; box-sizing:border-box;">{em_minus_txt}</div>
                    <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; {bg_cell_white}">{p_rows_html}</div>
                    <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:4px 2px; line-height:1.25; box-sizing:border-box; {bg_col}">
                        <span style="font-size:16px; font-weight:700; color:#0f172a;">{c['date_str']}</span>
                        <span style="font-size:15.5px; font-weight:700; color:#0f172a;">{c['put_wall_px_label']}</span>
                    </div>
                </div>
            """

    total_inner_h = header_h + top3_h + em_band_h + svg_h + em_band_h + bot3_h + footer_h
    svg_top_in_grid = header_h + top3_h + em_band_h
    comp_height = total_inner_h + 195
    grid_cols_template = f"repeat({layout_cols}, minmax(0, 1fr))"
    er_line_html = f"<div style='background:#fff7ed; border:1px solid #fb923c; color:#9a3412; border-radius:5px; padding:4px 8px; margin-bottom:5px; font-size:15px; font-weight:600;'>{earnings_banner_txt}</div>" if earnings_banner_txt else ""

    html_str = f"""
    <div style="background:#ffffff; border:2px solid {DARK_THEME['divider']}; border-radius:8px; padding:6px 4px; font-family:sans-serif; color:#0f172a; width:100%; max-width:100%; box-sizing:border-box;">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:6px; margin-bottom:5px; padding-bottom:4px; border-bottom:1px solid {DARK_THEME['border']};">
            <div style="font-size:19.5px; font-weight:700; color:#0f172a;">
                {title_prefix} ({status_badge} | Spot: <span style="background:#eab308; color:#000; padding:1px 7px; border-radius:4px;">${spot:.2f}</span>)
            </div>
            <div style="display:flex; flex-wrap:wrap; gap:12px; font-size:16px; font-weight:600;">
                <span style="color:#0f172a;">── 真实股价</span>
                <span style="color:#15803d;">┄ 高/低点</span>
                <span style="color:#2563eb;">── Max Pain</span>
                <span style="color:#16a34a;">── Call Wall</span>
                <span style="color:#dc2626;">── Put Wall</span>
                <span style="color:#15803d;">EM +</span>
                <span style="color:#b91c1c;">EM -</span>
                <span style="color:#ea580c;">📊 财报日</span>
            </div>
        </div>
        {er_line_html}
        <div style="background:#f8fafc; border:1px solid {DARK_THEME['border']}; border-radius:5px; padding:5px 8px; margin-bottom:6px; font-size:16px; font-weight:600; line-height:1.35; display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px;">
            <span style="color:#0f172a;">🟢 上方有效主力 Call 墙 Top3: {agg_c_str}</span>
            <span style="color:#0f172a;">{info_note}</span>
            <span style="color:#0f172a;">🔴 下方有效主力 Put 墙 Top3: {agg_p_str}</span>
        </div>

        <div style="position:relative; display:flex; width:100%; height:{total_inner_h}px; background:#ffffff;">
            <div style="width:{left_axis_w}px; flex-shrink:0; border-right:2px solid {DARK_THEME['divider']}; display:flex; flex-direction:column; box-sizing:border-box; background:#ffffff;">
                <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:700; font-size:17px; line-height:1.25; background:#f1f5f9; color:#0f172a; box-sizing:border-box;">
                    <span>{left_top_title}</span>
                    <span style="font-size:14.5px; font-weight:600; color:#334155;">股价/Call Wall</span>
                </div>
                <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:700; font-size:17.5px; line-height:1.3; color:#0f172a; background:#ffffff; text-align:center; box-sizing:border-box;">
                    <span>上3档 Call</span>
                    <span style="font-size:14.5px; font-weight:600; color:#15803d;">主力阻力</span>
                </div>
                <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:14px; color:#15803d; background:#f0fdf4; box-sizing:border-box;">EM + 上界</div>
                <div style="height:{svg_h}px; position:relative; border-bottom:1px solid {DARK_THEME['border']}; background:#ffffff; box-sizing:border-box;">
                    {y_ticks_html}
                </div>
                <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:14px; color:#b91c1c; background:#fef2f2; box-sizing:border-box;">EM - 下界</div>
                <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:700; font-size:17.5px; line-height:1.3; color:#0f172a; background:#ffffff; text-align:center; box-sizing:border-box;">
                    <span>下3档 Put</span>
                    <span style="font-size:14.5px; font-weight:600; color:#b91c1c;">主力支撑</span>
                </div>
                <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:700; font-size:17px; line-height:1.25; background:#f1f5f9; color:#0f172a; box-sizing:border-box;">
                    <span>{left_bot_title}</span>
                    <span style="font-size:14.5px; font-weight:600; color:#334155;">Put Wall</span>
                </div>
            </div>

            <div style="position:relative; display:grid; grid-template-columns:{grid_cols_template}; flex:1; min-width:0; width:100%; background:#ffffff;">
                {cols_html}
                <div style="position:absolute; top:{svg_top_in_grid}px; left:0; width:100%; height:{svg_h}px; pointer-events:none;">
                    <svg width="100%" height="{svg_h}" viewBox="0 0 {total_chart_w} {svg_h}" preserveAspectRatio="none" style="width:100%; height:100%; display:block;" xmlns="http://www.w3.org/2000/svg">
                        {svg_elements}
                    </svg>
                </div>
            </div>
        </div>
    </div>
    """
    return html_str, comp_height


def build_above_expiration_3d_1d_4exp_html(symbol: str, spot: float, annual_vol: float = 0.35) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_3d_1d_4exp(
        symbol, spot, n_future_exp=4, annual_vol=annual_vol
    )
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=int(st.session_state.get("calc_refresh_nonce", 0)))
    er_banner = (
        f"📊 {symbol} 下次财报日：{er_info['next_date']}（距今 {er_info['days_until']} 天）"
        if er_info.get("next_date")
        else f"📊 {symbol} 财报日：暂无公开日历（ETF或未披露）"
    )
    info_note = (
        f"前3列：过去3个交易日（有快照则显示CW/PW，无则留空）；第4列：今天（黄色高亮）；后4列：未来4期权到期日（前日对比:{prev_date_str}）"
        if prev_date_str
        else "前3列：过去3个交易日（有快照则显示CW/PW，无则留空）；第4列：今天（黄色高亮）；后4列：未来4期权到期日"
    )
    return _render_matrix_style_html(
        symbol=symbol,
        spot=spot,
        cols_data=cols_data,
        agg_walls=agg_walls,
        status_msg=status_msg,
        cache_time=cache_time,
        prev_date_str=prev_date_str,
        title_prefix=f"📈 {symbol} 3交易日 + 今天 + 未来4到期日多空墙矩阵",
        left_top_title="3日+今+4期",
        left_bot_title="日/到期轴",
        info_note=info_note,
        earnings_banner_txt=er_banner,
    )


def build_custom_option_matrix_html(symbol, spot, annual_vol: float = 0.35) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_real_expirations(
        symbol, spot, max_cols=8, start_after_day_key="2026-12-11", min_start_day_key="2026-12-14", annual_vol=annual_vol
    )
    first_label = cols_data[0]["date_str"] if cols_data else "14/12"
    info_note = (
        f"紧接上方 11/12 之后起算（自 {first_label} 起）；括号内为较前一日({prev_date_str}) OI 增减"
        if prev_date_str
        else f"紧接上方 11/12 之后起算（自 {first_label} 起）；已建立今日各到期日 OI 基准快照"
    )
    return _render_matrix_style_html(
        symbol=symbol,
        spot=spot,
        cols_data=cols_data,
        agg_walls=agg_walls,
        status_msg=status_msg,
        cache_time=cache_time,
        prev_date_str=prev_date_str,
        title_prefix=f"📊 {symbol} 远期期权到期日多空墙矩阵 ({first_label}起)",
        left_top_title="远期到期日",
        left_bot_title="到期日轴",
        info_note=info_note,
    )


# ==================== 双历法精准对齐个股推演 + 12 个月周期/假期季节性图表 ====================

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
STEM_EL = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
BR_EL = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
TERMS = [
    (1, 5, "小寒", "丑", 11), (2, 4, "立春", "寅", 0), (3, 6, "惊蛰", "卯", 1), (4, 5, "清明", "辰", 2),
    (5, 5, "立夏", "巳", 3), (6, 6, "芒种", "午", 4), (7, 7, "小暑", "未", 5), (8, 7, "立秋", "申", 6),
    (9, 7, "白露", "酉", 7), (10, 8, "寒露", "戌", 8), (11, 7, "立冬", "亥", 9), (12, 7, "大雪", "子", 10),
]

GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
OVERCOMES = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
SIX_HARMONY_PAIRS = {
    frozenset({"子", "丑"}), frozenset({"寅", "亥"}), frozenset({"卯", "戌"}),
    frozenset({"辰", "酉"}), frozenset({"巳", "申"}), frozenset({"午", "未"}),
}
SIX_CLASH_PAIRS = {
    frozenset({"子", "午"}), frozenset({"丑", "未"}), frozenset({"寅", "申"}),
    frozenset({"卯", "酉"}), frozenset({"辰", "戌"}), frozenset({"巳", "亥"}),
}


def _branch_interaction_edge(natal_branches: tuple[str, ...], month_branch: str, vol: float) -> float:
    if not natal_branches or month_branch not in BR_EL:
        return 0.0
    m_el = BR_EL[month_branch]
    score = 0.0
    for idx_b, nb in enumerate(natal_branches):
        if nb not in BR_EL:
            continue
        w = 1.0 if idx_b == 2 else 0.55
        pair = frozenset({nb, month_branch})
        if pair in SIX_HARMONY_PAIRS:
            score += 0.14 * w
        elif pair in SIX_CLASH_PAIRS:
            score -= 0.16 * w
        n_el = BR_EL[nb]
        if GENERATES.get(m_el) == n_el:
            score += 0.07 * w
        elif OVERCOMES.get(m_el) == n_el:
            score -= 0.08 * w
    return float(np.clip(score, -0.22, 0.22)) * float(vol)


def _term_dt_exact(year: int, tm: int, td: int, hm: tuple[int, int] = (12, 0)) -> datetime:
    return datetime(year, tm, td, hm[0], hm[1], 0)


def _effective_ganzhi_year(dt_obj: datetime) -> int:
    dt_cur = datetime(dt_obj.year, dt_obj.month, dt_obj.day, 12, 0, 0)
    lichun = _term_dt_exact(dt_obj.year, 2, 4, (4, 0))
    return dt_obj.year - 1 if dt_cur < lichun else dt_obj.year


def _year_ganzhi(gz_year: int) -> tuple[str, str]:
    offset = gz_year - 1984
    return STEMS[offset % 10], BRANCHES[offset % 12]


def _month_ganzhi(gz_year: int, month: int) -> tuple[str, str]:
    y_gan, _ = _year_ganzhi(gz_year)
    start_gan_idx = ((STEMS.index(y_gan) % 5) * 2 + 2) % 10
    step = 11 if month == 1 else (month - 2)
    m_gan = STEMS[(start_gan_idx + step) % 10]
    m_zhi = ["丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子"][month - 1]
    return m_gan, m_zhi


def _date_to_day_ganzhi(dt_obj: datetime) -> tuple[str, str]:
    y, m, d = dt_obj.year, dt_obj.month, dt_obj.day
    a = (14 - m) // 12
    y_adj = y + 4800 - a
    m_adj = m + 12 * a - 3
    jdn = d + (153 * m_adj + 2) // 5 + 365 * y_adj + y_adj // 4 - y_adj // 100 + y_adj // 400 - 32045
    diff = jdn - 2445733
    return STEMS[diff % 10], BRANCHES[diff % 12]


def _month_6row_detail(month_num: int, sel: str) -> dict[str, Any]:
    mo = int(month_num)
    r4_base, r5_base, r6_base, al_flag, _, _ = MONTH_6ROW_SPEC.get(
        mo,
        ("土-火/土=顺势月", "节气交接-顺势波段", "分批挂单稳健应对", False, 50, 70),
    )

    if sel == "火":
        return {
            "r4": r4_base,
            "r5": r5_base,
            "r6": NVDA_MONTH_R6_SPEC.get(mo, r6_base),
            "al": al_flag,
        }

    gz_y = _effective_ganzhi_year(datetime(2027 if mo <= 11 else 2026, mo, 15))
    m_gan, m_zhi = _month_ganzhi(gz_y, mo)
    els = f"{STEM_EL[m_gan]}{BR_EL[m_zhi]}"
    me = els[1]

    if GENERATES.get(me) == sel:
        rel_tag, is_warn = f"{me}生{sel}=旺月", False
    elif me == sel:
        rel_tag, is_warn = f"{me}{sel}比和=稳月", False
    elif OVERCOMES.get(me) == sel:
        rel_tag, is_warn = f"{me}克{sel}=压月", True
    elif GENERATES.get(sel) == me:
        rel_tag, is_warn = f"{sel}生{me}=泄月", False
    else:
        rel_tag, is_warn = f"{sel}克{me}=财月", False

    r4_clean = f"{STEM_EL[m_gan]}-{me}/{rel_tag}"
    r5_suffix = r5_base.split("-", 1)[-1] if "-" in r5_base else r5_base
    r5_clean = f"{m_gan}{m_zhi}月-{r5_suffix}"
    r6_clean = ELEMENT_MONTH_R6_SPEC.get(sel, {}).get(mo, r6_base)

    return {
        "r4": r4_clean,
        "r5": r5_clean,
        "r6": r6_clean,
        "al": is_warn,
    }


def get_lunar(dt: dt_mod.date, sel: str) -> dict[str, Any]:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, _, _, _) in enumerate(TERMS):
        if (m, d) >= (tm, td):
            ti, by = i, (y if m >= 2 else y - 1)
    tm, td, tn, br, _ = TERMS[ti]
    ntm, ntd, _, _, _ = TERMS[(ti + 1) % 12]
    edt = dt_mod.date(y + 1 if ti == 11 else y, ntm, ntd) - dt_mod.timedelta(days=1)
    stc = STEMS[(((by - 4) % 10 % 5) * 2 + 2 + TERMS[ti][4]) % 10]
    gz = f"{stc}{br}月"
    detail_6 = _month_6row_detail(m, sel)

    return {
        "gz": gz,
        "els": f"{STEM_EL[stc]}{BR_EL[br]}",
        "branch": br,
        "r3": f"{gz}[{tm:02d}/{td:02d}{tn}~{edt.month:02d}/{edt.day:02d}]",
        "r4": detail_6["r4"],
        "r5": detail_6["r5"],
        "r6": detail_6["r6"],
        "tag": detail_6["r5"],
        "al": detail_6["al"],
    }


@st.cache_data(ttl=3600, show_spinner=False)
def get_series(
    tk: str,
    sel: str,
    suns: tuple[dt_mod.date, ...],
    today: dt_mod.date,
    refresh_nonce: int = 0,
    natal_branches: tuple[str, ...] = (),
    rsi_val: float = 50.0,
):
    _ = refresh_nonce
    dir_rules = {
        "火": {"火": 0.14, "土": 0.08, "木": 0.18, "金": -0.10, "水": -0.22},
        "水": {"水": 0.14, "金": 0.18, "木": 0.06, "土": -0.16, "火": -0.12},
        "金": {"金": 0.12, "土": 0.18, "水": 0.05, "火": -0.20, "木": -0.08},
        "木": {"木": 0.14, "水": 0.18, "火": 0.06, "金": -0.22, "土": -0.08},
        "土": {"土": 0.12, "火": 0.18, "金": 0.06, "木": -0.20, "水": -0.08},
    }
    rsi_bias = float(np.clip((50.0 - float(rsi_val)) / 500.0, -0.04, 0.04))

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            raw_h = _dedupe_columns_safe(yf.Ticker(tk).history(period="5y"))
            if not raw_h.empty and "Close" in raw_h:
                idx_dt = pd.to_datetime(raw_h.index, errors="coerce")
                if getattr(idx_dt, "tz", None) is not None:
                    idx_dt = idx_dt.tz_localize(None)
                hist = pd.Series(
                    pd.to_numeric(raw_h["Close"], errors="coerce").to_numpy(dtype=float),
                    index=idx_dt,
                ).dropna()
                if not hist.empty:
                    cp = round(float(hist.iloc[-1]), 2)
                    m_end = hist.resample("ME").last().pct_change().dropna()
                    smap = m_end.groupby(m_end.index.month).mean().to_dict()
                    win_rate_map = m_end.groupby(m_end.index.month).apply(
                        lambda s: float((s > 0).mean() - 0.5) * 0.035
                    ).to_dict()

                    log_rets = np.log(hist / hist.shift(1)).dropna().tail(252)
                    vol = round(float(log_rets.std(ddof=1) * np.sqrt(252)), 4) if len(log_rets) >= 20 else 0.35
                    if not np.isfinite(vol) or vol <= 0:
                        vol = 0.35

                    prices, flags, sp = [], [], cp
                    cum_momentum = 0.0
                    max_band = vol * 1.15
                    anchor_p = cp
                    for dt_s in suns:
                        li = get_lunar(dt_s, sel)
                        if dt_s <= today:
                            sub = hist[hist.index <= pd.Timestamp(dt_s)]
                            rp = round(float(sub.iloc[-1]), 2) if not sub.empty else cp
                            prices.append(rp)
                            flags.append(True)
                            sp = rp
                            anchor_p = rp
                            cum_momentum = 0.0
                        else:
                            wr = float(smap.get(dt_s.month, 0.005)) / 4.0
                            win_edge = float(win_rate_map.get(dt_s.month, 0.0)) / 4.0
                            branch_el = li["els"][1]
                            elem_edge = float(dir_rules[sel][branch_el]) * float(vol)
                            natal_edge = _branch_interaction_edge(natal_branches, li.get("branch", ""), float(vol))
                            if sel == "火" and dt_s.month == 10 and dt_s.day >= 22:
                                elem_edge -= 0.18 * float(vol)

                            reversion_pull = -0.085 * cum_momentum
                            weekly_delta = (wr * 0.85 + win_edge + elem_edge + natal_edge + rsi_bias) + reversion_pull
                            cum_momentum += weekly_delta

                            bounded_pct = max_band * np.tanh(cum_momentum / max_band)
                            sp = round(float(anchor_p) * (1.0 + bounded_pct), 2)
                            prices.append(sp)
                            flags.append(False)
                    return prices, flags, cp, vol
        except Exception:
            pass

    fb = FALLBACK_DATA.get(tk, {"price": 150.0, "annual_vol": 0.35})
    cp = float(fb.get("price", 150.0))
    vol = float(fb.get("annual_vol", 0.35))
    prices, flags, sp = [], [], cp
    cum_momentum = 0.0
    max_band = vol * 1.15
    anchor_p = cp
    for dt_s in suns:
        li = get_lunar(dt_s, sel)
        if dt_s <= today:
            prices.append(round(cp, 2))
            flags.append(True)
            anchor_p = round(cp, 2)
            cum_momentum = 0.0
        else:
            branch_el = li["els"][1]
            elem_edge = float(dir_rules[sel][branch_el]) * vol
            natal_edge = _branch_interaction_edge(natal_branches, li.get("branch", ""), vol)
            if sel == "火" and dt_s.month == 10 and dt_s.day >= 22:
                elem_edge -= 0.18 * vol
            reversion_pull = -0.085 * cum_momentum
            weekly_delta = (0.002 + elem_edge + natal_edge + rsi_bias) + reversion_pull
            cum_momentum += weekly_delta
            bounded_pct = max_band * np.tanh(cum_momentum / max_band)
            sp = round(float(anchor_p) * (1.0 + bounded_pct), 2)
            prices.append(sp)
            flags.append(False)
    return prices, flags, cp, vol


def calc_bazi_score_and_price(
    stock_elem: str,
    ym_str: str,
    w_in_m: int,
    elem_str: str,
    macro_score: float,
    base_price: float,
    vol: float,
    natal_branches: tuple[str, ...] = (),
    month_branch: str = "",
) -> tuple[float, float]:
    rules = {
        "火": {"火": 88, "土": 90, "金": 15, "水": 65, "木": 55},
        "金": {"金": 82, "水": 95, "木": 15, "火": 70, "土": 50},
        "土": {"土": 80, "金": 90, "水": 20, "木": 75, "火": 42},
        "水": {"水": 88, "木": 95, "火": 10, "土": 75, "金": 50},
        "木": {"木": 85, "火": 95, "土": 20, "金": 70, "水": 55},
    }
    elem_score = float(np.mean([rules[e][stock_elem] for e in elem_str if e in rules])) if elem_str else 60.0
    if stock_elem == "火" and ym_str.endswith("-10") and int(w_in_m) == 4:
        elem_score -= 22.0

    bazi_affinity = 65.0
    if "火" in elem_str or "土" in elem_str:
        bazi_affinity += 20.0
    if "金" in elem_str or "水" in elem_str:
        bazi_affinity -= 14.0

    if natal_branches and month_branch:
        br_edge_pct = _branch_interaction_edge(natal_branches, month_branch, 1.0)
        bazi_affinity += br_edge_pct * 45.0

    bazi_affinity = float(np.clip(bazi_affinity, 15.0, 95.0))
    final_score = round(float(np.clip((macro_score * 0.45) + (elem_score * 0.35) + (bazi_affinity * 0.20), 5.0, 98.0)), 1)
    log_shift = ((final_score - 50.0) / 50.0) * float(vol) * 0.65
    est_price = round(float(base_price) * float(np.exp(log_shift)), 2)
    return final_score, est_price


def _resolve_stock_element_v2(symbol: str, day_gan_el: str) -> tuple[str, str]:
    clean_sym = str(symbol or "").upper().strip()
    custom_map = st.session_state.setdefault("stock_custom_elements", {})
    if clean_sym in custom_map and custom_map[clean_sym] in ("木", "火", "土", "金", "水"):
        return custom_map[clean_sym], "手动指定五行"
    if clean_sym in STOCK_ELEMENT_DB:
        return STOCK_ELEMENT_DB[clean_sym], "内置五行库"
    return day_gan_el, f"出生日干五行({day_gan_el})"


def _get_ticker_private_namespace(symbol: str) -> dict[str, Any]:
    clean_sym = str(symbol or "").upper().strip()
    if not clean_sym:
        raise ValueError("个股独立推演必须提供非空股票代码")
    root = st.session_state.setdefault("per_ticker_core_store", {})
    if clean_sym not in root or not isinstance(root[clean_sym], dict):
        root[clean_sym] = {
            "namespace": f"ISOLATED_CORE::{clean_sym}",
            "engine_id": f"ENG_{clean_sym}",
        }
    return root[clean_sym]


def step1_resolve_individual_stock_fundamentals(
    symbol: str,
    custom_date: str = "",
    ref_dt: datetime | None = None,
) -> dict[str, Any]:
    clean_sym = str(symbol or "").upper().strip()
    if not clean_sym:
        raise ValueError("个股底层建档必须指定股票代码")
    now_dt = ref_dt or datetime.today()
    ns = _get_ticker_private_namespace(clean_sym)

    if custom_date.strip():
        b_dt, b_label = _parse_birthday_str(custom_date.strip(), clean_sym)
        b_src = "手动指定出生日"
    else:
        b_str, b_src = auto_find_company_birthday(clean_sym)
        b_dt, b_label = _parse_birthday_str(b_str, clean_sym)

    d_gan, d_zhi = _date_to_day_ganzhi(b_dt)
    gz_b_year = _effective_ganzhi_year(b_dt)
    b_y_gan, b_y_zhi = _year_ganzhi(gz_b_year)
    b_m_gan, b_m_zhi = _month_ganzhi(gz_b_year, b_dt.month)

    day_gan_el = STEM_EL[d_gan]
    stock_el, el_src = _resolve_stock_element_v2(clean_sym, day_gan_el)
    zhi_el = BR_EL[d_zhi]

    favored_el = next(k for k, v in GENERATES.items() if v == stock_el)
    ally_el = stock_el
    output_el = GENERATES[stock_el]
    wealth_el = OVERCOMES[stock_el]
    taboo_el = next(k for k, v in OVERCOMES.items() if v == stock_el)

    cohort_type = "存量标的" if clean_sym in STOCK_ELEMENT_DB or clean_sym in PRESET_STOCK_BIRTHDAYS else "新添加/新股标的"
    is_low_vol = stock_el == "土" or clean_sym in {"NG.L", "VUAG.L", "QQQ", "EQQQ.L"}
    vol_regime = "稳健低波" if is_low_vol else "高弹性波动"

    profile = {
        "namespace": ns["namespace"],
        "engine_id": ns["engine_id"],
        "symbol": clean_sym,
        "cohort_type": cohort_type,
        "vol_regime": vol_regime,
        "is_low_vol": is_low_vol,
        "birthday": b_dt.strftime("%Y-%m-%d"),
        "birthday_mode": f"{b_label}（{b_src}）",
        "birthday_source": b_src,
        "birth_year_ganzhi": f"{b_y_gan}{b_y_zhi}",
        "birth_month_ganzhi": f"{b_m_gan}{b_m_zhi}",
        "natal_branches": (b_y_zhi, b_m_zhi, d_zhi),
        "gan": d_gan,
        "zhi": d_zhi,
        "ganzhi": f"{d_gan}{d_zhi}",
        "element": stock_el,
        "element_source": el_src,
        "zhi_element": zhi_el,
        "favored_element": favored_el,
        "ally_element": ally_el,
        "output_element": output_el,
        "wealth_element": wealth_el,
        "taboo_element": taboo_el,
        "wuxing_positioning": f"属{stock_el}({el_src})·喜{favored_el}/{ally_el}·忌{taboo_el}",
        "resolved_at": now_dt.strftime("%H:%M:%S"),
    }
    ns["profile"] = profile
    return profile


def render_entry_exit_execution_chart(
    symbol: str,
    spot_price: float,
    m_data: dict[str, Any] | None = None,
    cols_data: list[dict[str, Any]] | None = None,
):
    now_dt = datetime.today()
    today_d = now_dt.date()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m_safe = m_data or {}
    rsi_val = float(m_safe.get("rsi", 50.0) or 50.0)
    natal = step1_resolve_individual_stock_fundamentals(symbol, ref_dt=now_dt)

    cols_list = cols_data or []
    put_walls = sorted([v for v in (_parse_float_clean(c.get("put_wall")) for c in cols_list) if v is not None and v < spot_price], reverse=True)
    call_walls = sorted([v for v in (_parse_float_clean(c.get("call_wall")) for c in cols_list) if v is not None and v > spot_price])
    em_minus_list = [v for v in (_parse_float_clean(c.get("em_minus")) for c in cols_list) if v is not None and v < spot_price]
    em_plus_list = [v for v in (_parse_float_clean(c.get("em_plus")) for c in cols_list) if v is not None and v > spot_price]

    raw_buy1_candidates = [v for v in [put_walls[0] if put_walls else None, em_minus_list[0] if em_minus_list else None] if v is not None]
    if raw_buy1_candidates:
        buy1_default = round(min(max(min(raw_buy1_candidates), spot_price * 0.91), spot_price * 0.975), 2)
    else:
        buy1_default = round(spot_price * 0.95, 2)

    if len(put_walls) >= 2 and put_walls[1] < buy1_default * 0.985:
        buy2_default = round(max(put_walls[1], spot_price * 0.85), 2)
    else:
        buy2_default = round(min(buy1_default * 0.945, spot_price * 0.90), 2)

    st.markdown("<div class='module-container' style='padding:10px 8px; margin-bottom:8px; border:2px solid #38bdf8;'>", unsafe_allow_html=True)
    hdr_col1, hdr_col2 = st.columns([3.5, 2.2])
    hdr_col1.markdown(
        f"<div class='card-header' style='color:#38bdf8; margin-bottom:2px;'>🎯 {symbol}[属{natal['element']}] 双引擎进出场时间窗 & 挂单/止盈执行图</div>"
        f"<div style='font-size:18px; color:#cbd5e1;'>五行根基：{natal['birthday']}（{natal['birth_year_ganzhi']}/{natal['birth_month_ganzhi']}/{natal['ganzhi']}）｜ 止盈1档严格按 <b>成交价 + $10.00 起步</b> · 止损按 <b>成交价 -10%</b></div>",
        unsafe_allow_html=True,
    )
    with hdr_col2:
        fill_anchor = st.number_input(
            f"{symbol} 计划/实际成交基准价 ($)",
            min_value=0.10,
            max_value=50000.0,
            value=float(buy1_default),
            step=0.50,
            format="%.2f",
            key=f"exec_fill_anchor_{symbol}_{round(spot_price, 2)}",
            help="默认锚定挂单1档价格；若已成交可输入实际成本价，止盈1档自动按成交价 +$10 起算",
        )

    buy1_px = round(float(fill_anchor), 2)
    buy2_px = round(min(float(buy2_default), buy1_px * 0.955), 2)
    tp1_px = round(buy1_px + 10.00, 2)

    step2_extra = max(8.00, round(spot_price * 0.035, 2))
    raw_tp2 = round(tp1_px + step2_extra, 2)
    upper_targets = [v for v in [call_walls[0] if call_walls else None, em_plus_list[0] if em_plus_list else None] if v is not None and v > tp1_px + 4.0]
    tp2_px = round(max(raw_tp2, min(upper_targets)), 2) if upper_targets else raw_tp2
    stop_loss_px = round(buy1_px * 0.90, 2)

    start_sun = today_d - timedelta(days=(today_d.weekday() + 1) % 7)
    suns_8w = tuple(start_sun + timedelta(days=7 * i) for i in range(-1, 9))
    prices_8w, flags_8w, _, _ = get_series(
        symbol,
        natal["element"],
        suns_8w,
        today_d,
        refresh_nonce=nonce,
        natal_branches=natal.get("natal_branches", ()),
        rsi_val=rsi_val,
    )
    if not prices_8w or len(prices_8w) != len(suns_8w):
        prices_8w = [spot_price for _ in suns_8w]
        flags_8w = [d <= today_d for d in suns_8w]

    fut_indices = [i for i, d in enumerate(suns_8w) if d >= today_d]
    if not fut_indices:
        fut_indices = list(range(len(suns_8w)))

    entry_idx = min(fut_indices, key=lambda i: prices_8w[i])
    after_entry = [i for i in fut_indices if i > entry_idx]
    exit_idx = max(after_entry, key=lambda i: prices_8w[i]) if after_entry else max(fut_indices, key=lambda i: prices_8w[i])

    entry_start_dt = max(today_d, suns_8w[entry_idx] - timedelta(days=4))
    entry_end_dt = suns_8w[entry_idx] + timedelta(days=5)
    entry_lunar = get_lunar(suns_8w[entry_idx], natal["element"])

    exit_start_dt = suns_8w[exit_idx] - timedelta(days=4)
    exit_end_dt = suns_8w[exit_idx] + timedelta(days=5)
    exit_lunar = get_lunar(suns_8w[exit_idx], natal["element"])

    fig_exec = go.Figure()
    fig_exec.add_vrect(
        x0=datetime.combine(entry_start_dt, datetime.min.time()),
        x1=datetime.combine(entry_end_dt, datetime.min.time()),
        fillcolor="rgba(34, 197, 94, 0.14)",
        line_width=1.2,
        line_dash="dot",
        line_color="#16a34a",
    )
    fig_exec.add_vrect(
        x0=datetime.combine(exit_start_dt, datetime.min.time()),
        x1=datetime.combine(exit_end_dt, datetime.min.time()),
        fillcolor="rgba(239, 68, 68, 0.12)",
        line_width=1.2,
        line_dash="dot",
        line_color="#dc2626",
    )

    entry_mid_dt = datetime.combine(entry_start_dt, datetime.min.time()) + (
        datetime.combine(entry_end_dt, datetime.min.time()) - datetime.combine(entry_start_dt, datetime.min.time())
    ) / 2
    exit_mid_dt = datetime.combine(exit_start_dt, datetime.min.time()) + (
        datetime.combine(exit_end_dt, datetime.min.time()) - datetime.combine(exit_start_dt, datetime.min.time())
    ) / 2

    fig_exec.add_annotation(
        x=entry_mid_dt, y=0.97, xref="x", yref="paper",
        text=f"🟢 进场窗 {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')} ({entry_lunar['gz']})",
        showarrow=False, xanchor="center", yanchor="top",
        font=dict(size=18, color="#14532d"),
        bgcolor="rgba(220, 252, 231, 0.95)", bordercolor="#16a34a", borderwidth=1, borderpad=4,
    )
    fig_exec.add_annotation(
        x=exit_mid_dt, y=0.97, xref="x", yref="paper",
        text=f"🔴 出场窗 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')} ({exit_lunar['gz']})",
        showarrow=False, xanchor="center", yanchor="top",
        font=dict(size=18, color="#7f1d1d"),
        bgcolor="rgba(254, 226, 226, 0.95)", bordercolor="#dc2626", borderwidth=1, borderpad=4,
    )

    x_dates = [datetime.combine(d, datetime.min.time()) for d in suns_8w]
    pos_cycle = ["top center", "bottom center"]
    for idx_pt, (xd_v, yp_v, fl_v) in enumerate(zip(x_dates, prices_8w, flags_8w)):
        fig_exec.add_trace(go.Scatter(
            x=[xd_v], y=[yp_v], mode="markers+text",
            name=f"{symbol}[属{natal['element']}] 五行推演轨迹", showlegend=False,
            text=[f"${yp_v:.1f}"], textposition=pos_cycle[idx_pt % 2],
            textfont=dict(size=20, color="#0f172a"),
            marker=dict(size=9.5, color=["#0284c7" if fl_v else "#475569"], line=dict(color="#ffffff", width=1.2)),
            hovertemplate=f"<b>{xd_v.strftime('%Y-%m-%d')}</b><br>推演参考: <b>${yp_v:.2f}</b><extra></extra>",
        ))

    fig_exec.add_trace(go.Scatter(
        x=x_dates, y=prices_8w, mode="lines",
        name=f"{symbol}[属{natal['element']}] 五行推演轨迹",
        line=dict(color="#64748b", width=2.2, dash="dashdot"), hoverinfo="skip",
    ))

    now_exact_dt = now_dt
    all_y_pts = list(prices_8w) + [tp2_px, tp1_px, spot_price, buy1_px, buy2_px, stop_loss_px]
    y_span_exec = max(max(all_y_pts) - min(all_y_pts), spot_price * 0.08)
    y_lo_exec = min(all_y_pts) - y_span_exec * 0.16
    y_hi_exec = max(all_y_pts) + y_span_exec * 0.18

    fig_exec.add_shape(
        type="line", x0=now_exact_dt, x1=now_exact_dt, y0=y_lo_exec, y1=y_hi_exec,
        line=dict(color="#0f172a", width=1.8, dash="solid"), layer="above",
    )
    fig_exec.add_annotation(
        x=now_exact_dt, y=y_hi_exec, text=f"▼ {today_d.strftime('%m/%d')}", showarrow=False, yshift=8,
        font=dict(size=18, color="#0f172a"), bgcolor="rgba(254, 240, 138, 0.95)", bordercolor="#eab308", borderwidth=1,
    )
    fig_exec.add_trace(go.Scatter(
        x=[now_exact_dt], y=[spot_price], mode="markers+text",
        name=f"现实股价 ({today_d.strftime('%m/%d')}): ${spot_price:.2f}",
        text=[f"现价 ${spot_price:.2f}"], textposition="bottom right",
        textfont=dict(size=20, color="#0f172a"),
        marker=dict(size=12.0, color="#ef4444", symbol="circle", line=dict(color="#0f172a", width=2)),
        hovertemplate=f"<b>现实股价 ({today_d.strftime('%Y-%m-%d')})</b><br>价格: <b>${spot_price:.2f}</b><extra></extra>",
    ))

    level_specs = [
        (tp2_px, "#7c3aed", "dash", f"🟣 止盈2档 TP2: ${tp2_px:.2f} (+${tp2_px - buy1_px:.2f})"),
        (tp1_px, "#16a34a", "solid", f"🟢 止盈1档 TP1: ${tp1_px:.2f} (+$10.00起)"),
        (spot_price, "#0f172a", "dot", f"⚫ 现价 Spot: ${spot_price:.2f}"),
        (buy1_px, "#0284c7", "solid", f"🔵 挂单1档 Buy1: ${buy1_px:.2f}"),
        (buy2_px, "#ea580c", "dash", f"🟠 挂单2档 Buy2: ${buy2_px:.2f}"),
        (stop_loss_px, "#dc2626", "dot", f"🛑 止损 -10%: ${stop_loss_px:.2f}"),
    ]

    for lvl_val, lvl_col, lvl_dash, lvl_txt in level_specs:
        fig_exec.add_shape(
            type="line", xref="paper", yref="y", x0=0.0, x1=1.0, y0=lvl_val, y1=lvl_val,
            line=dict(color=lvl_col, width=2.2 if lvl_dash == "solid" else 1.8, dash=lvl_dash),
        )
        fig_exec.add_annotation(
            xref="paper", yref="y", x=1.005, y=lvl_val, text=f" {lvl_txt} ",
            showarrow=False, xanchor="left", yanchor="middle",
            font=dict(size=19, color=lvl_col), bgcolor="rgba(255,255,255,0.96)",
        )

    fig_exec.update_layout(
        template="plotly_white", paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        height=480, margin=dict(l=12, r=430, t=52, b=34), showlegend=False,
        xaxis=dict(tickformat="%m/%d", dtick=7 * 24 * 3600 * 1000, gridcolor="#e2e8f0", tickfont=dict(size=18, color="#0f172a")),
        yaxis=dict(range=[y_lo_exec, y_hi_exec], title=f"{symbol} 挂单与止盈价 ($ USD)", title_font=dict(size=18, color="#0f172a"), tickfont=dict(size=18, color="#0f172a"), gridcolor="#e2e8f0", griddash="dash"),
    )
    st.plotly_chart(fig_exec, use_container_width=True)

    c_card1, c_card2, c_card3, c_card4, c_card5 = st.columns(5)
    c_card1.markdown(
        f"<div class='metric-box' style='border-color:#0284c7; background:#07193d;'>"
        f"<div class='metric-label' style='color:#38bdf8;'>🔵 挂单 1 档 (首批进场)</div>"
        f"<div class='metric-val' style='color:#fff; font-size:32px;'>${buy1_px:.2f}</div>"
        f"<div style='font-size:17px; color:#93c5fd;'>距现价 {((buy1_px - spot_price) / spot_price * 100):+.2f}% · 窗 {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card2.markdown(
        f"<div class='metric-box' style='border-color:#ea580c; background:#07193d;'>"
        f"<div class='metric-label' style='color:#fb923c;'>🟠 挂单 2 档 (极限低吸)</div>"
        f"<div class='metric-val' style='color:#fff; font-size:32px;'>${buy2_px:.2f}</div>"
        f"<div style='font-size:17px; color:#fdba74;'>距现价 {((buy2_px - spot_price) / spot_price * 100):+.2f}% · 破月深蹲接针</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card3.markdown(
        f"<div class='metric-box' style='border-color:#16a34a; background:#0b281c;'>"
        f"<div class='metric-label' style='color:#4ade80;'>🟢 止盈 1 档 (+$10起步)</div>"
        f"<div class='metric-val' style='color:#4ade80; font-size:32px;'>${tp1_px:.2f}</div>"
        f"<div style='font-size:17px; color:#bbf7d0;'>较成交 +$10.00 (+{(10.0 / buy1_px * 100):.1f}%)</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card4.markdown(
        f"<div class='metric-box' style='border-color:#7c3aed; background:#1e1035;'>"
        f"<div class='metric-label' style='color:#c084fc;'>🟣 止盈 2 档 (波段兑现)</div>"
        f"<div class='metric-val' style='color:#e9d5ff; font-size:32px;'>${tp2_px:.2f}</div>"
        f"<div style='font-size:17px; color:#d8b4fe;'>较成交 +${tp2_px - buy1_px:.2f} · 窗 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card5.markdown(
        f"<div class='metric-box' style='border-color:#dc2626; background:#2a0d14;'>"
        f"<div class='metric-label' style='color:#f87171;'>🛑 硬性止损 (-10%保护)</div>"
        f"<div class='metric-val' style='color:#fca5a5; font-size:32px;'>${stop_loss_px:.2f}</div>"
        f"<div style='font-size:17px; color:#fecaca;'>成交价下跌 10% 触发保护</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)


def _render_single_dual_calendar_panel(
    tk: str,
    sel: str,
    bym: str,
    panel_bounds: list[dict[str, Any]],
    panel_start_idx: int,
    all_suns: list[dt_mod.date],
    all_prices: list[float],
    all_flags: list[bool],
    y_bounds: tuple[float, float],
    show_top_tags: bool,
) -> plt.Figure | None:
    if not panel_bounds:
        return None

    p_start_dt = panel_bounds[0]["st"]
    p_end_dt = panel_bounds[-1]["nst"]

    sub_items = [
        (d_s, p_v, f_v)
        for d_s, p_v, f_v in zip(all_suns, all_prices, all_flags)
        if p_start_dt <= d_s < p_end_dt
    ]
    if not sub_items:
        return None

    sub_suns = [x[0] for x in sub_items]
    sub_prices = [x[1] for x in sub_items]
    sub_flags = [x[2] for x in sub_items]

    font_scale = 1.25 * 1.15
    thin_w = "normal"

    fig, ax = plt.subplots(figsize=(20, 9.8), dpi=150)
    top_pad = 0.86 if show_top_tags else 0.92
    plt.subplots_adjust(bottom=0.48, top=top_pad, left=0.14, right=0.98)

    xmin, xmax = mdates.date2num(p_start_dt), mdates.date2num(p_end_dt)
    ax.set_xlim(xmin, xmax)

    for loc_i, b in enumerate(panel_bounds):
        glob_i = panel_start_idx + loc_i
        if glob_i == 0:
            ax.axvspan(b["st"], b["nst"], color="#e9ecef", alpha=0.65)
        elif b["ym"] == bym:
            ax.axvspan(b["st"], b["nst"], color="#fff3b0", alpha=0.88)
        ax.axvline(b["st"], color="#212529", lw=1.5, alpha=0.85, zorder=4)
    ax.axvline(p_end_dt, color="#212529", lw=1.5, alpha=0.85, zorder=4)

    cd = p_start_dt
    while cd < p_end_dt:
        for tm, td, _, _, _ in TERMS:
            if (cd.month, cd.day) == (tm, td):
                ax.axvline(cd, color="#e03131", ls="--", lw=1.2, alpha=0.8, zorder=3)
        cd += dt_mod.timedelta(days=1)

    acts = [sub_suns[i] for i, f in enumerate(sub_flags) if f]
    actp = [sub_prices[i] for i, f in enumerate(sub_flags) if f]
    futs = ([acts[-1]] if acts else []) + [sub_suns[i] for i, f in enumerate(sub_flags) if not f]
    futp = [sub_prices[sub_suns.index(d)] for d in futs]

    if acts:
        ax.plot(acts, actp, color="#1864ab", lw=2.8, marker="o", ms=7.0, zorder=5)
    if len(futs) > 1:
        ax.plot(futs, futp, color="#d62728", lw=2.6, ls="--", marker="D", ms=6.0, zorder=5)

    for idx_pt, (dt_s, p_v, f_v) in enumerate(zip(sub_suns, sub_prices, sub_flags)):
        y_off = 9 if idx_pt % 2 == 0 else -16
        ax.annotate(
            f"${p_v}", (dt_s, p_v), xytext=(0, y_off), textcoords="offset points",
            ha="center", fontsize=8.3 * font_scale, fontweight=thin_w,
            color="#1864ab" if f_v else "#b30000",
        )

    ax.set_xticks(sub_suns)
    ax.set_xticklabels([str(d.day) for d in sub_suns], fontsize=9.8 * font_scale, fontweight=thin_w, color="#212529")
    ax.tick_params(axis="y", labelsize=9.8 * font_scale)
    for lbl_y in ax.get_yticklabels():
        lbl_y.set_fontweight(thin_w)

    ax.set_ylim(y_bounds[0], y_bounds[1])
    ax.set_ylabel(f"{tk} 股价 ($ USD)", fontsize=11 * font_scale, fontweight=thin_w)

    top_col_tags = {
        0: (f"▪ 过去1个月 ({panel_bounds[0]['ym']})", "#334155", "#f1f5f9"),
        1: (f"★ 本月 ({bym})", "#854d0e", "#fef9c3"),
        2: (f"● 蓝色线：{tk} 真实历史收盘线", "#1864ab", "#eff6ff"),
        3: (f"◆ 红色线：{tk}[属{sel}] 独立五行推演线", "#b91c1c", "#fef2f2"),
    }

    row_y = {"r1": -0.045, "r2": -0.105, "r3": -0.175, "r4": -0.245, "r5": -0.320, "r6": -0.395}
    bottom_edge_y = -0.435

    for loc_i, b in enumerate(panel_bounds):
        glob_i = panel_start_idx + loc_i
        cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
        ld = get_lunar(b["mid"], sel)
        if show_top_tags and glob_i in top_col_tags:
            t_txt, t_col, t_bg = top_col_tags[glob_i]
            ax.text(
                cx, 1.03, t_txt, transform=ax.get_xaxis_transform(),
                ha="center", va="bottom", fontsize=8.6 * font_scale, fontweight=thin_w, color=t_col,
                bbox=dict(boxstyle="round,pad=0.25", fc=t_bg, ec="#cbd5e1", lw=0.8), clip_on=False,
            )
        ax.plot([mdates.date2num(b["st"]), mdates.date2num(b["st"])], [0, bottom_edge_y], transform=ax.get_xaxis_transform(), color="#212529", lw=1.4, clip_on=False)
        ax.text(cx, row_y["r2"], b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.8 * font_scale, fontweight=thin_w, color="#1864ab")
        ax.text(cx, row_y["r3"], ld["r3"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.6 * font_scale, fontweight=thin_w, color="#5f3dc4")
        ax.text(
            cx, row_y["r4"], ld["r4"], transform=ax.get_xaxis_transform(), ha="center", va="center",
            fontsize=8.8 * font_scale, fontweight=thin_w, color="#ffffff" if ld["al"] else "#1e293b",
            bbox=dict(boxstyle="round,pad=0.26", fc="#c92a2a" if ld["al"] else "#e0f2fe", ec="none"),
        )
        ax.text(
            cx, row_y["r5"], ld["r5"], transform=ax.get_xaxis_transform(), ha="center", va="center",
            fontsize=8.8 * font_scale, fontweight=thin_w, color="#ffffff" if ld["al"] else "#2b8a3e",
            bbox=dict(boxstyle="round,pad=0.26", fc="#c92a2a" if ld["al"] else "#ebfbee", ec="none"),
        )
        ax.text(cx, row_y["r6"], ld["r6"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.7 * font_scale, fontweight=thin_w, color="#343a40")

    ax.plot([xmax, xmax], [0, bottom_edge_y], transform=ax.get_xaxis_transform(), color="#212529", lw=1.4, clip_on=False)
    for yp, txt, col in [
        (row_y["r1"], "1·新历周日▶", "#212529"),
        (row_y["r2"], "2·新历起讫▶", "#1864ab"),
        (row_y["r3"], "3·农历起讫▶", "#6741d9"),
        (row_y["r4"], "4·月令格局▶", "#0369a1"),
        (row_y["r5"], "5·干支节气▶", "#c92a2a"),
        (row_y["r6"], "6·操作节奏▶", "#2b8a3e"),
    ]:
        ax.text(xmin - 1.5, yp, txt, transform=ax.get_xaxis_transform(), ha="right", va="center", fontsize=8.8 * font_scale, fontweight=thin_w, color=col)
    for yl in [-0.075, -0.140, -0.210, -0.282, -0.358, bottom_edge_y]:
        ax.plot([xmin, xmax], [yl, yl], transform=ax.get_xaxis_transform(), color="#1864ab" if yl == -0.140 else "#adb5bd", lw=1.4 if yl == -0.140 else 0.8, clip_on=False)

    ax.grid(True, axis="y", ls="--", alpha=0.45)
    return fig


def _build_dual_calendar_aligned_figs(
    tk: str,
    sel: str,
    bym: str,
    nm: int = 12,
    refresh_nonce: int = 0,
    natal_branches: tuple[str, ...] = (),
    rsi_val: float = 50.0,
) -> tuple[list[plt.Figure], dict[str, str]]:
    _ensure_matplotlib_cjk_font()

    y, m = map(int, bym.split("-"))
    py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
    today = dt_mod.date.today()

    total_m = max(1, int(nm))
    bounds, suns = [], []
    cy, cm = py, pm
    for _ in range(total_m):
        ms = dt_mod.date(cy, cm, 1)
        ld = calendar.monthrange(cy, cm)[1]
        me = dt_mod.date(cy, cm, ld)
        nms = me + dt_mod.timedelta(days=1)
        ym_s = f"{cy:04d}-{cm:02d}"
        bounds.append({
            "ym": ym_s, "st": ms, "nst": nms,
            "r2": f"{cm:02d}/{cy} ({cm:02d}/01~{cm:02d}/{ld:02d})",
            "mid": dt_mod.date(cy, cm, 15),
        })
        cur = ms
        while cur <= me:
            if cur.weekday() == 6:
                suns.append(cur)
            cur += dt_mod.timedelta(days=1)
        cm = 1 if cm == 12 else cm + 1
        if cm == 1:
            cy += 1

    prices, flags, cp, vol = get_series(
        tk, sel, tuple(suns), today,
        refresh_nonce=refresh_nonce, natal_branches=natal_branches, rsi_val=rsi_val,
    )
    if prices is None or not suns:
        return [], {
            "badge": f"⚠️ [双历法推演] {tk}[属{sel}] 暂未取得行情数据",
            "color": "#facc15", "bg": "#28210a", "border": "#eab308",
            "detail": "请检查网络或切换标的。",
        }

    p_min, p_max = min(prices), max(prices)
    p_span = max(p_max - p_min, p_max * 0.06)
    y_bounds = (p_min - p_span * 0.16, p_max + p_span * 0.24)

    split_at = min(6, len(bounds))
    chunks = [(0, bounds[:split_at], True)]
    if len(bounds) > split_at:
        chunks.append((split_at, bounds[split_at:], False))

    figs: list[plt.Figure] = []
    for start_idx, b_chunk, show_tags in chunks:
        f_one = _render_single_dual_calendar_panel(
            tk=tk, sel=sel, bym=bym, panel_bounds=b_chunk, panel_start_idx=start_idx,
            all_suns=suns, all_prices=prices, all_flags=flags, y_bounds=y_bounds, show_top_tags=show_tags,
        )
        if f_one is not None:
            figs.append(f_one)

    cur_li = get_lunar(today, sel)
    trend_info = {
        "badge": f"🧭 [双历法精准对齐] {tk}[属{sel}] · {cur_li['r5']}",
        "color": "#f87171" if cur_li["al"] else "#4ade80",
        "bg": "#2a0d14" if cur_li["al"] else "#0b281c",
        "border": "#ef4444" if cur_li["al"] else "#22c55e",
        "detail": f"最新收盘 ${cp}（5年波幅 ±{vol*100:.1f}%）| 基准月 {bym} · {cur_li['r4']} · {cur_li['r6']}",
    }
    return figs, trend_info


def _build_12m_holiday_cycle_fig(
    symbol: str,
    stock_elem: str,
    spot_price: float,
    annual_vol: float = 0.35,
    natal_branches: tuple[str, ...] = (),
) -> go.Figure:
    now_dt = datetime.today()
    cy, cm = now_dt.year, now_dt.month

    month_season_cfg = {
        1: ("新年资金回流", "机构砸盘抽底", 66.0),
        2: ("春节/财报季尾声", "资金获利抛售", 64.0),
        3: ("三巫日", "年度税务抛售", 58.0),
        4: ("财报一季", "个股财报震荡", 68.0),
        5: ("阵亡将士纪念日/财报尾声", "机构财报调仓", 65.0),
        6: ("三巫日", "机构年度调仓", 62.0),
        7: ("独立日/财报二季", "个股财报波动", 67.0),
        8: ("夏季假期", "机构假期抛售", 56.0),
        9: ("劳动节回流", "月中砸盘抽底", 44.0),
        10: ("财报三季", "机构获利抛售", 74.0),
        11: ("感恩节假期", "机构资金调仓", 70.0),
        12: ("圣诞假期", "年底税务抛盘", 52.0),
    }

    elem_adj = {
        "火": {1: 4, 2: 5, 5: 6, 6: 7, 9: -8, 12: -5},
        "水": {1: 3, 10: 4, 11: 7, 12: 5, 6: -4},
        "金": {3: 4, 8: 5, 9: 6, 5: -4},
        "木": {2: 6, 3: 7, 4: 5, 8: -5},
        "土": {3: 4, 6: 5, 9: 4, 11: 5, 12: 3},
    }

    ordered_keys: list[tuple[int, int]] = []
    cycle_12m_rows: dict[tuple[int, int], tuple[str, str, str]] = {}
    x_idx: list[int] = []
    cycle_scores: list[float] = []
    holiday_idx_scores: list[float] = []
    est_prices: list[float] = []

    for idx_step in range(12):
        yr_i, mo_i = cy, cm
        key_ym = (yr_i, mo_i)
        ordered_keys.append(key_ym)
        x_idx.append(idx_step)

        hol_txt, flow_txt, base_season = month_season_cfg[mo_i]
        gz_y = _effective_ganzhi_year(datetime(yr_i, mo_i, 15))
        y_stem, y_br = _year_ganzhi(gz_y)
        m_stem, m_br = _month_ganzhi(gz_y, mo_i)
        month_label = f"{mo_i:02d}/{yr_i}({y_stem}{y_br}·{m_stem}{m_br})"
        cycle_12m_rows[key_ym] = (month_label, hol_txt, flow_txt)

        ym_key = f"{yr_i:04d}-{mo_i:02d}"
        m_items = [item for item in MASTER_CALENDAR if item[0] == ym_key]
        if m_items:
            avg_macro = float(np.mean([it[4] for it in m_items]))
            avg_store = float(np.mean([it[5] for it in m_items]))
            elem_joined = "".join([it[3] for it in m_items])
        else:
            avg_macro = float(MONTH_CFG[mo_i][2])
            avg_store = float(MONTH_CFG[mo_i][3])
            elem_joined = f"{STEM_EL[m_stem]}{BR_EL[m_br]}"

        bazi_sc, px_12m = calc_bazi_score_and_price(
            stock_elem=stock_elem, ym_str=ym_key, w_in_m=2, elem_str=elem_joined,
            macro_score=avg_macro, base_price=spot_price, vol=annual_vol,
            natal_branches=natal_branches, month_branch=m_br,
        )
        adj_val = elem_adj.get(stock_elem, {}).get(mo_i, 0)
        combined_12m = round(float(np.clip(bazi_sc * 0.65 + base_season * 0.35 + adj_val, 10.0, 98.0)), 1)

        cycle_scores.append(combined_12m)
        holiday_idx_scores.append(round(float(np.clip(base_season * 0.6 + avg_store * 0.4, 15.0, 98.0)), 1))
        est_prices.append(px_12m)

        cm += 1
        if cm > 12:
            cm = 1
            cy += 1

    s15 = 1.15
    fig_12m = go.Figure()
    fig_12m.add_trace(go.Scatter(
        x=x_idx, y=holiday_idx_scores, mode="lines+markers", name="假期与季节性节奏指数",
        line=dict(color="#0284c7", width=2.4, dash="dash"), marker=dict(size=7.5, color="#0284c7"),
    ))
    fig_12m.add_trace(go.Scatter(
        x=x_idx, y=cycle_scores, mode="lines+markers+text", name=f"{symbol} 12个月周期综合能量",
        text=[f"{v:.0f}" for v in cycle_scores], textposition="top center",
        textfont=dict(size=round(13 * s15, 1), color="#0f172a"),
        line=dict(color="#7c3aed", width=3.0), marker=dict(size=8.5, color="#7c3aed", line=dict(color="#ffffff", width=1.2)),
        hovertemplate=[
            f"<b>{cycle_12m_rows[k][0]}</b><br>{cycle_12m_rows[k][1]} · {cycle_12m_rows[k][2]}<br>"
            f"12月周期能量: <b>{sc:.1f}</b> | 季节参考价: <b>${px:.2f}</b><extra></extra>"
            for k, sc, px in zip(ordered_keys, cycle_scores, est_prices)
        ],
    ))

    n_m = max(1, len(ordered_keys))
    shapes_list = []
    annotations_list = []

    for i_m in range(n_m):
        x_sep = (i_m + 1.0) / n_m
        shapes_list.append(dict(
            type="line", xref="paper", yref="paper", x0=x_sep, x1=x_sep, y0=0.0, y1=1.0,
            line=dict(color="#cbd5e1", width=1.2, dash="dot"),
        ))

    band_defs = [
        (-0.24, -0.15, 0, "#f1f5f9", "#0f172a", True),
        (-0.33, -0.24, 1, "#ffffff", "#1e293b", False),
        (-0.42, -0.33, 2, "#f8fafc", "#334155", False),
    ]

    for y0_p, y1_p, field_idx, fill_c, txt_c, is_bold in band_defs:
        shapes_list.append(dict(
            type="rect", xref="paper", yref="paper", x0=0.0, x1=1.0, y0=y0_p, y1=y1_p,
            fillcolor=fill_c, line=dict(color="#cbd5e1", width=1),
        ))
        for i_m, k_m in enumerate(ordered_keys):
            x_center = (i_m + 0.5) / n_m
            x_sep = (i_m + 1.0) / n_m
            if i_m < n_m - 1:
                shapes_list.append(dict(
                    type="line", xref="paper", yref="paper", x0=x_sep, x1=x_sep, y0=y0_p, y1=y1_p,
                    line=dict(color="#cbd5e1", width=1),
                ))
            cell_txt = cycle_12m_rows[k_m][field_idx]
            annotations_list.append(dict(
                x=x_center, y=(y0_p + y1_p) / 2.0, xref="paper", yref="paper",
                text=f"<b>{cell_txt}</b>" if is_bold else cell_txt,
                showarrow=False, xanchor="center", yanchor="middle",
                font=dict(size=round(10.0 * s15, 1), color=txt_c),
            ))

    start_lbl, end_lbl = cycle_12m_rows[ordered_keys[0]][0], cycle_12m_rows[ordered_keys[-1]][0]
    fig_12m.update_layout(
        title=dict(
            text=f"【12个月周期与假期季节性走势】— {symbol}（{start_lbl} → {end_lbl} 自动滚动）",
            font=dict(size=round(16 * s15, 1), color="#0f172a"), y=0.96, x=0.01, xanchor="left", yanchor="top",
        ),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", font=dict(color="#0f172a"),
        height=505, margin=dict(l=12, r=12, t=92, b=180),
        shapes=shapes_list, annotations=annotations_list,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=round(13.5 * s15, 1), color="#0f172a")),
    )
    fig_12m.update_xaxes(tickmode="array", tickvals=[], ticktext=[], showticklabels=False, linecolor="#cbd5e1")
    fig_12m.update_yaxes(range=[0, 114], title="12M 周期指数 (0-100)", title_font=dict(size=round(14 * s15, 1), color="#334155"), tickfont=dict(size=round(14 * s15, 1), color="#0f172a"), gridcolor="#e2e8f0", griddash="dash")
    return fig_12m


def render_12m_cycle_block_above_options(
    symbol: str,
    m_data: dict[str, Any] | None = None,
    cdf: pd.DataFrame | None = None,
    pdf: pd.DataFrame | None = None,
    spot_price: float = 150.0,
    prev_spot: float | None = None,
):
    _ = (cdf, pdf, prev_spot)
    now_dt = datetime.today()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m_safe = m_data or {}
    auto_vol = float(m_safe.get("annual_vol", 0.35) or 0.35)
    rsi_val = float(m_safe.get("rsi", 50.0) or 50.0)

    natal = step1_resolve_individual_stock_fundamentals(symbol, ref_dt=now_dt)
    num_months = int(st.session_state.get("energy_num_months", 12))
    cur_ym_str = now_dt.strftime("%Y-%m")

    cols_top, _, _, _, _, _, _ = pull_and_filter_3d_1d_4exp(symbol, spot_price, n_future_exp=4, annual_vol=auto_vol)

    render_entry_exit_execution_chart(
        symbol=symbol, spot_price=spot_price, m_data=m_safe, cols_data=cols_top,
    )

    figs_4row, tr_info = _build_dual_calendar_aligned_figs(
        tk=natal["symbol"], sel=natal["element"], bym=cur_ym_str, nm=num_months,
        refresh_nonce=nonce, natal_branches=natal.get("natal_branches", ()), rsi_val=rsi_val,
    )

    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)
    opt_sig = _evaluate_option_expiration_signal(
        symbol=symbol, spot=spot_price, m_data=m_safe, cols_data=cols_top, earnings_info=er_info,
    )

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)

    st.markdown(
        f"<div style='background:{opt_sig['bg']}; border:1.5px solid {opt_sig['border']}; border-radius:8px; padding:8px 12px; margin-bottom:6px; font-size:20px; line-height:1.45; font-weight:400;'>"
        f"<span style='color:{opt_sig['color']}; font-weight:600; font-size:21px;'>{opt_sig['badge']}</span>"
        f"<span style='color:#e2e8f0; font-weight:400;'> ｜ {opt_sig['detail']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div style='background:{tr_info['bg']}; border:1.5px solid {tr_info['border']}; border-radius:8px; padding:8px 12px; margin-bottom:8px; font-size:20px; line-height:1.45; font-weight:400;'>"
        f"<span style='color:{tr_info['color']}; font-weight:600; font-size:21px;'>{tr_info['badge']}</span>"
        f"<span style='color:#e2e8f0; font-weight:400;'> ｜ {tr_info['detail']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    top_h1, top_h2 = st.columns([4.2, 2.2])
    top_h1.markdown(
        f"<div class='card-header' style='margin-bottom:4px;'>🧭 {symbol} 双历法精准对齐推演 ({natal['namespace']}) · 显示 {num_months} 个月（上下双图各6个月）</div>"
        f"<div style='font-size:20px; line-height:1.45; color:#cbd5e1; font-weight:400;'>"
        f"① 个股五行建档: <span style='font-weight:500;'>{natal['birthday_mode']} · 年月日柱 {natal['birth_year_ganzhi']}/{natal['birth_month_ganzhi']}/{natal['ganzhi']} · {natal['wuxing_positioning']}</span><br>"
        f"② 独立五行推演引擎: <span style='font-weight:500;'>5年季节与胜率 + 本命合冲生克 + RSI({rsi_val:.1f})修正</span> | 现价 <span style='font-weight:600;'>${spot_price:.2f}</span> / 自动年化波幅 <span style='font-weight:600;'>±{auto_vol*100:.1f}%</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    with top_h2:
        with st.expander("🗓️ 调节月数 · 校准出生日/五行", expanded=False):
            new_months = st.slider("推演月数（默认12个月）", min_value=2, max_value=14, value=num_months, step=1, key=f"mo_sld_{symbol}")
            new_bday = st.text_input("出生日期 (YYYY-MM-DD)", value=natal["birthday"], key=f"bday_in_{symbol}")
            el_choices = ["木", "火", "土", "金", "水"]
            cur_el_idx = el_choices.index(natal["element"]) if natal["element"] in el_choices else 1
            chosen_el = st.selectbox(f"{symbol} 个股五行属性", el_choices, index=cur_el_idx, key=f"el_sel_{symbol}")

            b_c1, b_c2 = st.columns(2)
            if b_c1.button("保存设置", key=f"bday_btn_{symbol}", use_container_width=True):
                st.session_state["energy_num_months"] = int(new_months)
                st.session_state["stock_birthdays"][symbol] = new_bday.strip()
                st.session_state["stock_birthday_sources"][symbol] = "手动校准出生日"
                st.session_state["stock_custom_elements"][symbol] = chosen_el
                disk_c = _load_birthday_cache()
                disk_c[symbol] = {"date": new_bday.strip(), "source": "手动校准出生日"}
                _save_birthday_cache(disk_c)
                reset_ticker_isolated_store(symbol)
                bump_calc_nonce()
                st.rerun()
            if b_c2.button("恢复默认", key=f"bday_auto_btn_{symbol}", use_container_width=True):
                st.session_state["energy_num_months"] = 12
                st.session_state["stock_custom_elements"].pop(symbol, None)
                auto_find_company_birthday(symbol, force_lookup=True)
                reset_ticker_isolated_store(symbol)
                bump_calc_nonce()
                st.rerun()

    for f_panel in figs_4row:
        st.pyplot(f_panel, use_container_width=True)
        plt.close(f_panel)

    fig_12m = _build_12m_holiday_cycle_fig(
        symbol=symbol, stock_elem=natal["element"], spot_price=spot_price,
        annual_vol=auto_vol, natal_branches=natal.get("natal_branches", ()),
    )
    st.plotly_chart(fig_12m, use_container_width=True)

    above_3d_1d_4exp_html, above_h = build_above_expiration_3d_1d_4exp_html(symbol, spot_price, annual_vol=auto_vol)
    st.components.v1.html(above_3d_1d_4exp_html, height=above_h, scrolling=False)

    far_html, far_h = build_custom_option_matrix_html(symbol, spot_price, annual_vol=auto_vol)
    st.markdown("<div style='margin-top:8px;'></div>", unsafe_allow_html=True)
    st.components.v1.html(far_html, height=far_h, scrolling=False)
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== TOP BAR & NAVIGATION ====================

step1_resolve_individual_stock_fundamentals(st.session_state.selected_ticker)

top_bar_html = (
    "<div class='top-bar'>"
    "<div class='brand-title'>CAPITAL QUANT v2</div>"
    "<div class='live-badge'>Auto-Sync 3m · "
    + datetime.now().strftime("%b %d, %Y %H:%M:%S")
    + " · 10D OI</div>"
    "</div>"
)
st.markdown(top_bar_html, unsafe_allow_html=True)

n1, n2, n3, n4 = st.columns([1.3, 1.3, 1.6, 2.2])
if n1.button("1. Market Watch", use_container_width=True):
    st.session_state.page = "Market Watch"
    st.rerun()
if n2.button("2. Stock Analysis", use_container_width=True):
    select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Stock Analysis")
    st.rerun()
if n3.button("3. Options Intelligence", use_container_width=True):
    select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Options Intelligence")
    st.rerun()
st.session_state.use_live_api = n4.toggle("启用行情接口", value=st.session_state.use_live_api)

st.markdown("<div style='border-bottom: 1px solid #1e3a8a; margin: 4px 0 6px 0;'></div>", unsafe_allow_html=True)


# ==================== PAGE 1: MARKET WATCH ====================
@st.fragment(run_every=180)
def render_native_market_watch():
    c1, c2, c3, c4, c5 = st.columns([1.6, 1.8, 1.4, 1.1, 1.2])
    c1.markdown("<div style='font-size:36px; font-weight:800; color:#f8fafc; line-height:1.2;'>Market Watch</div>", unsafe_allow_html=True)
    new_t = c2.text_input("Add", placeholder="新股票代码 (如 PLTR, BP.L)", label_visibility="collapsed").strip().upper()
    new_bday = c3.text_input("Bday", placeholder="出生日可选 YYYY-MM-DD", label_visibility="collapsed").strip()
    if c4.button("ADD TICKER", use_container_width=True) and new_t:
        if new_t not in st.session_state.tickers:
            p_res = select_ticker_with_natal_first(new_t, manual_bday=new_bday)
            st.success(f"已先完成个股五行定位并添加 {new_t}：{p_res['birthday']}（{p_res['ganzhi']}·{p_res['wuxing_positioning']}·{p_res['birthday_source']}）")
            st.rerun()
        else:
            st.warning("该代码已存在自选列表中！")
    if c5.button("MANUAL REFRESH", use_container_width=True):
        st.cache_data.clear()
        st.session_state["opt_persistent_cache"] = {}
        reset_ticker_isolated_store()
        bump_calc_nonce()
        st.rerun()

    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    rows = []
    gainers = 0
    losers = 0
    for sym in st.session_state.tickers:
        d = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
        er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
        next_er = er_info.get("next_date") or "—"
        chg = round(d["price"] - d["prev"], 2)
        pct = round((chg / d["prev"]) * 100, 2) if d["prev"] else 0.0
        if chg > 0:
            gainers += 1
        elif chg < 0:
            losers += 1
        rows.append({
            "sym": sym,
            "er": next_er,
            "src": d.get("src", ""),
            "price": d["price"],
            "prev": d["prev"],
            "chg": chg,
            "pct": pct,
            "ma20": d["ma20"],
            "ma50": d["ma50"],
            "ma200": d["ma200"],
            "pe": str(d["pe"]) if d["pe"] else "None",
            "hi": d["high52"],
            "lo": d["low52"],
            "rsi": d["rsi"],
        })

    headers = [
        "CODE", "财报日", "SRC", "TODAY", "PREV", "CHG", "% CHG",
        "MA20", "MA50", "MA200", "PE", "52W HI", "52W LO", "RSI (14)"
    ]
    th_html = "".join([f"<th>{h}</th>" for h in headers])

    tbody_parts = []
    for r in rows:
        chg_v = float(r["chg"])
        chg_color = "#4ade80" if chg_v > 0 else ("#f87171" if chg_v < 0 else "#ffffff")

        rsi_v = float(r["rsi"])
        if rsi_v >= 70:
            rsi_bg, rsi_fg = "#dc2626", "#ffffff"
        elif rsi_v <= 40:
            rsi_bg, rsi_fg = "#eab308", "#000000"
        else:
            rsi_bg, rsi_fg = "#16a34a", "#ffffff"

        src_color = "#4ade80" if r["src"] == "NQ" else ("#38bdf8" if r["src"] == "YH" else "#f87171")

        tr_html = (
            "<tr>"
            f"<td style='color:#60a5fa; font-size:20px;'>{r['sym']}</td>"
            f"<td style='color:#fb923c; font-size:18px;'>{r['er']}</td>"
            f"<td style='color:{src_color}; font-size:18px;'>{r['src']}</td>"
            f"<td style='color:#facc15; font-size:20px;'>{r['price']:.2f}</td>"
            f"<td style='font-size:19px;'>{r['prev']:.2f}</td>"
            f"<td style='color:{chg_color}; font-size:19px;'>{chg_v:+.2f}</td>"
            f"<td style='color:{chg_color}; font-size:19px;'>{r['pct']:+.2f}%</td>"
            f"<td style='font-size:19px;'>{r['ma20']:.2f}</td>"
            f"<td style='font-size:19px;'>{r['ma50']:.2f}</td>"
            f"<td style='font-size:19px;'>{r['ma200']:.2f}</td>"
            f"<td style='font-size:18px;'>{r['pe']}</td>"
            f"<td style='font-size:19px;'>{r['hi']:.2f}</td>"
            f"<td style='font-size:19px;'>{r['lo']:.2f}</td>"
            f"<td style='background:{rsi_bg}; color:{rsi_fg}; font-size:20px;'>{rsi_v:.1f}</td>"
            "</tr>"
        )
        tbody_parts.append(tr_html)

    table_html = (
        "<div class='mw-table-wrap'>"
        "<table class='mw-grid'>"
        f"<thead><tr>{th_html}</tr></thead>"
        f"<tbody>{''.join(tbody_parts)}</tbody>"
        "</table>"
        "</div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)

    pick_c1, pick_c2, pick_c3 = st.columns([2.2, 2.4, 2.4])
    cur_sym = st.session_state.selected_ticker
    cur_idx = st.session_state.tickers.index(cur_sym) if cur_sym in st.session_state.tickers else 0
    picked_target = pick_c1.selectbox(
        "选择标的分析",
        options=st.session_state.tickers,
        index=cur_idx,
        key="mw_pick_target_sym",
        label_visibility="collapsed",
    )
    if picked_target != cur_sym:
        st.session_state.selected_ticker = picked_target
        cur_sym = picked_target

    if pick_c2.button("OPEN COMPANY ANALYSIS (" + cur_sym + ") >", use_container_width=True):
        select_ticker_with_natal_first(cur_sym, target_page="Stock Analysis")
        st.rerun()
    if pick_c3.button("OPEN OPTIONS INTELLIGENCE (" + cur_sym + ") >", use_container_width=True):
        select_ticker_with_natal_first(cur_sym, target_page="Options Intelligence")
        st.rerun()

    st.markdown(
        "<div style='margin-top:6px; background:#061430; border:1px solid #2563eb; border-radius:6px; padding:8px 12px; font-size:24px; font-weight:700; text-align:center;'>"
        + str(len(st.session_state.tickers))
        + " 标的 | <span style='color:#4ade80;'>▲"
        + str(gainers)
        + "</span> | <span style='color:#f87171;'>▼"
        + str(losers)
        + "</span></div>",
        unsafe_allow_html=True,
    )


# ==================== PAGE 2: STOCK ANALYSIS ====================
@st.fragment(run_every=180)
def render_native_stock_analysis():
    sym = st.session_state.selected_ticker
    natal = step1_resolve_individual_stock_fundamentals(sym)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    spot = float(m["price"])
    prev = float(m["prev"])
    chg = round(spot - prev, 2)
    pct = round((chg / prev) * 100, 2) if prev else 0.0
    color_chg = "#4ade80" if chg >= 0 else "#f87171"

    er_txt = (
        f" · 📊财报: {er_info['next_date']} ({er_info['days_until']}天)"
        if er_info.get("next_date")
        else ""
    )
    h1, h2 = st.columns([3.7, 2.3])
    h1.markdown(
        f"<div style='font-size:34px; font-weight:700; color:#fff; line-height:1.25;'>"
        f"{sym} ({m['name']}) — <span style='color:{color_chg};'>${spot:.2f} ({chg:+.2f} / {pct:+.2f}%)</span>"
        f"<span style='font-size:20px; color:#fb923c; font-weight:600;'>{er_txt}</span>"
        f"<span style='font-size:19px; color:#93c5fd; font-weight:400;'> · [{natal['namespace']}] {natal['birthday']}·{natal['ganzhi']}·{natal['wuxing_positioning']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with h2:
        _render_ticker_step_controls(sym, key_prefix="sa_top_step")

    _render_quick_ticker_bar(sym, key_prefix="sa_qbar")

    render_12m_cycle_block_above_options(symbol=sym, m_data=m, spot_price=spot, prev_spot=prev)

    _, exp_cdf, exp_pdf = fetch_real_option_chain_for_date(sym, None, spot, refresh_nonce=nonce)
    _, raw_call_w, _, raw_put_w = extract_top3_walls(exp_cdf, exp_pdf, spot)
    call_w = _parse_float_clean(raw_call_w)
    put_w = _parse_float_clean(raw_put_w)

    periods = ["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]
    p_cols = st.columns(len(periods) + 2)
    for i, p_name in enumerate(periods):
        if p_cols[i].button(p_name, key="p_" + p_name, use_container_width=True):
            st.session_state.chart_period = p_name
            st.rerun()

    w_label = "多空墙: 开" if st.session_state.show_walls else "多空墙: 关"
    if p_cols[7].button(w_label, key="toggle_w_btn", use_container_width=True):
        st.session_state.show_walls = not st.session_state.show_walls
        st.rerun()
    if p_cols[8].button("刷新数据", key="sa_refresh_btn", use_container_width=True):
        st.cache_data.clear()
        st.session_state["opt_persistent_cache"] = {}
        reset_ticker_isolated_store(sym)
        bump_calc_nonce()
        st.rerun()

    ch_col, tbl_col = st.columns([3.8, 2.2])

    with ch_col:
        st.markdown("<div class='split-left-white'>", unsafe_allow_html=True)
        hdf = fetch_history_df(sym, st.session_state.chart_period, spot, refresh_nonce=nonce)
        fig = go.Figure()

        if hdf is None or hdf.empty or "Close" not in hdf.columns:
            hdf = pd.DataFrame({"Date": [datetime.today()], "Close": [spot]})

        if st.session_state.chart_period == "1日":
            x_vals = pd.to_datetime(hdf["Date"], errors="coerce")
            base_px = prev if prev > 0 else float(hdf["Close"].iloc[0])
            fig.add_trace(go.Scatter(
                x=x_vals, y=[base_px] * len(x_vals), mode="lines",
                line=dict(color="#64748b", width=1.5, dash="dot"), name="Prev", hoverinfo="skip"
            ))
            fig.add_trace(go.Scatter(
                x=x_vals, y=hdf["Close"], mode="lines",
                line=dict(color="#0284c7", width=2.6), name="Intraday"
            ))
            y_min_v = min(float(hdf["Close"].min()), base_px)
            y_max_v = max(float(hdf["Close"].max()), base_px)
        else:
            x_vals = pd.to_datetime(hdf["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
            fig.add_trace(go.Scatter(
                x=x_vals, y=hdf["Close"], mode="lines",
                line=dict(color="#0284c7", width=2.5, dash="dot"), name="Close"
            ))
            y_min_v = float(hdf["Close"].min())
            y_max_v = float(hdf["Close"].max())

        if st.session_state.show_walls and call_w is not None:
            fig.add_shape(
                type="line", xref="paper", yref="y", x0=0.0, x1=1.0, y0=call_w, y1=call_w,
                line=dict(dash="dash", color="#15803d", width=2.0),
            )
            fig.add_annotation(
                xref="paper", yref="y", x=0.99, y=call_w,
                text=f"Call Wall ${call_w:g}", showarrow=False, xanchor="right", yanchor="bottom",
                font=dict(color="#15803d", size=17), bgcolor="rgba(255,255,255,0.9)"
            )
            y_max_v = max(y_max_v, call_w)
        if st.session_state.show_walls and put_w is not None:
            fig.add_shape(
                type="line", xref="paper", yref="y", x0=0.0, x1=1.0, y0=put_w, y1=put_w,
                line=dict(dash="dash", color="#b91c1c", width=2.0),
            )
            fig.add_annotation(
                xref="paper", yref="y", x=0.99, y=put_w,
                text=f"Put Wall ${put_w:g}", showarrow=False, xanchor="right", yanchor="top",
                font=dict(color="#b91c1c", size=17), bgcolor="rgba(255,255,255,0.9)"
            )
            y_min_v = min(y_min_v, put_w)

        pad = (y_max_v - y_min_v) * 0.08 if y_max_v > y_min_v else max(spot * 0.05, 1.0)
        fig.update_layout(
            template="plotly_white",
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            height=615,
            margin=dict(l=8, r=12, t=26, b=28),
            showlegend=False,
            xaxis=dict(showgrid=True, gridcolor="#e2e8f0", tickfont=dict(size=17, color="#0f172a")),
            yaxis=dict(range=[y_min_v - pad, y_max_v + pad], side="right", showgrid=True, gridcolor="#e2e8f0", tickfont=dict(size=18, color="#0f172a")),
        )
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

    with tbl_col:
        st.markdown("<div class='split-right-blue'>", unsafe_allow_html=True)
        st.markdown(
            f"<div style='font-size:23px; font-weight:700; color:#93c5fd; margin-bottom:6px;'>百分比阶梯参考（现价 ${spot:.2f}）</div>",
            unsafe_allow_html=True,
        )
        pct_steps_asc = [20, 15, 12, 10, 8, 6, 0, -6, -8, -10, -12, -15, -20]
        ladder_rows_html = []
        for p_s in pct_steps_asc:
            lvl_p = round(spot * (1 + p_s / 100.0), 2)
            if p_s == 0:
                tag_str = "现价基准"
                row_cls = "ladder-base"
            elif p_s == -10:
                tag_str = "止损保护线"
                row_cls = "ladder-stop"
            elif p_s < 0:
                tag_str = "挂单/回撤参考"
                row_cls = ""
            else:
                tag_str = "分批止盈参考"
                row_cls = ""
            ladder_rows_html.append(
                f"<tr class='{row_cls}'>"
                f"<td>{p_s:+d}%</td>"
                f"<td>${lvl_p:.2f}</td>"
                f"<td style='font-size:18px; color:#cbd5e1;'>{tag_str}</td>"
                f"</tr>"
            )
        ladder_html = (
            "<table class='ladder-grid'>"
            "<thead><tr><th>档位</th><th>参考价位</th><th>用途说明</th></tr></thead>"
            f"<tbody>{''.join(ladder_rows_html)}</tbody>"
            "</table>"
        )
        st.markdown(ladder_html, unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.markdown(f"<div class='metric-box'><div class='metric-label'>RSI (14)</div><div class='metric-val'>{m['rsi']}</div></div>", unsafe_allow_html=True)
    m2.markdown(f"<div class='metric-box'><div class='metric-label'>MA20</div><div class='metric-val'>${m['ma20']}</div></div>", unsafe_allow_html=True)
    m3.markdown(f"<div class='metric-box'><div class='metric-label'>MA50</div><div class='metric-val'>${m['ma50']}</div></div>", unsafe_allow_html=True)
    m4.markdown(f"<div class='metric-box'><div class='metric-label'>MA200</div><div class='metric-val'>${m['ma200']}</div></div>", unsafe_allow_html=True)
    m5.markdown(f"<div class='metric-box'><div class='metric-label'>PE RATE</div><div class='metric-val'>{m['pe'] if m['pe'] else 'None'}</div></div>", unsafe_allow_html=True)
    m6.markdown(f"<div class='metric-box'><div class='metric-label'>MARKET CAP</div><div class='metric-val'>{m['mcap']}</div></div>", unsafe_allow_html=True)

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    nb1, nb2 = st.columns(2)
    if nb1.button("< BACK TO MARKET WATCH", key="sa_back_mw", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()
    if nb2.button("OPEN OPTIONS INTELLIGENCE >", key="sa_to_oi", use_container_width=True):
        select_ticker_with_natal_first(sym, target_page="Options Intelligence")
        st.rerun()


# ==================== PAGE 3: OPTIONS INTELLIGENCE ====================
@st.fragment(run_every=180)
def render_native_options_intelligence():
    sym = st.session_state.selected_ticker
    natal = step1_resolve_individual_stock_fundamentals(sym)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    spot = float(m["price"])
    ann_vol = float(m.get("annual_vol", 0.35) or 0.35)

    oh1, oh2 = st.columns([3.7, 2.3])
    er_sub = f" · 📊下次财报: {er_info['next_date']} ({er_info['days_until']}天)" if er_info.get("next_date") else ""
    oh1.markdown(
        f"<div style='font-size:34px; font-weight:700; color:#fff; line-height:1.25;'>"
        f"{sym} ({m['name']}) — Options Intelligence (Spot: ${spot:.2f})"
        f"<span style='font-size:20px; color:#fb923c; font-weight:600;'>{er_sub}</span>"
        f"<span style='font-size:19px; color:#93c5fd; font-weight:400;'> · [{natal['namespace']}] {natal['birthday']}·{natal['ganzhi']}·{natal['wuxing_positioning']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with oh2:
        _render_ticker_step_controls(sym, key_prefix="oi_top_step")

    _render_quick_ticker_bar(sym, key_prefix="oi_qbar")

    above_3d_1d_4exp_html, above_h = build_above_expiration_3d_1d_4exp_html(sym, spot, annual_vol=ann_vol)
    st.components.v1.html(above_3d_1d_4exp_html, height=above_h, scrolling=False)

    far_html, far_h = build_custom_option_matrix_html(sym, spot, annual_vol=ann_vol)
    st.markdown("<div style='margin-top:8px;'></div>", unsafe_allow_html=True)
    st.components.v1.html(far_html, height=far_h, scrolling=False)

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    ob1, ob2 = st.columns(2)
    if ob1.button("< BACK TO MARKET WATCH", key="oi_back_mw", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()
    if ob2.button("OPEN STOCK ANALYSIS >", key="oi_to_sa", use_container_width=True):
        select_ticker_with_natal_first(sym, target_page="Stock Analysis")
        st.rerun()


if st.session_state.page == "Market Watch":
    render_native_market_watch()
elif st.session_state.page == "Stock Analysis":
    render_native_stock_analysis()
else:
    render_native_options_intelligence()
