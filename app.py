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
    .block-container { padding: 0.25rem 0.75rem 0.6rem 0.75rem !important; max-width: 100% !important; }
    html, body, [class*="css"] { font-size: 18px !important; }
    .stApp { background: radial-gradient(circle at top center, #0a2558 0%, #040d21 65%, #020712 100%) !important; color: #fff !important; }
    header, footer, #MainMenu {visibility: hidden;}
    div[data-testid="stVerticalBlock"] > div { gap: 0.35rem !important; }
    .top-bar { background: linear-gradient(90deg, #061533, #0c275e, #061533); border: 1px solid #2563eb; border-radius: 8px; padding: 7px 14px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
    .brand-title { font-size: 25px !important; font-weight: 800; color: #fff; }
    .live-badge { color: #4ade80; font-weight: 700; font-size: 16px !important; }
    .card-header { font-size: 18px !important; font-weight: 800; color: #93c5fd; border-bottom: 1px solid #1e3a8a; padding-bottom: 3px; margin-bottom: 5px; text-transform: uppercase; }
    .module-container { background: rgba(6, 20, 48, 0.85); border: 1px solid #2563eb; border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; box-shadow: 0 3px 10px rgba(0,0,0,0.25); }
    div.stButton > button { background: linear-gradient(180deg, #2563eb, #1d4ed8) !important; color: #fff !important; border: 1px solid #60a5fa !important; border-radius: 6px !important; font-size: 18px !important; font-weight: 700 !important; padding: 5px 10px !important; }
    .stTextInput input, div[data-baseweb="select"] > div { background-color: #07193d !important; color: #fff !important; border: 1px solid #3b82f6 !important; font-size: 18px !important; }
    div[data-testid="stDataFrame"] { border: 1px solid #2563eb !important; border-radius: 8px !important; background-color: #ffffff !important; }
    .metric-box { background: #061430; border: 1px solid #2563eb; border-radius: 8px; padding: 9px 12px; text-align: center; }
    .metric-label { font-size: 15px !important; color: #93c5fd; margin-bottom: 2px; font-weight: 700; }
    .metric-val { font-size: 25px !important; font-weight: 900; color: #fff; }
</style>
""", unsafe_allow_html=True)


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

if "scale_to_walls" not in st.session_state:
    st.session_state["scale_to_walls"] = False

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
) -> tuple[dict[str, dict[str, dict[str, int]]], str]:
    clean_sym = str(symbol or "").upper().strip()
    today_str = datetime.today().strftime("%Y-%m-%d")

    disk_snaps = _load_oi_snapshots()
    matrix_root = disk_snaps.setdefault("_matrix_exp_oi_history", {})
    sym_days: dict[str, Any] = dict(matrix_root.get(clean_sym, {}))

    mem_root = st.session_state.setdefault("_matrix_exp_oi_mem", {})
    mem_days: dict[str, Any] = dict(mem_root.get(clean_sym, {}))
    for k_d, v_d in mem_days.items():
        if k_d not in sym_days:
            sym_days[k_d] = v_d

    prev_dates = sorted([d for d in sym_days.keys() if d < today_str])
    prev_date_str = prev_dates[-1] if prev_dates else ""
    prev_day_map: dict[str, dict[str, dict[str, int]]] = (
        sym_days.get(prev_date_str, {}) if prev_date_str else {}
    )

    if today_exp_strikes:
        sym_days[today_str] = today_exp_strikes
        keep_dates = sorted(sym_days.keys())[-10:]
        trimmed = {d: sym_days[d] for d in keep_dates}
        matrix_root[clean_sym] = trimmed
        mem_root[clean_sym] = trimmed
        _save_oi_snapshots(disk_snaps)

    return prev_day_map, prev_date_str


def _record_10d_wall_oi_snapshot(
    symbol: str,
    d_key: str,
    call_strike: float | None,
    call_oi: int,
    put_strike: float | None,
    put_oi: int,
    spot: float,
    strike_oi_map: dict[float, dict[str, int]] | None = None,
) -> list[dict[str, Any]]:
    clean_sym = str(symbol or "").upper().strip()
    today_str = datetime.today().strftime("%Y-%m-%d")

    disk_snaps = _load_oi_snapshots()
    hist_root = disk_snaps.setdefault("_10d_wall_history", {})
    sym_hist: list[dict[str, Any]] = list(hist_root.get(clean_sym, []))

    mem_hist_root = st.session_state.setdefault("_10d_wall_history_mem", {})
    mem_hist: list[dict[str, Any]] = list(mem_hist_root.get(clean_sym, []))

    merged_by_date: dict[str, dict[str, Any]] = {}
    for item in sym_hist + mem_hist:
        dt_k = str(item.get("date", "")).strip()
        if dt_k:
            merged_by_date[dt_k] = item

    strikes_serializable: dict[str, dict[str, int]] = {}
    if strike_oi_map:
        for k_f, pair_d in strike_oi_map.items():
            strikes_serializable[f"{float(k_f):g}"] = {
                "c": int(pair_d.get("c", 0)),
                "p": int(pair_d.get("p", 0)),
            }

    cur_rec = {
        "date": today_str,
        "exp_key": d_key,
        "spot": round(float(spot), 2),
        "call_strike": float(call_strike) if call_strike is not None else None,
        "call_oi": int(call_oi),
        "put_strike": float(put_strike) if put_strike is not None else None,
        "put_oi": int(put_oi),
        "strikes": strikes_serializable,
        "updated_at": datetime.now().strftime("%H:%M:%S"),
    }
    merged_by_date[today_str] = cur_rec

    cutoff_date = (datetime.today().date() - timedelta(days=9)).strftime("%Y-%m-%d")
    valid_dates = sorted([k for k in merged_by_date.keys() if k >= cutoff_date])[-10:]
    trimmed_list = [merged_by_date[k] for k in valid_dates]

    hist_root[clean_sym] = trimmed_list
    mem_hist_root[clean_sym] = trimmed_list
    _save_oi_snapshots(disk_snaps)
    return trimmed_list


def _ts_or_str_to_ymd(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, (int, float)) and val > 0:
        try:
            ts = float(val) / 1000.0 if float(val) > 1e12 else float(val)
            dt_obj = datetime.utcfromtimestamp(ts)
            if 1800 <= dt_obj.year <= datetime.today().year:
                return dt_obj.strftime("%Y-%m-%d")
        except Exception:
            return None
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return None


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
    s = str(val).replace("$", "").replace(",", "").replace("%", "").replace("+", "").strip()
    if s in ("", "--", "N/A", "None", "null"):
        return None
    try:
        return float(s)
    except Exception:
        return None


# ==================== 1. STOCK & ANALYSIS ENGINE (LOCKED TO NASDAQ + T212 OHLC) ====================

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
                o_val = _parse_float_clean(row.get("open"))
                c_val = _parse_float_clean(row.get("close"))
                h_val = _parse_float_clean(row.get("high"))
                l_val = _parse_float_clean(row.get("low"))
                d_str = str(row.get("date", "")).strip()
                if c_val is not None and d_str:
                    try:
                        dt_parsed = datetime.strptime(d_str, "%m/%d/%Y")
                        c_f = float(c_val)
                        o_f = float(o_val) if o_val is not None else c_f
                        h_f = max(float(h_val) if h_val is not None else c_f, o_f, c_f)
                        l_f = min(float(l_val) if l_val is not None else c_f, o_f, c_f)
                        records.append({
                            "Date": dt_parsed,
                            "Open": o_f,
                            "High": h_f,
                            "Low": l_f,
                            "Close": c_f,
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


def _ensure_ohlc_columns(df_in: pd.DataFrame, fallback_price: float) -> pd.DataFrame:
    if df_in is None or df_in.empty:
        return pd.DataFrame(columns=["Date", "Open", "High", "Low", "Close"])
    out = df_in.copy()
    out["Close"] = pd.to_numeric(out["Close"], errors="coerce")
    out = out.dropna(subset=["Date", "Close"]).sort_values("Date").reset_index(drop=True)
    if out.empty:
        return pd.DataFrame(columns=["Date", "Open", "High", "Low", "Close"])

    prev_close_s = out["Close"].shift(1).fillna(out["Close"].iloc[0])
    if "Open" not in out.columns:
        out["Open"] = prev_close_s
    else:
        out["Open"] = pd.to_numeric(out["Open"], errors="coerce").fillna(prev_close_s)

    if "High" not in out.columns:
        out["High"] = out[["Open", "Close"]].max(axis=1)
    else:
        out["High"] = pd.to_numeric(out["High"], errors="coerce").fillna(out[["Open", "Close"]].max(axis=1))
        out["High"] = np.maximum(out["High"], out[["Open", "Close"]].max(axis=1))

    if "Low" not in out.columns:
        out["Low"] = out[["Open", "Close"]].min(axis=1)
    else:
        out["Low"] = pd.to_numeric(out["Low"], errors="coerce").fillna(out[["Open", "Close"]].min(axis=1))
        out["Low"] = np.minimum(out["Low"], out[["Open", "Close"]].min(axis=1))

    if fallback_price and fallback_price > 0:
        last_c = float(out["Close"].iloc[-1])
        if round(last_c, 2) != round(float(fallback_price), 2):
            last_dt = pd.to_datetime(out["Date"].iloc[-1])
            next_dt = last_dt + timedelta(days=1) if last_dt.hour == 0 else last_dt + timedelta(minutes=5)
            fp = float(fallback_price)
            out = pd.concat([
                out,
                pd.DataFrame([{
                    "Date": next_dt,
                    "Open": last_c,
                    "High": max(last_c, fp),
                    "Low": min(last_c, fp),
                    "Close": fp,
                }])
            ], ignore_index=True)

    return out[["Date", "Open", "High", "Low", "Close"]]


@st.cache_data(ttl=45, show_spinner=False)
def fetch_history_df(symbol, period_str, current_price, refresh_nonce: int = 0):
    _ = refresh_nonce
    pmap = {"1日": "1d", "1星期": "5d", "1个月": "1mo", "3个月": "3mo", "6个月": "6mo", "1年": "1y", "全部": "max"}
    yfp = pmap.get(period_str, "6mo")
    days_back = {"1d": 5, "5d": 10, "1mo": 32, "3mo": 95, "6mo": 185, "1y": 365, "max": 1825}.get(yfp, 185)

    # 1日 / 1星期 优先用分钟/小时级 OHLC K 线还原 Trading 212 盘中/周内蜡烛细节
    if HAS_YF and yfp in ("1d", "5d"):
        try:
            tk = yf.Ticker(symbol)
            interval_str = "5m" if yfp == "1d" else "1h"
            hist = tk.history(period=yfp, interval=interval_str)
            if hist is not None and not hist.empty and "Close" in hist.columns:
                df_h = hist[[c for c in ["Open", "High", "Low", "Close"] if c in hist.columns]].dropna(subset=["Close"]).reset_index()
                dt_col = df_h.columns[0]
                df_h = df_h.rename(columns={dt_col: "Date"})
                df_h["Date"] = pd.to_datetime(df_h["Date"]).dt.tz_localize(None)
                res_df = _ensure_ohlc_columns(df_h, float(current_price or 0))
                if not res_df.empty:
                    return res_df
        except Exception:
            pass

    if yfp != "1d" and "." not in symbol:
        nq_df = _query_nasdaq_stock_candles(symbol, days_back=days_back)
        if not nq_df.empty:
            res_df = _ensure_ohlc_columns(nq_df, float(current_price or 0))
            if not res_df.empty:
                return res_df

    if HAS_YF:
        try:
            tk = yf.Ticker(symbol)
            interval_str = "5m" if yfp == "1d" else "1d"
            hist = tk.history(period=yfp, interval=interval_str)
            if hist is not None and not hist.empty and "Close" in hist.columns:
                df_h = hist[[c for c in ["Open", "High", "Low", "Close"] if c in hist.columns]].dropna(subset=["Close"]).reset_index()
                dt_col = df_h.columns[0]
                df_h = df_h.rename(columns={dt_col: "Date"})
                df_h["Date"] = pd.to_datetime(df_h["Date"]).dt.tz_localize(None)
                res_df = _ensure_ohlc_columns(df_h, float(current_price or 0))
                if not res_df.empty:
                    return res_df
        except Exception:
            pass

    ndays = {"1d": 24, "5d": 35, "1mo": 21, "3mo": 63, "6mo": 120}.get(yfp, 250)
    np.random.seed(abs(hash(symbol + period_str)) % 10000)
    freq_str = "15min" if yfp == "1d" else ("1h" if yfp == "5d" else "B")
    dates = pd.date_range(end=datetime.today(), periods=ndays, freq=freq_str)
    base_p = float(current_price or 150.0)
    rets = np.random.normal(0.0005, 0.012, size=len(dates))
    closes = base_p * np.exp(np.cumsum(rets))
    closes = closes * (base_p / closes[-1])
    opens = np.concatenate([[closes[0] * 0.998], closes[:-1]])
    highs = np.maximum(opens, closes) * (1.0 + np.abs(np.random.normal(0.003, 0.002, size=len(dates))))
    lows = np.minimum(opens, closes) * (1.0 - np.abs(np.random.normal(0.003, 0.002, size=len(dates))))
    return pd.DataFrame({"Date": dates, "Open": opens, "High": highs, "Low": lows, "Close": closes})


def _build_t212_candlestick_fig(
    symbol: str,
    period_str: str,
    hdf: pd.DataFrame,
    current_price: float,
    call_wall_series: pd.Series | None = None,
    put_wall_series: pd.Series | None = None,
    wall_source_tag: str = "",
    scale_to_walls: bool = False,
) -> go.Figure:
    """严格还原 Trading 212 走势图表格式（红绿 K 线 + 右侧纵轴 + 蓝色现价线与标牌 + 可选期权墙）。"""
    df_c = _ensure_ohlc_columns(hdf, float(current_price or 0))
    if df_c.empty:
        cp = float(current_price or 100.0)
        df_c = pd.DataFrame([{
            "Date": datetime.today(),
            "Open": cp,
            "High": cp * 1.002,
            "Low": cp * 0.998,
            "Close": cp,
        }])

    is_uk_ticker = str(symbol).upper().strip().endswith(".L")
    is_intraday = period_str in ("1日", "1星期")

    rangebreaks: list[dict[str, Any]] = [dict(bounds=["sat", "mon"])]
    if is_intraday:
        # 剔除休市时段空白，让分时/小时 K 线像 Trading 212 一样紧凑
        if is_uk_ticker:
            rangebreaks.append(dict(bounds=[16.5, 8.0], pattern="hour"))
        else:
            rangebreaks.append(dict(bounds=[16.0, 9.5], pattern="hour"))

    fig = go.Figure()

    # Trading 212 经典红绿 K 线（#00B06B 绿涨 / #FF4D4F 红跌）
    fig.add_trace(
        go.Candlestick(
            x=df_c["Date"],
            open=df_c["Open"],
            high=df_c["High"],
            low=df_c["Low"],
            close=df_c["Close"],
            increasing=dict(line=dict(color="#00B06B", width=1.1), fillcolor="#00B06B"),
            decreasing=dict(line=dict(color="#FF4D4F", width=1.1), fillcolor="#FF4D4F"),
            whiskerwidth=0.45,
            name=symbol,
            showlegend=False,
        )
    )

    c_min = float(df_c["Low"].min())
    c_max = float(df_c["High"].max())

    if call_wall_series is not None and put_wall_series is not None and len(call_wall_series) > 0 and len(put_wall_series) > 0:
        latest_call_val = float(call_wall_series.iloc[-1])
        latest_put_val = float(put_wall_series.iloc[-1])
        last_dt = df_c["Date"].iloc[-1]

        fig.add_trace(
            go.Scatter(
                x=df_c["Date"],
                y=call_wall_series,
                mode="lines",
                name=f"CALL Wall: {latest_call_val:.2f}",
                line=dict(color="#00B06B", width=1.4, dash="dot"),
                showlegend=False,
            )
        )
        fig.add_annotation(
            x=last_dt,
            y=latest_call_val,
            text=f" CALL Wall ({wall_source_tag}): {latest_call_val:.2f} ",
            showarrow=False,
            xanchor="left",
            yanchor="middle",
            font=dict(color="#00B06B", size=11.5, family="sans-serif"),
        )

        fig.add_trace(
            go.Scatter(
                x=df_c["Date"],
                y=put_wall_series,
                mode="lines",
                name=f"PUT Wall: {latest_put_val:.2f}",
                line=dict(color="#FF4D4F", width=1.4, dash="dot"),
                showlegend=False,
            )
        )
        fig.add_annotation(
            x=last_dt,
            y=latest_put_val,
            text=f" PUT Wall ({wall_source_tag}): {latest_put_val:.2f} ",
            showarrow=False,
            xanchor="left",
            yanchor="middle",
            font=dict(color="#FF4D4F", size=11.5, family="sans-serif"),
        )

        if scale_to_walls:
            c_min = min(c_min, float(put_wall_series.min()))
            c_max = max(c_max, float(call_wall_series.max()))

    # Trading 212 标志性蓝色现价贯穿线 + 右侧高亮价格框
    fig.add_hline(
        y=current_price,
        line_color="#00A6EB",
        line_width=1.2,
    )
    fig.add_annotation(
        x=1.0,
        y=current_price,
        xref="paper",
        yref="y",
        text=f"<b>{current_price:.2f}</b>",
        showarrow=False,
        xanchor="left",
        yanchor="middle",
        bgcolor="#00A6EB",
        font=dict(color="#ffffff", size=11.5, family="sans-serif"),
        borderpad=3,
    )

    span = (c_max - c_min) if c_max != c_min else max(abs(current_price) * 0.015, 0.5)
    pad = span * 0.12
    y_min = c_min - pad
    y_max = c_max + pad
    right_margin = 165 if (call_wall_series is not None and put_wall_series is not None) else 72

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        xaxis_rangeslider_visible=False,
        height=390,
        font=dict(size=12, color="#9CA3AF", family="sans-serif"),
        margin=dict(l=8, r=right_margin, t=10, b=10),
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(
        showgrid=False,
        showticklabels=not is_intraday,
        tickfont=dict(size=10.5, color="#9CA3AF"),
        linecolor="#F3F4F6",
        rangebreaks=rangebreaks,
    )
    fig.update_yaxes(
        side="right",
        showgrid=True,
        gridcolor="#F3F4F6",
        tickfont=dict(size=10.5, color="#9CA3AF"),
        zeroline=False,
        range=[y_min, y_max],
    )
    return fig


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
            ])[:12]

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
            ])[:12]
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
        target_exps = (future_exps if future_exps else sorted(set(raw_exps)))[:10]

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
    nq_days, nq_map, _ = ([], {}, "") if len(cboe_map) >= 6 else _query_nasdaq_option_bundle(symbol, refresh_nonce=nonce)
    yh_days, yh_map, yh_msg = ([], {}, "") if (len(cboe_map) + len(nq_map)) >= 6 else _query_yahoo_yfinance_bundle(symbol, refresh_nonce=nonce)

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


def _build_company_real_day_keys(real_day_keys: list[str], base_dt: datetime, max_cols: int = 8) -> list[str]:
    today_date = base_dt.date()
    unique_sorted = sorted({d for d in (real_day_keys or []) if d})
    active_or_future = [
        d for d in unique_sorted
        if datetime.strptime(d, "%Y-%m-%d").date() >= today_date
    ]
    chosen = active_or_future if active_or_future else unique_sorted
    return chosen[:max_cols]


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


def pull_and_filter_real_expirations_locally(symbol: str, spot: float, max_cols: int = 8) -> tuple[list[dict[str, Any]], bool, int, str, str, dict[str, Any], str]:
    today = datetime.today()
    all_days, combined_by_day, live_count, status_msg, cache_time = _collect_multi_source_options(symbol)
    chosen_days = _build_company_real_day_keys(all_days, today, max_cols=max_cols)
    agg_walls = compute_aggregate_real_walls(combined_by_day, spot)

    today_exp_strikes: dict[str, dict[str, dict[str, int]]] = {}
    for d_key in chosen_days:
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

    prev_day_map, prev_date_str = _record_and_get_prev_day_matrix_oi(symbol, today_exp_strikes)

    cols_data = []
    has_any_real_data = False

    for d_key in chosen_days:
        dt = datetime.strptime(d_key, "%Y-%m-%d")
        delta_days = (dt.date() - today.date()).days
        is_today = (delta_days == 0)

        if delta_days == 0:
            tag = "今天到期"
        elif delta_days < 0:
            tag = f"{abs(delta_days)}天前"
        else:
            tag = f"+{delta_days}天到期"

        rec = combined_by_day.get(d_key, {})
        col_cdf = rec.get("cdf", pd.DataFrame())
        col_pdf = rec.get("pdf", pd.DataFrame())
        has_chain = _is_valid_chain_pair(col_cdf, col_pdf)
        if has_chain:
            has_any_real_data = True

        prev_exp_rec = prev_day_map.get(d_key, {}) if prev_day_map else {}
        prev_c_dict: dict[str, int] = prev_exp_rec.get("c", {}) if isinstance(prev_exp_rec, dict) else {}
        prev_p_dict: dict[str, int] = prev_exp_rec.get("p", {}) if isinstance(prev_exp_rec, dict) else {}

        if is_today and not has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = [], None, [], None
            raw_mp = None
            call_wall_px_label = "—"
            put_wall_px_label = "—"
            c_top_with_diff: list[tuple[float, int, int | None]] = []
            p_bot_with_diff: list[tuple[float, int, int | None]] = []
        elif has_chain:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = extract_top3_walls(col_cdf, col_pdf, spot, delta_days=max(0, delta_days))
            raw_mp = (
                round((spot * 0.55 + call_wall_val * 0.25 + put_wall_val * 0.20), 2)
                if (call_wall_val is not None and put_wall_val is not None)
                else None
            )
            call_wall_px_label = f"Call {call_wall_val:g}" if call_wall_val is not None else "—"
            put_wall_px_label = f"Put {put_wall_val:g}" if put_wall_val is not None else "—"

            c_top_with_diff = []
            for k_val, cur_oi in c_top_list:
                k_str = f"{float(k_val):g}"
                if prev_c_dict and k_str in prev_c_dict:
                    diff_val: int | None = int(cur_oi) - int(prev_c_dict[k_str])
                else:
                    diff_val = None
                c_top_with_diff.append((float(k_val), int(cur_oi), diff_val))

            p_bot_with_diff = []
            for k_val, cur_oi in p_bot_list:
                k_str = f"{float(k_val):g}"
                if prev_p_dict and k_str in prev_p_dict:
                    diff_val = int(cur_oi) - int(prev_p_dict[k_str])
                else:
                    diff_val = None
                p_bot_with_diff.append((float(k_val), int(cur_oi), diff_val))
        else:
            c_top_list, call_wall_val, p_bot_list, put_wall_val = [], None, [], None
            raw_mp = None
            call_wall_px_label = "—"
            put_wall_px_label = "—"
            c_top_with_diff = []
            p_bot_with_diff = []

        cols_data.append({
            "day_key": d_key,
            "date": dt,
            "date_str": dt.strftime("%d/%m"),
            "tag": tag,
            "exp_label": tag,
            "call_wall_px_label": call_wall_px_label,
            "put_wall_px_label": put_wall_px_label,
            "is_today": is_today,
            "delta": delta_days,
            "has_chain": has_chain,
            "c_top": c_top_with_diff,
            "p_bot": p_bot_with_diff,
            "call_wall": call_wall_val,
            "max_pain": raw_mp,
            "spot": spot,
            "put_wall": put_wall_val,
        })

    return cols_data, has_any_real_data, live_count, status_msg, cache_time, agg_walls, prev_date_str


def _style_wall_count_cell(cur_val: int, ref_val: int | None, is_baseline_col: bool = False) -> tuple[str, str]:
    if is_baseline_col:
        return "#0f172a", "#fef08a"
    if ref_val is None or ref_val <= 0:
        return "#0f172a", "#fef9c3"
    diff = cur_val - ref_val
    pct = (diff / ref_val) * 100.0
    if abs(pct) < 0.5 or diff == 0:
        return "#ca8a04", "#fef9c3"
    if diff > 0:
        return "#15803d", "#dcfce7"
    return "#b91c1c", "#fee2e2"


def build_handwritten_style_oi_table_html(symbol: str, spot: float, prev_spot: float | None = None) -> str:
    _ = prev_spot
    clean_sym = str(symbol or "").upper().strip()
    today = datetime.today()
    today_date = today.date()

    past_10_dates: list[str] = [
        (today_date - timedelta(days=9 - i)).strftime("%Y-%m-%d")
        for i in range(10)
    ]

    all_days, combined_by_day, _, status_msg, cache_time = _collect_multi_source_options(clean_sym)
    nearest_exp_key = all_days[0] if all_days else today_date.strftime("%Y-%m-%d")
    nearest_rec = combined_by_day.get(nearest_exp_key, {})
    first_cdf = nearest_rec.get("cdf", pd.DataFrame())
    first_pdf = nearest_rec.get("pdf", pd.DataFrame())

    c_oi_today: dict[float, int] = {}
    if first_cdf is not None and not first_cdf.empty and "strike" in first_cdf.columns:
        for _, r in first_cdf.iterrows():
            c_oi_today[float(r["strike"])] = int(_parse_float_clean(r.get("openInterest")) or 0)

    p_oi_today: dict[float, int] = {}
    if first_pdf is not None and not first_pdf.empty and "strike" in first_pdf.columns:
        for _, r in first_pdf.iterrows():
            p_oi_today[float(r["strike"])] = int(_parse_float_clean(r.get("openInterest")) or 0)

    c_top_list, main_call_wall, p_bot_list, main_put_wall = extract_top3_walls(first_cdf, first_pdf, spot, delta_days=0)
    main_c_oi = int(c_oi_today.get(float(main_call_wall), 0)) if main_call_wall is not None else 0
    main_p_oi = int(p_oi_today.get(float(main_put_wall), 0)) if main_put_wall is not None else 0

    strike_pair_map: dict[float, dict[str, int]] = {}
    all_k_set = set(c_oi_today.keys()) | set(p_oi_today.keys())
    for k_f in all_k_set:
        strike_pair_map[k_f] = {"c": int(c_oi_today.get(k_f, 0)), "p": int(p_oi_today.get(k_f, 0))}

    hist_10d = _record_10d_wall_oi_snapshot(
        symbol=clean_sym,
        d_key=nearest_exp_key,
        call_strike=main_call_wall,
        call_oi=main_c_oi,
        put_strike=main_put_wall,
        put_oi=main_p_oi,
        spot=spot,
        strike_oi_map=strike_pair_map,
    )
    snap_by_date: dict[str, dict[str, Any]] = {
        str(item.get("date", "")): item for item in hist_10d if item.get("date")
    }

    hist_close_by_date: dict[str, float] = {}
    nonce = int(st.session_state.get("calc_refresh_nonce", 0))
    df_h_1m = fetch_history_df(clean_sym, "1个月", spot, refresh_nonce=nonce)
    if df_h_1m is not None and not df_h_1m.empty and "Date" in df_h_1m.columns and "Close" in df_h_1m.columns:
        for _, hr in df_h_1m.iterrows():
            try:
                dk = pd.to_datetime(hr["Date"]).strftime("%Y-%m-%d")
                cv = _parse_float_clean(hr["Close"])
                if cv is not None and cv > 0:
                    hist_close_by_date[dk] = round(float(cv), 2)
            except Exception:
                continue
    hist_close_by_date[today_date.strftime("%Y-%m-%d")] = round(float(spot), 2)

    prev_snap = hist_10d[-2] if len(hist_10d) >= 2 else None
    prev_c_oi = int(prev_snap.get("call_oi", 0)) if prev_snap else 0
    prev_p_oi = int(prev_snap.get("put_oi", 0)) if prev_snap else 0

    c_diff = main_c_oi - prev_c_oi if prev_snap and prev_c_oi > 0 else 0
    p_diff = main_p_oi - prev_p_oi if prev_snap and prev_p_oi > 0 else 0

    c_monitor_color = "#15803d" if c_diff > 0 else ("#b91c1c" if c_diff < 0 else "#0f172a")
    p_monitor_color = "#15803d" if p_diff > 0 else ("#b91c1c" if p_diff < 0 else "#0f172a")

    c_trend_txt = f"Call Wall({main_call_wall:g}) 数量: {main_c_oi:,} ({c_diff:+,})" if main_call_wall is not None else "Call Wall: —"
    p_trend_txt = f"Put Wall({main_put_wall:g}) 数量: {main_p_oi:,} ({p_diff:+,})" if main_put_wall is not None else "Put Wall: —"

    up_strikes = [float(k) for k, _ in c_top_list]
    if len(up_strikes) < 3:
        avail_c = sorted([k for k in c_oi_today.keys() if k > spot])
        for k in avail_c:
            if k not in up_strikes:
                up_strikes.append(k)
            if len(up_strikes) >= 3:
                break
        up_strikes = sorted(up_strikes, reverse=True)[:3]

    dn_strikes: list[float] = []
    if main_put_wall is not None:
        dn_strikes.append(float(main_put_wall))
    for k, _ in p_bot_list:
        fk = float(k)
        if fk < spot and fk not in dn_strikes:
            dn_strikes.append(fk)
    if len(dn_strikes) < 3:
        avail_p = sorted([k for k in p_oi_today.keys() if k < spot], reverse=True)
        for k in avail_p:
            if k not in dn_strikes:
                dn_strikes.append(k)
            if len(dn_strikes) >= 3:
                break
    dn_strikes = sorted(dn_strikes, reverse=True)[:3]

    day_cols: list[dict[str, Any]] = []
    for idx_d, d_str in enumerate(past_10_dates):
        dt_obj = datetime.strptime(d_str, "%Y-%m-%d")
        dm_label = dt_obj.strftime("%d/%m")
        is_today_col = (idx_d == 9)
        col_title = f"{dm_label} (今天)" if is_today_col else dm_label
        snap_rec = snap_by_date.get(d_str)

        c_day_map: dict[float, int] = {}
        p_day_map: dict[float, int] = {}
        if snap_rec and isinstance(snap_rec.get("strikes"), dict):
            for k_s, pair_d in snap_rec["strikes"].items():
                kf = _parse_float_clean(k_s)
                if kf is not None:
                    c_day_map[kf] = int(pair_d.get("c", 0))
                    p_day_map[kf] = int(pair_d.get("p", 0))

        px_val: float | None = hist_close_by_date.get(d_str)
        if px_val is None and snap_rec and snap_rec.get("spot") is not None:
            px_val = float(snap_rec["spot"])

        day_cols.append({
            "date": d_str,
            "col_title": col_title,
            "is_today": is_today_col,
            "has_snap": snap_rec is not None,
            "c_map": c_day_map,
            "p_map": p_day_map,
            "spot_px": px_val,
        })

    prev_day_col = day_cols[8] if day_cols[8]["has_snap"] else None
    today_day_col = day_cols[9]

    def _build_side_rows(
        strikes_list: list[float],
        labels_list: list[str],
        is_put_side: bool,
    ) -> tuple[list[dict[str, Any]], list[int], int]:
        built: list[dict[str, Any]] = []
        col_sums: list[int] = [0] * 10
        side_today_delta_sum = 0

        for idx_s in range(3):
            lbl = labels_list[idx_s]
            k_val = strikes_list[idx_s] if idx_s < len(strikes_list) else None
            if k_val is not None:
                day_cells: list[dict[str, str]] = []
                prev_val: int | None = None
                for d_idx in range(10):
                    col_obj = day_cols[d_idx]
                    if not col_obj["has_snap"]:
                        day_cells.append({"txt": "—", "fg": "#64748b", "bg": "#f8fafc"})
                        continue

                    oi_d = col_obj["p_map"] if is_put_side else col_obj["c_map"]
                    val_i = int(oi_d.get(k_val, 0))
                    col_sums[d_idx] += val_i

                    is_last = col_obj.get("is_today", False)
                    fg_c, bg_c = _style_wall_count_cell(val_i, prev_val, is_baseline_col=is_last)
                    day_cells.append({
                        "txt": f"{val_i:,}",
                        "fg": fg_c,
                        "bg": bg_c,
                    })
                    prev_val = val_i

                if today_day_col["has_snap"] and prev_day_col is not None:
                    now_oi = int((today_day_col["p_map"] if is_put_side else today_day_col["c_map"]).get(k_val, 0))
                    old_oi = int((prev_day_col["p_map"] if is_put_side else prev_day_col["c_map"]).get(k_val, 0))
                    delta_oi = now_oi - old_oi
                    side_today_delta_sum += delta_oi
                    if delta_oi > 0:
                        d_cell = {"txt": f"{delta_oi:+,}", "fg": "#15803d", "bg": "#dcfce7"}
                    elif delta_oi < 0:
                        d_cell = {"txt": f"{delta_oi:+,}", "fg": "#b91c1c", "bg": "#fee2e2"}
                    else:
                        d_cell = {"txt": "+0", "fg": "#ca8a04", "bg": "#fef9c3"}
                else:
                    d_cell = {"txt": "—", "fg": "#64748b", "bg": "#f8fafc"}

                built.append({
                    "label": lbl,
                    "strike_txt": f"{k_val:g}",
                    "cells": day_cells,
                    "delta_cell": d_cell,
                })
            else:
                built.append({
                    "label": lbl,
                    "strike_txt": "—",
                    "cells": [{"txt": "—", "fg": "#64748b", "bg": "#f8fafc"} for _ in range(10)],
                    "delta_cell": {"txt": "—", "fg": "#64748b", "bg": "#f8fafc"},
                })
        return built, col_sums, side_today_delta_sum

    up_rows, up_col_sums, up_6d_delta = _build_side_rows(up_strikes, ["上3档", "上2档", "上1档"], is_put_side=False)
    dn_rows, dn_col_sums, dn_6d_delta = _build_side_rows(dn_strikes, ["下1档", "下2档", "下3档"], is_put_side=True)

    net_diff_cells: list[dict[str, str]] = []
    prev_net_val: int | None = None
    for d_idx in range(10):
        col_obj = day_cols[d_idx]
        if not col_obj["has_snap"]:
            net_diff_cells.append({"txt": "—", "fg": "#64748b", "bg": "#f8fafc"})
            continue
        net_now = int(up_col_sums[d_idx] - dn_col_sums[d_idx])
        if col_obj.get("is_today"):
            fg_n, bg_n = "#0f172a", "#fef08a"
        elif prev_net_val is not None:
            delta_net = net_now - prev_net_val
            if delta_net > 0:
                fg_n, bg_n = "#15803d", "#dcfce7"
            elif delta_net < 0:
                fg_n, bg_n = "#b91c1c", "#fee2e2"
            else:
                fg_n, bg_n = "#ca8a04", "#fef9c3"
        else:
            fg_n, bg_n = "#0f172a", "#f8fafc"
        net_diff_cells.append({"txt": f"{net_now:+,}", "fg": fg_n, "bg": bg_n})
        prev_net_val = net_now

    if today_day_col["has_snap"] and prev_day_col is not None:
        total_6档_net_chg = int(up_6d_delta - dn_6d_delta)
        if total_6档_net_chg > 0:
            total_delta_cell = {"txt": f"总 {total_6档_net_chg:+,}", "fg": "#15803d", "bg": "#dcfce7"}
        elif total_6档_net_chg < 0:
            total_delta_cell = {"txt": f"总 {total_6档_net_chg:+,}", "fg": "#b91c1c", "bg": "#fee2e2"}
        else:
            total_delta_cell = {"txt": "总 +0", "fg": "#ca8a04", "bg": "#fef9c3"}
    else:
        total_delta_cell = {"txt": "总 —", "fg": "#64748b", "bg": "#f8fafc"}

    cache_tag = f" | 缓存:{cache_time}" if cache_time else ""
    today_dm = today.strftime("%d/%m")
    hist_days_cnt = len(hist_10d)

    def _render_data_tr(r_obj: dict[str, Any]) -> str:
        tds = "".join([
            f"<td style='border:1px solid #334155; padding:5px 3px; font-weight:900; color:{c['fg']}; background:{c['bg']}; text-align:center; font-size:13px;'>{c['txt']}</td>"
            for c in r_obj["cells"]
        ])
        dc = r_obj["delta_cell"]
        delta_td = f"<td style='border:1px solid #334155; border-left:2px solid #1e293b; padding:5px 3px; font-weight:900; color:{dc['fg']}; background:{dc['bg']}; text-align:center; font-size:13px;'>{dc['txt']}</td>"
        return f"""
        <tr>
            <td style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; background:#f8fafc; text-align:center; font-size:13px;">{r_obj['label']}</td>
            <td style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; background:#ffffff; text-align:center; font-size:13px;">{r_obj['strike_txt']}</td>
            {tds}
            {delta_td}
        </tr>
        """

    up_html = "".join([_render_data_tr(x) for x in up_rows])
    dn_html = "".join([_render_data_tr(x) for x in dn_rows])

    ths_parts: list[str] = []
    for c_obj in day_cols:
        bg_th = "#fef08a" if c_obj.get("is_today") else "#f1f5f9"
        ths_parts.append(
            f"<th style='border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; text-align:center; font-size:12.5px; background:{bg_th};'>{c_obj['col_title']}</th>"
        )
    ths_parts.append(
        "<th style='border:1px solid #334155; border-left:2px solid #1e293b; padding:5px 3px; font-weight:900; color:#0f172a; text-align:center; font-size:12.5px; background:#dbeafe;'>今日增减</th>"
    )
    ths_html = "".join(ths_parts)

    spot_tds_parts: list[str] = []
    for c_obj in day_cols:
        bg_s = "#fde047" if c_obj.get("is_today") else "#fef9c3"
        px_txt = f"{c_obj['spot_px']:.2f}" if c_obj["spot_px"] is not None else "—"
        spot_tds_parts.append(
            f"<td style='border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; text-align:center; font-size:13px; background:{bg_s};'>{px_txt}</td>"
        )
    spot_tds_parts.append(
        "<td style='border:1px solid #334155; border-left:2px solid #1e293b; padding:5px 3px; font-weight:800; color:#475569; text-align:center; font-size:12.5px; background:#fef9c3;'>上下6档</td>"
    )
    spot_tds_html = "".join(spot_tds_parts)

    net_tds_parts = [
        f"<td style='border:1px solid #334155; padding:5px 3px; font-weight:900; color:{nc['fg']}; background:{nc['bg']}; text-align:center; font-size:13px;'>{nc['txt']}</td>"
        for nc in net_diff_cells
    ]
    net_tds_parts.append(
        f"<td style='border:1px solid #334155; border-left:2px solid #1e293b; padding:5px 3px; font-weight:900; color:{total_delta_cell['fg']}; background:{total_delta_cell['bg']}; text-align:center; font-size:13px;'>{total_delta_cell['txt']}</td>"
    )
    net_tds_html = "".join(net_tds_parts)

    html = f"""
    <div style="background:#ffffff; border:2px solid #1e293b; border-radius:8px; padding:8px 10px; margin:0; font-family:sans-serif; color:#0f172a; width:100%; box-sizing:border-box;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; padding-bottom:4px; border-bottom:2px solid #1e293b;">
            <div style="font-size:15px; font-weight:900; color:#0f172a;">
                📝 {today_dm} {clean_sym} 过去10天期权墙数量轨迹 + 右侧上下6档增减汇总 · {status_msg}{cache_tag}
            </div>
            <div style="display:flex; gap:12px; font-size:12.5px; font-weight:900;">
                <span style="color:#15803d;">■ 增多 → 绿色</span>
                <span style="color:#b91c1c;">■ 减少 → 红色</span>
                <span style="color:#ca8a04;">■ 持平/基准 → 黄/黑</span>
            </div>
        </div>
        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:5px; padding:3px 8px; margin-bottom:5px; font-size:12.5px; font-weight:800; display:flex; justify-content:space-between;">
            <span>过去10天快照已沉淀: <b>{hist_days_cnt}/10 天</b>（右侧“今日增减”逐档对比前一日快照并汇总上下6档）</span>
            <span style="color:{c_monitor_color};">{c_trend_txt}</span>
            <span style="color:{p_monitor_color};">{p_trend_txt}</span>
        </div>

        <table style="width:100%; border-collapse:collapse; table-layout:fixed; border:2px solid #1e293b; font-size:13px;">
            <thead>
                <tr style="background:#f1f5f9; border-bottom:2px solid #1e293b;">
                    <th style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; text-align:center; width:64px;">期权</th>
                    <th style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; text-align:center; width:64px;">价位</th>
                    {ths_html}
                </tr>
            </thead>
            <tbody>
                {up_html}
                <tr style="background:#fef9c3; border-top:2px solid #1e293b; border-bottom:2px solid #1e293b;">
                    <td style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; background:#fef08a; text-align:center;">当天价</td>
                    <td style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; background:#fef08a; text-align:center;">{spot:.2f}</td>
                    {spot_tds_html}
                </tr>
                {dn_html}
                <tr style="border-top:2px solid #1e293b; background:#f8fafc;">
                    <td style="border:1px solid #334155; padding:5px 3px; font-weight:900; color:#0f172a; background:#e2e8f0; text-align:center;">净多空差</td>
                    <td style="border:1px solid #334155; padding:5px 3px; font-weight:800; color:#334155; background:#f1f5f9; text-align:center;">C-P</td>
                    {net_tds_html}
                </tr>
            </tbody>
        </table>
    </div>
    """
    return html


def _fmt_exp_diff_badge(diff_val: int | None) -> str:
    if diff_val is None:
        return ""
    if diff_val > 0:
        return f"<span style='color:#15803d; font-weight:900; font-size:12.5px;'>({diff_val:+,})</span>"
    if diff_val < 0:
        return f"<span style='color:#b91c1c; font-weight:900; font-size:12.5px;'>({diff_val:+,})</span>"
    return "<span style='color:#64748b; font-weight:800; font-size:12.5px;'>(+0)</span>"


def build_custom_option_matrix_html(symbol, spot):
    layout_cols = 8
    cols_data, _, _, status_msg, cache_time, agg_walls, prev_date_str = pull_and_filter_real_expirations_locally(symbol, spot, max_cols=layout_cols)

    all_vals = []
    for c in cols_data:
        for v in [c["call_wall"], c["max_pain"], c["spot"], c["put_wall"]]:
            if v is not None:
                all_vals.append(v)
    if not all_vals:
        all_vals = [spot * 0.95, spot, spot * 1.05]

    v_min = min(all_vals)
    v_max = max(all_vals)
    v_span = (v_max - v_min) if v_max != v_min else max(spot * 0.05, 5.0)
    y_low = v_min - v_span * 0.25
    y_high = v_max + v_span * 0.25

    col_w = 160
    left_axis_w = 98
    total_chart_w = layout_cols * col_w
    header_h = 56
    top3_h = 108
    svg_h = 250
    bot3_h = 108
    footer_h = 50

    def val_to_y(v):
        ratio = (v - y_low) / (y_high - y_low)
        return round(svg_h - (ratio * (svg_h - 36) + 18), 1)

    svg_elements = ""
    y_ticks_html = ""
    num_ticks = 5
    for t_i in range(num_ticks + 1):
        tick_val = y_low + (y_high - y_low) * (t_i / num_ticks)
        ty = val_to_y(tick_val)
        svg_elements += f"<line x1='0' y1='{ty}' x2='{total_chart_w}' y2='{ty}' stroke='#e2e8f0' stroke-width='1' stroke-dasharray='4,4' />"
        y_ticks_html += f"<div style='position:absolute; top:{ty - 10}px; right:6px; font-size:14px; font-weight:800; color:#334155;'>{tick_val:.1f}</div>"

    for idx in range(layout_cols):
        x_left = idx * col_w
        if idx < len(cols_data) and cols_data[idx]["is_today"]:
            svg_elements += f"<rect x='{x_left}' y='0' width='{col_w}' height='{svg_h}' fill='rgba(250, 204, 21, 0.16)' />"
        svg_elements += f"<line x1='{x_left + col_w}' y1='0' x2='{x_left + col_w}' y2='{svg_h}' stroke='#cbd5e1' stroke-width='1' />"

    pts_call, pts_mp, pts_spot, pts_put = [], [], [], []
    for idx, c in enumerate(cols_data):
        cx = round(idx * col_w + col_w / 2, 1)
        if c["call_wall"] is not None:
            pts_call.append((cx, val_to_y(c["call_wall"]), c["call_wall"]))
        if c["max_pain"] is not None:
            pts_mp.append((cx, val_to_y(c["max_pain"]), c["max_pain"]))
        if c["spot"] is not None:
            pts_spot.append((cx, val_to_y(c["spot"]), c["spot"]))
        if c["put_wall"] is not None:
            pts_put.append((cx, val_to_y(c["put_wall"]), c["put_wall"]))

    def draw_polyline(pts, color, width=2.8, dash=""):
        if len(pts) < 2:
            return ""
        p_str = " ".join([f"{x},{y}" for x, y, _ in pts])
        dash_attr = f"stroke-dasharray='{dash}'" if dash else ""
        return f"<polyline fill='none' stroke='{color}' stroke-width='{width}' {dash_attr} points='{p_str}' />"

    svg_elements += draw_polyline(pts_call, "#16a34a", 3.0)
    svg_elements += draw_polyline(pts_put, "#dc2626", 3.0)
    svg_elements += draw_polyline(pts_mp, "#2563eb", 2.4, "4,3")
    svg_elements += draw_polyline(pts_spot, "#0f172a", 3.6)

    for cx, cy, val in pts_call:
        svg_elements += f"<circle cx='{cx}' cy='{cy}' r='4.5' fill='#16a34a' stroke='#fff' stroke-width='1.2' />"
        svg_elements += f"<text x='{cx}' y='{cy - 8}' text-anchor='middle' font-size='14.5' font-weight='900' fill='#15803d'>{val:g}</text>"

    for px, py, pval in pts_put:
        svg_elements += f"<circle cx='{px}' cy='{py}' r='4.5' fill='#dc2626' stroke='#fff' stroke-width='1.2' />"
        svg_elements += f"<text x='{px}' y='{py + 18}' text-anchor='middle' font-size='14.5' font-weight='900' fill='#b91c1c'>{pval:g}</text>"

    for mx, my, mval in pts_mp:
        svg_elements += f"<circle cx='{mx}' cy='{my}' r='4' fill='#2563eb' />"
        svg_elements += f"<text x='{mx}' y='{my - 8}' text-anchor='middle' font-size='13.5' font-weight='800' fill='#1d4ed8'>{mval:g}</text>"

    for sx, sy, sval in pts_spot:
        svg_elements += f"<circle cx='{sx}' cy='{sy}' r='5' fill='#0f172a' stroke='#facc15' stroke-width='1.5' />"
        svg_elements += f"<text x='{sx}' y='{sy + 18}' text-anchor='middle' font-size='14.5' font-weight='900' fill='#0f172a'>{sval:g}</text>"

    cache_tag = f" | 缓存:{cache_time}" if cache_time else ""
    status_badge = f"{status_msg}{cache_tag}"

    agg_c_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("call_walls", [])]) or "—"
    agg_p_str = " / ".join([f"${k:g}" for k, _, _ in agg_walls.get("put_walls", [])]) or "—"
    diff_tip = (
        f"括号内为同到期日同价位 OI 较前一日({prev_date_str})真实增减（绿增/红减）"
        if prev_date_str
        else "已建立今日各到期日 OI 基准快照（次日对比自动显示括号增减）"
    )

    html = f"""
    <div style="background:#ffffff; border:2px solid #1e293b; border-radius:8px; padding:8px 10px; font-family:sans-serif; color:#0f172a; width:100%; box-sizing:border-box; overflow:hidden;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; padding-bottom:4px; border-bottom:1px solid #cbd5e1; height:30px; box-sizing:border-box;">
            <div style="font-size:15.5px; font-weight:900; color:#0f172a;">
                📊 {symbol} 真实期权墙矩阵 ({status_badge} | Spot: <span style="background:#fef08a; padding:1px 6px; border-radius:4px;">${spot:.2f}</span>)
            </div>
            <div style="display:flex; gap:14px; font-size:13px; font-weight:900;">
                <span style="color:#16a34a;">━━ Call Wall</span>
                <span style="color:#2563eb;">╌╌ Max Pain</span>
                <span style="color:#0f172a;">━━ Spot</span>
                <span style="color:#dc2626;">━━ Put Wall</span>
                <span style="color:#15803d;">(+增绿)</span>
                <span style="color:#b91c1c;">(-减红)</span>
            </div>
        </div>
        <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:5px; padding:3px 8px; margin-bottom:6px; font-size:13px; font-weight:800; display:flex; justify-content:space-between;">
            <span style="color:#15803d;">🟢 上方有效主力 Call 墙 Top3: {agg_c_str}</span>
            <span>{diff_tip}</span>
            <span style="color:#b91c1c;">🔴 下方有效主力 Put 墙 Top3: {agg_p_str}</span>
        </div>

        <div style="display:flex; width:100%;">
            <div style="width:{left_axis_w}px; flex-shrink:0; border-right:2px solid #1e293b; display:flex; flex-direction:column; box-sizing:border-box;">
                <div style="height:{header_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:14px; background:#f8fafc; box-sizing:border-box;">
                    <span>到期日</span>
                    <span style="font-size:11.5px; font-weight:800; color:#15803d;">Call Wall 价</span>
                </div>
                <div style="height:{top3_h}px; border-bottom:2px solid #1e293b; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:14px; color:#15803d; background:#f0fdf4; text-align:center; box-sizing:border-box;">
                    <span>上3档 Call</span>
                    <span style="font-size:11px; font-weight:800;">较前一日OI</span>
                </div>
                <div style="height:{svg_h}px; position:relative; border-bottom:2px solid #1e293b; background:#ffffff; box-sizing:border-box;">
                    {y_ticks_html}
                </div>
                <div style="height:{bot3_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:14px; color:#b91c1c; background:#fef2f2; text-align:center; box-sizing:border-box;">
                    <span>下3档 Put</span>
                    <span style="font-size:11px; font-weight:800;">高价→低价</span>
                </div>
                <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:900; font-size:14px; background:#f8fafc; box-sizing:border-box;">
                    <span>到期轴</span>
                    <span style="font-size:11.5px; font-weight:800; color:#b91c1c;">Put Wall 价</span>
                </div>
            </div>

            <div style="display:flex; flex:1; min-width:0;">
    """

    for c in cols_data:
        bg_col = "background:#fef08a;" if c["is_today"] else ""
        bg_cell = "background:rgba(254,240,138,0.25);" if c["is_today"] else "background:#ffffff;"

        if c["is_today"] and not c["has_chain"]:
            c_rows_html = """
                <div style="height:108px; display:flex; align-items:center; justify-content:center; font-size:15px; color:#64748b; font-weight:800;">
                    —
                </div>
            """
            p_rows_html = """
                <div style="height:108px; display:flex; align-items:center; justify-content:center; font-size:15px; color:#64748b; font-weight:800;">
                    —
                </div>
            """
        else:
            c_rows_html = ""
            if c["c_top"]:
                for k_val, oi_val, diff_val in c["c_top"]:
                    is_max_c = (k_val == c["call_wall"])
                    hi_style = "background:#dcfce7; font-weight:900; color:#14532d;" if is_max_c else "font-weight:800; color:#0f172a;"
                    diff_badge = _fmt_exp_diff_badge(diff_val)
                    c_rows_html += f"""
                        <div style="height:36px; border-bottom:1px solid #e2e8f0; display:flex; justify-content:space-between; align-items:center; padding:0 6px; font-size:13.5px; box-sizing:border-box; {hi_style}">
                            <span style="font-weight:900;">{k_val:g}</span>
                            <span style="color:#cbd5e1;">|</span>
                            <span>{oi_val:,} {diff_badge}</span>
                        </div>
                    """
            else:
                c_rows_html = """
                    <div style="height:108px; display:flex; align-items:center; justify-content:center; font-size:15px; color:#64748b; font-weight:800;">
                        —
                    </div>
                """

            p_rows_html = ""
            if c["p_bot"]:
                for k_val, oi_val, diff_val in c["p_bot"]:
                    is_max_p = (k_val == c["put_wall"])
                    hi_style = "background:#fee2e2; font-weight:900; color:#7f1d1d;" if is_max_p else "font-weight:800; color:#0f172a;"
                    diff_badge = _fmt_exp_diff_badge(diff_val)
                    p_rows_html += f"""
                        <div style="height:36px; border-bottom:1px solid #e2e8f0; display:flex; justify-content:space-between; align-items:center; padding:0 6px; font-size:13.5px; box-sizing:border-box; {hi_style}">
                            <span style="font-weight:900;">{k_val:g}</span>
                            <span style="color:#cbd5e1;">|</span>
                            <span>{oi_val:,} {diff_badge}</span>
                        </div>
                    """
            else:
                p_rows_html = """
                    <div style="height:108px; display:flex; align-items:center; justify-content:center; font-size:15px; color:#64748b; font-weight:800;">
                        —
                    </div>
                """

        html += f"""
                <div style="flex:1; min-width:0; border-right:1px solid #cbd5e1; box-sizing:border-box; display:flex; flex-direction:column;">
                    <div style="height:{header_h}px; border-bottom:1px solid #cbd5e1; display:flex; flex-direction:column; align-items:center; justify-content:center; box-sizing:border-box; {bg_col}">
                        <span style="font-size:13.5px; font-weight:900; color:#0f172a;">{c['date_str']} <span style="color:#475569; font-size:11.5px;">{c['exp_label']}</span></span>
                        <span style="font-size:12.5px; font-weight:900; color:#15803d;">{c['call_wall_px_label']}</span>
                    </div>
                    <div style="height:{top3_h}px; border-bottom:2px solid #1e293b; box-sizing:border-box; {bg_cell}">
                        {c_rows_html}
                    </div>
                    <div style="height:{svg_h}px; border-bottom:2px solid #1e293b; box-sizing:border-box; {bg_cell}"></div>
                    <div style="height:{bot3_h}px; border-bottom:1px solid #cbd5e1; box-sizing:border-box; {bg_cell}">
                        {p_rows_html}
                    </div>
                    <div style="height:{footer_h}px; display:flex; flex-direction:column; align-items:center; justify-content:center; box-sizing:border-box; {bg_col}">
                        <span style="font-size:13.5px; font-weight:900; color:#0f172a;">{c['date_str']}</span>
                        <span style="font-size:12.5px; font-weight:900; color:#b91c1c;">{c['put_wall_px_label']}</span>
                    </div>
                </div>
        """

    for _ in range(max(0, layout_cols - len(cols_data))):
        html += f"""
                <div style="flex:1; min-width:0; border-right:1px solid #e2e8f0; box-sizing:border-box; display:flex; flex-direction:column; background:#fafafa;">
                    <div style="height:{header_h}px; border-bottom:1px solid #e2e8f0; display:flex; align-items:center; justify-content:center; font-size:12px; color:#94a3b8;">—</div>
                    <div style="height:{top3_h}px; border-bottom:2px solid #1e293b;"></div>
                    <div style="height:{svg_h}px; border-bottom:2px solid #1e293b;"></div>
                    <div style="height:{bot3_h}px; border-bottom:1px solid #e2e8f0;"></div>
                    <div style="height:{footer_h}px; display:flex; align-items:center; justify-content:center; font-size:12px; color:#94a3b8;">—</div>
                </div>
        """

    offset_up = svg_h + bot3_h + footer_h
    html += f"""
            </div>
        </div>

        <div style="position:relative; margin-top:-{offset_up}px; margin-left:{left_axis_w}px; width:calc(100% - {left_axis_w}px); height:{svg_h}px; pointer-events:none;">
            <svg width="{total_chart_w}" height="{svg_h}" viewBox="0 0 {total_chart_w} {svg_h}" style="width:100%; height:100%;" xmlns="http://www.w3.org/2000/svg">
                {svg_elements}
            </svg>
        </div>
        <div style="height:{bot3_h + footer_h}px;"></div>
    </div>
    """
    return html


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
            "upper_x": f"{col_tag}<br>{m_num:02d}/{yy_short}（{m_gan}{m_zhi}-{month_elem_str}）<br><b>{stage}</b>",
            "lower_x": f"{m_num:02d}/{yy_short}<br>{m_gan}{m_zhi}·{macro_bg['stage'].split('·')[-1]}<br><b>-{flow_label}</b>",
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
    now_dt = datetime.today()
    rows, meta = build_12m_stock_series(symbol, ref_dt=now_dt, m_data=m_data, cdf=cdf, pdf=pdf)

    st.markdown("<div class='module-container' style='padding:10px 12px; margin-bottom:6px;'>", unsafe_allow_html=True)

    top_h1, top_h2 = st.columns([4.2, 2.2])
    top_h1.markdown(
        f"<div class='card-header' style='margin-bottom:2px;'>🧭 {symbol} 独立五行12月能量面板 · 生克加权引擎 ({meta['engine_id']})</div>"
        f"<div style='font-size:13px; color:#cbd5e1;'>"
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
            f"<div style='background:#1e1b4b; border:1px solid #facc15; border-radius:7px; padding:5px 9px; margin:4px 0; font-size:12.5px; color:#fde047; font-weight:800;'>"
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
        textfont=dict(size=13, color="#b91c1c"),
        line=dict(color="#ef4444", width=3.0),
        marker=dict(size=8.5, color="#ef4444", line=dict(color="#ffffff", width=1.2)),
        hovertemplate=upper_hover,
    ))
    fig_upper.add_trace(go.Scatter(
        x=upper_x,
        y=green_y,
        mode="lines+markers+text",
        name="绿线：实体外卖店利潤模型 (实/现金流)",
        text=[f"{v:.0f}" for v in green_y],
        textposition=green_text_pos,
        textfont=dict(size=13, color="#15803d"),
        line=dict(color="#16a34a", width=3.0),
        marker=dict(size=8.5, color="#16a34a", line=dict(color="#ffffff", width=1.2)),
        hovertemplate="%{x}<br>绿线(实体外卖店): %{y:.1f}<extra></extra>",
    ))
    fig_upper.add_vrect(x0=-0.45, x1=0.45, fillcolor="rgba(148, 163, 184, 0.16)", line_width=0)
    fig_upper.add_vrect(x0=0.55, x1=1.45, fillcolor="rgba(250, 204, 21, 0.20)", line_width=0)

    for r in rows:
        if r["early_shift"]:
            below_y = max(4.0, min(red_y[r["col_idx"]], green_y[r["col_idx"]]) - 15.0)
            fig_upper.add_annotation(
                x=r["upper_x"],
                y=below_y,
                text="⚡提早~15天",
                showarrow=False,
                yanchor="top",
                font=dict(size=11, color="#b45309"),
                bgcolor="rgba(254, 243, 199, 0.94)",
            )

    fig_upper.update_layout(
        title=dict(text=f"① 上轨：{symbol} [属{meta['element']}] 综合能量线 vs 实体外卖店利潤绿线", font=dict(size=13.5, color="#0f172a")),
        template="plotly_white",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        height=370,
        margin=dict(l=20, r=16, t=50, b=98),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig_upper.update_xaxes(tickangle=0, tickfont=dict(size=13.5, color="#0f172a"))
    fig_upper.update_yaxes(range=[0, 108], title="相对能量 / 利潤指数 (0-100)", gridcolor="#e2e8f0")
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
    fig_lower.add_hline(y=0, line_dash="dash", line_color="#64748b", line_width=1.4)

    for idx_r, r in enumerate(rows):
        amp_v = r["flow_amp_val"]
        is_in = r["flow_is_inflow"]
        col_hex = "#16a34a" if is_in else "#dc2626"
        fig_lower.add_trace(go.Scatter(
            x=[lower_x[idx_r], lower_x[idx_r]],
            y=[0.0, amp_v],
            mode="lines",
            line=dict(color=col_hex, width=4.0),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_lower.add_trace(go.Scatter(
            x=[lower_x[idx_r]],
            y=[amp_v],
            mode="markers+text",
            marker=dict(
                symbol="triangle-up" if is_in else "triangle-down",
                size=16,
                color=col_hex,
                line=dict(color="#0f172a", width=1.2),
            ),
            text=[lower_labels[idx_r]],
            textposition="top center" if is_in else "bottom center",
            textfont=dict(size=11, color=col_hex),
            hovertemplate=lower_hover[idx_r],
            showlegend=False,
        ))

    fig_lower.add_vrect(x0=-0.45, x1=0.45, fillcolor="rgba(148, 163, 184, 0.14)", line_width=0)
    fig_lower.add_vrect(x0=0.55, x1=1.45, fillcolor="rgba(250, 204, 21, 0.18)", line_width=0)

    fig_lower.update_layout(
        title=dict(
            text=f"② 下轨：{symbol} 历年季节性时间点资金进出场幅度（▲ 升幅/最高 / ▼ 跌幅/最低）",
            font=dict(size=13.5, color="#0f172a"),
        ),
        template="plotly_white",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        height=345,
        margin=dict(l=20, r=16, t=44, b=98),
        showlegend=False,
    )
    fig_lower.update_xaxes(tickangle=0, tickfont=dict(size=13.5, color="#0f172a"))
    fig_lower.update_yaxes(range=[-24, 24], title="资金进出场幅度", gridcolor="#e2e8f0")
    st.plotly_chart(fig_lower, use_container_width=True)

    oi_handwritten_html = build_handwritten_style_oi_table_html(symbol, spot_price, prev_spot=prev_spot)
    st.components.v1.html(oi_handwritten_html, height=385, scrolling=False)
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

st.markdown("<div style='border-bottom: 1px solid #1e3a8a; margin: 3px 0 4px 0;'></div>", unsafe_allow_html=True)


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
        chg = round(d["price"] - d["prev"], 2)
        pct = round((chg / d["prev"]) * 100, 2) if d["prev"] else 0.0
        if chg > 0:
            gainers += 1
        elif chg < 0:
            losers += 1
        rows.append({
            "COMPANY CODE": sym,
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
        base = "background-color: #07193d; font-size: 18px; font-weight: 700;"
        if col in ["CHANGE", "% CHANGE"]:
            color_str = "#4ade80" if val > 0 else ("#f87171" if val < 0 else "#fff")
            return base + " color: " + color_str + ";"
        if col == "RSI (14)":
            bg_col = "#dc2626" if val >= 70 else ("#eab308" if val <= 40 else "#16a34a")
            fg_col = "#000" if val <= 40 else "#fff"
            return "background-color: " + bg_col + "; color: " + fg_col + "; font-size: 18px; font-weight: 800;"
        if col == "COMPANY CODE":
            return base + " color: #60a5fa; font-weight: 900;"
        if col == "SRC":
            c_src = "#4ade80" if val == "NQ" else ("#38bdf8" if val == "YH" else "#f87171")
            return base + " color: " + c_src + "; font-size: 14px;"
        if col == "TODAY PRICE":
            return base + " color: #facc15; font-weight: 800;"
        return base + " color: #fff;"

    fmt = {"TODAY PRICE": "{:.2f}", "YESTERDAY PRICE": "{:.2f}", "CHANGE": "{:+.2f}", "% CHANGE": "{:+.2f}%", "MA20": "{:.2f}", "MA50": "{:.2f}", "MA200": "{:.2f}", "YEARLY HIGH": "{:.2f}", "YEARLY LOW": "{:.2f}", "RSI (14)": "{:.1f}"}
    styled_df = df_watch.style.apply(lambda c: [style_watch(v, c.name) for v in c], axis=0).format(fmt)

    full_table_height = (len(df_watch) + 1) * 42 + 12
    event = st.dataframe(styled_df, use_container_width=True, height=full_table_height, row_height=42, hide_index=True, on_select="rerun", selection_mode="single-row")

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
    summary_html = "<div style='text-align:right; padding-top:4px; font-size:17px; font-weight:800;'><span style='color:#4ade80;'>▲ " + str(gainers) + " Gainers</span> | <span style='color:#f87171;'>● " + str(losers) + " Losers</span> | Total: " + str(len(df_watch)) + "</div>"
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
    cur_price = float(m["price"])

    col_c, col_l = st.columns([2.5, 1.1])
    with col_c:
        card_title_html = "<div class='card-header'>" + sym + " — " + m.get('name', sym) + " | Trading 212 Chart (" + m.get('src', '') + ")</div>"
        st.markdown(card_title_html, unsafe_allow_html=True)

        active_p = st.session_state.chart_period
        periods = ["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]

        style_overrides = "<style>"
        for p in periods:
            if p == active_p:
                style_overrides += (
                    f"div[data-testid='stButton'] > button[aria-label='{p}'] {{ "
                    "background: linear-gradient(180deg, #facc15, #eab308) !important; "
                    "color: #000 !important; border: 1px solid #fef08a !important; font-weight: 900 !important; }}"
                )
        style_overrides += "</style>"
        st.markdown(style_overrides, unsafe_allow_html=True)

        p_cols = st.columns(len(periods) + 2)
        for i, p in enumerate(periods):
            if p_cols[i].button(p, use_container_width=True, key="p_" + p):
                st.session_state.chart_period = p
                st.rerun()

        st.session_state.show_walls = p_cols[-2].toggle("期权墙", value=st.session_state.show_walls)
        st.session_state.scale_to_walls = p_cols[-1].toggle("缩放含墙", value=st.session_state.scale_to_walls)

        hdf = fetch_history_df(sym, st.session_state.chart_period, cur_price, refresh_nonce=nonce)

        real_call_wall = None
        real_put_wall = None
        if st.session_state.show_walls and st.session_state.use_live_api:
            _, opt_cdf, opt_pdf = fetch_real_option_chain_for_date(sym, spot=cur_price)
            _, real_call_wall, _, real_put_wall = extract_top3_walls(opt_cdf, opt_pdf, cur_price)

        call_wall_series = None
        put_wall_series = None
        wall_source_tag = ""
        if st.session_state.show_walls and not hdf.empty:
            if real_call_wall is not None and real_put_wall is not None:
                call_wall_series = pd.Series([float(real_call_wall)] * len(hdf), index=hdf.index)
                put_wall_series = pd.Series([float(real_put_wall)] * len(hdf), index=hdf.index)
                wall_source_tag = "多源真实期权墙"
            else:
                rolling_mid = hdf["Close"].rolling(window=5, min_periods=1).mean()
                call_wall_series = rolling_mid * 1.07
                put_wall_series = rolling_mid * 0.93
                wall_source_tag = "均线±7%参考"

        fig = _build_t212_candlestick_fig(
            symbol=sym,
            period_str=st.session_state.chart_period,
            hdf=hdf,
            current_price=cur_price,
            call_wall_series=call_wall_series,
            put_wall_series=put_wall_series,
            wall_source_tag=wall_source_tag,
            scale_to_walls=st.session_state.scale_to_walls,
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_l:
        st.markdown("<div class='card-header'>PRICE LEVEL LADDER</div>", unsafe_allow_html=True)
        rows_html = ""
        for pct in [20, 15, 12, 10, 8, 6, 0, -6, -8, -10, -12, -15, -18, -20]:
            lbl = "CURRENT" if pct == 0 else (("+" + str(pct)) if pct > 0 else str(pct)) + "%"
            tp = round(cur_price * (1 + pct / 100.0), 2)
            bg = "#eab308" if pct == 0 else "#07193d"
            fg = "#000" if pct == 0 else ("#4ade80" if pct > 0 else "#f87171")
            fw = "900" if pct == 0 else "700"
            rows_html += "<tr style='background:" + bg + ";border-bottom:1px solid #1e3a8a;'><td style='padding:7px 8px;color:" + fg + ";font-weight:" + fw + ";font-size:13px;'>" + lbl + "</td><td style='padding:7px 8px;color:" + fg + ";font-weight:" + fw + ";font-size:13px;text-align:right;'>" + f"{tp:.2f}" + "</td></tr>"

        html_box = "<div style='background:#061430;border:1px solid #2563eb;border-radius:8px;height:480px;overflow-y:auto;padding:3px;'><table style='width:100%;border-collapse:collapse;font-family:sans-serif;'><thead><tr style='border-bottom:2px solid #1e3a8a;color:#93c5fd;font-size:13px;position:sticky;top:0;background:#061430;'><th style='padding:6px 8px;text-align:left;'>LEVEL</th><th style='padding:6px 8px;text-align:right;'>TARGET PRICE</th></tr></thead><tbody>" + rows_html + "</tbody></table></div>"
        st.components.v1.html(html_box, height=495)

    prev_val = float(m["prev"])
    chg = round(cur_price - prev_val, 2)
    pct_c = round((chg / prev_val) * 100, 2) if prev_val else 0.0
    cc = "#4ade80" if chg >= 0 else "#f87171"
    k1, k2, k3, k4, k5, k6 = st.columns(6)

    k1.markdown("<div class='metric-box'><div class='metric-label'>Current Price</div><div class='metric-val'>" + f"{cur_price:.2f}" + " <span style='font-size:17px;color:" + cc + ";'>(" + f"{pct_c:+.2f}" + "%)</span></div></div>", unsafe_allow_html=True)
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

    matrix_html = build_custom_option_matrix_html(sym, spot)
    st.components.v1.html(matrix_html, height=615, scrolling=False)

    st.markdown("<div class='module-container'>", unsafe_allow_html=True)
    hdr_c1, hdr_c2 = st.columns([4.5, 1.5])
    hdr_c1.markdown("<div class='card-header'>📊 多源期权库真实核心行权价明细 (Call vs Put 权利金与未平仓对比 | 现价 ±30% 波段全覆盖)</div>", unsafe_allow_html=True)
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
    m1.markdown("<div class='metric-box'><div class='metric-label'>Call / Put Volume</div><div class='metric-val'>" + (f"{cvol:,} / {pvol:,}" if has_real_chain else "N/A") + "</div></div>", unsafe_allow_html=True)
    m2.markdown("<div class='metric-box'><div class='metric-label'>Put / Call OI Ratio</div><div class='metric-val' style='color:#facc15;'>" + (f"{pcr:.2f}" if (has_real_chain and coi > 0) else "N/A") + "</div></div>", unsafe_allow_html=True)
    m3.markdown("<div class='metric-box'><div class='metric-label'>Spot Price (现价)</div><div class='metric-val' style='color:#38bdf8;'>" + f"${spot:.2f}" + "</div></div>", unsafe_allow_html=True)
    m4.markdown("<div class='metric-box'><div class='metric-label'>数据来源状态</div><div class='metric-val' style='color:#4ade80;'>" + ("多源链已接入" if has_real_chain else "待期权链返回") + "</div></div>", unsafe_allow_html=True)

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
                table.table-white { width: 100%; background-color: #ffffff !important; color: #0f172a !important; border-collapse: collapse; font-family: sans-serif; border-radius: 6px; overflow: hidden; }
                table.table-white th { background-color: #f1f5f9 !important; color: #1e293b !important; font-weight: 900; padding: 9px 12px; border-bottom: 2px solid #cbd5e1; text-align: center; font-size: 16px; }
                table.table-white td { background-color: #ffffff !important; color: #0f172a !important; padding: 8px 12px; border-bottom: 1px solid #e2e8f0; font-size: 16px; font-weight: 800; text-align: center; }
                table.table-white tr:hover td { background-color: #f8fafc !important; }
            </style>
            """, unsafe_allow_html=True)
            st.markdown(dfs.to_html(index=False, classes="table-white"), unsafe_allow_html=True)
        else:
            st.info("期权库当前未返回匹配行权价明细，未使用预设模拟价格。")
    else:
        st.info("当前暂未返回真实期权链数据（未启用任何预设模拟价格）。")
    st.markdown("</div>", unsafe_allow_html=True)
