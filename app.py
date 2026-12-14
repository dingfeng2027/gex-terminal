import datetime as dt_mod
from datetime import datetime, timedelta
import json
import os
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

import matplotlib
matplotlib.use("Agg")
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


# ==================== 全局配置与常量 ====================

REFRESH_INTERVAL_SEC = 660
CACHE_TTL_PRICE_SEC = 660
CACHE_TTL_CHAIN_SEC = 900
CACHE_TTL_CAL_SEC = 1800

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
    "red": {"key": "red", "label": "回撤抽底", "span_bg": "#fee2e2", "span_alpha": "0.52"},
    "yellow": {"key": "yellow", "label": "波动调仓", "span_bg": "#fef9c3", "span_alpha": "0.55"},
    "green": {"key": "green", "label": "稳步上行", "span_bg": "#dcfce7", "span_alpha": "0.52"},
}

DEFAULT_MONTH_REGIME_MAP: dict[int, str] = {
    1: "red", 2: "yellow", 3: "red", 4: "yellow", 5: "yellow", 6: "yellow",
    7: "yellow", 8: "green", 9: "red", 10: "yellow", 11: "green", 12: "red",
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
        out.columns = [str(col[0]) if isinstance(col, tuple) and len(col) > 0 else str(col) for col in out.columns]
    else:
        out.columns = [str(col) for col in out.columns]
    return out.loc[:, ~pd.Index(out.columns).duplicated(keep="first")].copy()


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
    _save_json_file(_TICKERS_CACHE_FILE, {"tickers": cleaned or list(DEFAULT_TICKERS)})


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


def init_session_state():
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
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(b_str.strip(), fmt), "精准出生日"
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
        disk_c = _load_json_file(_BDAY_CACHE_FILE)
        if sym in disk_c and isinstance(disk_c[sym], dict) and disk_c[sym].get("date"):
            b_d = str(disk_c[sym]["date"])
            b_s = str(disk_c[sym].get("source", "本地缓存"))
            st.session_state["stock_birthdays"][sym] = b_d
            st.session_state["stock_birthday_sources"][sym] = b_s
            return b_d, b_s

    b_d, b_s = PRESET_STOCK_BIRTHDAYS.get(sym, ("2000-01-01", "默认基准日"))
    st.session_state["stock_birthdays"][sym] = b_d
    st.session_state["stock_birthday_sources"][sym] = b_s
    disk_c = _load_json_file(_BDAY_CACHE_FILE)
    disk_c[sym] = {"date": b_d, "source": b_s}
    _save_json_file(_BDAY_CACHE_FILE, disk_c)
    return b_d, b_s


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


# ==================== 双源行情读取 ====================

def _fetch_nasdaq_quote_raw(symbol: str) -> dict[str, Any] | None:
    sym = str(symbol or "").upper().strip()
    if not sym or "." in sym or "-" in sym:
        return None
    asset_cls = "etf" if sym in {"SPY", "QQQ", "IWM", "DIA", "TLT"} else "stocks"
    url = f"https://api.nasdaq.com/api/quote/{quote(sym)}/info?assetclass={asset_cls}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json, text/plain, */*",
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
        mcap_v = _parse_float_clean((ks.get("marketCap") or {}).get("value"))
        return {
            "name": str(data.get("companyName") or sym),
            "price": round(float(last_sale), 2),
            "prev": round(float(prev_px), 2),
            "pe": round(pe_v, 1) if pe_v is not None and pe_v > 0 else None,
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
    if avg_loss == 0.0:
        return 50.0 if avg_gain == 0.0 else 100.0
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
    fb.setdefault("rev_growth", 14.0)
    fb.setdefault("earn_growth", 16.0)
    fb.setdefault("roe", 18.0)
    fb.setdefault("fcf_margin", 15.0)
    fb.setdefault("target_px", round(float(fb["price"]) * 1.12, 2))
    fb.setdefault("vol_ratio", 1.05)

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
                    price = nasdaq_q["price"] if nasdaq_q is not None else round(float(closes.iloc[-1]), 2)
                    prev = nasdaq_q["prev"] if nasdaq_q is not None else round(float(closes.iloc[-2]), 2)
                    log_rets = np.log(closes / closes.shift(1)).dropna().tail(252)
                    ann_vol = float(log_rets.std(ddof=1) * np.sqrt(252)) if len(log_rets) >= 20 else float(fb.get("annual_vol", 0.35))
                    if not np.isfinite(ann_vol) or ann_vol <= 0:
                        ann_vol = float(fb.get("annual_vol", 0.35))
                    vol_ratio = round(float(vols.iloc[-1]) / float(vols.tail(20).mean()), 2) if (len(vols) >= 20 and float(vols.tail(20).mean()) > 0) else 1.0
                    info_dict = tkr.info or {} if hasattr(tkr, "info") else {}
                    pe_val = (nasdaq_q or {}).get("pe") or _parse_float_clean(info_dict.get("trailingPE") or info_dict.get("forwardPE"))
                    return {
                        "name": str((nasdaq_q or {}).get("name") or info_dict.get("shortName") or fb["name"]),
                        "price": price,
                        "prev": prev,
                        "ma20": round(float(closes.tail(20).mean()), 2),
                        "ma50": round(float(closes.tail(50).mean()), 2),
                        "ma200": round(float(closes.tail(200).mean()), 2),
                        "pe": round(float(pe_val), 1) if pe_val is not None else fb.get("pe"),
                        "high52": round(float(closes.tail(252).max()), 2),
                        "low52": round(float(closes.tail(252).min()), 2),
                        "rsi": _calc_rsi_wilder(closes, 14),
                        "mcap": _format_mcap((nasdaq_q or {}).get("mcap_raw") or info_dict.get("marketCap"), fb.get("mcap", "—")),
                        "annual_vol": round(ann_vol, 4),
                        "vol_ratio": vol_ratio,
                        "rev_growth": fb["rev_growth"],
                        "earn_growth": fb["earn_growth"],
                        "roe": fb["roe"],
                        "fcf_margin": fb["fcf_margin"],
                        "target_px": round(price * 1.12, 2),
                        "src": f"{price_src_label}+YF",
                    }
        except Exception:
            pass

    if nasdaq_q is not None:
        out_nq = dict(fb)
        out_nq.update({"price": nasdaq_q["price"], "prev": nasdaq_q["prev"], "name": nasdaq_q["name"], "src": "NQ"})
        return out_nq
    return fb


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_history_ohlc_df(symbol: str, period: str, spot_fallback: float, refresh_nonce: int = 0) -> pd.DataFrame:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    now_dt = datetime.today()
    yf_period_map = {
        "1日": ("5d", "15m"), "1星期": ("10d", "30m"), "1个月": ("1mo", "1d"),
        "3个月": ("3mo", "1d"), "6个月": ("6mo", "1d"), "1年": ("1y", "1d"), "全部": ("5y", "1wk"),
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
                for col_m, mult in (("High", 1.01), ("Low", 0.99)):
                    if col_m not in sub.columns:
                        sub[col_m] = sub["Close"] * mult
                if "Volume" not in sub.columns:
                    sub["Volume"] = 1_000_000.0
                idx_dt = pd.to_datetime(sub.index, errors="coerce")
                if getattr(idx_dt, "tz", None) is not None:
                    idx_dt = idx_dt.tz_convert("UTC").tz_localize(None)
                sub.index = idx_dt
                sub = sub.reset_index()
                if sub.columns[0] != "Date":
                    sub = sub.rename(columns={sub.columns[0]: "Date"})
                sub = _dedupe_columns_safe(sub)
                sub["Date"] = pd.to_datetime(sub["Date"], errors="coerce")
                sub = sub.dropna(subset=["Date", "Close"]).sort_values("Date").reset_index(drop=True)
                if not sub.empty:
                    return sub
        except Exception:
            pass

    n_pts = 35
    days_span = {"1日": 1, "1星期": 7, "1个月": 30, "3个月": 90, "6个月": 180, "1年": 365, "全部": 1095}.get(period, 90)
    dates = [now_dt - timedelta(days=int(days_span * (1 - i / max(1, n_pts - 1)))) for i in range(n_pts)]
    closes = [round(float(spot_fallback + np.sin(np.linspace(0, 3.14, n_pts))[i] * spot_fallback * 0.025), 2) for i in range(n_pts)]
    closes[-1] = round(float(spot_fallback), 2)
    return pd.DataFrame({
        "Date": dates,
        "High": [round(c * 1.01, 2) for c in closes],
        "Low": [round(c * 0.99, 2) for c in closes],
        "Close": closes,
        "Volume": [1_200_000 for _ in range(n_pts)],
    })


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_earnings_dates_info(symbol: str, refresh_nonce: int = 0) -> dict[str, Any]:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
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


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_news_items(symbol: str, refresh_nonce: int = 0) -> list[dict[str, Any]]:
    _ = refresh_nonce
    sym = str(symbol or "NVDA").upper().strip()
    pos_kw = ("beat", "surge", "rally", "upgrade", "record", "growth", "strong", "buy", "deal", "partner")
    neg_kw = ("miss", "drop", "fall", "cut", "downgrade", "probe", "lawsuit", "risk", "delay", "tariff", "warning", "crash")
    items: list[dict[str, Any]] = []
    if HAS_YF and st.session_state.get("use_live_api", True):
        try:
            for idx_n, n_item in enumerate((yf.Ticker(sym).news or [])[:6]):
                content = n_item.get("content") if isinstance(n_item, dict) and isinstance(n_item.get("content"), dict) else n_item
                title = str((content or {}).get("title") or "").strip()
                if not title:
                    continue
                low_t = title.lower()
                score = (1.0 if any(k in low_t for k in pos_kw) else 0.0) - (1.0 if any(k in low_t for k in neg_kw) else 0.0)
                items.append({"label": f"新闻#{idx_n + 1}", "title": title, "score": score})
        except Exception:
            pass
    if not items:
        items = [{"label": "快讯", "title": f"{sym} 产业链与期权仓位保持关注", "score": 0.2}]
    return items


# ==================== 节气干支与五行推演 ====================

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
        if GENERATES.get(m_el) == BR_EL[nb]:
            score += 0.07 * w
        elif OVERCOMES.get(m_el) == BR_EL[nb]:
            score -= 0.08 * w
    return float(np.clip(score, -0.22, 0.22)) * float(vol)


def _effective_ganzhi_year(dt_obj: datetime) -> int:
    dt_cur = datetime(dt_obj.year, dt_obj.month, dt_obj.day, 12, 0, 0)
    lichun = datetime(dt_obj.year, 2, 4, 4, 0, 0)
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
    m_zhi_el = BR_EL[br]
    rel_tag, is_warn, month_edge = _element_relation_cn(m_zhi_el, sel)
    return {
        "gz": gz,
        "branch": br,
        "month_edge": month_edge,
        "r3": f"{gz}[{tm:02d}/{td:02d}{tn}~{edt.month:02d}/{edt.day:02d}]",
        "al": is_warn,
        "rel_tag": rel_tag,
    }


def step1_resolve_individual_stock_fundamentals(
    symbol: str,
    custom_date: str = "",
    ref_dt: datetime | None = None,
) -> dict[str, Any]:
    clean_sym = str(symbol or "NVDA").upper().strip()
    now_dt = ref_dt or datetime.today()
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
    custom_map = st.session_state.setdefault("stock_custom_elements", {})
    if custom_map.get(clean_sym) in ("木", "火", "土", "金", "水"):
        stock_el, el_src = custom_map[clean_sym], "手动指定五行"
    elif clean_sym in STOCK_ELEMENT_DB:
        stock_el, el_src = STOCK_ELEMENT_DB[clean_sym], "内置五行库"
    else:
        stock_el, el_src = day_gan_el, f"出生日干五行({day_gan_el})"

    return {
        "symbol": clean_sym,
        "birthday": b_dt.strftime("%Y-%m-%d"),
        "birthday_mode": f"{b_label}（{b_src}）",
        "birth_year_ganzhi": f"{b_y_gan}{b_y_zhi}",
        "birth_month_ganzhi": f"{b_m_gan}{b_m_zhi}",
        "natal_branches": (b_y_zhi, b_m_zhi, d_zhi),
        "ganzhi": f"{d_gan}{d_zhi}",
        "element": stock_el,
        "element_source": el_src,
        "resolved_at": now_dt.strftime("%H:%M:%S"),
    }


@st.cache_data(ttl=CACHE_TTL_CAL_SEC, show_spinner=False)
def fetch_option_chain_targets(tk: str, cp: float, refresh_nonce: int = 0) -> list[dict[str, Any]]:
    _ = refresh_nonce
    if not HAS_YF or not st.session_state.get("use_live_api", True) or cp <= 0:
        return []
    opt_points: list[dict[str, Any]] = []
    try:
        t = yf.Ticker(tk)
        for exp_str in list(t.options or [])[:10]:
            try:
                chain = t.option_chain(exp_str)
                calls = _dedupe_columns_safe(chain.calls)
                puts = _dedupe_columns_safe(chain.puts)
                if calls.empty or puts.empty or "strike" not in calls or "openInterest" not in calls or "strike" not in puts or "openInterest" not in puts:
                    continue
                c_act = calls[(calls["strike"] >= cp * 0.70) & (calls["strike"] <= cp * 1.35)]
                p_act = puts[(puts["strike"] >= cp * 0.70) & (puts["strike"] <= cp * 1.35)]
                if c_act.empty or p_act.empty:
                    continue
                cw = float(c_act.loc[c_act["openInterest"].idxmax(), "strike"])
                pw = float(p_act.loc[p_act["openInterest"].idxmax(), "strike"])
                opt_points.append({
                    "date": datetime.strptime(exp_str, "%Y-%m-%d").date(),
                    "cw": cw, "pw": pw, "mid": round((cw + pw) / 2.0, 2),
                })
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
                weekly_delta = (wr * 0.85 + win_edge + month_el_edge + month_shift_impulse + q1_boost + natal_edge + rsi_bias) + reversion_pull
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
    rev_g = float(m_data.get("rev_growth", 14.0) or 14.0)
    earn_g = float(m_data.get("earn_growth", 16.0) or 16.0)
    roe_v = float(m_data.get("roe", 18.0) or 18.0)
    fcf_m = float(m_data.get("fcf_margin", 15.0) or 15.0)
    vol_ratio = float(m_data.get("vol_ratio", 1.05) or 1.05)

    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    news_items = fetch_news_items(sym, refresh_nonce=nonce)
    today_d = datetime.today().date()
    cur_li = get_solar_term_ganzhi(today_d, natal.get("element", "火"))

    fund_score = float(np.clip(50.0 + rev_g * 0.5 + earn_g * 0.4 + (roe_v - 15.0) * 0.6 + (fcf_m - 12.0) * 0.4, 15.0, 95.0))
    macro_base = float(MONTH_CFG.get(today_d.month, ("", "", 60.0, 60.0))[2])
    macro_score = float(np.clip(macro_base + (-8.0 if cur_li.get("al") else 6.0), 20.0, 92.0))
    chip_score = float(np.clip(52.0 + (vol_ratio - 1.0) * 18.0 + (6.0 if spot >= ma20 else -6.0), 20.0, 92.0))
    ma_align = (1.0 if spot >= ma20 else -1.0) + (1.0 if ma20 >= ma50 else -1.0) + (1.0 if ma50 >= ma200 else -1.0)
    tech_score = float(np.clip(55.0 + ma_align * 8.0 + (55.0 - rsi) * 0.35, 18.0, 92.0))
    wuxing_score = float(np.clip(60.0 + float(cur_li.get("month_edge", 0.0)) * 24.0 + _branch_interaction_edge(natal.get("natal_branches", ()), cur_li.get("branch", ""), 80.0), 15.0, 95.0))
    avg_news_s = float(np.mean([float(it.get("score", 0.0)) for it in news_items])) if news_items else 0.0
    news_score = float(np.clip(60.0 + avg_news_s * 22.0, 20.0, 90.0))
    er_days = er_info.get("days_until")
    er_score = 42.0 if (er_days is not None and 0 <= er_days <= 5) else 72.0

    if ann_vol < 0.25:
        vol_tier, b1_pct, b2_pct, b3_pct, trail_suggest = "低波稳健", -2.5, -4.5, -6.5, 5.5
    elif ann_vol < 0.38:
        vol_tier, b1_pct, b2_pct, b3_pct, trail_suggest = "中波平衡", -3.5, -6.0, -8.5, 7.5
    else:
        vol_tier, b1_pct, b2_pct, b3_pct, trail_suggest = "高波弹性", -4.5, -8.0, -11.5, 9.5

    composite_score = round(float(np.mean([fund_score, macro_score, chip_score, tech_score, wuxing_score, news_score, er_score])), 1)
    if composite_score >= 64 and (er_days is None or er_days > 3) and news_score >= 42:
        window_status = "🟢 最佳进场窗口（多因子共振偏多）"
    elif composite_score < 45 or news_score < 38 or (er_days is not None and 0 <= er_days <= 2):
        window_status = "🔴 防御/观察窗口（下移挂单·谨慎接深水）"
    else:
        window_status = "🟡 分批挂单窗口（按3档阶梯接回撤）"

    bundle = {
        "symbol": sym, "spot": spot, "prev": prev,
        "composite_score": composite_score, "window_status": window_status,
        "vol_tier": vol_tier, "b1_pct": b1_pct, "b2_pct": b2_pct, "b3_pct": b3_pct,
        "trail_pct": round(trail_suggest, 1), "d2_cw": None, "d2_pw": None, "d2_src": "波动与均线锚定",
    }
    st.session_state["factor_linkage_store"][sym] = bundle
    return bundle


# ==================== 图表组件 ====================

_REGIME_STYLE_18W: dict[str, dict[str, str]] = {
    "red": {"name": "红·回撤抽底", "vrect_fill": "rgba(239, 68, 68, 0.11)", "vrect_line": "rgba(220, 38, 38, 0.45)", "chip_bg": "#fee2e2", "chip_fg": "#991b1b", "chip_border": "#ef4444"},
    "yellow": {"name": "黄·波动调仓", "vrect_fill": "rgba(234, 179, 8, 0.11)", "vrect_line": "rgba(202, 138, 4, 0.45)", "chip_bg": "#fef9c3", "chip_fg": "#854d0e", "chip_border": "#eab308"},
    "green": {"name": "绿·稳步上行", "vrect_fill": "rgba(34, 197, 94, 0.11)", "vrect_line": "rgba(22, 163, 74, 0.45)", "chip_bg": "#dcfce7", "chip_fg": "#166534", "chip_border": "#22c55e"},
}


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
    natal = step1_resolve_individual_stock_fundamentals(symbol, ref_dt=now_dt)
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)

    linked = st.session_state.get("factor_linkage_store", {}).get(symbol)
    if not linked:
        linked = compute_14_factors_bundle(symbol, m_safe, cols_data or [], natal, er_info)

    b1_pct = float(linked.get("b1_pct", -3.5))
    b2_pct = float(linked.get("b2_pct", -6.5))
    b3_pct = float(linked.get("b3_pct", -9.5))
    default_trail = float(linked.get("trail_pct", 7.5))
    vol_tier = str(linked.get("vol_tier", "中波平衡"))
    window_status = str(linked.get("window_status", "🟡 分批挂单窗口"))
    comp_score = float(linked.get("composite_score", 60.0))

    buy1_default = round(spot_price * (1.0 + b1_pct / 100.0), 2)
    tp1_default = round(buy1_default * (1.0 + float(np.clip(0.075 + ann_vol * 0.12, 0.080, 0.135))), 2)
    tp2_default = round(tp1_default * 1.06, 2)

    st.markdown("<div class='module-container' style='border:1.5px solid #38bdf8;'>", unsafe_allow_html=True)
    hdr_col1, hdr_col2, hdr_col3 = st.columns([3.0, 1.5, 1.5])
    hdr_col1.markdown(
        f"<div class='card-header' style='color:#38bdf8;'>🎯 {symbol} 18周进出场时间窗</div>"
        f"<div style='font-size:16px; color:#cbd5e1;'>"
        f"昨收 <b>${prev_close:.2f}</b> · {window_status}（均分 <b>{comp_score:.1f}</b> · <b>{vol_tier}</b>）"
        f"</div>",
        unsafe_allow_html=True,
    )
    with hdr_col2:
        fill_anchor = st.number_input(
            f"{symbol} 买1档基准价 ($)", min_value=0.10, max_value=50000.0,
            value=float(buy1_default), step=0.50, format="%.2f",
            key=f"exec_fill_anchor_{symbol}_{round(spot_price, 2)}",
        )
    with hdr_col3:
        trail_pct = st.number_input(
            "剩余40% Trailing Stop (%)", min_value=1.0, max_value=35.0,
            value=float(default_trail), step=0.5, format="%.1f",
            key=f"exec_trail_pct_{symbol}_{round(default_trail, 1)}",
        )

    buy1_px = round(float(fill_anchor), 2)
    buy2_px = round(spot_price * (1.0 + b2_pct / 100.0), 2)
    buy3_px = round(spot_price * (1.0 + b3_pct / 100.0), 2)
    scale_ratio = (buy1_px / buy1_default) if buy1_default > 0 else 1.0
    tp1_px = round(tp1_default * scale_ratio, 2)
    tp2_px = round(tp2_default * scale_ratio, 2)

    start_sun = today_d - timedelta(days=(today_d.weekday() + 1) % 7)
    suns_18w = tuple(start_sun + timedelta(days=7 * i) for i in range(-1, 19))
    prices_18w, _, _, _ = get_series(
        symbol, natal["element"], suns_18w, today_d,
        refresh_nonce=nonce, natal_branches=natal.get("natal_branches", ()), rsi_val=rsi_val,
    )

    fig_exec = go.Figure()
    x_dates = [datetime.combine(d, datetime.min.time()) for d in suns_18w]
    fig_exec.add_trace(go.Scatter(
        x=x_dates, y=prices_18w, mode="lines+markers",
        name=f"{symbol} 18周五行推演轨迹", line=dict(color="#2563eb", width=2.5),
    ))
    for lvl_val, lvl_col, lvl_dash, lvl_txt in [
        (tp2_px, "#7c3aed", "dash", f"止盈2(30%) ${tp2_px:.2f}"),
        (tp1_px, "#16a34a", "solid", f"止盈1(30%) ${tp1_px:.2f}"),
        (spot_price, "#0f172a", "dot", f"现价 ${spot_price:.2f}"),
        (buy1_px, "#0284c7", "solid", f"买1 ${buy1_px:.2f}"),
        (buy2_px, "#ea580c", "dash", f"买2 ${buy2_px:.2f}"),
        (buy3_px, "#be123c", "dot", f"买3 ${buy3_px:.2f}"),
    ]:
        fig_exec.add_hline(
            y=lvl_val, line=dict(color=lvl_col, width=1.6, dash=lvl_dash),
            annotation_text=lvl_txt, annotation_position="top right",
            annotation_font=dict(size=13, color=lvl_col),
        )
    fig_exec.update_layout(
        template="plotly_white", paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        height=460, margin=dict(l=18, r=18, t=24, b=36), showlegend=False,
        xaxis=dict(tickformat="%m/%d", gridcolor="#e2e8f0"),
        yaxis=dict(title=f"{symbol} ($)", gridcolor="#e2e8f0"),
    )
    st.plotly_chart(fig_exec, use_container_width=True)

    c_card1, c_card2, c_card3, c_card4, c_card5 = st.columns(5)
    c_card1.markdown(f"<div class='metric-box'><div class='metric-label'>买单 1 档</div><div class='metric-val'>${buy1_px:.2f}</div></div>", unsafe_allow_html=True)
    c_card2.markdown(f"<div class='metric-box'><div class='metric-label'>买单 2 档</div><div class='metric-val'>${buy2_px:.2f}</div></div>", unsafe_allow_html=True)
    c_card3.markdown(f"<div class='metric-box'><div class='metric-label'>买单 3 档</div><div class='metric-val'>${buy3_px:.2f}</div></div>", unsafe_allow_html=True)
    c_card4.markdown(f"<div class='metric-box'><div class='metric-label'>止盈 1 (30%)</div><div class='metric-val'>${tp1_px:.2f}</div></div>", unsafe_allow_html=True)
    c_card5.markdown(f"<div class='metric-box'><div class='metric-label'>止盈 2 (剩40%挂 {trail_pct:.1f}%)</div><div class='metric-val'>${tp2_px:.2f}</div></div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


# ==================== Market Watch 面板（单一干净定义） ====================

def _element_tag_cn(sym: str) -> str:
    el = STOCK_ELEMENT_DB.get(str(sym or "").upper().strip(), "火")
    is_low = str(sym or "").upper().strip() in {"VUAG.L", "EQQQ.L", "NG.L", "BRK-B"}
    return f"{el}·{'低' if is_low else '高'}"


def _cycle_status_cn(sym: str, chg_pct: float, rsi_v: float) -> tuple[str, str]:
    el = STOCK_ELEMENT_DB.get(str(sym or "").upper().strip(), "火")
    m_num = datetime.today().month
    gz_y = _effective_ganzhi_year(datetime.today())
    m_gan, m_zhi = _month_ganzhi(gz_y, m_num)
    if rsi_v >= 72:
        return f"{m_gan}{m_zhi}月·防冲高", "#f87171"
    if chg_pct <= -3.5:
        return f"{m_gan}{m_zhi}月·防回撤", "#fb923c"
    if el in ("火", "木") and m_num in (1, 2, 3, 10):
        return f"{m_gan}{m_zhi}月·顺势", "#4ade80"
    return f"{m_gan}{m_zhi}月·顺势", "#38bdf8"


def _render_breaking_news_alert_bar(
    tickers: list[str], drop_thresh: float, rsi_ob_thresh: float, refresh_nonce: int,
) -> None:
    alerts: list[str] = []
    for sym in tickers[:15]:
        m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=refresh_nonce)
        px = float(m.get("price", 0.0) or 0.0)
        prev = float(m.get("prev", px) or px)
        chg = ((px - prev) / prev * 100.0) if prev > 0 else 0.0
        rsi_v = float(m.get("rsi", 50.0) or 50.0)
        if chg <= drop_thresh:
            alerts.append(f"<b>{sym}</b> 跌幅 {chg:+.2f}%（现价 ${px:.2f}）")
        if rsi_v >= rsi_ob_thresh:
            alerts.append(f"<b>{sym}</b> RSI {rsi_v:.1f} 偏高（现价 ${px:.2f}）")

    if alerts:
        st.markdown(
            f"<div class='alert-popup-bar'><div class='alert-popup-title'>🚨 盘面异动 / 风险提示</div>"
            f"<div class='alert-popup-body'>{' ｜ '.join(alerts[:4])}</div></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<div class='alert-calm-bar'>✅ <b>盘面状态平稳</b>：跌幅预警线 {drop_thresh:+.1f}% · RSI 超买线 {rsi_ob_thresh:.0f}。</div>",
            unsafe_allow_html=True,
        )


@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_market_watch():
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    c1, c2, c3, c4 = st.columns([2.4, 1.1, 1.1, 1.4])
    new_sym = c1.text_input(
        "添加监控代码", placeholder="输入代码如 NVDA, SMCI, PLTR...",
        label_visibility="collapsed", key="mw_add_input",
    ).strip().upper()
    if c2.button("＋ 添加标的", key="mw_add_btn", use_container_width=True):
        if new_sym:
            add_persisted_ticker(new_sym)
            select_ticker_with_natal_first(new_sym, target_page="Stock Analysis")
            st.rerun()
    if c3.button("🔄 刷新行情", key="mw_refresh_btn", use_container_width=True):
        st.cache_data.clear()
        bump_calc_nonce()
        st.rerun()
    live_toggle = c4.checkbox(
        "双源实时行情",
        value=bool(st.session_state.get("use_live_api", True)),
        key="mw_live_chk",
    )
    if live_toggle != bool(st.session_state.get("use_live_api", True)):
        st.session_state.use_live_api = live_toggle
        st.rerun()

    drop_thresh = float(st.session_state.get("alert_drop_pct", -3.5))
    rsi_ob_thresh = float(st.session_state.get("alert_rsi_overbought", 70.0))
    _render_breaking_news_alert_bar(st.session_state.tickers, drop_thresh, rsi_ob_thresh, nonce)

    rows_html = ""
    for sym in st.session_state.tickers:
        m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
        px = float(m["price"])
        prev = float(m["prev"])
        chg = ((px - prev) / prev * 100.0) if prev else 0.0
        ma20, ma50, ma200 = float(m["ma20"]), float(m["ma50"]), float(m["ma200"])
        pe_txt = f"{float(m['pe']):.1f}" if _parse_float_clean(m.get("pe")) is not None else "—"
        hi52, lo52 = float(m["high52"]), float(m["low52"])
        rsi_v = float(m["rsi"])
        chg_col = "#4ade80" if chg >= 0 else "#f87171"
        rsi_col = "#f87171" if rsi_v >= 70 else ("#4ade80" if rsi_v <= 30 else "#f8fafc")
        el_tag = _element_tag_cn(sym)
        cyc_txt, cyc_col = _cycle_status_cn(sym, chg, rsi_v)

        rows_html += (
            f"<tr>"
            f"<td style='color:#60a5fa;'>{sym}</td>"
            f"<td>${prev:.2f}</td>"
            f"<td>${px:.2f}</td>"
            f"<td style='color:{chg_col};'>{chg:+.2f}%</td>"
            f"<td>${ma20:.2f}</td>"
            f"<td>${ma50:.2f}</td>"
            f"<td>${ma200:.2f}</td>"
            f"<td>{pe_txt}</td>"
            f"<td>${hi52:.1f}/${lo52:.1f}</td>"
            f"<td style='color:{rsi_col};'>{rsi_v:.1f}</td>"
            f"<td style='color:#cbd5e1;'>{el_tag}</td>"
            f"<td style='color:{cyc_col};'>{cyc_txt}</td>"
            f"</tr>"
        )

    st.markdown(
        f"<div class='mw-table-wrap'><table class='mw-grid'><thead><tr>"
        f"<th style='width:8%;'>代码</th><th style='width:8%;'>昨收</th><th style='width:8%;'>现价</th>"
        f"<th style='width:7%;'>涨跌</th><th style='width:8%;'>MA20</th><th style='width:8%;'>MA50</th>"
        f"<th style='width:8%;'>MA200</th><th style='width:6%;'>PE</th><th style='width:12%;'>52W高/低</th>"
        f"<th style='width:6%;'>RSI</th><th style='width:8%;'>五行/波</th><th style='width:15%;'>节气周期</th>"
        f"</tr></thead><tbody>{rows_html}</tbody></table></div>",
        unsafe_allow_html=True,
    )

    n_per_row = 5
    t_list = st.session_state.tickers
    for r_start in range(0, len(t_list), n_per_row):
        b_cols = st.columns(n_per_row)
        for idx_c, sym in enumerate(t_list[r_start:r_start + n_per_row]):
            if b_cols[idx_c].button(f"📊 {sym}", key=f"mw_open_{sym}", use_container_width=True):
                select_ticker_with_natal_first(sym, target_page="Stock Analysis")
                st.rerun()


def main():
    st.set_page_config(page_title="Market Watch & 周期推演", layout="wide")
    init_session_state()
    _ensure_matplotlib_cjk_font()

    st.markdown(
        """
        <style>
        .module-container { background:#0f172a; border-radius:10px; padding:14px; margin-bottom:14px; color:#f8fafc; }
        .card-header { font-size:20px; font-weight:800; margin-bottom:6px; }
        .metric-box { background:#1e293b; border:1px solid #334155; border-radius:8px; padding:10px; margin-bottom:8px; }
        .metric-label { font-size:13px; color:#94a3b8; }
        .metric-val { font-size:20px; font-weight:800; color:#f8fafc; }
        .mw-table-wrap { overflow-x:auto; margin:10px 0; }
        .mw-grid { width:100%; border-collapse:collapse; background:#0f172a; color:#f8fafc; font-size:14px; }
        .mw-grid th, .mw-grid td { border:1px solid #1e293b; padding:7px 8px; text-align:left; }
        .mw-grid th { background:#1e293b; color:#cbd5e1; }
        .alert-popup-bar { background:#450a0a; border:1px solid #ef4444; color:#fecaca; padding:10px 14px; border-radius:8px; margin-bottom:10px; }
        .alert-calm-bar { background:#052e16; border:1px solid #22c55e; color:#bbf7d0; padding:8px 12px; border-radius:8px; margin-bottom:10px; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    page = st.sidebar.radio("导航", ["Market Watch", "18周进出场窗"], index=0 if st.session_state.page == "Market Watch" else 1)
    st.session_state.page = page

    if page == "Market Watch":
        render_market_watch()
    else:
        sym = str(st.session_state.get("selected_ticker") or "NVDA").upper().strip()
        m_data = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=st.session_state.calc_refresh_nonce)
        render_entry_exit_execution_chart(sym, float(m_data.get("price", 150.0)), m_data=m_data)


def _ensure_matplotlib_cjk_font():
    candidates = ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            break
    plt.rcParams["axes.unicode_minus"] = False


if __name__ == "__main__":
    main()
