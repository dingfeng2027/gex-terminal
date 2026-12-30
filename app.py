from __future__ import annotations

import base64
from datetime import date, datetime, timezone
import hashlib
import hmac
import inspect
import json
import os
import tempfile
from typing import Any, Callable
from urllib.parse import quote
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
import streamlit as st
import traceback
from ticker_onboarding import add_ticker_and_persist_profiles
try:
    from page_14_factor_radar import render_14_factor_radar_page

    HAS_P2_MODULE = True
except Exception as e:
        render_14_factor_radar_page = None
        HAS_P2_MODULE = False
        _P2_IMPORT_ERR = traceback.format_exc()
        print("P2_IMPORT_ERR:\n", _P2_IMPORT_ERR)

try:
    from page_options_intelligence import render_options_intelligence_page

    HAS_P3_MODULE = True
except Exception as e:
    render_options_intelligence_page = None
    HAS_P3_MODULE = False
    _P3_IMPORT_ERR = repr(e)
    _P3_IMPORT_TB = traceback.format_exc()
    print("P3_IMPORT_ERR:\n", _P3_IMPORT_TB)

try:
    import yfinance as yf

    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False


# ==================== 全局配置、登录密码与 10 分钟刷新常量 ====================

APP_TITLE = "CAPITAL QUANT v2"
REFRESH_INTERVAL_SEC = 600  # 每 10 分钟自动更新一次
CACHE_TTL_SEC = 600         # 行情与期权缓存 TTL 统一 10 分钟
DEFAULT_CRASH_THRESHOLD_PCT = -3.5
DEFAULT_RSI_OVERBOUGHT = 70.0

DEFAULT_LOGIN_PASSWORD = os.environ.get("CQ_APP_PASSWORD", "cq2026")

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "."
WATCHLIST_STORE_FILE = os.path.join(BASE_DIR, ".cq_watchlist.json")
SNAPSHOT_ROOT_DIR = os.path.join(BASE_DIR, "gex-oi-snapshots")

# 彻底清空预设清单：全部由用户在 ADD TICKER 中添加并永久记忆
DEFAULT_TICKERS: list[str] = []

KNOWN_FOUNDING_DATES: dict[str, str] = {
    "VUAG.L": "2019-05-14",
    "EQQQ.L": "2002-12-02",
    "NG.": "2000-07-10",
    "NG.L": "2000-07-10",
    "NVDA": "1993-04-05",
    "MSFT": "1975-04-04",
    "GOOGL": "1998-09-04",
    "META": "2004-02-04",
    "AMZN": "1994-07-05",
    "AAPL": "1976-04-01",
    "TSM": "1987-02-21",
    "TSLA": "2003-07-01",
    "AMD": "1969-05-01",
    "ANTHROPIC": "2021-05-01",
    "CBRS": "2016-01-01",
}
COMPANY_REGISTRY_FILE = os.path.join(BASE_DIR, "company_registry.json")

def _normalize_sym_aliases(sym: str) -> list[str]:
    s = str(sym or "").upper().strip()
    if not s:
        return []
    aliases = [s]
    if s.endswith(".L"):
        aliases.append(s[:-2])
    elif s.endswith("."):
        aliases.append(s[:-1])
        aliases.append(s + "L")
    else:
        aliases.append(s + ".L")
    return aliases

def _load_registry_dates() -> dict[str, str]:
    result: dict[str, str] = {str(k).upper().strip(): v for k, v in KNOWN_FOUNDING_DATES.items()}
    try:
        if not os.path.exists(COMPANY_REGISTRY_FILE):
            return result
        with open(COMPANY_REGISTRY_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return result
        for sym, item in raw.items():
            key = str(sym).upper().strip()
            if isinstance(item, dict):
                date_str = str(item.get("birthday") or item.get("ipo_date") or "").strip()
            else:
                date_str = str(item or "").strip()
            if date_str:
                result[key] = date_str
    except Exception as e:
        try:
            st.session_state["_registry_load_error"] = str(e)
        except Exception:
            pass
    return result

def get_founding_date(symbol: str, custom_birthdays: dict[str, str] | None = None) -> str:
    reg = _load_registry_dates()
    for alias in _normalize_sym_aliases(symbol):
        if custom_birthdays:
            val = str(custom_birthdays.get(alias) or "").strip()
            if val:
                return val
    for alias in _normalize_sym_aliases(symbol):
        val = str(reg.get(alias) or "").strip()
        if val:
            return val
    return ""
FALLBACK_QUOTES: dict[str, dict[str, Any]] = {}


def _currency_symbol(symbol: str) -> str:
    sym = str(symbol or "").upper().strip()
    if sym.endswith(".L"):
        return "£"
    return "$"


# ==================== 生肖五行推算（支持立春分界 + 自定义日期） ====================

_ZODIAC_LIST = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]
_ZODIAC_WUXING = {
    "鼠": "水",
    "牛": "土",
    "虎": "木",
    "兔": "木",
    "龙": "土",
    "蛇": "火",
    "马": "火",
    "羊": "土",
    "猴": "金",
    "鸡": "金",
    "狗": "土",
    "猪": "水",
}


def _parse_date_yyyy_mm_dd(val: str) -> date | None:
    s = str(val or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except Exception:
            continue
    return None


def calc_zodiac_wuxing(symbol: str, custom_bday: str = "") -> str:
    sym = str(symbol or "").upper().strip()
    dt = _parse_date_yyyy_mm_dd(custom_bday)
    if dt is None:
        reg_date = get_founding_date(sym)
        dt = _parse_date_yyyy_mm_dd(reg_date)
    if dt is None:
        return "—"

    solar_year = dt.year - 1 if (dt.month, dt.day) < (2, 4) else dt.year
    zodiac = _ZODIAC_LIST[(solar_year - 1900) % 12]
    wuxing = _ZODIAC_WUXING.get(zodiac, "—")
    return f"{zodiac}·{wuxing}"


# ==================== 登录认证 ====================

def _get_configured_password() -> str:
    try:
        secret_pwd = st.secrets.get("CQ_APP_PASSWORD")
        if secret_pwd:
            return str(secret_pwd)
    except Exception:
        pass
    return str(DEFAULT_LOGIN_PASSWORD)


def _verify_password(input_pwd: str) -> bool:
    expected = _get_configured_password().encode("utf-8")
    provided = (input_pwd or "").encode("utf-8")
    exp_digest = hashlib.sha256(expected).digest()
    prv_digest = hashlib.sha256(provided).digest()
    return hmac.compare_digest(exp_digest, prv_digest)


def _render_login_gate() -> bool:
    if bool(st.session_state.get("authenticated", False)):
        return True

    st.markdown(
        f"""
        <div class="cq-login-box">
            <div class="cq-brand" style="margin-bottom:8px;">{APP_TITLE}</div>
            <div style="color:#94a3b8; font-size:18.2px; margin-bottom:16px;">
                终端已启用访问密码保护，请输入密码登录。
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, col_mid, _ = st.columns([1.2, 1.6, 1.2])
    with col_mid:
        with st.form("cq_login_form", clear_on_submit=False):
            pwd_input = st.text_input(
                "访问密码",
                type="password",
                placeholder="输入登录密码",
                key="cq_login_pwd_input",
            )
            submitted = st.form_submit_button("🔐 登录终端", use_container_width=True)
            if submitted:
                if _verify_password(pwd_input):
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("密码错误，请重试。")
    return False


# ==================== 永久记忆（本地 JSON + URL Base64 元数据双写） ====================

def _atomic_write_json(path: str, payload: Any) -> None:
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        raise


def _encode_meta_b64(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_meta_b64(token: str) -> dict[str, Any]:
    try:
        if not token:
            return {}
        pad = "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode((token + pad).encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_store_disk() -> dict[str, Any]:
    try:
        if os.path.exists(WATCHLIST_STORE_FILE):
            with open(WATCHLIST_STORE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return {
                        "tickers": [str(t).strip().upper() for t in (data.get("tickers") or []) if str(t).strip()],
                        "names": dict(data.get("names") or {}),
                        "birthdays": dict(data.get("birthdays") or {}),
                        "notes": dict(data.get("notes") or {}),
                        "cleared": bool(data.get("cleared", False)),
                    }
    except Exception:
        pass
    return {"tickers": [], "names": {}, "birthdays": {}, "notes": {}, "cleared": False}


def _write_store_disk(payload: dict[str, Any]) -> None:
    try:
        _atomic_write_json(WATCHLIST_STORE_FILE, payload)
    except Exception:
        pass


def _sync_store_to_url(
    tickers: list[str],
    names: dict[str, str],
    birthdays: dict[str, str],
    notes: dict[str, str],
    cleared: bool,
) -> None:
    try:
        if not tickers and cleared:
            st.query_params["watchlist"] = ""
            st.query_params["meta"] = ""
            st.query_params["cleared"] = "1"
            return

        if "cleared" in st.query_params:
            del st.query_params["cleared"]
        st.query_params["watchlist"] = ",".join(tickers)
        meta_obj = {
            "n": {k: v for k, v in names.items() if k in tickers and v},
            "b": {k: v for k, v in birthdays.items() if k in tickers and v},
            "t": {k: v for k, v in notes.items() if k in tickers and v},
        }
        st.query_params["meta"] = _encode_meta_b64(meta_obj) if tickers else ""
    except Exception:
        pass

def _load_registry_fallback_tickers() -> list[str]:
    try:
        if not os.path.exists(COMPANY_REGISTRY_FILE):
            return []
        with open(COMPANY_REGISTRY_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return []
        skip = {"ANTHROPIC", "CBRS"}
        out: list[str] = []
        for sym, item in raw.items():
            key = str(sym or "").upper().strip()
            if not key or key in skip:
                continue
            if isinstance(item, dict) and (item.get("ipo_date") or item.get("birthday")):
                out.append(key)
        return out
    except Exception:
        return []
def _load_initial_store() -> dict[str, Any]:
    disk = _read_store_disk()
    url_cleared = False
    url_tickers: list[str] = []
    url_meta: dict[str, Any] = {}

    try:
        url_cleared = str(st.query_params.get("cleared", "")).strip() == "1"
        qp_val = st.query_params.get("watchlist", "")
        if isinstance(qp_val, list):
            qp_val = ",".join(qp_val)
        for raw_sym in str(qp_val or "").split(","):
            sym = raw_sym.strip().upper()
            if sym and sym not in url_tickers:
                url_tickers.append(sym)
        meta_raw = st.query_params.get("meta", "")
        if isinstance(meta_raw, list):
            meta_raw = meta_raw[0] if meta_raw else ""
        url_meta = _decode_meta_b64(str(meta_raw or ""))
    except Exception:
        pass

    if disk.get("cleared") and not url_tickers:
        return {"tickers": [], "names": {}, "birthdays": {}, "notes": {}, "cleared": True}
    if url_cleared and not url_tickers and not disk.get("tickers"):
        return {"tickers": [], "names": {}, "birthdays": {}, "notes": {}, "cleared": True}

    merged_tickers: list[str] = []
    for sym in url_tickers + list(disk.get("tickers") or []):
        s = str(sym or "").strip().upper()
        if s and s not in merged_tickers:
            merged_tickers.append(s)
    if not merged_tickers and not disk.get("cleared") and not url_cleared:
        merged_tickers = _load_registry_fallback_tickers()
    names = dict(disk.get("names") or {})
    birthdays = dict(disk.get("birthdays") or {})
    notes = dict(disk.get("notes") or {})

    for k, v in (url_meta.get("n") or {}).items():
        if str(v).strip():
            names[str(k).upper()] = str(v).strip()
    for k, v in (url_meta.get("b") or {}).items():
        if str(v).strip():
            birthdays[str(k).upper()] = str(v).strip()
    for k, v in (url_meta.get("t") or {}).items():
        if str(v).strip():
            notes[str(k).upper()] = str(v).strip()

    return {
        "tickers": merged_tickers,
        "names": names,
        "birthdays": birthdays,
        "notes": notes,
        "cleared": False if merged_tickers else bool(disk.get("cleared", False)),
    }


def _save_all_store(sync_url: bool = True) -> None:
    tickers = list(st.session_state.get("tickers") or [])
    names = dict(st.session_state.get("ticker_names") or {})
    birthdays = dict(st.session_state.get("ticker_birthdays") or {})
    notes = dict(st.session_state.get("ticker_notes") or {})
    cleared = bool(st.session_state.get("watchlist_cleared", False)) and len(tickers) == 0

    _write_store_disk(
        {
            "tickers": tickers,
            "names": names,
            "birthdays": birthdays,
            "notes": notes,
            "cleared": cleared,
        }
    )
    if sync_url:
        _sync_store_to_url(tickers, names, birthdays, notes, cleared)


def persist_ticker_and_meta(
    symbol: str,
    company_name: str = "",
    birthday: str = "",
    note: str = "",
) -> str | None:
    sym = str(symbol or "").strip().upper()
    if not sym:
        return None

    tickers = list(st.session_state.get("tickers") or [])
    if sym not in tickers:
        tickers.append(sym)
    st.session_state.tickers = tickers
    st.session_state.watchlist_cleared = False

    names = dict(st.session_state.get("ticker_names") or {})
    birthdays = dict(st.session_state.get("ticker_birthdays") or {})
    notes = dict(st.session_state.get("ticker_notes") or {})

    if company_name.strip():
        names[sym] = company_name.strip()
    if birthday.strip():
        birthdays[sym] = birthday.strip()
    if note.strip():
        notes[sym] = note.strip()

    st.session_state.ticker_names = names
    st.session_state.ticker_birthdays = birthdays
    st.session_state.ticker_notes = notes

    _save_all_store(sync_url=True)
    try:
        from ticker_onboarding import add_ticker_and_persist_profiles, normalize_symbol

        _sym = normalize_symbol(sym)
        if _sym:
            _store_cache = st.session_state.setdefault("p3_factors_21_cache", {})
            _slot = _store_cache.get(_sym) or {}
            if not _slot.get("factors_01_21_slots"):
                _res = add_ticker_and_persist_profiles(
                    _sym,
                    user_birth_year=1974,
                    user_wuxing="木",
                )
                _factors_raw = ((_res or {}).get("factor_profile") or {}).get("factors") or {}
                _slots_by_int = {
                    int(k): v for k, v in _factors_raw.items()
                    if str(k).isdigit() and isinstance(v, dict)
                }
                if _slots_by_int:
                    _store_cache.setdefault(_sym, {})["factors_01_21_slots"] = _slots_by_int
    except Exception:
        pass
    return sym


def remove_persisted_ticker(symbol: str) -> None:
    sym = str(symbol or "").strip().upper()
    tickers = [t for t in (st.session_state.get("tickers") or []) if t != sym]
    st.session_state.tickers = tickers

    names = dict(st.session_state.get("ticker_names") or {})
    birthdays = dict(st.session_state.get("ticker_birthdays") or {})
    notes = dict(st.session_state.get("ticker_notes") or {})
    names.pop(sym, None)
    birthdays.pop(sym, None)
    notes.pop(sym, None)
    st.session_state.ticker_names = names
    st.session_state.ticker_birthdays = birthdays
    st.session_state.ticker_notes = notes

    if tickers:
        if st.session_state.get("selected_ticker") == sym:
            st.session_state.selected_ticker = tickers[0]
            st.session_state.p2_active_ticker = tickers[0]
        st.session_state.watchlist_cleared = False
    else:
        st.session_state.selected_ticker = ""
        st.session_state.p2_active_ticker = ""
        st.session_state.watchlist_cleared = True

    _save_all_store(sync_url=True)


def clear_all_persisted_tickers() -> None:
    st.session_state.tickers = []
    st.session_state.ticker_names = {}
    st.session_state.ticker_birthdays = {}
    st.session_state.ticker_notes = {}
    st.session_state.selected_ticker = ""
    st.session_state.p2_active_ticker = ""
    st.session_state.watchlist_cleared = True
    _save_all_store(sync_url=True)


def init_state() -> None:
    if not bool(st.session_state.get("_store_initialized", False)):
        store = _load_initial_store()
        st.session_state.tickers = store["tickers"]
        st.session_state.ticker_names = store["names"]
        st.session_state.ticker_birthdays = store["birthdays"]
        st.session_state.ticker_notes = store["notes"]
        st.session_state.watchlist_cleared = store["cleared"]
        st.session_state._store_initialized = True

    st.session_state.setdefault("authenticated", False)
    st.session_state.setdefault("active_page", "1. Market Watch")
    initial_sym = st.session_state.tickers[0] if st.session_state.tickers else ""
    st.session_state.setdefault("selected_ticker", initial_sym)
    st.session_state.setdefault("p2_active_ticker", st.session_state.get("selected_ticker", initial_sym))
    st.session_state.setdefault("live_api_enabled", True)
    st.session_state.setdefault("refresh_nonce", 0)
    st.session_state.setdefault("crash_threshold_pct", DEFAULT_CRASH_THRESHOLD_PCT)
    st.session_state.setdefault("rsi_overbought_pct", DEFAULT_RSI_OVERBOUGHT)
    st.session_state.setdefault("show_all_move_alerts", True)
    st.session_state.setdefault("last_snapshot_sig", "")
    st.session_state.setdefault("last_snapshot_path", "")
    st.session_state.setdefault("mw_rows_by_symbol", {})


# ==================== gex-oi-snapshots 每日快照存储与仓库回读 ====================

def list_snapshot_dates() -> list[str]:
    if not os.path.isdir(SNAPSHOT_ROOT_DIR):
        return []
    dates: list[str] = []
    try:
        for entry in os.listdir(SNAPSHOT_ROOT_DIR):
            full_path = os.path.join(SNAPSHOT_ROOT_DIR, entry)
            json_path = os.path.join(full_path, f"gex_oi_{entry}.json")
            if os.path.isdir(full_path) and os.path.isfile(json_path):
                dates.append(entry)
    except Exception:
        return []
    return sorted(dates, reverse=True)


def load_snapshot_item(symbol: str, day_str: str) -> dict[str, Any] | None:
    target = str(symbol or "").strip().upper()
    d_str = str(day_str or "").strip()
    if not target or not d_str:
        return None
    json_path = os.path.join(SNAPSHOT_ROOT_DIR, d_str, f"gex_oi_{d_str}.json")
    if not os.path.exists(json_path):
        return None
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    for row in data.get("items") or []:
        if isinstance(row, dict) and str(row.get("symbol", "")).strip().upper() == target:
            return row
    return None


def load_latest_snapshot_items() -> dict[str, dict[str, Any]]:
    latest_path = os.path.join(SNAPSHOT_ROOT_DIR, "latest.json")
    data: dict[str, Any] | None = None
    if os.path.exists(latest_path):
        try:
            with open(latest_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = None
    if data is None:
        dates = list_snapshot_dates()
        if dates:
            day_path = os.path.join(SNAPSHOT_ROOT_DIR, dates[0], f"gex_oi_{dates[0]}.json")
            try:
                with open(day_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
            except Exception:
                data = None
    out: dict[str, dict[str, Any]] = {}
    for row in (data or {}).get("items") or []:
        if isinstance(row, dict) and row.get("symbol"):
            out[str(row["symbol"]).strip().upper()] = row
    return out


def save_daily_gex_oi_snapshot(
    rows: list[dict[str, Any]],
    opt_map: dict[str, dict[str, Any]],
    zodiac_map: dict[str, str],
    force: bool = False,
) -> tuple[bool, str]:
    if not rows:
        return False, "无快照数据可写入"

    now_dt = datetime.now()
    day_str = now_dt.strftime("%Y-%m-%d")
    ts_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    records: list[dict[str, Any]] = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper().strip()
        opt = opt_map.get(sym) or {}
        today_px = float(r.get("today") or 0.0)
        prev_px = float(r.get("prev") or 0.0)
        chg = round(today_px - prev_px, 4)
        pct_chg = round((chg / prev_px * 100.0) if prev_px > 0 else 0.0, 4)
        records.append(
            {
                "snapshot_date": day_str,
                "synced_at": ts_str,
                "symbol": sym,
                "name": r.get("name", sym),
                "src": r.get("src", "FB"),
                "earnings_date": r.get("earnings_date", "—"),
                "today": today_px,
                "prev": prev_px,
                "chg": chg,
                "pct_chg": pct_chg,
                "ma20": float(r.get("ma20") or 0.0),
                "ma50": float(r.get("ma50") or 0.0),
                "ma200": float(r.get("ma200") or 0.0),
                "pe": r.get("pe"),
                "hi52": float(r.get("hi52") or 0.0),
                "lo52": float(r.get("lo52") or 0.0),
                "rsi_14": float(r.get("rsi") or 50.0),
                "zodiac_wuxing": zodiac_map.get(sym, "—"),
                "opt_src": opt.get("src", "OPT-N/A"),
                "nearest_expiry": opt.get("nearest_expiry", "—"),
                "expirations": opt.get("expirations", []),
                "call_wall": opt.get("call_wall"),
                "put_wall": opt.get("put_wall"),
                "gex_proxy": opt.get("gex_proxy"),
                "pcr": opt.get("pcr"),
                "total_oi": int(opt.get("total_oi") or 0),
            }
        )

    sig = "|".join(
        f"{x['symbol']}:{x['today']}:{x['zodiac_wuxing']}:{x['total_oi']}:{x['call_wall']}:{x['put_wall']}"
        for x in records
    )
    if not force and st.session_state.get("last_snapshot_sig") == sig:
        return False, st.session_state.get("last_snapshot_path") or SNAPSHOT_ROOT_DIR

    day_dir = os.path.join(SNAPSHOT_ROOT_DIR, day_str)
    os.makedirs(day_dir, exist_ok=True)

    json_daily_path = os.path.join(day_dir, f"gex_oi_{day_str}.json")
    csv_daily_path = os.path.join(day_dir, f"gex_oi_{day_str}.csv")
    latest_json_path = os.path.join(SNAPSHOT_ROOT_DIR, "latest.json")

    payload = {
        "snapshot_date": day_str,
        "synced_at": ts_str,
        "count": len(records),
        "items": records,
    }

    try:
        _atomic_write_json(json_daily_path, payload)
        _atomic_write_json(latest_json_path, payload)

        flat_rows = [{k: v for k, v in rec.items() if k != "expirations"} for rec in records]
        pd.DataFrame(flat_rows).to_csv(csv_daily_path, index=False, encoding="utf-8-sig")

        st.session_state.last_snapshot_sig = sig
        st.session_state.last_snapshot_path = json_daily_path
        return True, json_daily_path
    except Exception as exc:
        return False, f"写入失败: {exc}"


# ==================== NASDAQ + Yahoo Finance 双轨行情与期权 ====================

def _parse_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        if isinstance(val, (int, float, np.number)):
            fv = float(val)
            return fv if np.isfinite(fv) else None
        s = str(val).strip().replace(",", "").replace("$", "").replace("£", "").replace("%", "")
        if not s or s.lower() in ("nan", "none", "null", "-", "—"):
            return None
        fv = float(s)
        return fv if np.isfinite(fv) else None
    except Exception:
        return None


def _fetch_nasdaq_quote(symbol: str) -> dict[str, Any] | None:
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
        last_sale = _parse_float(p_info.get("lastSalePrice"))
        if last_sale is None or last_sale <= 0:
            return None
        net_chg = _parse_float(p_info.get("netChange")) or 0.0
        prev_px = last_sale - net_chg if abs(net_chg) < last_sale * 0.8 else last_sale
        pe_v = _parse_float((ks.get("peRatio") or {}).get("value"))
        return {
            "name": str(data.get("companyName") or sym),
            "today": round(float(last_sale), 2),
            "prev": round(float(prev_px), 2),
            "pe": round(pe_v, 1) if pe_v is not None and pe_v > 0 else None,
        }
    except Exception:
        return None


def _calc_rsi_14(closes: pd.Series) -> float:
    if closes is None or len(closes) < 15:
        return 50.0
    deltas = closes.diff().dropna().to_numpy(dtype=float)
    if len(deltas) < 14:
        return 50.0
    gains = np.maximum(deltas, 0.0)
    losses = np.maximum(-deltas, 0.0)
    avg_g = float(np.mean(gains[:14]))
    avg_l = float(np.mean(losses[:14]))
    for i in range(14, len(deltas)):
        avg_g = (avg_g * 13 + gains[i]) / 14.0
        avg_l = (avg_l * 13 + losses[i]) / 14.0
    if avg_l == 0.0:
        return 50.0 if avg_g == 0.0 else 100.0
    rs = avg_g / avg_l
    return round(float(np.clip(100.0 - (100.0 / (1.0 + rs)), 0.0, 100.0)), 1)


def _row_from_snapshot_item(symbol: str, snap: dict[str, Any], custom_name: str = "") -> dict[str, Any]:
    sym = symbol.upper().strip()
    today_px = float(snap.get("today") or 0.0)
    prev_px = float(snap.get("prev") or today_px)
    return {
        "symbol": sym,
        "name": custom_name.strip() or str(snap.get("name") or sym),
        "earnings_date": str(snap.get("earnings_date") or "—"),
        "src": f"SNAP({snap.get('src') or 'DISK'})",
        "today": today_px,
        "prev": prev_px,
        "ma20": float(snap.get("ma20") or today_px),
        "ma50": float(snap.get("ma50") or today_px),
        "ma200": float(snap.get("ma200") or today_px),
        "pe": snap.get("pe"),
        "hi52": float(snap.get("hi52") or today_px),
        "lo52": float(snap.get("lo52") or today_px),
        "rsi": float(snap.get("rsi_14") or 50.0),
        "about": f"来自仓库快照 {snap.get('snapshot_date') or 'latest'} 的已存盘记录。",
    }


def _fallback_row(symbol: str, custom_name: str = "") -> dict[str, Any]:
    sym = symbol.upper().strip()
    latest_snaps = load_latest_snapshot_items()
    if sym in latest_snaps:
        return _row_from_snapshot_item(sym, latest_snaps[sym], custom_name=custom_name)

    seed = sum(ord(ch) for ch in sym) % 40
    base = round(80.0 + seed * 3.5, 2)
    prev = round(base * 1.012, 2)
    return {
        "symbol": sym,
        "name": custom_name.strip() or f"{sym} Equity",
        "earnings_date": "—",
        "src": "FB",
        "today": base,
        "prev": prev,
        "ma20": round(base * 1.02, 2),
        "ma50": round(base * 1.04, 2),
        "ma200": round(base * 0.96, 2),
        "pe": 22.5,
        "hi52": round(base * 1.25, 2),
        "lo52": round(base * 0.75, 2),
        "rsi": 48.0,
        "about": f"已永久记忆标的 {sym}（{custom_name.strip() or '自动获取名称'}）。",
    }


@st.cache_data(ttl=CACHE_TTL_SEC, show_spinner=False)
def fetch_dual_rail_quote(symbol: str, use_live: bool, nonce: int, custom_name: str = "") -> dict[str, Any]:
    _ = nonce
    sym = str(symbol or "").upper().strip()
    cname = str(custom_name or "").strip()
    fb = _fallback_row(sym, custom_name=cname)

    if not use_live:
        return fb

    nq_data = _fetch_nasdaq_quote(sym)

    if HAS_YF:
        try:
            tkr = yf.Ticker(sym)
            hist = tkr.history(period="1y")
            if hist is not None and not hist.empty and "Close" in hist:
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = [str(c[0]) for c in hist.columns]
                closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
                if len(closes) >= 2:
                    today_px = nq_data["today"] if nq_data else round(float(closes.iloc[-1]), 2)
                    prev_px = nq_data["prev"] if nq_data else round(float(closes.iloc[-2]), 2)
                    ma20 = round(float(closes.tail(20).mean()), 2)
                    ma50 = round(float(closes.tail(50).mean()), 2)
                    ma200 = round(float(closes.tail(200).mean()), 2)
                    hi52 = round(float(closes.tail(252).max()), 2)
                    lo52 = round(float(closes.tail(252).min()), 2)
                    rsi14 = _calc_rsi_14(closes)

                    pe_val: float | None = (nq_data or {}).get("pe") or fb.get("pe")
                    earn_str: str = "—"
                    name_str: str = cname or str((nq_data or {}).get("name") or sym)
                    about_str: str = str(fb.get("about") or "")

                    try:
                        info = tkr.info or {}
                        if not cname and not nq_data and (info.get("shortName") or info.get("longName")):
                            name_str = str(info.get("shortName") or info.get("longName"))
                        if pe_val is None:
                            pe_raw = info.get("trailingPE") or info.get("forwardPE")
                            if pe_raw is not None and np.isfinite(float(pe_raw)):
                                pe_val = round(float(pe_raw), 1)
                        if info.get("longBusinessSummary"):
                            about_str = str(info.get("longBusinessSummary"))[:240] + "..."
                    except Exception:
                        pass

                    try:
                        cal = tkr.calendar
                        if isinstance(cal, dict) and cal.get("Earnings Date"):
                            ed_list = cal["Earnings Date"]
                            if isinstance(ed_list, list) and len(ed_list) > 0:
                                earn_str = str(ed_list[0])[:10]
                        elif isinstance(cal, pd.DataFrame) and not cal.empty:
                            if "Earnings Date" in cal.index:
                                val = cal.loc["Earnings Date"].iloc[0]
                                earn_str = str(val)[:10]
                    except Exception:
                        pass

                    src_tag = "NQ+YH" if nq_data else "YH"
                    return {
                        "symbol": sym,
                        "name": name_str,
                        "earnings_date": earn_str,
                        "src": src_tag,
                        "today": today_px,
                        "prev": prev_px,
                        "ma20": ma20,
                        "ma50": ma50,
                        "ma200": ma200,
                        "pe": pe_val,
                        "hi52": hi52,
                        "lo52": lo52,
                        "rsi": rsi14,
                        "about": about_str,
                    }
        except Exception:
            pass

    if nq_data:
        out = dict(fb)
        out.update(
            {
                "name": cname or nq_data["name"],
                "today": nq_data["today"],
                "prev": nq_data["prev"],
                "pe": nq_data.get("pe") or out.get("pe"),
                "src": "NQ",
            }
        )
        return out

    return fb


def _fetch_yahoo_options_direct_api(symbol: str, spot_price: float) -> dict[str, Any] | None:
    sym = str(symbol or "").upper().strip()
    if not sym or "." in sym:
        return None
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }
    for host in ("query2.finance.yahoo.com", "query1.finance.yahoo.com"):
        url = f"https://{host}/v7/finance/options/{quote(sym)}"
        try:
            req = Request(url, headers=headers)
            with urlopen(req, timeout=4.5) as resp:
                if getattr(resp, "status", 200) != 200:
                    continue
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
            res_list = ((payload.get("optionChain") or {}).get("result")) or []
            if not res_list:
                continue
            item0 = res_list[0]
            exp_ts = item0.get("expirationDates") or []
            exps = [
                datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
                for ts in exp_ts[:8]
                if isinstance(ts, (int, float))
            ]
            if not exps:
                continue

            opts_blocks = item0.get("options") or []
            calls_raw = (opts_blocks[0].get("calls") or []) if opts_blocks else []
            puts_raw = (opts_blocks[0].get("puts") or []) if opts_blocks else []

            call_oi = 0.0
            put_oi = 0.0
            call_wall: float | None = None
            put_wall: float | None = None
            max_c_oi = 0.0
            max_p_oi = 0.0

            for c in calls_raw:
                oi = float(c.get("openInterest") or 0.0)
                st_px = float(c.get("strike") or 0.0)
                call_oi += oi
                if oi > max_c_oi and st_px > 0:
                    max_c_oi = oi
                    call_wall = st_px

            for p in puts_raw:
                oi = float(p.get("openInterest") or 0.0)
                st_px = float(p.get("strike") or 0.0)
                put_oi += oi
                if oi > max_p_oi and st_px > 0:
                    max_p_oi = oi
                    put_wall = st_px

            gex_proxy = round((call_oi - put_oi) * spot_price * 100.0 / 1e6, 2) if spot_price > 0 else None
            pcr = round(put_oi / call_oi, 2) if call_oi > 0 else None
            return {
                "available": True,
                "src": "YH-API",
                "nearest_expiry": exps[0],
                "expirations": exps,
                "call_wall": call_wall,
                "put_wall": put_wall,
                "gex_proxy": gex_proxy,
                "pcr": pcr,
                "total_oi": int(call_oi + put_oi),
            }
        except Exception:
            continue
    return None


@st.cache_data(ttl=CACHE_TTL_SEC, show_spinner=False)
def fetch_yahoo_options_summary(symbol: str, spot_price: float, use_live: bool, nonce: int) -> dict[str, Any]:
    _ = nonce
    sym = str(symbol or "").upper().strip()
    if use_live and spot_price > 0:
        if HAS_YF:
            try:
                tkr = yf.Ticker(sym)
                exps = list(tkr.options or [])
                if exps:
                    nearest_exp = exps[0]
                    chain = tkr.option_chain(nearest_exp)
                    calls = chain.calls
                    puts = chain.puts

                    call_oi = (
                        float(pd.to_numeric(calls.get("openInterest"), errors="coerce").fillna(0).sum())
                        if (calls is not None and not calls.empty)
                        else 0.0
                    )
                    put_oi = (
                        float(pd.to_numeric(puts.get("openInterest"), errors="coerce").fillna(0).sum())
                        if (puts is not None and not puts.empty)
                        else 0.0
                    )

                    call_wall: float | None = None
                    put_wall: float | None = None
                    if calls is not None and not calls.empty and "strike" in calls and "openInterest" in calls:
                        c_oi = pd.to_numeric(calls["openInterest"], errors="coerce").fillna(0)
                        if c_oi.max() > 0:
                            call_wall = float(calls.loc[c_oi.idxmax(), "strike"])
                    if puts is not None and not puts.empty and "strike" in puts and "openInterest" in puts:
                        p_oi = pd.to_numeric(puts["openInterest"], errors="coerce").fillna(0)
                        if p_oi.max() > 0:
                            put_wall = float(puts.loc[p_oi.idxmax(), "strike"])

                    gex_proxy = round((call_oi - put_oi) * spot_price * 100.0 / 1e6, 2)
                    pcr = round(put_oi / call_oi, 2) if call_oi > 0 else None
                    return {
                        "available": True,
                        "src": "YH-OPT",
                        "nearest_expiry": nearest_exp,
                        "expirations": exps[:8],
                        "call_wall": call_wall,
                        "put_wall": put_wall,
                        "gex_proxy": gex_proxy,
                        "pcr": pcr,
                        "total_oi": int(call_oi + put_oi),
                    }
            except Exception:
                pass

        direct_opt = _fetch_yahoo_options_direct_api(sym, spot_price)
        if direct_opt is not None:
            return direct_opt

    latest_snaps = load_latest_snapshot_items()
    snap = latest_snaps.get(sym)
    if snap:
        return {
            "available": bool(snap.get("total_oi")),
            "src": f"SNAP-{snap.get('opt_src') or 'DISK'}",
            "nearest_expiry": snap.get("nearest_expiry") or "—",
            "expirations": list(snap.get("expirations") or []),
            "call_wall": snap.get("call_wall"),
            "put_wall": snap.get("put_wall"),
            "gex_proxy": snap.get("gex_proxy"),
            "pcr": snap.get("pcr"),
            "total_oi": int(snap.get("total_oi") or 0),
        }

    return {
        "available": False,
        "src": "OPT-N/A",
        "nearest_expiry": "—",
        "expirations": [],
        "call_wall": None,
        "put_wall": None,
        "gex_proxy": None,
        "pcr": None,
        "total_oi": 0,
    }


def _try_google_translate(text: str, host: str = "translate.googleapis.com") -> str | None:
    url = (
        f"https://{host}/translate_a/single"
        f"?client=gtx&sl=auto&tl=zh-CN&dt=t&q={quote(text)}"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "*/*",
    }
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=4.5) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        if isinstance(data, list) and data and isinstance(data[0], list):
            translated = "".join(
                str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0]
            ).strip()
            if translated and translated.lower() != text.lower():
                return translated
    except Exception:
        return None
    return None


def _try_mymemory_translate(text: str) -> str | None:
    url = f"https://api.mymemory.translated.net/get?q={quote(text)}&langpair=en|zh-CN"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=4.5) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        resp_data = payload.get("responseData") if isinstance(payload, dict) else None
        if isinstance(resp_data, dict):
            translated = str(resp_data.get("translatedText") or "").strip()
            if translated and "MYMEMORY WARNING" not in translated.upper() and translated.lower() != text.lower():
                return translated
    except Exception:
        return None
    return None


@st.cache_data(ttl=86400, show_spinner=False)
def translate_en_to_zh(text: str) -> str:
    clean_text = str(text or "").strip()
    if not clean_text:
        return ""
    zh_chars = sum(1 for ch in clean_text if "\u4e00" <= ch <= "\u9fff")
    if zh_chars >= 4:
        return clean_text

    for host in ("translate.googleapis.com", "clients5.google.com"):
        res = _try_google_translate(clean_text, host=host)
        if res:
            return res

    mm_res = _try_mymemory_translate(clean_text)
    if mm_res:
        return mm_res

    return clean_text


@st.cache_data(ttl=CACHE_TTL_SEC, show_spinner=False)
def fetch_ticker_news(symbol: str, use_live: bool, nonce: int) -> list[dict[str, str]]:
    _ = nonce
    sym = str(symbol or "").upper().strip()
    if use_live and HAS_YF:
        try:
            raw_news = yf.Ticker(sym).news or []
            parsed: list[dict[str, str]] = []
            for item in raw_news[:5]:
                content = (
                    item.get("content")
                    if isinstance(item, dict) and isinstance(item.get("content"), dict)
                    else item
                )
                title_en = str((content or {}).get("title") or "").strip()
                pub_date = str((content or {}).get("pubDate") or "")[:16].replace("T", " ")
                provider = ""
                prov_obj = (content or {}).get("provider")
                if isinstance(prov_obj, dict):
                    provider = str(prov_obj.get("displayName") or "")
                if title_en:
                    title_zh = translate_en_to_zh(title_en)
                    parsed.append(
                        {
                            "title_zh": title_zh,
                            "title_en": title_en,
                            "time": pub_date or "近期",
                            "source": provider or "Yahoo Finance",
                        }
                    )
            if parsed:
                return parsed
        except Exception:
            pass

    return [
        {
            "title_zh": f"{sym} 盘面与期权到期仓位监控中（每10分钟自动同步至 gex-oi-snapshots）",
            "title_en": "",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source": "双轨监控",
        }
    ]


# ==================== 全屏与样式定义（所有字体放大 30%） ====================

def inject_terminal_styles() -> None:
    st.markdown(
        """
        <style>
        html, body, .stApp {
            background-color: #040d21 !important;
            color: #f8fafc !important;
            font-size: 18.2px !important;
            margin: 0 !important;
            padding: 0 !important;
            width: 100vw !important;
            overflow-x: hidden !important;
        }
        p, span, div, label, li, button, input, textarea, select, code {
            font-size: inherit;
        }
        header[data-testid="stHeader"],
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        #MainMenu,
        footer {
            display: none !important;
            height: 0 !important;
        }
        section.main > div.block-container,
        div[data-testid="stMainBlockContainer"],
        div[data-testid="stAppViewBlockContainer"],
        .block-container {
            max-width: 100% !important;
            width: 100% !important;
            padding-top: 0.75rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 1.0rem !important;
            padding-right: 1.0rem !important;
            margin: 0 !important;
        }
        .cq-login-box {
            max-width: 560px;
            margin: 56px auto 12px auto;
            background-color: #071633;
            border: 1px solid #1e3a8a;
            border-radius: 10px;
            padding: 26px 28px 14px 28px;
            text-align: center;
        }
        .cq-header-bar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 6px 4px 12px 4px;
            border-bottom: 1px solid #13284c;
            margin-bottom: 12px;
            line-height: 1.25;
        }
        .cq-brand {
            font-size: 36.4px !important;
            font-weight: 800;
            letter-spacing: 0.5px;
            color: #f8fafc;
            line-height: 1.2;
        }
        .cq-sync {
            font-size: 16.9px !important;
            color: #94a3b8;
            font-family: monospace;
        }
        .cq-section-title {
            font-size: 33.8px !important;
            font-weight: 800;
            color: #f8fafc;
            margin: 6px 0 10px 0;
            line-height: 1.25;
        }
        .cq-section-sub {
            font-size: 18.2px !important;
            color: #38bdf8;
            font-weight: 600;
        }
        .cq-breaking-box {
            background-color: #260d14;
            border: 1.5px solid #9f1239;
            border-radius: 8px;
            padding: 14px 18px;
            margin: 10px 0 12px 0;
            color: #f8fafc;
            font-size: 17.5px !important;
        }
        .cq-breaking-title {
            font-size: 19.5px !important;
            font-weight: 800;
            color: #fbbf24;
            margin-bottom: 8px;
        }
        .cq-breaking-item {
            padding: 4px 0;
            line-height: 1.45;
            color: #f1f5f9;
        }
        .cq-breaking-sym {
            display: inline-block;
            background-color: #1e293b;
            color: #e2e8f0;
            font-weight: 700;
            padding: 1px 7px;
            border-radius: 4px;
            margin-right: 6px;
            font-family: monospace;
        }
        .cq-snap-bar {
            background-color: #07193b;
            border: 1px solid #1e3a8a;
            border-radius: 6px;
            padding: 9px 14px;
            font-size: 15.6px !important;
            color: #93c5fd;
            margin-top: 6px;
            font-family: monospace;
        }
        .cq-info-card {
            background-color: #071633;
            border: 1px solid #162e59;
            border-radius: 8px;
            padding: 16px 18px;
            margin-top: 10px;
            font-size: 18.2px !important;
        }
        .cq-info-label {
            color: #93c5fd;
            font-size: 15.6px !important;
            text-transform: uppercase;
            margin-bottom: 8px;
            font-weight: 700;
        }
        .cq-news-row {
            padding: 10px 0;
            border-bottom: 1px solid #11254a;
            font-size: 18.2px !important;
        }
        .cq-news-row:last-child {
            border-bottom: none;
        }
        .mw-table-wrap {
            width: 100%;
            overflow-x: auto;
            border: 1px solid #13284c;
            border-radius: 6px;
            background-color: #051129;
            margin-top: 8px;
        }
        table.cq-mw-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 18.2px !important;
            font-variant-numeric: tabular-nums;
        }
        table.cq-mw-table thead th {
            background-color: #07193b;
            color: #cbd5e1;
            font-weight: 700;
            padding: 12px 12px;
            text-align: right;
            border-bottom: 1px solid #1b3563;
            white-space: nowrap;
            font-size: 18.2px !important;
        }
        table.cq-mw-table thead th:nth-child(1),
        table.cq-mw-table thead th:nth-child(2),
        table.cq-mw-table thead th:nth-child(3),
        table.cq-mw-table thead th:nth-child(4),
        table.cq-mw-table thead th:nth-child(16) {
            text-align: left;
        }
        table.cq-mw-table tbody td {
            padding: 11px 12px;
            text-align: right;
            border-bottom: 1px solid #0d1f40;
            color: #e2e8f0;
            white-space: nowrap;
            font-size: 18.2px !important;
        }
        table.cq-mw-table tbody td:nth-child(1) {
            text-align: left;
            font-weight: 800;
            color: #38bdf8;
        }
        table.cq-mw-table tbody td:nth-child(2) {
            text-align: left;
            color: #f8fafc;
            font-weight: 600;
        }
        table.cq-mw-table tbody td:nth-child(3) {
            text-align: left;
            color: #cbd5e1;
        }
        table.cq-mw-table tbody td:nth-child(4) {
            text-align: left;
            color: #60a5fa;
            font-weight: 700;
        }
        table.cq-mw-table tbody td:nth-child(16) {
            text-align: left;
            color: #fbbf24;
            font-weight: 700;
        }
        .cell-pos {
            background-color: #15803d;
            color: #ffffff !important;
            font-weight: 700;
            border-radius: 3px;
        }
        .cell-neg {
            background-color: #b91c1c;
            color: #ffffff !important;
            font-weight: 700;
            border-radius: 3px;
        }
        .cell-crash {
            background-color: #dc2626;
            color: #fef08a !important;
            font-weight: 800;
            border-radius: 3px;
        }
        .cell-rsi-warn {
            background-color: #b45309;
            color: #ffffff !important;
            font-weight: 700;
            border-radius: 3px;
        }
        .cell-rsi-low {
            background-color: #166534;
            color: #ffffff !important;
            font-weight: 700;
            border-radius: 3px;
        }
        div[data-testid="stButton"] > button {
            background-color: #0b2452;
            color: #e2e8f0;
            border: 1px solid #1d4ed8;
            border-radius: 6px;
            font-weight: 700;
            font-size: 18.2px !important;
            min-height: 46px;
        }
        div[data-testid="stButton"] > button:hover {
            background-color: #13387a;
            border-color: #3b82f6;
        }
        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input {
            font-size: 18.2px !important;
            min-height: 46px;
        }
        div[data-testid="stToggle"] label p {
            font-size: 18.2px !important;
        }
        div[data-testid="stMarkdownContainer"] p,
        div[data-testid="stMarkdownContainer"] li {
            font-size: 18.2px !important;
        }
        div[data-testid="stMarkdownContainer"] h3 {
            font-size: 23.4px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ==================== 个股涨跌跳出栏 + 突发事件监控跳出栏 ====================

def _render_threshold_and_breaking_bar(
    tickers: list[str],
    rows: list[dict[str, Any]],
    use_live: bool,
    nonce: int,
) -> tuple[float, float]:
    col_t1, col_t2, col_t3, _ = st.columns([1.2, 1.2, 1.5, 2.1], gap="medium")
    with col_t1:
        crash_th = float(
            st.number_input(
                "突发大跌阈值 (%)",
                min_value=-50.0,
                max_value=0.0,
                value=float(st.session_state.get("crash_threshold_pct", DEFAULT_CRASH_THRESHOLD_PCT)),
                step=0.5,
                key="mw_crash_threshold_input",
            )
        )
        st.session_state.crash_threshold_pct = crash_th

    with col_t2:
        rsi_th = float(
            st.number_input(
                "超买 RSI 阈值",
                min_value=50.0,
                max_value=95.0,
                value=float(st.session_state.get("rsi_overbought_pct", DEFAULT_RSI_OVERBOUGHT)),
                step=1.0,
                key="mw_rsi_threshold_input",
            )
        )
        st.session_state.rsi_overbought_pct = rsi_th

    with col_t3:
        show_all_moves = st.toggle(
            "显示全部涨跌跳出栏",
            value=bool(st.session_state.get("show_all_move_alerts", True)),
            key="mw_show_all_moves_toggle",
        )
        st.session_state.show_all_move_alerts = show_all_moves

    up_th = abs(crash_th)
    names_map = st.session_state.get("ticker_names") or {}
    move_alerts: list[tuple[str, str, str, float, float, float, str]] = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper().strip()
        ccy = _currency_symbol(sym)
        cname = str(names_map.get(sym) or r.get("name") or sym)
        today_px = float(r.get("today") or 0.0)
        prev_px = float(r.get("prev") or 0.0)
        chg = today_px - prev_px
        pct = (chg / prev_px * 100.0) if prev_px > 0 else 0.0
        rsi_v = float(r.get("rsi") or 50.0)

        hit_reasons: list[str] = []
        if pct <= crash_th:
            hit_reasons.append(f"大跌触发(≤{crash_th:.1f}%)")
        elif pct >= up_th:
            hit_reasons.append(f"大涨触发(≥+{up_th:.1f}%)")
        if rsi_v >= rsi_th:
            hit_reasons.append(f"超买RSI≥{rsi_th:.0f}")

        if hit_reasons or show_all_moves:
            tag_txt = " · ".join(hit_reasons) if hit_reasons else ("上涨" if pct >= 0 else "下跌")
            move_alerts.append((sym, ccy, cname, today_px, chg, pct, tag_txt))

    if move_alerts:
        move_items_html = "".join(
            f"<div class='cq-breaking-item'>"
            f"• <span class='cq-breaking-sym'>{sym}</span> {cname} "
            f"现价 <b>{ccy}{px:.2f}</b> · "
            f"<span style='color:{'#4ade80' if p >= 0 else '#f87171'}; font-weight:700;'>"
            f"{c:+.2f} ({p:+.2f}%)</span> · "
            f"<span style='color:#fbbf24;'>{tag}</span>"
            f"</div>"
            for sym, ccy, cname, px, c, p, tag in move_alerts
        )
        st.markdown(
            f"""
            <div class="cq-breaking-box" style="background-color:#091a36; border-color:#2563eb;">
                <div class="cq-breaking-title" style="color:#38bdf8;">
                    📈 个股涨跌监控跳出栏（共 {len(move_alerts)} 支 · 涨跌阈值 ±{up_th:.1f}% / 超买 RSI ≥ {rsi_th:.0f}）
                </div>
                {move_items_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

    news_alerts: list[tuple[str, str]] = []
    for sym in tickers:
        news_items = fetch_ticker_news(sym, use_live=use_live, nonce=nonce)
        if news_items:
            top_n = news_items[0]
            headline = str(top_n.get("title_zh") or top_n.get("title_en") or "").strip()
            if headline:
                news_alerts.append((sym, headline))

    if news_alerts:
        items_html = "".join(
            f"<div class='cq-breaking-item'>• <span class='cq-breaking-sym'>{sym}</span>"
            f"突发新消息：{headline}</div>"
            for sym, headline in news_alerts
        )
        st.markdown(
            f"""
            <div class="cq-breaking-box">
                <div class="cq-breaking-title">⚠️ 今日突发事件监控跳出栏（共 {len(news_alerts)} 条提醒）</div>
                {items_html}
            </div>
            """,
            unsafe_allow_html=True,
        )
    return crash_th, rsi_th


def _render_selected_stock_panel(
    selected_sym: str,
    row_map: dict[str, dict[str, Any]],
    opt_map: dict[str, dict[str, Any]],
    zodiac_map: dict[str, str],
    use_live: bool,
    nonce: int,
) -> None:
    sym = selected_sym.upper().strip()
    ccy = _currency_symbol(sym)
    names = st.session_state.get("ticker_names") or {}
    row = row_map.get(sym) or _fallback_row(sym, custom_name=str(names.get(sym) or ""))
    opt = opt_map.get(sym) or {}
    birthdays = st.session_state.get("ticker_birthdays") or {}
    notes = st.session_state.get("ticker_notes") or {}
    display_name = str(names.get(sym) or row.get("name") or sym)
    zw_txt = zodiac_map.get(sym, "—")

    st.markdown(f"### 📌 个股档案、生肖五行与新闻监控 — `{sym}`（{display_name}）")
    col_about, col_opt, col_news = st.columns([1.05, 1.0, 1.05], gap="medium")

    with col_about:
        bday_val = get_founding_date(sym, custom_birthdays=birthdays) or "未设置"
        note_val = notes.get(sym, "无备注")
        st.markdown(
            f"""
            <div class="cq-info-card">
                <div class="cq-info-label">关于个股 / 生肖五行 / 备注</div>
                <div style="margin-bottom:8px; color:#e2e8f0;">{row.get('about', '')}</div>
                <div style="color:#94a3b8;">
                    <b>公司名称：</b><span style="color:#f8fafc; font-weight:700;">{display_name}</span><br/>
                    <b>生肖五行：</b><span style="color:#fbbf24; font-weight:700;">{zw_txt}</span> &nbsp;·&nbsp;
                    <b>行情源：</b>{row.get('src', 'FB')}<br/>
                    <b>出生/成立日：</b>{bday_val} &nbsp;·&nbsp;
                    <b>RSI(14)：</b>{row.get('rsi', 50.0):.1f}
                </div>
                <div style="color:#cbd5e1; margin-top:6px;">
                    <b>交易备注：</b>{note_val}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander(f"✏️ 编辑 {sym} 名称 / 出生日 / 备注 或移除标的"):
            with st.form(key=f"edit_meta_form_{sym}"):
                new_name = st.text_input("公司/标的名称", value=display_name)
                new_bday = st.text_input(
                    "出生/成立日 (YYYY-MM-DD)",
                    value="" if bday_val == "未设置" else bday_val,
                )
                new_note = st.text_input(
                    "个股备注",
                    value="" if note_val == "无备注" else note_val,
                )
                c_save, c_del = st.columns(2)
                saved = c_save.form_submit_button("💾 保存档案", use_container_width=True)
                deleted = c_del.form_submit_button("🗑️ 从列表移除", use_container_width=True)
                if saved:
                    persist_ticker_and_meta(sym, company_name=new_name, birthday=new_bday, note=new_note)
                    st.success(f"已永久保存 {sym} 信息")
                    st.rerun()
                if deleted:
                    remove_persisted_ticker(sym)
                    st.rerun()

    with col_opt:
        cw_txt = f"{ccy}{float(opt['call_wall']):.2f}" if opt.get("call_wall") is not None else "—"
        pw_txt = f"{ccy}{float(opt['put_wall']):.2f}" if opt.get("put_wall") is not None else "—"
        gex_txt = f"{float(opt['gex_proxy']):+.2f}M" if opt.get("gex_proxy") is not None else "—"
        pcr_txt = f"{float(opt['pcr']):.2f}" if opt.get("pcr") is not None else "—"
        exp_list_txt = "、".join(opt.get("expirations") or []) or "—"
        st.markdown(
            f"""
            <div class="cq-info-card">
                <div class="cq-info-label">Yahoo Finance 期权到期、OI 与 GEX 概览</div>
                <div style="color:#f8fafc; margin-bottom:6px;">
                    <b>最近到期日：</b><code>{opt.get('nearest_expiry', '—')}</code> &nbsp;·&nbsp;
                    <b>总 OI：</b>{int(opt.get('total_oi') or 0):,}
                </div>
                <div style="color:#cbd5e1; margin-bottom:6px;">
                    <b>Call Wall：</b>{cw_txt} &nbsp;|&nbsp;
                    <b>Put Wall：</b>{pw_txt}<br/>
                    <b>GEX 代理：</b>{gex_txt} &nbsp;|&nbsp;
                    <b>P/C OI：</b>{pcr_txt}
                </div>
                <div style="color:#94a3b8; word-break:break-word;">
                    <b>近期到期日序列：</b>{exp_list_txt}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_news:
        news_list = fetch_ticker_news(sym, use_live=use_live, nonce=nonce)
        news_html_parts = [
            "<div class='cq-info-card'><div class='cq-info-label'>最新个股新闻监控（中文翻译）</div>"
        ]
        for n in news_list:
            en_sub = (
                f"<div style='color:#94a3b8; font-size:14.5px; margin-top:3px;'>{n['title_en']}</div>"
                if n.get("title_en") and n.get("title_en") != n.get("title_zh")
                else ""
            )
            news_html_parts.append(
                f"<div class='cq-news-row'>"
                f"<div style='color:#f8fafc; font-weight:700;'>{n['title_zh']}</div>"
                f"{en_sub}"
                f"<div style='color:#64748b; font-size:14.5px; margin-top:4px;'>{n['source']} · {n['time']}</div>"
                f"</div>"
            )
        news_html_parts.append("</div>")
        st.markdown("".join(news_html_parts), unsafe_allow_html=True)


# ==================== 1. Market Watch 页面（每 10 分钟自动更新 + 存快照） ====================

@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_market_watch_page() -> None:
    st.markdown(
        '<div class="cq-section-title">Market Watch <span class="cq-section-sub">· 每10分钟自动更新 · NASDAQ + Yahoo 双轨 · 永久记忆</span></div>',
        unsafe_allow_html=True,
    )

    c_inp1, c_inp_name, c_inp2, c_btn_add, c_btn_ref, c_btn_clr = st.columns(
        [1.8, 1.8, 1.6, 1.15, 1.15, 1.0], gap="small"
    )
    with c_inp1:
        new_ticker = st.text_input(
            "股票代码",
            placeholder="代码 (如 PLTR, BP.L)",
            label_visibility="collapsed",
            key="mw_new_ticker_input",
        )
    with c_inp_name:
        new_name = st.text_input(
            "公司名称可选",
            placeholder="公司名称(可选,自动记)",
            label_visibility="collapsed",
            key="mw_new_name_input",
        )
    with c_inp2:
        new_bday = st.text_input(
            "出生日可选",
            placeholder="生日 YYYY-MM-DD",
            label_visibility="collapsed",
            key="mw_new_bday_input",
        )
    if st.button("ADD TICKER", key="mw_add_ticker_btn", use_container_width=True):
                added = persist_ticker_and_meta(new_ticker, company_name=new_name, birthday=new_bday)
                if added:
                    try:
                        add_ticker_and_persist_profiles(added)
                    except Exception as e:
                        st.warning(f"档案/21因子缓存补全跳过：{e}")
                    st.cache_data.clear()
                    st.session_state.selected_ticker = added
                    st.session_state.p2_active_ticker = added
                    st.rerun()
    with c_btn_ref:
        if st.button("REFRESH", key="mw_manual_refresh_btn", use_container_width=True):
            st.cache_data.clear()
            st.session_state.refresh_nonce = int(st.session_state.get("refresh_nonce", 0)) + 1
            st.rerun()
    with c_btn_clr:
        if st.button("CLEAR ALL", key="mw_clear_all_btn", use_container_width=True):
            clear_all_persisted_tickers()
            st.rerun()

    use_live = bool(st.session_state.get("live_api_enabled", True))
    nonce = int(st.session_state.get("refresh_nonce", 0))
    tickers: list[str] = list(st.session_state.get("tickers") or [])
    names_map: dict[str, str] = dict(st.session_state.get("ticker_names") or {})
    birthdays: dict[str, str] = dict(st.session_state.get("ticker_birthdays") or {})

    snap_dates = list_snapshot_dates()
    if not tickers:
        st.info("当前监控列表已清空。在上方输入「股票代码 + 公司名称(可选) + 生日 YYYY-MM-DD」后点击 ADD TICKER，系统将永久记住并自动计算五行生肖。")
        if snap_dates:
            latest_items = load_latest_snapshot_items()
            st.caption(f"仓库内检测到历史快照：{snap_dates[0]}（共 {len(latest_items)} 支历史记录，可随时重新添加代码回读）。")
        return

    rows: list[dict[str, Any]] = [
        fetch_dual_rail_quote(
            sym,
            use_live=use_live,
            nonce=nonce,
            custom_name=str(names_map.get(sym) or ""),
        )
        for sym in tickers
    ]
    names_changed = False
    for r in rows:
        sym = r["symbol"]
        if names_map.get(sym):
            r["name"] = names_map[sym]
        elif r.get("name") and r["name"] != sym:
            names_map[sym] = str(r["name"])
            names_changed = True
        st.session_state[f"dual_rail_quote_{sym}"] = dict(r)
    if names_changed:
        st.session_state.ticker_names = names_map
        _save_all_store(sync_url=False)

    row_map = {r["symbol"]: r for r in rows}
    st.session_state["mw_rows_by_symbol"] = {
        str(r.get("symbol") or "").upper().strip(): dict(r)
        for r in rows
        if isinstance(r, dict) and r.get("symbol")
    }

    opt_map: dict[str, dict[str, Any]] = {
        r["symbol"]: fetch_yahoo_options_summary(
            r["symbol"], float(r.get("today") or 0.0), use_live=use_live, nonce=nonce
        )
        for r in rows
    }

    zodiac_map: dict[str, str] = {
        r["symbol"]: calc_zodiac_wuxing(r["symbol"], custom_bday=birthdays.get(r["symbol"], ""))
        for r in rows
    }

    saved_now, snap_path = save_daily_gex_oi_snapshot(rows, opt_map, zodiac_map, force=False)
    cur_snap_path = snap_path if saved_now else (st.session_state.get("last_snapshot_path") or snap_path)
    st.session_state["last_snapshot_path"] = cur_snap_path
    st.markdown(
        f'<div class="cq-snap-bar">💾 gex-oi-snapshots 同步状态：{"已写入最新快照" if saved_now else "当日快照已就绪"} · <code>{cur_snap_path}</code></div>',
        unsafe_allow_html=True,
    )

    crash_th, rsi_th = _render_threshold_and_breaking_bar(
        tickers=tickers,
        rows=rows,
        use_live=use_live,
        nonce=nonce,
    )

    body_html: list[str] = []
    for r in rows:
        sym = r["symbol"]
        cname = str(names_map.get(sym) or r.get("name") or sym)
        earn = r.get("earnings_date") or "—"
        today_px = float(r.get("today") or 0.0)
        prev_px = float(r.get("prev") or 0.0)
        chg = today_px - prev_px
        pct = (chg / prev_px * 100.0) if prev_px > 0 else 0.0

        ma20 = float(r.get("ma20") or 0.0)
        ma50 = float(r.get("ma50") or 0.0)
        ma200 = float(r.get("ma200") or 0.0)
        hi52 = float(r.get("hi52") or 0.0)
        lo52 = float(r.get("lo52") or 0.0)
        rsi14 = float(r.get("rsi") or 50.0)
        zw_cell = zodiac_map.get(sym, "—")

        if pct <= crash_th:
            chg_cls = "cell-crash"
        elif chg >= 0:
            chg_cls = "cell-pos"
        else:
            chg_cls = "cell-neg"

        if rsi14 >= rsi_th:
            rsi_cls = "cell-rsi-warn"
        elif rsi14 <= 35.0:
            rsi_cls = "cell-rsi-low"
        else:
            rsi_cls = ""

        body_html.append(
            f"<tr>"
            f"<td>{sym}</td>"
            f"<td>{cname}</td>"
            f"<td>{earn}</td>"
            f"<td>{today_px:.2f}</td>"
            f"<td>{prev_px:.2f}</td>"
            f"<td class='{chg_cls}'>{chg:+.2f}</td>"
            f"<td class='{chg_cls}'>{pct:+.2f}%</td>"
            f"<td>{ma20:.2f}</td>"
            f"<td>{ma50:.2f}</td>"
            f"<td>{ma200:.2f}</td>"
            f"<td>{hi52:.2f}</td>"
            f"<td>{lo52:.2f}</td>"
            f"<td class='{rsi_cls}'>{rsi14:.1f}</td>"
            f"<td>{zw_cell}</td>"
            f"</tr>"
        )

    table_html = (
        "<div class='mw-table-wrap'><table class='cq-mw-table'><thead><tr>"
        "<th>CODE</th><th>公司名称</th><th>财报日</th><th>TODAY</th><th>PREV</th>"
        "<th>CHG</th><th>% CHG</th><th>MA20</th><th>MA50</th><th>MA200</th>"
        "<th>52W HI</th><th>52W LO</th><th>RSI (14)</th><th>生肖五行</th>"
        "</tr></thead><tbody>"
        + "".join(body_html)
        + "</tbody></table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)

    st.markdown(
        "<div style='margin-top:12px; color:#94a3b8;'>点击下方个股查看「关于信息 · 生肖五行与期权 · 中文新闻监控」：</div>",
        unsafe_allow_html=True,
    )
    cols_per_row = min(len(tickers), 6) if tickers else 1
    for i in range(0, len(tickers), cols_per_row):
        b_cols = st.columns(cols_per_row, gap="small")
        for idx, sym in enumerate(tickers[i : i + cols_per_row]):
            is_sel = sym == st.session_state.get("selected_ticker")
            label = f"● {sym}" if is_sel else sym
            if b_cols[idx].button(label, key=f"mw_pick_{sym}", use_container_width=True):
                st.session_state.selected_ticker = sym
                st.session_state.p2_active_ticker = sym
                st.rerun()

    selected_sym = str(st.session_state.get("selected_ticker") or tickers[0])
    _render_selected_stock_panel(selected_sym, row_map, opt_map, zodiac_map, use_live=use_live, nonce=nonce)


# ==================== 第 2 & 第 3 页面（真实模块接入 + 历史快照互通） ====================

def _call_page_renderer(fn: Callable[..., Any], sym: str, quote_data: dict[str, Any] | None = None) -> None:
    try:
        sig = inspect.signature(fn)
        params = [
            p for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        if len(params) >= 2:
            fn(symbol=sym, quote_data=quote_data)
        else:
            fn(sym)
    except TypeError:
        fn(sym)


def render_stock_analysis_page(
    symbol: str,
    factor_radar_hook: Callable[[str], dict[str, Any]] | None = None,
) -> None:
    sym = str(symbol or "").upper().strip()
    if sym:
        st.session_state["p2_active_ticker"] = sym
        st.session_state["selected_ticker"] = sym

    names_map = st.session_state.get("ticker_names") or {}
    active_quote = (
        st.session_state.get(f"dual_rail_quote_{sym}")
        or (st.session_state.get("mw_rows_by_symbol") or {}).get(sym)
    )
    if active_quote is None and sym:
        dates = list_snapshot_dates()
        if dates:
            snap_item = load_snapshot_item(sym, dates[0])
            if snap_item:
                active_quote = _row_from_snapshot_item(sym, snap_item, custom_name=str(names_map.get(sym) or ""))
                st.session_state[f"dual_rail_quote_{sym}"] = dict(active_quote)

    if HAS_P2_MODULE and callable(render_14_factor_radar_page):
        _call_page_renderer(render_14_factor_radar_page, sym, active_quote)
    else:
                st.markdown(f'<div class="cq-section-title">Stock Analysis – {sym or "未选择"}</div>', unsafe_allow_html=True)
                st.info("未检测到外部模块 `page_14_factor_radar.py`，已展示共享行情与快照数据。")
                st.caption(f"HAS_P2_MODULE={HAS_P2_MODULE}, render_14_factor_radar_page={render_14_factor_radar_page!r}")
                st.info("未检测到外部模块 `page_14_factor_radar.py`，已展示共享行情与快照数据。")
                st.caption(f"HAS_P2_MODULE={HAS_P2_MODULE}, render_14_factor_radar_page={render_14_factor_radar_page!r}")
                if "_P2_IMPORT_ERR" in globals() and _P2_IMPORT_ERR:
                    st.code(_P2_IMPORT_ERR)
                if active_quote:
                    st.json(active_quote)
                if factor_radar_hook is not None and sym:
                    st.json(factor_radar_hook(sym))

def _render_options_page_bridge(symbol: str) -> None:
    sym = str(symbol or "").upper().strip()
    if sym:
        st.session_state["selected_ticker"] = sym
        st.session_state["p2_active_ticker"] = sym

    if HAS_P3_MODULE and callable(render_options_intelligence_page):
        _call_page_renderer(render_options_intelligence_page, sym)
    else:
        st.markdown(f'<div class="cq-section-title">Options Intelligence — {sym or "未选择"}</div>', unsafe_allow_html=True)
        st.info("未检测到外部模块 `page_options_intelligence.py`，已展示仓库最新快照。")
        st.info("未检测到外部模块 `page_options_intelligence.py`，已展示仓库最新快照。")
        if "_P3_IMPORT_ERR" in globals() and _P3_IMPORT_ERR:
            st.error(f"P3 导入失败: {_P3_IMPORT_ERR}")
            st.code(_P3_IMPORT_TB)
        dates = list_snapshot_dates()
        dates = list_snapshot_dates()
        if sym and dates:
            snap = load_snapshot_item(sym, dates[0])
            if snap:
                st.json(snap)


# ==================== 顶部导航栏与主入口 ====================

def _render_top_nav() -> None:
    now_str = datetime.now().strftime("%b %d, %Y %H:%M:%S")
    st.markdown(
        f"""
        <div class="cq-header-bar">
            <div class="cq-brand">{APP_TITLE}</div>
            <div class="cq-sync">Auto-Sync 10m · {now_str} · NQ+YH → gex-oi-snapshots</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    nav_items = ["1. Market Watch", "2. Stock Analysis", "3. Options Intelligence"]
    current_page = str(st.session_state.get("active_page") or nav_items[0])

    c1, c2, c3, c4, c5 = st.columns([2.0, 2.0, 2.0, 1.3, 1.0], gap="small")
    for col_box, page_name in zip([c1, c2, c3], nav_items):
        with col_box:
            btn_label = f"▶ {page_name}" if current_page == page_name else page_name
            if st.button(btn_label, key=f"nav_btn_{page_name}", use_container_width=True):
                st.session_state.active_page = page_name
                st.rerun()

    with c4:
        live_val = st.toggle(
            "启用行情接口",
            value=bool(st.session_state.get("live_api_enabled", True)),
            key="top_live_api_toggle",
        )
        if live_val != bool(st.session_state.get("live_api_enabled", True)):
            st.session_state.live_api_enabled = live_val
            st.rerun()

    with c5:
        if st.button("退出", key="top_logout_btn", use_container_width=True):
            st.session_state.authenticated = False
            st.rerun()


def main() -> None:
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    inject_terminal_styles()
    init_state()

    if not _render_login_gate():
        return

    _render_top_nav()

    page = str(st.session_state.get("active_page") or "1. Market Watch")
    selected_sym = str(st.session_state.get("selected_ticker") or "")

    if page == "1. Market Watch":
        render_market_watch_page()
    elif page == "2. Stock Analysis":
        render_stock_analysis_page(selected_sym, factor_radar_hook=None)
    elif page == "3. Options Intelligence":
        _render_options_page_bridge(selected_sym)


if __name__ == "__main__":
    main()
