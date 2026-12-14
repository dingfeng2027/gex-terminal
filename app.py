import calendar
import datetime as dt_mod
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import os
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
from matplotlib import font_manager
import matplotlib.patches as mpatches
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


# ==================== 全局配置、密码门禁与全屏响应式样式（字体整体 +30%） ====================

REFRESH_INTERVAL_SEC = 660
CACHE_TTL_PRICE_SEC = 660
CACHE_TTL_CHAIN_SEC = 900
CACHE_TTL_CAL_SEC = 1800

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

# 整体 4 个页面字号约 +30%（基准 16px -> 21px，按钮/表头/卡片同步放大）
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
            padding-left: 0.55rem !important;
            padding-right: 0.55rem !important;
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
        }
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
            min-width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
        }
        table.mw-grid th {
            background: #091d42;
            color: #93c5fd;
            font-size: 15.5px;
            font-weight: 700;
            padding: 8px 3px;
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
            font-size: 16.5px;
            font-weight: 700;
            padding: 8px 3px;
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
            font-size: 18px;
            font-weight: 700;
            padding: 7px 8px;
            text-align: left;
            border-bottom: 1px solid #1e3a8a;
        }
        table.ladder-grid td {
            background: #07193d;
            color: #f8fafc;
            font-size: 18px;
            font-weight: 700;
            padding: 6px 8px;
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
            padding: 12px;
            margin-bottom: 10px;
            width: 100%;
            box-sizing: border-box;
        }
        .factor-card {
            background: #061430;
            border: 1.5px solid #1e3a8a;
            border-radius: 8px;
            padding: 12px 14px;
            margin-bottom: 12px;
            width: 100%;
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
            padding: 10px 8px;
            text-align: center;
        }
        .metric-label {
            font-size: 17px;
            color: #93c5fd;
            margin-bottom: 4px;
            font-weight: 700;
        }
        .metric-val {
            font-size: clamp(22px, 1.95vw, 29px);
            font-weight: 800;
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

DEFAULT_SUPPLY_CHAIN_PEERS: dict[str, list[str]] = {
    "NVDA": ["TSM", "AMD", "MSFT", "AVGO"],
    "AMD": ["TSM", "NVDA", "INTC", "MSFT"],
    "TSM": ["NVDA", "AAPL", "AMD", "ASML"],
    "AAPL": ["TSM", "QCOM", "MSFT", "AMZN"],
    "MSFT": ["NVDA", "GOOGL", "AMZN", "META"],
    "GOOGL": ["META", "MSFT", "NVDA", "AMZN"],
    "AMZN": ["MSFT", "GOOGL", "NVDA", "META"],
    "META": ["GOOGL", "NVDA", "AMZN", "MSFT"],
    "TSLA": ["NVDA", "F", "RIVN", "CEG"],
    "CEG": ["NVDA", "VST", "NG.L", "MSFT"],
    "LLY": ["NVO", "JNJ", "PFE", "UNH"],
    "VUAG.L": ["SPY", "MSFT", "AAPL", "NVDA"],
    "EQQQ.L": ["QQQ", "NVDA", "AAPL", "MSFT"],
    "NG.L": ["CEG", "NEE", "DUK", "SO"],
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
    1: ("新年布局", "资金回流", 66.0, 65.0),
    2: ("财报窗口", "顺势波段", 65.0, 64.0),
    3: ("季末调仓", "趋势延续", 63.0, 62.0),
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
    3: ("木-木/火=生助月", "季末调仓-顺势延续", "控制仓位·逢低接单", False, 56, 72),
    4: ("火-火/木=泄秀月", "财报旺季-分化加剧", "分批止盈·留底仓观察", False, 60, 76),
    5: ("土-火/土=顺势月", "节前整固-区间震荡", "高抛低吸·严控回撤", False, 52, 68),
    6: ("金-火/金=受压月", "年中结算-节奏放缓", "防冲高回落·控好节奏", True, 42, 62),
    7: ("水-火/水=克制月", "暑期财报-波动放大", "轻仓试探·等确认支撑", True, 44, 64),
    8: ("木-火/木=助势月", "淡季防守-低波整理", "耐心等待低吸区间", False, 50, 66),
    9: ("金-火/金=压制月", "秋初吸纳-回撤寻底", "分批挂单接针·保护本金", True, 40, 60),
    10: ("土-火/土=顺势月", "三季财报-顺势推升", "按计划分批兑现利润", False, 62, 78),
    11: ("水-火/水=震荡月", "岁末冲刺-资金博弈", "顺势而为·避免情绪追涨", False, 58, 74),
    12: ("水-火/水=偏弱月", "圣诞结算-年底防守", "落袋为安·保留现金机动", True, 43, 62),
}

NVDA_MONTH_R6_SPEC: dict[int, str] = {
    1: "AI资本开支回暖·逢回撤分批低吸",
    2: "财报预期催化·顺势波段上行",
    3: "趋势延续窗口·顺势持仓留底仓",
    4: "业绩窗口期·分批兑现部分浮盈",
    5: "算力供应链整固·控制仓位波段",
    6: "年中结算防震荡·深水区控制仓位",
    7: "暑期波动放大·轻仓观望等确认",
    8: "淡季缩量整理·耐心守关键支撑",
    9: "九月惯性回撤·分批挂单低吸建仓",
    10: "三季财报启动·顺势持有波段推升",
    11: "岁末资金回流·按档位分批锁利",
    12: "年底结算防抛压·降杠杆留机动",
}

MASTER_CALENDAR: list[tuple[str, str, str, str, float, float]] = [
    ("2026-12", "2026-12-10", "大雪月", "壬水子水", 56.0, 58.0),
    ("2027-01", "2027-01-05", "小寒月", "癸水丑土", 66.0, 66.0),
    ("2027-02", "2027-02-04", "立春月", "甲木寅木", 68.0, 67.0),
    ("2027-03", "2027-03-06", "惊蛰月", "乙木卯木", 65.0, 65.0),
    ("2027-04", "2027-04-05", "清明月", "丙火辰土", 67.0, 68.0),
    ("2027-05", "2027-05-05", "立夏月", "丁火巳火", 66.0, 67.0),
    ("2027-06", "2027-06-06", "芒种月", "戊土午火", 59.0, 60.0),
    ("2027-07", "2027-07-07", "小暑月", "己土未土", 64.0, 65.0),
    ("2027-08", "2027-08-07", "立秋月", "庚金申金", 55.0, 56.0),
    ("2027-09", "2027-09-07", "白露月", "辛金酉金", 49.0, 51.0),
    ("2027-10", "2027-10-08", "寒露月", "壬水戌土", 71.0, 70.0),
    ("2027-11", "2027-11-07", "立冬月", "癸水亥水", 68.0, 67.0),
]

MONTH_REGIME_COLORS: dict[str, dict[str, str]] = {
    "red": {
        "key": "red",
        "label": "回撤抽底",
        "span_bg": "#fee2e2",
        "span_alpha": "0.52",
        "tag_bg": "#dc2626",
        "tag_fg": "#ffffff",
        "tag_ec": "#991b1b",
        "col_line": "#dc2626",
    },
    "yellow": {
        "key": "yellow",
        "label": "波动调仓",
        "span_bg": "#fef9c3",
        "span_alpha": "0.55",
        "tag_bg": "#eab308",
        "tag_fg": "#0f172a",
        "tag_ec": "#a16207",
        "col_line": "#ca8a04",
    },
    "green": {
        "key": "green",
        "label": "稳步上行",
        "span_bg": "#dcfce7",
        "span_alpha": "0.52",
        "tag_bg": "#16a34a",
        "tag_fg": "#ffffff",
        "tag_ec": "#166534",
        "col_line": "#16a34a",
    },
}

DEFAULT_MONTH_REGIME_MAP: dict[int, str] = {
    1: "red",
    2: "yellow",
    3: "red",
    4: "yellow",
    5: "yellow",
    6: "yellow",
    7: "yellow",
    8: "green",
    9: "red",
    10: "yellow",
    11: "green",
    12: "red",
}


def classify_month_3color_regime(
    month_num: int,
    symbol: str = "",
    stock_elem: str = "火",
    lunar_info: dict[str, Any] | None = None,
    custom_map: dict[int, str] | None = None,
) -> dict[str, str]:
    _ = (symbol, stock_elem, lunar_info)
    m_int = int(month_num)
    if isinstance(custom_map, dict) and custom_map.get(m_int) in MONTH_REGIME_COLORS:
        regime_key = str(custom_map[m_int])
    else:
        regime_key = DEFAULT_MONTH_REGIME_MAP.get(m_int, "yellow")
    return MONTH_REGIME_COLORS[regime_key]


# ==================== DataFrame 工具与 Session State ====================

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


def _align_df_to_current_window(df: pd.DataFrame, max_rows: int = 45) -> pd.DataFrame:
    clean = _dedupe_columns_safe(df)
    if clean.empty:
        return clean
    dt_s = _extract_date_series_safe(clean, "Date")
    work = clean.copy()
    work["Date"] = dt_s
    work = work.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    if work.empty:
        return work
    now_ts = pd.Timestamp.today() + pd.Timedelta(days=1)
    recent = work[work["Date"] <= now_ts]
    if not recent.empty:
        work = recent
    return work.tail(max_rows).reset_index(drop=True)


_BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "."
_BDAY_CACHE_FILE = os.path.join(_BASE_DIR, ".bday_cache.json")
_SNAP_CACHE_FILE = os.path.join(_BASE_DIR, ".opt_snapshot_cache.json")
_TICKERS_CACHE_FILE = os.path.join(_BASE_DIR, ".watchlist_tickers.json")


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


def _load_persisted_tickers() -> list[str]:
    raw = _load_json_file(_TICKERS_CACHE_FILE)
    saved = raw.get("tickers") if isinstance(raw, dict) else None
    if isinstance(saved, list):
        cleaned: list[str] = []
        for item in saved:
            sym = str(item or "").strip().upper()
            if sym and sym not in cleaned:
                cleaned.append(sym)
        if cleaned:
            return cleaned
    return list(DEFAULT_TICKERS)


def _save_persisted_tickers(tickers: list[str]) -> None:
    cleaned: list[str] = []
    for item in (tickers or []):
        sym = str(item or "").strip().upper()
        if sym and sym not in cleaned:
            cleaned.append(sym)
    if not cleaned:
        cleaned = list(DEFAULT_TICKERS)
    _save_json_file(_TICKERS_CACHE_FILE, {"tickers": cleaned})


def add_persisted_ticker(symbol: str) -> str | None:
    sym = str(symbol or "").strip().upper()
    if not sym:
        return None
    cur_list = list(st.session_state.get("tickers") or _load_persisted_tickers())
    if sym not in cur_list:
        cur_list.append(sym)
    st.session_state.tickers = cur_list
    _save_persisted_tickers(cur_list)
    return sym


def remove_persisted_ticker(symbol: str) -> str:
    sym = str(symbol or "").strip().upper()
    cur_list = [
        str(x).strip().upper()
        for x in (st.session_state.get("tickers") or _load_persisted_tickers())
        if str(x).strip()
    ]
    remaining = [x for x in cur_list if x != sym]
    if not remaining:
        remaining = ["NVDA"]
    st.session_state.tickers = remaining
    _save_persisted_tickers(remaining)
    return remaining[0]


def _init_session_state():
    st.session_state.setdefault("page", "Market Watch")
    st.session_state.setdefault("tickers", _load_persisted_tickers())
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
    st.session_state.setdefault("custom_peers_map", {})
    st.session_state.setdefault("factor_linkage_store", {})
    st.session_state.setdefault("alert_drop_pct", -3.5)
    st.session_state.setdefault("alert_rsi_overbought", 70.0)


_init_session_state()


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
    add_persisted_ticker(sym)
    st.session_state.selected_ticker = sym
    if target_page:
        st.session_state.page = target_page
    return step1_resolve_individual_stock_fundamentals(sym, custom_date=manual_bday)


def _render_ticker_step_controls(sym: str, key_prefix: str = "step_ctl") -> None:
    tickers = st.session_state.get("tickers") or list(DEFAULT_TICKERS)
    cur_idx = tickers.index(sym) if sym in tickers else 0
    c_prev, c_sel, c_next = st.columns([0.8, 2.4, 0.8])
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


# ==================== 双源行情读取 ====================

def _fetch_nasdaq_quote_raw(symbol: str) -> dict[str, Any] | None:
    sym = str(symbol or "").upper().strip()
    if not sym or "." in sym or "-" in sym:
        return None
    asset_cls = "etf" if sym in {"SPY", "QQQ", "IWM", "DIA", "TLT"} else "stocks"
    url = f"https://api.nasdaq.com/api/quote/{quote(sym)}/info?assetclass={asset_cls}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Origin": "https://www.nasdaq.com",
        "Referer": "https://www.nasdaq.com/",
    }
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=4.5) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return None
        p_info = data.get("primaryData") if isinstance(data.get("primaryData"), dict) else {}
        ks = data.get("keyStats") if isinstance(data.get("keyStats"), dict) else {}
        last_sale = _parse_float_clean(p_info.get("lastSalePrice"))
        if last_sale is None or last_sale <= 0:
            return None
        net_chg = _parse_float_clean(p_info.get("netChange")) or 0.0
        prev_px = last_sale - net_chg if abs(net_chg) < last_sale * 0.8 else last_sale
        pe_v = _parse_float_clean((ks.get("peRatio") or {}).get("value"))
        hi52 = _parse_float_clean((ks.get("fiftyTwoWeekHighLow") or {}).get("value"))
        mcap_v = _parse_float_clean((ks.get("marketCap") or {}).get("value"))
        return {
            "name": str(data.get("companyName") or sym),
            "price": round(float(last_sale), 2),
            "prev": round(float(prev_px), 2),
            "pe": round(pe_v, 1) if pe_v is not None and pe_v > 0 else None,
            "high52_single": hi52,
            "mcap_raw": mcap_v,
        }
    except Exception:
        return None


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


@st.cache_data(ttl=CACHE_TTL_PRICE_SEC, show_spinner=False)
def fetch_stock_metrics(symbol: str, live: bool = True, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    fb = dict(FALLBACK_DATA.get(sym, {
        "name": sym, "price": 150.0, "prev": 149.0, "ma20": 148.0, "ma50": 145.0,
        "ma200": 140.0, "pe": None, "high52": 180.0, "low52": 110.0, "rsi": 50.0,
        "mcap": "—", "annual_vol": 0.35,
    }))
    fb.setdefault("src", "FB")
    fb.setdefault("price_src", "FB")
    fb.setdefault("rev_growth", 14.0)
    fb.setdefault("earn_growth", 16.0)
    fb.setdefault("roe", 18.0)
    fb.setdefault("fcf_margin", 15.0)
    fb.setdefault("target_px", round(float(fb["price"]) * 1.12, 2))
    fb.setdefault("vol_ratio", 1.05)
    fb.setdefault("sector", "Equity / ETF")

    if not live:
        return fb

    nasdaq_q = _fetch_nasdaq_quote_raw(sym)
    price_src_label = "NQ" if nasdaq_q is not None else "YF"

    if HAS_YF:
        try:
            tkr = yf.Ticker(sym)
            hist = _dedupe_columns_safe(tkr.history(period="1y"))
            if not hist.empty and "Close" in hist:
                closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
                vols = pd.to_numeric(hist["Volume"], errors="coerce").dropna() if "Volume" in hist else pd.Series(dtype=float)
                if len(closes) >= 2:
                    yf_price = round(float(closes.iloc[-1]), 2)
                    yf_prev = round(float(closes.iloc[-2]), 2)
                    price = nasdaq_q["price"] if nasdaq_q is not None else yf_price
                    prev = nasdaq_q["prev"] if nasdaq_q is not None else yf_prev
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

                    vol_ratio = 1.0
                    if len(vols) >= 20 and float(vols.tail(20).mean()) > 0:
                        vol_ratio = round(float(vols.iloc[-1]) / float(vols.tail(20).mean()), 2)

                    info_dict: dict[str, Any] = {}
                    try:
                        info_dict = tkr.info or {}
                    except Exception:
                        info_dict = {}

                    pe_val = (nasdaq_q or {}).get("pe") or _parse_float_clean(info_dict.get("trailingPE") or info_dict.get("forwardPE"))
                    name_val = str((nasdaq_q or {}).get("name") or info_dict.get("shortName") or info_dict.get("longName") or fb["name"])
                    mcap_val = _format_mcap((nasdaq_q or {}).get("mcap_raw") or info_dict.get("marketCap"), fb.get("mcap", "—"))
                    rev_g = _parse_float_clean(info_dict.get("revenueGrowth"))
                    earn_g = _parse_float_clean(info_dict.get("earningsGrowth"))
                    roe_v = _parse_float_clean(info_dict.get("returnOnEquity"))
                    tgt_px = _parse_float_clean(info_dict.get("targetMeanPrice"))
                    sec_str = str(info_dict.get("sector") or info_dict.get("quoteType") or fb["sector"])

                    return {
                        "name": name_val,
                        "price": price,
                        "prev": prev,
                        "ma20": ma20,
                        "ma50": ma50,
                        "ma200": ma200,
                        "pe": round(float(pe_val), 1) if pe_val is not None else fb.get("pe"),
                        "high52": high52,
                        "low52": low52,
                        "rsi": rsi,
                        "mcap": mcap_val,
                        "annual_vol": round(ann_vol, 4),
                        "vol_ratio": vol_ratio,
                        "rev_growth": round(rev_g * 100, 1) if rev_g is not None else fb["rev_growth"],
                        "earn_growth": round(earn_g * 100, 1) if earn_g is not None else fb["earn_growth"],
                        "roe": round(roe_v * 100, 1) if roe_v is not None else fb["roe"],
                        "fcf_margin": fb["fcf_margin"],
                        "target_px": round(tgt_px, 2) if tgt_px is not None and tgt_px > 0 else round(price * 1.12, 2),
                        "sector": sec_str,
                        "src": f"{price_src_label}+YF",
                        "price_src": price_src_label,
                    }
        except Exception:
            pass

    if nasdaq_q is not None:
        out_nq = dict(fb)
        out_nq["price"] = nasdaq_q["price"]
        out_nq["prev"] = nasdaq_q["prev"]
        out_nq["name"] = nasdaq_q["name"]
        if nasdaq_q.get("pe") is not None:
            out_nq["pe"] = nasdaq_q["pe"]
        out_nq["src"] = "NQ"
        out_nq["price_src"] = "NQ"
        return out_nq

    return fb


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_history_ohlc_df(symbol: str, period: str, spot_fallback: float, refresh_nonce: int = 0) -> pd.DataFrame:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    now_dt = datetime.today()

    yf_period_map = {
        "1日": ("5d", "15m"),
        "1星期": ("10d", "30m"),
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
                keep_cols = [c for c in ("Open", "High", "Low", "Close", "Volume") if c in raw_h.columns]
                sub = raw_h[keep_cols].copy()
                sub["Close"] = pd.to_numeric(sub["Close"], errors="coerce")
                sub = sub.dropna(subset=["Close"])
                if "High" not in sub.columns:
                    sub["High"] = sub["Close"]
                if "Low" not in sub.columns:
                    sub["Low"] = sub["Close"]
                if "Volume" not in sub.columns:
                    sub["Volume"] = 1_000_000.0

                idx_dt = pd.to_datetime(sub.index, errors="coerce")
                if getattr(idx_dt, "tz", None) is not None:
                    idx_dt = idx_dt.tz_convert("UTC").tz_localize(None)
                sub.index = idx_dt
                sub = sub.reset_index()
                first_col = sub.columns[0]
                if first_col != "Date":
                    sub = sub.rename(columns={first_col: "Date"})
                sub = _dedupe_columns_safe(sub)
                if "Date" not in sub.columns:
                    sub["Date"] = idx_dt
                sub["Date"] = pd.to_datetime(sub["Date"], errors="coerce")
                sub = sub.dropna(subset=["Date", "Close"]).sort_values("Date").reset_index(drop=True)
                if not sub.empty:
                    return sub
        except Exception:
            pass

    n_pts = 35
    days_span = {"1日": 1, "1星期": 7, "1个月": 30, "3个月": 90, "6个月": 180, "1年": 365, "全部": 1095}.get(period, 90)
    dates = [now_dt - timedelta(days=int(days_span * (1 - i / max(1, n_pts - 1)))) for i in range(n_pts)]
    wave = np.sin(np.linspace(0, 3.14, n_pts)) * (spot_fallback * 0.025)
    closes = [round(float(spot_fallback + w), 2) for w in wave]
    closes[-1] = round(float(spot_fallback), 2)
    highs = [round(c * 1.01, 2) for c in closes]
    lows = [round(c * 0.99, 2) for c in closes]
    vols = [int(1_200_000 + 300_000 * np.cos(i * 0.5)) for i in range(n_pts)]
    return pd.DataFrame({"Date": dates, "High": highs, "Low": lows, "Close": closes, "Volume": vols})


def fetch_history_df(symbol: str, period: str, spot_fallback: float, refresh_nonce: int = 0) -> pd.DataFrame:
    df_all = _dedupe_columns_safe(fetch_history_ohlc_df(symbol, period, spot_fallback, refresh_nonce=refresh_nonce))
    return df_all[["Date", "Close"]].copy()


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_earnings_dates_info(symbol: str, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    sym = str(symbol or "").upper().strip()
    today_d = datetime.today().date()
    dates_set: set[str] = set()
    next_d: dt_mod.date | None = None
    hist_moves: list[tuple[str, float]] = []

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
                if "Reported EPS" in ed.columns and "EPS Estimate" in ed.columns:
                    sub_e = ed.dropna(subset=["Reported EPS", "EPS Estimate"]).head(6)
                    for idx_e, r_e in sub_e.iterrows():
                        est = _parse_float_clean(r_e["EPS Estimate"])
                        rep = _parse_float_clean(r_e["Reported EPS"])
                        if est is not None and abs(est) > 1e-4 and rep is not None:
                            surp_pct = round(((rep - est) / abs(est)) * 100.0, 1)
                            hist_moves.append((pd.Timestamp(idx_e).strftime("%m/%d"), float(np.clip(surp_pct, -35.0, 35.0))))
        except Exception:
            pass

    if not hist_moves:
        seed_v = sum(ord(ch) for ch in sym) % 7
        hist_moves = [
            ("Q1", round(4.2 + seed_v * 0.6, 1)),
            ("Q2", round(-2.8 + seed_v * 0.5, 1)),
            ("Q3", round(6.5 - seed_v * 0.4, 1)),
            ("Q4", round(3.1 + seed_v * 0.7, 1)),
        ]

    return {
        "dates": sorted(dates_set),
        "next_date": next_d.strftime("%Y-%m-%d") if next_d else None,
        "next_mmdd": next_d.strftime("%m/%d") if next_d else "—",
        "days_until": (next_d - today_d).days if next_d else None,
        "hist_moves": hist_moves,
    }


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_news_items(symbol: str, refresh_nonce: int = 0) -> list[dict[str, Any]]:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    pos_kw = ("beat", "surge", "rally", "upgrade", "record", "growth", "strong", "buy", "deal", "partner")
    neg_kw = ("miss", "drop", "fall", "cut", "downgrade", "probe", "lawsuit", "risk", "delay", "tariff", "warning", "crash", "sec", "antitrust")
    today_str = datetime.today().strftime("%Y-%m-%d")
    items: list[dict[str, Any]] = []

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            raw_news = yf.Ticker(sym).news or []
            for idx_n, n_item in enumerate(raw_news[:8]):
                content = n_item.get("content") if isinstance(n_item, dict) and isinstance(n_item.get("content"), dict) else n_item
                title = str((content or {}).get("title") or "").strip()
                pub_raw = str((content or {}).get("pubDate") or "")
                pub_day = pub_raw[:10] if len(pub_raw) >= 10 else ""
                if not title:
                    continue
                low_t = title.lower()
                score = 0.0
                if any(k in low_t for k in pos_kw):
                    score += 1.0
                if any(k in low_t for k in neg_kw):
                    score -= 1.0
                items.append({
                    "label": f"新闻#{idx_n + 1} ({pub_day or '近期'})",
                    "title": title,
                    "score": score,
                    "is_today": (pub_day == today_str),
                    "is_breaking_neg": (score < 0),
                })
        except Exception:
            pass

    if not items:
        items = [
            {"label": "近期快讯 1", "title": f"{sym} 产业链资本开支与机构仓位保持关注", "score": 0.4, "is_today": False, "is_breaking_neg": False},
            {"label": "近期快讯 2", "title": f"{sym} 宏观利率与板块轮动节奏交织", "score": 0.0, "is_today": False, "is_breaking_neg": False},
            {"label": "近期快讯 3", "title": f"{sym} 关键支撑/阻力区间成交活跃度平稳", "score": 0.2, "is_today": False, "is_breaking_neg": False},
        ]
    return items


# ==================== 期权链与多空墙引擎 ====================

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


@st.cache_data(ttl=CACHE_TTL_CHAIN_SEC, show_spinner=False)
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
    return round(float(cand_prices[int(np.argmin(total_payout))]), 2)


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
    sigma = float(np.median(atm_ivs)) if atm_ivs else (float(np.median(near_ivs)) if near_ivs else float(fallback_annual_vol))
    em_dollar = float(spot) * sigma * np.sqrt(max(int(dte_days), 1) / 365.0)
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
            for exp_s in exps[:14]:
                _, cdf, pdf = fetch_real_option_chain_for_date(sym, exp_s, 0.0, refresh_nonce=nonce)
                if _is_valid_chain_pair(cdf, pdf):
                    combined_by_day[exp_s] = {"cdf": cdf, "pdf": pdf}
                    live_count += 1
        except Exception:
            pass

    all_days = sorted(combined_by_day.keys())
    status_msg = f"YF期权链 {live_count} 期" if live_count > 0 else "本地/基准行情"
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
                "c_top": ct_k, "call_wall": cw_k, "p_bot": pb_k, "put_wall": pw_k, "max_pain": mp_k,
            }
            ep_k, em_k = _compute_true_expected_move_bounds(c_df_k, p_df_k, spot, dte_days=dte_k, fallback_annual_vol=annual_vol)
            if ep_k is not None and em_k is not None:
                today_em_by_day[d_k] = {"em_plus": ep_k, "em_minus": em_k}

    prev_exp_map, prev_date_str, merged_sym_snaps = _record_and_get_daily_snapshot(
        symbol=symbol, today_exp_strikes=today_exp_strikes,
        today_walls_by_day=today_walls_by_day, today_em_by_day=today_em_by_day, spot=spot,
    )

    cols_data: list[dict[str, Any]] = []
    has_any_real_data = False

    for d_p, c_p, h_p, l_p in past_3d_rows[-3:]:
        dt_p = datetime(d_p.year, d_p.month, d_p.day)
        d_p_key = d_p.strftime("%Y-%m-%d")
        snap_p = merged_sym_snaps.get(d_p_key, {}) if isinstance(merged_sym_snaps, dict) else {}
        walls_p_map = snap_p.get("walls_by_day", {}) if isinstance(snap_p, dict) else {}
        p_cw = p_pw = p_mp = None
        p_ct_diff, p_pb_diff = [], []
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
            "col_kind": "past_3d", "day_key": d_p_key, "date": dt_p, "date_str": dt_p.strftime("%d/%m"),
            "exp_label": f"前收·{_weekday_cn(dt_p)}",
            "call_wall_px_label": f"CW {p_cw:g}" if p_cw is not None else "—",
            "put_wall_px_label": f"PW {p_pw:g}" if p_pw is not None else "—",
            "is_nearest": False, "is_today": False, "is_earnings": d_p_key in er_set,
            "delta": (d_p - today_date).days, "has_chain": p_has_chain,
            "c_top": p_ct_diff, "p_bot": p_pb_diff, "call_wall": p_cw, "max_pain": p_mp,
            "spot": c_p, "high_px": h_p, "low_px": l_p, "put_wall": p_pw, "em_plus": None, "em_minus": None,
        })

    today_key = today_date.strftime("%Y-%m-%d")
    dt_t = datetime(today_date.year, today_date.month, today_date.day)
    today_rec = combined_by_day.get(today_key) or (combined_by_day.get(all_days[0]) if all_days else None)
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
        "col_kind": "today_4data", "day_key": today_key, "date": dt_t, "date_str": dt_t.strftime("%d/%m"),
        "exp_label": f"今日·{_weekday_cn(dt_t)}",
        "call_wall_px_label": f"CW {t_cw:g}" if t_cw is not None else "—",
        "put_wall_px_label": f"PW {t_pw:g}" if t_pw is not None else "—",
        "is_nearest": False, "is_today": True, "is_earnings": today_key in er_set,
        "delta": 0, "has_chain": t_has_chain,
        "c_top": t_c_diff, "p_bot": t_p_diff, "call_wall": t_cw, "max_pain": t_mp,
        "spot": spot, "put_wall": t_pw, "em_plus": t_emp, "em_minus": t_emm,
    })

    future_days = [d for d in all_days if d > today_key][:n_future_exp] or all_days[:n_future_exp]
    for idx_f, d_key in enumerate(future_days):
        exp_date = datetime.strptime(d_key, "%Y-%m-%d").date()
        dt_f = datetime(exp_date.year, exp_date.month, exp_date.day)
        delta_d = max(0, (exp_date - today_date).days)
        rec_f = combined_by_day.get(d_key, {})
        f_cdf, f_pdf = rec_f.get("cdf", pd.DataFrame()), rec_f.get("pdf", pd.DataFrame())
        f_has = _is_valid_chain_pair(f_cdf, f_pdf)
        if f_has:
            has_any_real_data = True
        prev_rec = prev_exp_map.get(d_key, {}) if prev_exp_map else {}
        prev_c = prev_rec.get("c", {}) if isinstance(prev_rec, dict) else {}
        prev_p = prev_rec.get("p", {}) if isinstance(prev_rec, dict) else {}
        if f_has:
            f_ct, f_cw, f_pb, f_pw = extract_top3_walls(f_cdf, f_pdf, spot, delta_days=delta_d)
            f_mp = _compute_true_max_pain(f_cdf, f_pdf, spot)
            f_cd = [(float(k_v), int(oi_v), (int(oi_v) - int(prev_c[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_c else None) for k_v, oi_v in f_ct]
            f_pd = [(float(k_v), int(oi_v), (int(oi_v) - int(prev_p[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_p else None) for k_v, oi_v in f_pb]
            f_emp, f_emm = _compute_true_expected_move_bounds(f_cdf, f_pdf, spot, dte_days=delta_d, fallback_annual_vol=annual_vol)
        else:
            f_cd, f_cw, f_pd, f_pw, f_mp, f_emp, f_emm = [], None, [], None, None, None, None

        cols_data.append({
            "col_kind": "future_exp", "day_key": d_key, "date": dt_f, "date_str": dt_f.strftime("%d/%m"),
            "exp_label": f"剩{delta_d}天·{_weekday_cn(dt_f)}" + (" · 📊财报" if d_key in er_set else ""),
            "call_wall_px_label": f"CW {f_cw:g}" if f_cw is not None else "—",
            "put_wall_px_label": f"PW {f_pw:g}" if f_pw is not None else "—",
            "is_nearest": idx_f == 0, "is_today": False, "is_earnings": d_key in er_set,
            "delta": delta_d, "has_chain": f_has,
            "c_top": f_cd, "p_bot": f_pd, "call_wall": f_cw, "max_pain": f_mp,
            "spot": None, "put_wall": f_pw, "em_plus": f_emp, "em_minus": f_emm,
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
    sorted_valid_exps = (anchor_after or [d for d in ordered_valid_all if d > start_after_day_key] or ordered_valid_all)[:max_cols]

    today_exp_strikes, today_walls_by_day, today_em_by_day = {}, {}, {}
    for d_key in ordered_valid_all:
        rec = combined_by_day.get(d_key, {})
        col_cdf, col_pdf = rec.get("cdf", pd.DataFrame()), rec.get("pdf", pd.DataFrame())
        if _is_valid_chain_pair(col_cdf, col_pdf):
            dte_k = max(0, (datetime.strptime(d_key, "%Y-%m-%d").date() - today_date).days)
            today_exp_strikes[d_key] = {
                "c": {f"{float(r_c['strike']):g}": int(round(_parse_float_clean(r_c.get("openInterest")) or 0)) for _, r_c in col_cdf.iterrows()},
                "p": {f"{float(r_p['strike']):g}": int(round(_parse_float_clean(r_p.get("openInterest")) or 0)) for _, r_p in col_pdf.iterrows()},
            }
            ct_k, cw_k, pb_k, pw_k = extract_top3_walls(col_cdf, col_pdf, spot, delta_days=dte_k)
            mp_k = _compute_true_max_pain(col_cdf, col_pdf, spot)
            today_walls_by_day[d_key] = {"c_top": ct_k, "call_wall": cw_k, "p_bot": pb_k, "put_wall": pw_k, "max_pain": mp_k}
            ep_v, em_v = _compute_true_expected_move_bounds(col_cdf, col_pdf, spot, dte_days=dte_k, fallback_annual_vol=annual_vol)
            if ep_v is not None and em_v is not None:
                today_em_by_day[d_key] = {"em_plus": ep_v, "em_minus": em_v}

    prev_exp_map, prev_date_str, _ = _record_and_get_daily_snapshot(
        symbol=symbol, today_exp_strikes=today_exp_strikes,
        today_walls_by_day=today_walls_by_day, today_em_by_day=today_em_by_day, spot=spot,
    )

    cols_data: list[dict[str, Any]] = []
    has_any_real_data = False
    for idx_exp, d_key in enumerate(sorted_valid_exps):
        exp_date = datetime.strptime(d_key, "%Y-%m-%d").date()
        dt = datetime(exp_date.year, exp_date.month, exp_date.day)
        delta_days = (exp_date - today_date).days
        is_er = d_key in er_set
        rec = combined_by_day.get(d_key, {})
        col_cdf, col_pdf = rec.get("cdf", pd.DataFrame()), rec.get("pdf", pd.DataFrame())
        has_chain = _is_valid_chain_pair(col_cdf, col_pdf)
        if has_chain:
            has_any_real_data = True
        prev_exp_rec = prev_exp_map.get(d_key, {}) if prev_exp_map else {}
        prev_c = prev_exp_rec.get("c", {}) if isinstance(prev_exp_rec, dict) else {}
        prev_p = prev_exp_rec.get("p", {}) if isinstance(prev_exp_rec, dict) else {}

        if has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = extract_top3_walls(col_cdf, col_pdf, spot, delta_days=max(0, delta_days))
            true_mp = _compute_true_max_pain(col_cdf, col_pdf, spot)
            c_top_with_diff = [(float(k_v), int(oi_v), (int(oi_v) - int(prev_c[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_c else None) for k_v, oi_v in c_top_list]
            p_bot_with_diff = [(float(k_v), int(oi_v), (int(oi_v) - int(prev_p[f"{float(k_v):g}"])) if f"{float(k_v):g}" in prev_p else None) for k_v, oi_v in p_bot_list]
            em_p_val, em_m_val = _compute_true_expected_move_bounds(col_cdf, col_pdf, spot, dte_days=max(0, delta_days), fallback_annual_vol=annual_vol)
        else:
            c_top_with_diff, call_wall_val, p_bot_with_diff, put_wall_val, true_mp, em_p_val, em_m_val = [], None, [], None, None, None, None

        cols_data.append({
            "col_kind": "real_exp", "day_key": d_key, "date": dt, "date_str": dt.strftime("%d/%m"),
            "exp_label": ("今日到期" if delta_days == 0 else f"剩{max(0, delta_days)}天·{_weekday_cn(dt)}") + (" · 📊财报" if is_er else ""),
            "call_wall_px_label": f"CW {call_wall_val:g}" if call_wall_val is not None else "—",
            "put_wall_px_label": f"PW {put_wall_val:g}" if put_wall_val is not None else "—",
            "is_nearest": idx_exp == 0, "is_today": False, "is_earnings": is_er,
            "delta": delta_days, "has_chain": has_chain,
            "c_top": c_top_with_diff, "p_bot": p_bot_with_diff, "call_wall": call_wall_val, "max_pain": true_mp,
            "spot": spot, "put_wall": put_wall_val, "em_plus": em_p_val, "em_minus": em_m_val,
        })

    return cols_data, has_any_real_data, live_count, status_msg, cache_time, agg_walls, prev_date_str


# ==================== 节气干支推演 + 随月动态五行生克逻辑 ====================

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


def _element_relation_cn(month_el: str, stock_el: str) -> tuple[str, bool, float]:
    if GENERATES.get(month_el) == stock_el:
        return f"{month_el}生{stock_el}·生扶", False, 0.72
    if month_el == stock_el:
        return f"{month_el}{stock_el}·比和", False, 0.50
    if OVERCOMES.get(month_el) == stock_el:
        return f"{month_el}克{stock_el}·受压", True, -0.75
    if GENERATES.get(stock_el) == month_el:
        return f"{stock_el}生{month_el}·泄秀", False, 0.15
    return f"{stock_el}克{month_el}·财耗", False, 0.35


def _month_6row_detail(month_num: int, sel: str, year_hint: int | None = None) -> dict[str, Any]:
    mo = int(month_num)
    _, r5_base, r6_base, _, _, _ = MONTH_6ROW_SPEC.get(
        mo, ("土-火/土=顺势月", "节气交接-顺势波段", "分批挂单稳健应对", False, 50, 70)
    )
    ref_yr = year_hint if year_hint is not None else (2027 if mo <= 11 else 2026)
    gz_y = _effective_ganzhi_year(datetime(ref_yr, mo, 15))
    m_gan, m_zhi = _month_ganzhi(gz_y, mo)
    m_gan_el = STEM_EL[m_gan]
    m_zhi_el = BR_EL[m_zhi]
    rel_tag, is_warn, month_edge = _element_relation_cn(m_zhi_el, sel)

    r4_clean = f"干{m_gan_el}/支{m_zhi_el}·{rel_tag}"
    r5_suffix = r5_base.split("-", 1)[-1] if "-" in r5_base else r5_base
    r5_clean = f"{m_gan}{m_zhi}月-{r5_suffix}"

    if GENERATES.get(m_zhi_el) == sel:
        r6_clean = f"{m_zhi_el}生{sel}顺势月·逢回撤分批挂单吸纳"
    elif sel == m_zhi_el:
        r6_clean = f"{sel}气当令共振·顺势波段不盲目追高"
    elif OVERCOMES.get(m_zhi_el) == sel:
        r6_clean = f"{m_zhi_el}克{sel}防压制·下移挂单控仓防回撤"
    elif GENERATES.get(sel) == m_zhi_el:
        r6_clean = f"{sel}泄秀至{m_zhi_el}·高抛低吸分批兑现"
    else:
        r6_clean = f"{sel}财耗{m_zhi_el}月·依托支撑分批低吸"

    if sel == "火" and mo in NVDA_MONTH_R6_SPEC and mo in (1, 2, 3, 4, 9, 10):
        r6_clean = NVDA_MONTH_R6_SPEC[mo]

    return {"r4": r4_clean, "r5": r5_clean, "r6": r6_clean, "al": is_warn, "month_edge": month_edge}


def get_solar_term_ganzhi(dt: dt_mod.date, sel: str) -> dict[str, Any]:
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
    detail_6 = _month_6row_detail(m, sel, year_hint=y)
    return {
        "gz": gz,
        "els": f"{STEM_EL[stc]}{BR_EL[br]}",
        "branch": br,
        "branch_el": BR_EL[br],
        "month_edge": detail_6["month_edge"],
        "r3": f"{gz}[{tm:02d}/{td:02d}{tn}~{edt.month:02d}/{edt.day:02d}]",
        "r4": detail_6["r4"],
        "r5": detail_6["r5"],
        "r6": detail_6["r6"],
        "tag": detail_6["r5"],
        "al": detail_6["al"],
    }


def get_lunar(dt: dt_mod.date, sel: str) -> dict[str, Any]:
    return get_solar_term_ganzhi(dt, sel)


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_option_chain_targets(tk: str, cp: float, refresh_nonce: int = 0) -> list[dict[str, Any]]:
    _ = refresh_nonce
    if not HAS_YF or not st.session_state.get("use_live_api", True) or cp <= 0:
        return []
    opt_points: list[dict[str, Any]] = []
    try:
        t = yf.Ticker(tk)
        exps = list(t.options or [])
        for exp_str in exps[:10]:
            try:
                chain = t.option_chain(exp_str)
                calls, puts = _normalize_option_df(chain.calls), _normalize_option_df(chain.puts)
                if not _is_valid_chain_pair(calls, puts):
                    continue
                c_act = calls[(calls["strike"] >= cp * 0.70) & (calls["strike"] <= cp * 1.35)]
                p_act = puts[(puts["strike"] >= cp * 0.70) & (puts["strike"] <= cp * 1.35)]
                if c_act.empty or p_act.empty:
                    continue
                cw = float(c_act.loc[c_act["openInterest"].idxmax(), "strike"])
                pw = float(p_act.loc[p_act["openInterest"].idxmax(), "strike"])
                mp_val = _compute_true_max_pain(calls, puts, cp)
                mid_target = mp_val if mp_val is not None else round((cw + pw) / 2.0, 2)
                exp_dt = datetime.strptime(exp_str, "%Y-%m-%d").date()
                opt_points.append({"date": exp_dt, "cw": cw, "pw": pw, "mid": mid_target})
            except Exception:
                continue
    except Exception:
        pass
    return opt_points


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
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
    rsi_bias = float(np.clip((50.0 - float(rsi_val)) / 450.0, -0.035, 0.045))

    def _run_loop(base_cp: float, base_vol: float, smap: dict, win_rate_map: dict, hist_series: pd.Series | None):
        prices, flags = [], []
        cum_momentum = 0.0
        max_band = base_vol * 1.60
        anchor_p = base_cp
        sp = base_cp
        prev_month_key: tuple[int, int] | None = None

        for dt_s in suns:
            li = get_solar_term_ganzhi(dt_s, sel)
            cur_ym_tuple = (dt_s.year, dt_s.month)
            is_new_month = (prev_month_key is not None and cur_ym_tuple != prev_month_key)
            prev_month_key = cur_ym_tuple

            if dt_s <= today:
                if hist_series is not None and not hist_series.empty:
                    sub = hist_series[hist_series.index <= pd.Timestamp(dt_s)]
                    rp = round(float(sub.iloc[-1]), 2) if not sub.empty else round(base_cp, 2)
                else:
                    rp = round(base_cp, 2)
                prices.append(rp)
                flags.append(True)
                sp = rp
                anchor_p = rp
                cum_momentum = 0.0
            else:
                wr = float(smap.get(dt_s.month, 0.012)) / 4.0
                win_edge = float(win_rate_map.get(dt_s.month, 0.004)) / 4.0
                month_el_edge = float(li.get("month_edge", 0.0)) * 0.22 * float(base_vol)
                month_shift_impulse = (float(li.get("month_edge", 0.0)) * 0.14 * float(base_vol)) if is_new_month else 0.0
                q1_boost = 0.06 * float(base_vol) if dt_s.month in (1, 2, 3) else 0.0
                natal_edge = _branch_interaction_edge(natal_branches, li.get("branch", ""), float(base_vol))
                reversion_pull = -0.045 * cum_momentum
                weekly_delta = (
                    wr * 0.85 + win_edge + month_el_edge + month_shift_impulse
                    + q1_boost + natal_edge + rsi_bias
                ) + reversion_pull
                cum_momentum += weekly_delta
                bounded_pct = max_band * np.tanh(cum_momentum / max_band)
                sp = round(float(anchor_p) * (1.0 + bounded_pct), 2)
                prices.append(sp)
                flags.append(False)
        return prices, flags, round(base_cp, 2), round(base_vol, 4)

    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            raw_h = _dedupe_columns_safe(yf.Ticker(tk).history(period="5y"))
            if not raw_h.empty and "Close" in raw_h:
                idx_dt = pd.to_datetime(raw_h.index, errors="coerce")
                if getattr(idx_dt, "tz", None) is not None:
                    idx_dt = idx_dt.tz_localize(None)
                hist = pd.Series(pd.to_numeric(raw_h["Close"], errors="coerce").to_numpy(dtype=float), index=idx_dt).dropna()
                if not hist.empty:
                    cp = float(hist.iloc[-1])
                    m_end = hist.resample("ME").last().pct_change().dropna()
                    smap = m_end.groupby(m_end.index.month).mean().to_dict()
                    win_rate_map = m_end.groupby(m_end.index.month).apply(lambda s: float((s > 0).mean() - 0.5) * 0.035).to_dict()
                    log_rets = np.log(hist / hist.shift(1)).dropna().tail(252)
                    vol = float(log_rets.std(ddof=1) * np.sqrt(252)) if len(log_rets) >= 20 else 0.35
                    if not np.isfinite(vol) or vol <= 0:
                        vol = 0.35
                    return _run_loop(cp, vol, smap, win_rate_map, hist)
        except Exception:
            pass

    fb = FALLBACK_DATA.get(tk, {"price": 150.0, "annual_vol": 0.35})
    return _run_loop(float(fb.get("price", 150.0)), float(fb.get("annual_vol", 0.35)), {}, {}, None)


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
    _ = (ym_str, w_in_m)
    rules = {
        "火": {"火": 88, "土": 90, "金": 15, "水": 65, "木": 55},
        "金": {"金": 82, "水": 95, "木": 15, "火": 70, "土": 50},
        "土": {"土": 80, "金": 90, "水": 20, "木": 75, "火": 42},
        "水": {"水": 88, "木": 95, "火": 10, "土": 75, "金": 50},
        "木": {"木": 85, "火": 95, "土": 20, "金": 70, "水": 55},
    }
    elem_score = float(np.mean([rules[e][stock_elem] for e in elem_str if e in rules])) if elem_str else 60.0
    bazi_affinity = 65.0
    if month_branch in BR_EL:
        _, _, m_edge = _element_relation_cn(BR_EL[month_branch], stock_elem)
        bazi_affinity += m_edge * 22.0
    if "火" in elem_str or "土" in elem_str:
        bazi_affinity += 12.0
    if "金" in elem_str or "水" in elem_str:
        bazi_affinity -= 10.0
    if natal_branches and month_branch:
        bazi_affinity += _branch_interaction_edge(natal_branches, month_branch, 1.0) * 45.0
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
        root[clean_sym] = {"namespace": f"ISOLATED_CORE::{clean_sym}", "engine_id": f"ENG_{clean_sym}"}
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
        "namespace": ns["namespace"], "engine_id": ns["engine_id"], "symbol": clean_sym,
        "cohort_type": cohort_type, "vol_regime": vol_regime, "is_low_vol": is_low_vol,
        "birthday": b_dt.strftime("%Y-%m-%d"), "birthday_mode": f"{b_label}（{b_src}）",
        "birthday_source": b_src, "birth_year_ganzhi": f"{b_y_gan}{b_y_zhi}",
        "birth_month_ganzhi": f"{b_m_gan}{b_m_zhi}", "natal_branches": (b_y_zhi, b_m_zhi, d_zhi),
        "gan": d_gan, "zhi": d_zhi, "ganzhi": f"{d_gan}{d_zhi}",
        "element": stock_el, "element_source": el_src, "zhi_element": zhi_el,
        "favored_element": favored_el, "ally_element": ally_el, "output_element": output_el,
        "wealth_element": wealth_el, "taboo_element": taboo_el,
        "wuxing_positioning": f"属{stock_el}({el_src})·喜{favored_el}/{ally_el}·忌{taboo_el}",
        "resolved_at": now_dt.strftime("%H:%M:%S"),
    }
    ns["profile"] = profile
    return profile


def _extract_day_plus_2_walls(
    cols_data: list[dict[str, Any]],
    today_d: dt_mod.date,
    spot_price: float,
) -> tuple[float | None, float | None, str]:
    _ = spot_price
    target_d = today_d + timedelta(days=2)
    target_str = target_d.strftime("%Y-%m-%d")
    valid_cols = [
        c for c in (cols_data or [])
        if (_parse_float_clean(c.get("call_wall")) is not None or _parse_float_clean(c.get("put_wall")) is not None)
    ]
    if not valid_cols:
        return None, None, f"后天({target_d.strftime('%m/%d')})无期权墙，按波动与均线参考"
    exact_or_after = [c for c in valid_cols if str(c.get("day_key", "")) >= target_str]
    chosen = exact_or_after[0] if exact_or_after else valid_cols[-1]
    return _parse_float_clean(chosen.get("call_wall")), _parse_float_clean(chosen.get("put_wall")), f"后天锚点 {chosen.get('date_str', target_d.strftime('%d/%m'))}"


# ==================== 14 因子分析与联动引擎 ====================

def compute_14_factors_bundle(
    symbol: str,
    m_data: dict[str, Any],
    cols_data: list[dict[str, Any]],
    natal: dict[str, Any],
    er_info: dict[str, Any],
) -> dict[str, Any]:
    sym = str(symbol or "NVDA").upper().strip()
    spot = float(m_data.get("price", 150.0) or 150.0)
    prev = float(m_data.get("prev", spot) or spot)
    ma20 = float(m_data.get("ma20", spot) or spot)
    ma50 = float(m_data.get("ma50", spot) or spot)
    ma200 = float(m_data.get("ma200", spot) or spot)
    rsi = float(m_data.get("rsi", 50.0) or 50.0)
    ann_vol = float(m_data.get("annual_vol", 0.35) or 0.35)
    pe_val = _parse_float_clean(m_data.get("pe")) or 28.0
    hi52 = float(m_data.get("high52", spot * 1.15) or spot * 1.15)
    lo52 = float(m_data.get("low52", spot * 0.85) or spot * 0.85)
    rev_g = float(m_data.get("rev_growth", 14.0) or 14.0)
    earn_g = float(m_data.get("earn_growth", 16.0) or 16.0)
    roe_v = float(m_data.get("roe", 18.0) or 18.0)
    fcf_m = float(m_data.get("fcf_margin", 15.0) or 15.0)
    tgt_px = float(m_data.get("target_px", spot * 1.12) or spot * 1.12)
    vol_ratio = float(m_data.get("vol_ratio", 1.05) or 1.05)

    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    hist_df = _align_df_to_current_window(fetch_history_ohlc_df(sym, "3个月", spot, refresh_nonce=nonce), max_rows=45)
    news_items = fetch_news_items(sym, refresh_nonce=nonce)

    fund_score = float(np.clip(50.0 + rev_g * 0.5 + earn_g * 0.4 + (roe_v - 15.0) * 0.6 + (fcf_m - 12.0) * 0.4, 15.0, 95.0))
    today_d = datetime.today().date()
    cur_li = get_solar_term_ganzhi(today_d, natal.get("element", "火"))
    macro_base = float(MONTH_CFG.get(today_d.month, ("", "", 60.0, 60.0))[2])
    macro_score = float(np.clip(macro_base + (-8.0 if cur_li.get("al") else 6.0), 20.0, 92.0))
    upside_pct = ((tgt_px - spot) / spot * 100.0) if spot > 0 else 10.0
    val_score = float(np.clip(62.0 + upside_pct * 0.9 - max(0.0, pe_val - 35.0) * 0.45, 20.0, 92.0))
    chip_score = float(np.clip(52.0 + (vol_ratio - 1.0) * 18.0 + (6.0 if spot >= ma20 else -6.0), 20.0, 92.0))
    ma_align = (1.0 if spot >= ma20 else -1.0) + (1.0 if ma20 >= ma50 else -1.0) + (1.0 if ma50 >= ma200 else -1.0)
    tech_score = float(np.clip(55.0 + ma_align * 8.0 + (55.0 - rsi) * 0.35, 18.0, 92.0))
    wuxing_score = float(np.clip(60.0 + float(cur_li.get("month_edge", 0.0)) * 24.0 + _branch_interaction_edge(natal.get("natal_branches", ()), cur_li.get("branch", ""), 80.0), 15.0, 95.0))
    season_base = float(MONTH_CFG.get(today_d.month, ("", "", 60.0, 60.0))[3])
    season_score = float(np.clip(season_base + (5.0 if today_d.month in (1, 2, 3, 4, 10, 11) else -4.0), 20.0, 92.0))

    d2_cw, d2_pw, d2_src = _extract_day_plus_2_walls(cols_data, today_d, spot)
    opt_score = 62.0
    if d2_pw is not None and spot > 0:
        dist_pw = (spot - d2_pw) / spot * 100.0
        opt_score = float(np.clip(55.0 + (4.5 - dist_pw) * 3.5, 25.0, 90.0))

    avg_news_s = float(np.mean([float(it.get("score", 0.0)) for it in news_items])) if news_items else 0.0
    news_score = float(np.clip(60.0 + avg_news_s * 22.0, 20.0, 90.0))
    er_days = er_info.get("days_until")
    er_score = 42.0 if (er_days is not None and 0 <= er_days <= 5) else 72.0

    custom_peers = st.session_state.get("custom_peers_map", {}).get(sym)
    peers = custom_peers if custom_peers else DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ", "MSFT"])
    peer_rows: list[tuple[str, float]] = []
    for p_sym in peers[:4]:
        p_m = fetch_stock_metrics(p_sym, live=st.session_state.get("use_live_api", True), refresh_nonce=nonce)
        p_px = float(p_m.get("price", 100.0) or 100.0)
        p_prev = float(p_m.get("prev", p_px) or p_px)
        p_chg = round(((p_px - p_prev) / p_prev * 100.0), 2) if p_prev > 0 else 0.0
        peer_rows.append((p_sym, p_chg))
    avg_peer_chg = float(np.mean([x[1] for x in peer_rows])) if peer_rows else 0.0
    peer_score = float(np.clip(60.0 + avg_peer_chg * 6.0, 20.0, 92.0))

    pos_52w = ((spot - lo52) / max(hi52 - lo52, 0.01)) * 100.0
    key_lvl_score = float(np.clip(72.0 - max(0.0, pos_52w - 75.0) * 0.8 + (vol_ratio - 1.0) * 10.0, 25.0, 90.0))

    if ann_vol < 0.25:
        vol_tier = "低波稳健"
        b1_pct, b2_pct, b3_pct = -2.5, -4.5, -6.5
        trail_suggest = 5.5
    elif ann_vol < 0.38:
        vol_tier = "中波平衡"
        b1_pct, b2_pct, b3_pct = -3.5, -6.0, -8.5
        trail_suggest = 7.5
    else:
        vol_tier = "高波弹性"
        b1_pct, b2_pct, b3_pct = -4.5, -8.0, -11.5
        trail_suggest = 9.5

    risk_drag = 0.0
    if fund_score < 45:
        risk_drag += 1.0
    if news_score < 45:
        risk_drag += 1.0
    if er_days is not None and 0 <= er_days <= 5:
        risk_drag += 1.2

    adj_b1 = round(b1_pct - risk_drag * 0.4, 2)
    adj_b2 = round(b2_pct - risk_drag * 0.7, 2)
    adj_b3 = round(b3_pct - risk_drag * 1.0, 2)
    adj_trail = round(float(np.clip(trail_suggest + (1.0 if vol_tier == "高波弹性" else -0.5), 4.0, 18.0)), 1)
    vol_score = float(np.clip(68.0 - abs(ann_vol - 0.32) * 55.0, 25.0, 88.0))
    ev_score = 45.0 if (er_days is not None and 0 <= er_days <= 7) else 68.0

    factor_scores = [
        fund_score, macro_score, val_score, chip_score, tech_score,
        wuxing_score, season_score, opt_score, news_score, er_score,
        peer_score, key_lvl_score, vol_score, ev_score,
    ]
    composite_score = round(float(np.mean(factor_scores)), 1)

    if composite_score >= 64 and (er_days is None or er_days > 3) and news_score >= 42:
        window_status = "🟢 最佳进场窗口（多因子共振偏多）"
    elif composite_score < 45 or news_score < 38 or (er_days is not None and 0 <= er_days <= 2):
        window_status = "🔴 防御/观察窗口（下移挂单·谨慎接深水）"
    else:
        window_status = "🟡 分批挂单窗口（按3档阶梯接回撤）"

    bundle = {
        "symbol": sym, "name": m_data.get("name", sym), "spot": spot, "prev": prev,
        "composite_score": composite_score, "window_status": window_status,
        "vol_tier": vol_tier, "b1_pct": adj_b1, "b2_pct": adj_b2, "b3_pct": adj_b3,
        "trail_pct": adj_trail, "d2_cw": d2_cw, "d2_pw": d2_pw, "d2_src": d2_src,
        "scores": {
            "f1_fund": round(fund_score, 1), "f2_macro": round(macro_score, 1),
            "f3_val": round(val_score, 1), "f4_chip": round(chip_score, 1),
            "f5_tech": round(tech_score, 1), "f6_wuxing": round(wuxing_score, 1),
            "f7_season": round(season_score, 1), "f8_opt": round(opt_score, 1),
            "f9_news": round(news_score, 1), "f10_er": round(er_score, 1),
            "f11_peer": round(peer_score, 1), "f12_lvl": round(key_lvl_score, 1),
            "f13_vol": round(vol_score, 1), "f14_ev": round(ev_score, 1),
        },
        "metrics": {
            "rev_growth": rev_g, "earn_growth": earn_g, "roe": roe_v, "fcf_margin": fcf_m,
            "pe": pe_val, "tgt_px": tgt_px, "ma20": ma20, "ma50": ma50, "ma200": ma200,
            "rsi": rsi, "ann_vol": ann_vol, "vol_ratio": vol_ratio, "hi52": hi52, "lo52": lo52, "prev": prev,
        },
        "hist_df": hist_df, "news_items": news_items, "er_info": er_info,
        "peer_rows": peer_rows, "peers_list": peers[:4], "cur_lunar": cur_li,
    }
    st.session_state["factor_linkage_store"][sym] = {k: v for k, v in bundle.items() if k != "hist_df"}
    return bundle


# ==================== 18 周进出场时间窗（财报日竖线 + 红黄绿分栏 + 对应下方标注） ====================

_REGIME_STYLE_18W: dict[str, dict[str, str]] = {
    "red": {
        "name": "红·回撤抽底",
        "vrect_fill": "rgba(239, 68, 68, 0.11)",
        "vrect_line": "rgba(220, 38, 38, 0.45)",
        "chip_bg": "#fee2e2",
        "chip_fg": "#991b1b",
        "chip_border": "#ef4444",
    },
    "yellow": {
        "name": "黄·波动调仓",
        "vrect_fill": "rgba(234, 179, 8, 0.11)",
        "vrect_line": "rgba(202, 138, 4, 0.45)",
        "chip_bg": "#fef9c3",
        "chip_fg": "#854d0e",
        "chip_border": "#eab308",
    },
    "green": {
        "name": "绿·稳步上行",
        "vrect_fill": "rgba(34, 197, 94, 0.11)",
        "vrect_line": "rgba(22, 163, 74, 0.45)",
        "chip_bg": "#dcfce7",
        "chip_fg": "#166534",
        "chip_border": "#22c55e",
    },
}


def _collect_upcoming_earnings_dates_18w(
    er_info: dict[str, Any] | None,
    win_start: dt_mod.date,
    win_end: dt_mod.date,
    today_d: dt_mod.date,
) -> list[dt_mod.date]:
    found: set[dt_mod.date] = set()
    info = er_info or {}
    for d_str in (info.get("dates") or []):
        try:
            d_obj = datetime.strptime(str(d_str)[:10], "%Y-%m-%d").date()
            if win_start <= d_obj <= win_end and d_obj >= (today_d - timedelta(days=1)):
                found.add(d_obj)
        except Exception:
            continue
    next_d_str = info.get("next_date")
    if next_d_str:
        try:
            nd_obj = datetime.strptime(str(next_d_str)[:10], "%Y-%m-%d").date()
            if win_start <= nd_obj <= win_end:
                found.add(nd_obj)
        except Exception:
            pass
    return sorted(found)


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
    prev_close = float(m_safe.get("prev", spot_price) or spot_price)
    rsi_val = float(m_safe.get("rsi", 50.0) or 50.0)
    ann_vol = float(m_safe.get("annual_vol", 0.35) or 0.35)
    ma20_val = _parse_float_clean(m_safe.get("ma20"))
    natal = step1_resolve_individual_stock_fundamentals(symbol, ref_dt=now_dt)
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)

    linked = st.session_state.get("factor_linkage_store", {}).get(symbol)
    if not linked:
        bundle_tmp = compute_14_factors_bundle(symbol, m_safe, cols_data or [], natal, er_info)
        linked = {k: v for k, v in bundle_tmp.items() if k != "hist_df"}

    d2_cw, d2_pw, d2_src_lbl = _extract_day_plus_2_walls(cols_data or [], today_d, spot_price)
    b1_pct = float(linked.get("b1_pct", -3.5))
    b2_pct = float(linked.get("b2_pct", -6.5))
    b3_pct = float(linked.get("b3_pct", -9.5))
    default_trail = float(linked.get("trail_pct", 7.5))
    vol_tier = str(linked.get("vol_tier", "中波平衡"))
    window_status = str(linked.get("window_status", "🟡 分批挂单窗口"))
    comp_score = float(linked.get("composite_score", 60.0))

    if d2_pw is not None and 0.85 * spot_price <= d2_pw <= 0.992 * spot_price:
        ratio_b1 = round(spot_price * (1.0 + b1_pct / 100.0), 2)
        buy1_default = round((d2_pw + ratio_b1) / 2.0, 2)
    elif ma20_val is not None and 0.85 * spot_price <= ma20_val <= 0.992 * spot_price:
        ratio_b1 = round(spot_price * (1.0 + b1_pct / 100.0), 2)
        buy1_default = round((ma20_val + ratio_b1) / 2.0, 2)
    else:
        buy1_default = round(spot_price * (1.0 + b1_pct / 100.0), 2)

    tp1_gain_pct = float(np.clip(0.075 + ann_vol * 0.12, 0.080, 0.135))
    tp2_gain_pct = float(np.clip(0.145 + ann_vol * 0.18, 0.150, 0.235))

    tp1_base = buy1_default * (1.0 + tp1_gain_pct)
    tp2_base = buy1_default * (1.0 + tp2_gain_pct)
    if d2_cw is not None and d2_cw > spot_price * 1.01:
        tp2_base = min(tp2_base, max(d2_cw, buy1_default * 1.14))
        tp1_base = min(tp1_base, max(buy1_default * 1.07, (buy1_default + tp2_base) * 0.48))

    tp1_default = round(max(tp1_base, buy1_default * 1.075), 2)
    tp2_default = round(max(tp2_base, tp1_default * 1.055), 2)

    st.markdown("<div class='module-container' style='border:1.5px solid #38bdf8;'>", unsafe_allow_html=True)
    hdr_col1, hdr_col2, hdr_col3 = st.columns([3.0, 1.5, 1.5])

    d2_cw_txt = f"${d2_cw:.2f}" if d2_cw is not None else "—"
    d2_pw_txt = f"${d2_pw:.2f}" if d2_pw is not None else "—"

    hdr_col1.markdown(
        f"<div class='card-header' style='color:#38bdf8;'>🎯 {symbol} 18周进出场时间窗</div>"
        f"<div style='font-size:18px; color:#cbd5e1;'>"
        f"昨收 <b>${prev_close:.2f}</b> · {window_status}（均分 <b>{comp_score:.1f}</b> · <b>{vol_tier}</b>）｜ "
        f"后天墙（<b>{d2_src_lbl}</b>）：CW <b>{d2_cw_txt}</b> / PW <b>{d2_pw_txt}</b>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with hdr_col2:
        fill_anchor = st.number_input(
            f"{symbol} 买1档基准价 ($)",
            min_value=0.10, max_value=50000.0, value=float(buy1_default),
            step=0.50, format="%.2f", key=f"exec_fill_anchor_{symbol}_{round(spot_price, 2)}",
        )
    with hdr_col3:
        trail_pct = st.number_input(
            "剩余40% Trailing Stop (%)",
            min_value=1.0, max_value=35.0, value=float(default_trail),
            step=0.5, format="%.1f", key=f"exec_trail_pct_{symbol}_{round(default_trail, 1)}",
        )

    buy1_px = round(float(fill_anchor), 2)
    buy2_px = round(spot_price * (1.0 + b2_pct / 100.0), 2)
    if buy2_px >= buy1_px:
        buy2_px = round(buy1_px * 0.97, 2)
    buy3_px = round(spot_price * (1.0 + b3_pct / 100.0), 2)
    if buy3_px >= buy2_px:
        buy3_px = round(buy2_px * 0.965, 2)

    scale_ratio = (buy1_px / buy1_default) if buy1_default > 0 else 1.0
    tp1_px = round(max(tp1_default * scale_ratio, buy1_px * 1.075), 2)
    tp2_px = round(max(tp2_default * scale_ratio, tp1_px * 1.055), 2)

    start_sun = today_d - timedelta(days=(today_d.weekday() + 1) % 7)
    suns_18w = tuple(start_sun + timedelta(days=7 * i) for i in range(-1, 19))
    prices_18w, flags_18w, _, _ = get_series(
        symbol, natal["element"], suns_18w, today_d,
        refresh_nonce=nonce, natal_branches=natal.get("natal_branches", ()), rsi_val=rsi_val,
    )
    if not prices_18w or len(prices_18w) != len(suns_18w):
        prices_18w = [spot_price for _ in suns_18w]
        flags_18w = [d <= today_d for d in suns_18w]

    fut_indices = [i for i, d in enumerate(suns_18w) if d >= today_d] or list(range(len(suns_18w)))
    early_fut = fut_indices[: min(5, len(fut_indices))]
    entry_idx = min(early_fut, key=lambda i: prices_18w[i])

    late_candidates = [i for i in fut_indices if i >= entry_idx + 4]
    if not late_candidates:
        late_candidates = [i for i in fut_indices if i > entry_idx] or fut_indices

    def _exit_weight(idx_c: int) -> float:
        d_c = suns_18w[idx_c]
        m_boost = 1.08 if d_c.month in (1, 2, 3) else 1.0
        return float(prices_18w[idx_c]) * m_boost

    exit_idx = max(late_candidates, key=_exit_weight)

    entry_start_dt = max(today_d, suns_18w[entry_idx] - timedelta(days=4))
    entry_end_dt = suns_18w[entry_idx] + timedelta(days=5)
    entry_lunar = get_solar_term_ganzhi(suns_18w[entry_idx], natal["element"])

    exit_start_dt = suns_18w[exit_idx] - timedelta(days=4)
    exit_end_dt = suns_18w[exit_idx] + timedelta(days=5)
    exit_lunar = get_solar_term_ganzhi(suns_18w[exit_idx], natal["element"])

    win_start_d, win_end_d = suns_18w[0], suns_18w[-1]
    upcoming_er_dates = _collect_upcoming_earnings_dates_18w(er_info, win_start_d, win_end_d, today_d)

    fig_exec = go.Figure()

    month_spans: list[tuple[dt_mod.date, dt_mod.date, str]] = []
    cur_d = win_start_d
    while cur_d <= win_end_d:
        m_start = cur_d
        if cur_d.month == 12:
            next_m_start = dt_mod.date(cur_d.year + 1, 1, 1)
        else:
            next_m_start = dt_mod.date(cur_d.year, cur_d.month + 1, 1)
        m_end = min(win_end_d + timedelta(days=1), next_m_start)
        reg_key = classify_month_3color_regime(cur_d.month, symbol=symbol, stock_elem=natal["element"])["key"]
        month_spans.append((m_start, m_end, reg_key))
        st_m = _REGIME_STYLE_18W[reg_key]
        fig_exec.add_vrect(
            x0=datetime.combine(m_start, datetime.min.time()),
            x1=datetime.combine(m_end, datetime.min.time()),
            fillcolor=st_m["vrect_fill"],
            line_width=1.0,
            line_dash="dot",
            line_color=st_m["vrect_line"],
            layer="below",
        )
        cur_d = m_end

    fig_exec.add_vrect(
        x0=datetime.combine(entry_start_dt, datetime.min.time()),
        x1=datetime.combine(entry_end_dt, datetime.min.time()),
        fillcolor="rgba(34, 197, 94, 0.14)", line_width=1.2, line_dash="dot", line_color="#16a34a",
    )
    fig_exec.add_vrect(
        x0=datetime.combine(exit_start_dt, datetime.min.time()),
        x1=datetime.combine(exit_end_dt, datetime.min.time()),
        fillcolor="rgba(239, 68, 68, 0.12)", line_width=1.2, line_dash="dot", line_color="#dc2626",
    )

    x_dates = [datetime.combine(d, datetime.min.time()) for d in suns_18w]
    pos_cycle = ["top center", "bottom center"]
    for idx_pt, (xd_v, yp_v, fl_v) in enumerate(zip(x_dates, prices_18w, flags_18w)):
        fig_exec.add_trace(go.Scatter(
            x=[xd_v], y=[yp_v], mode="markers+text", showlegend=False,
            text=[f"${yp_v:.0f}"], textposition=pos_cycle[idx_pt % 2],
            textfont=dict(size=14, color="#0f172a"),
            marker=dict(size=8, color=["#0284c7" if fl_v else "#475569"], line=dict(color="#ffffff", width=1.0)),
            hovertemplate=f"<b>{xd_v.strftime('%Y-%m-%d')}</b><br>18周推演参考: <b>${yp_v:.2f}</b><extra></extra>",
        ))

    fig_exec.add_trace(go.Scatter(
        x=x_dates, y=prices_18w, mode="lines", name=f"{symbol} 18周五行推演轨迹",
        line=dict(color="#64748b", width=2.2, dash="dashdot"), hoverinfo="skip",
    ))

    opt_pts_18w = fetch_option_chain_targets(symbol, spot_price, refresh_nonce=nonce)
    opt_in_win = [
        o for o in (opt_pts_18w or [])
        if win_start_d <= o.get("date", today_d) <= win_end_d
        and _parse_float_clean(o.get("cw")) is not None
        and _parse_float_clean(o.get("pw")) is not None
        and _parse_float_clean(o.get("mid")) is not None
    ]
    opt_y_vals: list[float] = []
    if opt_in_win:
        opt_in_win = sorted(opt_in_win, key=lambda x: x["date"])
        opt_x_dt = [datetime.combine(o["date"], datetime.min.time()) for o in opt_in_win]
        opt_cw_y = [float(o["cw"]) for o in opt_in_win]
        opt_pw_y = [float(o["pw"]) for o in opt_in_win]
        opt_mp_y = [float(o["mid"]) for o in opt_in_win]
        opt_y_vals.extend(opt_cw_y + opt_pw_y + opt_mp_y)

        fig_exec.add_trace(go.Scatter(
            x=opt_x_dt + opt_x_dt[::-1],
            y=opt_cw_y + opt_pw_y[::-1],
            fill="toself",
            fillcolor="rgba(20, 184, 166, 0.13)",
            line=dict(color="rgba(0,0,0,0)"),
            showlegend=False,
            hoverinfo="skip",
        ))
        fig_exec.add_trace(go.Scatter(
            x=opt_x_dt, y=opt_cw_y, mode="lines+markers", name="Call Wall",
            line=dict(color="#15803d", width=2.0, dash="dot"),
            marker=dict(size=6, symbol="triangle-up", color="#15803d"),
            hovertemplate="<b>到期 %{x|%m/%d}</b><br>Call Wall: <b>$%{y:.2f}</b><extra></extra>",
        ))
        fig_exec.add_trace(go.Scatter(
            x=opt_x_dt, y=opt_mp_y, mode="lines+markers", name="Max Pain",
            line=dict(color="#1d4ed8", width=2.0, dash="dot"),
            marker=dict(size=6, symbol="square", color="#1d4ed8"),
            hovertemplate="<b>到期 %{x|%m/%d}</b><br>Max Pain: <b>$%{y:.2f}</b><extra></extra>",
        ))
        fig_exec.add_trace(go.Scatter(
            x=opt_x_dt, y=opt_pw_y, mode="lines+markers", name="Put Wall",
            line=dict(color="#b91c1c", width=2.0, dash="dot"),
            marker=dict(size=6, symbol="triangle-down", color="#b91c1c"),
            hovertemplate="<b>到期 %{x|%m/%d}</b><br>Put Wall: <b>$%{y:.2f}</b><extra></extra>",
        ))

    all_y_pts = list(prices_18w) + opt_y_vals + [tp2_px, tp1_px, spot_price, prev_close, buy1_px, buy2_px, buy3_px]
    y_span_exec = max(max(all_y_pts) - min(all_y_pts), spot_price * 0.12)
    y_lo_exec = min(all_y_pts) - y_span_exec * 0.34
    y_hi_exec = max(all_y_pts) + y_span_exec * 0.28

    label_y_pos = y_lo_exec - y_span_exec * 0.045
    y_axis_min_pad = y_lo_exec - y_span_exec * 0.11

    # 1. 第一条黑色线（基准日，如 12/14）及下方日期标签
    fig_exec.add_shape(
        type="line", x0=now_dt, x1=now_dt, y0=y_lo_exec, y1=y_hi_exec,
        line=dict(color="#0f172a", width=2.0, dash="solid"), layer="above",
    )
    fig_exec.add_annotation(
        x=now_dt,
        y=label_y_pos,
        text=f"<b>{today_d.strftime('%m/%d')}</b>",
        showarrow=False,
        xanchor="center",
        yanchor="top",
        bgcolor="#fef08a",
        bordercolor="#ca8a04",
        borderwidth=1,
        font=dict(size=14, color="#0f172a"),
    )

    # 2. 绿色栏目（进场窗口）下方标注
    entry_mid_dt = datetime.combine(
        entry_start_dt + timedelta(days=max(0, (entry_end_dt - entry_start_dt).days // 2)),
        datetime.min.time(),
    )
    fig_exec.add_annotation(
        x=entry_mid_dt,
        y=label_y_pos,
        text=f"<b>进场窗 {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')} ({entry_lunar['gz']})</b>",
        showarrow=False,
        xanchor="center",
        yanchor="top",
        bgcolor="#dcfce7",
        bordercolor="#16a34a",
        borderwidth=1,
        font=dict(size=14, color="#14532d"),
    )

    # 4. 红色栏目（出场窗口）下方标注
    exit_mid_dt = datetime.combine(
        exit_start_dt + timedelta(days=max(0, (exit_end_dt - exit_start_dt).days // 2)),
        datetime.min.time(),
    )
    fig_exec.add_annotation(
        x=exit_mid_dt,
        y=label_y_pos,
        text=f"<b>出场窗 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')} ({exit_lunar['gz']})</b>",
        showarrow=False,
        xanchor="center",
        yanchor="top",
        bgcolor="#fee2e2",
        bordercolor="#dc2626",
        borderwidth=1,
        font=dict(size=14, color="#7f1d1d"),
    )

    # 3. 财报日竖线 + 财报日线下方标注
    for er_d in upcoming_er_dates:
        er_dt = datetime.combine(er_d, datetime.min.time())
        fig_exec.add_shape(
            type="line", x0=er_dt, x1=er_dt, y0=y_lo_exec, y1=y_hi_exec,
            line=dict(color="#0f172a", width=2.0, dash="dash"), layer="above",
        )
        fig_exec.add_annotation(
            x=er_dt,
            y=label_y_pos,
            text=f"<b>财报 {er_d.strftime('%m/%d')}</b>",
            showarrow=False,
            xanchor="center",
            yanchor="top",
            bgcolor="#fef3c7",
            bordercolor="#d97706",
            borderwidth=1,
            font=dict(size=14, color="#92400e"),
        )

    level_specs = [
        (tp2_px, "#7c3aed", "dash", f"止盈2(30%) ${tp2_px:.2f}"),
        (tp1_px, "#16a34a", "solid", f"止盈1(30%) ${tp1_px:.2f}"),
        (spot_price, "#0f172a", "dot", f"现价 ${spot_price:.2f}"),
        (prev_close, "#475569", "longdash", f"昨收 ${prev_close:.2f}"),
        (buy1_px, "#0284c7", "solid", f"买1 ${buy1_px:.2f}"),
        (buy2_px, "#ea580c", "dash", f"买2 ${buy2_px:.2f}"),
        (buy3_px, "#be123c", "dot", f"买3 ${buy3_px:.2f}"),
    ]

    for lvl_val, lvl_col, lvl_dash, lvl_txt in level_specs:
        fig_exec.add_hline(
            y=lvl_val,
            line=dict(color=lvl_col, width=1.8 if lvl_dash == "solid" else 1.4, dash=lvl_dash),
            annotation_text=lvl_txt,
            annotation_position="top right",
            annotation_font=dict(size=14, color=lvl_col),
        )

    fig_exec.update_layout(
        template="plotly_white", paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        height=640, margin=dict(l=18, r=18, t=26, b=68), showlegend=False,
        xaxis=dict(tickformat="%m/%d", dtick=14 * 24 * 3600 * 1000, gridcolor="#e2e8f0", tickfont=dict(size=15, color="#0f172a")),
        yaxis=dict(range=[y_axis_min_pad, y_hi_exec], dtick=25, title=f"{symbol} ($)", title_font=dict(size=16, color="#0f172a"), tickfont=dict(size=15, color="#0f172a"), gridcolor="#e2e8f0", griddash="dash"),
    )
    st.plotly_chart(fig_exec, use_container_width=True)

    month_chips_html = "".join(
        f"<span style='display:inline-block; background:{_REGIME_STYLE_18W[rk]['chip_bg']}; color:{_REGIME_STYLE_18W[rk]['chip_fg']}; "
        f"border:1px solid {_REGIME_STYLE_18W[rk]['chip_border']}; border-radius:6px; padding:2px 8px; font-size:15px; font-weight:700;'>"
        f"{ms.strftime('%m/%y')} {_REGIME_STYLE_18W[rk]['name'].split('·')[0]}</span>"
        for ms, _, rk in month_spans
    )

    st.markdown(
        f"<div style='background:#f8fafc; border:1px solid #cbd5e1; border-radius:8px; padding:8px 12px; margin-bottom:10px; color:#0f172a;'>"
        f"<div style='display:flex; flex-wrap:wrap; align-items:center; gap:6px;'>"
        f"<span style='font-size:15px; font-weight:800; color:#334155;'>月份状态栏：</span>{month_chips_html}"
        f"</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    c_card1, c_card2, c_card3, c_card4, c_card5 = st.columns(5)
    c_card1.markdown(
        f"<div class='metric-box' style='border-color:#0284c7; background:#07193d;'>"
        f"<div class='metric-label' style='color:#38bdf8;'>买单 1 档</div>"
        f"<div class='metric-val'>${buy1_px:.2f}</div>"
        f"<div style='font-size:16px; color:#93c5fd;'>{((buy1_px - spot_price) / spot_price * 100):+.2f}% · {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card2.markdown(
        f"<div class='metric-box' style='border-color:#ea580c; background:#07193d;'>"
        f"<div class='metric-label' style='color:#fb923c;'>买单 2 档</div>"
        f"<div class='metric-val'>${buy2_px:.2f}</div>"
        f"<div style='font-size:16px; color:#fdba74;'>{((buy2_px - spot_price) / spot_price * 100):+.2f}% · 二段承接</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card3.markdown(
        f"<div class='metric-box' style='border-color:#be123c; background:#2a0d14;'>"
        f"<div class='metric-label' style='color:#fda4af;'>买单 3 档 (深水)</div>"
        f"<div class='metric-val' style='color:#fecdd3;'>${buy3_px:.2f}</div>"
        f"<div style='font-size:16px; color:#fda4af;'>{((buy3_px - spot_price) / spot_price * 100):+.2f}% · 防插针</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card4.markdown(
        f"<div class='metric-box' style='border-color:#16a34a; background:#0b281c;'>"
        f"<div class='metric-label' style='color:#4ade80;'>止盈 1 (30%)</div>"
        f"<div class='metric-val' style='color:#4ade80;'>${tp1_px:.2f}</div>"
        f"<div style='font-size:16px; color:#bbf7d0;'>较买1 +{(tp1_px/buy1_px - 1)*100:.1f}%</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card5.markdown(
        f"<div class='metric-box' style='border-color:#7c3aed; background:#1e1035;'>"
        f"<div class='metric-label' style='color:#c084fc;'>止盈 2 (30%)</div>"
        f"<div class='metric-val' style='color:#e9d5ff;'>${tp2_px:.2f}</div>"
        f"<div style='font-size:16px; color:#d8b4fe;'>出 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')} · 剩40%挂 {trail_pct:.1f}%</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== PAGE 4: 14 因子独立图表监控中心（仅显示代码，不含公司名） ====================

def _render_single_factor_card(
    title_text: str,
    sym: str,
    spot: float,
    prev_close: float,
    score_val: float,
    fig: go.Figure,
    action_note: str,
    extra_html: str = "",
) -> None:
    badge_col = "#4ade80" if score_val >= 65 else ("#fb923c" if score_val >= 45 else "#f87171")
    st.markdown(
        f"<div class='factor-card'>"
        f"<div class='factor-stock-banner'>"
        f"<div style='font-size:23px; font-weight:800; color:#f8fafc;'>{title_text} — <span style='color:#60a5fa;'>{sym}</span></div>"
        f"<div style='font-size:20px; font-weight:800; color:{badge_col};'>现价 ${spot:.2f} · 昨收 ${prev_close:.2f} · 因子分 {score_val:.1f}/100</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.plotly_chart(fig, use_container_width=True)
    if extra_html:
        st.markdown(extra_html, unsafe_allow_html=True)
    st.markdown(
        f"<div class='factor-action-bar'>📌 <b>挂单与时间窗联动建议：</b>{action_note}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _base_dark_fig(height: int = 300, y_title: str = "") -> go.Figure:
    f = go.Figure()
    f.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
        height=height,
        margin=dict(l=18, r=18, t=24, b=36),
        font=dict(size=18, color="#f8fafc"),
        xaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=17, color="#e2e8f0")),
        yaxis=dict(title=y_title, title_font=dict(size=17), gridcolor="#1e3a8a", tickfont=dict(size=17, color="#e2e8f0")),
    )
    return f


@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_14_factor_radar_page():
    sym = st.session_state.selected_ticker
    natal = step1_resolve_individual_stock_fundamentals(sym)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    spot = float(m["price"])
    prev_close = float(m.get("prev", spot) or spot)
    ann_vol = float(m.get("annual_vol", 0.35) or 0.35)
    cols_top, _, _, _, _, _, _ = pull_and_filter_3d_1d_4exp(sym, spot, n_future_exp=4, annual_vol=ann_vol)

    b = compute_14_factors_bundle(sym, m, cols_top, natal, er_info)
    sc = b["scores"]
    mt = b["metrics"]
    today_d = datetime.today().date()

    fh1, fh2 = st.columns([3.8, 2.2])
    fh1.markdown(
        f"<div style='font-size:30px; font-weight:800; color:#f8fafc; line-height:1.25;'>"
        f"📡 14 因子独立图表 — <span style='color:#60a5fa;'>{sym}</span>"
        f"<span style='font-size:21px; color:#fbbf24;'> · 昨收 ${prev_close:.2f} · 均分 {b['composite_score']:.1f} · {b['window_status']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with fh2:
        _render_ticker_step_controls(sym, key_prefix="f14_top_step")

    act_c1, act_c2, act_c3 = st.columns([1.8, 1.8, 2.4])
    if act_c1.button("返回 Stock Analysis", key="f14_go_sa", use_container_width=True):
        st.session_state.page = "Stock Analysis"
        st.rerun()
    if act_c2.button("刷新 14 因子数据", key="f14_refresh", use_container_width=True):
        st.cache_data.clear()
        bump_calc_nonce()
        st.rerun()
    custom_peer_in = act_c3.text_input(
        "上下游关联股（逗号分隔）",
        value=", ".join(b["peers_list"]),
        key=f"f14_peers_in_{sym}",
        label_visibility="collapsed",
    )
    parsed_peers = [x.strip().upper() for x in custom_peer_in.split(",") if x.strip()]
    if parsed_peers and parsed_peers != b["peers_list"]:
        st.session_state["custom_peers_map"][sym] = parsed_peers[:6]
        st.rerun()

    render_entry_exit_execution_chart(symbol=sym, spot_price=spot, m_data=m, cols_data=cols_top)

    f1 = _base_dark_fig(y_title="指标值 (%)")
    f1_lbls = ["营收增速", "净利增速", "ROE", "自由现金流率"]
    f1_vals = [mt["rev_growth"], mt["earn_growth"], mt["roe"], mt["fcf_margin"]]
    f1.add_trace(go.Bar(x=f1_lbls, y=f1_vals, marker_color=["#38bdf8", "#4ade80", "#a78bfa", "#fbbf24"], text=[f"{v:.1f}%" for v in f1_vals], textposition="outside"))
    _render_single_factor_card("1. 公司基本面", sym, spot, prev_close, sc["f1_fund"], f1, f"基本面评分 {sc['f1_fund']:.1f}：{'盈利底盘较稳，买3档深水区可按计划保留' if sc['f1_fund'] >= 55 else '基本面偏弱，建议控制买3档深水仓位'}。")

    f2 = _base_dark_fig(y_title="宏观季节指数 (0-100)")
    m_nums = list(range(1, 13))
    m_vals = [MONTH_CFG[m_i][2] for m_i in m_nums]
    f2.add_trace(go.Bar(x=[f"{m_i}月" for m_i in m_nums], y=m_vals, marker_color=["#facc15" if m_i == today_d.month else "#2563eb" for m_i in m_nums]))
    _render_single_factor_card("2. 行业宏观", sym, spot, prev_close, sc["f2_macro"], f2, f"当前 {today_d.month} 月宏观基准 {MONTH_CFG[today_d.month][2]:.0f}（{MONTH_CFG[today_d.month][0]} · {MONTH_CFG[today_d.month][1]}）。")

    f3 = _base_dark_fig(y_title="价格 ($)")
    f3_x = ["昨收 Prev", "现价 Spot", "一致目标价", "后天 Call Wall"]
    f3_y = [prev_close, spot, mt["tgt_px"], b["d2_cw"] if b["d2_cw"] is not None else round(spot * 1.09, 2)]
    f3.add_trace(go.Bar(x=f3_x, y=f3_y, marker_color=["#94a3b8", "#38bdf8", "#4ade80", "#c084fc"], text=[f"${v:.2f}" for v in f3_y], textposition="outside"))
    _render_single_factor_card("3. 估值与预期差", sym, spot, prev_close, sc["f3_val"], f3, f"昨收 ${prev_close:.2f}，PE 约 {mt['pe']:.1f}，预期目标价 ${mt['tgt_px']:.2f}；止盈 1（30%）与止盈 2（30%）已同步锚定。")

    f4 = _base_dark_fig(y_title="成交量")
    hdf_c = _align_df_to_current_window(b["hist_df"], max_rows=30)
    if not hdf_c.empty and "Volume" in hdf_c.columns:
        dt_x4 = pd.to_datetime(hdf_c["Date"]).dt.strftime("%m/%d")
        f4.add_trace(go.Bar(x=dt_x4, y=pd.to_numeric(hdf_c["Volume"], errors="coerce"), marker_color="#38bdf8"))
        f4.update_xaxes(type="category", tickmode="auto", nticks=8)
    _render_single_factor_card("4. 资金面与筹码结构", sym, spot, prev_close, sc["f4_chip"], f4, f"近量比 {mt['vol_ratio']:.2f}，MA20 ${mt['ma20']:.2f}；3 档买单按阶梯承接。")

    f5 = _base_dark_fig(y_title="价格 / 均线 ($)")
    hdf_t = _align_df_to_current_window(b["hist_df"], max_rows=40)
    if not hdf_t.empty and "Close" in hdf_t.columns:
        dt_x5 = pd.to_datetime(hdf_t["Date"]).dt.strftime("%m/%d")
        f5.add_trace(go.Scatter(x=dt_x5, y=pd.to_numeric(hdf_t["Close"], errors="coerce"), mode="lines", name="Close", line=dict(color="#38bdf8", width=2.4)))
        f5.update_xaxes(type="category", tickmode="auto", nticks=8)
    f5.add_hline(y=prev_close, line_dash="longdash", line_color="#94a3b8", annotation_text=f"昨收 ${prev_close:.2f}")
    f5.add_hline(y=mt["ma20"], line_dash="dash", line_color="#facc15", annotation_text=f"MA20 ${mt['ma20']:.2f}")
    f5.add_hline(y=mt["ma50"], line_dash="dot", line_color="#4ade80", annotation_text=f"MA50 ${mt['ma50']:.2f}")
    _render_single_factor_card("5. 技术面与市场情绪", sym, spot, prev_close, sc["f5_tech"], f5, f"RSI(14)={mt['rsi']:.1f}，波动分档【{b['vol_tier']}】；3 档买单幅度：{b['b1_pct']:+.1f}% / {b['b2_pct']:+.1f}% / {b['b3_pct']:+.1f}%。")

    f6 = _base_dark_fig(y_title="18周随月五行推演价 ($)")
    start_sun = today_d - timedelta(days=(today_d.weekday() + 1) % 7)
    suns_18w = tuple(start_sun + timedelta(days=7 * i) for i in range(-1, 19))
    p_18w, _, _, _ = get_series(sym, natal["element"], suns_18w, today_d, refresh_nonce=nonce, natal_branches=natal.get("natal_branches", ()), rsi_val=mt["rsi"])
    f6.add_trace(go.Scatter(x=[d.strftime("%m/%d") for d in suns_18w], y=p_18w, mode="lines+markers", line=dict(color="#f472b6", width=2.4)))
    _render_single_factor_card("6. 个股本命五行能量", sym, spot, prev_close, sc["f6_wuxing"], f6, f"{sym} 属【{natal['element']}】，当前节气月 {b['cur_lunar']['gz']}（{b['cur_lunar']['r4']} · {b['cur_lunar']['r6']}）。")

    f7 = _build_12m_holiday_cycle_fig(sym, natal["element"], spot, annual_vol=ann_vol, natal_branches=natal.get("natal_branches", ()))
    _render_single_factor_card("7. 12个月周期季节走势", sym, spot, prev_close, sc["f7_season"], f7, "12 个月随月五行生克与季节节奏曲线已纳入 18 周进出场窗口评估。")

    f8 = _base_dark_fig(y_title="期权价位参考 ($)")
    f8_k = ["后天 Put Wall", "昨收 Prev", "现价 Spot", "后天 Call Wall"]
    f8_v = [
        b["d2_pw"] if b["d2_pw"] is not None else round(spot * (1 + b["b1_pct"] / 100.0), 2),
        prev_close,
        spot,
        b["d2_cw"] if b["d2_cw"] is not None else round(spot * 1.09, 2),
    ]
    f8.add_trace(go.Bar(x=f8_k, y=f8_v, marker_color=["#ef4444", "#94a3b8", "#facc15", "#22c55e"], text=[f"${v:.2f}" for v in f8_v], textposition="outside"))
    _render_single_factor_card("8. 期权到期日结构（后天墙）", sym, spot, prev_close, sc["f8_opt"], f8, f"{b['d2_src']}：Put Wall ${f8_v[0]:.2f} 辅助买1，Call Wall ${f8_v[3]:.2f} 辅助止盈。")

    f9 = _base_dark_fig(y_title="新闻情绪得分")
    n_labels = [it["label"] for it in b["news_items"]]
    n_scores = [it["score"] for it in b["news_items"]]
    f9.add_trace(go.Bar(x=n_labels, y=n_scores, marker_color=["#4ade80" if s > 0 else ("#f87171" if s < 0 else "#94a3b8") for s in n_scores]))
    news_bullets = "<br>".join([f"• <b>{it['label']}</b>：{it['title']}" for it in b["news_items"][:4]])
    _render_single_factor_card("9. 市场新闻监控", sym, spot, prev_close, sc["f9_news"], f9, f"新闻情绪得分 {sc['f9_news']:.1f}；突发利空会提示下移挂单。", extra_html=f"<div style='font-size:18px; color:#cbd5e1; padding:6px 10px;'>{news_bullets}</div>")

    f10 = _base_dark_fig(y_title="EPS 惊喜 / 历史幅度 (%)")
    h_moves = er_info.get("hist_moves", [])
    f10.add_trace(go.Bar(x=[x[0] for x in h_moves], y=[x[1] for x in h_moves], marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in h_moves], text=[f"{x[1]:+.1f}%" for x in h_moves], textposition="outside"))
    er_next_str = f"{er_info['next_date']}（{er_info['days_until']}天后）" if er_info.get("next_date") else "暂无公开财报日"
    _render_single_factor_card("10. 财报记录监控", sym, spot, prev_close, sc["f10_er"], f10, f"下次财报：{er_next_str}。财报临近时提示跳空波动风险。")

    f11 = _base_dark_fig(y_title="单日涨跌幅 (%)")
    p_rows = b["peer_rows"]
    f11.add_trace(go.Bar(x=[x[0] for x in p_rows], y=[x[1] for x in p_rows], marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in p_rows], text=[f"{x[1]:+.2f}%" for x in p_rows], textposition="outside"))
    _render_single_factor_card("11. 上下游关联个股影响", sym, spot, prev_close, sc["f11_peer"], f11, f"关联标的（{', '.join(b['peers_list'])}）平均涨跌 {np.mean([x[1] for x in p_rows]):+.2f}%。")

    f12 = _base_dark_fig(y_title="价位 ($)")
    f12.add_trace(go.Bar(x=["52W 低点", "买3深水", "买1参考", "昨收", "现价", "52W 高点"], y=[mt["lo52"], round(spot * (1 + b["b3_pct"] / 100.0), 2), round(spot * (1 + b["b1_pct"] / 100.0), 2), prev_close, spot, mt["hi52"]], marker_color=["#f87171", "#be123c", "#38bdf8", "#94a3b8", "#facc15", "#4ade80"]))
    _render_single_factor_card("12. 关键价位与流动性结构", sym, spot, prev_close, sc["f12_lvl"], f12, f"昨收 ${prev_close:.2f}，52周区间 ${mt['lo52']:.2f} ~ ${mt['hi52']:.2f}，量比 {mt['vol_ratio']:.2f}。")

    f13 = _base_dark_fig(y_title="百分比 (%)")
    f13.add_trace(go.Bar(x=["年化波动率", "买1档幅度", "买2档幅度", "买3深水幅度", "Trailing Stop"], y=[round(ann_vol * 100, 1), b["b1_pct"], b["b2_pct"], b["b3_pct"], b["trail_pct"]], marker_color=["#60a5fa", "#38bdf8", "#fb923c", "#f43f5e", "#c084fc"]))
    _render_single_factor_card("13. 波动率与交易时段节奏", sym, spot, prev_close, sc["f13_vol"], f13, f"分档【{b['vol_tier']}】，止盈 1（30%）与止盈 2（30%）后，剩 40% 建议挂 {b['trail_pct']:.1f}% Trailing Stop。")

    f14 = _base_dark_fig(y_title="催化窗口评分 (0-100)")
    f14.add_trace(go.Bar(x=["14因子均分", "财报窗口评分", "新闻催化评分", "五行节气评分"], y=[b["composite_score"], sc["f10_er"], sc["f9_news"], sc["f6_wuxing"]], marker_color=["#38bdf8", "#fbbf24", "#4ade80", "#f472b6"]))
    _render_single_factor_card("14. 事件日历与催化窗口", sym, spot, prev_close, sc["f14_ev"], f14, f"综合结论：{b['window_status']}。")


# ==================== 节气干支推演图 + 随月 12M 周期图 + 响应式期权墙矩阵 ====================

def _render_single_dual_calendar_panel(
    tk: str, sel: str, bym: str, panel_bounds: list[dict[str, Any]], panel_start_idx: int,
    all_suns: list[dt_mod.date], all_prices: list[float], all_flags: list[bool],
    y_bounds: tuple[float, float], show_top_tags: bool,
    opt_pts: list[dict[str, Any]] | None = None,
) -> plt.Figure | None:
    if not panel_bounds:
        return None
    p_start_dt, p_end_dt = panel_bounds[0]["st"], panel_bounds[-1]["nst"]
    sub_items = [(d_s, p_v, f_v) for d_s, p_v, f_v in zip(all_suns, all_prices, all_flags) if p_start_dt <= d_s < p_end_dt]
    if not sub_items:
        return None

    sub_suns = [x[0] for x in sub_items]
    sub_prices = [x[1] for x in sub_items]
    sub_flags = [x[2] for x in sub_items]

    font_scale, thin_w = 1.45, "bold"
    fig, ax = plt.subplots(figsize=(16.5, 8.2), dpi=130)
    plt.subplots_adjust(bottom=0.45, top=(0.86 if show_top_tags else 0.92), left=0.15, right=0.98)

    xmin, xmax = mdates.date2num(p_start_dt), mdates.date2num(p_end_dt)
    ax.set_xlim(xmin, xmax)

    row_y = {"r1": -0.045, "r2": -0.105, "r3": -0.175, "r4": -0.245, "r5": -0.320, "r6": -0.395}
    bottom_edge_y = -0.435

    for loc_i, b in enumerate(panel_bounds):
        _ = panel_start_idx + loc_i
        reg = classify_month_3color_regime(b["mid"].month, symbol=tk, stock_elem=sel)
        x0_num = mdates.date2num(b["st"])
        x1_num = mdates.date2num(b["nst"])
        ax.axvspan(b["st"], b["nst"], color=reg["span_bg"], alpha=float(reg["span_alpha"]), zorder=0)
        rect_lower = mpatches.Rectangle(
            (x0_num, bottom_edge_y),
            x1_num - x0_num,
            abs(bottom_edge_y),
            transform=ax.get_xaxis_transform(),
            facecolor=reg["span_bg"],
            edgecolor=reg["col_line"],
            linewidth=1.1,
            alpha=0.72,
            clip_on=False,
            zorder=1,
        )
        ax.add_patch(rect_lower)
        ax.axvline(b["st"], color=reg["col_line"], lw=1.35, alpha=0.9, zorder=4)
    ax.axvline(p_end_dt, color="#212529", lw=1.2, alpha=0.85, zorder=4)

    cd = p_start_dt
    while cd < p_end_dt:
        for tm, td, _, _, _ in TERMS:
            if (cd.month, cd.day) == (tm, td):
                ax.axvline(cd, color="#e03131", ls="--", lw=1.0, alpha=0.8, zorder=3)
        cd += dt_mod.timedelta(days=1)

    acts = [sub_suns[i] for i, f in enumerate(sub_flags) if f]
    actp = [sub_prices[i] for i, f in enumerate(sub_flags) if f]
    futs = ([acts[-1]] if acts else []) + [sub_suns[i] for i, f in enumerate(sub_flags) if not f]
    futp = [sub_prices[sub_suns.index(d)] for d in futs]

    if acts:
        ax.plot(acts, actp, color="#1864ab", lw=2.5, marker="o", ms=6.5, zorder=5)
    if len(futs) > 1:
        ax.plot(futs, futp, color="#d62728", lw=2.3, ls="--", marker="D", ms=6.0, zorder=5)

    if opt_pts:
        valid_opts = [o for o in opt_pts if p_start_dt <= o["date"] <= p_end_dt]
        if valid_opts:
            o_d = [o["date"] for o in valid_opts]
            o_m = [o["mid"] for o in valid_opts]
            o_cw = [o["cw"] for o in valid_opts]
            o_pw = [o["pw"] for o in valid_opts]
            ax.plot(o_d, o_m, color="#0ca678", lw=2.0, ls=":", marker="s", ms=5.5, zorder=6)
            ax.fill_between(o_d, o_pw, o_cw, color="#20c997", alpha=0.14)

    for idx_pt, (dt_s, p_v, f_v) in enumerate(zip(sub_suns, sub_prices, sub_flags)):
        ax.annotate(
            f"${p_v}", (dt_s, p_v), xytext=(0, 9 if idx_pt % 2 == 0 else -15), textcoords="offset points",
            ha="center", fontsize=8.0 * font_scale, fontweight=thin_w, color="#1864ab" if f_v else "#b30000",
        )

    ax.set_xticks(sub_suns)
    ax.set_xticklabels([str(d.day) for d in sub_suns], fontsize=8.2 * font_scale, fontweight=thin_w, color="#212529")
    ax.tick_params(axis="y", labelsize=8.5 * font_scale)
    for lbl_y in ax.get_yticklabels():
        lbl_y.set_fontweight(thin_w)

    ax.set_ylim(y_bounds[0], y_bounds[1])
    ax.set_ylabel(f"{tk} ($)", fontsize=9.2 * font_scale, fontweight=thin_w)

    _ = (bym, show_top_tags)
    for loc_i, b in enumerate(panel_bounds):
        _ = panel_start_idx + loc_i
        cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
        ld = get_solar_term_ganzhi(b["mid"], sel)
        reg = classify_month_3color_regime(b["mid"].month, symbol=tk, stock_elem=sel, lunar_info=ld)

        ax.text(
            cx, 1.02, f"{b['ym']} · {reg['label']}", transform=ax.get_xaxis_transform(),
            ha="center", va="bottom", fontsize=7.6 * font_scale, fontweight=thin_w,
            color=reg["tag_fg"],
            bbox=dict(boxstyle="round,pad=0.22", fc=reg["tag_bg"], ec=reg["tag_ec"], lw=1.0),
            clip_on=False,
        )
        ax.plot([mdates.date2num(b["st"]), mdates.date2num(b["st"])], [0, bottom_edge_y], transform=ax.get_xaxis_transform(), color=reg["col_line"], lw=1.25, clip_on=False)
        ax.text(cx, row_y["r2"], b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.4 * font_scale, fontweight=thin_w, color="#1864ab", zorder=3)
        ax.text(cx, row_y["r3"], ld["r3"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.0 * font_scale, fontweight=thin_w, color="#5f3dc4", zorder=3)
        ax.text(cx, row_y["r4"], ld["r4"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.2 * font_scale, fontweight=thin_w, color="#ffffff" if ld["al"] else "#1e293b", bbox=dict(boxstyle="round,pad=0.2", fc="#c92a2a" if ld["al"] else "#e0f2fe", ec="none"), zorder=3)
        ax.text(cx, row_y["r5"], ld["r5"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.2 * font_scale, fontweight=thin_w, color="#ffffff" if ld["al"] else "#2b8a3e", bbox=dict(boxstyle="round,pad=0.2", fc="#c92a2a" if ld["al"] else "#ebfbee", ec="none"), zorder=3)
        ax.text(cx, row_y["r6"], ld["r6"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=6.8 * font_scale, fontweight=thin_w, color="#343a40", zorder=3)

    ax.plot([xmax, xmax], [0, bottom_edge_y], transform=ax.get_xaxis_transform(), color="#212529", lw=1.2, clip_on=False)
    for yp, txt, col in [
        (row_y["r1"], "1·周日▶", "#212529"), (row_y["r2"], "2·公历月▶", "#1864ab"),
        (row_y["r3"], "3·节气段▶", "#6741d9"), (row_y["r4"], "4·生克关系▶", "#0369a1"),
        (row_y["r5"], "5·干支节气▶", "#c92a2a"), (row_y["r6"], "6·随月节奏▶", "#2b8a3e"),
    ]:
        ax.text(xmin - 1.5, yp, txt, transform=ax.get_xaxis_transform(), ha="right", va="center", fontsize=7.8 * font_scale, fontweight=thin_w, color=col)
    for yl in [-0.075, -0.140, -0.210, -0.282, -0.358, bottom_edge_y]:
        ax.plot([xmin, xmax], [yl, yl], transform=ax.get_xaxis_transform(), color="#1864ab" if yl == -0.140 else "#adb5bd", lw=1.2 if yl == -0.140 else 0.8, clip_on=False)

    ax.grid(True, axis="y", ls="--", alpha=0.45)
    return fig


def _build_dual_calendar_aligned_figs(
    tk: str, sel: str, bym: str, nm: int = 12, refresh_nonce: int = 0,
    natal_branches: tuple[str, ...] = (), rsi_val: float = 50.0,
) -> tuple[list[plt.Figure], dict[str, str]]:
    _ensure_matplotlib_cjk_font()
    y, m = map(int, bym.split("-"))
    py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
    today = dt_mod.date.today()

    bounds, suns = [], []
    cy, cm = py, pm
    for _ in range(max(1, int(nm))):
        ms = dt_mod.date(cy, cm, 1)
        ld = calendar.monthrange(cy, cm)[1]
        me = dt_mod.date(cy, cm, ld)
        nms = me + dt_mod.timedelta(days=1)
        bounds.append({"ym": f"{cy:04d}-{cm:02d}", "st": ms, "nst": nms, "r2": f"{cm:02d}/{cy} ({cm:02d}/01~{cm:02d}/{ld:02d})", "mid": dt_mod.date(cy, cm, 15)})
        cur = ms
        while cur <= me:
            if cur.weekday() == 6:
                suns.append(cur)
            cur += dt_mod.timedelta(days=1)
        cm = 1 if cm == 12 else cm + 1
        if cm == 1:
            cy += 1

    prices, flags, cp, vol = get_series(tk, sel, tuple(suns), today, refresh_nonce=refresh_nonce, natal_branches=natal_branches, rsi_val=rsi_val)
    if prices is None or not suns:
        return [], {"badge": f"⚠️ [随月五行推演] {tk}[属{sel}] 暂未取得行情数据", "color": "#facc15", "bg": "#28210a", "border": "#eab308", "detail": "请检查网络或切换标的。"}

    opt_pts = fetch_option_chain_targets(tk, cp, refresh_nonce=refresh_nonce)
    mp_vals = [float(o["mid"]) for o in opt_pts if bounds[0]["st"] <= o["date"] <= bounds[-1]["nst"]]

    p_min, p_max = min(prices + mp_vals), max(prices + mp_vals)
    p_span = max(p_max - p_min, p_max * 0.06)
    y_bounds = (p_min - p_span * 0.16, p_max + p_span * 0.24)

    split_at = min(6, len(bounds))
    chunks = [(0, bounds[:split_at], True)] + ([(split_at, bounds[split_at:], False)] if len(bounds) > split_at else [])
    figs: list[plt.Figure] = []
    for start_idx, b_chunk, show_tags in chunks:
        f_one = _render_single_dual_calendar_panel(
            tk=tk, sel=sel, bym=bym, panel_bounds=b_chunk, panel_start_idx=start_idx,
            all_suns=suns, all_prices=prices, all_flags=flags, y_bounds=y_bounds,
            show_top_tags=show_tags, opt_pts=opt_pts,
        )
        if f_one is not None:
            figs.append(f_one)

    cur_li = get_solar_term_ganzhi(today, sel)
    mp_txt = f" | 期权MaxPain中枢 ${mp_vals[0]:.2f}" if mp_vals else ""
    trend_info = {
        "badge": f"🧭 [随月五行推演] {tk}[属{sel}] · {cur_li['r5']}",
        "color": "#f87171" if cur_li["al"] else "#4ade80",
        "bg": "#2a0d14" if cur_li["al"] else "#0b281c",
        "border": "#ef4444" if cur_li["al"] else "#22c55e",
        "detail": f"现价 ${cp}（5年波幅 ±{vol*100:.1f}%）{mp_txt} | {cur_li['r4']} · {cur_li['r6']}",
    }
    return figs, trend_info


def _build_12m_holiday_cycle_fig(
    symbol: str, stock_elem: str, spot_price: float,
    annual_vol: float = 0.35, natal_branches: tuple[str, ...] = (),
) -> go.Figure:
    now_dt = datetime.today()
    cy, cm = now_dt.year, now_dt.month
    month_season_cfg = {
        1: ("新年资金回流", "旺季顺势推升", 68.0), 2: ("财报窗口", "顺势波段", 67.0),
        3: ("三巫日", "趋势延续", 65.0), 4: ("财报一季", "业绩催化", 68.0),
        5: ("节前整固", "获利回吐", 62.0), 6: ("三巫日", "年中调仓", 60.0),
        7: ("财报二季", "预期博弈", 65.0), 8: ("夏季假期", "波动收敛", 56.0),
        9: ("劳动节回流", "回撤低吸", 48.0), 10: ("财报三季", "趋势强化", 72.0),
        11: ("感恩节假期", "资金回暖", 69.0), 12: ("圣诞假期", "年底结算", 54.0),
    }
    ordered_keys, cycle_12m_rows, x_idx, cycle_scores, holiday_idx_scores = [], {}, [], [], []
    for idx_step in range(12):
        yr_i, mo_i = cy, cm
        key_ym = (yr_i, mo_i)
        ordered_keys.append(key_ym)
        x_idx.append(idx_step)
        hol_txt, flow_txt, base_season = month_season_cfg[mo_i]
        gz_y = _effective_ganzhi_year(datetime(yr_i, mo_i, 15))
        y_stem, y_br = _year_ganzhi(gz_y)
        m_stem, m_br = _month_ganzhi(gz_y, mo_i)
        m_el_rel, _, m_edge_v = _element_relation_cn(BR_EL[m_br], stock_elem)
        cycle_12m_rows[key_ym] = (
            f"{mo_i:02d}/{str(yr_i)[2:]}",
            f"{y_stem}{y_br}·{m_stem}{m_br}",
            f"{BR_EL[m_br]}→{stock_elem}({m_el_rel.split('·')[-1]})",
            flow_txt if hol_txt else flow_txt,
        )
        ym_key = f"{yr_i:04d}-{mo_i:02d}"
        m_items = [item for item in MASTER_CALENDAR if item[0] == ym_key]
        avg_macro = float(np.mean([it[4] for it in m_items])) if m_items else float(MONTH_CFG[mo_i][2])
        avg_store = float(np.mean([it[5] for it in m_items])) if m_items else float(MONTH_CFG[mo_i][3])
        elem_joined = "".join([it[3] for it in m_items]) if m_items else f"{STEM_EL[m_stem]}{BR_EL[m_br]}"
        bazi_sc, _ = calc_bazi_score_and_price(stock_elem, ym_key, 2, elem_joined, avg_macro, spot_price, annual_vol, natal_branches, m_br)
        dyn_cycle = bazi_sc * 0.65 + base_season * 0.35 + m_edge_v * 14.0
        cycle_scores.append(round(float(np.clip(dyn_cycle, 10.0, 98.0)), 1))
        holiday_idx_scores.append(round(float(np.clip(base_season * 0.6 + avg_store * 0.4 + m_edge_v * 8.0, 15.0, 98.0)), 1))
        cm += 1
        if cm > 12:
            cm = 1
            cy += 1

    fig_12m = go.Figure()
    fig_12m.add_trace(go.Scatter(x=x_idx, y=holiday_idx_scores, mode="lines+markers", name="季节与假期指数", line=dict(color="#0284c7", width=2.6, dash="dash"), marker=dict(size=8)))
    fig_12m.add_trace(go.Scatter(
        x=x_idx, y=cycle_scores, mode="lines+markers+text", name=f"{symbol} 随月五行周期",
        text=[f"{v:.0f}" for v in cycle_scores], textposition="top center",
        textfont=dict(size=16, color="#0f172a"),
        line=dict(color="#7c3aed", width=3.0), marker=dict(size=9, color="#7c3aed", line=dict(color="#ffffff", width=1.0)),
    ))
    n_m = max(1, len(ordered_keys))
    shapes_list, annotations_list = [], []
    for i_m in range(n_m):
        shapes_list.append(dict(type="line", xref="paper", yref="paper", x0=(i_m + 1.0) / n_m, x1=(i_m + 1.0) / n_m, y0=0.0, y1=1.0, line=dict(color="#cbd5e1", width=1.0, dash="dot")))

    row_bands = [
        (-0.14, -0.04, 0, "#e2e8f0", "#0f172a", True),
        (-0.24, -0.14, 1, "#f1f5f9", "#1e3a8a", True),
        (-0.34, -0.24, 2, "#ffffff", "#0f172a", False),
        (-0.44, -0.34, 3, "#f8fafc", "#1e293b", False),
    ]
    for y0_p, y1_p, field_idx, fill_c, txt_c, is_bold in row_bands:
        shapes_list.append(dict(type="rect", xref="paper", yref="paper", x0=0.0, x1=1.0, y0=y0_p, y1=y1_p, fillcolor=fill_c, line=dict(color="#cbd5e1", width=1.0)))
        for i_m, k_m in enumerate(ordered_keys):
            x_center = (i_m + 0.5) / n_m
            if i_m < n_m - 1:
                shapes_list.append(dict(type="line", xref="paper", yref="paper", x0=(i_m + 1.0) / n_m, x1=(i_m + 1.0) / n_m, y0=y0_p, y1=y1_p, line=dict(color="#cbd5e1", width=1.0)))
            cell_txt = cycle_12m_rows[k_m][field_idx]
            annotations_list.append(dict(
                x=x_center, y=(y0_p + y1_p) / 2.0, xref="paper", yref="paper",
                text=f"<b>{cell_txt}</b>" if is_bold else cell_txt,
                showarrow=False, xanchor="center", yanchor="middle",
                font=dict(size=14.5, color=txt_c),
            ))

    start_lbl = f"{cycle_12m_rows[ordered_keys[0]][0]}({cycle_12m_rows[ordered_keys[0]][1]})"
    end_lbl = f"{cycle_12m_rows[ordered_keys[-1]][0]}({cycle_12m_rows[ordered_keys[-1]][1]})"
    fig_12m.update_layout(
        title=dict(text=f"12个月随月五行与节气走势 — {symbol}（{start_lbl} → {end_lbl}）", font=dict(size=19, color="#0f172a"), y=0.97, x=0.01, xanchor="left", yanchor="top"),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", font=dict(color="#0f172a"),
        height=520, margin=dict(l=14, r=14, t=82, b=220), shapes=shapes_list, annotations=annotations_list,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=15, color="#0f172a")),
    )
    fig_12m.update_xaxes(tickmode="array", tickvals=[], ticktext=[], showticklabels=False, linecolor="#cbd5e1")
    fig_12m.update_yaxes(range=[0, 114], title="周期指数", title_font=dict(size=15, color="#334155"), tickfont=dict(size=15, color="#0f172a"), gridcolor="#e2e8f0", griddash="dash")
    return fig_12m


def _render_matrix_style_html(
    symbol: str, spot: float, cols_data: list[dict[str, Any]], agg_walls: dict[str, Any],
    status_msg: str, cache_time: str, prev_date_str: str, title_prefix: str,
    left_top_title: str, left_bot_title: str, info_note: str, earnings_banner_txt: str = "",
) -> tuple[str, int]:
    layout_cols = max(1, len(cols_data))
    all_vals = []
    for c in cols_data:
        for v in [c["call_wall"], c["max_pain"], c["spot"], c.get("high_px"), c.get("low_px"), c["put_wall"], c.get("em_plus"), c.get("em_minus")]:
            fv = _parse_float_clean(v)
            if fv is not None:
                all_vals.append(fv)
    if not all_vals:
        all_vals = [spot * 0.95, spot, spot * 1.05]
    v_min, v_max = min(all_vals), max(all_vals)
    v_span = (v_max - v_min) if v_max != v_min else max(spot * 0.05, 5.0)
    y_low, y_high = v_min - v_span * 0.25, v_max + v_span * 0.25

    left_axis_w, col_unit = 116, 152
    total_chart_w = layout_cols * col_unit
    min_table_w = left_axis_w + total_chart_w
    header_h, top3_h, em_band_h, svg_h, bot3_h, footer_h = 84, 156, 36, 250, 156, 74

    def val_to_y(v):
        ratio = (v - y_low) / (y_high - y_low)
        return round(svg_h - (ratio * (svg_h - 46) + 23), 1)

    svg_elements, y_ticks_html = "", ""
    for t_i in range(6):
        tick_val = y_low + (y_high - y_low) * (t_i / 5)
        ty = val_to_y(tick_val)
        svg_elements += f"<line x1='0' y1='{ty}' x2='{total_chart_w}' y2='{ty}' stroke='{DARK_THEME['grid']}' stroke-width='1' stroke-dasharray='5,4' />"
        y_ticks_html += f"<div style='position:absolute; top:{ty - 12}px; right:4px; font-size:16px; font-weight:700; color:#0f172a;'>{tick_val:.1f}</div>"

    spot_y = val_to_y(spot)
    svg_elements += f"<line x1='0' y1='{spot_y}' x2='{total_chart_w}' y2='{spot_y}' stroke='{DARK_THEME['spot_black']}' stroke-width='1.5' />"

    for idx in range(layout_cols):
        x_left = idx * col_unit
        c_item = cols_data[idx] if idx < len(cols_data) else {}
        if c_item.get("is_earnings"):
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='rgba(249, 115, 22, 0.14)' />"
        elif c_item.get("is_today"):
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='{DARK_THEME['focus_col_bg']}' />"
        elif c_item.get("col_kind") == "past_3d":
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_unit}' height='{svg_h}' fill='rgba(148, 163, 184, 0.10)' />"
        svg_elements += f"<line x1='{x_left + col_unit}' y1='0' x2='{x_left + col_unit}' y2='{svg_h}' stroke='{DARK_THEME['border']}' stroke-width='1' stroke-dasharray='5,4' />"

    pts_price, pts_high, pts_low, pts_call, pts_mp, pts_put = [], [], [], [], [], []
    for idx, c in enumerate(cols_data):
        cx = round(idx * col_unit + col_unit / 2, 1)
        is_past_d = (c.get("col_kind") == "past_3d")
        c_spot = _parse_float_clean(c.get("spot"))
        if c.get("col_kind") in ("past_3d", "today_4data") and c_spot is not None:
            pts_price.append((cx, val_to_y(c_spot), c_spot, is_past_d))
        if is_past_d:
            spot_y_cur = val_to_y(c_spot) if c_spot is not None else (svg_h / 2.0)
            c_high, c_low = _parse_float_clean(c.get("high_px")), _parse_float_clean(c.get("low_px"))
            if c_high is not None:
                pts_high.append((cx, round(min(val_to_y(c_high), spot_y_cur - 18), 1), c_high))
            if c_low is not None:
                pts_low.append((cx, round(max(val_to_y(c_low), spot_y_cur + 18), 1), c_low))
        c_cw, c_mp, c_pw = _parse_float_clean(c.get("call_wall")), _parse_float_clean(c.get("max_pain")), _parse_float_clean(c.get("put_wall"))
        if c_cw is not None:
            pts_call.append((cx, val_to_y(c_cw), c_cw))
        if c_mp is not None:
            pts_mp.append((cx, val_to_y(c_mp), c_mp, is_past_d))
        if c_pw is not None:
            pts_put.append((cx, val_to_y(c_pw), c_pw))

    def draw_polyline(pts, color, width=2.2, dash=""):
        if len(pts) < 2:
            return ""
        p_str = " ".join([f"{x},{y}" for x, y, *_ in pts])
        return f"<polyline fill='none' stroke='{color}' stroke-width='{width}' {'stroke-dasharray=\'' + dash + '\'' if dash else ''} points='{p_str}' />"

    svg_elements += draw_polyline(pts_high, "#16a34a", 1.5, "4,3") + draw_polyline(pts_low, "#dc2626", 1.5, "4,3")
    svg_elements += draw_polyline(pts_price, DARK_THEME["spot_black"], 2.5, "") + draw_polyline(pts_call, DARK_THEME["call_green"], 2.3, "")
    svg_elements += draw_polyline(pts_mp, DARK_THEME["mp_blue"], 2.3, "") + draw_polyline(pts_put, DARK_THEME["put_red"], 2.3, "")

    for hx, hy, h_val in pts_high:
        svg_elements += f"<circle cx='{hx}' cy='{hy}' r='3' fill='#22c55e' stroke='#0f172a' stroke-width='1' /><text x='{hx}' y='{hy - 9}' text-anchor='middle' font-size='15' font-weight='700' fill='#15803d'>高{h_val:.1f}</text>"
    for lx, ly, l_val in pts_low:
        svg_elements += f"<circle cx='{lx}' cy='{ly}' r='3' fill='#ef4444' stroke='#0f172a' stroke-width='1' /><text x='{lx}' y='{ly + 16}' text-anchor='middle' font-size='15' font-weight='700' fill='#b91c1c'>低{l_val:.1f}</text>"
    for px_c, py_c, p_val, _ in pts_price:
        svg_elements += f"<circle cx='{px_c}' cy='{py_c}' r='4' fill='{DARK_THEME['spot_black']}' stroke='#ffffff' stroke-width='1.2' /><text x='{px_c}' y='{py_c - 9}' text-anchor='middle' font-size='16' font-weight='700' fill='{DARK_THEME['spot_black']}'>{p_val:.1f}</text>"
    for cx, cy, val in pts_call:
        svg_elements += f"<circle cx='{cx}' cy='{cy}' r='4' fill='{DARK_THEME['call_green']}' stroke='#ffffff' stroke-width='1.2' /><text x='{cx}' y='{cy - 9}' text-anchor='middle' font-size='16' font-weight='700' fill='{DARK_THEME['call_green']}'>{val:g}</text>"
    for mx, my, mval, is_p in pts_mp:
        svg_elements += f"<circle cx='{mx}' cy='{my}' r='3.8' fill='{DARK_THEME['mp_blue']}' stroke='#ffffff' stroke-width='1.1' /><text x='{mx + 20 if is_p else mx}' y='{my - 8}' {'text-anchor=\'start\'' if is_p else 'text-anchor=\'middle\''} font-size='15' font-weight='700' fill='{DARK_THEME['mp_blue']}'>{mval:g}</text>"
    for px, py, pval in pts_put:
        svg_elements += f"<circle cx='{px}' cy='{py}' r='4' fill='{DARK_THEME['put_red']}' stroke='#ffffff' stroke-width='1.2' /><text x='{px}' y='{py + 16}' text-anchor='middle' font-size='16' font-weight='700' fill='{DARK_THEME['put_red']}'>{pval:g}</text>"

    status_badge = f"{status_msg} | {cache_time}" if cache_time else status_msg
    agg_c_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("call_walls", [])]) or "—"
    agg_p_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("put_walls", [])]) or "—"
    _ = prev_date_str

    cols_html = ""
    for c in cols_data:
        is_past_col = (c.get("col_kind") == "past_3d")
        is_today_col = bool(c.get("is_today"))
        is_er_col = bool(c.get("is_earnings"))
        bg_col = "background:#fed7aa;" if is_er_col else ("background:#fef08a;" if is_today_col else ("background:#f1f5f9;" if is_past_col else "background:#ffffff;"))
        cw_num, pw_num = _parse_float_clean(c.get("call_wall")), _parse_float_clean(c.get("put_wall"))

        if not c["has_chain"]:
            c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:700; background:#ffffff;'>—</div>"
            p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:700; background:#ffffff;'>—</div>"
        else:
            row_h = top3_h // 3
            c_rows_html = "".join(
                f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; justify-content:center; padding:0 4px; font-size:16px; line-height:1.15; box-sizing:border-box; background:{DARK_THEME['call_hi_bg'] if (cw_num is not None and float(k_val) == cw_num) else '#ffffff'}; font-weight:700; color:#0f172a;'>"
                f"<div style='display:flex; justify-content:space-between;'><span>{k_val:g}</span><span>{oi_val:,}</span></div>"
                f"<div style='text-align:right; font-size:14px;'>{_fmt_exp_diff_badge(diff_val)}</div></div>"
                for k_val, oi_val, diff_val in c["c_top"]
            ) if c["c_top"] else f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:700; background:#ffffff;'>—</div>"

            p_rows_html = "".join(
                f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; justify-content:center; padding:0 4px; font-size:16px; line-height:1.15; box-sizing:border-box; background:{DARK_THEME['put_hi_bg'] if (pw_num is not None and float(k_val) == pw_num) else '#ffffff'}; font-weight:700; color:#0f172a;'>"
                f"<div style='display:flex; justify-content:space-between;'><span>{k_val:g}</span><span>{oi_val:,}</span></div>"
                f"<div style='text-align:right; font-size:14px;'>{_fmt_exp_diff_badge(diff_val)}</div></div>"
                for k_val, oi_val, diff_val in c["p_bot"]
            ) if c["p_bot"] else f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:700; background:#ffffff;'>—</div>"

        em_plus_txt = _fmt_em_price_tag(c.get("em_plus"), "EM+")
        em_minus_txt = _fmt_em_price_tag(c.get("em_minus"), "EM-")
        er_badge_html = "<span style='background:#ea580c; color:#ffffff; font-size:14px; font-weight:700; padding:1px 5px; border-radius:3px;'>财报</span>" if is_er_col else ""

        cols_html += f"""
            <div style="min-width:{col_unit}px; border-right:1px solid {DARK_THEME['border']}; box-sizing:border-box; display:flex; flex-direction:column; background:#ffffff;">
                <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:2px; line-height:1.15; box-sizing:border-box; {bg_col}">
                    <span style="font-size:17px; font-weight:800; color:#0f172a;">{c['date_str']}</span>
                    <span style="color:#334155; font-size:15px; font-weight:700;">{c['exp_label']}</span>
                    <span style="font-size:16px; font-weight:700; color:#0f172a;">{c['call_wall_px_label']}</span>
                    {er_badge_html}
                </div>
                <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; box-sizing:border-box; background:#ffffff;">{c_rows_html}</div>
                <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-size:15px; font-weight:700; color:#15803d; background:{'#f0fdf4' if em_plus_txt else '#ffffff'}; box-sizing:border-box;">{em_plus_txt}</div>
                <div style="height:{svg_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; background:#ffffff;"></div>
                <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; font-size:15px; font-weight:700; color:#b91c1c; background:{'#fef2f2' if em_minus_txt else '#ffffff'}; box-sizing:border-box;">{em_minus_txt}</div>
                <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; background:#ffffff;">{p_rows_html}</div>
                <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:2px; line-height:1.2; box-sizing:border-box; {bg_col}">
                    <span style="font-size:17px; font-weight:800; color:#0f172a;">{c['date_str']}</span>
                    <span style="font-size:16px; font-weight:700; color:#0f172a;">{c['put_wall_px_label']}</span>
                </div>
            </div>
        """

    total_inner_h = header_h + top3_h + em_band_h + svg_h + em_band_h + bot3_h + footer_h
    svg_top_in_grid = header_h + top3_h + em_band_h
    er_line_html = f"<div style='background:#fff7ed; border:1px solid #fb923c; color:#9a3412; border-radius:5px; padding:5px 12px; margin-bottom:6px; font-size:18px; font-weight:700;'>{earnings_banner_txt}</div>" if earnings_banner_txt else ""

    html_str = f"""
    <div style="background:#ffffff; border:1.5px solid {DARK_THEME['divider']}; border-radius:8px; padding:8px; font-family:sans-serif; color:#0f172a; width:100%; max-width:100%; box-sizing:border-box; overflow-x:auto;">
        <div style="min-width:{min_table_w}px;">
            <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px; padding-bottom:5px; border-bottom:1px solid {DARK_THEME['border']};">
                <div style="font-size:21px; font-weight:800; color:#0f172a;">
                    {title_prefix} ({status_badge} | Spot: <span style="background:#eab308; color:#000; padding:1px 7px; border-radius:4px;">${spot:.2f}</span>)
                </div>
                <div style="display:flex; flex-wrap:wrap; gap:10px; font-size:16px; font-weight:700;">
                    <span style="color:#0f172a;">── 股价</span><span style="color:#15803d;">┄ 高/低</span>
                    <span style="color:#2563eb;">── Max Pain</span><span style="color:#16a34a;">── Call墙</span><span style="color:#dc2626;">── Put墙</span>
                </div>
            </div>
            {er_line_html}
            <div style="background:#f8fafc; border:1px solid {DARK_THEME['border']}; border-radius:5px; padding:6px 10px; margin-bottom:6px; font-size:17px; font-weight:700; display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px;">
                <span>Call墙 Top3: {agg_c_str}</span><span>{info_note}</span><span>Put墙 Top3: {agg_p_str}</span>
            </div>
            <div style="position:relative; display:flex; width:100%; height:{total_inner_h}px; background:#ffffff;">
                <div style="width:{left_axis_w}px; flex-shrink:0; border-right:2px solid {DARK_THEME['divider']}; display:flex; flex-direction:column; box-sizing:border-box; background:#ffffff;">
                    <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:16px; background:#f1f5f9; color:#0f172a;"><span>{left_top_title}</span></div>
                    <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:16px; color:#0f172a;"><span>上3档 Call</span></div>
                    <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:15px; color:#15803d; background:#f0fdf4;">EM +</div>
                    <div style="height:{svg_h}px; position:relative; border-bottom:1px solid {DARK_THEME['border']}; background:#ffffff;">{y_ticks_html}</div>
                    <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:15px; color:#b91c1c; background:#fef2f2;">EM -</div>
                    <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:16px; color:#0f172a;"><span>下3档 Put</span></div>
                    <div style="height:{footer_h}px; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:16px; background:#f1f5f9; color:#0f172a;"><span>{left_bot_title}</span></div>
                </div>
                <div style="position:relative; display:grid; grid-template-columns:repeat({layout_cols}, minmax({col_unit}px, 1fr)); flex:1; min-width:0; background:#ffffff;">
                    {cols_html}
                    <div style="position:absolute; top:{svg_top_in_grid}px; left:0; width:{total_chart_w}px; height:{svg_h}px; pointer-events:none;">
                        <svg width="{total_chart_w}" height="{svg_h}" viewBox="0 0 {total_chart_w} {svg_h}" style="width:{total_chart_w}px; height:{svg_h}px; display:block;" xmlns="http://www.w3.org/2000/svg">{svg_elements}</svg>
                    </div>
                </div>
            </div>
        </div>
    </div>
    """
    return html_str, total_inner_h + 165


def build_above_expiration_3d_1d_4exp_html(symbol: str, spot: float, annual_vol: float = 0.35) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_3d_1d_4exp(symbol, spot, n_future_exp=4, annual_vol=annual_vol)
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=int(st.session_state.get("calc_refresh_nonce", 0)))
    er_banner = f"📊 {symbol} 下次财报日：{er_info['next_date']}（距今 {er_info['days_until']} 天）" if er_info.get("next_date") else f"📊 {symbol} 财报日：暂无公开日历"
    info_note = f"前3列：过去3交易日；第4列：今日({datetime.today().strftime('%d/%m')})；后4列：最近4个到期日"
    return _render_matrix_style_html(
        symbol=symbol, spot=spot, cols_data=cols_data, agg_walls=agg_walls, status_msg=status_msg,
        cache_time=cache_time, prev_date_str=prev_date_str, title_prefix=f"📊 {symbol} 3日·今日·4到期日多空墙",
        left_top_title="日期/CW", left_bot_title="日期/PW", info_note=info_note, earnings_banner_txt=er_banner,
    )


def build_expiration_wall_matrix_html(symbol: str, spot: float, max_cols: int = 8, annual_vol: float = 0.35) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_real_expirations(symbol, spot, max_cols=max_cols, start_after_day_key="2026-12-11", min_start_day_key="2026-12-14", annual_vol=annual_vol)
    info_note = f"真实未到期日链 (共 {len(cols_data)} 期)"
    return _render_matrix_style_html(
        symbol=symbol, spot=spot, cols_data=cols_data, agg_walls=agg_walls, status_msg=status_msg,
        cache_time=cache_time, prev_date_str=prev_date_str, title_prefix=f"📊 {symbol} 全到期日多空墙分布图",
        left_top_title="到期日/CW", left_bot_title="到期日/PW", info_note=info_note,
    )


# ==================== 监控提醒弹窗栏 ====================

def render_alert_popup_banner(rows_summary: list[dict[str, Any]]) -> None:
    drop_thresh = float(st.session_state.get("alert_drop_pct", -3.5))
    rsi_ob = float(st.session_state.get("alert_rsi_overbought", 70.0))
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    today_d = datetime.today().date()
    alerts: list[str] = []

    for r in rows_summary:
        sym = r["symbol"]
        chg_pct = float(r.get("chg_pct", 0.0))
        rsi_v = float(r.get("rsi", 50.0))
        if chg_pct <= drop_thresh:
            alerts.append(f"<b>{sym}</b> 今日大跌 <b>{chg_pct:+.2f}%</b>（跌破 {drop_thresh:.1f}% 阈值）")
        if rsi_v >= rsi_ob:
            alerts.append(f"<b>{sym}</b> RSI 达 <b>{rsi_v:.1f}</b>（高于 {rsi_ob:.0f} 超买区）")
        elif rsi_v <= 30.0:
            alerts.append(f"<b>{sym}</b> RSI 跌至 <b>{rsi_v:.1f}</b>（进入超卖低吸关注区）")

        er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
        d_until = er_info.get("days_until")
        if d_until is not None and 0 <= d_until <= 7:
            alerts.append(f"<b>{sym}</b> 财报日临近：<b>{er_info['next_date']}</b>（仅剩 {d_until} 天）")

        news_list = fetch_news_items(sym, refresh_nonce=nonce)
        neg_today = [n for n in news_list if n.get("is_breaking_neg") and n.get("is_today")]
        if neg_today:
            alerts.append(f"<b>{sym}</b> 今日突发利空快讯：{neg_today[0]['title'][:65]}...")

    if alerts:
        items_html = "<br>".join([f"• {a}" for a in alerts[:6]])
        st.markdown(
            f"<div class='alert-popup-bar'>"
            f"<div class='alert-popup-title'>🚨 实时风险与机会提醒弹窗（共 {len(alerts)} 条触发 · {today_d.strftime('%Y-%m-%d')}）</div>"
            f"<div class='alert-popup-body'>{items_html}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<div class='alert-calm-bar'>"
            f"✅ 监控状态正常（阈值：单日跌幅 ≤ {drop_thresh:.1f}% | RSI ≥ {rsi_ob:.0f} | 财报 ≤ 7 天 | 当日重大利空），当前自选股无异常告警。"
            f"</div>",
            unsafe_allow_html=True,
        )


# ==================== 顶部导航栏 ====================

def render_top_nav():
    st.markdown(
        f"""
        <div class="top-bar">
            <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap;">
                <span class="brand-title">CAPITAL QUANT v2</span>
                <span class="live-badge">● 自动同步中 · 每 11 分钟刷新</span>
            </div>
            <div style="font-size:18px; color:#cbd5e1; white-space:nowrap;">
                活跃标的: <b style="color:#60a5fa;">{st.session_state.selected_ticker}</b> | 周期: <b>{st.session_state.chart_period}</b>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4, c5 = st.columns([1.2, 1.35, 1.35, 1.35, 0.95])
    if c1.button("Market Watch", key="nav_mw", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()
    if c2.button("Stock Analysis", key="nav_sa", use_container_width=True):
        st.session_state.page = "Stock Analysis"
        st.rerun()
    if c3.button("Order Builder", key="nav_ob", use_container_width=True):
        st.session_state.page = "Order Builder"
        st.rerun()
    if c4.button("14 因子分析", key="nav_f14", use_container_width=True):
        st.session_state.page = "14 Factor Radar"
        st.rerun()
    if c5.button("刷新", key="nav_rf", use_container_width=True):
        st.cache_data.clear()
        reset_ticker_isolated_store()
        bump_calc_nonce()
        st.rerun()


# ==================== PAGE 1: Market Watch ====================

@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_market_watch():
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    now_dt = datetime.today()

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    col_in, col_add, col_t1, col_t2, col_t3 = st.columns([2.1, 1.0, 1.0, 1.0, 1.1])
    new_sym = col_in.text_input("添加代码", placeholder="输入代码如 PLTR, SMCI", label_visibility="collapsed", key="mw_add_input")
    if col_add.button("添加", key="mw_add_btn", use_container_width=True):
        sym = add_persisted_ticker(new_sym)
        if sym:
            select_ticker_with_natal_first(sym)
            st.rerun()

    st.session_state.alert_drop_pct = col_t1.number_input("跌幅告警(%)", min_value=-20.0, max_value=-0.5, value=float(st.session_state.alert_drop_pct), step=0.5, format="%.1f", key="mw_drop_th")
    st.session_state.alert_rsi_overbought = col_t2.number_input("RSI超买阈值", min_value=55.0, max_value=95.0, value=float(st.session_state.alert_rsi_overbought), step=1.0, format="%.0f", key="mw_rsi_th")
    st.session_state.use_live_api = col_t3.toggle("实时行情", value=st.session_state.use_live_api, key="mw_live_toggle")
    st.markdown("</div>", unsafe_allow_html=True)

    rows_summary = []
    for sym in st.session_state.tickers:
        natal_s = step1_resolve_individual_stock_fundamentals(sym, ref_dt=now_dt)
        m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
        price, prev, ma20 = float(m["price"]), float(m["prev"]), float(m["ma20"])
        chg_pct = ((price - prev) / prev) * 100 if prev else 0.0
        trend_tag = "🟢多头" if price >= ma20 else "🔴弱势"
        rows_summary.append({
            "symbol": sym, "price": price, "prev": prev, "chg_pct": chg_pct, "ma20": ma20,
            "ma50": float(m["ma50"]), "ma200": float(m["ma200"]), "pe": m.get("pe"),
            "high52": float(m["high52"]), "low52": float(m["low52"]), "rsi": float(m["rsi"]),
            "mcap": m.get("mcap", "—"), "trend_tag": trend_tag,
            "elem": natal_s["element"], "src": m.get("src", "YF"),
        })

    render_alert_popup_banner(rows_summary)

    th_html = "".join(
        f"<th>{h}</th>"
        for h in ["代码", "五行", "现价", "昨收", "涨跌%", "MA20", "MA50", "MA200", "PE", "52W高/低", "RSI", "趋势/源"]
    )
    tr_list: list[str] = []
    for r in rows_summary:
        chg_c = "#4ade80" if r["chg_pct"] >= 0 else "#f87171"
        pe_s = f"{r['pe']:.1f}" if _parse_float_clean(r["pe"]) is not None else "—"
        hl_s = f"{r['high52']:.1f}/{r['low52']:.1f}"
        tr_list.append(
            f"<tr>"
            f"<td><b>{r['symbol']}</b></td>"
            f"<td>{r['elem']}</td>"
            f"<td>${r['price']:.2f}</td>"
            f"<td>${r['prev']:.2f}</td>"
            f"<td style='color:{chg_c};'>{r['chg_pct']:+.2f}%</td>"
            f"<td>{r['ma20']:.2f}</td>"
            f"<td>{r['ma50']:.2f}</td>"
            f"<td>{r['ma200']:.2f}</td>"
            f"<td>{pe_s}</td>"
            f"<td>{hl_s}</td>"
            f"<td>{r['rsi']:.1f}</td>"
            f"<td>{r['trend_tag']}·{r['src']}</td>"
            f"</tr>"
        )

    st.markdown(f"<div class='mw-table-wrap'><table class='mw-grid'><thead><tr>{th_html}</tr></thead><tbody>{''.join(tr_list)}</tbody></table></div>", unsafe_allow_html=True)

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    for row_start in range(0, len(rows_summary), 5):
        chunk = rows_summary[row_start: row_start + 5]
        cols_btn = st.columns(5)
        for idx_c, r_item in enumerate(chunk):
            sym_b = r_item["symbol"]
            if cols_btn[idx_c].button(f"分析 {sym_b}", key=f"mw_go_{sym_b}", use_container_width=True):
                select_ticker_with_natal_first(sym_b, target_page="Stock Analysis")
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== PAGE 2: Stock Analysis ====================

@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_stock_analysis():
    sym = st.session_state.selected_ticker
    natal_profile = step1_resolve_individual_stock_fundamentals(sym)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    spot, prev = float(m["price"]), float(m["prev"])
    annual_vol = float(m.get("annual_vol", 0.35) or 0.35)
    chg, chg_pct = spot - prev, ((spot - prev) / prev) * 100 if prev else 0.0
    chg_color = "#4ade80" if chg >= 0 else "#f87171"

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    h1, h2 = st.columns([3.8, 2.2])
    h1.markdown(
        f"<div style='display:flex; flex-wrap:wrap; align-items:baseline; gap:12px;'>"
        f"<span style='font-size:34px; font-weight:800; color:#f8fafc;'>{sym}</span>"
        f"<span style='font-size:21px; color:#93c5fd; font-weight:700;'>[{natal_profile['element']} · {natal_profile['ganzhi']}日]</span>"
        f"<span style='font-size:31px; font-weight:800; color:#f8fafc;'>${spot:.2f}</span>"
        f"<span style='font-size:21px; font-weight:700; color:{chg_color};'>{chg:+.2f} ({chg_pct:+.2f}%)</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with h2:
        _render_ticker_step_controls(sym, key_prefix="sa_top_step")

    b_col1, b_col2, b_col3, b_col4, b_col5 = st.columns([1.2, 1.3, 1.5, 1.3, 1.3])
    if b_col1.button("移除自选", key=f"sa_rm_{sym}", use_container_width=True):
        next_sym = remove_persisted_ticker(sym)
        select_ticker_with_natal_first(next_sym, target_page="Market Watch")
        st.rerun()
    if b_col2.button("多空墙开关", key=f"sa_wall_{sym}", use_container_width=True):
        st.session_state.show_walls = not st.session_state.show_walls
        st.rerun()
    if b_col3.button("14 因子分析", key=f"sa_f14_{sym}", use_container_width=True):
        st.session_state.page = "14 Factor Radar"
        st.rerun()
    if b_col4.button("下单计算器", key=f"sa_ob_{sym}", use_container_width=True):
        st.session_state.page = "Order Builder"
        st.rerun()
    if b_col5.button("返回监控", key=f"sa_mw_{sym}", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    p_cols = st.columns(7)
    for idx_p, p_lbl in enumerate(["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]):
        if p_cols[idx_p].button(p_lbl, key=f"sa_p_{p_lbl}_{sym}", use_container_width=True):
            st.session_state.chart_period = p_lbl
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    cols_top_3d1d4e, _, _, _, _, _, _ = pull_and_filter_3d_1d_4exp(sym, spot, n_future_exp=4, annual_vol=annual_vol)
    compute_14_factors_bundle(sym, m, cols_top_3d1d4e, natal_profile, er_info)

    above_html, above_height = build_above_expiration_3d_1d_4exp_html(sym, spot, annual_vol=annual_vol)
    st.components.v1.html(above_html, height=above_height, scrolling=False)

    cols_exp, _, _, _, _, _, _ = pull_and_filter_real_expirations(sym, spot, max_cols=8, start_after_day_key="2026-12-11", min_start_day_key="2026-12-14", annual_vol=annual_vol)
    sig_exp = _evaluate_option_expiration_signal(sym, spot, m, cols_exp, er_info)

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    st.markdown(f"<div style='background:{sig_exp['bg']}; border-left:4px solid {sig_exp['border']}; padding:9px 12px; border-radius:6px; margin-bottom:8px;'><span style='font-size:20px; font-weight:800; color:{sig_exp['color']};'>{sig_exp['badge']}</span> <span style='font-size:18px; color:#f8fafc;'>{sig_exp['detail']}</span></div>", unsafe_allow_html=True)
    df_hist = _align_df_to_current_window(fetch_history_df(sym, st.session_state.chart_period, spot, refresh_nonce=nonce), max_rows=45)
    fig = go.Figure()
    dt_x_main = pd.to_datetime(df_hist["Date"]).dt.strftime("%m/%d")
    fig.add_trace(go.Scatter(x=dt_x_main, y=df_hist["Close"], mode="lines", name="Price", line=dict(color="#38bdf8", width=2.6), fill="tozeroy", fillcolor="rgba(56, 189, 248, 0.14)"))
    fig.update_xaxes(type="category", tickmode="auto", nticks=9)
    if st.session_state.show_walls:
        cw_ref = next((float(c["call_wall"]) for c in cols_exp if _parse_float_clean(c.get("call_wall")) is not None), round(spot * 1.07, 1))
        pw_ref = next((float(c["put_wall"]) for c in cols_exp if _parse_float_clean(c.get("put_wall")) is not None), round(spot * 0.93, 1))
        fig.add_hline(y=cw_ref, line_dash="dash", line_color="#4ade80", annotation_text=f"Call墙 ${cw_ref:g}")
        fig.add_hline(y=pw_ref, line_dash="dash", line_color="#f87171", annotation_text=f"Put墙 ${pw_ref:g}")
    fig.update_layout(template="plotly_dark", paper_bgcolor="#061430", plot_bgcolor="#07193d", height=320, margin=dict(l=14, r=14, t=24, b=28), showlegend=False, font=dict(size=18, color="#f8fafc"))
    st.plotly_chart(fig, use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    matrix_html, matrix_height = build_expiration_wall_matrix_html(sym, spot, max_cols=8, annual_vol=annual_vol)
    st.components.v1.html(matrix_html, height=matrix_height, scrolling=False)

    render_entry_exit_execution_chart(symbol=sym, spot_price=spot, m_data=m, cols_data=cols_top_3d1d4e)

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    st.markdown("<div class='card-header' style='color:#60a5fa;'>🧭 顺月五行推演与节气干支对照</div>", unsafe_allow_html=True)
    now_dt = datetime.today()
    c_cfg1, c_cfg2, c_cfg3, c_cfg4 = st.columns([1.4, 1.3, 1.3, 1.2])
    b_auto_str, _ = auto_find_company_birthday(sym)
    bday_in = c_cfg1.text_input("公司出生日", value=b_auto_str, key=f"sa_bday_{sym}")
    el_opts = ["自动", "木", "火", "土", "金", "水"]
    cur_el_ov = st.session_state.get("stock_custom_elements", {}).get(sym, "自动")
    picked_el = c_cfg2.selectbox("个股五行", options=el_opts, index=el_opts.index(cur_el_ov) if cur_el_ov in el_opts else 0, key=f"sa_el_{sym}")
    nm_picked = c_cfg3.selectbox("推演月数", options=[6, 12], index=1 if int(st.session_state.get("energy_num_months", 12)) == 12 else 0, key=f"sa_nm_{sym}")
    if c_cfg4.button("重算五行", key=f"sa_recalc_{sym}", use_container_width=True):
        if picked_el == "自动":
            st.session_state["stock_custom_elements"].pop(sym, None)
        else:
            st.session_state["stock_custom_elements"][sym] = picked_el
        st.session_state["energy_num_months"] = int(nm_picked)
        step1_resolve_individual_stock_fundamentals(sym, custom_date=bday_in, ref_dt=now_dt)
        bump_calc_nonce()
        st.rerun()

    natal = step1_resolve_individual_stock_fundamentals(sym, custom_date=bday_in, ref_dt=now_dt)
    st.markdown(
        f"<div style='font-size:18px; color:#cbd5e1; margin:6px 0 8px 0;'>"
        f"八字干支：年柱 <b>{natal['birth_year_ganzhi']}</b> · 月柱 <b>{natal['birth_month_ganzhi']}</b> · 日柱 <b>{natal['ganzhi']}</b> ｜ <b>{natal['wuxing_positioning']}</b>"
        f"</div>",
        unsafe_allow_html=True,
    )
    figs_energy, trend_info = _build_dual_calendar_aligned_figs(
        tk=sym, sel=natal["element"], bym=f"{now_dt.year:04d}-{now_dt.month:02d}",
        nm=int(nm_picked), refresh_nonce=int(st.session_state.get("calc_refresh_nonce", 0)),
        natal_branches=natal.get("natal_branches", ()), rsi_val=float(m.get("rsi", 50.0) or 50.0),
    )
    st.markdown(f"<div style='background:{trend_info['bg']}; border-left:4px solid {trend_info['border']}; padding:8px 12px; border-radius:6px; margin-bottom:8px;'><span style='font-size:19px; font-weight:800; color:{trend_info['color']};'>{trend_info['badge']}</span> <span style='font-size:17px; color:#f8fafc;'>{trend_info['detail']}</span></div>", unsafe_allow_html=True)
    for f_eng in figs_energy:
        st.pyplot(f_eng, use_container_width=True)
        plt.close(f_eng)
    st.plotly_chart(_build_12m_holiday_cycle_fig(sym, natal["element"], spot, annual_vol=annual_vol, natal_branches=natal.get("natal_branches", ())), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.markdown(f"<div class='metric-box'><div class='metric-label'>昨收 Prev</div><div class='metric-val'>${prev:.2f}</div></div>", unsafe_allow_html=True)
    mc2.markdown(f"<div class='metric-box'><div class='metric-label'>52W 区间</div><div class='metric-val'>${m['low52']:.1f}-${m['high52']:.1f}</div></div>", unsafe_allow_html=True)
    mc3.markdown(f"<div class='metric-box'><div class='metric-label'>市值 / PE</div><div class='metric-val'>{m['mcap']} / {m['pe'] or '—'}</div></div>", unsafe_allow_html=True)
    mc4.markdown(f"<div class='metric-box'><div class='metric-label'>RSI(14)</div><div class='metric-val'>{m['rsi']}</div></div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== PAGE 3: Order Builder ====================

def render_order_builder():
    sym = st.session_state.selected_ticker
    natal = step1_resolve_individual_stock_fundamentals(sym)
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    spot = float(m["price"])
    prev_close = float(m.get("prev", spot) or spot)
    ann_vol = float(m.get("annual_vol", 0.35) or 0.35)
    cols_top, _, _, _, _, _, _ = pull_and_filter_3d_1d_4exp(sym, spot, n_future_exp=4, annual_vol=annual_vol)
    linked = compute_14_factors_bundle(sym, m, cols_top, natal, er_info)

    ob_h1, ob_h2 = st.columns([3.8, 2.2])
    ob_h1.markdown(
        f"<div style='font-size:30px; font-weight:800; color:#f8fafc; line-height:1.25;'>"
        f"⚙️ Order Builder — <span style='color:#60a5fa;'>{sym}</span>"
        f"<span style='font-size:21px; color:#fbbf24;'> · 现价 ${spot:.2f} · 昨收 ${prev_close:.2f} · {linked['vol_tier']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )
    with ob_h2:
        _render_ticker_step_controls(sym, key_prefix="ob_top_step")

    nav_ob1, nav_ob2 = st.columns([1.8, 4.2])
    if nav_ob1.button("返回 Stock Analysis", key="ob_back_sa", use_container_width=True):
        st.session_state.page = "Stock Analysis"
        st.rerun()
    nav_ob2.markdown(
        f"<div style='font-size:19px; color:#cbd5e1; padding-top:10px;'>14因子均分 <b>{linked['composite_score']:.1f}</b> · {linked['window_status']}</div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    col_l, col_r = st.columns([1.15, 1.35])
    with col_l:
        budget = st.number_input("单笔总资金 ($)", min_value=500.0, max_value=2000000.0, value=10000.0, step=500.0)
        b1_pct = st.number_input("买1档幅度 (%)", min_value=-25.0, max_value=-0.5, value=float(linked["b1_pct"]), step=0.5, format="%.1f")
        b2_pct = st.number_input("买2档幅度 (%)", min_value=-35.0, max_value=-1.0, value=float(linked["b2_pct"]), step=0.5, format="%.1f")
        b3_pct = st.number_input("买3档深水幅度 (%)", min_value=-45.0, max_value=-2.0, value=float(linked["b3_pct"]), step=0.5, format="%.1f")
        trail_pct = st.number_input("剩余40% Trailing Stop (%)", min_value=1.0, max_value=35.0, value=float(linked["trail_pct"]), step=0.5, format="%.1f")

    b1_p = round(spot * (1 + b1_pct / 100.0), 2)
    b2_p = round(spot * (1 + b2_pct / 100.0), 2)
    b3_p = round(spot * (1 + b3_pct / 100.0), 2)
    tp1_p = round(b1_p * 1.10, 2)
    tp2_p = round(b1_p * 1.18, 2)
    stop_p = round(b1_p * 0.90, 2)
    total_shares = int(budget // b1_p) if b1_p > 0 else 0

    with col_r:
        rows_tr = (
            f"<tr><td>买1档 (40%)</td><td>{b1_pct:+.1f}%</td><td>${b1_p:.2f}</td><td>{int(total_shares * 0.4)} 股</td></tr>"
            f"<tr><td>买2档 (35%)</td><td>{b2_pct:+.1f}%</td><td>${b2_p:.2f}</td><td>{int(total_shares * 0.35)} 股</td></tr>"
            f"<tr><td>买3档深水 (25%)</td><td>{b3_pct:+.1f}%</td><td>${b3_p:.2f}</td><td>{max(0, total_shares - int(total_shares * 0.4) - int(total_shares * 0.35))} 股</td></tr>"
            f"<tr class='ladder-base'><td>止盈1 (30%)</td><td>+10.0%</td><td>${tp1_p:.2f}</td><td>{int(total_shares * 0.3)} 股</td></tr>"
            f"<tr class='ladder-base'><td>止盈2 (30%)</td><td>+18.0%</td><td>${tp2_p:.2f}</td><td>{int(total_shares * 0.3)} 股</td></tr>"
            f"<tr><td>剩余底仓 (40%)</td><td>Trailing {trail_pct:.1f}%</td><td>动态追踪</td><td>{max(0, total_shares - 2 * int(total_shares * 0.3))} 股</td></tr>"
            f"<tr class='ladder-stop'><td>硬止损参考</td><td>-10.0%</td><td>${stop_p:.2f}</td><td>全仓保护</td></tr>"
        )
        st.markdown(
            f"<table class='ladder-grid'><thead><tr><th>档位</th><th>幅度</th><th>价格</th><th>股数</th></tr></thead><tbody>{rows_tr}</tbody></table>",
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

    render_entry_exit_execution_chart(symbol=sym, spot_price=spot, m_data=m, cols_data=cols_top)


# ==================== 主入口 ====================

render_top_nav()
if st.session_state.page == "Market Watch":
    render_market_watch()
elif st.session_state.page == "Stock Analysis":
    render_stock_analysis()
elif st.session_state.page == "Order Builder":
    render_order_builder()
elif st.session_state.page == "14 Factor Radar":
    render_14_factor_radar_page()
