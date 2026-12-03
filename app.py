import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

try:
    import yfinance as yf
    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False

st.set_page_config(page_title="CAPITAL QUANT v2", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
    .block-container { padding: 0.25rem 0.25rem 0.6rem 0.25rem !important; max-width: 100% !important; width: 100% !important; }
    html, body, [class*="css"] { font-size: 23px !important; }
    .stApp { background: radial-gradient(circle at top center, #0a2558 0%, #040d21 65%, #020712 100%) !important; color: #fff !important; }
    header, footer, #MainMenu {visibility: hidden;}
    div[data-testid="stVerticalBlock"] > div { gap: 0.35rem !important; }
    div[data-testid="stIFrame"], iframe { width: 100% !important; max-width: 100% !important; }
    .top-bar { background: linear-gradient(90deg, #061533, #0c275e, #061533); border: 1px solid #2563eb; border-radius: 8px; padding: 9px 14px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }
    .brand-title { font-size: 32px !important; font-weight: 800; color: #fff; }
    .live-badge { color: #4ade80; font-weight: 700; font-size: 21px !important; }
    .card-header { font-size: 23px !important; font-weight: 800; color: #93c5fd; border-bottom: 1px solid #1e3a8a; padding-bottom: 4px; margin-bottom: 6px; text-transform: uppercase; }
    .module-container { background: rgba(6, 20, 48, 0.85); border: 1px solid #2563eb; border-radius: 10px; padding: 8px 4px; margin-bottom: 8px; width: 100% !important; box-shadow: 0 3px 10px rgba(0,0,0,0.25); }
    div.stButton > button { background: linear-gradient(180deg, #2563eb, #1d4ed8) !important; color: #fff !important; border: 1px solid #60a5fa !important; border-radius: 6px !important; font-size: 23px !important; font-weight: 700 !important; padding: 7px 12px !important; }
    .stTextInput input, div[data-baseweb="select"] > div { background-color: #07193d !important; color: #fff !important; border: 1px solid #3b82f6 !important; font-size: 23px !important; }
    div[data-testid="stDataFrame"] { border: 1px solid #2563eb !important; border-radius: 8px !important; background-color: #061430 !important; width: 100% !important; }
    div[data-testid="stDataFrame"] th,
    div[data-testid="stDataFrame"] [role="columnheader"],
    div[data-testid="stDataFrame"] [role="gridcell"] {
        padding-left: 5px !important;
        padding-right: 5px !important;
    }
    .metric-box { background: #061430; border: 1px solid #2563eb; border-radius: 8px; padding: 11px 12px; text-align: center; }
    .metric-label { font-size: 19px !important; color: #93c5fd; margin-bottom: 3px; font-weight: 700; }
    .metric-val { font-size: 32px !important; font-weight: 900; color: #fff; }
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
    "GOOGL": {"name": "Alphabet", "price": 265.29, "prev": 284.78, "pe": 15.1, "mcap": "3.54T"},
    "TSM": {"name": "TSMC", "price": 318.71, "prev": 352.09, "pe": 25.4, "mcap": "2.02T"},
    "AMD": {"name": "AMD", "price": 509.52, "prev": 499.04, "pe": 108.8, "mcap": "825B"},
    "MSFT": {"name": "Microsoft", "price": 484.52, "prev": 501.61, "pe": 28.5, "mcap": "4.06T"},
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

PRESET_STOCK_BIRTHDAYS = {
    "NVDA": "1993-04-05",
    "AMD": "1969-05-01",
    "TSM": "1987-02-21",
    "ASML": "1984-03-23",
    "MSFT": "1975-04-04",
    "GOOGL": "1998-09-04",
    "META": "2004-02-04",
    "AMZN": "1994-07-05",
    "AAPL": "1976-04-01",
    "TSLA": "2003-07-01",
    "NFLX": "1997-08-29",
    "MRVL": "1995-05-14",
    "MPWR": "1997-08-22",
    "SMCI": "1993-09-16",
    "CEG": "1999-04-30",
    "CBRS": "2016-05-01",
    "SPCX": "2002-03-14",
    "NG.L": "1990-03-26",
    "QQQ": "1999-03-10",
    "VUAG.L": "2019-05-21",
    "EQQQ.L": "2002-12-03",
}

PRESET_STOCK_ELEMENTS = {
    "NVDA": "火",
    "AMD": "火",
    "TSLA": "火",
    "CEG": "火",
    "SMCI": "火",
    "MPWR": "火",
    "MRVL": "火",
    "CBRS": "火",
    "AAPL": "金",
    "ASML": "金",
    "TSM": "金",
    "MSFT": "水",
    "META": "水",
    "NFLX": "水",
    "GOOGL": "木",
    "AMZN": "土",
    "SPCX": "火",
    "NG.L": "土",
    "QQQ": "金",
    "VUAG.L": "土",
    "EQQQ.L": "金",
}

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

if "macro_weight" not in st.session_state:
    st.session_state["macro_weight"] = 0.6

if "flow_manual_overrides" not in st.session_state:
    st.session_state["flow_manual_overrides"] = {}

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


def _evaluate_entry_timing_signal(
    symbol: str,
    spot: float,
    m_data: dict[str, Any],
    meta_12m: dict[str, Any],
    rows_12m: list[dict[str, Any]],
    cols_data: list[dict[str, Any]],
    earnings_info: dict[str, Any],
) -> dict[str, str]:
    cur_row = rows_12m[1] if len(rows_12m) > 1 else (rows_12m[0] if rows_12m else {})
    red_score = float(cur_row.get("total_score", 50.0))
    zone = str(cur_row.get("zone", "rebound"))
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
            "badge": "🔴 财报前窗口·暂缓重仓进场",
            "color": "#f87171",
            "bg": "#2a0d14",
            "border": "#ef4444",
            "detail": f"距离财报仅 {days_until_er} 天（{earnings_info.get('next_date')}），跳空与波动放大，建议轻仓或等财报落地后再定；{support_hint}。",
        }

    if zone == "severe" or red_score <= 30.0:
        return {
            "badge": "🔴 周期承压·暂缓追多接刀",
            "color": "#f87171",
            "bg": "#2a0d14",
            "border": "#ef4444",
            "detail": f"本月能量 {red_score:.0f}（{cur_row.get('stage', '受克承压')}），优先控仓等企稳；若做低吸需严守风控（跌破买入价10%止损），{support_hint}。",
        }

    near_support_hit = (near_em_minus is not None and spot <= near_em_minus * 1.03) or (
        near_put_wall is not None and spot <= near_put_wall * 1.03
    )
    if (zone in ("wash", "rising", "peak") or red_score >= 60.0) and (near_support_hit or rsi_val <= 45.0 or spot <= ma20 * 1.01):
        return {
            "badge": "🟢 适合分批进场窗口",
            "color": "#4ade80",
            "bg": "#0b281c",
            "border": "#22c55e",
            "detail": f"本月能量 {red_score:.0f}（{cur_row.get('positioning', '顺势布局')}）且贴近支撑/回撤区（RSI {rsi_val:.1f}），可分批挂单进场；{support_hint}，涨至+10%/+15%分批止盈留底仓。",
        }

    return {
        "badge": "🟡 观察等待·分批轻仓试探",
        "color": "#facc15",
        "bg": "#28210a",
        "border": "#eab308",
        "detail": f"本月能量 {red_score:.0f}（{cur_row.get('stage', '震荡拉锯')}），当前位置居中，建议等回踩 {support_hint} 或放量站稳后再分批出手。",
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
            "high52": fb["price"] * 1.15, "low52": fb["price"] * 0.80, "rsi": 55.0,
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

        calc = _calc_indicators_from_closes(closes, nq_quote["price"], nq_quote["prev"], h52, l52)
        calc.update({
            "name": nq_quote.get("name") or fb.get("name", symbol),
            "pe": fb.get("pe", 25.0),
            "eps": 5.0,
            "mcap": nq_quote.get("mcap") or fb.get("mcap", "100B"),
            "src": "NQ",
        })
        return calc

    yf_res = _query_yahoo_stock_fallback(symbol)
    if yf_res:
        calc = _calc_indicators_from_closes(
            yf_res["closes"], yf_res["price"], yf_res["prev"],
            yf_res.get("high52"), yf_res.get("low52")
        )
        calc.update({
            "name": fb.get("name", symbol),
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
        "high52": p * 1.15, "low52": p * 0.80, "rsi": 55.0,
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


@st.cache_data(ttl=900, show_spinner=False)
def _fetch_multi_year_seasonal_flows(symbol: str, refresh_nonce: int = 0) -> dict[int, dict[str, Any]]:
    _ = refresh_nonce
    clean_sym = str(symbol or "").upper().strip()

    seasonal_specs: dict[int, tuple[str, float, float, float]] = {
        1:  ("新年资金回流", +2.1, +4.2, +5.9),
        2:  ("财报尾声卖盘", -2.4, -2.4, -6.5),
        3:  ("季末税务抛盘", -2.8, -2.8, -7.2),
        4:  ("税后资金回流", +2.5, +4.6, +6.8),
        5:  ("财报尾声震荡", +1.9, +1.8, +5.4),
        6:  ("三巫日调仓期", -1.9, -1.9, -5.1),
        7:  ("财报季节调仓", +2.8, +3.7, +6.4),
        8:  ("假期流动抛盘", -3.0, -3.2, -8.3),
        9:  ("月中回流砸盘", -3.0, -3.9, -8.3),
        10: ("财报季节震荡", +3.2, +5.4, +7.6),
        11: ("假期资金调整", +2.2, +2.6, +6.1),
        12: ("年末税务抛盘", -3.0, -4.5, -8.3),
    }

    df_hist = pd.DataFrame()
    if "." not in clean_sym:
        df_hist = _query_nasdaq_stock_candles(clean_sym, days_back=2200)
    if df_hist.empty and HAS_YF:
        try:
            tk = yf.Ticker(clean_sym)
            h_yf = tk.history(period="6y", interval="1d")
            if h_yf is not None and not h_yf.empty and "Close" in h_yf.columns:
                tmp = h_yf[["Close"]].dropna().reset_index()
                dt_c = tmp.columns[0]
                tmp = tmp.rename(columns={dt_c: "Date"})
                tmp["Date"] = pd.to_datetime(tmp["Date"]).dt.tz_localize(None)
                df_hist = tmp[["Date", "Close"]]
        except Exception:
            pass

    month_year_moves: dict[int, list[tuple[int, float]]] = {m: [] for m in range(1, 13)}
    if not df_hist.empty and len(df_hist) >= 40:
        d_work = df_hist.copy()
        d_work["Year"] = d_work["Date"].dt.year
        d_work["Month"] = d_work["Date"].dt.month
        for (yr, mo), grp in d_work.groupby(["Year", "Month"]):
            grp_s = grp.sort_values("Date")
            if len(grp_s) >= 4:
                mid_idx = len(grp_s) // 2
                p_start = float(grp_s["Close"].iloc[0])
                p_end = float(grp_s["Close"].iloc[-1])
                if p_start > 0:
                    if mo == 9:
                        p_mid_peak = float(grp_s["Close"].iloc[: max(mid_idx + 1, 2)].max())
                        pct_move = ((p_end - p_mid_peak) / p_mid_peak) * 100.0
                    else:
                        pct_move = ((p_end - p_start) / p_start) * 100.0
                    pct_clamped = round(float(np.clip(pct_move, -18.0, 18.0)), 1)
                    month_year_moves[int(mo)].append((int(yr), pct_clamped))

    out: dict[int, dict[str, Any]] = {}
    for m_idx in range(1, 13):
        label_txt, default_gain_avg, prior_pct, default_peak = seasonal_specs[m_idx]
        hist_list = month_year_moves[m_idx]

        if len(hist_list) >= 2:
            vals = [x[1] for x in hist_list]
            avg_pct = round(float(np.mean(vals)) * 0.7 + prior_pct * 0.3, 1)
            pos_vals = [v for v in vals if v > 0]
            neg_abs_vals = [abs(v) for v in vals if v < 0]

            if pos_vals:
                gain_avg = round(float(np.mean(pos_vals)), 1)
                gain_max = round(float(max(pos_vals)), 1)
                if gain_max < gain_avg:
                    gain_max = gain_avg
            else:
                gain_avg = default_gain_avg
                gain_max = max(default_peak, gain_avg + 1.5)

            if neg_abs_vals:
                drop_avg = round(float(np.mean(neg_abs_vals)), 1)
                drop_max = round(float(max(neg_abs_vals)), 1)
                if drop_max < drop_avg:
                    drop_max = drop_avg
            else:
                drop_avg = abs(default_gain_avg) if default_gain_avg < 0 else 2.5
                drop_max = max(abs(default_peak), drop_avg + 1.5)

            years_cnt = len(hist_list)
            sample_txt = " ".join([f"{y}:{v:+.1f}%" for y, v in hist_list[-4:]])
            src_desc = f"近{years_cnt}年历史({sample_txt})"
        else:
            avg_pct = prior_pct
            gain_avg = default_gain_avg if default_gain_avg > 0 else 2.1
            gain_max = max(default_peak, gain_avg + 1.5)
            drop_avg = abs(default_gain_avg) if default_gain_avg < 0 else 3.0
            drop_max = max(abs(default_peak), drop_avg + 1.5)
            src_desc = "季节性节律基准"

        is_inflow = avg_pct >= 0
        arrow_icon = "▲" if is_inflow else "▼"
        dir_word = "资金进场" if is_inflow else "资金出场"

        if is_inflow:
            arrow_badge = f"{arrow_icon} 升幅{gain_avg:.1f}%-最高{gain_max:.1f}%"
            signed_amp_pct = gain_avg
        else:
            arrow_badge = f"{arrow_icon} 跌幅{drop_avg:.1f}%-最低{drop_max:.1f}%"
            signed_amp_pct = -drop_avg

        amp_val = round(float(np.clip(signed_amp_pct * 1.15, -18.0, 18.0)), 1)

        out[m_idx] = {
            "month_num": m_idx,
            "flow_label": label_txt,
            "avg_pct": avg_pct,
            "gain_avg": gain_avg,
            "gain_max": gain_max,
            "drop_avg": drop_avg,
            "drop_max": drop_max,
            "amp_val": amp_val,
            "is_inflow": is_inflow,
            "dir_word": dir_word,
            "arrow_icon": arrow_icon,
            "arrow_badge": arrow_badge,
            "src_desc": src_desc,
        }
    return out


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
        return f"<span style='color:#15803d; font-weight:900; font-size:15px;'>({diff_val:+,})</span>"
    if diff_val < 0:
        return f"<span style='color:#b91c1c; font-weight:900; font-size:15px;'>({diff_val:+,})</span>"
    return "<span style='color:#475569; font-weight:800; font-size:15px;'>(+0)</span>"


def _recent_3_trading_days_with_slots(
    symbol: str,
    spot: float,
    past_em_history: dict[str, dict[str, Any]] | None = None,
    earnings_dates_set: set[str] | None = None,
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

        day_em_rec = em_hist.get(d_key, {}) if isinstance(em_hist.get(d_key), dict) else {}
        slot_em = day_em_rec.get(d_key, {}) if isinstance(day_em_rec.get(d_key), dict) else {}
        em_plus_val = _parse_float_clean(slot_em.get("em_plus"))
        em_minus_val = _parse_float_clean(slot_em.get("em_minus"))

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
            "call_wall_px_label": hl_label,
            "put_wall_px_label": f"PW {pw_val:g}" if pw_val is not None else "—",
            "is_nearest": False,
            "is_today": False,
            "is_earnings": is_er,
            "delta": (dt_p.date() - today_date).days,
            "has_chain": False,
            "c_top": [],
            "p_bot": [],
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
        symbol, spot, past_em_history=past_em_history, earnings_dates_set=er_set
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

    for idx_exp, d_key in enumerate(future_only_exps):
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
    y_low = v_min - v_span * 0.22
    y_high = v_max + v_span * 0.22

    left_axis_w = 112
    col_unit = 180
    total_chart_w = layout_cols * col_unit
    header_h = 82
    top3_h = 156
    em_band_h = 34
    svg_h = 244
    bot3_h = 156
    footer_h = 66

    def val_to_y(v):
        ratio = (v - y_low) / (y_high - y_low)
        return round(svg_h - (ratio * (svg_h - 46) + 23), 1)

    svg_elements = ""
    y_ticks_html = ""
    for t_i in range(6):
        tick_val = y_low + (y_high - y_low) * (t_i / 5)
        ty = val_to_y(tick_val)
        svg_elements += f"<line x1='0' y1='{ty}' x2='{total_chart_w}' y2='{ty}' stroke='{DARK_THEME['grid']}' stroke-width='1' stroke-dasharray='5,4' />"
        y_ticks_html += f"<div style='position:absolute; top:{ty - 11}px; right:6px; font-size:16.5px; font-weight:800; color:#0f172a;'>{tick_val:.1f}</div>"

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
            pts_price.append((cx, val_to_y(c["spot"]), c["spot"], is_past_d))
        if is_past_d:
            if c.get("high_px") is not None:
                pts_high.append((cx, val_to_y(c["high_px"]), c["high_px"]))
            if c.get("low_px") is not None:
                pts_low.append((cx, val_to_y(c["low_px"]), c["low_px"]))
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
        svg_elements += f"<text x='{hx}' y='{hy - 14}' text-anchor='middle' font-size='13.5' font-weight='800' fill='#15803d'>高{h_val:.2f}</text>"

    for lx, ly, l_val in pts_low:
        svg_elements += f"<circle cx='{lx}' cy='{ly}' r='3.5' fill='#ef4444' stroke='#0f172a' stroke-width='1' />"
        svg_elements += f"<text x='{lx}' y='{ly + 19}' text-anchor='middle' font-size='13.5' font-weight='800' fill='#b91c1c'>低{l_val:.2f}</text>"

    for px_c, py_c, p_val, is_p in pts_price:
        tx_pos = px_c - 24 if is_p else px_c
        anchor_attr = "text-anchor='end'" if is_p else "text-anchor='middle'"
        ty_pos = py_c - 5 if is_p else py_c - 8
        svg_elements += f"<circle cx='{px_c}' cy='{py_c}' r='4.5' fill='{DARK_THEME['spot_black']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{tx_pos}' y='{ty_pos}' {anchor_attr} font-size='15.5' font-weight='900' fill='{DARK_THEME['spot_black']}'>{p_val:.2f}</text>"

    for cx, cy, val in pts_call:
        svg_elements += f"<circle cx='{cx}' cy='{cy}' r='4.5' fill='{DARK_THEME['call_green']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{cx}' y='{cy - 8}' text-anchor='middle' font-size='17' font-weight='900' fill='{DARK_THEME['call_green']}'>{val:g}</text>"

    for mx, my, mval, is_p in pts_mp:
        tx_pos = mx + 24 if is_p else mx
        anchor_attr = "text-anchor='start'" if is_p else "text-anchor='middle'"
        ty_pos = my - 5 if is_p else my - 8
        svg_elements += f"<circle cx='{mx}' cy='{my}' r='4.2' fill='{DARK_THEME['mp_blue']}' stroke='#ffffff' stroke-width='1.2' />"
        svg_elements += f"<text x='{tx_pos}' y='{ty_pos}' {anchor_attr} font-size='15.5' font-weight='800' fill='{DARK_THEME['mp_blue']}'>{mval:g}</text>"

    for px, py, pval in pts_put:
        svg_elements += f"<circle cx='{px}' cy='{py}' r='4.5' fill='{DARK_THEME['put_red']}' stroke='#ffffff' stroke-width='1.3' />"
        svg_elements += f"<text x='{px}' y='{py + 18}' text-anchor='middle' font-size='17' font-weight='900' fill='{DARK_THEME['put_red']}'>{pval:g}</text>"

    cache_tag = f" | 缓存:{cache_time}" if cache_time else ""
    status_badge = f"{status_msg}{cache_tag}"
    agg_c_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("call_walls", [])]) or "—"
    agg_p_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("put_walls", [])]) or "—"
    _ = prev_date_str

    cols_html = ""
    if not cols_data:
        cols_html = f"<div style='grid-column: 1 / -1; display:flex; align-items:center; justify-content:center; font-size:20px; font-weight:800; color:#0f172a; background:#ffffff;'>暂未获取到 {symbol} 数据</div>"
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
                c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:800; background:#ffffff;'>—</div>"
                p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:800; background:#ffffff;'>—</div>"
            else:
                row_h = top3_h // 3
                c_rows_html = ""
                if c["c_top"]:
                    for k_val, oi_val, diff_val in c["c_top"]:
                        is_max_c = (k_val == c["call_wall"])
                        hi_style = f"background:{DARK_THEME['call_hi_bg']}; font-weight:900; color:#0f172a;" if is_max_c else "background:#ffffff; font-weight:800; color:#0f172a;"
                        diff_badge = _fmt_exp_diff_badge(diff_val)
                        c_rows_html += (
                            f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; "
                            f"justify-content:center; padding:0 4px; font-size:16px; line-height:1.18; box-sizing:border-box; {hi_style}'>"
                            f"<div style='display:flex; justify-content:space-between; align-items:center; gap:2px;'>"
                            f"<span style='font-weight:900; font-size:16.5px; color:#0f172a;'>{k_val:g}</span>"
                            f"<span style='color:#94a3b8;'>|</span>"
                            f"<span style='font-size:16px; white-space:nowrap; color:#0f172a;'>{oi_val:,}</span></div>"
                            f"<div style='text-align:right; font-size:14.5px;'>{diff_badge}</div></div>"
                        )
                else:
                    c_rows_html = f"<div style='height:{top3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:800; background:#ffffff;'>—</div>"

                p_rows_html = ""
                if c["p_bot"]:
                    for k_val, oi_val, diff_val in c["p_bot"]:
                        is_max_p = (k_val == c["put_wall"])
                        hi_style = f"background:{DARK_THEME['put_hi_bg']}; font-weight:900; color:#0f172a;" if is_max_p else "background:#ffffff; font-weight:800; color:#0f172a;"
                        diff_badge = _fmt_exp_diff_badge(diff_val)
                        p_rows_html += (
                            f"<div style='height:{row_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; "
                            f"justify-content:center; padding:0 4px; font-size:16px; line-height:1.18; box-sizing:border-box; {hi_style}'>"
                            f"<div style='display:flex; justify-content:space-between; align-items:center; gap:2px;'>"
                            f"<span style='font-weight:900; font-size:16.5px; color:#0f172a;'>{k_val:g}</span>"
                            f"<span style='color:#94a3b8;'>|</span>"
                            f"<span style='font-size:16px; white-space:nowrap; color:#0f172a;'>{oi_val:,}</span></div>"
                            f"<div style='text-align:right; font-size:14.5px;'>{diff_badge}</div></div>"
                        )
                else:
                    p_rows_html = f"<div style='height:{bot3_h}px; display:flex; align-items:center; justify-content:center; font-size:20px; color:#64748b; font-weight:800; background:#ffffff;'>—</div>"

            em_plus_txt = _fmt_em_price_tag(c.get("em_plus"), "EM +")
            em_minus_txt = _fmt_em_price_tag(c.get("em_minus"), "EM -")
            em_plus_bg = "#f0fdf4" if em_plus_txt else "#ffffff"
            em_minus_bg = "#fef2f2" if em_minus_txt else "#ffffff"
            er_badge_html = "<span style='background:#ea580c; color:#ffffff; font-size:12.5px; font-weight:900; padding:1px 5px; border-radius:4px; margin-top:1px;'>📊 财报日</span>" if is_er_col else ""

            cols_html += f"""
                <div style="min-width:0; border-right:1px solid {DARK_THEME['border']}; box-sizing:border-box; display:flex; flex-direction:column; background:#ffffff;">
                    <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:2px 2px; line-height:1.15; box-sizing:border-box; {bg_col}">
                        <span style="font-size:15.5px; font-weight:900; color:#0f172a;">{c['date_str']}</span>
                        <span style="color:#334155; font-size:13px; font-weight:800;">{c['exp_label']}</span>
                        <span style="font-size:14px; font-weight:900; color:#0f172a;">{c['call_wall_px_label']}</span>
                        {er_badge_html}
                    </div>
                    <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; box-sizing:border-box; {bg_cell_white}">{c_rows_html}</div>
                    <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; padding:0 3px; font-size:14px; font-weight:900; color:#15803d; background:{em_plus_bg}; white-space:nowrap; box-sizing:border-box;">{em_plus_txt}</div>
                    <div style="height:{svg_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; background:#ffffff;"></div>
                    <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; padding:0 3px; font-size:14px; font-weight:900; color:#b91c1c; background:{em_minus_bg}; white-space:nowrap; box-sizing:border-box;">{em_minus_txt}</div>
                    <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; box-sizing:border-box; {bg_cell_white}">{p_rows_html}</div>
                    <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:2px 2px; line-height:1.22; box-sizing:border-box; {bg_col}">
                        <span style="font-size:16px; font-weight:900; color:#0f172a;">{c['date_str']}</span>
                        <span style="font-size:15.5px; font-weight:900; color:#0f172a;">{c['put_wall_px_label']}</span>
                    </div>
                </div>
            """

    total_inner_h = header_h + top3_h + em_band_h + svg_h + em_band_h + bot3_h + footer_h
    svg_top_in_grid = header_h + top3_h + em_band_h
    comp_height = total_inner_h + 150
    grid_cols_template = f"repeat({layout_cols}, minmax(0, 1fr))"
    er_line_html = f"<div style='background:#fff7ed; border:1px solid #fb923c; color:#9a3412; border-radius:5px; padding:4px 8px; margin-bottom:5px; font-size:15px; font-weight:800;'>{earnings_banner_txt}</div>" if earnings_banner_txt else ""

    html_str = f"""
    <div style="background:#ffffff; border:2px solid {DARK_THEME['divider']}; border-radius:8px; padding:6px 4px; font-family:sans-serif; color:#0f172a; width:100%; max-width:100%; box-sizing:border-box;">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:6px; margin-bottom:5px; padding-bottom:4px; border-bottom:1px solid {DARK_THEME['border']};">
            <div style="font-size:19.5px; font-weight:900; color:#0f172a;">
                {title_prefix} ({status_badge} | Spot: <span style="background:#eab308; color:#000; padding:1px 7px; border-radius:4px;">${spot:.2f}</span>)
            </div>
            <div style="display:flex; flex-wrap:wrap; gap:12px; font-size:16px; font-weight:900;">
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
        <div style="background:#f8fafc; border:1px solid {DARK_THEME['border']}; border-radius:5px; padding:5px 8px; margin-bottom:6px; font-size:16px; font-weight:800; line-height:1.35; display:flex; flex-wrap:wrap; justify-content:space-between; gap:6px;">
            <span style="color:#0f172a;">🟢 上方有效主力 Call 墙 Top3: {agg_c_str}</span>
            <span style="color:#0f172a;">{info_note}</span>
            <span style="color:#0f172a;">🔴 下方有效主力 Put 墙 Top3: {agg_p_str}</span>
        </div>

        <div style="position:relative; display:flex; width:100%; height:{total_inner_h}px; background:#ffffff;">
            <div style="width:{left_axis_w}px; flex-shrink:0; border-right:2px solid {DARK_THEME['divider']}; display:flex; flex-direction:column; box-sizing:border-box; background:#ffffff;">
                <div style="height:{header_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:17px; line-height:1.25; background:#f1f5f9; color:#0f172a; box-sizing:border-box;">
                    <span>{left_top_title}</span>
                    <span style="font-size:14.5px; font-weight:800; color:#334155;">股价/Call Wall</span>
                </div>
                <div style="height:{top3_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:17.5px; line-height:1.3; color:#0f172a; background:#ffffff; text-align:center; box-sizing:border-box;">
                    <span>上3档 Call</span>
                    <span style="font-size:14.5px; font-weight:800; color:#15803d;">主力阻力</span>
                </div>
                <div style="height:{em_band_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; align-items:center; justify-content:center; font-weight:900; font-size:14px; color:#15803d; background:#f0fdf4; box-sizing:border-box;">EM + 上界</div>
                <div style="height:{svg_h}px; position:relative; border-bottom:1px solid {DARK_THEME['border']}; background:#ffffff; box-sizing:border-box;">
                    {y_ticks_html}
                </div>
                <div style="height:{em_band_h}px; border-bottom:2px solid {DARK_THEME['divider']}; display:flex; align-items:center; justify-content:center; font-weight:900; font-size:14px; color:#b91c1c; background:#fef2f2; box-sizing:border-box;">EM - 下界</div>
                <div style="height:{bot3_h}px; border-bottom:1px solid {DARK_THEME['border']}; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:17.5px; line-height:1.3; color:#0f172a; background:#ffffff; text-align:center; box-sizing:border-box;">
                    <span>下3档 Put</span>
                    <span style="font-size:14.5px; font-weight:800; color:#b91c1c;">主力支撑</span>
                </div>
                <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:17px; line-height:1.25; background:#f1f5f9; color:#0f172a; box-sizing:border-box;">
                    <span>{left_bot_title}</span>
                    <span style="font-size:14.5px; font-weight:800; color:#334155;">Put Wall</span>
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


def build_above_expiration_3d_1d_4exp_html(symbol: str, spot: float) -> tuple[str, int]:
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_3d_1d_4exp(
        symbol, spot, n_future_exp=4
    )
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=int(st.session_state.get("calc_refresh_nonce", 0)))
    er_banner = (
        f"📊 {symbol} 下次财报日：{er_info['next_date']}（距今 {er_info['days_until']} 天）"
        if er_info.get("next_date")
        else f"📊 {symbol} 财报日：暂无公开日历（ETF或未披露）"
    )
    info_note = (
        f"前3列：过去3个交易日；第4列：今天（黄色高亮）；后4列：未来4期权到期日（前日对比:{prev_date_str}）"
        if prev_date_str
        else "前3列：过去3个交易日；第4列：今天（黄色高亮）；后4列：未来4期权到期日"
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


# ==================== 3. 虚实双向套利五行生克引擎 ====================

TIANGAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
DIZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

TIANGAN_ELEMENT = {
    "甲": "木", "乙": "木",
    "丙": "火", "丁": "火",
    "戊": "土", "己": "土",
    "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}

DIZHI_ELEMENT = {
    "寅": "木", "卯": "木",
    "巳": "火", "午": "火",
    "辰": "土", "戌": "土", "丑": "土", "未": "土",
    "申": "金", "酉": "金",
    "亥": "水", "子": "水",
}

GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
OVERCOMES = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

MONTH_ELEMENT_STR_BY_MONTH: dict[int, str] = {
    1:  "金土",
    2:  "木",
    3:  "木",
    4:  "土",
    5:  "火",
    6:  "火",
    7:  "土",
    8:  "火金",
    9:  "金",
    10: "火土",
    11: "水木",
    12: "水",
}

MACRO_BASE_SCORE_BY_MONTH: dict[int, float] = {
    1:  55.0,
    2:  62.0,
    3:  68.0,
    4:  64.0,
    5:  76.0,
    6:  78.0,
    7:  72.0,
    8:  75.0,
    9:  25.0,
    10: 88.0,
    11: 70.0,
    12: 15.0,
}

PHYSICAL_STORE_SCORE_BY_MONTH: dict[int, float] = {
    1:  75.0,
    2:  58.0,
    3:  66.0,
    4:  70.0,
    5:  76.0,
    6:  74.0,
    7:  68.0,
    8:  30.0,
    9:  45.0,
    10: 80.0,
    11: 95.0,
    12: 60.0,
}

FIXED_MACRO_BACKGROUND_REFERENCE: dict[int, dict[str, str]] = {
    1:  {"zhi": "丑", "stage": "辛丑·冬末整固", "top_label": "新年资金回流"},
    2:  {"zhi": "寅", "stage": "壬寅·初春木气", "top_label": "财报尾声卖盘"},
    3:  {"zhi": "卯", "stage": "癸卯·仲春升发", "top_label": "季末税务抛盘"},
    4:  {"zhi": "辰", "stage": "甲辰·暮春湿土", "top_label": "税后资金回流"},
    5:  {"zhi": "巳", "stage": "乙巳·初夏火旺", "top_label": "财报尾声震荡"},
    6:  {"zhi": "午", "stage": "丙午·盛夏离火", "top_label": "三巫日调仓期"},
    7:  {"zhi": "未", "stage": "丁未·季夏燥土", "top_label": "财报季节调仓"},
    8:  {"zhi": "申", "stage": "丙申·火金交战", "top_label": "假期流动抛盘"},
    9:  {"zhi": "酉", "stage": "丁酉·冲月清洗", "top_label": "月中回流砸盘"},
    10: {"zhi": "戌", "stage": "戊戌·旺月爆发", "top_label": "财报季节震荡"},
    11: {"zhi": "亥", "stage": "己亥·成果入库", "top_label": "假期资金调整"},
    12: {"zhi": "子", "stage": "庚子·刑月重塑", "top_label": "年末税务抛盘"},
}


def calculate_element_score(month_elem_str: str, stock_elem: str) -> float:
    interaction_rules = {
        "火": {"火": 85, "土": 95, "金": 15, "水": 65, "木": 55},
        "金": {"金": 80, "水": 95, "木": 15, "火": 70, "土": 50},
        "土": {"土": 80, "金": 90, "水": 20, "木": 75, "火": 55},
        "水": {"水": 85, "木": 95, "火": 10, "土": 75, "金": 50},
        "木": {"木": 85, "火": 95, "土": 20, "金": 70, "水": 55},
    }
    scores = [interaction_rules[e][stock_elem] for e in str(month_elem_str) if e in interaction_rules and stock_elem in interaction_rules[e]]
    if not scores:
        return 60.0
    return float(np.mean(scores))


def _year_ganzhi(year: int, month: int) -> tuple[str, str]:
    gz_year = year - 1 if month == 1 else year
    offset = gz_year - 1984
    return TIANGAN[offset % 10], DIZHI[offset % 12]


def _month_ganzhi(year: int, month: int) -> tuple[str, str]:
    gz_year = year - 1 if month == 1 else year
    y_gan, _ = _year_ganzhi(gz_year, 6)
    start_gan_idx = ((TIANGAN.index(y_gan) % 5) * 2 + 2) % 10
    step = 11 if month == 1 else (month - 2)
    m_gan = TIANGAN[(start_gan_idx + step) % 10]
    m_zhi = ["丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子"][month - 1]
    return m_gan, m_zhi


def _date_to_day_ganzhi(dt_obj: datetime) -> tuple[str, str]:
    y, m, d = dt_obj.year, dt_obj.month, dt_obj.day
    a = (14 - m) // 12
    y_adj = y + 4800 - a
    m_adj = m + 12 * a - 3
    jdn = d + (153 * m_adj + 2) // 5 + 365 * y_adj + y_adj // 4 - y_adj // 100 + y_adj // 400 - 32045
    diff = jdn - 2445733
    return TIANGAN[diff % 10], DIZHI[diff % 12]


def _resolve_isolated_stock_element(symbol: str, day_gan_el: str) -> tuple[str, str]:
    clean_sym = str(symbol or "").upper().strip()
    custom_map = st.session_state.setdefault("stock_custom_elements", {})
    if clean_sym in custom_map and custom_map[clean_sym] in ("木", "火", "土", "金", "水"):
        return custom_map[clean_sym], "手动指定五行"
    if clean_sym in PRESET_STOCK_ELEMENTS:
        return PRESET_STOCK_ELEMENTS[clean_sym], "标的五行属性"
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
    b_y_gan, b_y_zhi = _year_ganzhi(b_dt.year, b_dt.month)
    b_m_gan, b_m_zhi = _month_ganzhi(b_dt.year, b_dt.month)

    day_gan_el = TIANGAN_ELEMENT[d_gan]
    stock_el, el_src = _resolve_isolated_stock_element(clean_sym, day_gan_el)
    zhi_el = DIZHI_ELEMENT[d_zhi]

    favored_el = next(k for k, v in GENERATES.items() if v == stock_el)
    ally_el = stock_el
    output_el = GENERATES[stock_el]
    wealth_el = OVERCOMES[stock_el]
    taboo_el = next(k for k, v in OVERCOMES.items() if v == stock_el)

    cohort_type = "存量标的" if clean_sym in PRESET_STOCK_BIRTHDAYS else "新添加/新股标的"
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


def _build_ticker_isolated_12m_payload(
    symbol: str,
    custom_date: str = "",
    ref_dt: datetime | None = None,
    m_data: dict[str, Any] | None = None,
    cdf: pd.DataFrame | None = None,
    pdf: pd.DataFrame | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    _ = (m_data, cdf, pdf)
    now = ref_dt or datetime.today()
    natal = step1_resolve_individual_stock_fundamentals(symbol, custom_date=custom_date, ref_dt=now)
    ns = _get_ticker_private_namespace(natal["symbol"])

    clean_sym = natal["symbol"]
    stock_el = natal["element"]
    macro_weight = float(st.session_state.get("macro_weight", 0.6))
    stock_weight = 1.0 - macro_weight
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))

    seasonal_flows = _fetch_multi_year_seasonal_flows(clean_sym, refresh_nonce=nonce)

    cur_y_gan, _ = _year_ganzhi(now.year, now.month)
    start_ym_idx = (now.year * 12 + (now.month - 1)) - 1
    cur_ym_idx = now.year * 12 + (now.month - 1)

    rows: list[dict[str, Any]] = []
    for col_idx in range(12):
        ym_idx = start_ym_idx + col_idx
        y_num = ym_idx // 12
        m_num = (ym_idx % 12) + 1

        y_gan, y_zhi = _year_ganzhi(y_num, m_num)
        m_gan, m_zhi = _month_ganzhi(y_num, m_num)
        macro_bg = FIXED_MACRO_BACKGROUND_REFERENCE[m_num]
        s_flow = seasonal_flows[m_num]

        month_elem_str = MONTH_ELEMENT_STR_BY_MONTH[m_num]
        macro_base = MACRO_BASE_SCORE_BY_MONTH[m_num]
        elem_score = calculate_element_score(month_elem_str, stock_el)

        combined_red_score = round(
            max(0.0, min(100.0, (macro_base * macro_weight) + (elem_score * stock_weight))),
            1,
        )
        green_store_score = round(PHYSICAL_STORE_SCORE_BY_MONTH[m_num], 1)

        rel_text = f"月气{month_elem_str}→{stock_el}生克分{elem_score:.0f} (大盘{macro_base:.0f}×{macro_weight:.1f}+五行{elem_score:.0f}×{stock_weight:.1f})"

        if combined_red_score >= 75.0:
            zone = "peak"
            stage = f"{stock_el}属旺势冲高"
            positioning = f"{stock_el}属顺势进攻"
            trend_out = f"📈 {stage}"
            auto_tone = "green"
        elif combined_red_score <= 30.0:
            zone = "severe"
            stage = f"{stock_el}属受克承压"
            positioning = f"{stock_el}属防御保本"
            trend_out = f"📉 {stage}"
            auto_tone = "red"
        elif combined_red_score <= 48.0:
            zone = "wash"
            stage = f"{stock_el}属清洗整固"
            positioning = f"{stock_el}属低吸潜伏"
            trend_out = f"↘ {stage}"
            auto_tone = "green"
        elif combined_red_score >= 65.0:
            zone = "rising"
            stage = f"{stock_el}属得助抬升"
            positioning = f"{stock_el}属顺势持有"
            trend_out = f"↗ {stage}"
            auto_tone = "green"
        else:
            zone = "rebound"
            stage = f"{stock_el}属震荡拉锯"
            positioning = f"{stock_el}属控仓观察"
            trend_out = f"→ {stage}"
            auto_tone = "yellow"

        if col_idx == 0:
            slot_role = "上月回顾"
            col_tag = "第1栏·上月"
        elif ym_idx == cur_ym_idx:
            slot_role = "本月基准"
            col_tag = "第2栏·本月"
        else:
            slot_role = "顺延推演"
            col_tag = f"第{col_idx + 1}栏"

        override_key = f"{clean_sym}_{y_num}-{m_num:02d}"
        flow_tone = st.session_state.get("flow_manual_overrides", {}).get(override_key, auto_tone)
        action_label = {"green": "吸筹", "yellow": "洗盘·拉锯", "red": "派发"}[flow_tone]

        flow_label = s_flow["flow_label"]
        flow_arrow_txt = s_flow["arrow_badge"]
        yy_short = str(y_num)[2:]

        stage_tail = macro_bg["stage"].split("·")[-1] if "·" in macro_bg["stage"] else macro_bg["stage"]

        rows.append({
            "col_idx": col_idx,
            "col_tag": col_tag,
            "ym_idx": ym_idx,
            "year_num": y_num,
            "month_num": m_num,
            "ym_str": f"{y_num}-{m_num:02d}",
            "slot_role": slot_role,
            "y_ganzhi": f"{y_gan}{y_zhi}",
            "m_ganzhi": f"{m_gan}{m_zhi}",
            "month_elem_str": month_elem_str,
            "macro_base": macro_base,
            "elem_score": round(elem_score, 1),
            "stage": stage,
            "zone": zone,
            "total_score": combined_red_score,
            "flow_score": green_store_score,
            "flow_label": flow_label,
            "flow_avg_pct": s_flow["avg_pct"],
            "flow_amp_val": s_flow["amp_val"],
            "flow_is_inflow": s_flow["is_inflow"],
            "flow_dir_word": s_flow["dir_word"],
            "flow_arrow_txt": flow_arrow_txt,
            "flow_src_desc": s_flow["src_desc"],
            "inst_top_label": macro_bg["top_label"],
            "rel_text": rel_text,
            "positioning": positioning,
            "trend_out": trend_out,
            "flow_tone": flow_tone,
            "action_label": action_label,
            "override_key": override_key,
            "upper_x": f"{m_num:02d}/{yy_short}<br>{m_gan}{m_zhi}·{month_elem_str}<br><b>{stage}</b>",
            "lower_x": f"{m_num:02d}/{yy_short}<br>{stage_tail}<br><b>-{flow_label}</b>",
        })

    alerts: list[str] = []
    for i, r in enumerate(rows):
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        early_shift = False
        alert_txt = ""
        if nxt and nxt["zone"] in ("severe", "wash"):
            early_shift = True
            alert_txt = f"⚡ 提早~15天作用：下月({nxt['month_num']}月·{nxt['m_ganzhi']})见【{nxt['stage']}】（{nxt['positioning']}），注意提前调仓"
        elif r["zone"] in ("severe", "trap"):
            early_shift = True
            alert_txt = f"⚡ 提早~15天作用：当月【{r['stage']}】（{r['positioning']}），注意节奏切换"
        r["early_shift"] = early_shift
        r["early_alert"] = alert_txt
        if r["col_idx"] in (1, 2) and alert_txt:
            alerts.append(alert_txt)

    cur_row = rows[1] if len(rows) > 1 else rows[0]
    meta_out = {
        **natal,
        "macro_weight": macro_weight,
        "stock_weight": stock_weight,
        "era_name": "九紫离火运 (2024-2043)",
        "era_phase": f"加权公式: 大盘基准×{macro_weight:.1f} + 五行生克×{stock_weight:.1f}",
        "era_trend": "绿线=实体外卖店利潤模型",
        "cur_year_ganzhi": f"{cur_y_gan}{_year_ganzhi(now.year, now.month)[1]}",
        "col1_label": f"{rows[0]['year_num']}年{rows[0]['month_num']}月({rows[0]['m_ganzhi']}·{rows[0]['stage']})",
        "col2_label": f"{rows[1]['year_num']}年{rows[1]['month_num']}月({rows[1]['m_ganzhi']}·{rows[1]['stage']})",
        "cur_positioning": cur_row["positioning"],
        "cur_trend_out": cur_row["trend_out"],
        "cur_split_desc": f"红线({clean_sym}属{stock_el})={cur_row['total_score']:.1f} · 绿线(实体外卖店)={cur_row['flow_score']:.1f} ({cur_row['rel_text']})",
        "alerts": alerts,
    }
    ns["rows"] = rows
    ns["meta"] = meta_out
    return rows, meta_out


def build_12m_stock_series(
    symbol: str,
    custom_date: str = "",
    ref_dt: datetime | None = None,
    m_data: dict[str, Any] | None = None,
    cdf: pd.DataFrame | None = None,
    pdf: pd.DataFrame | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return _build_ticker_isolated_12m_payload(
        symbol=symbol,
        custom_date=custom_date,
        ref_dt=ref_dt,
        m_data=m_data,
        cdf=cdf,
        pdf=pdf,
    )


def render_12m_cycle_block_above_options(
    symbol: str,
    m_data: dict[str, Any] | None = None,
    cdf: pd.DataFrame | None = None,
    pdf: pd.DataFrame | None = None,
    spot_price: float = 150.0,
    prev_spot: float | None = None,
):
    _ = prev_spot
    now_dt = datetime.today()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    rows, meta = build_12m_stock_series(symbol, ref_dt=now_dt, m_data=m_data, cdf=cdf, pdf=pdf)
    cols_top, _, _, _, _, _, _ = pull_and_filter_3d_1d_4exp(symbol, spot_price, n_future_exp=4)
    er_info = fetch_earnings_dates_info(symbol, refresh_nonce=nonce)
    entry_sig = _evaluate_entry_timing_signal(
        symbol=symbol,
        spot=spot_price,
        m_data=m_data or {},
        meta_12m=meta,
        rows_12m=rows,
        cols_data=cols_top,
        earnings_info=er_info,
    )

    st.markdown("<div class='module-container' style='padding:8px 3px; margin-bottom:6px;'>", unsafe_allow_html=True)

    st.markdown(
        f"<div style='background:{entry_sig['bg']}; border:1.5px solid {entry_sig['border']}; border-radius:8px; padding:7px 11px; margin-bottom:6px; font-size:17px; line-height:1.4;'>"
        f"<span style='color:{entry_sig['color']}; font-weight:900; font-size:18.5px;'>{entry_sig['badge']}</span>"
        f"<span style='color:#e2e8f0; font-weight:700;'> ｜ {entry_sig['detail']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    top_h1, top_h2 = st.columns([4.2, 2.2])
    top_h1.markdown(
        f"<div class='card-header' style='margin-bottom:3px;'>🧭 {symbol} 独立五行12月能量面板 · 生克加权引擎 ({meta['engine_id']})</div>"
        f"<div style='font-size:17px; line-height:1.4; color:#cbd5e1;'>"
        f"① 个股独立五行盘({meta['cohort_type']}·{meta['vol_regime']}): <b>{meta['birthday_mode']} · 日柱 {meta['ganzhi']} · {meta['wuxing_positioning']}</b><br>"
        f"② 加权推演公式: <b>{meta['era_phase']}</b> | <b>{meta['era_trend']}</b><br>"
        f"本月指数: <b><span style='color:#93c5fd;'>{meta['cur_split_desc']}</span></b> | "
        f"本月定位: <b><span style='color:#facc15;'>{meta['cur_positioning']}</span> · <span style='color:#4ade80;'>{meta['cur_trend_out']}</span></b>"
        f"</div>",
        unsafe_allow_html=True,
    )

    with top_h2:
        with st.expander("🎂 校准出生日/五行 · 权重与资金灯", expanded=False):
            new_bday = st.text_input("出生日期 (YYYY-MM-DD)", value=meta["birthday"], key=f"bday_in_{symbol}")
            el_choices = ["木", "火", "土", "金", "水"]
            cur_el_idx = el_choices.index(meta["element"]) if meta["element"] in el_choices else 1
            chosen_el = st.selectbox(f"{symbol} 个股五行属性", el_choices, index=cur_el_idx, key=f"el_sel_{symbol}")
            new_mw = st.slider("大盘基准权重 (macro_weight)", min_value=0.0, max_value=1.0, value=float(meta["macro_weight"]), step=0.1, key=f"mw_sld_{symbol}")

            b_c1, b_c2 = st.columns(2)
            if b_c1.button("保存参数", key=f"bday_btn_{symbol}", use_container_width=True):
                st.session_state["stock_birthdays"][symbol] = new_bday.strip()
                st.session_state["stock_birthday_sources"][symbol] = "手动校准出生日"
                st.session_state["stock_custom_elements"][symbol] = chosen_el
                st.session_state["macro_weight"] = float(new_mw)
                disk_c = _load_birthday_cache()
                disk_c[symbol] = {"date": new_bday.strip(), "source": "手动校准出生日"}
                _save_birthday_cache(disk_c)
                reset_ticker_isolated_store(symbol)
                bump_calc_nonce()
                st.rerun()
            if b_c2.button("恢复默认", key=f"bday_auto_btn_{symbol}", use_container_width=True):
                st.session_state["stock_custom_elements"].pop(symbol, None)
                st.session_state["macro_weight"] = 0.6
                auto_find_company_birthday(symbol, force_lookup=True)
                reset_ticker_isolated_store(symbol)
                bump_calc_nonce()
                st.rerun()

            m_opts = [f"{r['ym_str']} ({r['m_ganzhi']}·{r['flow_label']})" for r in rows]
            pick_m = st.selectbox("选择月份调资金灯", m_opts, index=1, key=f"flow_m_sel_{symbol}")
            pick_idx = m_opts.index(pick_m)
            cur_tone = rows[pick_idx]["flow_tone"]
            tone_map_cn = {"green": "🟢 绿(吸筹)", "yellow": "🟡 黄(洗盘·拉锯)", "red": "🔴 红(派发)"}
            rev_tone_map = {v: k for k, v in tone_map_cn.items()}
            chosen_tone_cn = st.radio(
                "资金/造市商状态",
                list(tone_map_cn.values()),
                index=list(tone_map_cn.keys()).index(cur_tone),
                key=f"flow_tone_radio_{symbol}_{pick_idx}",
            )
            if st.button("保存该月资金灯", key=f"flow_save_btn_{symbol}", use_container_width=True):
                st.session_state["flow_manual_overrides"][rows[pick_idx]["override_key"]] = rev_tone_map[chosen_tone_cn]
                st.rerun()

    if meta["alerts"]:
        st.markdown(
            f"<div style='background:#1e1b4b; border:1px solid #facc15; border-radius:7px; padding:7px 10px; margin:5px 0; font-size:16.5px; color:#fde047; font-weight:800;'>"
            + " ｜ ".join(meta["alerts"])
            + "</div>",
            unsafe_allow_html=True,
        )

    upper_x = [r["upper_x"] for r in rows]
    red_y = [r["total_score"] for r in rows]
    green_y = [r["flow_score"] for r in rows]
    upper_hover = [
        f"{r['upper_x']}<br>红线({symbol}属{meta['element']}综合): {r['total_score']:.1f}<br>绿线(实体外卖店): {r['flow_score']:.1f}<br>{r['rel_text']}<extra></extra>"
        for r in rows
    ]

    red_text_pos = ["bottom center" if r < g else "top center" for r, g in zip(red_y, green_y)]
    green_text_pos = ["top center" if g >= r else "bottom center" for r, g in zip(red_y, green_y)]

    fig_upper = go.Figure()
    fig_upper.add_trace(go.Scatter(
        x=upper_x,
        y=red_y,
        mode="lines+markers+text",
        name=f"红线：{symbol} [属{meta['element']}] 综合能量线",
        text=[f"{v:.0f}" for v in red_y],
        textposition=red_text_pos,
        textfont=dict(size=17, color="#dc2626"),
        line=dict(color="#ef4444", width=3.2),
        marker=dict(size=10, color="#ef4444", line=dict(color="#0f172a", width=1.2)),
        hovertemplate=upper_hover,
    ))
    fig_upper.add_trace(go.Scatter(
        x=upper_x,
        y=green_y,
        mode="lines+markers+text",
        name="绿线：实体外卖店利潤模型 (实/现金流)",
        text=[f"{v:.0f}" for v in green_y],
        textposition=green_text_pos,
        textfont=dict(size=17, color="#16a34a"),
        line=dict(color="#22c55e", width=3.2),
        marker=dict(size=10, color="#22c55e", line=dict(color="#0f172a", width=1.2)),
        hovertemplate="%{x}<br>绿线(实体外卖店): %{y:.1f}<extra></extra>",
    ))
    fig_upper.add_vrect(x0=-0.45, x1=0.45, fillcolor="rgba(2, 132, 199, 0.08)", line_width=0)
    fig_upper.add_vrect(x0=0.55, x1=1.45, fillcolor="rgba(250, 204, 21, 0.18)", line_width=0)

    for r in rows:
        if r["early_shift"]:
            below_y = max(4.0, min(red_y[r["col_idx"]], green_y[r["col_idx"]]) - 17.0)
            fig_upper.add_annotation(
                x=r["upper_x"],
                y=below_y,
                text="⚡提早~15天",
                showarrow=False,
                yanchor="top",
                font=dict(size=14.5, color="#92400e"),
                bgcolor="#fef9c3",
            )

    fig_upper.update_layout(
        title=dict(text=f"① 上轨：{symbol} [属{meta['element']}] 综合能量线 vs 实体外卖店利潤绿线", font=dict(size=17.5, color="#0f172a")),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a"),
        height=410,
        margin=dict(l=12, r=8, t=54, b=102),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=15, color="#0f172a")),
    )
    fig_upper.update_xaxes(tickangle=0, tickfont=dict(size=15.5, color="#0f172a"), linecolor="#cbd5e1")
    fig_upper.update_yaxes(range=[-6, 114], title="相对能量 / 利潤指数 (0-100)", title_font=dict(size=15, color="#334155"), tickfont=dict(size=15, color="#0f172a"), gridcolor="#e2e8f0", griddash="dash", linecolor="#cbd5e1")
    st.plotly_chart(fig_upper, use_container_width=True)

    lower_x = [r["lower_x"] for r in rows]
    lower_labels = [r["flow_arrow_txt"] for r in rows]
    lower_hover = [
        f"<b>{r['year_num']}年-{r['month_num']:02d}-{r['m_ganzhi']}</b>（-{r['flow_label']}）<br>"
        f"幅度详情: <b>{r['flow_arrow_txt']}</b><br>"
        f"历史依据: {r['flow_src_desc']}<extra></extra>"
        for r in rows
    ]

    fig_lower = go.Figure()
    fig_lower.add_hline(y=0, line_dash="dash", line_color="#2563eb", line_width=1.4)

    for idx_r, r in enumerate(rows):
        amp_v = r["flow_amp_val"]
        is_in = r["flow_is_inflow"]
        col_hex = "#16a34a" if is_in else "#dc2626"
        fig_lower.add_trace(go.Scatter(
            x=[lower_x[idx_r], lower_x[idx_r]],
            y=[0.0, amp_v],
            mode="lines",
            line=dict(color=col_hex, width=4.6),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_lower.add_trace(go.Scatter(
            x=[lower_x[idx_r]],
            y=[amp_v],
            mode="markers+text",
            marker=dict(
                symbol="triangle-up" if is_in else "triangle-down",
                size=20,
                color=col_hex,
                line=dict(color="#ffffff", width=1.4),
            ),
            text=[lower_labels[idx_r]],
            textposition="top center" if is_in else "bottom center",
            textfont=dict(size=14.5, color=col_hex),
            hovertemplate=lower_hover[idx_r],
            showlegend=False,
        ))

    fig_lower.add_vrect(x0=-0.45, x1=0.45, fillcolor="rgba(2, 132, 199, 0.08)", line_width=0)
    fig_lower.add_vrect(x0=0.55, x1=1.45, fillcolor="rgba(250, 204, 21, 0.18)", line_width=0)

    fig_lower.update_layout(
        title=dict(
            text=f"② 下轨：{symbol} 历年季节性时间点资金进出场幅度（▲ 升幅/最高 / ▼ 跌幅/最低）",
            font=dict(size=17.5, color="#0f172a"),
        ),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a"),
        height=405,
        margin=dict(l=12, r=8, t=52, b=105),
        showlegend=False,
    )
    fig_lower.update_xaxes(tickangle=0, tickfont=dict(size=15.5, color="#0f172a"), linecolor="#cbd5e1")
    fig_lower.update_yaxes(range=[-26, 26], title="资金进出场幅度", title_font=dict(size=15, color="#334155"), tickfont=dict(size=15, color="#0f172a"), gridcolor="#e2e8f0", griddash="dash", linecolor="#cbd5e1")
    st.plotly_chart(fig_lower, use_container_width=True)

    above_3d_1d_4exp_html, above_h = build_above_expiration_3d_1d_4exp_html(symbol, spot_price)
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
        base = "background-color: #07193d; font-size: 23px; font-weight: 700;"
        if col in ["CHANGE", "% CHANGE"]:
            color_str = "#4ade80" if val > 0 else ("#f87171" if val < 0 else "#fff")
            return base + " color: " + color_str + ";"
        if col == "RSI (14)":
            bg_col = "#dc2626" if val >= 70 else ("#eab308" if val <= 40 else "#16a34a")
            fg_col = "#000" if val <= 40 else "#fff"
            return "background-color: " + bg_col + "; color: " + fg_col + "; font-size: 23px; font-weight: 800;"
        if col == "COMPANY CODE":
            return base + " color: #60a5fa; font-weight: 900;"
        if col == "EARNINGS":
            return base + " color: #fb923c; font-size: 18px;"
        if col == "SRC":
            c_src = "#4ade80" if val == "NQ" else ("#38bdf8" if val == "YH" else "#f87171")
            return base + " color: " + c_src + "; font-size: 18px;"
        if col == "TODAY PRICE":
            return base + " color: #facc15; font-weight: 800;"
        return base + " color: #fff;"

    fmt = {"TODAY PRICE": "{:.2f}", "YESTERDAY PRICE": "{:.2f}", "CHANGE": "{:+.2f}", "% CHANGE": "{:+.2f}%", "MA20": "{:.2f}", "MA50": "{:.2f}", "MA200": "{:.2f}", "YEARLY HIGH": "{:.2f}", "YEARLY LOW": "{:.2f}", "RSI (14)": "{:.1f}"}
    styled_df = df_watch.style.apply(lambda c: [style_watch(v, c.name) for v in c], axis=0).format(fmt)

    col_cfg = {
        "COMPANY CODE": st.column_config.TextColumn("CODE", width="small"),
        "EARNINGS": st.column_config.TextColumn("财报日", width="small"),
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
    del_sym = b2.selectbox("移除", ["选择要删除的代码..."] + st.session_state.tickers, label_visibility="collapsed")
    if del_sym != "选择要删除的代码...":
        st.session_state.tickers.remove(del_sym)
        sync_watchlist_to_url()
        st.rerun()
    summary_html = "<div style='text-align:right; padding-top:6px; font-size:22px; font-weight:800;'><span style='color:#4ade80;'>▲ " + str(gainers) + " Gainers</span> | <span style='color:#f87171;'>● " + str(losers) + " Losers</span> | Total: " + str(len(df_watch)) + "</div>"
    b3.markdown(summary_html, unsafe_allow_html=True)


if st.session_state.page == "Market Watch":
    render_native_market_watch()


# ==================== PAGE 2: STOCK ANALYSIS ====================
elif st.session_state.page == "Stock Analysis":
    t1, t2, t3, t4 = st.columns([2.0, 2.4, 2.2, 1.2])
    t1.markdown("### Stock Analysis")
    idx = st.session_state.tickers.index(st.session_state.selected_ticker) if st.session_state.selected_ticker in st.session_state.tickers else 0
    chosen = t2.selectbox("标的", st.session_state.tickers, index=idx, label_visibility="collapsed")
    if chosen != st.session_state.selected_ticker:
        select_ticker_with_natal_first(chosen)
        st.rerun()
    if t3.button("OPTIONS INTELLIGENCE V2.0 >", use_container_width=True):
        select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Options Intelligence")
        st.rerun()
    if t4.button("← BACK", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()

    sym = step1_resolve_individual_stock_fundamentals(st.session_state.selected_ticker)["symbol"]
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce)
    cur_price = float(m["price"])

    er_txt = (
        f"📊 下次财报日：{er_info['next_date']}（距今 {er_info['days_until']} 天）"
        if er_info.get("next_date")
        else "📊 财报日：暂无公开日历"
    )
    st.markdown(
        f"<div style='background:#07193d; border:1px solid #fb923c; border-radius:7px; padding:6px 10px; margin-bottom:5px; font-size:17px; font-weight:800; color:#fdba74;'>{er_txt}</div>",
        unsafe_allow_html=True,
    )

    col_c, col_l = st.columns([2.7, 1.0])
    with col_c:
        card_title_html = "<div class='card-header'>" + sym + " — " + m.get('name', sym) + " | Trading 212 Style Candles (" + m.get('src', '') + ")</div>"
        st.markdown(card_title_html, unsafe_allow_html=True)

        active_p = st.session_state.chart_period
        periods = ["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]

        style_overrides = "<style>"
        for p in periods:
            if p == active_p:
                style_overrides += f"div[data-testid='stButton'] > button[kind='secondary']:has(p:contains('{p}')) {{ background: linear-gradient(180deg, #facc15, #eab308) !important; color: #000 !important; border: 1px solid #fef08a !important; font-weight: 900 !important; }}"
        style_overrides += "</style>"
        st.markdown(style_overrides, unsafe_allow_html=True)

        p_cols = st.columns(len(periods) + 1)
        for i, p in enumerate(periods):
            if p_cols[i].button(p, use_container_width=True, key="p_" + p):
                st.session_state.chart_period = p
                st.rerun()

        st.session_state.show_walls = p_cols[-1].toggle("真实期权墙 (Wall)", value=st.session_state.show_walls)

        hdf = fetch_history_df(sym, st.session_state.chart_period, cur_price, refresh_nonce=nonce)

        real_call_wall = None
        real_put_wall = None
        if st.session_state.show_walls and st.session_state.use_live_api:
            _, opt_cdf, opt_pdf = fetch_real_option_chain_for_date(sym, spot=cur_price)
            _, real_call_wall, _, real_put_wall = extract_top3_walls(opt_cdf, opt_pdf, cur_price)

        low_series = hdf["Low"] if "Low" in hdf.columns else hdf["Close"]
        high_series = hdf["High"] if "High" in hdf.columns else hdf["Close"]

        if st.session_state.show_walls:
            if real_call_wall is not None and real_put_wall is not None:
                call_wall_series = pd.Series([float(real_call_wall)] * len(hdf), index=hdf.index)
                put_wall_series = pd.Series([float(real_put_wall)] * len(hdf), index=hdf.index)
                wall_source_tag = "多源真实期权墙"
            else:
                rolling_mid = hdf['Close'].rolling(window=5, min_periods=1).mean()
                call_wall_series = rolling_mid * 1.07
                put_wall_series = rolling_mid * 0.93
                wall_source_tag = "均线±7%参考"
            c_min = min(float(low_series.min()), float(put_wall_series.min()))
            c_max = max(float(high_series.max()), float(call_wall_series.max()))
        else:
            call_wall_series = None
            put_wall_series = None
            wall_source_tag = ""
            c_min = float(low_series.min())
            c_max = float(high_series.max())

        margin = (c_max - c_min) * 0.08 if c_max != c_min else c_min * 0.01
        y_min = c_min - margin
        y_max = c_max + margin

        fig = go.Figure()
        fig.add_trace(go.Candlestick(
            x=hdf["Date"],
            open=hdf["Open"],
            high=high_series,
            low=low_series,
            close=hdf["Close"],
            increasing=dict(line=dict(color="#16a34a", width=1.4), fillcolor="#22c55e"),
            decreasing=dict(line=dict(color="#dc2626", width=1.4), fillcolor="#ef4444"),
            name="股价K线",
            showlegend=False,
        ))

        if hdf is not None and not hdf.empty and "Date" in hdf.columns and er_info.get("dates"):
            h_dates = pd.to_datetime(hdf["Date"]).dt.tz_localize(None)
            h_min_d = h_dates.min().date()
            h_max_d = h_dates.max().date()
            for er_d_str in er_info["dates"]:
                try:
                    er_d = datetime.strptime(er_d_str, "%Y-%m-%d").date()
                except Exception:
                    continue
                if h_min_d <= er_d <= h_max_d:
                    er_dt_obj = datetime(er_d.year, er_d.month, er_d.day)
                    fig.add_vline(x=er_dt_obj, line_dash="dot", line_color="#ea580c", line_width=1.8)
                    fig.add_annotation(
                        x=er_dt_obj,
                        y=y_max,
                        text=f"📊 财报 {er_d.strftime('%m/%d')}",
                        showarrow=False,
                        yanchor="top",
                        bgcolor="#ffedd5",
                        bordercolor="#ea580c",
                        borderwidth=1,
                        font=dict(color="#9a3412", size=13.5),
                    )

        if st.session_state.show_walls and call_wall_series is not None and put_wall_series is not None:
            latest_call_val = float(call_wall_series.iloc[-1])
            latest_put_val = float(put_wall_series.iloc[-1])

            fig.add_trace(go.Scatter(
                x=hdf["Date"], y=call_wall_series, mode='lines',
                name=f"CALL Wall: ${latest_call_val:.2f}",
                line=dict(color='#16a34a', width=1.8, dash='dash')
            ))
            fig.add_annotation(
                x=hdf["Date"].iloc[-1], y=latest_call_val,
                text=f" 🟢 CALL Wall ({wall_source_tag}): ${latest_call_val:.2f} ",
                showarrow=False, xanchor="left", yanchor="middle",
                font=dict(color="#16a34a", size=15.5, family="sans-serif")
            )

            fig.add_trace(go.Scatter(
                x=hdf["Date"], y=put_wall_series, mode='lines',
                name=f"PUT Wall: ${latest_put_val:.2f}",
                line=dict(color='#dc2626', width=1.8, dash='dash'),
                fill='tonexty', fillcolor='rgba(0, 157, 224, 0.04)'
            ))
            fig.add_annotation(
                x=hdf["Date"].iloc[-1], y=latest_put_val,
                text=f" 🔴 PUT Wall ({wall_source_tag}): ${latest_put_val:.2f} ",
                showarrow=False, xanchor="left", yanchor="middle",
                font=dict(color="#dc2626", size=15.5, family="sans-serif")
            )

        fig.add_hline(
            y=cur_price,
            line_dash="solid",
            line_color="#009de0",
            line_width=1.4,
            annotation_text=f" {cur_price:.2f} ",
            annotation_position="right",
            annotation_font=dict(color="#ffffff", size=18),
            annotation_bgcolor="#009de0"
        )

        fig.update_layout(
            template="plotly_white", paper_bgcolor="#fff", plot_bgcolor="#fff",
            xaxis_rangeslider_visible=False, height=460,
            font=dict(size=19, color="#1e293b"),
            margin=dict(l=8, r=195, t=10, b=10), showlegend=False
        )
        fig.update_yaxes(side="right", gridcolor="#e2e8f0", griddash="dash", range=[y_min, y_max])
        st.plotly_chart(fig, use_container_width=True)

    with col_l:
        st.markdown("<div class='card-header'>PRICE LEVEL LADDER</div>", unsafe_allow_html=True)
        rows_html = ""
        for pct in [20, 15, 12, 10, 8, 6, 0, -6, -8, -10, -12, -15, -18, -20]:
            lbl = "CURRENT" if pct == 0 else (("+" + str(pct)) if pct > 0 else str(pct)) + "%"
            tp = round(cur_price * (1 + pct / 100.0), 2)
            bg = "#eab308" if pct == 0 else "#07193d"
            fg = "#000" if pct == 0 else "#ffffff"
            fw = "900" if pct == 0 else "700"
            rows_html += "<tr style='background:" + bg + ";border-bottom:1px solid #1e3a8a;'><td style='padding:9px 8px;color:" + fg + ";font-weight:" + fw + ";font-size:17px;'>" + lbl + "</td><td style='padding:9px 8px;color:" + fg + ";font-weight:" + fw + ";font-size:17px;text-align:right;'>" + f"{tp:.2f}" + "</td></tr>"

        html_box = "<div style='background:#061430;border:1px solid #2563eb;border-radius:8px;height:550px;overflow-y:auto;padding:3px;width:100%;'><table style='width:100%;border-collapse:collapse;font-family:sans-serif;'><thead><tr style='border-bottom:2px solid #1e3a8a;color:#93c5fd;font-size:17px;position:sticky;top:0;background:#061430;'><th style='padding:8px 8px;text-align:left;'>LEVEL</th><th style='padding:8px 8px;text-align:right;'>TARGET PRICE</th></tr></thead><tbody>" + rows_html + "</tbody></table></div>"
        st.components.v1.html(html_box, height=568)

    prev_val = float(m["prev"])
    chg = round(cur_price - prev_val, 2)
    pct_c = round((chg / prev_val) * 100, 2) if prev_val else 0.0
    cc = "#4ade80" if chg >= 0 else "#f87171"
    k1, k2, k3, k4, k5, k6 = st.columns(6)

    k1.markdown("<div class='metric-box'><div class='metric-label'>Current Price</div><div class='metric-val'>" + f"{cur_price:.2f}" + " <span style='font-size:22px;color:" + cc + ";'>(" + f"{pct_c:+.2f}" + "%)</span></div></div>", unsafe_allow_html=True)
    k2.markdown("<div class='metric-box'><div class='metric-label'>52W High</div><div class='metric-val'>" + f"{float(m.get('high52', cur_price)):.2f}" + "</div></div>", unsafe_allow_html=True)
    k3.markdown("<div class='metric-box'><div class='metric-label'>52W Low</div><div class='metric-val'>" + f"{float(m.get('low52', cur_price)):.2f}" + "</div></div>", unsafe_allow_html=True)
    k4.markdown("<div class='metric-box'><div class='metric-label'>Market Cap</div><div class='metric-val'>" + str(m.get('mcap', 'N/A')) + "</div></div>", unsafe_allow_html=True)
    k5.markdown("<div class='metric-box'><div class='metric-label'>P/E / EPS</div><div class='metric-val'>" + (str(m.get('pe', 'N/A')) if m.get('pe') else 'N/A') + " / " + str(m.get('eps', 'N/A')) + "</div></div>", unsafe_allow_html=True)
    k6.markdown("<div class='metric-box'><div class='metric-label'>RSI (14)</div><div class='metric-val' style='color:#38bdf8;'>" + f"{float(m.get('rsi', 50.0)):.1f}" + "</div></div>", unsafe_allow_html=True)


# ==================== PAGE 3: OPTIONS INTELLIGENCE ====================
elif st.session_state.page == "Options Intelligence":
    o1, o2, o3, o4 = st.columns([2.3, 2.1, 1.5, 1.5])
    o1.markdown("### CAPITAL QUANT — OPTIONS INTELLIGENCE V2.0")
    idx = st.session_state.tickers.index(st.session_state.selected_ticker) if st.session_state.selected_ticker in st.session_state.tickers else 0
    chosen_o = o2.selectbox("期权标的", st.session_state.tickers, index=idx, label_visibility="collapsed")
    if chosen_o != st.session_state.selected_ticker:
        select_ticker_with_natal_first(chosen_o)
        st.rerun()
    if o3.button("← Stock Analysis", use_container_width=True):
        select_ticker_with_natal_first(st.session_state.selected_ticker, target_page="Stock Analysis")
        st.rerun()
    if o4.button("Market Watch", use_container_width=True):
        st.session_state.page = "Market Watch"
        st.rerun()

    sym = step1_resolve_individual_stock_fundamentals(st.session_state.selected_ticker)["symbol"]
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    m_opt = fetch_stock_metrics(sym, live=st.session_state.use_live_api, refresh_nonce=nonce)
    spot = float(m_opt["price"])
    prev_spot_val = float(m_opt.get("prev", spot))
    _, cdf, pdf = fetch_real_option_chain_for_date(sym, spot=spot)

    render_12m_cycle_block_above_options(sym, m_data=m_opt, cdf=cdf, pdf=pdf, spot_price=spot, prev_spot=prev_spot_val)

    matrix_html, matrix_h = build_custom_option_matrix_html(sym, spot)
    st.components.v1.html(matrix_html, height=matrix_h, scrolling=False)

    st.markdown("<div class='module-container' style='background:#ffffff; border-color:#2563eb; color:#0f172a;'>", unsafe_allow_html=True)
    hdr_c1, hdr_c2 = st.columns([4.5, 1.5])
    hdr_c1.markdown("<div class='card-header' style='color:#0f172a; border-bottom-color:#cbd5e1;'>📊 多源期权库真实核心行权价明细 (Call vs Put 权利金与未平仓对比 | 现价 ±30% 波段全覆盖)</div>", unsafe_allow_html=True)
    st.session_state.show_all_strikes = hdr_c2.toggle("显示全链所有行权价", value=st.session_state.show_all_strikes)

    has_real_chain = _is_valid_chain_pair(cdf, pdf)
    if has_real_chain:
        cdf_unique = cdf.sort_values("openInterest", ascending=False).drop_duplicates(subset=["strike"]).copy()
        pdf_unique = pdf.sort_values("openInterest", ascending=False).drop_duplicates(subset=["strike"]).copy()
        coi = safe_col_sum(cdf_unique, "openInterest")
        poi = safe_col_sum(pdf_unique, "openInterest")
        cvol = safe_col_sum(cdf_unique, "volume")
        pvol = safe_col_sum(pdf_unique, "volume")
        pcr = round(poi / coi, 2) if coi > 0 else 0.0
    else:
        cdf_unique, pdf_unique = pd.DataFrame(), pd.DataFrame()
        coi, poi, cvol, pvol, pcr = 0, 0, 0, 0, 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.markdown("<div class='metric-box' style='background:#ffffff; border-color:#cbd5e1;'><div class='metric-label' style='color:#334155;'>Call / Put Volume</div><div class='metric-val' style='color:#0f172a;'>" + (f"{cvol:,} / {pvol:,}" if has_real_chain else "N/A") + "</div></div>", unsafe_allow_html=True)
    m2.markdown("<div class='metric-box' style='background:#ffffff; border-color:#cbd5e1;'><div class='metric-label' style='color:#334155;'>Put / Call OI Ratio</div><div class='metric-val' style='color:#b45309;'>" + (f"{pcr:.2f}" if (has_real_chain and coi > 0) else "N/A") + "</div></div>", unsafe_allow_html=True)
    m3.markdown("<div class='metric-box' style='background:#ffffff; border-color:#cbd5e1;'><div class='metric-label' style='color:#334155;'>Spot Price (现价)</div><div class='metric-val' style='color:#0284c7;'>" + f"${spot:.2f}" + "</div></div>", unsafe_allow_html=True)
    m4.markdown("<div class='metric-box' style='background:#ffffff; border-color:#cbd5e1;'><div class='metric-label' style='color:#334155;'>数据来源状态</div><div class='metric-val' style='color:#16a34a;'>" + ("多源链已接入" if has_real_chain else "待期权链返回") + "</div></div>", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    if has_real_chain:
        cf = cdf_unique.set_index("strike")
        pf = pdf_unique.set_index("strike")
        common_strikes = sorted(list(set(cf.index).intersection(set(pf.index))))

        if st.session_state.show_all_strikes:
            strikes = common_strikes
        else:
            band_strikes = [k for k in common_strikes if spot * 0.70 <= k <= spot * 1.30]
            if not band_strikes:
                band_strikes = common_strikes
            if len(band_strikes) > 45:
                scored = sorted(
                    band_strikes,
                    key=lambda k: int(cf.loc[k].get("openInterest", 0)) + int(pf.loc[k].get("openInterest", 0)),
                    reverse=True
                )
                strikes = sorted(scored[:45])
            else:
                strikes = band_strikes

        s_rows = []
        for k in strikes:
            cr = cf.loc[k]
            pr = pf.loc[k]
            s_rows.append({
                "CALL OI": f"{int(cr.get('openInterest', 0)):,}",
                "CALL 权利金": f"${float(cr.get('lastPrice', 0.0)):.2f}",
                "STRIKE 行权价": f"${float(k):.2f}",
                "PUT 权利金": f"${float(pr.get('lastPrice', 0.0)):.2f}",
                "PUT OI": f"{int(pr.get('openInterest', 0)):,}"
            })
        if s_rows:
            dfs = pd.DataFrame(s_rows)
            st.markdown("""
            <style>
                table.table-dark-ui { width: 100%; background-color: #ffffff !important; color: #0f172a !important; border-collapse: collapse; font-family: sans-serif; border-radius: 6px; overflow: hidden; }
                table.table-dark-ui th { background-color: #f1f5f9 !important; color: #0f172a !important; font-weight: 900; padding: 11px 14px; border-bottom: 2px solid #2563eb; text-align: center; font-size: 21px; }
                table.table-dark-ui td { background-color: #ffffff !important; color: #0f172a !important; padding: 10px 14px; border-bottom: 1px solid #cbd5e1; font-size: 21px; font-weight: 800; text-align: center; }
                table.table-dark-ui tr:hover td { background-color: #f8fafc !important; }
            </style>
            """, unsafe_allow_html=True)
            st.markdown(dfs.to_html(index=False, classes="table-dark-ui"), unsafe_allow_html=True)
        else:
            st.info("期权库当前未返回匹配行权价明细，未使用预设模拟价格。")
    else:
        st.info("当前暂未返回真实期权链数据（未启用任何预设模拟价格）。")
    st.markdown("</div>", unsafe_allow_html=True)
