import base64
import calendar
import datetime as dt_mod
import hashlib
import hmac
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

try:
    from lunar_python import Solar as _LunarSolar
    HAS_LUNAR_PY = True
except Exception:
    _LunarSolar = None
    HAS_LUNAR_PY = False

try:
    import yfinance as yf
    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False


def _ensure_matplotlib_cjk_font() -> str:
    """优先加载纤细/常规中文字体文件，确保 Linux 容器下稳定显示中文与瘦体效果"""
    candidate_files = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Light.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Light.otf",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    ]

    font_dirs = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts")]
    for fdir in font_dirs:
        if not os.path.isdir(fdir):
            continue
        for root_d, _, files in os.walk(fdir):
            for fn in files:
                low = fn.lower()
                if low.endswith((".ttf", ".ttc", ".otf")) and any(
                    k in low for k in ("cjk", "noto", "wqy", "han", "fallback", "pingfang", "yahei", "simhei", "light")
                ):
                    full_p = os.path.join(root_d, fn)
                    if full_p not in candidate_files:
                        candidate_files.append(full_p)

    for fpath in candidate_files:
        if os.path.isfile(fpath):
            try:
                fm.fontManager.addfont(fpath)
                prop = fm.FontProperties(fname=fpath)
                fname = prop.get_name()
                if fname:
                    plt.rcParams["font.sans-serif"] = [fname, "DejaVu Sans"]
                    plt.rcParams["font.weight"] = "normal"
                    plt.rcParams["axes.unicode_minus"] = False
                    return fname
            except Exception:
                continue

    try:
        subprocess.run(["fc-cache", "-f"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except Exception:
        pass

    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Micro Hei", "DejaVu Sans"]
    plt.rcParams["font.weight"] = "normal"
    plt.rcParams["axes.unicode_minus"] = False
    return "fallback"


_ensure_matplotlib_cjk_font()

st.set_page_config(page_title="CAPITAL QUANT v2", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
    .block-container { padding: 0.25rem 0.25rem 0.6rem 0.25rem !important; max-width: 100% !important; width: 100% !important; }
    html, body, [class*="css"] { font-size: 23px !important; font-weight: 400; }
    .stApp { background: radial-gradient(circle at top center, #0a2558 0%, #040d21 65%, #020712 100%) !important; color: #fff !important; }
    header, footer, #MainMenu {visibility: hidden;}
    div[data-testid="stVerticalBlock"] > div { gap: 0.35rem !important; }
    div[data-testid="stIFrame"], iframe { width: 100% !important; max-width: 100% !important; }
    .top-bar { background: linear-gradient(90deg, #061533, #0c275e, #061533); border: 1px solid #2563eb; border-radius: 8px; padding: 9px 14px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }
    .brand-title { font-size: 32px !important; font-weight: 600; color: #fff; letter-spacing: 0.3px; }
    .live-badge { color: #4ade80; font-weight: 500; font-size: 21px !important; }
    .card-header { font-size: 23px !important; font-weight: 500; color: #93c5fd; border-bottom: 1px solid #1e3a8a; padding-bottom: 4px; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.2px; }
    .module-container { background: rgba(6, 20, 48, 0.85); border: 1px solid #2563eb; border-radius: 10px; padding: 8px 4px; margin-bottom: 8px; width: 100% !important; box-shadow: 0 3px 10px rgba(0,0,0,0.25); }
    div.stButton > button { background: linear-gradient(180deg, #2563eb, #1d4ed8) !important; color: #fff !important; border: 1px solid #60a5fa !important; border-radius: 6px !important; font-size: 23px !important; font-weight: 500 !important; padding: 7px 12px !important; }
    .stTextInput input, .stNumberInput input, div[data-baseweb="select"] > div { background-color: #07193d !important; color: #fff !important; border: 1px solid #3b82f6 !important; font-size: 23px !important; }
    div[data-testid="stDataFrame"] { border: 1px solid #2563eb !important; border-radius: 8px !important; background-color: #061430 !important; width: 100% !important; }
    div[data-testid="stDataFrame"] th,
    div[data-testid="stDataFrame"] [role="columnheader"],
    div[data-testid="stDataFrame"] [role="gridcell"] {
        padding-left: 5px !important;
        padding-right: 5px !important;
    }
    .metric-box { background: #061430; border: 1px solid #2563eb; border-radius: 8px; padding: 11px 12px; text-align: center; }
    .metric-label { font-size: 19px !important; color: #93c5fd; margin-bottom: 3px; font-weight: 500; }
    .metric-val { font-size: 32px !important; font-weight: 600; color: #fff; }
</style>
""", unsafe_allow_html=True)

DARK_THEME = {
    "card_bg": "#ffffff",
    "cell_bg": "#ffffff",
    "past_bg": "#f1f5f9",
    "today_bg": "rgba(56, 189, 248, 0.14)",
    "focus_col_bg": "rgba(250, 204, 21, 0.22)",
    "border": "#cbd5e1",
    "divider": "#2563eb",
    "grid": "#e2e8f0",
    "text_main": "#0f172a",
    "text_muted": "#475569",
    "call_green": "#16a34a",
    "call_hi_bg": "#dcfce7",
    "put_red": "#dc2626",
    "put_hi_bg": "#fee2e2",
    "spot_black": "#0f172a",
    "mp_blue": "#2563eb",
}


def _get_secret_or_env(key: str) -> str:
    val = os.getenv(key, "")
    try:
        if key in st.secrets and str(st.secrets[key]).strip():
            val = str(st.secrets[key])
    except Exception:
        pass
    return val.strip()


def _require_owner_access() -> None:
    expected = _get_secret_or_env("APP_ACCESS_PASSWORD")
    if not expected:
        return
    if st.session_state.get("cq_authenticated") is True:
        return

    st.markdown("<div class='top-bar'><div class='brand-title'>CAPITAL QUANT v2</div><div class='live-badge'>Private Terminal Lock</div></div>", unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown("<div class='module-container' style='margin-top: 40px;'>", unsafe_allow_html=True)
        st.markdown("<div class='card-header'>🔒 PRIVATE ACCESS REQUIRED</div>", unsafe_allow_html=True)
        entered = st.text_input("访问密码", type="password", placeholder="输入访问密码解锁终端")
        if st.button("解锁进入", use_container_width=True):
            if hmac.compare_digest(entered.strip(), expected):
                st.session_state["cq_authenticated"] = True
                st.rerun()
            else:
                st.error("密码不正确")
        st.markdown("</div>", unsafe_allow_html=True)
    st.stop()


_require_owner_access()

DEFAULT_TICKERS = ["NVDA", "GOOGL", "TSM", "AMD", "MSFT", "META", "AMZN", "AAPL", "ASML", "TSLA", "CBRS", "SPCX", "CEG", "SMCI", "MPWR", "MRVL", "NFLX", "QQQ", "VUAG.L", "EQQQ.L", "NG.L"]

FALLBACK_DATA = {
    "NG.L": {"name": "National Grid", "price": 1279.00, "prev": 1267.00, "pe": 16.1, "mcap": "85.3B"},
    "NVDA": {"name": "NVIDIA", "price": 125.53, "prev": 145.98, "pe": 13.5, "mcap": "3.03T"},
    "GOOGL": {"name": "Alphabet", "price": 284.30, "prev": 282.54, "pe": 15.1, "mcap": "3.54T"},
    "TSM": {"name": "TSMC", "price": 318.71, "prev": 352.09, "pe": 25.4, "mcap": "2.02T"},
    "AMD": {"name": "AMD", "price": 509.52, "prev": 499.04, "pe": 108.8, "mcap": "825B"},
    "MSFT": {"name": "Microsoft", "price": 458.78, "prev": 484.52, "pe": 28.5, "mcap": "4.06T"},
    "META": {"name": "Meta", "price": 560.84, "prev": 589.15, "pe": 22.0, "mcap": "1.63T"},
    "AMZN": {"name": "Amazon", "price": 246.82, "prev": 259.30, "pe": 21.7, "mcap": "2.81T"},
    "AAPL": {"name": "Apple", "price": 342.56, "prev": 342.37, "pe": 39.1, "mcap": "5.31T"},
    "ASML": {"name": "ASML", "price": 1517.98, "prev": 1424.75, "pe": 37.3, "mcap": "605B"},
    "TSLA": {"name": "Tesla", "price": 304.41, "prev": 338.22, "pe": 418.7, "mcap": "1.21T"},
    "CBRS": {"name": "Cerebras Systems", "price": 102.36, "prev": 101.00, "pe": None, "mcap": "20.7B"},
    "SPCX": {"name": "SpaceX", "price": 139.11, "prev": 137.65, "pe": 233.0, "mcap": "1.87T"},
    "CEG": {"name": "Constellation", "price": 265.50, "prev": 258.00, "pe": 32.5, "mcap": "85B"},
    "SMCI": {"name": "Super Micro", "price": 28.88, "prev": 27.50, "pe": 14.2, "mcap": "16B"},
    "MPWR": {"name": "Monolithic", "price": 1190.46, "prev": 1160.00, "pe": 78.4, "mcap": "57B"},
    "MRVL": {"name": "Marvell", "price": 141.99, "prev": 136.50, "pe": 65.2, "mcap": "122B"},
    "NFLX": {"name": "Netflix", "price": 845.20, "prev": 830.00, "pe": 45.6, "mcap": "362B"},
    "QQQ": {"name": "QQQ ETF", "price": 512.40, "prev": 506.80, "pe": None, "mcap": "ETF"},
    "VUAG.L": {"name": "Vanguard S&P", "price": 108.54, "prev": 107.66, "pe": None, "mcap": "ETF"},
    "EQQQ.L": {"name": "Invesco EQQQ", "price": 405.70, "prev": 402.15, "pe": None, "mcap": "ETF"},
}

STOCK_DB = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "AMZN": "土", "WMT": "土", "COST": "土", "CAT": "土", "HD": "土",
}

STOCK_ELEMENT_DB = {
    **STOCK_DB,
    "CEG": "火", "MPWR": "火", "MRVL": "火", "CBRS": "火", "SPCX": "火",
    "QQQ": "金", "EQQQ.L": "金", "NG.L": "土", "VUAG.L": "土",
}

PRESET_STOCK_BIRTHDAYS = {
    "NVDA": "1993-04-05", "AMD": "1969-05-01", "TSM": "1987-02-21", "ASML": "1984-03-23",
    "MSFT": "1975-04-04", "GOOGL": "1998-09-04", "META": "2004-02-04", "AMZN": "1994-07-05",
    "AAPL": "1976-04-01", "TSLA": "2003-07-01", "NFLX": "1997-08-29", "MRVL": "1995-05-14",
    "MPWR": "1997-08-22", "SMCI": "1993-09-16", "CEG": "1999-04-30", "CBRS": "2016-05-01",
    "SPCX": "2002-03-14", "NG.L": "1990-03-26", "QQQ": "1999-03-10", "VUAG.L": "2019-05-21",
    "EQQQ.L": "2002-12-03",
}

MONTH_6ROW_SPEC = {
    11: ("土-水/水-木=压月", "立冬水起-水月克火", "冬水克制火系科技股", True, 58, 90),
    12: ("水-水-土=破月", "天克地冲-极限防御", "等待极限低点进场", True, 18, 66),
    1:  ("土-水/土-火=金月", "辛丑蓄水-逐步回稳", "资金回流砸盘抽底", False, 48, 72),
    2:  ("木-火/木=旺月", "丁未立春-新局启动", "适合制定年度布局", False, 68, 74),
    3:  ("木-水/木-火=旺月", "癸卯助旺-木生火旺", "春季气聚科技股升", False, 75, 70),
    4:  ("土-木/土-水=刑月", "甲辰财库-高抛低吸", "财报季节高低震荡", False, 70, 76),
    5:  ("火-木/火=害月", "乙巳相害-是非波段", "火旺带动科技冲高", True, 80, 74),
    6:  ("火-火/土=合月", "丙午盛火-顶峰了结", "六合化土获利了结", False, 84, 64),
    7:  ("土-火/土=火土过燥", "丁未燥土-降仓避险", "双土燥热现金出场", True, 66, 50),
    8:  ("金-土/金=冲月", "戊申冲动-洗盘前奏", "秋季洗盘前奏波动", True, 46, 48),
    9:  ("金-土/金水=金旺克木", "己酉金旺-洗盘低谷", "假期回流洗盘抽底", False, 24, 65),
    10: ("土-金/土-火=刑月", "庚戌开库-财库打开", "中旬出场下旬封手", False, 82, 86),
}

NVDA_MONTH_R6_SPEC = {
    11: "贵人助月-波段收官",
    12: "破月防御-极限低吸",
    1:  "岁末蓄水-逐步回温",
    2:  "立春归位-新局启动",
    3:  "木火通明-春季反弹",
    4:  "财库震荡-波段高抛",
    5:  "合约是非-逢高减码",
    6:  "盛夏冲顶-获利了结",
    7:  "火土过燥-降仓避险",
    8:  "秋金暗动-波动加剧",
    9:  "洗盘低谷-黄金坑底",
    10: "财库爆发-月中防回",
}

ELEMENT_MONTH_R6_SPEC = {
    "水": {
        11: "水旺得助-顺势波段",
        12: "破月防御-极限低吸",
        1:  "岁末蓄水-逐步回温",
        2:  "立春泄水-逢高减码",
        3:  "木泄水气-控仓观望",
        4:  "土克水压-分批低吸",
        5:  "财星暗动-高抛低吸",
        6:  "盛火耗水-防冲高回落",
        7:  "燥土克水-降仓避险",
        8:  "秋金生水-回稳吸纳",
        9:  "金水相生-逢低布局",
        10: "财库震荡-波段收官",
    },
    "金": {
        11: "水泄金气-控仓观望",
        12: "破月防御-极限低吸",
        1:  "岁末蓄水-逐步回温",
        2:  "木金相冲-防震荡回撤",
        3:  "金木交战-逢高减码",
        4:  "土生金旺-顺势波段",
        5:  "火克金压-防守为主",
        6:  "盛火炼金-波段高抛",
        7:  "火土克金-降仓避险",
        8:  "秋金归位-主力回流",
        9:  "金旺洗盘-黄金坑底",
        10: "财库开局-逢低吸纳",
    },
    "木": {
        11: "水木相生-顺势波段",
        12: "破月防御-极限低吸",
        1:  "岁末蓄水-逐步回温",
        2:  "立春木旺-新局启动",
        3:  "春木得地-春季反弹",
        4:  "木克土财-波段高抛",
        5:  "木火通明-逢高减码",
        6:  "火旺泄木-防冲顶回落",
        7:  "燥土耗木-降仓避险",
        8:  "秋金克木-防洗盘压制",
        9:  "金旺克木-洗盘低谷",
        10: "财库震荡-分批低吸",
    },
    "土": {
        11: "水耗土气-稳健控仓",
        12: "破月防御-极限低吸",
        1:  "岁末蓄水-逐步回温",
        2:  "春木克土-防震荡回踩",
        3:  "木旺克土-逢高减码",
        4:  "土旺财库-稳健波段",
        5:  "火生土旺-顺势持有",
        6:  "火土相生-波段高抛",
        7:  "火土过燥-降仓避险",
        8:  "土生秋金-控仓观望",
        9:  "金泄土气-逢低吸纳",
        10: "土金相生-波段收官",
    },
}

MONTH_CFG = {
    mo: (
        "丑" if mo == 1 else (
            "寅" if mo == 2 else (
                "卯" if mo == 3 else (
                    "辰" if mo == 4 else (
                        "巳" if mo == 5 else (
                            "午" if mo == 6 else (
                                "未" if mo == 7 else (
                                    "申" if mo == 8 else (
                                        "酉" if mo == 9 else (
                                            "戌" if mo == 10 else (
                                                "亥" if mo == 11 else "子"
                                            )
                                        )
                                    )
                                )
                            )
                        )
                    )
                )
            )
        ),
        (mo + 10) % 12,
        MONTH_6ROW_SPEC[mo][4],
        MONTH_6ROW_SPEC[mo][5],
        MONTH_6ROW_SPEC[mo][0],
        f"{MONTH_6ROW_SPEC[mo][1]} · {MONTH_6ROW_SPEC[mo][2]}",
    )
    for mo in range(1, 13)
}

MASTER_CALENDAR = [
    ("2026-11", 1, "11/26-立冬水起\n(实业口碑爆发)", "土水", 58, 90),
    ("2026-11", 2, "", "水木", 48, 94),
    ("2026-11", 3, "", "水", 42, 95),
    ("2026-11", 4, "", "水", 36, 88),
    ("2026-12", 1, "12/26-天克地冲\n(庚子破月/极限防御)", "水", 22, 72),
    ("2026-12", 2, "", "水", 15, 65),
    ("2026-12", 3, "", "水", 12, 60),
    ("2026-12", 4, "", "水土", 25, 62),
    ("2027-01", 1, "01/27-辛丑蓄水\n(春节前夕回温)", "土水", 40, 68),
    ("2027-01", 2, "", "土", 48, 72),
    ("2027-01", 3, "", "土金", 55, 76),
    ("2027-01", 4, "", "土火", 62, 80),
    ("2027-02", 1, "02/27-丁未立春\n(寅木归位/新局启动)", "木火", 68, 75),
    ("2027-02", 2, "", "木火", 74, 72),
    ("2027-02", 3, "", "木", 76, 70),
    ("2027-02", 4, "", "木火", 72, 68),
    ("2027-03", 1, "03/27-癸卯助旺\n(春季科技反弹波)", "木水", 70, 66),
    ("2027-03", 2, "", "木", 75, 68),
    ("2027-03", 3, "", "木火", 80, 70),
    ("2027-03", 4, "", "木火", 82, 72),
    ("2027-04", 1, "04/27-甲辰财库\n(财报季震荡整理)", "土木", 75, 74),
    ("2027-04", 2, "", "土", 68, 76),
    ("2027-04", 3, "", "土水", 64, 78),
    ("2027-04", 4, "", "土火", 70, 80),
    ("2027-05", 1, "05/27-乙巳相害\n(防合约是非/波段高)", "火木", 78, 76),
    ("2027-05", 2, "", "火", 84, 74),
    ("2027-05", 3, "", "火", 86, 72),
    ("2027-05", 4, "", "火金", 76, 70),
    ("2027-06", 1, "06/27-丙午盛火\n(上半年获利了结区)", "火", 82, 65),
    ("2027-06", 2, "", "火土", 88, 62),
    ("2027-06", 3, "", "火土", 85, 60),
    ("2027-06", 4, "", "火土", 78, 58),
    ("2027-07", 1, "07/27-丁未燥土\n(火土过燥/降仓避险)", "土火", 72, 52),
    ("2027-07", 2, "", "土", 65, 48),
    ("2027-07", 3, "", "土", 60, 45),
    ("2027-07", 4, "", "土金", 55, 42),
    ("2027-08", 1, "08/27-戊申冲动\n(寅申相冲/波动加剧)", "金土", 52, 45),
    ("2027-08", 2, "", "金", 45, 48),
    ("2027-08", 3, "", "金", 38, 52),
    ("2027-08", 4, "", "金", 35, 55),
    ("2027-09", 1, "09/27-己酉金旺\n(秋季洗盘黄金坑)", "金土", 28, 60),
    ("2027-09", 2, "", "金", 22, 65),
    ("2027-09", 3, "", "金", 25, 70),
    ("2027-09", 4, "", "金水", 34, 75),
    ("2027-10", 1, "10/27-庚戌开库\n(Q4财报季主升浪)", "土金", 68, 82),
    ("2027-10", 2, "", "土火", 82, 88),
    ("2027-10", 3, "", "土火", 88, 92),
    ("2027-10", 4, "", "土", 74, 94),
    ("2027-11", 1, "11/27-辛亥六合\n(贵人合局/实业巅峰)", "水金", 65, 96),
    ("2027-11", 2, "", "水木", 70, 95),
    ("2027-11", 3, "", "水木", 72, 92),
    ("2027-11", 4, "", "水", 66, 90),
]

BIRTHDAY_CACHE_FILE = Path("company_birthdays_cache.json")
OI_SNAPSHOT_FILE = Path("oi_daily_snapshots.json")
EARNINGS_CACHE_FILE = Path("earnings_dates_cache.json")

if "page" not in st.session_state:
    st.session_state["page"] = "Market Watch"

if "tickers" not in st.session_state:
    saved_t = st.query_params.get("watchlist", "")
    if saved_t:
        st.session_state["tickers"] = [x.strip().upper() for x in saved_t.split(",") if x.strip()]
    else:
        st.session_state["tickers"] = DEFAULT_TICKERS.copy()

if "selected_ticker" not in st.session_state:
    st.session_state["selected_ticker"] = st.session_state["tickers"][0] if st.session_state["tickers"] else "NVDA"

if "use_live_api" not in st.session_state:
    st.session_state["use_live_api"] = True

if "chart_period" not in st.session_state:
    st.session_state["chart_period"] = "6个月"

if "show_walls" not in st.session_state:
    st.session_state["show_walls"] = True

if "show_all_strikes" not in st.session_state:
    st.session_state["show_all_strikes"] = False

if "opt_persistent_cache" not in st.session_state:
    st.session_state["opt_persistent_cache"] = {}

if "oi_prev_day_store" not in st.session_state:
    st.session_state["oi_prev_day_store"] = {}

if "per_ticker_core_store" not in st.session_state:
    st.session_state["per_ticker_core_store"] = {}

if "stock_birthdays" not in st.session_state:
    st.session_state["stock_birthdays"] = PRESET_STOCK_BIRTHDAYS.copy()

if "stock_birthday_sources" not in st.session_state:
    st.session_state["stock_birthday_sources"] = {k: "内置出生日" for k in PRESET_STOCK_BIRTHDAYS}

if "stock_custom_elements" not in st.session_state:
    st.session_state["stock_custom_elements"] = {}

if "energy_num_months" not in st.session_state:
    st.session_state["energy_num_months"] = 12

if "calc_refresh_nonce" not in st.session_state:
    st.session_state["calc_refresh_nonce"] = 0


def _parse_birthday_str(b_str: str, symbol_seed: str) -> tuple[datetime, str]:
    raw = str(b_str or "").strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            dt_p = datetime.strptime(raw, fmt)
            return dt_p, f"出生日 {dt_p.strftime('%Y-%m-%d')}"
        except Exception:
            continue
    digest = hashlib.sha256(f"ISOLATED_BIRTHDAY::{symbol_seed}".encode("utf-8")).hexdigest()
    day_offset = int(digest[:8], 16) % 14000
    dt_fb = datetime(1985, 1, 1) + timedelta(days=day_offset)
    return dt_fb, f"独立定盘出生日 {dt_fb.strftime('%Y-%m-%d')}"


def _load_birthday_cache() -> dict[str, dict[str, str]]:
    if BIRTHDAY_CACHE_FILE.exists():
        try:
            data = json.loads(BIRTHDAY_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_birthday_cache(cache: dict[str, dict[str, str]]) -> None:
    try:
        BIRTHDAY_CACHE_FILE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _load_earnings_cache() -> dict[str, dict[str, Any]]:
    if EARNINGS_CACHE_FILE.exists():
        try:
            data = json.loads(EARNINGS_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_earnings_cache(cache: dict[str, dict[str, Any]]) -> None:
    try:
        EARNINGS_CACHE_FILE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _ts_or_str_to_ymd(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, (int, float)) and val > 0:
        try:
            ts = float(val) / 1000.0 if float(val) > 1e12 else float(val)
            dt_obj = datetime.utcfromtimestamp(ts)
            if 1800 <= dt_obj.year <= datetime.today().year + 2:
                return dt_obj.strftime("%Y-%m-%d")
        except Exception:
            return None
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%b %d, %Y"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return None


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_earnings_dates_info(symbol: str, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    clean_sym = str(symbol or "").upper().strip()
    today_date = datetime.today().date()
    today_str = today_date.strftime("%Y-%m-%d")

    disk_cache = _load_earnings_cache()
    cached = disk_cache.get(clean_sym)
    if isinstance(cached, dict) and cached.get("fetched_date") == today_str:
        all_d = sorted(set(cached.get("dates", [])))
        next_d = next((d for d in all_d if d >= today_str), None)
        days_until = (datetime.strptime(next_d, "%Y-%m-%d").date() - today_date).days if next_d else None
        return {"dates": all_d, "next_date": next_d, "days_until": days_until}

    found_dates: set[str] = set()
    if HAS_YF and not clean_sym.endswith(".L") and clean_sym not in {"QQQ", "SPY", "IWM", "DIA", "TLT"}:
        try:
            tk = yf.Ticker(clean_sym)
            try:
                ed_df = tk.get_earnings_dates(limit=12)
                if ed_df is not None and not ed_df.empty:
                    for idx_dt in ed_df.index:
                        ymd = _ts_or_str_to_ymd(pd.to_datetime(idx_dt).tz_localize(None).strftime("%Y-%m-%d"))
                        if ymd:
                            found_dates.add(ymd)
            except Exception:
                pass

            try:
                cal = tk.calendar
                if isinstance(cal, dict):
                    ed_list = cal.get("Earnings Date")
                    if isinstance(ed_list, (list, tuple)):
                        for item in ed_list:
                            ymd = _ts_or_str_to_ymd(item)
                            if ymd:
                                found_dates.add(ymd)
                    elif ed_list is not None:
                        ymd = _ts_or_str_to_ymd(ed_list)
                        if ymd:
                            found_dates.add(ymd)
                elif isinstance(cal, pd.DataFrame) and not cal.empty:
                    for val in cal.values.flatten():
                        ymd = _ts_or_str_to_ymd(val)
                        if ymd:
                            found_dates.add(ymd)
            except Exception:
                pass
        except Exception:
            pass

    if not found_dates and isinstance(cached, dict) and cached.get("dates"):
        found_dates.update(cached["dates"])

    sorted_dates = sorted(found_dates)
    disk_cache[clean_sym] = {"fetched_date": today_str, "dates": sorted_dates}
    _save_earnings_cache(disk_cache)

    next_d = next((d for d in sorted_dates if d >= today_str), None)
    days_until = (datetime.strptime(next_d, "%Y-%m-%d").date() - today_date).days if next_d else None
    return {"dates": sorted_dates, "next_date": next_d, "days_until": days_until}


def _evaluate_option_expiration_signal(
    symbol: str,
    spot: float,
    m_data: dict[str, Any],
    cols_data: list[dict[str, Any]],
    earnings_info: dict[str, Any],
) -> dict[str, str]:
    _ = symbol
    days_until_er = earnings_info.get("days_until")
    rsi_val = float(m_data.get("rsi", 50.0))
    ma20 = float(m_data.get("ma20", spot))

    em_minus_candidates = [float(c["em_minus"]) for c in cols_data if c.get("em_minus") is not None]
    put_wall_candidates = [float(c["put_wall"]) for c in cols_data if c.get("put_wall") is not None]
    near_em_minus = min(em_minus_candidates, key=lambda x: abs(x - spot)) if em_minus_candidates else None
    near_put_wall = min(put_wall_candidates, key=lambda x: abs(x - spot)) if put_wall_candidates else None

    near_support_pts = [v for v in [near_em_minus, near_put_wall] if v is not None and v <= spot * 1.03]
    support_hint = f"支撑参考 ${min(near_support_pts):.2f}–${max(near_support_pts):.2f}" if near_support_pts else "关注下方均线与 Put Wall"

    if days_until_er is not None and 0 <= days_until_er <= 4:
        return {
            "badge": "🔴 [期权/事件提示] 财报前窗口·暂缓重仓进场",
            "color": "#f87171",
            "bg": "#2a0d14",
            "border": "#ef4444",
            "detail": f"距离财报仅 {days_until_er} 天（{earnings_info.get('next_date')}），期权隐波与跳空风险高，建议轻仓或等财报落地；{support_hint}。",
        }

    near_support_hit = (near_em_minus is not None and spot <= near_em_minus * 1.03) or (
        near_put_wall is not None and spot <= near_put_wall * 1.03
    )
    if near_support_hit or rsi_val <= 35.0 or spot <= ma20 * 0.98:
        return {
            "badge": "🟢 [期权/结构提示] 贴近下沿支撑·可分批低吸",
            "color": "#4ade80",
            "bg": "#0b281c",
            "border": "#22c55e",
            "detail": f"价格靠近下沿防守或超卖区（RSI {rsi_val:.1f}），可分批挂单进场；{support_hint}，涨至+10%/+15%分批止盈留底仓，跌破买入价10%止损。",
        }

    return {
        "badge": "🟡 [期权/结构提示] 到期区间拉锯·控仓观察",
        "color": "#facc15",
        "bg": "#28210a",
        "border": "#eab308",
        "detail": f"现价处于期权上下沿区间内（RSI {rsi_val:.1f}），建议等回踩 {support_hint} 或放量突破阻力后再分批出手。",
    }


def _sync_snapshots_to_github(snap_data: dict[str, Any], force: bool = False) -> None:
    token = _get_secret_or_env("GITHUB_TOKEN")
    repo = _get_secret_or_env("GITHUB_REPO")
    gh_path = _get_secret_or_env("GITHUB_OI_SNAPSHOT_PATH") or "oi_daily_snapshots.json"
    if not token or not repo:
        return

    sync_guard_key = "_gh_last_sync_ts"
    now_ts = datetime.now().timestamp()
    if not force and (now_ts - float(st.session_state.get(sync_guard_key, 0.0)) < 120.0):
        return

    url = f"https://api.github.com/repos/{repo}/contents/{gh_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    try:
        get_r = requests.get(url, headers=headers, timeout=4.0)
        sha_val = get_r.json().get("sha") if get_r.status_code == 200 else None
        raw_bytes = json.dumps(snap_data, ensure_ascii=False, indent=2).encode("utf-8")
        payload: dict[str, Any] = {
            "message": f"chore: sync option wall snapshot ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
            "content": base64.b64encode(raw_bytes).decode("ascii"),
        }
        if sha_val:
            payload["sha"] = sha_val
        put_r = requests.put(url, headers=headers, json=payload, timeout=5.0)
        if put_r.status_code in (200, 201):
            st.session_state[sync_guard_key] = now_ts
    except Exception:
        pass


def _load_oi_snapshots() -> dict[str, Any]:
    if OI_SNAPSHOT_FILE.exists():
        try:
            data = json.loads(OI_SNAPSHOT_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    token = _get_secret_or_env("GITHUB_TOKEN")
    repo = _get_secret_or_env("GITHUB_REPO")
    gh_path = _get_secret_or_env("GITHUB_OI_SNAPSHOT_PATH") or "oi_daily_snapshots.json"
    if token and repo:
        try:
            url = f"https://api.github.com/repos/{repo}/contents/{gh_path}"
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
            r = requests.get(url, headers=headers, timeout=4.0)
            if r.status_code == 200 and r.json().get("content"):
                decoded = base64.b64decode(r.json()["content"]).decode("utf-8")
                parsed = json.loads(decoded)
                if isinstance(parsed, dict):
                    OI_SNAPSHOT_FILE.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
                    return parsed
        except Exception:
            pass
    return {}


def _save_oi_snapshots(snap_data: dict[str, Any], force_gh: bool = False) -> None:
    try:
        OI_SNAPSHOT_FILE.write_text(
            json.dumps(snap_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
    _sync_snapshots_to_github(snap_data, force=force_gh)


def _record_and_get_prev_day_matrix_oi(
    symbol: str,
    today_exp_strikes: dict[str, dict[str, dict[str, int]]],
    today_em_by_day: dict[str, dict[str, float]] | None = None,
) -> tuple[dict[str, dict[str, dict[str, int]]], str, dict[str, dict[str, float]]]:
    clean_sym = str(symbol or "").upper().strip()
    today_str = datetime.today().strftime("%Y-%m-%d")

    disk_snaps = _load_oi_snapshots()
    matrix_root = disk_snaps.setdefault("_matrix_exp_oi_history", {})
    sym_days: dict[str, Any] = dict(matrix_root.get(clean_sym, {}))

    em_root = disk_snaps.setdefault("_matrix_exp_em_history", {})
    sym_em_days: dict[str, Any] = dict(em_root.get(clean_sym, {}))

    mem_root = st.session_state.setdefault("_matrix_exp_oi_mem", {})
    mem_days: dict[str, Any] = dict(mem_root.get(clean_sym, {}))
    for k_d, v_d in mem_days.items():
        if k_d not in sym_days:
            sym_days[k_d] = v_d

    mem_em_root = st.session_state.setdefault("_matrix_exp_em_mem", {})
    mem_em_days: dict[str, Any] = dict(mem_em_root.get(clean_sym, {}))
    for k_d, v_d in mem_em_days.items():
        if k_d not in sym_em_days:
            sym_em_days[k_d] = v_d

    prev_dates = sorted([d for d in sym_days.keys() if d < today_str])
    prev_date_str = prev_dates[-1] if prev_dates else ""
    prev_day_map: dict[str, dict[str, dict[str, int]]] = (
        sym_days.get(prev_date_str, {}) if prev_date_str else {}
    )

    changed = False
    if today_exp_strikes:
        sym_days[today_str] = today_exp_strikes
        keep_dates = sorted(sym_days.keys())[-10:]
        trimmed = {d: sym_days[d] for d in keep_dates}
        matrix_root[clean_sym] = trimmed
        mem_root[clean_sym] = trimmed
        changed = True

    if today_em_by_day:
        sym_em_days[today_str] = today_em_by_day
        keep_em_dates = sorted(sym_em_days.keys())[-10:]
        trimmed_em = {d: sym_em_days[d] for d in keep_em_dates}
        em_root[clean_sym] = trimmed_em
        mem_em_root[clean_sym] = trimmed_em
        changed = True

    if changed:
        _save_oi_snapshots(disk_snaps)

    return prev_day_map, prev_date_str, sym_em_days


def _compute_expected_move_bounds(
    cdf: pd.DataFrame,
    pdf: pd.DataFrame,
    spot: float,
) -> tuple[float | None, float | None]:
    if spot is None or spot <= 0 or not _is_valid_chain_pair(cdf, pdf):
        return None, None

    c_df = cdf.copy()
    p_df = pdf.copy()
    c_df["strike_num"] = pd.to_numeric(c_df["strike"], errors="coerce")
    p_df["strike_num"] = pd.to_numeric(p_df["strike"], errors="coerce")
    c_df["px"] = pd.to_numeric(c_df.get("lastPrice", 0.0), errors="coerce").fillna(0.0)
    p_df["px"] = pd.to_numeric(p_df.get("lastPrice", 0.0), errors="coerce").fillna(0.0)
    c_df = c_df.dropna(subset=["strike_num"])
    p_df = p_df.dropna(subset=["strike_num"])
    if c_df.empty or p_df.empty:
        return None, None

    c_price_map = c_df.groupby("strike_num")["px"].max().to_dict()
    p_price_map = p_df.groupby("strike_num")["px"].max().to_dict()
    common = sorted(set(c_price_map.keys()) & set(p_price_map.keys()))

    if common:
        atm_strike = min(common, key=lambda k: abs(float(k) - float(spot)))
        atm_call = float(c_price_map.get(atm_strike, 0.0))
        atm_put = float(p_price_map.get(atm_strike, 0.0))
    else:
        c_atm = min(c_price_map.keys(), key=lambda k: abs(float(k) - float(spot)))
        p_atm = min(p_price_map.keys(), key=lambda k: abs(float(k) - float(spot)))
        atm_call = float(c_price_map.get(c_atm, 0.0))
        atm_put = float(p_price_map.get(p_atm, 0.0))

    straddle_px = atm_call + atm_put
    if straddle_px <= 0:
        return None, None

    em_amt = straddle_px * 0.85
    em_plus = round(float(spot) + em_amt, 2)
    em_minus = round(max(0.01, float(spot) - em_amt), 2)
    return em_plus, em_minus


def _fmt_em_price_tag(val: float | None, prefix: str) -> str:
    if val is None:
        return ""
    return f"{prefix} {float(val):.2f}"


def auto_find_company_birthday(symbol: str, force_lookup: bool = False) -> tuple[str, str]:
    clean_sym = str(symbol or "").upper().strip()
    if not clean_sym:
        raise ValueError("auto_find_company_birthday 需要非空股票代码")

    b_map = st.session_state.setdefault("stock_birthdays", {})
    src_map = st.session_state.setdefault("stock_birthday_sources", {})

    if not force_lookup and clean_sym in b_map and b_map[clean_sym]:
        return b_map[clean_sym], src_map.get(clean_sym, "已登记出生日")

    if clean_sym in PRESET_STOCK_BIRTHDAYS and not force_lookup:
        d_p = PRESET_STOCK_BIRTHDAYS[clean_sym]
        s_p = "内置出生日"
        b_map[clean_sym] = d_p
        src_map[clean_sym] = s_p
        return d_p, s_p

    disk_cache = _load_birthday_cache()
    if not force_lookup and clean_sym in disk_cache and disk_cache[clean_sym].get("date"):
        d_c = disk_cache[clean_sym]["date"]
        s_c = disk_cache[clean_sym].get("source", "本地缓存出生日")
        b_map[clean_sym] = d_c
        src_map[clean_sym] = s_c
        return d_c, s_c

    if HAS_YF:
        try:
            tk = yf.Ticker(clean_sym)
            info: dict[str, Any] = {}
            try:
                info = tk.info or {}
            except Exception:
                info = {}

            for key in ("dateOfIncorporation", "fundInceptionDate", "firstTradeDateEpochUtc"):
                parsed = _ts_or_str_to_ymd(info.get(key))
                if parsed:
                    src_name = {
                        "dateOfIncorporation": "自动抓取(公司成立/注册日)",
                        "fundInceptionDate": "自动抓取(ETF成立日)",
                        "firstTradeDateEpochUtc": "自动抓取(最早上市日)",
                    }[key]
                    disk_cache[clean_sym] = {"date": parsed, "source": src_name}
                    _save_birthday_cache(disk_cache)
                    b_map[clean_sym] = parsed
                    src_map[clean_sym] = src_name
                    return parsed, src_name

            hist_max = tk.history(period="max", interval="1d")
            if hist_max is not None and not hist_max.empty:
                first_dt = pd.to_datetime(hist_max.index[0]).tz_localize(None)
                parsed_hist = first_dt.strftime("%Y-%m-%d")
                src_hist = "自动抓取(历史最早K线日·待核对)"
                disk_cache[clean_sym] = {"date": parsed_hist, "source": src_hist}
                _save_birthday_cache(disk_cache)
                b_map[clean_sym] = parsed_hist
                src_map[clean_sym] = src_hist
                return parsed_hist, src_hist
        except Exception:
            pass

    fb_dt, _ = _parse_birthday_str("", clean_sym)
    fb_str = fb_dt.strftime("%Y-%m-%d")
    fb_src = f"{clean_sym}独立定盘日(建议手动核对)"
    b_map[clean_sym] = fb_str
    src_map[clean_sym] = fb_src
    return fb_str, fb_src


def bump_calc_nonce() -> int:
    st.session_state["calc_refresh_nonce"] = int(st.session_state.get("calc_refresh_nonce", 0)) + 1
    return st.session_state["calc_refresh_nonce"]


def sync_watchlist_to_url():
    st.query_params["watchlist"] = ",".join(st.session_state.tickers)


def reset_ticker_isolated_store(symbol: str | None = None) -> None:
    store = st.session_state.setdefault("per_ticker_core_store", {})
    if symbol:
        store.pop(str(symbol).upper().strip(), None)
    else:
        store.clear()


def select_ticker_with_natal_first(symbol: str, target_page: str | None = None, manual_bday: str = "") -> dict[str, Any]:
    clean_sym = symbol.upper().strip()
    if not clean_sym:
        raise ValueError("标的不能为空")
    if clean_sym not in st.session_state.tickers:
        st.session_state.tickers.append(clean_sym)
        sync_watchlist_to_url()
    if manual_bday.strip():
        st.session_state.setdefault("stock_birthdays", {})[clean_sym] = manual_bday.strip()
        st.session_state.setdefault("stock_birthday_sources", {})[clean_sym] = "添加时手动指定出生日"
        disk_cache = _load_birthday_cache()
        disk_cache[clean_sym] = {"date": manual_bday.strip(), "source": "添加时手动指定出生日"}
        _save_birthday_cache(disk_cache)
    else:
        auto_find_company_birthday(clean_sym)

    st.session_state.selected_ticker = clean_sym
    reset_ticker_isolated_store(clean_sym)
    bump_calc_nonce()
    natal_profile = step1_resolve_individual_stock_fundamentals(clean_sym)
    if target_page:
        st.session_state.page = target_page
    return natal_profile


def _render_ticker_step_controls(current_sym: str, key_prefix: str) -> None:
    tickers = st.session_state.get("tickers") or DEFAULT_TICKERS
    if not tickers:
        tickers = DEFAULT_TICKERS.copy()
    cur_idx = tickers.index(current_sym) if current_sym in tickers else 0
    prev_sym = tickers[(cur_idx - 1) % len(tickers)]
    next_sym = tickers[(cur_idx + 1) % len(tickers)]

    sc1, sc2, sc3 = st.columns([1.0, 1.5, 1.0])
    if sc1.button(f"▲ {prev_sym}", key=f"{key_prefix}_prev_{current_sym}", use_container_width=True):
        select_ticker_with_natal_first(prev_sym)
        st.rerun()
    picked_dd = sc2.selectbox(
        "切换个股",
        options=tickers,
        index=cur_idx,
        key=f"{key_prefix}_dd_{current_sym}",
        label_visibility="collapsed",
    )
    if picked_dd != current_sym:
        select_ticker_with_natal_first(picked_dd)
        st.rerun()
    if sc3.button(f"▼ {next_sym}", key=f"{key_prefix}_next_{current_sym}", use_container_width=True):
        select_ticker_with_natal_first(next_sym)
        st.rerun()


def safe_col_sum(df, col_name):
    if df is None or df.empty or col_name not in df.columns:
        return 0
    return int(pd.to_numeric(df[col_name], errors="coerce").fillna(0).sum())


def _is_valid_chain_pair(cdf: pd.DataFrame, pdf: pd.DataFrame) -> bool:
    if cdf is None or pdf is None or cdf.empty or pdf.empty:
        return False
    if "strike" not in cdf.columns or "strike" not in pdf.columns:
        return False
    c_strikes = pd.to_numeric(cdf["strike"], errors="coerce").dropna()
    p_strikes = pd.to_numeric(pdf["strike"], errors="coerce").dropna()
    return (not c_strikes.empty) and (not p_strikes.empty) and ((c_strikes > 0).any()) and ((p_strikes > 0).any())


def _parse_float_clean(val):
    if val is None:
        return None
    s = str(val).replace("$", "").replace("€", "").replace(",", "").replace("%", "").replace("+", "").strip()
    if s in ("", "--", "N/A", "None", "null"):
        return None
    try:
        return float(s)
    except Exception:
        return None


# ==================== 1. STOCK & ANALYSIS ENGINE (LOCKED TO NASDAQ) ====================

def _build_nasdaq_headers() -> dict[str, str]:
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Origin": "https://www.nasdaq.com",
        "Referer": "https://www.nasdaq.com/",
    }


def _query_nasdaq_stock_quote(symbol: str) -> dict[str, Any] | None:
    if "." in symbol:
        return None
    clean_sym = symbol.upper().strip()
    headers = _build_nasdaq_headers()
    asset_classes = ["etf", "stocks"] if clean_sym in ["QQQ", "SPY", "IWM", "DIA", "TLT"] else ["stocks", "etf"]

    for ac in asset_classes:
        try:
            url_info = f"https://api.nasdaq.com/api/quote/{clean_sym}/info?assetclass={ac}"
            res = requests.get(url_info, headers=headers, timeout=3.5)
            if res.status_code != 200:
                continue
            d = res.json().get("data")
            if not isinstance(d, dict) or not d.get("primaryData"):
                continue

            pdata = d.get("primaryData", {})
            key_stats = d.get("keyStats", {}) if isinstance(d.get("keyStats"), dict) else {}
            last_price = _parse_float_clean(pdata.get("lastSalePrice"))
            net_chg = _parse_float_clean(pdata.get("netChange"))
            if last_price is None or last_price <= 0:
                continue

            prev_price = round(last_price - net_chg, 4) if net_chg is not None else last_price
            high52, low52, mcap = None, None, None

            hl_obj = key_stats.get("fiftyTwoWeekHighLow", {})
            if isinstance(hl_obj, dict) and hl_obj.get("value"):
                parts = str(hl_obj["value"]).split("/")
                if len(parts) == 2:
                    high52 = _parse_float_clean(parts[0])
                    low52 = _parse_float_clean(parts[1])

            mcap_obj = key_stats.get("MarketCap", {})
            if isinstance(mcap_obj, dict) and mcap_obj.get("value"):
                mcap = str(mcap_obj["value"]).strip()

            return {
                "assetclass": ac,
                "name": d.get("companyName") or clean_sym,
                "price": float(last_price),
                "prev": float(prev_price),
                "high52": high52,
                "low52": low52,
                "mcap": mcap,
            }
        except Exception:
            continue
    return None


def _query_nasdaq_stock_candles(symbol: str, days_back: int = 365) -> pd.DataFrame:
    if "." in symbol:
        return pd.DataFrame()
    clean_sym = symbol.upper().strip()
    to_dt = datetime.today().strftime("%Y-%m-%d")
    from_dt = (datetime.today() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    headers = _build_nasdaq_headers()
    ac_order = ["etf", "stocks"] if clean_sym in ["QQQ", "SPY", "IWM", "DIA", "TLT"] else ["stocks", "etf"]

    for ac in ac_order:
        try:
            url_hist = (
                f"https://api.nasdaq.com/api/quote/{clean_sym}/historical"
                f"?assetclass={ac}&fromdate={from_dt}&limit=3000&todate={to_dt}"
            )
            h_res = requests.get(url_hist, headers=headers, timeout=4.5)
            if h_res.status_code != 200:
                continue
            rows = h_res.json().get("data", {}).get("tradesTable", {}).get("rows", [])
            if not isinstance(rows, list) or not rows:
                continue
            records = []
            for row in reversed(rows):
                c_val = _parse_float_clean(row.get("close"))
                o_val = _parse_float_clean(row.get("open"))
                h_val = _parse_float_clean(row.get("high"))
                l_val = _parse_float_clean(row.get("low"))
                d_str = str(row.get("date", "")).strip()
                if c_val is not None and d_str:
                    try:
                        dt_parsed = datetime.strptime(d_str, "%m/%d/%Y")
                        records.append({
                            "Date": dt_parsed,
                            "Open": float(o_val) if o_val is not None else float(c_val),
                            "Close": float(c_val),
                            "High": float(h_val) if h_val is not None else float(c_val),
                            "Low": float(l_val) if l_val is not None else float(c_val),
                        })
                    except Exception:
                        continue
            if records:
                return pd.DataFrame(records).sort_values("Date").reset_index(drop=True)
        except Exception:
            continue
    return pd.DataFrame()


def _query_yahoo_stock_fallback(symbol: str) -> dict[str, Any] | None:
    if not HAS_YF:
        return None
    try:
        tk = yf.Ticker(symbol)
        hist = tk.history(period="1y", interval="1d")
        if hist is None or hist.empty or "Close" not in hist.columns:
            return None
        closes = [float(x) for x in hist["Close"].dropna().tolist()]
        if len(closes) < 2:
            return None
        return {
            "price": closes[-1],
            "prev": closes[-2],
            "closes": closes,
            "high52": float(hist["High"].max()) if "High" in hist.columns else max(closes),
            "low52": float(hist["Low"].min()) if "Low" in hist.columns else min(closes),
        }
    except Exception:
        return None


def _calc_indicators_from_closes(closes, last_price, prev_price, high52=None, low52=None):
    ma20 = sum(closes[-20:]) / min(20, len(closes))
    ma50 = sum(closes[-50:]) / min(50, len(closes))
    ma200 = sum(closes[-200:]) / min(200, len(closes))
    recent_slice = closes[-20:] if len(closes) >= 20 else closes
    recent_high = max(recent_slice) if recent_slice else float(last_price)
    recent_low = min(recent_slice) if recent_slice else float(last_price)
    h52 = high52 if high52 is not None else max(closes)
    l52 = low52 if low52 is not None else min(closes)

    rsi = 50.0
    if len(closes) > 15:
        deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
        gains = [d for d in deltas[-14:] if d > 0]
        losses = [-d for d in deltas[-14:] if d < 0]
        avg_gain = sum(gains) / 14 if gains else 0.0
        avg_loss = sum(losses) / 14 if losses else 0.0
        if avg_loss > 0:
            rsi = 100 - (100 / (1 + (avg_gain / avg_loss)))
        elif avg_gain > 0:
            rsi = 100.0

    return {
        "price": round(float(last_price), 2),
        "prev": round(float(prev_price), 2),
        "ma20": round(float(ma20), 2),
        "ma50": round(float(ma50), 2),
        "ma200": round(float(ma200), 2),
        "recent_high": round(float(recent_high), 2),
        "recent_low": round(float(recent_low), 2),
        "high52": round(float(h52), 2),
        "low52": round(float(l52), 2),
        "rsi": round(float(rsi), 1),
    }


@st.cache_data(ttl=45, show_spinner=False)
def fetch_stock_metrics(symbol, live=True, refresh_nonce: int = 0):
    _ = refresh_nonce
    fb = FALLBACK_DATA.get(symbol, {"name": symbol, "price": 150.0, "prev": 148.0, "pe": 25.0, "mcap": "100B"})
    if not live:
        return {
            "name": fb["name"], "price": fb["price"], "prev": fb["prev"],
            "ma20": fb["price"] * 0.98, "ma50": fb["price"] * 0.95, "ma200": fb["price"] * 0.88,
            "recent_high": fb["price"] * 1.08, "recent_low": fb["price"] * 0.92,
            "high52": fb["price"] * 1.15, "low52": fb["price"] * 0.80, "rsi": 55.0, "annual_vol": 0.35,
            "pe": fb.get("pe"), "eps": 5.0, "mcap": fb.get("mcap", "100B"), "src": "OFFLINE",
        }

    nq_quote = _query_nasdaq_stock_quote(symbol)
    if nq_quote:
        nq_candles = _query_nasdaq_stock_candles(symbol, days_back=365)
        if not nq_candles.empty:
            closes = list(nq_candles["Close"])
            if round(closes[-1], 2) != round(nq_quote["price"], 2):
                closes.append(nq_quote["price"])
            h52 = nq_quote.get("high52") or float(nq_candles["High"].max())
            l52 = nq_quote.get("low52") or float(nq_candles["Low"].min())
        else:
            yf_hist_fb = _query_yahoo_stock_fallback(symbol)
            closes = list(yf_hist_fb["closes"]) if yf_hist_fb else [nq_quote["prev"], nq_quote["price"]]
            if round(closes[-1], 2) != round(nq_quote["price"], 2):
                closes.append(nq_quote["price"])
            h52 = nq_quote.get("high52") or (yf_hist_fb.get("high52") if yf_hist_fb else max(closes))
            l52 = nq_quote.get("low52") or (yf_hist_fb.get("low52") if yf_hist_fb else min(closes))

        s_arr = pd.Series(closes, dtype=float)
        log_ret = np.log(s_arr / s_arr.shift(1)).dropna()
        ann_vol = round(float(log_ret.std() * np.sqrt(252)), 4) if len(log_ret) > 2 else 0.35

        calc = _calc_indicators_from_closes(closes, nq_quote["price"], nq_quote["prev"], h52, l52)
        calc.update({
            "name": nq_quote.get("name") or fb.get("name", symbol),
            "annual_vol": ann_vol,
            "pe": fb.get("pe", 25.0),
            "eps": 5.0,
            "mcap": nq_quote.get("mcap") or fb.get("mcap", "100B"),
            "src": "NQ",
        })
        return calc

    yf_res = _query_yahoo_stock_fallback(symbol)
    if yf_res:
        s_arr = pd.Series(yf_res["closes"], dtype=float)
        log_ret = np.log(s_arr / s_arr.shift(1)).dropna()
        ann_vol = round(float(log_ret.std() * np.sqrt(252)), 4) if len(log_ret) > 2 else 0.35
        calc = _calc_indicators_from_closes(
            yf_res["closes"], yf_res["price"], yf_res["prev"],
            yf_res.get("high52"), yf_res.get("low52")
        )
        calc.update({
            "name": fb.get("name", symbol),
            "annual_vol": ann_vol,
            "pe": fb.get("pe", 25.0),
            "eps": 5.0,
            "mcap": fb.get("mcap", "100B"),
            "src": "YH",
        })
        return calc

    p = fb["price"]
    prev = fb["prev"]
    return {
        "name": fb["name"], "price": p, "prev": prev,
        "ma20": p * 0.98, "ma50": p * 0.95, "ma200": p * 0.88,
        "recent_high": p * 1.08, "recent_low": p * 0.92,
        "high52": p * 1.15, "low52": p * 0.80, "rsi": 55.0, "annual_vol": 0.35,
        "pe": fb.get("pe"), "eps": 5.0, "mcap": fb.get("mcap", "100B"), "src": "FB",
    }


@st.cache_data(ttl=45, show_spinner=False)
def fetch_history_df(symbol, period_str, current_price, refresh_nonce: int = 0):
    _ = refresh_nonce
    pmap = {"1日": "1d", "1星期": "5d", "1个月": "1mo", "3个月": "3mo", "6个月": "6mo", "1年": "1y", "全部": "max"}
    yfp = pmap.get(period_str, "6mo")
    days_back = {"1d": 5, "5d": 10, "1mo": 32, "3mo": 95, "6mo": 185, "1y": 365, "max": 1825}.get(yfp, 185)

    if yfp != "1d" and "." not in symbol:
        nq_df = _query_nasdaq_stock_candles(symbol, days_back=days_back)
        if not nq_df.empty:
            df_out = nq_df[["Date", "Open", "Close", "High", "Low"]].copy()
            if current_price and current_price > 0 and round(float(df_out["Close"].iloc[-1]), 2) != round(float(current_price), 2):
                cur_f = float(current_price)
                last_c = float(df_out["Close"].iloc[-1])
                df_out = pd.concat(
                    [df_out, pd.DataFrame({"Date": [datetime.today()], "Open": [last_c], "Close": [cur_f], "High": [max(last_c, cur_f)], "Low": [min(last_c, cur_f)]})],
                    ignore_index=True
                )
            return df_out

    if HAS_YF:
        try:
            tk = yf.Ticker(symbol)
            interval_str = "5m" if yfp == "1d" else "1d"
            hist = tk.history(period=yfp, interval=interval_str)
            if hist is not None and not hist.empty and "Close" in hist.columns:
                cols_keep = [c for c in ["Open", "Close", "High", "Low"] if c in hist.columns]
                df_h = hist[cols_keep].dropna(subset=["Close"]).reset_index()
                dt_col = df_h.columns[0]
                df_h = df_h.rename(columns={dt_col: "Date"})
                df_h["Date"] = pd.to_datetime(df_h["Date"]).dt.tz_localize(None)
                if "Open" not in df_h.columns:
                    df_h["Open"] = df_h["Close"].shift(1).fillna(df_h["Close"])
                if "High" not in df_h.columns:
                    df_h["High"] = df_h[["Open", "Close"]].max(axis=1)
                if "Low" not in df_h.columns:
                    df_h["Low"] = df_h[["Open", "Close"]].min(axis=1)
                return df_h[["Date", "Open", "Close", "High", "Low"]]
        except Exception:
            pass

    ndays = {"1d": 2, "5d": 7, "1mo": 21, "3mo": 63, "6mo": 120}.get(yfp, 250)
    np.random.seed(abs(hash(symbol + period_str)) % 10000)
    dates = pd.date_range(end=datetime.today(), periods=ndays, freq="B")
    prices = current_price * np.exp(np.cumsum(np.random.normal(0.0005, 0.015, size=len(dates))))
    adj_closes = prices * (current_price / prices[-1])
    adj_opens = np.roll(adj_closes, 1)
    adj_opens[0] = adj_closes[0] * 0.995
    adj_highs = np.maximum(adj_opens, adj_closes) * 1.008
    adj_lows = np.minimum(adj_opens, adj_closes) * 0.992
    return pd.DataFrame({"Date": dates, "Open": adj_opens, "Close": adj_closes, "High": adj_highs, "Low": adj_lows})


# ==================== 2. OPTIONS ENGINE (CBOE + NASDAQ + YAHOO REAL AGGREGATOR) ====================

def _parse_occ_option_symbol(occ_sym: str) -> tuple[str | None, str | None, float | None]:
    s = str(occ_sym or "").strip().upper()
    if len(s) < 15:
        return None, None, None
    tail = s[-15:]
    date_part = tail[:6]
    cp_flag = tail[6]
    strike_part = tail[7:]
    if cp_flag not in ("C", "P") or not date_part.isdigit() or not strike_part.isdigit():
        return None, None, None
    try:
        exp_str = f"20{date_part[:2]}-{date_part[2:4]}-{date_part[4:6]}"
        datetime.strptime(exp_str, "%Y-%m-%d")
        strike_val = int(strike_part) / 1000.0
        return exp_str, cp_flag, strike_val
    except Exception:
        return None, None, None


@st.cache_data(ttl=120, show_spinner=False)
def _query_cboe_realtime_bundle(symbol: str, refresh_nonce: int = 0) -> tuple[list[str], dict[str, tuple[pd.DataFrame, pd.DataFrame]], str]:
    _ = refresh_nonce
    if "." in symbol:
        return [], {}, "非美股无 CBOE 链"
    clean_sym = symbol.upper().strip()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.cboe.com/",
    }
    urls = [
        f"https://cdn.cboe.com/api/global/delayed_quotes/options/{clean_sym}.json",
        f"https://cdn.cboe.com/api/global/delayed_quotes/options/_{clean_sym}.json",
    ]
    for u in urls:
        try:
            res = requests.get(u, headers=headers, timeout=4.5)
            if res.status_code != 200:
                continue
            payload = res.json()
            opts = payload.get("data", {}).get("options", [])
            if not isinstance(opts, list) or not opts:
                continue

            grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
            for item in opts:
                occ = item.get("option", "")
                exp_str, cp_flag, strike_val = _parse_occ_option_symbol(occ)
                if not exp_str or not cp_flag or not strike_val or strike_val <= 0:
                    continue
                oi = int(_parse_float_clean(item.get("open_interest")) or 0)
                vol = int(_parse_float_clean(item.get("volume")) or 0)
                last_px = float(_parse_float_clean(item.get("last_trade_price")) or _parse_float_clean(item.get("ask")) or 0.0)
                gamma = float(_parse_float_clean(item.get("gamma")) or 0.0)
                delta = float(_parse_float_clean(item.get("delta")) or 0.0)
                rec = {
                    "strike": float(strike_val),
                    "lastPrice": last_px,
                    "openInterest": oi,
                    "volume": vol,
                    "gamma": gamma,
                    "delta": delta,
                }
                grouped.setdefault(exp_str, {"C": [], "P": []})[cp_flag].append(rec)

            today_date = datetime.today().date()
            valid_exps = sorted([
                d for d in grouped.keys()
                if datetime.strptime(d, "%Y-%m-%d").date() >= today_date
            ])[:14]

            day_map: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
            for d_str in valid_exps:
                cdf = pd.DataFrame(grouped[d_str]["C"])
                pdf = pd.DataFrame(grouped[d_str]["P"])
                if _is_valid_chain_pair(cdf, pdf):
                    day_map[d_str] = (cdf, pdf)

            if day_map:
                return sorted(day_map.keys()), day_map, f"CBOE 实时链 ({len(day_map)}期)"
        except Exception:
            continue
    return [], {}, "CBOE 未返回"


@st.cache_data(ttl=120, show_spinner=False)
def _query_nasdaq_option_bundle(symbol: str, refresh_nonce: int = 0) -> tuple[list[str], dict[str, tuple[pd.DataFrame, pd.DataFrame]], str]:
    _ = refresh_nonce
    if "." in symbol:
        return [], {}, "非美股无 Nasdaq 链"
    clean_sym = symbol.upper().strip()
    headers = _build_nasdaq_headers()
    ac_list = ["etf", "stocks"] if clean_sym in ["QQQ", "SPY", "IWM", "DIA", "TLT"] else ["stocks", "etf"]

    for ac in ac_list:
        try:
            url = f"https://api.nasdaq.com/api/quote/{clean_sym}/option-chain?assetclass={ac}&limit=1000&money=all"
            res = requests.get(url, headers=headers, timeout=4.5)
            if res.status_code != 200:
                continue
            rows = res.json().get("data", {}).get("table", {}).get("rows", [])
            if not isinstance(rows, list) or not rows:
                continue

            grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
            cur_exp = None
            for r in rows:
                if r.get("expirygroup"):
                    try:
                        dt_g = datetime.strptime(str(r["expirygroup"]).strip(), "%B %d, %Y")
                        cur_exp = dt_g.strftime("%Y-%m-%d")
                    except Exception:
                        pass
                drill = str(r.get("drillDownURL", ""))
                exp_from_url = None
                if "/" in drill:
                    parts = [p for p in drill.split("/") if p]
                    if parts:
                        exp_c, _, _ = _parse_occ_option_symbol(parts[-1])
                        exp_from_url = exp_c
                exp_str = exp_from_url or cur_exp
                strike_val = _parse_float_clean(r.get("strike"))
                if not exp_str or not strike_val or strike_val <= 0:
                    continue

                c_oi = int(_parse_float_clean(r.get("c_Openinterest")) or 0)
                c_vol = int(_parse_float_clean(r.get("c_Volume")) or 0)
                c_last = float(_parse_float_clean(r.get("c_Last")) or 0.0)
                p_oi = int(_parse_float_clean(r.get("p_Openinterest")) or 0)
                p_vol = int(_parse_float_clean(r.get("p_Volume")) or 0)
                p_last = float(_parse_float_clean(r.get("p_Last")) or 0.0)

                grouped.setdefault(exp_str, {"C": [], "P": []})
                grouped[exp_str]["C"].append({"strike": strike_val, "lastPrice": c_last, "openInterest": c_oi, "volume": c_vol, "gamma": 0.0})
                grouped[exp_str]["P"].append({"strike": strike_val, "lastPrice": p_last, "openInterest": p_oi, "volume": p_vol, "gamma": 0.0})

            today_date = datetime.today().date()
            valid_exps = sorted([
                d for d in grouped.keys()
                if datetime.strptime(d, "%Y-%m-%d").date() >= today_date
            ])[:14]
            day_map: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
            for d_str in valid_exps:
                cdf = pd.DataFrame(grouped[d_str]["C"])
                pdf = pd.DataFrame(grouped[d_str]["P"])
                if _is_valid_chain_pair(cdf, pdf):
                    day_map[d_str] = (cdf, pdf)
            if day_map:
                return sorted(day_map.keys()), day_map, f"Nasdaq 链 ({len(day_map)}期)"
        except Exception:
            continue
    return [], {}, "Nasdaq 未返回"


def _normalize_yf_option_side(df_raw: pd.DataFrame) -> pd.DataFrame:
    if df_raw is None or df_raw.empty or "strike" not in df_raw.columns:
        return pd.DataFrame()
    out = pd.DataFrame()
    out["strike"] = pd.to_numeric(df_raw["strike"], errors="coerce")
    out["lastPrice"] = pd.to_numeric(df_raw.get("lastPrice", 0.0), errors="coerce").fillna(0.0)
    out["openInterest"] = pd.to_numeric(df_raw.get("openInterest", 0), errors="coerce").fillna(0).astype(int)
    out["volume"] = pd.to_numeric(df_raw.get("volume", 0), errors="coerce").fillna(0).astype(int)
    out["gamma"] = 0.0
    out = out.dropna(subset=["strike"])
    return out[out["strike"] > 0].reset_index(drop=True)


@st.cache_data(ttl=120, show_spinner=False)
def _query_yahoo_yfinance_bundle(symbol: str, refresh_nonce: int = 0) -> tuple[list[str], dict[str, tuple[pd.DataFrame, pd.DataFrame]], str]:
    _ = refresh_nonce
    if "." in symbol:
        return [], {}, "非美股代码无美式期权链"
    if not HAS_YF:
        return [], {}, "未安装 yfinance"

    clean_sym = symbol.upper().strip()
    try:
        tk = yf.Ticker(clean_sym)
        raw_exps = list(tk.options or [])
        if not raw_exps:
            return [], {}, "Yahoo 未返回到期日"

        today_date = datetime.today().date()
        future_exps = [d for d in sorted(set(raw_exps)) if datetime.strptime(d, "%Y-%m-%d").date() >= today_date]
        target_exps = (future_exps if future_exps else sorted(set(raw_exps)))[:14]

        day_map: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
        for d_str in target_exps:
            try:
                chain = tk.option_chain(d_str)
                cdf = _normalize_yf_option_side(chain.calls)
                pdf = _normalize_yf_option_side(chain.puts)
                if _is_valid_chain_pair(cdf, pdf):
                    day_map[d_str] = (cdf, pdf)
            except Exception:
                continue

        if day_map:
            return sorted(set(target_exps) | set(day_map.keys())), day_map, f"Yahoo 链 ({len(day_map)}期)"
        return target_exps, {}, "Yahoo 链为空"
    except Exception as e:
        return [], {}, f"Yahoo 异常: {str(e)[:35]}"


def _collect_multi_source_options(symbol: str) -> tuple[list[str], dict[str, dict[str, Any]], int, str, str]:
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    cboe_days, cboe_map, cboe_msg = _query_cboe_realtime_bundle(symbol, refresh_nonce=nonce)
    nq_days, nq_map, _ = ([], {}, "") if len(cboe_map) >= 8 else _query_nasdaq_option_bundle(symbol, refresh_nonce=nonce)
    yh_days, yh_map, yh_msg = ([], {}, "") if (len(cboe_map) + len(nq_map)) >= 8 else _query_yahoo_yfinance_bundle(symbol, refresh_nonce=nonce)

    cache_store: dict[str, dict[str, Any]] = st.session_state["opt_persistent_cache"]
    prev_entry = cache_store.get(symbol, {})
    prev_by_day: dict[str, dict[str, Any]] = prev_entry.get("by_day", {})
    prev_days: list[str] = prev_entry.get("days", [])

    merged_by_day: dict[str, dict[str, Any]] = {}
    for d_key, rec in prev_by_day.items():
        if _is_valid_chain_pair(rec.get("cdf"), rec.get("pdf")):
            merged_by_day[d_key] = {"cdf": rec["cdf"].copy(), "pdf": rec["pdf"].copy(), "source": "CACHE"}

    for src_tag, src_map in [("YH", yh_map), ("NQ", nq_map), ("CBOE", cboe_map)]:
        for d_key, (cdf, pdf) in src_map.items():
            if _is_valid_chain_pair(cdf, pdf):
                merged_by_day[d_key] = {"cdf": cdf.copy(), "pdf": pdf.copy(), "source": src_tag}

    merged_days = sorted(set(cboe_days) | set(nq_days) | set(yh_days) | set(prev_days) | set(merged_by_day.keys()))
    now_str = datetime.now().strftime("%H:%M:%S")
    live_hits = len(cboe_map) + len(nq_map) + len(yh_map)
    cache_time_label = now_str if live_hits > 0 else prev_entry.get("updated_at", "")

    if cboe_map:
        status_msg = cboe_msg
    elif nq_map:
        status_msg = f"Nasdaq 链 ({len(nq_map)}期)"
    elif yh_map:
        status_msg = yh_msg
    else:
        status_msg = f"缓存兜底 ({cboe_msg}/{yh_msg})"

    if merged_days or merged_by_day:
        cache_store[symbol] = {
            "days": merged_days,
            "by_day": merged_by_day,
            "updated_at": cache_time_label or now_str,
        }

    return merged_days, merged_by_day, len(merged_by_day), status_msg, cache_time_label


def fetch_real_option_chain_for_date(symbol, target_dt_timestamp=None, spot=None):
    _ = spot
    all_days, combined_by_day, _, _, _ = _collect_multi_source_options(symbol)
    exp_ts_list: list[int] = []
    for d_str in all_days:
        try:
            dt_obj = datetime.strptime(d_str, "%Y-%m-%d").replace(hour=16, minute=0, second=0)
            exp_ts_list.append(int(dt_obj.timestamp()))
        except Exception:
            continue

    if not combined_by_day:
        return exp_ts_list, pd.DataFrame(), pd.DataFrame()

    if target_dt_timestamp:
        req_day = datetime.fromtimestamp(int(target_dt_timestamp)).strftime("%Y-%m-%d")
        rec = combined_by_day.get(req_day)
        if rec and _is_valid_chain_pair(rec["cdf"], rec["pdf"]):
            return exp_ts_list, rec["cdf"], rec["pdf"]
        return exp_ts_list, pd.DataFrame(), pd.DataFrame()

    first_valid_day = next((d for d in all_days if d in combined_by_day), None)
    if first_valid_day:
        rec = combined_by_day[first_valid_day]
        return exp_ts_list, rec["cdf"], rec["pdf"]

    return exp_ts_list, pd.DataFrame(), pd.DataFrame()


def _score_wall_strength(df: pd.DataFrame, delta_days: int = 3) -> pd.DataFrame:
    _ = delta_days
    out = df.copy()
    oi_s = pd.to_numeric(out.get("openInterest", 0), errors="coerce").fillna(0.0)
    out["wall_power"] = oi_s
    return out


def extract_top3_walls(col_cdf, col_pdf, curr_p, delta_days: int = 3):
    if not _is_valid_chain_pair(col_cdf, col_pdf):
        return [], None, [], None

    cdf_scored = _score_wall_strength(col_cdf, delta_days=delta_days)
    pdf_scored = _score_wall_strength(col_pdf, delta_days=delta_days)

    cdf_clean = cdf_scored.sort_values("wall_power", ascending=False).drop_duplicates(subset=["strike"])
    pdf_clean = pdf_scored.sort_values("wall_power", ascending=False).drop_duplicates(subset=["strike"])

    strict_above = cdf_clean[cdf_clean["strike"] > curr_p].copy()
    if strict_above.empty:
        strict_above = cdf_clean.sort_values("strike", ascending=False).head(3).copy()

    band_above = strict_above[strict_above["strike"] <= curr_p * 1.25].copy()
    if len(band_above) < 3:
        band_above = strict_above.copy()

    top3_calls = (
        band_above.sort_values(by="wall_power", ascending=False)
        .head(3)
        .sort_values(by="strike", ascending=False)
    )
    c_top_list = [(float(r["strike"]), int(r["wall_power"])) for _, r in top3_calls.iterrows()]
    above_only = [x for x in c_top_list if x[0] > curr_p]
    if above_only:
        call_wall_val = max(above_only, key=lambda x: x[1])[0]
    else:
        higher_strikes = sorted([float(s) for s in cdf_clean["strike"] if float(s) > curr_p])
        call_wall_val = higher_strikes[0] if higher_strikes else (c_top_list[0][0] if c_top_list else None)

    if delta_days <= 7:
        p_min_bound, p_max_bound = curr_p * 0.85, curr_p * 1.005
    else:
        p_min_bound, p_max_bound = curr_p * 0.72, curr_p * 0.95

    below_df = pdf_clean[(pdf_clean["strike"] >= p_min_bound) & (pdf_clean["strike"] <= p_max_bound)].copy()
    if len(below_df) < 3:
        below_df = pdf_clean[(pdf_clean["strike"] >= curr_p * 0.70) & (pdf_clean["strike"] <= curr_p * 1.01)].copy()
    if below_df.empty:
        below_df = pdf_clean[pdf_clean["strike"] <= curr_p * 1.01].copy()
    if below_df.empty:
        below_df = pdf_clean.copy()

    top3_puts = (
        below_df.sort_values(by="wall_power", ascending=False)
        .head(3)
        .sort_values(by="strike", ascending=False)
    )
    p_bot_list = [(float(r["strike"]), int(r["wall_power"])) for _, r in top3_puts.iterrows()]

    raw_put_wall = max(p_bot_list, key=lambda x: x[1])[0] if p_bot_list else None
    if raw_put_wall is not None:
        if curr_p <= raw_put_wall * 1.003:
            lower_candidates = sorted(
                [float(s) for s in pdf_clean["strike"] if float(s) < min(raw_put_wall, curr_p)],
                reverse=True,
            )
            if lower_candidates:
                lower_power_map = {
                    float(r["strike"]): float(r["wall_power"])
                    for _, r in pdf_clean.iterrows()
                    if float(r["strike"]) < min(raw_put_wall, curr_p)
                }
                top_lower_pool = lower_candidates[:4]
                put_wall_val = max(top_lower_pool, key=lambda s: (lower_power_map.get(s, 0.0), s))
            else:
                put_wall_val = raw_put_wall
        else:
            put_wall_val = raw_put_wall
    else:
        put_wall_val = None

    return c_top_list, call_wall_val, p_bot_list, put_wall_val


def compute_aggregate_real_walls(combined_by_day: dict[str, dict[str, Any]], spot: float) -> dict[str, Any]:
    c_frames, p_frames = [], []
    for _, rec in combined_by_day.items():
        cdf, pdf = rec.get("cdf"), rec.get("pdf")
        if _is_valid_chain_pair(cdf, pdf):
            c_frames.append(cdf[["strike", "openInterest", "volume"]].copy())
            p_frames.append(pdf[["strike", "openInterest", "volume"]].copy())
    if not c_frames or not p_frames or spot <= 0:
        return {"call_walls": [], "put_walls": []}

    c_all = pd.concat(c_frames, ignore_index=True).groupby("strike", as_index=False).sum()
    p_all = pd.concat(p_frames, ignore_index=True).groupby("strike", as_index=False).sum()
    c_all["power"] = c_all["openInterest"]
    p_all["power"] = p_all["openInterest"]

    c_above = c_all[(c_all["strike"] > spot) & (c_all["strike"] <= spot * 1.25)].sort_values("power", ascending=False).head(3)
    if c_above.empty:
        c_above = c_all[c_all["strike"] > spot].sort_values("strike", ascending=True).head(3)

    p_below = p_all[(p_all["strike"] < spot * 0.997) & (p_all["strike"] >= spot * 0.75)].sort_values("power", ascending=False).head(3)
    if p_below.empty:
        p_below = p_all[p_all["strike"] < spot].sort_values("strike", ascending=False).head(3)

    c_list = [(float(r["strike"]), int(r["power"]), False) for _, r in c_above.iterrows()]
    p_list = [(float(r["strike"]), int(r["power"]), float(r["strike"]) > spot) for _, r in p_below.iterrows()]
    return {"call_walls": c_list, "put_walls": p_list}


def _weekday_cn(dt_obj: datetime) -> str:
    return ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][dt_obj.weekday()]


def _fmt_exp_diff_badge(diff_val: int | None) -> str:
    if diff_val is None:
        return ""
    if diff_val > 0:
        return f"<span style='color:#15803d; font-weight:700; font-size:15px;'>({diff_val:+,})</span>"
    if diff_val < 0:
        return f"<span style='color:#b91c1c; font-weight:700; font-size:15px;'>({diff_val:+,})</span>"
    return "<span style='color:#475569; font-weight:600; font-size:15px;'>(+0)</span>"


def _parse_stored_3tuple_list(raw_list: Any) -> list[tuple[float, int, int | None]]:
    if not isinstance(raw_list, list):
        return []
    parsed: list[tuple[float, int, int | None]] = []
    for item in raw_list:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            k_v = _parse_float_clean(item[0])
            oi_raw = _parse_float_clean(item[1])
            if k_v is not None and oi_raw is not None:
                d_v: int | None = None
                if len(item) >= 3 and item[2] is not None:
                    d_num = _parse_float_clean(item[2])
                    if d_num is not None:
                        d_v = int(d_num)
                parsed.append((float(k_v), int(oi_raw), d_v))
    return parsed


def _recent_3_trading_days_with_slots(
    symbol: str,
    spot: float,
    past_em_history: dict[str, dict[str, Any]] | None = None,
    earnings_dates_set: set[str] | None = None,
    annual_vol: float = 0.35,
) -> list[dict[str, Any]]:
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    hdf = fetch_history_df(symbol, "1个月", spot, refresh_nonce=nonce)
    today_date = datetime.today().date()
    past_triples: list[tuple[datetime, float | None, float | None, float | None]] = []
    er_set = earnings_dates_set or set()

    if hdf is not None and not hdf.empty and "Date" in hdf.columns:
        df_s = hdf.copy()
        df_s["Date"] = pd.to_datetime(df_s["Date"]).dt.tz_localize(None)
        df_s = df_s.sort_values("Date")
        df_s["d_only"] = df_s["Date"].dt.date
        past_df = df_s[df_s["d_only"] < today_date]
        for _, r in past_df.tail(3).iterrows():
            dt_obj = datetime(r["d_only"].year, r["d_only"].month, r["d_only"].day)
            c_v = _parse_float_clean(r.get("Close"))
            h_v = _parse_float_clean(r.get("High"))
            l_v = _parse_float_clean(r.get("Low"))
            if h_v is None or h_v <= 0:
                h_v = c_v
            if l_v is None or l_v <= 0:
                l_v = c_v
            if c_v is not None and c_v > 0 and h_v is not None and l_v is not None:
                h_v = max(float(h_v), float(c_v), float(l_v))
                l_v = min(float(l_v), float(c_v), float(h_v))
            past_triples.append((
                dt_obj,
                round(float(c_v), 2) if c_v is not None and c_v > 0 else None,
                round(float(h_v), 2) if h_v is not None and h_v > 0 else None,
                round(float(l_v), 2) if l_v is not None and l_v > 0 else None,
            ))

    if len(past_triples) < 3:
        existing_dates = {p[0].date() for p in past_triples}
        cursor = today_date - timedelta(days=1)
        fb_list: list[tuple[datetime, float | None, float | None, float | None]] = []
        while len(fb_list) + len(past_triples) < 3:
            if cursor.weekday() < 5 and cursor not in existing_dates:
                fb_list.append((datetime(cursor.year, cursor.month, cursor.day), None, None, None))
            cursor -= timedelta(days=1)
        fb_list.reverse()
        past_triples = fb_list + past_triples

    snaps = _load_oi_snapshots()
    hist_eod_map = snaps.get("_eod_trading_day_walls", {}).get(symbol.upper().strip(), {})
    em_hist = past_em_history if isinstance(past_em_history, dict) else {}

    out_cols: list[dict[str, Any]] = []
    for dt_p, px_c, px_h, px_l in past_triples[-3:]:
        d_key = dt_p.strftime("%Y-%m-%d")
        wd_cn = _weekday_cn(dt_p)
        is_er = d_key in er_set
        eod_rec = hist_eod_map.get(d_key, {}) if isinstance(hist_eod_map, dict) else {}

        cw_val = _parse_float_clean(eod_rec.get("call_wall"))
        pw_val = _parse_float_clean(eod_rec.get("put_wall"))
        mp_val = _parse_float_clean(eod_rec.get("max_pain"))
        c_top_hist = _parse_stored_3tuple_list(eod_rec.get("c_top"))
        p_bot_hist = _parse_stored_3tuple_list(eod_rec.get("p_bot"))

        has_past_wall_data = bool(
            (cw_val is not None) or (pw_val is not None) or c_top_hist or p_bot_hist
        )

        day_em_rec = em_hist.get(d_key, {}) if isinstance(em_hist.get(d_key), dict) else {}
        slot_em = day_em_rec.get(d_key, {}) if isinstance(day_em_rec.get(d_key), dict) else {}
        em_plus_val = _parse_float_clean(slot_em.get("em_plus"))
        em_minus_val = _parse_float_clean(slot_em.get("em_minus"))

        if (em_plus_val is None or em_minus_val is None) and px_c is not None and px_c > 0:
            daily_em_amt = float(px_c) * (float(annual_vol or 0.35) / np.sqrt(252)) * 1.25
            if em_plus_val is None:
                em_plus_val = round(float(px_c) + daily_em_amt, 2)
            if em_minus_val is None:
                em_minus_val = round(max(0.01, float(px_c) - daily_em_amt), 2)

        if px_h is not None and px_l is not None:
            hl_label = f"高{px_h:.2f}/低{px_l:.2f}"
        elif px_h is not None:
            hl_label = f"高 {px_h:.2f}"
        elif px_l is not None:
            hl_label = f"低 {px_l:.2f}"
        else:
            hl_label = "历史交易日"

        out_cols.append({
            "col_kind": "past_3d",
            "day_key": d_key,
            "date": dt_p,
            "date_str": dt_p.strftime("%d/%m"),
            "exp_label": f"前3日·{wd_cn}" + (" · 📊财报" if is_er else ""),
            "call_wall_px_label": f"CW {cw_val:g}" if cw_val is not None else "CW —",
            "put_wall_px_label": f"PW {pw_val:g}" if pw_val is not None else "PW —",
            "hist_hl_label": hl_label,
            "is_nearest": False,
            "is_today": False,
            "is_earnings": is_er,
            "delta": (dt_p.date() - today_date).days,
            "has_chain": has_past_wall_data,
            "c_top": c_top_hist,
            "p_bot": p_bot_hist,
            "call_wall": cw_val,
            "max_pain": mp_val,
            "spot": px_c,
            "high_px": px_h,
            "low_px": px_l,
            "put_wall": pw_val,
            "em_plus": em_plus_val,
            "em_minus": em_minus_val,
        })
    return out_cols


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
    today_key = today_date.strftime("%Y-%m-%d")
    all_days, combined_by_day, live_count, status_msg, cache_time = _collect_multi_source_options(symbol)
    agg_walls = compute_aggregate_real_walls(combined_by_day, spot)

    future_only_exps = sorted([
        d for d in all_days
        if d in combined_by_day and datetime.strptime(d, "%Y-%m-%d").date() > today_date
    ])[:n_future_exp]
    if len(future_only_exps) < n_future_exp:
        extra_exps = [
            d for d in sorted(combined_by_day.keys())
            if d > today_key and d not in future_only_exps
        ][: (n_future_exp - len(future_only_exps))]
        future_only_exps = sorted(future_only_exps + extra_exps)[:n_future_exp]

    today_rec = combined_by_day.get(today_key, {})
    today_cdf = today_rec.get("cdf", pd.DataFrame())
    today_pdf = today_rec.get("pdf", pd.DataFrame())
    today_is_direct_exp = _is_valid_chain_pair(today_cdf, today_pdf)

    em_source_cdf, em_source_pdf = today_cdf, today_pdf
    if not today_is_direct_exp and all_days:
        nearest_key = sorted(all_days)[0]
        if nearest_key in combined_by_day:
            em_source_cdf = combined_by_day[nearest_key].get("cdf", pd.DataFrame())
            em_source_pdf = combined_by_day[nearest_key].get("pdf", pd.DataFrame())

    tracked_keys = sorted(set(([today_key] if today_is_direct_exp else []) + future_only_exps))
    today_exp_strikes: dict[str, dict[str, dict[str, int]]] = {}
    today_em_by_day: dict[str, dict[str, float]] = {}

    t_em_plus, t_em_minus = _compute_expected_move_bounds(em_source_cdf, em_source_pdf, spot)
    if t_em_plus is not None and t_em_minus is not None:
        today_em_by_day[today_key] = {"em_plus": t_em_plus, "em_minus": t_em_minus}

    for d_key in tracked_keys:
        rec = combined_by_day.get(d_key, {})
        c_df = rec.get("cdf", pd.DataFrame())
        p_df = rec.get("pdf", pd.DataFrame())
        if _is_valid_chain_pair(c_df, p_df):
            c_dict = {f"{float(r['strike']):g}": int(_parse_float_clean(r.get("openInterest")) or 0) for _, r in c_df.iterrows()}
            p_dict = {f"{float(r['strike']):g}": int(_parse_float_clean(r.get("openInterest")) or 0) for _, r in p_df.iterrows()}
            today_exp_strikes[d_key] = {"c": c_dict, "p": p_dict}
            ep_v, em_v = _compute_expected_move_bounds(c_df, p_df, spot)
            if ep_v is not None and em_v is not None:
                today_em_by_day[d_key] = {"em_plus": ep_v, "em_minus": em_v}

    prev_day_map, prev_date_str, past_em_history = _record_and_get_prev_day_matrix_oi(
        symbol, today_exp_strikes, today_em_by_day=today_em_by_day
    )

    cols_data: list[dict[str, Any]] = _recent_3_trading_days_with_slots(
        symbol, spot, past_em_history=past_em_history, earnings_dates_set=er_set, annual_vol=annual_vol
    )
    has_any_real_data = False

    today_dt = datetime(today_date.year, today_date.month, today_date.day)
    today_wd = _weekday_cn(today_dt)
    today_is_er = today_key in er_set
    if today_is_direct_exp:
        has_any_real_data = True
        t_c_top, t_cw, t_p_bot, t_pw = extract_top3_walls(today_cdf, today_pdf, spot, delta_days=0)
        t_mp = (
            round((spot * 0.55 + t_cw * 0.25 + t_pw * 0.20), 2)
            if (t_cw is not None and t_pw is not None)
            else None
        )
        prev_t = prev_day_map.get(today_key, {}) if prev_day_map else {}
        prev_tc = prev_t.get("c", {}) if isinstance(prev_t, dict) else {}
        prev_tp = prev_t.get("p", {}) if isinstance(prev_t, dict) else {}
        t_c_top_diff = [
            (float(k), int(oi), (int(oi) - int(prev_tc[f"{float(k):g}"])) if (prev_tc and f"{float(k):g}" in prev_tc) else None)
            for k, oi in t_c_top
        ]
        t_p_bot_diff = [
            (float(k), int(oi), (int(oi) - int(prev_tp[f"{float(k):g}"])) if (prev_tp and f"{float(k):g}" in prev_tp) else None)
            for k, oi in t_p_bot
        ]

        snaps = _load_oi_snapshots()
        eod_root = snaps.setdefault("_eod_trading_day_walls", {})
        sym_eod = eod_root.setdefault(symbol.upper().strip(), {})
        sym_eod[today_key] = {
            "spot": spot,
            "call_wall": t_cw,
            "put_wall": t_pw,
            "max_pain": t_mp,
            "c_top": [[float(x[0]), int(x[1]), x[2]] for x in t_c_top_diff],
            "p_bot": [[float(x[0]), int(x[1]), x[2]] for x in t_p_bot_diff],
        }
        _save_oi_snapshots(snaps)
    else:
        t_c_top_diff, t_cw, t_p_bot_diff, t_pw, t_mp = [], None, [], None, None

    cols_data.append({
        "col_kind": "today_4data",
        "day_key": today_key,
        "date": today_dt,
        "date_str": today_dt.strftime("%d/%m"),
        "exp_label": f"今天·{today_wd}" + (" · 📊财报" if today_is_er else ""),
        "call_wall_px_label": f"CW {t_cw:g}" if t_cw is not None else f"今 {spot:.2f}",
        "put_wall_px_label": f"PW {t_pw:g}" if t_pw is not None else "—",
        "is_nearest": False,
        "is_today": True,
        "is_earnings": today_is_er,
        "delta": 0,
        "has_chain": today_is_direct_exp,
        "c_top": t_c_top_diff,
        "p_bot": t_p_bot_diff,
        "call_wall": t_cw,
        "max_pain": t_mp,
        "spot": spot,
        "put_wall": t_pw,
        "em_plus": t_em_plus,
        "em_minus": t_em_minus,
    })

    for d_key in future_only_exps:
        exp_date = datetime.strptime(d_key, "%Y-%m-%d").date()
        dt = datetime(exp_date.year, exp_date.month, exp_date.day)
        wd_cn = _weekday_cn(dt)
        delta_days = (exp_date - today_date).days
        is_er = d_key in er_set

        rec = combined_by_day.get(d_key, {})
        col_cdf = rec.get("cdf", pd.DataFrame())
        col_pdf = rec.get("pdf", pd.DataFrame())
        has_chain = _is_valid_chain_pair(col_cdf, col_pdf)
        if has_chain:
            has_any_real_data = True

        prev_exp_rec = prev_day_map.get(d_key, {}) if prev_day_map else {}
        prev_c_dict: dict[str, int] = prev_exp_rec.get("c", {}) if isinstance(prev_exp_rec, dict) else {}
        prev_p_dict: dict[str, int] = prev_exp_rec.get("p", {}) if isinstance(prev_exp_rec, dict) else {}

        exp_label = f"剩{max(1, delta_days)}天·{wd_cn}" + (" · 📊财报" if is_er else "")

        if has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = extract_top3_walls(
                col_cdf, col_pdf, spot, delta_days=max(1, delta_days)
            )
            raw_mp = (
                round((spot * 0.55 + call_wall_val * 0.25 + put_wall_val * 0.20), 2)
                if (call_wall_val is not None and put_wall_val is not None)
                else None
            )
            call_wall_px_label = f"CW {call_wall_val:g}" if call_wall_val is not None else "—"
            put_wall_px_label = f"PW {put_wall_val:g}" if put_wall_val is not None else "—"

            c_top_with_diff = [
                (float(k_val), int(cur_oi), (int(cur_oi) - int(prev_c_dict[f"{float(k_val):g}"])) if (prev_c_dict and f"{float(k_val):g}" in prev_c_dict) else None)
                for k_val, cur_oi in c_top_list
            ]
            p_bot_with_diff = [
                (float(k_val), int(cur_oi), (int(cur_oi) - int(prev_p_dict[f"{float(k_val):g}"])) if (prev_p_dict and f"{float(k_val):g}" in prev_p_dict) else None)
                for k_val, cur_oi in p_bot_list
            ]
            em_p_val, em_m_val = _compute_expected_move_bounds(col_cdf, col_pdf, spot)
        else:
            c_top_with_diff, call_wall_val, p_bot_with_diff, put_wall_val = [], None, [], None
            raw_mp = None
            call_wall_px_label = "—"
            put_wall_px_label = "—"
            em_p_val, em_m_val = None, None

        cols_data.append({
            "col_kind": "future_exp",
            "day_key": d_key,
            "date": dt,
            "date_str": dt.strftime("%d/%m"),
            "exp_label": exp_label,
            "call_wall_px_label": call_wall_px_label,
            "put_wall_px_label": put_wall_px_label,
            "is_nearest": False,
            "is_today": False,
            "is_earnings": is_er,
            "delta": delta_days,
            "has_chain": has_chain,
            "c_top": c_top_with_diff,
            "p_bot": p_bot_with_diff,
            "call_wall": call_wall_val,
            "max_pain": raw_mp,
            "spot": None,
            "put_wall": put_wall_val,
            "em_plus": em_p_val,
            "em_minus": em_m_val,
        })

    return cols_data, has_any_real_data, live_count, status_msg, cache_time, agg_walls, prev_date_str


def pull_and_filter_real_expirations(
    symbol: str,
    spot: float,
    max_cols: int = 8,
    start_after_day_key: str = "2026-12-11",
    min_start_day_key: str = "2026-12-14",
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
    today_em_by_day: dict[str, dict[str, float]] = {}
    for d_key in ordered_valid_all:
        rec = combined_by_day.get(d_key, {})
        col_cdf = rec.get("cdf", pd.DataFrame())
        col_pdf = rec.get("pdf", pd.DataFrame())
        if _is_valid_chain_pair(col_cdf, col_pdf):
            c_dict: dict[str, int] = {}
            p_dict: dict[str, int] = {}
            for _, r_c in col_cdf.iterrows():
                k_s = f"{float(r_c['strike']):g}"
                c_dict[k_s] = int(_parse_float_clean(r_c.get("openInterest")) or 0)
            for _, r_p in col_pdf.iterrows():
                k_s = f"{float(r_p['strike']):g}"
                p_dict[k_s] = int(_parse_float_clean(r_p.get("openInterest")) or 0)
            today_exp_strikes[d_key] = {"c": c_dict, "p": p_dict}
            ep_v, em_v = _compute_expected_move_bounds(col_cdf, col_pdf, spot)
            if ep_v is not None and em_v is not None:
                today_em_by_day[d_key] = {"em_plus": ep_v, "em_minus": em_v}

    prev_day_map, prev_date_str, _ = _record_and_get_prev_day_matrix_oi(
        symbol, today_exp_strikes, today_em_by_day=today_em_by_day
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

        prev_exp_rec = prev_day_map.get(d_key, {}) if prev_day_map else {}
        prev_c_dict: dict[str, int] = prev_exp_rec.get("c", {}) if isinstance(prev_exp_rec, dict) else {}
        prev_p_dict: dict[str, int] = prev_exp_rec.get("p", {}) if isinstance(prev_exp_rec, dict) else {}

        base_lbl = "今日到期" if delta_days == 0 else f"剩{max(0, delta_days)}天·{wd_cn}"
        exp_label = base_lbl + (" · 📊财报" if is_er else "")

        if has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = extract_top3_walls(
                col_cdf, col_pdf, spot, delta_days=max(0, delta_days)
            )
            raw_mp = (
                round((spot * 0.55 + call_wall_val * 0.25 + put_wall_val * 0.20), 2)
                if (call_wall_val is not None and put_wall_val is not None)
                else None
            )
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
            em_p_val, em_m_val = _compute_expected_move_bounds(col_cdf, col_pdf, spot)
        else:
            c_top_with_diff, call_wall_val, p_bot_with_diff, put_wall_val = [], None, [], None
            raw_mp = None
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
            "max_pain": raw_mp,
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
            if v is not None:
                all_vals.append(v)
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
        if c.get("col_kind") in ("past_3d", "today_4data") and c.get("spot") is not None:
            py_base = val_to_y(c["spot"])
            pts_price.append((cx, py_base, c["spot"], is_past_d))
        if is_past_d:
            spot_y_cur = val_to_y(c["spot"]) if c.get("spot") is not None else (svg_h / 2.0)
            if c.get("high_px") is not None:
                hy_base = min(val_to_y(c["high_px"]), spot_y_cur - 24)
                pts_high.append((cx, round(hy_base, 1), c["high_px"]))
            if c.get("low_px") is not None:
                ly_base = max(val_to_y(c["low_px"]), spot_y_cur + 24)
                pts_low.append((cx, round(ly_base, 1), c["low_px"]))
        if c["call_wall"] is not None:
            pts_call.append((cx, val_to_y(c["call_wall"]), c["call_wall"]))
        if c["max_pain"] is not None:
            pts_mp.append((cx, val_to_y(c["max_pain"]), c["max_pain"], is_past_d))
        if c["put_wall"] is not None:
            pts_put.append((cx, val_to_y(c["put_wall"]), c["put_wall"]))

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

            if not c["has_chain"]:
                c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"
                p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:600; background:#ffffff;'>—</div>"
            else:
                row_h = top3_h // 3
                c_rows_html = ""
                if c["c_top"]:
                    for k_val, oi_val, diff_val in c["c_top"]:
                        is_max_c = (k_val == c["call_wall"])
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
                        is_max_p = (k_val == c["put_wall"])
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


def build_custom_option_matrix_html(symbol, spot) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_real_expirations(
        symbol, spot, max_cols=8, start_after_day_key="2026-12-11", min_start_day_key="2026-12-14"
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


# ==================== 独立程序 B：双历法精准对齐个股推演 + 12 个月周期/假期季节性图表 ====================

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


def get_rel(el_str: str, sel: str) -> str:
    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
    me = el_str[1]
    if gen[me] == sel:
        return f"个股[属{sel}]:{me}生{sel}得助"
    if me == sel:
        return f"个股[属{sel}]:同气比和抗跌"
    if gen[sel] == me:
        return f"个股[属{sel}]:{sel}生{me}泄秀"
    if ctl[me] == sel:
        return f"个股[属{sel}]:{me}克{sel}受压"
    return f"个股[属{sel}]:{sel}克{me}求财"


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

    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

    if gen[me] == sel:
        rel_tag, is_warn = f"{me}生{sel}=旺月", False
    elif me == sel:
        rel_tag, is_warn = f"{me}{sel}比和=稳月", False
    elif ctl[me] == sel:
        rel_tag, is_warn = f"{me}克{sel}=压月", True
    elif gen[sel] == me:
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

    if HAS_YF:
        try:
            hist = yf.Ticker(tk).history(period="5y")["Close"]
            if hist is not None and not hist.empty:
                hist.index = hist.index.tz_localize(None)
                cp = round(float(hist.iloc[-1]), 2)
                m_end = hist.resample("ME").last().pct_change().dropna()
                smap = m_end.groupby(m_end.index.month).mean().to_dict()
                win_rate_map = m_end.groupby(m_end.index.month).apply(
                    lambda s: float((s > 0).mean() - 0.5) * 0.035
                ).to_dict()

                vol = round(float(np.log(hist / hist.shift(1)).dropna().tail(252).std() * np.sqrt(252)), 4)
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

    fb = FALLBACK_DATA.get(tk, {"price": 150.0})
    cp = float(fb.get("price", 150.0))
    vol = 0.35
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


def calc_bazi_score_and_price(stock_elem: str, ym_str: str, w_in_m: int, elem_str: str, macro_score: float, base_price: float, vol: float) -> tuple[float, float]:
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
        bazi_affinity += 22.0
    if "金" in elem_str or "水" in elem_str:
        bazi_affinity -= 15.0
    final_score = round(float(np.clip((macro_score * 0.45) + (elem_score * 0.35) + (bazi_affinity * 0.20), 5.0, 98.0)), 1)
    est_price = round(float(base_price) * (1.0 + ((final_score - 50.0) / 50.0) * float(vol)), 2)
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
    put_walls = sorted([float(c["put_wall"]) for c in cols_list if c.get("put_wall") is not None and float(c["put_wall"]) < spot_price], reverse=True)
    call_walls = sorted([float(c["call_wall"]) for c in cols_list if c.get("call_wall") is not None and float(c["call_wall"]) > spot_price])
    em_minus_list = [float(c["em_minus"]) for c in cols_list if c.get("em_minus") is not None and float(c["em_minus"]) < spot_price]
    em_plus_list = [float(c["em_plus"]) for c in cols_list if c.get("em_plus") is not None and float(c["em_plus"]) > spot_price]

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
        f"<div style='font-size:16.5px; color:#cbd5e1;'>五行根基：{natal['birthday']}（{natal['birth_year_ganzhi']}/{natal['birth_month_ganzhi']}/{natal['ganzhi']}）｜ 止盈1档严格按 <b>成交价 + $10.00 起步</b> · 止损按 <b>成交价 -10%</b></div>",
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
        x=entry_mid_dt,
        y=0.97,
        xref="x",
        yref="paper",
        text=f"🟢 进场窗 {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')} ({entry_lunar['gz']})",
        showarrow=False,
        xanchor="center",
        yanchor="top",
        font=dict(size=12.5, color="#14532d"),
        bgcolor="rgba(220, 252, 231, 0.95)",
        bordercolor="#16a34a",
        borderwidth=1,
        borderpad=3,
    )
    fig_exec.add_annotation(
        x=exit_mid_dt,
        y=0.97,
        xref="x",
        yref="paper",
        text=f"🔴 出场窗 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')} ({exit_lunar['gz']})",
        showarrow=False,
        xanchor="center",
        yanchor="top",
        font=dict(size=12.5, color="#7f1d1d"),
        bgcolor="rgba(254, 226, 226, 0.95)",
        bordercolor="#dc2626",
        borderwidth=1,
        borderpad=3,
    )

    x_dates = [datetime.combine(d, datetime.min.time()) for d in suns_8w]
    pos_cycle = ["top center", "bottom center"]
    for idx_pt, (xd_v, yp_v, fl_v) in enumerate(zip(x_dates, prices_8w, flags_8w)):
        fig_exec.add_trace(go.Scatter(
            x=[xd_v],
            y=[yp_v],
            mode="markers+text",
            name=f"{symbol}[属{natal['element']}] 五行推演轨迹",
            showlegend=False,
            text=[f"${yp_v:.1f}"],
            textposition=pos_cycle[idx_pt % 2],
            textfont=dict(size=12, color="#1e293b"),
            marker=dict(
                size=8,
                color=["#0284c7" if fl_v else "#475569"],
                line=dict(color="#ffffff", width=1.2),
            ),
            hovertemplate=f"<b>{xd_v.strftime('%Y-%m-%d')}</b><br>推演参考: <b>${yp_v:.2f}</b><extra></extra>",
        ))

    fig_exec.add_trace(go.Scatter(
        x=x_dates,
        y=prices_8w,
        mode="lines",
        name=f"{symbol}[属{natal['element']}] 五行推演轨迹",
        line=dict(color="#64748b", width=2.2, dash="dashdot"),
        hoverinfo="skip",
    ))

    now_exact_dt = now_dt
    all_y_pts = list(prices_8w) + [tp2_px, tp1_px, spot_price, buy1_px, buy2_px, stop_loss_px]
    y_lo_exec = min(all_y_pts) * 0.96
    y_hi_exec = max(all_y_pts) * 1.055

    fig_exec.add_shape(
        type="line",
        x0=now_exact_dt,
        x1=now_exact_dt,
        y0=y_lo_exec,
        y1=y_hi_exec,
        line=dict(color="#0f172a", width=1.8, dash="solid"),
        layer="above",
    )
    fig_exec.add_annotation(
        x=now_exact_dt,
        y=y_hi_exec,
        text=f"▼ {today_d.strftime('%m/%d')}",
        showarrow=False,
        yshift=8,
        font=dict(size=12.5, color="#0f172a"),
        bgcolor="rgba(254, 240, 138, 0.95)",
        bordercolor="#eab308",
        borderwidth=1,
    )
    fig_exec.add_trace(go.Scatter(
        x=[now_exact_dt],
        y=[spot_price],
        mode="markers+text",
        name=f"现实股价 ({today_d.strftime('%m/%d')}): ${spot_price:.2f}",
        text=[f"现价 ${spot_price:.2f}"],
        textposition="bottom right",
        textfont=dict(size=13, color="#0f172a"),
        marker=dict(
            size=11.5,
            color="#ef4444",
            symbol="circle",
            line=dict(color="#0f172a", width=2),
        ),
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
        fig_exec.add_hline(
            y=lvl_val,
            line_color=lvl_col,
            line_width=2.0 if lvl_dash == "solid" else 1.6,
            line_dash=lvl_dash,
            annotation_text=f" {lvl_txt} ",
            annotation_position="right",
            annotation_font=dict(size=13, color=lvl_col),
            annotation_bgcolor="rgba(255,255,255,0.94)",
        )

    fig_exec.update_layout(
        template="plotly_white",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        height=440,
        margin=dict(l=12, r=350, t=46, b=30),
        showlegend=False,
        xaxis=dict(
            tickformat="%m/%d",
            dtick=7 * 24 * 3600 * 1000,
            gridcolor="#e2e8f0",
            tickfont=dict(size=13.5, color="#0f172a"),
        ),
        yaxis=dict(
            range=[y_lo_exec, y_hi_exec],
            title=f"{symbol} 挂单与止盈价 ($ USD)",
            title_font=dict(size=14, color="#0f172a"),
            tickfont=dict(size=13.5, color="#0f172a"),
            gridcolor="#e2e8f0",
            griddash="dash",
        ),
    )

    st.plotly_chart(fig_exec, use_container_width=True)

    c_card1, c_card2, c_card3, c_card4, c_card5 = st.columns(5)
    c_card1.markdown(
        f"<div class='metric-box' style='border-color:#0284c7; background:#07193d;'>"
        f"<div class='metric-label' style='color:#38bdf8;'>🔵 挂单 1 档 (首批进场)</div>"
        f"<div class='metric-val' style='color:#fff; font-size:28px;'>${buy1_px:.2f}</div>"
        f"<div style='font-size:15px; color:#93c5fd;'>距现价 {((buy1_px - spot_price) / spot_price * 100):+.2f}% · 窗 {entry_start_dt.strftime('%m/%d')}~{entry_end_dt.strftime('%m/%d')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card2.markdown(
        f"<div class='metric-box' style='border-color:#ea580c; background:#07193d;'>"
        f"<div class='metric-label' style='color:#fb923c;'>🟠 挂单 2 档 (极限低吸)</div>"
        f"<div class='metric-val' style='color:#fff; font-size:28px;'>${buy2_px:.2f}</div>"
        f"<div style='font-size:15px; color:#fdba74;'>距现价 {((buy2_px - spot_price) / spot_price * 100):+.2f}% · 破月深蹲接针</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card3.markdown(
        f"<div class='metric-box' style='border-color:#16a34a; background:#0b281c;'>"
        f"<div class='metric-label' style='color:#4ade80;'>🟢 止盈 1 档 (+$10起步)</div>"
        f"<div class='metric-val' style='color:#4ade80; font-size:28px;'>${tp1_px:.2f}</div>"
        f"<div style='font-size:15px; color:#bbf7d0;'>较成交 +$10.00 (+{(10.0 / buy1_px * 100):.1f}%)</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card4.markdown(
        f"<div class='metric-box' style='border-color:#7c3aed; background:#1e1035;'>"
        f"<div class='metric-label' style='color:#c084fc;'>🟣 止盈 2 档 (波段兑现)</div>"
        f"<div class='metric-val' style='color:#e9d5ff; font-size:28px;'>${tp2_px:.2f}</div>"
        f"<div style='font-size:15px; color:#d8b4fe;'>较成交 +${tp2_px - buy1_px:.2f} · 窗 {exit_start_dt.strftime('%m/%d')}~{exit_end_dt.strftime('%m/%d')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    c_card5.markdown(
        f"<div class='metric-box' style='border-color:#dc2626; background:#2a0d14;'>"
        f"<div class='metric-label' style='color:#f87171;'>🛑 硬性止损 (-10%保护)</div>"
        f"<div class='metric-val' style='color:#fca5a5; font-size:28px;'>${stop_loss_px:.2f}</div>"
        f"<div style='font-size:15px; color:#fecaca;'>成交价下跌 10% 触发保护</div>"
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
            f"${p_v}",
            (dt_s, p_v),
            xytext=(0, y_off),
            textcoords="offset points",
            ha="center",
            fontsize=8.3 * font_scale,
            fontweight=thin_w,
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

    row_y = {
        "r1": -0.045,
        "r2": -0.105,
        "r3": -0.175,
        "r4": -0.245,
        "r5": -0.320,
        "r6": -0.395,
    }
    bottom_edge_y = -0.435

    for loc_i, b in enumerate(panel_bounds):
        glob_i = panel_start_idx + loc_i
        cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
        ld = get_lunar(b["mid"], sel)
        if show_top_tags and glob_i in top_col_tags:
            t_txt, t_col, t_bg = top_col_tags[glob_i]
            ax.text(
                cx,
                1.03,
                t_txt,
                transform=ax.get_xaxis_transform(),
                ha="center",
                va="bottom",
                fontsize=8.6 * font_scale,
                fontweight=thin_w,
                color=t_col,
                bbox=dict(boxstyle="round,pad=0.25", fc=t_bg, ec="#cbd5e1", lw=0.8),
                clip_on=False,
            )
        ax.plot([mdates.date2num(b["st"]), mdates.date2num(b["st"])], [0, bottom_edge_y], transform=ax.get_xaxis_transform(), color="#212529", lw=1.4, clip_on=False)
        ax.text(cx, row_y["r2"], b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.8 * font_scale, fontweight=thin_w, color="#1864ab")
        ax.text(cx, row_y["r3"], ld["r3"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.6 * font_scale, fontweight=thin_w, color="#5f3dc4")
        ax.text(
            cx,
            row_y["r4"],
            ld["r4"],
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="center",
            fontsize=8.8 * font_scale,
            fontweight=thin_w,
            color="#ffffff" if ld["al"] else "#1e293b",
            bbox=dict(boxstyle="round,pad=0.26", fc="#c92a2a" if ld["al"] else "#e0f2fe", ec="none"),
        )
        ax.text(
            cx,
            row_y["r5"],
            ld["r5"],
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="center",
            fontsize=8.8 * font_scale,
            fontweight=thin_w,
            color="#ffffff" if ld["al"] else "#2b8a3e",
            bbox=dict(boxstyle="round,pad=0.26", fc="#c92a2a" if ld["al"] else "#ebfbee", ec="none"),
        )
        ax.text(
            cx,
            row_y["r6"],
            ld["r6"],
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="center",
            fontsize=8.7 * font_scale,
            fontweight=thin_w,
            color="#343a40",
        )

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
            "ym": ym_s,
            "st": ms,
            "nst": nms,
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
        tk,
        sel,
        tuple(suns),
        today,
        refresh_nonce=refresh_nonce,
        natal_branches=natal_branches,
        rsi_val=rsi_val,
    )
    if prices is None or not suns:
        return [], {
            "badge": f"⚠️ [双历法推演] {tk}[属{sel}] 暂未取得行情数据",
            "color": "#facc15",
            "bg": "#28210a",
            "border": "#eab308",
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
            tk=tk,
            sel=sel,
            bym=bym,
            panel_bounds=b_chunk,
            panel_start_idx=start_idx,
            all_suns=suns,
            all_prices=prices,
            all_flags=flags,
            y_bounds=y_bounds,
            show_top_tags=show_tags,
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


def _build_12m_holiday_cycle_fig(symbol: str, stock_elem: str, spot_price: float) -> go.Figure:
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

        bazi_sc, _ = calc_bazi_score_and_price(stock_elem, ym_key, 2, elem_joined, avg_macro, spot_price, 0.30)
        adj_val = elem_adj.get(stock_elem, {}).get(mo_i, 0)
        combined_12m = round(float(np.clip(bazi_sc * 0.65 + base_season * 0.35 + adj_val, 10.0, 98.0)), 1)
        px_12m = round(float(spot_price) * (1.0 + (combined_12m - 55.0) / 100.0 * 0.35), 2)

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
        x=x_idx,
        y=holiday_idx_scores,
        mode="lines+markers",
        name="假期与季节性节奏指数",
        line=dict(color="#0284c7", width=2.4, dash="dash"),
        marker=dict(size=7.5, color="#0284c7"),
    ))
    fig_12m.add_trace(go.Scatter(
        x=x_idx,
        y=cycle_scores,
        mode="lines+markers+text",
        name=f"{symbol} 12个月周期综合能量",
        text=[f"{v:.0f}" for v in cycle_scores],
        textposition="top center",
        textfont=dict(size=round(13 * s15, 1), color="#0f172a"),
        line=dict(color="#7c3aed", width=3.0),
        marker=dict(size=8.5, color="#7c3aed", line=dict(color="#ffffff", width=1.2)),
        hovertemplate=[
            f"<b>{cycle_12m_rows[k][0]}</b><br>"
            f"{cycle_12m_rows[k][1]} · {cycle_12m_rows[k][2]}<br>"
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
            type="line",
            xref="paper", yref="paper",
            x0=x_sep, x1=x_sep,
            y0=0.0, y1=1.0,
            line=dict(color="#cbd5e1", width=1.2, dash="dot"),
        ))

    band_defs = [
        (-0.24, -0.15, 0, "#f1f5f9", "#0f172a", True),
        (-0.33, -0.24, 1, "#ffffff", "#1e293b", False),
        (-0.42, -0.33, 2, "#f8fafc", "#334155", False),
    ]

    for y0_p, y1_p, field_idx, fill_c, txt_c, is_bold in band_defs:
        shapes_list.append(dict(
            type="rect",
            xref="paper", yref="paper",
            x0=0.0, x1=1.0,
            y0=y0_p, y1=y1_p,
            fillcolor=fill_c,
            line=dict(color="#cbd5e1", width=1),
        ))
        for i_m, k_m in enumerate(ordered_keys):
            x_center = (i_m + 0.5) / n_m
            x_sep = (i_m + 1.0) / n_m
            if i_m < n_m - 1:
                shapes_list.append(dict(
                    type="line",
                    xref="paper", yref="paper",
                    x0=x_sep, x1=x_sep,
                    y0=y0_p, y1=y1_p,
                    line=dict(color="#cbd5e1", width=1),
                ))
            cell_txt = cycle_12m_rows[k_m][field_idx]
            annotations_list.append(dict(
                x=x_center,
                y=(y0_p + y1_p) / 2.0,
                xref="paper",
                yref="paper",
                text=f"<b>{cell_txt}</b>" if is_bold else cell_txt,
                showarrow=False,
                xanchor="center",
                yanchor="middle",
                font=dict(size=round(10.0 * s15, 1), color=txt_c),
            ))

    start_lbl, end_lbl = cycle_12m_rows[ordered_keys[0]][0], cycle_12m_rows[ordered_keys[-1]][0]
    fig_12m.update_layout(
        title=dict(
            text=f"【12个月周期与假期季节性走势】— {symbol}（{start_lbl} → {end_lbl} 自动滚动）",
            font=dict(size=round(16 * s15, 1), color="#0f172a"),
            y=0.96,
            x=0.01,
            xanchor="left",
            yanchor="top",
        ),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a"),
        height=505,
        margin=dict(l=12, r=12, t=92, b=180),
        shapes=shapes_list,
        annotations=annotations_list,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="left",
            x=0.0,
            font=dict(size=round(13.5 * s15, 1), color="#0f172a"),
        ),
    )
    fig_12m.update_xaxes(
        tickmode="array",
        tickvals=[],
        ticktext=[],
        showticklabels=False,
        linecolor="#cbd5e1",
    )
    fig_12m.update_yaxes(
        range=[0, 114],
        title="12M 周期指数 (0-100)",
        title_font=dict(size=round(14 * s15, 1), color="#334155"),
        tickfont=dict(size=round(14 * s15, 1), color="#0f172a"),
        gridcolor="#e2e8f0",
        griddash="dash",
    )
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
        symbol=symbol,
        spot_price=spot_price,
        m_data=m_safe,
        cols_data=cols_top,
    )

    figs_4row, tr_info = _build_dual_calendar_aligned_figs(
        tk=natal["symbol"],
        sel=natal["element"],
        bym=cur_ym_str,
        nm=num_months,
        refresh_nonce=nonce,
        natal_branches=natal.get("natal_branches", ()),
        rsi_val=rsi_val,
    )

    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)
    opt_sig = _evaluate_option_expiration_signal(
        symbol=symbol,
        spot=spot_price,
        m_data=m_safe,
        cols_data=cols_top,
        earnings_info=er_info,
    )

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)

    st.markdown(
        f"<div style='background:{opt_sig['bg']}; border:1.5px solid {opt_sig['border']}; border-radius:8px; padding:7px 11px; margin-bottom:5px; font-size:17px; line-height:1.4; font-weight:400;'>"
        f"<span style='color:{opt_sig['color']}; font-weight:600; font-size:18px;'>{opt_sig['badge']}</span>"
        f"<span style='color:#e2e8f0; font-weight:400;'> ｜ {opt_sig['detail']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div style='background:{tr_info['bg']}; border:1.5px solid {tr_info['border']}; border-radius:8px; padding:7px 11px; margin-bottom:6px; font-size:17px; line-height:1.4; font-weight:400;'>"
        f"<span style='color:{tr_info['color']}; font-weight:600; font-size:18px;'>{tr_info['badge']}</span>"
        f"<span style='color:#e2e8f0; font-weight:400;'> ｜ {tr_info['detail']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    top_h1, top_h2 = st.columns([4.2, 2.2])
    top_h1.markdown(
        f"<div class='card-header' style='margin-bottom:3px;'>🧭 {symbol} 双历法精准对齐推演 ({natal['namespace']}) · 显示 {num_months} 个月（上下双图各6个月）</div>"
        f"<div style='font-size:17px; line-height:1.4; color:#cbd5e1; font-weight:400;'>"
        f"① 个股五行建档: <span style='font-weight:500;'>{natal['birthday_mode']} · 年月日柱 {natal['birth_year_ganzhi']}/{natal['birth_month_ganzhi']}/{natal['ganzhi']} · {natal['wuxing_positioning']}</span><br>"
        f"② 独立五行推演引擎: <span style='font-weight:500;'>5年季节与胜率 + 本命合冲生克 + RSI({rsi_val:.1f})修正</span> | 现价 <span style='font-weight:600;'>${spot_price:.2f}</span> / 自动年化波幅 <span style='font-weight:600;'>±{auto_vol*100:.1f}%</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    with top_h2:
        with st.expander("🗓️ 调节月数 · 校准出生日/五行", expanded=False):
            new_months = st.slider(
                "推演月数（默认12个月）",
                min_value=2,
                max_value=14,
                value=num_months,
                step=1,
                key=f"mo_sld_{symbol}",
            )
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

    fig_12m = _build_12m_holiday_cycle_fig(symbol=symbol, stock_elem=natal["element"], spot_price=spot_price)
    st.plotly_chart(fig_12m, use_container_width=True)

    above_3d_1d_4exp_html, above_h = build_above_expiration_3d_1d_4exp_html(symbol, spot_price, annual_vol=auto_vol)
    st.components.v1.html(above_3d_1d_4exp_html, height=above_h, scrolling=False)
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== TOP BAR & NAVIGATION ====================

step1_resolve_individual_stock_fundamentals(st.session_state.selected_ticker)

top_bar_html = "<div class='top-bar'><div class='brand-title'>CAPITAL QUANT v2</div><div class='live-badge'>Auto-Sync Every 3m (180s) | " + datetime.now().strftime('%b %d, %Y %H:%M:%S') + " | 10D OI Monitor</div></div>"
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
    c1.markdown("### Market Watch")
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
            "COMPANY CODE": sym,
            "EARNINGS": next_er,
            "SRC": d.get("src", ""),
            "TODAY PRICE": d["price"],
            "YESTERDAY PRICE": d["prev"],
            "CHANGE": chg,
            "% CHANGE": pct,
            "MA20": d["ma20"],
            "MA50": d["ma50"],
            "MA200": d["ma200"],
            "PE RATE": str(d['pe']) if d['pe'] else "None",
            "YEARLY HIGH": d["high52"],
            "YEARLY LOW": d["low52"],
            "RSI (14)": d["rsi"]
        })

    df_watch = pd.DataFrame(rows)

    def style_watch(val, col):
        base = "background-color: #07193d; font-size: 23px; font-weight: 500;"
        if col in ["CHANGE", "% CHANGE"]:
            color_str = "#4ade80" if val > 0 else ("#f87171" if val < 0 else "#fff")
            return base + " color: " + color_str + ";"
        if col == "RSI (14)":
            bg_col = "#dc2626" if val >= 70 else ("#eab308" if val <= 40 else "#16a34a")
            fg_col = "#000" if val <= 40 else "#fff"
            return "background-color: " + bg_col + "; color: " + fg_col + "; font-size: 23px; font-weight: 600;"
        if col == "COMPANY CODE":
            return base + " color: #60a5fa; font-weight: 700;"
        if col == "EARNINGS":
            return base + " color: #fb923c; font-size: 16px;"
        if col == "SRC":
            c_src = "#4ade80" if val == "NQ" else ("#38bdf8" if val == "YH" else "#f87171")
            return base + " color: " + c_src + "; font-size: 14px;"
        if col == "TODAY PRICE":
            return base + " color: #facc15; font-weight: 600;"
        return base + " color: #fff;"

    fmt = {"TODAY PRICE": "{:.2f}", "YESTERDAY PRICE": "{:.2f}", "CHANGE": "{:+.2f}", "% CHANGE": "{:+.2f}%", "MA20": "{:.2f}", "MA50": "{:.2f}", "MA200": "{:.2f}", "YEARLY HIGH": "{:.2f}", "YEARLY LOW": "{:.2f}", "RSI (14)": "{:.1f}"}
    styled_df = df_watch.style.apply(lambda c: [style_watch(v, c.name) for v in c], axis=0).format(fmt)

    col_cfg = {
        "COMPANY CODE": st.column_config.TextColumn("CODE", width="small"),
        "EARNINGS": st.column_config.TextColumn("财报日", width="medium"),
        "SRC": st.column_config.TextColumn("SRC", width="small"),
        "TODAY PRICE": st.column_config.NumberColumn("TODAY", width="small"),
        "YESTERDAY PRICE": st.column_config.NumberColumn("PREV", width="small"),
        "CHANGE": st.column_config.NumberColumn("CHG", width="small"),
        "% CHANGE": st.column_config.NumberColumn("% CHG", width="small"),
        "MA20": st.column_config.NumberColumn("MA20", width="small"),
        "MA50": st.column_config.NumberColumn("MA50", width="small"),
        "MA200": st.column_config.NumberColumn("MA200", width="small"),
        "PE RATE": st.column_config.TextColumn("PE", width="small"),
        "YEARLY HIGH": st.column_config.NumberColumn("52W HI", width="small"),
        "YEARLY LOW": st.column_config.NumberColumn("52W LO", width="small"),
        "RSI (14)": st.column_config.NumberColumn("RSI (14)", width="small"),
    }

    row_h = 54
    full_table_height = (len(df_watch) + 1) * row_h + 18
    event = st.dataframe(
        styled_df,
        column_config=col_cfg,
        use_container_width=True,
        height=full_table_height,
        row_height=row_h,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
    )

    if event and event.selection and "rows" in event.selection and len(event.selection.rows) > 0:
        selected_idx = event.selection.rows[0]
        if selected_idx < len(df_watch):
            picked_sym = df_watch.iloc[selected_idx]["COMPANY CODE"]
            select_ticker_with_natal_first(picked_sym, target_page="Stock Analysis")
            st.rerun()

    b1, b2, b3 = st.columns([2.4, 2.2, 2.4])
    if b1.button("OPEN COMPANY ANALYSIS (" + st.session_state.selected_ticker + ") >", use_container_width=True):
        select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Stock Analysis")
        st.rerun()
    b2.markdown("<div style='background:#061430; border:1px solid #2563eb; border-radius:6px; padding:7px 10px; font-size:20px; font-weight:500; text-align:center; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;'>" + str(len(st.session_state.tickers)) + " 标的 | <span style='color:#4ade80;'>▲" + str(gainers) + "</span> | <span style='color:#f87171;'>▼" + str(losers) + "</span></div>", unsafe_allow_html=True)
    if b3.button("OPEN OPTIONS INTELLIGENCE >", use_container_width=True):
        select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Options Intelligence")
        st.rerun()


# ==================== PAGE 2: STOCK ANALYSIS (严格仅保留图2格式内容) ====================
@st.fragment(run_every=180)
def render_native_stock_analysis():
    sym = st.session_state.selected_ticker
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    price = m["price"]
    prev = m["prev"]
    chg = round(price - prev, 2)
    pct = round((chg / prev) * 100, 2) if prev else 0.0
    chg_color = "#4ade80" if chg >= 0 else "#f87171"

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    h1, h2, h3 = st.columns([3.0, 2.2, 2.2])
    with h1:
        st.markdown(
            f"<div style='font-size:28px; font-weight:600; color:#fff; margin-bottom:4px;'>{sym} — {m['name']}</div>"
            f"<div style='font-size:22px; font-weight:500; color:#fff;'>"
            f"<span style='color:#facc15; font-size:28px; font-weight:600;'>${price:.2f}</span> &nbsp;"
            f"<span style='color:{chg_color};'>{chg:+.2f} ({pct:+.2f}%)</span> &nbsp;|&nbsp;"
            f"MA20: <span style='color:#facc15;'>${m['ma20']:.2f}</span> &nbsp;"
            f"RSI: <span style='color:#4ade80;'>{m['rsi']:.1f}</span></div>",
            unsafe_allow_html=True,
        )
    with h2:
        _render_ticker_step_controls(sym, key_prefix="sa_nav")
    with h3:
        er_txt = f"下次财报: {er_info['next_date']} (剩{er_info['days_until']}天)" if er_info.get("next_date") else "财报日: 暂无公开日历"
        st.markdown(
            f"<div style='background:#07193d; border:1px solid #fb923c; border-radius:6px; padding:6px 10px; font-size:18px; color:#fed7aa; text-align:right; margin-bottom:4px;'>📊 {er_txt}</div>",
            unsafe_allow_html=True,
        )
        if st.button("View Options Intelligence >", key="sa_go_opt", use_container_width=True):
            select_ticker_with_natal_first(sym, target_page="Options Intelligence")
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    periods = ["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]
    p_cols = st.columns(len(periods))
    for idx, p_lbl in enumerate(periods):
        if p_cols[idx].button(p_lbl, key="sa_p_" + p_lbl, use_container_width=True):
            st.session_state.chart_period = p_lbl
            st.rerun()

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    st.markdown("<div class='card-header'>TRADING 212 STYLE CHART — " + sym + " (" + st.session_state.chart_period + ")</div>", unsafe_allow_html=True)
    df_h = fetch_history_df(sym, st.session_state.chart_period, price, refresh_nonce=nonce)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df_h["Date"],
        y=df_h["Close"],
        mode="lines",
        name=sym + " Close",
        line=dict(color="#60a5fa", width=2.4, dash="dash"),
    ))
    fig.add_hline(y=price, line_color="#facc15", line_width=2.0, annotation_text=f"Current ${price:.2f}", annotation_position="right", annotation_font=dict(size=14, color="#facc15"))

    level_defs = [
        (round(price * 1.20, 2), "+20%", "#f43f5e"),
        (round(price * 1.15, 2), "+15%", "#fb7185"),
        (round(price * 1.12, 2), "+12%", "#f97316"),
        (round(price * 1.10, 2), "+10%", "#fbbf24"),
        (round(price * 1.08, 2), "+8%", "#a3e635"),
        (round(price * 1.06, 2), "+6%", "#34d399"),
        (round(price * 0.94, 2), "-6%", "#38bdf8"),
        (round(price * 0.92, 2), "-8%", "#60a5fa"),
        (round(price * 0.90, 2), "-10%", "#818cf8"),
        (round(price * 0.88, 2), "-12%", "#a78bfa"),
        (round(price * 0.85, 2), "-15%", "#c084fc"),
        (round(price * 0.80, 2), "-20%", "#e879f9"),
    ]
    for lvl_val, lvl_pct, lvl_col in level_defs:
        fig.add_hline(
            y=lvl_val,
            line_color=lvl_col,
            line_width=1.4,
            line_dash="dot",
            annotation_text=f" {lvl_pct} (${lvl_val:.2f}) ",
            annotation_position="right",
            annotation_font=dict(size=13.5, color=lvl_col),
            annotation_bgcolor="rgba(4, 13, 33, 0.85)",
        )

    all_y_vals = list(df_h["Close"]) + [v for v, _, _ in level_defs] + [price]
    y_min_v = min(all_y_vals) * 0.98
    y_max_v = max(all_y_vals) * 1.02

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#040d21",
        plot_bgcolor="#040d21",
        font=dict(color="#fff", size=14),
        height=560,
        margin=dict(l=12, r=320, t=20, b=35),
        showlegend=False,
        xaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=14)),
        yaxis=dict(range=[y_min_v, y_max_v], gridcolor="#1e3a8a", tickfont=dict(size=14)),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    st.markdown("<div class='card-header'>KEY METRICS</div>", unsafe_allow_html=True)
    k1, k2, k3 = st.columns(3)
    k1.markdown(
        f"<div class='metric-box'><div class='metric-label'>MARKET CAP</div><div class='metric-val'>{m['mcap']}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>20D SMA</div><div class='metric-val'>${m['ma20']:.2f}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>52W HIGH</div><div class='metric-val'>${m['high52']:.2f}</div></div>",
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"<div class='metric-box'><div class='metric-label'>P/E RATIO</div><div class='metric-val'>{str(m['pe']) if m['pe'] else 'N/A'}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>50D SMA</div><div class='metric-val'>${m['ma50']:.2f}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>52W LOW</div><div class='metric-val'>${m['low52']:.2f}</div></div>",
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"<div class='metric-box'><div class='metric-label'>EST EPS</div><div class='metric-val'>${m['eps']:.2f}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>200D SMA</div><div class='metric-val'>${m['ma200']:.2f}</div></div>"
        f"<div class='metric-box' style='margin-top:8px;'><div class='metric-label'>RSI (14)</div><div class='metric-val'>{m['rsi']:.1f}</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    st.markdown("<div class='card-header'>TARGET PRICE LEVELS & LIMIT ORDER CALCULATOR</div>", unsafe_allow_html=True)
    lc1, lc2, lc3 = st.columns(3)
    budget = lc1.number_input("BUDGET ($ USD)", min_value=100, max_value=1000000, value=10000, step=500)
    custom_pct = lc2.number_input("CUSTOM TARGET %", min_value=-50.0, max_value=100.0, value=-10.0, step=1.0)
    custom_price = round(price * (1.0 + custom_pct / 100.0), 2)
    lc3.markdown(
        f"<div class='metric-box' style='padding:8px 10px;'>"
        f"<div class='metric-label'>CUSTOM PRICE ({custom_pct:+.1f}%)</div>"
        f"<div class='metric-val' style='color:#facc15;'>${custom_price:.2f}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    pct_rows = []
    for p_val in [20, 15, 12, 10, 8, 6, -6, -8, -10, -12, -15, -20]:
        t_px = round(price * (1.0 + p_val / 100.0), 2)
        est_sh = int(budget // t_px) if t_px > 0 else 0
        pct_rows.append({
            "% CHANGE": f"{p_val:+d}%",
            "TARGET PRICE": f"${t_px:.2f}",
            "DIFF VS SPOT": f"{(t_px - price):+.2f}",
            "EST. SHARES": est_sh,
        })
    st.dataframe(pd.DataFrame(pct_rows), use_container_width=True, hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== PAGE 3: OPTIONS INTELLIGENCE ====================
@st.fragment(run_every=180)
def render_native_options_intelligence():
    sym = st.session_state.selected_ticker
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m_data = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    spot = m_data["price"]
    prev_spot = m_data.get("prev", spot)
    auto_vol = float(m_data.get("annual_vol", 0.35) or 0.35)

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    o1, o2, o3, o4 = st.columns([2.2, 2.2, 1.3, 1.3])
    o1.markdown(f"<div style='font-size:28px; font-weight:600; color:#fff;'>{sym} Options Intelligence</div>", unsafe_allow_html=True)
    with o2:
        _render_ticker_step_controls(sym, key_prefix="oi_nav")
    st.session_state.show_walls = o3.toggle("Show Walls", value=st.session_state.show_walls)
    st.session_state.show_all_strikes = o4.toggle("All Strikes", value=st.session_state.show_all_strikes)
    st.markdown("</div>", unsafe_allow_html=True)

    exp_timestamps, cdf, pdf = fetch_real_option_chain_for_date(sym, None, spot=spot)

    render_12m_cycle_block_above_options(
        symbol=sym,
        m_data=m_data,
        cdf=cdf,
        pdf=pdf,
        spot_price=spot,
        prev_spot=prev_spot,
    )

    st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
    custom_matrix_html, custom_h = build_custom_option_matrix_html(sym, spot)
    st.components.v1.html(custom_matrix_html, height=custom_h, scrolling=False)
    st.markdown("</div>", unsafe_allow_html=True)

    if exp_timestamps:
        max_exp_show = min(len(exp_timestamps), 10)
        exp_labels = []
        for idx_e in range(max_exp_show):
            ts_v = exp_timestamps[idx_e]
            d_str = datetime.fromtimestamp(ts_v).strftime("%Y-%m-%d")
            d_obj = datetime.fromtimestamp(ts_v).date()
            rem_d = max(0, (d_obj - datetime.today().date()).days)
            exp_labels.append(f"#{idx_e+1} {d_str} ({rem_d}d)")

        sel_exp_idx = st.selectbox(
            "选择到期日查看深度期权链明细 (10个到期日可选)",
            options=list(range(max_exp_show)),
            format_func=lambda i: exp_labels[i],
            key="oi_exp_selector_" + sym,
        )
        chosen_ts = exp_timestamps[sel_exp_idx]
        _, cdf, pdf = fetch_real_option_chain_for_date(sym, chosen_ts, spot=spot)

    if _is_valid_chain_pair(cdf, pdf):
        c_oi_total = safe_col_sum(cdf, "openInterest")
        p_oi_total = safe_col_sum(pdf, "openInterest")
        pcr = round(p_oi_total / c_oi_total, 2) if c_oi_total > 0 else 1.0

        c_df_clean = cdf.copy()
        p_df_clean = pdf.copy()
        c_df_clean["strike"] = pd.to_numeric(c_df_clean["strike"], errors="coerce")
        p_df_clean["strike"] = pd.to_numeric(p_df_clean["strike"], errors="coerce")
        c_df_clean["openInterest"] = pd.to_numeric(c_df_clean.get("openInterest", 0), errors="coerce").fillna(0)
        p_df_clean["openInterest"] = pd.to_numeric(p_df_clean.get("openInterest", 0), errors="coerce").fillna(0)

        c_max_row = c_df_clean.loc[c_df_clean["openInterest"].idxmax()]
        p_max_row = p_df_clean.loc[p_df_clean["openInterest"].idxmax()]
        call_wall = float(c_max_row["strike"])
        call_wall_oi = int(c_max_row["openInterest"])
        put_wall = float(p_max_row["strike"])
        put_wall_oi = int(p_max_row["openInterest"])
        max_pain = round((call_wall + put_wall) / 2, 2)
        gex_val = round(((call_wall - spot) * c_oi_total - (spot - put_wall) * p_oi_total) / 1e6, 2)

        st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.markdown(
            f"<div class='metric-box'><div class='metric-label'>Call Wall</div>"
            f"<div class='metric-val' style='color:#4ade80;'>${call_wall:.1f}</div>"
            f"<div style='font-size:15px; color:#86efac; margin-top:2px;'>OI: {call_wall_oi:,} 张</div></div>",
            unsafe_allow_html=True,
        )
        m2.markdown(
            f"<div class='metric-box'><div class='metric-label'>Put Wall</div>"
            f"<div class='metric-val' style='color:#f87171;'>${put_wall:.1f}</div>"
            f"<div style='font-size:15px; color:#fca5a5; margin-top:2px;'>OI: {put_wall_oi:,} 张</div></div>",
            unsafe_allow_html=True,
        )
        m3.markdown(f"<div class='metric-box'><div class='metric-label'>Max Pain</div><div class='metric-val' style='color:#facc15;'>${max_pain:.2f}</div></div>", unsafe_allow_html=True)
        m4.markdown(f"<div class='metric-box'><div class='metric-label'>Put/Call Ratio</div><div class='metric-val'>{pcr:.2f}</div></div>", unsafe_allow_html=True)
        m5.markdown(f"<div class='metric-box'><div class='metric-label'>Total OI</div><div class='metric-val'>{(c_oi_total + p_oi_total):,}</div></div>", unsafe_allow_html=True)
        m6.markdown(f"<div class='metric-box'><div class='metric-label'>Net GEX Est.</div><div class='metric-val' style='color:#60a5fa;'>{gex_val:+.2f}M</div></div>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

        c_grp = c_df_clean.groupby("strike", as_index=False)["openInterest"].sum()
        p_grp = p_df_clean.groupby("strike", as_index=False)["openInterest"].sum()
        merged = pd.merge(c_grp, p_grp, on="strike", how="outer", suffixes=("_call", "_put")).fillna(0).sort_values("strike")
        if not st.session_state.show_all_strikes:
            merged = merged[(merged["strike"] >= spot * 0.70) & (merged["strike"] <= spot * 1.30)]

        st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
        st.markdown("<div class='card-header'>CALL VS PUT OPEN INTEREST BY STRIKE</div>", unsafe_allow_html=True)
        fig_oi = go.Figure()
        fig_oi.add_trace(go.Bar(x=merged["strike"], y=merged["openInterest_call"], name="Call OI", marker_color="#22c55e"))
        fig_oi.add_trace(go.Bar(x=merged["strike"], y=merged["openInterest_put"], name="Put OI", marker_color="#ef4444"))
        if st.session_state.show_walls:
            fig_oi.add_vline(x=call_wall, line_color="#4ade80", line_dash="dash", annotation_text="Call Wall $" + str(round(call_wall, 1)), annotation_font=dict(size=14, color="#4ade80"))
            fig_oi.add_vline(x=put_wall, line_color="#f87171", line_dash="dash", annotation_text="Put Wall $" + str(round(put_wall, 1)), annotation_font=dict(size=14, color="#f87171"))
        fig_oi.add_vline(x=spot, line_color="#facc15", line_width=2.2, annotation_text="Spot $" + str(round(spot, 2)), annotation_font=dict(size=14, color="#facc15"))
        fig_oi.update_layout(
            template="plotly_dark",
            paper_bgcolor="#040d21",
            plot_bgcolor="#040d21",
            font=dict(color="#fff", size=14),
            barmode="group",
            height=450,
            margin=dict(l=12, r=12, t=25, b=35),
            xaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=14)),
            yaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=14)),
            legend=dict(font=dict(size=14)),
        )
        st.plotly_chart(fig_oi, use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown("<div class='module-container' style='padding:8px 4px; margin-bottom:6px;'>", unsafe_allow_html=True)
        st.markdown("<div class='card-header'>STRIKE DETAIL TABLE</div>", unsafe_allow_html=True)
        tbl_rows = []
        for _, r in merged.iterrows():
            k = float(r["strike"])
            coi = int(r["openInterest_call"])
            poi = int(r["openInterest_put"])
            tot = coi + poi
            diff_pct = round(((k - spot) / spot) * 100, 1) if spot else 0.0
            sig = "Call Wall" if k == call_wall else ("Put Wall" if k == put_wall else ("Near Spot" if abs(diff_pct) <= 1.5 else "Neutral"))
            tbl_rows.append({"STRIKE": f"${k:.2f}", "VS SPOT": f"{diff_pct:+.1f}%", "CALL OI": f"{coi:,}", "PUT OI": f"{poi:,}", "TOTAL OI": f"{tot:,}", "SIGNAL": sig})
        st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, height=340, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.warning("暂未获取到 " + sym + " 实时期权链数据，上方双历法推演与多空墙矩阵仍可正常查看。")


if st.session_state.page == "Market Watch":
    render_native_market_watch()
elif st.session_state.page == "Stock Analysis":
    render_native_stock_analysis()
else:
    render_native_options_intelligence()
