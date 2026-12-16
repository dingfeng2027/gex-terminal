from __future__ import annotations

from datetime import date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

try:
    import yfinance as yf

    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    HAS_PLOTLY = True
except Exception:
    go = None
    make_subplots = None
    HAS_PLOTLY = False


# ==================== 常量、历法与命理引擎 ====================

P3_CACHE_TTL_SEC = 600

P3_STOCK_ELEMENT_DB: dict[str, str] = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "AMZN": "土", "WMT": "土", "COST": "土", "CAT": "土", "HD": "土",
}

P3_KNOWN_FOUNDING_DATES: dict[str, str] = {
    "AAPL": "1976-04-01",
    "MSFT": "1975-04-04",
    "GOOGL": "1998-09-04",
    "AMZN": "1994-07-05",
    "META": "2004-02-04",
    "NVDA": "1993-04-05",
    "TSLA": "2003-07-01",
    "AMD": "1969-05-01",
    "TSM": "1987-02-21",
}

_P3_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
_P3_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_P3_GAN_WUXING = {
    "甲": "木", "乙": "木",
    "丙": "火", "丁": "火",
    "戊": "土", "己": "土",
    "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}
_P3_ZHI_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}
_P3_ZHI_ANIMAL = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}
_P3_CLASH_MAP = {
    "子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅",
    "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳",
}
_P3_TRIAD_MAP = {
    "寅": {"午", "戌"}, "午": {"寅", "戌"}, "戌": {"寅", "午"},
    "申": {"子", "辰"}, "子": {"申", "辰"}, "辰": {"申", "子"},
    "巳": {"酉", "丑"}, "酉": {"巳", "丑"}, "丑": {"巳", "酉"},
    "亥": {"卯", "未"}, "卯": {"亥", "未"}, "未": {"亥", "卯"},
}
_P3_SIX_HARMONY = {
    "子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯",
    "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午",
}
_P3_GEN = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
_P3_CTL = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
_P3_WUXING_XI_JI = {
    "木": ("木/水", "金"),
    "火": ("木/火", "水"),
    "土": ("火/土", "木"),
    "金": ("土/金", "火"),
    "水": ("金/水", "土"),
}
_P3_SOLAR_TERMS = [
    (1, 5, "小寒", "丑", 11), (2, 4, "立春", "寅", 0), (3, 6, "惊蛰", "卯", 1), (4, 5, "清明", "辰", 2),
    (5, 5, "立夏", "巳", 3), (6, 6, "芒种", "午", 4), (7, 7, "小暑", "未", 5), (8, 7, "立秋", "申", 6),
    (9, 7, "白露", "酉", 7), (10, 8, "寒露", "戌", 8), (11, 7, "立冬", "亥", 9), (12, 7, "大雪", "子", 10),
]


def _p3_inject_css() -> None:
    st.markdown(
        """
        <style>
        .sa-kpi-card {
            background: #0b1220;
            border: 1px solid #1e293b;
            border-radius: 10px;
            padding: 12px 14px;
            text-align: center;
            margin-top: 8px;
        }
        .sa-kpi-label {
            color: #94a3b8;
            font-size: 15px;
            font-weight: 700;
        }
        .sa-kpi-val {
            color: #f8fafc;
            font-size: 24px;
            font-weight: 900;
            margin-top: 3px;
        }
        .sa-sub-header {
            background: #07193b;
            border-left: 5px solid #38bdf8;
            border-radius: 8px;
            padding: 12px 16px;
            margin: 16px 0 10px 0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
        }
        .sa-vol-panel {
            background: #0b1220;
            border: 1px solid #1e293b;
            border-radius: 10px;
            padding: 14px;
        }
        .sa-vol-card {
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 8px;
            padding: 12px 14px;
            margin-bottom: 10px;
        }
        .sa-green-banner {
            background: #052e16;
            border: 1px solid #16a34a;
            color: #86efac;
            padding: 12px 16px;
            border-radius: 8px;
            font-weight: 800;
            font-size: 16px;
            margin-top: 8px;
        }
        .sa-red-banner {
            background: #3b0a0a;
            border: 1px solid #dc2626;
            color: #fecaca;
            padding: 12px 16px;
            border-radius: 8px;
            font-weight: 800;
            font-size: 16px;
            margin-bottom: 10px;
        }
        .sa-matrix-table {
            width: 100%;
            border-collapse: collapse;
            background: #ffffff;
            color: #0f172a;
            font-size: 15px;
        }
        .sa-matrix-table th, .sa-matrix-table td {
            border: 1px solid #cbd5e1;
            padding: 7px 9px;
            text-align: center;
            vertical-align: middle;
        }
        .sa-matrix-table th {
            background: #f1f5f9;
        }
        .sa-col-today {
            background: #fef9c3 !important;
        }
        .sa-em-plus {
            background: #eff6ff;
            color: #1d4ed8;
            font-weight: 900;
            font-size: 15px;
        }
        .sa-em-minus {
            background: #fef2f2;
            color: #b91c1c;
            font-weight: 900;
            font-size: 15px;
        }
        .sa-match-table {
            width: 100%;
            border-collapse: collapse;
            background: #0b1220;
            color: #f8fafc;
            font-size: 14px;
        }
        .sa-match-table th, .sa-match-table td {
            border: 1px solid #1e293b;
            padding: 8px 6px;
            text-align: center;
            vertical-align: middle;
        }
        .sa-match-table th {
            background: #07193b;
            color: #e2e8f0;
            font-weight: 800;
        }
        .sa-clash-cell {
            background: #7f1d1d !important;
            color: #fecaca !important;
            font-weight: 900;
        }
        .sa-good-cell {
            background: #064e3b;
            color: #a7f3d0;
            font-weight: 800;
        }
        .sa-caution-cell {
            background: #451a03;
            color: #fde68a;
            font-weight: 700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _p3_parse_date(val: str) -> date | None:
    s = str(val or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except Exception:
            continue
    return None


def _p3_add_months(d: date, months: int) -> date:
    month_idx = (d.year * 12 + (d.month - 1)) + months
    y = month_idx // 12
    m = (month_idx % 12) + 1
    next_month_first = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    last_day = (next_month_first - timedelta(days=1)).day
    return date(y, m, min(d.day, last_day))


def _p3_year_pillar(dt: date) -> tuple[str, str, str, str]:
    y = dt.year
    # 立春前归入上一年干支
    eff_y = y - 1 if (dt.month, dt.day) < (2, 4) else y
    gan = _P3_GAN[(eff_y - 4) % 10]
    zhi = _P3_ZHI[(eff_y - 4) % 12]
    el = _P3_GAN_WUXING[gan]
    animal = _P3_ZHI_ANIMAL[zhi]
    return f"{gan}{zhi}", zhi, el, animal


def _p3_month_state(dt: date, stock_el: str, user_branch: str, user_fav_el: str) -> dict[str, Any]:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, _tn, br, off) in enumerate(_P3_SOLAR_TERMS):
        if (m, d) >= (tm, td):
            ti = i
            by = y if i >= 1 else y - 1
    _tm, _td, _tn, br, off = _P3_SOLAR_TERMS[ti]
    ysi = (by - 4) % 10
    stc = _P3_GAN[((ysi % 5) * 2 + 2 + off) % 10]
    gz = f"{stc}{br}月"
    m_br_el = _P3_ZHI_WUXING[br]

    is_clash = (_P3_CLASH_MAP.get(user_branch) == br) or (br == "子" and stc == "庚")
    is_triad = br in _P3_TRIAD_MAP.get(user_branch, set())
    is_six = _P3_SIX_HARMONY.get(user_branch) == br

    if is_clash:
        tag = "冲"
    elif is_triad:
        tag = "三合旺"
    elif is_six:
        tag = "六合顺"
    else:
        tag = "平稳"

    if _P3_GEN.get(m_br_el) == stock_el or m_br_el == stock_el:
        el_fit = "匹配"
    elif _P3_CTL.get(m_br_el) == stock_el:
        el_fit = "受克"
    else:
        el_fit = "偏弱"

    fav_hit = (m_br_el in user_fav_el) or (_P3_GAN_WUXING[stc] in user_fav_el)
    if is_clash:
        suit = "不宜买"
    elif el_fit == "匹配" and (fav_hit or is_triad or is_six):
        suit = "适合买"
    elif el_fit == "受克" and not fav_hit:
        suit = "暂不买"
    else:
        suit = "可分批"

    return {
        "gz": gz,
        "m_br_el": m_br_el,
        "tag": tag,
        "is_clash": is_clash,
        "el_fit": el_fit,
        "suit": suit,
    }


def _p3_calc_ganzhi(symbol: str, custom_bday: str = "") -> dict[str, str]:
    sym = str(symbol or "NVDA").upper().strip()
    src_label = "手动校准"
    dt = _p3_parse_date(custom_bday)
    if dt is None and sym in P3_KNOWN_FOUNDING_DATES:
        dt = _p3_parse_date(P3_KNOWN_FOUNDING_DATES[sym])
        src_label = "内置出生日"
    if dt is None:
        dt = date(2000, 1, 1)
        src_label = "默认基准"

    delta_days = (dt - date(1900, 1, 1)).days
    gan = _P3_GAN[delta_days % 10]
    zhi = _P3_ZHI[(delta_days + 10) % 12]
    wx = P3_STOCK_ELEMENT_DB.get(sym) or _P3_GAN_WUXING.get(gan, "火")
    xi, ji = _P3_WUXING_XI_JI.get(wx, ("木/火", "水"))
    return {
        "bday_str": dt.strftime("%Y-%m-%d"),
        "src_label": src_label,
        "day_pillar": f"{gan}{zhi}",
        "element": wx,
        "xi": xi,
        "ji": ji,
    }


# ==================== 仓库快照读取（过去3个交易日，无则留空） ====================

def _p3_load_repo_past3_days(symbol: str, today_dt: date) -> list[dict[str, Any]]:
    """
    从自有快照仓库目录读取过去 3 个交易日数据。
    若今天仓库尚无对应快照，返回空列表（页面对应格留空显示 '—'，等明天有数据再填入）。
    """
    sym = str(symbol or "").upper().strip()
    candidate_dirs = [
        Path("data/gex-oi-snapshots"),
        Path("gex-oi-snapshots"),
        Path("snapshots"),
    ]
    records: list[dict[str, Any]] = []

    for base_dir in candidate_dirs:
        if not base_dir.exists() or not base_dir.is_dir():
            continue
        json_files = sorted(base_dir.rglob("*.json"), reverse=True)
        for jf in json_files:
            if sym.lower() not in jf.name.lower() and "snapshot" not in jf.name.lower() and jf.parent.name.upper() != sym:
                continue
            try:
                payload = json.loads(jf.read_text(encoding="utf-8"))
                rows = payload.get(sym) if isinstance(payload, dict) and sym in payload else payload
                if isinstance(rows, dict):
                    rows = [rows]
                if isinstance(rows, list):
                    for item in rows:
                        if not isinstance(item, dict):
                            continue
                        dt_obj = _p3_parse_date(str(item.get("date") or item.get("trade_date") or ""))
                        if dt_obj is None or dt_obj >= today_dt:
                            continue
                        high_px = item.get("high")
                        low_px = item.get("low")
                        close_px = item.get("close")
                        if high_px is not None and low_px is not None and close_px is not None:
                            records.append({
                                "dt": dt_obj,
                                "high": round(float(high_px), 2),
                                "low": round(float(low_px), 2),
                                "close": round(float(close_px), 2),
                            })
            except Exception:
                continue
        if records:
            break

    if not records:
        return []

    dedup: dict[date, dict[str, Any]] = {}
    for r in sorted(records, key=lambda x: x["dt"]):
        dedup[r["dt"]] = r
    return list(dedup.values())[-3:]


# ==================== 行情、历史波动分档与多到期日期权链 ====================

def _p3_extract_side_top3(df: pd.DataFrame | None) -> tuple[float | None, list[tuple[float, int]], pd.DataFrame]:
    if df is None or df.empty or "strike" not in df or "openInterest" not in df:
        return None, [], pd.DataFrame(columns=["strike", "openInterest", "impliedVolatility"])
    sub = df.copy()
    sub["strike"] = pd.to_numeric(sub["strike"], errors="coerce")
    sub["openInterest"] = pd.to_numeric(sub["openInterest"], errors="coerce").fillna(0)
    sub["impliedVolatility"] = pd.to_numeric(sub.get("impliedVolatility", 0.35), errors="coerce").fillna(0.35)
    sub = sub.dropna(subset=["strike"])
    ranked = sub[sub["openInterest"] > 0].sort_values("openInterest", ascending=False)
    if ranked.empty:
        return None, [], sub
    wall = float(ranked.iloc[0]["strike"])
    top3 = [(float(r["strike"]), int(r["openInterest"])) for _, r in ranked.head(3).iterrows()]
    return wall, top3, sub


def _p3_calc_max_pain(calls_df: pd.DataFrame, puts_df: pd.DataFrame, fallback_spot: float) -> float:
    strikes = sorted(
        set(calls_df["strike"].dropna().tolist()) | set(puts_df["strike"].dropna().tolist())
    )
    if not strikes:
        return round(fallback_spot, 2)
    c_map = calls_df.groupby("strike")["openInterest"].sum().to_dict()
    p_map = puts_df.groupby("strike")["openInterest"].sum().to_dict()

    best_k = strikes[0]
    min_pain = float("inf")
    for test_k in strikes:
        call_pain = sum(max(0.0, test_k - k) * oi for k, oi in c_map.items())
        put_pain = sum(max(0.0, k - test_k) * oi for k, oi in p_map.items())
        tot = call_pain + put_pain
        if tot < min_pain:
            min_pain = tot
            best_k = float(test_k)
    return round(best_k, 2)


@st.cache_data(ttl=P3_CACHE_TTL_SEC, show_spinner=False)
def _p3_fetch_price_series(symbol: str, timeframe: str, spot_price: float, use_live: bool, nonce: int) -> tuple[pd.DataFrame, bool]:
    _ = nonce
    sym = str(symbol or "NVDA").upper().strip()
    tf_map = {
        "1日": ("5d", "30m"),
        "1星期": ("5d", "1h"),
        "1个月": ("1mo", "1d"),
        "3个月": ("3mo", "1d"),
        "6个月": ("6mo", "1d"),
        "1年": ("1y", "1d"),
        "全部": ("2y", "1wk"),
    }
    period, interval = tf_map.get(timeframe, ("6mo", "1d"))
    if use_live and HAS_YF:
        try:
            df = yf.Ticker(sym).history(period=period, interval=interval)
            if df is not None and not df.empty and "Close" in df:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = [str(c[0]) for c in df.columns]
                out = pd.DataFrame({
                    "dt": pd.to_datetime(df.index).tz_localize(None),
                    "close": pd.to_numeric(df["Close"], errors="coerce"),
                }).dropna()
                if timeframe == "1日" and len(out) > 16:
                    out = out.tail(16)
                if len(out) >= 4:
                    return out.reset_index(drop=True), True
        except Exception:
            pass

    n_pts = 90 if timeframe in ("3个月", "6个月", "1年", "全部") else 32
    rng = np.random.default_rng(sum(ord(c) for c in f"p3_{sym}_{timeframe}"))
    path = np.cumprod(1.0 + rng.normal(0.001, 0.022, size=n_pts))
    path = path / path[-1] * max(spot_price, 10.0)
    end_dt = datetime.now()
    return (
        pd.DataFrame({
            "dt": [end_dt - timedelta(days=(n_pts - 1 - i) * (1 if n_pts <= 35 else 3)) for i in range(n_pts)],
            "close": np.round(path, 2),
        }),
        False,
    )


@st.cache_data(ttl=P3_CACHE_TTL_SEC, show_spinner=False)
def _p3_calc_hist_vol_tiers(symbol: str, spot_price: float, use_live: bool, nonce: int) -> dict[str, Any]:
    _ = nonce
    sym = str(symbol or "NVDA").upper().strip()
    closes: np.ndarray | None = None
    lows: np.ndarray | None = None
    is_live_vol = False

    if use_live and HAS_YF:
        try:
            df_1y = yf.Ticker(sym).history(period="1y", interval="1d")
            if df_1y is not None and not df_1y.empty and "Close" in df_1y:
                if isinstance(df_1y.columns, pd.MultiIndex):
                    df_1y.columns = [str(c[0]) for c in df_1y.columns]
                c_ser = pd.to_numeric(df_1y["Close"], errors="coerce").dropna()
                if len(c_ser) >= 20:
                    closes = c_ser.to_numpy(dtype=float)
                    if "Low" in df_1y:
                        l_ser = pd.to_numeric(df_1y["Low"], errors="coerce").reindex(c_ser.index).fillna(c_ser)
                        lows = l_ser.to_numpy(dtype=float)
                    else:
                        lows = closes.copy()
                    is_live_vol = True
        except Exception:
            pass

    if closes is not None and len(closes) >= 20 and lows is not None:
        s_close = pd.Series(closes)
        s_low = pd.Series(lows)
        dd_3d = ((s_close.rolling(3).max() - s_low) / s_close.rolling(3).max()).dropna()
        dd_5d = ((s_close.rolling(5).max() - s_low) / s_close.rolling(5).max()).dropna()
        dd_10d = ((s_close.rolling(10).max() - s_low) / s_close.rolling(10).max()).dropna()

        raw_d1 = float(np.quantile(dd_3d, 0.72)) if len(dd_3d) > 0 else 0.035
        raw_d2 = float(np.quantile(dd_5d, 0.82)) if len(dd_5d) > 0 else 0.068
        raw_d3 = float(np.quantile(dd_10d, 0.90)) if len(dd_10d) > 0 else 0.110
    else:
        rng = np.random.default_rng(sum(ord(ch) for ch in f"vol_{sym}"))
        vol_scale = float(rng.uniform(0.85, 1.35))
        raw_d1 = 0.032 * vol_scale
        raw_d2 = 0.064 * vol_scale
        raw_d3 = 0.105 * vol_scale

    d1 = round(float(np.clip(raw_d1, 0.025, 0.055)), 4)
    d2 = round(float(np.clip(max(raw_d2, d1 + 0.025), 0.055, 0.105)), 4)
    d3 = round(float(np.clip(max(raw_d3, d2 + 0.032), 0.095, 0.160)), 4)

    tiers = []
    specs = [
        (1, "第 1 档 · 常规回踩", "试探底仓 · 仓位 25%", d1, 25, "#38bdf8"),
        (2, "第 2 档 · 深度波动", "中枢承接 · 仓位 25%", d2, 25, "#f59e0b"),
        (3, "第 3 档 · 极端风控", "深水重拳 · 仓位 30%", d3, 30, "#f87171"),
    ]
    for idx_t, name_t, desc_t, drop_r, alloc_pct, accent_col in specs:
        buy_px = round(spot_price * (1.0 - drop_r), 2)
        tp_px = round(buy_px * (1.0 + drop_r), 2)
        tiers.append({
            "tier": idx_t,
            "name": name_t,
            "desc": desc_t,
            "drop_pct": round(drop_r * 100.0, 2),
            "tp_pct": round(drop_r * 100.0, 2),
            "alloc_pct": alloc_pct,
            "buy_px": buy_px,
            "tp_px": tp_px,
            "accent": accent_col,
        })

    return {
        "is_live_vol": is_live_vol,
        "tiers": tiers,
        "stop20_px": round(spot_price * 0.80, 2),
    }


@st.cache_data(ttl=P3_CACHE_TTL_SEC, show_spinner=False)
def _p3_fetch_options_detail(symbol: str, spot_price: float, use_live: bool, nonce: int) -> dict[str, Any]:
    _ = nonce
    sym = str(symbol or "NVDA").upper().strip()
    today_dt = datetime.now().date()

    if use_live and spot_price > 0 and HAS_YF:
        try:
            tkr = yf.Ticker(sym)
            exps = list(tkr.options or [])
            if exps:
                target_exps = exps[:8]
                by_exp: dict[str, dict[str, Any]] = {}
                first_valid: dict[str, Any] | None = None

                for exp_str in target_exps:
                    try:
                        chain = tkr.option_chain(exp_str)
                        cw_e, top3_c_e, c_clean = _p3_extract_side_top3(chain.calls)
                        pw_e, top3_p_e, p_clean = _p3_extract_side_top3(chain.puts)
                        if cw_e and pw_e:
                            mp_e = _p3_calc_max_pain(c_clean, p_clean, spot_price)
                            exp_d = _p3_parse_date(exp_str) or (today_dt + timedelta(days=7))
                            dte = max(1, (exp_d - today_dt).days)
                            atm_c = c_clean.iloc[(c_clean["strike"] - spot_price).abs().argsort()[:2]]
                            atm_p = p_clean.iloc[(p_clean["strike"] - spot_price).abs().argsort()[:2]]
                            iv_vals = pd.concat([atm_c["impliedVolatility"], atm_p["impliedVolatility"]]).dropna()
                            atm_iv = float(iv_vals.median()) if not iv_vals.empty and float(iv_vals.median()) > 0.02 else 0.38
                            em_move = spot_price * atm_iv * np.sqrt(dte / 365.0)
                            item = {
                                "call_wall": cw_e,
                                "put_wall": pw_e,
                                "max_pain": mp_e,
                                "top3_calls": top3_c_e,
                                "top3_puts": top3_p_e,
                                "em_plus": round(spot_price + em_move, 2),
                                "em_minus": round(max(0.5, spot_price - em_move), 2),
                            }
                            by_exp[exp_str] = item
                            if first_valid is None:
                                first_valid = item
                    except Exception:
                        continue

                if first_valid is not None:
                    return {
                        "is_live": True,
                        "call_wall": first_valid["call_wall"],
                        "put_wall": first_valid["put_wall"],
                        "max_pain": first_valid["max_pain"],
                        "top3_calls": first_valid["top3_calls"],
                        "top3_puts": first_valid["top3_puts"],
                        "expirations": target_exps,
                        "by_exp": by_exp,
                    }
        except Exception:
            pass

    step = 5.0 if spot_price >= 100 else (2.5 if spot_price >= 40 else 1.0)
    base_k = round(spot_price / step) * step
    cw_est = round(base_k + step * 2, 2)
    pw_est = round(max(step, base_k - step * 2), 2)
    return {
        "is_live": False,
        "call_wall": cw_est,
        "put_wall": pw_est,
        "max_pain": round((cw_est + pw_est) / 2.0, 2),
        "top3_calls": [(cw_est, 17284), (round(cw_est * 0.96, 1), 10759), (round(cw_est * 1.04, 1), 9134)],
        "top3_puts": [(pw_est, 7555), (round(pw_est * 1.03, 1), 6825), (round(pw_est * 0.92, 1), 5120)],
        "expirations": [],
        "by_exp": {},
    }


# ==================== 矩阵渲染（图 2 格式：折线图嵌入 EM+ 与 EM- 之间） ====================

def _p3_render_embedded_matrix_line_chart(
    columns_spec: list[dict[str, Any]],
    spot: float,
    chart_key: str,
    include_past_ohlc: bool = False,
) -> None:
    if not HAS_PLOTLY:
        return
    x_labels = [c["date_label"] for c in columns_spec]
    cw_vals = [c["cw_val"] for c in columns_spec]
    mp_vals = [c["mp_val"] for c in columns_spec]
    pw_vals = [c["pw_val"] for c in columns_spec]

    fig = go.Figure()
    fig.add_hline(y=spot, line_color="#475569", line_width=1.6)
    for idx, c in enumerate(columns_spec):
        if c.get("is_today"):
            fig.add_vrect(
                x0=max(0, idx - 0.5),
                x1=min(len(x_labels) - 1, idx + 0.5),
                fillcolor="rgba(250, 204, 21, 0.25)",
                line_width=0,
            )

    if include_past_ohlc:
        hist_x = [c["date_label"] for c in columns_spec if c.get("is_hist") and c.get("hist_close") is not None]
        hist_c = [c["hist_close"] for c in columns_spec if c.get("is_hist") and c.get("hist_close") is not None]
        hist_h = [c["hist_high"] for c in columns_spec if c.get("is_hist") and c.get("hist_high") is not None]
        hist_l = [c["hist_low"] for c in columns_spec if c.get("is_hist") and c.get("hist_low") is not None]
        if hist_x and hist_c:
            fig.add_trace(
                go.Scatter(
                    x=hist_x,
                    y=hist_c,
                    mode="lines+markers+text",
                    name="股价",
                    text=[f"{v:.1f}" for v in hist_c],
                    textposition="top center",
                    line=dict(color="#0f172a", width=2.2),
                    marker=dict(size=7, color="#0f172a"),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=hist_x,
                    y=hist_h,
                    mode="lines+text",
                    name="高/低",
                    text=[f"高{v:.1f}" for v in hist_h],
                    textposition="top right",
                    line=dict(color="#64748b", width=1.4, dash="dot"),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=hist_x,
                    y=hist_l,
                    mode="lines+text",
                    name="低",
                    showlegend=False,
                    text=[f"低{v:.1f}" for v in hist_l],
                    textposition="bottom right",
                    line=dict(color="#64748b", width=1.4, dash="dot"),
                )
            )

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=cw_vals,
            mode="lines+markers+text",
            name="Call墙",
            text=[f"{v:g}" if v is not None else "" for v in cw_vals],
            textposition="top center",
            line=dict(color="#15803d", width=2.6),
            marker=dict(size=8, color="#15803d"),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=mp_vals,
            mode="lines+markers+text",
            name="Max Pain",
            text=[f"{v:g}" if v is not None else "" for v in mp_vals],
            textposition="top center",
            line=dict(color="#2563eb", width=2.6),
            marker=dict(size=8, color="#2563eb"),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=pw_vals,
            mode="lines+markers+text",
            name="Put墙",
            text=[f"{v:g}" if v is not None else "" for v in pw_vals],
            textposition="bottom center",
            line=dict(color="#b91c1c", width=2.6),
            marker=dict(size=8, color="#b91c1c"),
        )
    )

    y_candidates = [v for v in (cw_vals + mp_vals + pw_vals + [spot]) if v is not None]
    if include_past_ohlc:
        for c in columns_spec:
            for k in ("hist_high", "hist_low", "hist_close"):
                if c.get(k) is not None:
                    y_candidates.append(float(c[k]))
    y_lo = min(y_candidates) * 0.90 if y_candidates else spot * 0.85
    y_hi = max(y_candidates) * 1.12 if y_candidates else spot * 1.15

    fig.update_layout(
        height=310,
        margin=dict(l=52, r=24, t=26, b=24),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a", size=15),
        showlegend=False,
        xaxis=dict(showgrid=True, gridcolor="#e2e8f0", tickfont=dict(size=14)),
        yaxis=dict(range=[y_lo, y_hi], showgrid=True, gridcolor="#e2e8f0", tickfont=dict(size=14)),
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


def _p3_render_matrix_fig2_style(
    spot: float,
    default_top3_calls: list[tuple[float, int]],
    default_top3_puts: list[tuple[float, int]],
    columns_spec: list[dict[str, Any]],
    chart_key: str,
    include_past_ohlc: bool = False,
) -> None:
    """将折线图嵌入 EM+ 与 EM- 之间，严格匹配图 2 格式。"""
    th_cells = [f"<th style='font-size:15px;'>{columns_spec[0]['corner_title']}</th>"]
    for col in columns_spec:
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        th_cells.append(
            f"<th{cls}>"
            f"<div style='font-size:17px; font-weight:900;'>{col['date_label']}</div>"
            f"<div style='font-size:14px; font-weight:700; color:#334155;'>{col['sub_label']}</div>"
            f"<div style='font-size:14px; font-weight:900; color:#1d4ed8;'>{col['cw_label']}</div>"
            f"</th>"
        )

    call_cells = ["<td style='font-weight:900; background:#f8fafc; font-size:15px;'>上3档 Call</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist") and not col.get("has_repo_data"):
            call_cells.append(f"<td{cls} style='color:#64748b; font-weight:700;'>—</td>")
        elif col.get("is_hist") and col.get("has_repo_data"):
            c_txt = col.get("repo_call_summary") or "—"
            call_cells.append(f"<td{cls} style='font-weight:800;'>{c_txt}</td>")
        else:
            col_calls = col.get("top3_calls")
            lines = []
            if col_calls:
                for rank_i, (k_px, oi_val) in enumerate(col_calls[:3]):
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:14px; {bg}'>"
                        f"<b>{k_px:g}</b><span>{oi_val:,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.08
                for rank_i, (k_px, base_oi) in enumerate(default_top3_calls[:3]):
                    adj_k = round(k_px + (idx - 3) * (2.5 if spot >= 100 else 1.0), 1)
                    adj_oi = int(base_oi * mult * (1.15 - rank_i * 0.1))
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:14px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            call_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    em_plus_cells = ["<td class='sa-em-plus'>EM +</td>"] + [
        (
            "<td style='color:#64748b; font-weight:700;'>—</td>"
            if (col.get("is_hist") and not col.get("has_repo_data"))
            else f"<td class='sa-em-plus'>EM+ ${col['em_plus']:.2f}</td>"
        )
        for col in columns_spec
    ]

    # 上半段：表头 + 上3档 Call + EM +
    top_html = (
        "<div style='overflow-x:auto; border-radius:6px 6px 0 0;'>"
        "<table class='sa-matrix-table'><thead><tr>" + "".join(th_cells) + "</tr></thead><tbody>"
        "<tr>" + "".join(call_cells) + "</tr>"
        "<tr>" + "".join(em_plus_cells) + "</tr>"
        "</tbody></table></div>"
    )
    st.markdown(top_html, unsafe_allow_html=True)

    # 中间段：嵌入走势对比图
    _p3_render_embedded_matrix_line_chart(
        columns_spec,
        spot,
        chart_key=chart_key,
        include_past_ohlc=include_past_ohlc,
    )

    # 下半段：EM - + 下3档 Put
    em_minus_cells = ["<td class='sa-em-minus'>EM -</td>"] + [
        (
            "<td style='color:#64748b; font-weight:700;'>—</td>"
            if (col.get("is_hist") and not col.get("has_repo_data"))
            else f"<td class='sa-em-minus'>EM- ${col['em_minus']:.2f}</td>"
        )
        for col in columns_spec
    ]
    put_cells = ["<td style='font-weight:900; background:#f8fafc; font-size:15px;'>下3档 Put</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist") and not col.get("has_repo_data"):
            put_cells.append(f"<td{cls} style='color:#64748b; font-weight:700;'>—</td>")
        elif col.get("is_hist") and col.get("has_repo_data"):
            p_txt = col.get("repo_put_summary") or "—"
            put_cells.append(f"<td{cls} style='font-weight:800;'>{p_txt}</td>")
        else:
            col_puts = col.get("top3_puts")
            lines = []
            if col_puts:
                for rank_i, (k_px, oi_val) in enumerate(col_puts[:3]):
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:14px; {bg}'>"
                        f"<b>{k_px:g}</b><span>{oi_val:,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.07
                for rank_i, (k_px, base_oi) in enumerate(default_top3_puts[:3]):
                    adj_k = round(max(1.0, k_px - (idx - 3) * (2.0 if spot >= 100 else 0.5)), 1)
                    adj_oi = int(base_oi * mult * (1.1 - rank_i * 0.08))
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:14px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            put_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    bottom_html = (
        "<div style='overflow-x:auto; border-radius:0 0 6px 6px; margin-bottom:8px;'>"
        "<table class='sa-matrix-table'><tbody>"
        "<tr>" + "".join(em_minus_cells) + "</tr>"
        "<tr>" + "".join(put_cells) + "</tr>"
        "</tbody></table></div>"
    )
    st.markdown(bottom_html, unsafe_allow_html=True)


# ==================== 第 3 页主渲染函数 ====================

def render_options_intelligence_page(symbol: str, quote_row: dict[str, Any] | None = None) -> None:
    """第 3 页独立渲染函数（整合全部 7 项调整与仓库过去3交易日留空机制）。"""
    _p3_inject_css()
    st.session_state.setdefault("p3_timeframe", "6个月")
    st.session_state.setdefault("p3_energy_weeks", 26)

    tickers: list[str] = list(st.session_state.get("tickers") or ["NVDA", "GOOGL", "AAPL", "TSLA", "MSFT"])
    use_live = bool(st.session_state.get("live_api_enabled", True))
    nonce = int(st.session_state.get("refresh_nonce", 0))
    birthdays: dict[str, str] = dict(st.session_state.get("ticker_birthdays") or {})

    c_sel, c_bday, c_info = st.columns([1.4, 1.8, 3.8], gap="small")
    with c_sel:
        cur_idx = tickers.index(symbol) if symbol in tickers else 0
        chosen_sym = st.selectbox(
            "第3页监控标的",
            options=tickers,
            index=cur_idx,
            key="p3_symbol_selector",
            label_visibility="collapsed",
        )
        if chosen_sym != symbol:
            st.session_state.selected_ticker = chosen_sym
            st.rerun()

    q_row = quote_row or {}
    raw_spot = q_row.get("today")
    spot_seed = float(raw_spot) if raw_spot and float(raw_spot) > 0 else 123.28

    tf_options = ["1日", "1星期", "1个月", "3个月", "6个月", "1年", "全部"]
    cur_tf = str(st.session_state.get("p3_timeframe") or "6个月")
    hist_df, hist_is_live = _p3_fetch_price_series(chosen_sym, cur_tf, spot_seed, use_live=use_live, nonce=nonce)

    if (raw_spot is None or float(raw_spot) <= 0) and hist_is_live and not hist_df.empty:
        spot = round(float(hist_df["close"].iloc[-1]), 2)
        prev = round(float(hist_df["close"].iloc[-2]), 2) if len(hist_df) >= 2 else spot
    else:
        spot = spot_seed
        prev = float(q_row.get("prev") or (hist_df["close"].iloc[-2] if len(hist_df) >= 2 else spot))

    chg_pct = ((spot - prev) / prev * 100.0) if prev > 0 else 0.0
    hi52 = float(q_row.get("hi52") or (round(float(hist_df["close"].max()), 2) if not hist_df.empty else round(spot * 1.35, 2)))
    lo52 = float(q_row.get("lo52") or (round(float(hist_df["close"].min()), 2) if not hist_df.empty else round(spot * 0.72, 2)))
    rsi14 = float(q_row.get("rsi") or 42.0)
    pe_val = q_row.get("pe")
    eps_val = q_row.get("eps")
    mkt_cap_str = str(q_row.get("mkt_cap") or "—")
    earn_date_str = str(q_row.get("earnings_date") or "2027-02-24")

    opt = _p3_fetch_options_detail(chosen_sym, spot, use_live=use_live, nonce=nonce)
    cw = float(opt.get("call_wall") or round(spot * 1.095, 2))
    pw = float(opt.get("put_wall") or round(spot * 0.96, 2))
    opt_is_live = bool(opt.get("is_live", False))
    by_exp_map: dict[str, dict[str, Any]] = dict(opt.get("by_exp") or {})

    with c_bday:
        cur_bday_str = birthdays.get(chosen_sym) or P3_KNOWN_FOUNDING_DATES.get(chosen_sym, "")
        cal_bday = st.text_input(
            "校准出生日",
            value=cur_bday_str,
            placeholder="校准出生日 YYYY-MM-DD",
            key=f"p3_bday_cal_{chosen_sym}",
            label_visibility="collapsed",
        )
        if cal_bday.strip() != cur_bday_str and _p3_parse_date(cal_bday.strip()):
            bd_map = dict(st.session_state.get("ticker_birthdays") or {})
            bd_map[chosen_sym] = cal_bday.strip()
            st.session_state.ticker_birthdays = bd_map
            st.rerun()

    with c_info:
        px_badge = (
            "<span style='background:#0c4a6e; color:#7dd3fc; padding:3px 9px; border-radius:4px; font-size:14px; margin-right:6px;'>● YF实盘股价</span>"
            if hist_is_live
            else "<span style='background:#334155; color:#cbd5e1; padding:3px 9px; border-radius:4px; font-size:14px; margin-right:6px;'>● 模拟股价</span>"
        )
        opt_badge = (
            "<span style='background:#14532d; color:#86efac; padding:3px 9px; border-radius:4px; font-size:14px;'>● YF多期实盘期权链</span>"
            if opt_is_live
            else "<span style='background:#78350f; color:#fde68a; padding:3px 9px; border-radius:4px; font-size:14px;'>● 期权推演兜底</span>"
        )
        st.markdown(
            f"<div style='padding-top:6px; color:#93c5fd; font-size:15px;'>⚡ <b>Options Intelligence</b> · 当前标的：<b>{chosen_sym}</b> · {px_badge}{opt_badge}</div>",
            unsafe_allow_html=True,
        )

    # ==================== [1/7] 顶部位置：Trading 212 深色走势主图 + 右侧波动分档卡片 + 6指标卡 ====================
    tf_cols = st.columns(len(tf_options), gap="small")
    for idx_t, tf_label in enumerate(tf_options):
        lbl = f"● {tf_label}" if cur_tf == tf_label else tf_label
        if tf_cols[idx_t].button(lbl, key=f"p3_tf_btn_{tf_label}", use_container_width=True):
            st.session_state.p3_timeframe = tf_label
            st.rerun()

    today_dt = datetime.now().date()
    anchor_dt = today_dt + timedelta(days=2)
    earn_dt = _p3_parse_date(earn_date_str) or (today_dt + timedelta(days=70))

    vol_model = _p3_calc_hist_vol_tiers(chosen_sym, spot, use_live=use_live, nonce=nonce)
    tiers = vol_model["tiers"]
    t1, t2, t3 = tiers[0], tiers[1], tiers[2]
    stop20_px = float(vol_model["stop20_px"])
    vol_src_txt = "基于近1年YF真实日线波动统计" if vol_model["is_live_vol"] else "基于个股波动模型统计"

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-weight:900; font-size:18px; color:#f8fafc;'>"
        f"🧭 {chosen_sym} Trading 212 走势与历史波动分档买卖（{cur_tf} · {vol_src_txt}）"
        f"<span style='color:#93c5fd; font-weight:700;'> · 锚点 {anchor_dt.strftime('%d/%m')} · CW ${cw:.2f} / PW ${pw:.2f}</span></div></div>",
        unsafe_allow_html=True,
    )

    col_t212, col_tiers = st.columns([2.2, 1.4], gap="medium")
    with col_t212:
        if HAS_PLOTLY and not hist_df.empty:
            dt_fmt = "%m/%d %H:%M" if cur_tf in ("1日", "1星期") else "%m/%d"
            x_dates_str = [d.strftime(dt_fmt) for d in hist_df["dt"]]
            y_closes = [round(float(v), 2) for v in hist_df["close"].tolist()]
            y_closes[-1] = spot

            fig_t212 = go.Figure()
            fig_t212.add_trace(
                go.Scatter(
                    x=x_dates_str,
                    y=y_closes,
                    mode="lines",
                    name=f"{chosen_sym} 股价走势",
                    line=dict(color="#ffffff", width=2.6),
                    hovertemplate="%{x}<br>$%{y:.2f}<extra></extra>",
                )
            )

            last_x = x_dates_str[-1]
            fig_t212.add_trace(
                go.Scatter(
                    x=[last_x],
                    y=[spot],
                    mode="markers",
                    marker=dict(size=10, color="#38bdf8", line=dict(color="#ffffff", width=2)),
                    hoverinfo="skip",
                )
            )
            fig_t212.add_annotation(
                x=last_x,
                y=spot,
                text=f"<b>◀ ${spot:.2f}</b>",
                showarrow=True,
                arrowhead=2,
                arrowsize=1.2,
                arrowwidth=2.0,
                arrowcolor="#38bdf8",
                ax=52,
                ay=0,
                bgcolor="#0284c7",
                bordercolor="#7dd3fc",
                borderwidth=1.2,
                borderpad=5,
                font=dict(color="#ffffff", size=15),
            )

            # 左侧水平参考线（精简文字并错开 yshift，放大字号防重叠）
            h_levels = [
                (t1["tp_px"], f"止盈 +{t1['tp_pct']:.1f}% ${t1['tp_px']:.2f}", "#4ade80", "dot", -10),
                (t1["buy_px"], f"1档(25%) -{t1['drop_pct']:.1f}% ${t1['buy_px']:.2f}", "#38bdf8", "dash", 10),
                (t2["buy_px"], f"2档(25%) -{t2['drop_pct']:.1f}% ${t2['buy_px']:.2f}", "#f59e0b", "dash", 10),
                (t3["buy_px"], f"3档(30%) -{t3['drop_pct']:.1f}% ${t3['buy_px']:.2f}", "#f87171", "dash", 10),
                (stop20_px, f"硬止损 -20% ${stop20_px:.2f}", "#ef4444", "dot", 11),
            ]
            for lv_px, lv_txt, lv_col, lv_dash, y_sh in h_levels:
                fig_t212.add_hline(
                    y=lv_px,
                    line_dash=lv_dash,
                    line_color=lv_col,
                    line_width=1.35,
                )
                fig_t212.add_annotation(
                    x=x_dates_str[0],
                    y=lv_px,
                    text=lv_txt,
                    xanchor="left",
                    yanchor="middle",
                    yshift=y_sh,
                    showarrow=False,
                    font=dict(color=lv_col, size=14),
                )

            all_y_vals = y_closes + [t1["tp_px"], stop20_px]
            y_min, y_max = min(all_y_vals) * 0.96, max(all_y_vals) * 1.03
            tick_step = max(1, len(x_dates_str) // 7)

            fig_t212.update_layout(
                height=510,
                margin=dict(l=18, r=88, t=22, b=38),
                paper_bgcolor="#0b1220",
                plot_bgcolor="#0b1220",
                font=dict(color="#cbd5e1", size=14),
                showlegend=False,
                xaxis=dict(
                    showgrid=False,
                    tickmode="array",
                    tickvals=x_dates_str[::tick_step],
                    tickfont=dict(color="#94a3b8", size=14),
                ),
                yaxis=dict(
                    side="right",
                    range=[y_min, y_max],
                    showgrid=True,
                    gridcolor="#1e293b",
                    gridwidth=1,
                    tickfont=dict(color="#94a3b8", size=14),
                ),
            )
            st.plotly_chart(fig_t212, use_container_width=True, key=f"p3_t212_main_{chosen_sym}_{cur_tf}")

    with col_tiers:
        cards_html = [
            f"<div class='sa-vol-panel'>"
            f"<div style='display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;'>"
            f"<span style='color:#38bdf8; font-weight:900; font-size:18px;'>📊 {chosen_sym} 波动分档挂单</span>"
            f"<span style='color:#ffffff; background:#0284c7; padding:4px 10px; border-radius:5px; font-weight:900; font-size:15px;'>现价 ${spot:.2f}</span>"
            f"</div>"
        ]

        for tr in tiers:
            cards_html.append(
                f"<div class='sa-vol-card' style='border-left:5px solid {tr['accent']};'>"
                f"<div style='display:flex; justify-content:space-between; align-items:center;'>"
                f"<span style='color:#f8fafc; font-weight:900; font-size:17px;'>{tr['name']}</span>"
                f"<span style='color:{tr['accent']}; font-weight:900; font-size:17px;'>-{tr['drop_pct']:.2f}%</span>"
                f"</div>"
                f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:4px;'>"
                f"<span style='color:#cbd5e1; font-size:14px;'>{tr['desc']}</span>"
                f"<span style='color:#ffffff; font-weight:900; font-size:19px;'>买 ${tr['buy_px']:.2f}</span>"
                f"</div>"
                f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:6px; padding-top:5px; border-top:1px dashed #334155;'>"
                f"<span style='color:#86efac; font-size:14px; font-weight:800;'>独立止盈 (+{tr['tp_pct']:.2f}%)</span>"
                f"<span style='color:#4ade80; font-weight:900; font-size:17px;'>卖 ${tr['tp_px']:.2f}</span>"
                f"</div>"
                f"</div>"
            )

        cards_html.append(
            f"<div class='sa-vol-card' style='border-left:5px solid #dc2626; background:#230b0b; margin-bottom:2px;'>"
            f"<div style='display:flex; justify-content:space-between; align-items:center;'>"
            f"<span style='color:#fecaca; font-weight:900; font-size:17px;'>止损 · 硬风控线</span>"
            f"<span style='color:#f87171; font-weight:900; font-size:17px;'>-20.00%</span>"
            f"</div>"
            f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:4px;'>"
            f"<span style='color:#fca5a5; font-size:14px;'>预留 20% 机动风控金</span>"
            f"<span style='color:#ffffff; font-weight:900; font-size:19px;'>${stop20_px:.2f}</span>"
            f"</div>"
            f"</div>"
            f"</div>"
        )
        st.markdown("".join(cards_html), unsafe_allow_html=True)

    m_badges = [
        f"<span style='background:{'#fee2e2' if (i in (0, 1, 3)) else '#fef9c3'}; "
        f"color:{'#b91c1c' if (i in (0, 1, 3)) else '#a16207'}; padding:5px 12px; border-radius:5px; font-weight:800; font-size:15px; margin-right:8px;'>"
        f"{_p3_add_months(today_dt, i).strftime('%m/%y')} {'红' if (i in (0, 1, 3)) else '黄'}</span>"
        for i in range(5)
    ]
    st.markdown(
        f"<div style='margin:8px 0 8px 0; color:#e2e8f0; font-size:16px;'>"
        f"📌 <b>操盘联动结论：</b>报警触发后按 <b>25% / 25% / 30%</b> 分批低吸（<b>${t1['buy_px']:.2f} / ${t2['buy_px']:.2f} / ${t3['buy_px']:.2f}</b>），"
        f"每档成交后各自独立挂买入价反弹同比例止盈（<b>${t1['tp_px']:.2f} / ${t2['tp_px']:.2f} / ${t3['tp_px']:.2f}</b>），保留 20% 现金并严守 <b>-20%（${stop20_px:.2f}）</b>风控底线。"
        f"</div>"
        f"<div style='margin:6px 0 12px 0; font-size:15px;'><b>月份状态栏：</b> {''.join(m_badges)}</div>",
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4, k5, k6 = st.columns(6, gap="small")
    chg_color = "#4ade80" if chg_pct >= 0 else "#f87171"
    pe_disp = f"{float(pe_val):.1f}" if pe_val is not None else "—"
    eps_disp = f"{float(eps_val):.1f}" if eps_val is not None else "—"
    for box, title_k, val_k, sub_k in [
        (k1, "Current Price", f"{spot:.2f}", f"<div style='color:{chg_color}; font-weight:800; font-size:15px;'>({chg_pct:+.2f}%)</div>"),
        (k2, "52W High", f"{hi52:.2f}", ""),
        (k3, "52W Low", f"{lo52:.2f}", ""),
        (k4, "Market Cap", mkt_cap_str, ""),
        (k5, "P/E / EPS", f"{pe_disp} / {eps_disp}", ""),
        (k6, "RSI (14)", f"{rsi14:.1f}", ""),
    ]:
        with box:
            st.markdown(
                f"<div class='sa-kpi-card'><div class='sa-kpi-label'>{title_k}</div>"
                f"<div class='sa-kpi-val'>{val_k}</div>{sub_k}</div>",
                unsafe_allow_html=True,
            )

    # ==================== [2/7] 第二位置：期权墙区间走势图（深蓝色背景） ====================
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-weight:900; font-size:18px; color:#f8fafc;'>"
        f"🧱 {chosen_sym} 期权墙支撑与阻力区间结构（CALL Wall ${cw:.2f} / PUT Wall ${pw:.2f}）</div></div>",
        unsafe_allow_html=True,
    )
    if HAS_PLOTLY and not hist_df.empty:
        wall_tag = "YF实盘期权墙" if opt_is_live else "估算期权墙"
        fig_wall = go.Figure()
        fig_wall.add_trace(
            go.Scatter(
                x=hist_df["dt"],
                y=hist_df["close"],
                mode="lines",
                name=chosen_sym,
                line=dict(color="#38bdf8", width=2.8),
            )
        )
        fig_wall.add_hline(
            y=cw,
            line_dash="dash",
            line_color="#4ade80",
            line_width=2.0,
            annotation_text=f"● CALL Wall ({wall_tag}): ${cw:.2f}",
            annotation_position="bottom right",
            annotation_font=dict(color="#4ade80", size=16),
        )
        fig_wall.add_hline(
            y=pw,
            line_dash="dash",
            line_color="#f87171",
            line_width=2.0,
            annotation_text=f"● PUT Wall ({wall_tag}): ${pw:.2f}",
            annotation_position="bottom right",
            annotation_font=dict(color="#f87171", size=16),
        )
        fig_wall.add_hline(
            y=spot,
            line_dash="dot",
            line_color="#94a3b8",
            line_width=1.6,
            annotation_text=f" ◀ ${spot:.2f} ",
            annotation_position="right",
            annotation_font=dict(color="#ffffff", size=16),
            annotation_bgcolor="#0284c7",
        )
        fig_wall.update_layout(
            height=380,
            margin=dict(l=20, r=92, t=24, b=38),
            paper_bgcolor="#07193b",
            plot_bgcolor="#0b1220",
            font=dict(color="#e2e8f0", size=15),
            showlegend=False,
            xaxis=dict(showgrid=False, tickfont=dict(color="#cbd5e1", size=14)),
            yaxis=dict(side="right", showgrid=True, gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=14)),
        )
        st.plotly_chart(fig_wall, use_container_width=True, key=f"p3_wall_chart_{chosen_sym}_{cur_tf}")

    # ==================== [3/7] 监控期权走势（6个月自然月时间轴） ====================
    factor_score = round(float(np.clip(100.0 - rsi14 * 0.65, 25.0, 92.0)), 1)
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:22px; font-weight:800; color:#38bdf8;'>8. 监控期权走势（6个月时间轴）— {chosen_sym}</div>"
        f"<div style='color:#93c5fd; font-weight:700; font-size:16px;'>现价 ${spot:.2f} · 昨收 ${prev:.2f} · 因子分 {factor_score:.1f}/100</div></div>",
        unsafe_allow_html=True,
    )
    m6_labels = [_p3_add_months(today_dt, i - 2).strftime("%Y/%m") for i in range(6)]
    opt_idx_vals = [
        round(factor_score - 2.0, 1),
        round(factor_score - 14.1, 1),
        round(factor_score, 1),
        round(min(95.0, factor_score + 11.8), 1),
        round(min(96.0, factor_score + 16.8), 1),
        round(min(96.0, factor_score + 16.8), 1),
    ]
    if HAS_PLOTLY:
        fig3 = make_subplots(specs=[[{"secondary_y": True}]])
        fig3.add_vrect(x0=m6_labels[2], x1=m6_labels[5], fillcolor="rgba(59, 130, 246, 0.08)", line_width=0)
        fig3.add_vline(x=m6_labels[2], line_color="#eab308", line_width=2)
        fig3.add_trace(
            go.Scatter(
                x=m6_labels,
                y=opt_idx_vals,
                mode="lines+markers+text",
                name="期权指数",
                text=[f"{v:.1f}" for v in opt_idx_vals],
                textposition="top center",
                line=dict(color="#1d4ed8", width=3),
                marker=dict(size=9, color="#1d4ed8"),
            ),
            secondary_y=False,
        )
        fig3.add_trace(
            go.Scatter(
                x=m6_labels,
                y=[round(cw * k, 2) for k in (0.93, 0.90, 1.00, 1.05, 0.97, 0.97)],
                mode="lines+markers",
                name="Call 墙参考 ($)",
                line=dict(color="#15803d", width=2, dash="dash"),
            ),
            secondary_y=True,
        )
        fig3.add_trace(
            go.Scatter(
                x=m6_labels,
                y=[round(pw * k, 2) for k in (0.99, 0.94, 1.00, 0.95, 1.03, 1.03)],
                mode="lines+markers",
                name="Put 墙参考 ($)",
                line=dict(color="#b91c1c", width=2, dash="dot"),
            ),
            secondary_y=True,
        )
        fig3.update_layout(
            title=dict(
                text=f"监控期权走势 — {chosen_sym}（6个月：过去2月 · 本月 · 未来3月 | 期权走高）",
                font=dict(size=18, color="#0f172a"),
            ),
            height=350,
            margin=dict(l=55, r=55, t=68, b=42),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a", size=14),
            legend=dict(orientation="h", y=1.10, x=0.01),
        )
        fig3.update_yaxes(title_text="期权指数", secondary_y=False)
        fig3.update_yaxes(title_text="墙位 ($)", secondary_y=True)
        st.plotly_chart(fig3, use_container_width=True, key=f"p3_opt_6m_{chosen_sym}")

    st.markdown(
        f"<div class='sa-green-banner'>监控期权走势 · {chosen_sym}（{m6_labels[0]} ~ {m6_labels[-1]}）：期权走高"
        f"（本月期权指数 {opt_idx_vals[2]:.1f} → 未来3月均值 {round(float(np.mean(opt_idx_vals[3:])), 1):.1f}）</div>",
        unsafe_allow_html=True,
    )

    # ==================== [4/7] 动态滚动态势能量程序（深蓝底盘 + 买/卖防压线） ====================
    gz_prof = _p3_calc_ganzhi(chosen_sym, custom_bday=birthdays.get(chosen_sym, ""))
    n_weeks = int(st.session_state.get("p3_energy_weeks") or 26)
    seed_e = sum(ord(ch) for ch in f"p3_{chosen_sym}_{gz_prof['day_pillar']}")
    rng_e = np.random.default_rng(seed_e)
    wk_dates = [today_dt - timedelta(days=14) + timedelta(days=i * 7) for i in range(n_weeks)]
    wk_labels = [
        f"{d.strftime('%m/%d')}-{_p3_month_state(d, gz_prof['element'], '寅', gz_prof['xi'])['gz']}" if i % 2 == 0 else d.strftime("%m/%d")
        for i, d in enumerate(wk_dates)
    ]
    base_wave = 52.0 + 28.0 * np.sin(np.linspace(-1.3, 3.8, n_weeks) + (seed_e % 7) * 0.3)
    my_energy = np.clip(np.round(base_wave + rng_e.normal(0.0, 4.5, size=n_weeks)).astype(int), 15, 92)
    macro_energy = np.clip(np.round(my_energy * 0.88 + 6.0).astype(int), 18, 90)
    cash_energy = np.clip(np.round(74.0 - 12.0 * np.sin(np.linspace(0.0, 3.2, n_weeks))).astype(int), 45, 95)
    min_idx = int(np.argmin(my_energy))
    max_idx = int(np.argmax(my_energy))
    buy_sig_px = round(spot * (0.72 + my_energy[min_idx] / 260.0), 2)
    sell_sig_px = round(spot * (1.12 + my_energy[max_idx] / 280.0), 2)

    st.markdown(
        f"<div class='sa-red-banner' style='margin-top:16px;'>📈 [个股能量走势] 能量周期推演 · 当前基准周 {wk_dates[2].strftime('%Y-%m-%d')} "
        f"个股能量 {my_energy[2]}（推演价 ${spot:.2f}） | 波段买点参考: {wk_dates[min_idx].strftime('%Y-%m-%d')}(${buy_sig_px:.2f}) "
        f"| 波段卖点参考: {wk_dates[max_idx].strftime('%Y-%m-%d')}(${sell_sig_px:.2f})</div>",
        unsafe_allow_html=True,
    )

    c_e_hdr, c_e_ctrl = st.columns([3.0, 1.4], gap="small")
    with c_e_hdr:
        st.markdown(
            f"<div style='background:#07193b; border:1px solid #1d4ed8; border-radius:8px; padding:14px 18px;'>"
            f"<div style='font-size:22px; font-weight:800; color:#f8fafc;'>🔮 {chosen_sym} 动态滚动态势能量程序 (ENG_{chosen_sym}) · 显示 6 个月 ({n_weeks} 周)</div>"
            f"<div style='color:#cbd5e1; font-size:16px; margin-top:5px;'>① 个股五行建档: 出生日 {gz_prof['bday_str']} ({gz_prof['src_label']}) · "
            f"日柱 <b>{gz_prof['day_pillar']}</b> · 属<b>{gz_prof['element']}</b> · 喜{gz_prof['xi']} · 忌{gz_prof['ji']}<br/>"
            f"② 1974甲寅本命引擎: 大盘×0.45 + 五行×0.35 + 本命喜用神×0.20 | 现价 ${spot:.2f}</div></div>",
            unsafe_allow_html=True,
        )
    with c_e_ctrl:
        with st.expander("🎛️ 调节周数窗口"):
            new_wks = st.slider(
                "显示周数",
                min_value=12,
                max_value=36,
                value=n_weeks,
                step=2,
                key=f"p3_wk_slider_{chosen_sym}",
            )
            if new_wks != n_weeks:
                st.session_state.p3_energy_weeks = new_wks
                st.rerun()

    if HAS_PLOTLY:
        fig4 = go.Figure()
        fig4.add_vrect(x0=wk_labels[2], x1=wk_labels[min(6, n_weeks - 1)], fillcolor="rgba(250, 204, 21, 0.18)", line_width=0)
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=macro_energy,
                mode="lines",
                name="美股大环境基准线 (Macro)",
                line=dict(color="#94a3b8", width=2.0, dash="dash"),
            )
        )
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=my_energy,
                mode="lines+markers+text",
                name=f"{chosen_sym} [属{gz_prof['element']}] × 1974甲寅本命推演线",
                text=[str(val_w) for val_w in my_energy],
                textposition="top center",
                line=dict(color="#f87171", width=3.0),
                marker=dict(size=8, color="#f87171"),
            )
        )
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=cash_energy,
                mode="lines+markers",
                name="实体现金流防守模型 (实/多巴胺)",
                line=dict(color="#4ade80", width=2.6),
                marker=dict(size=7, color="#4ade80"),
            )
        )

        # 买点与卖点独立标注，向下或向外避开绿线/红线
        fig4.add_annotation(
            x=wk_labels[min_idx],
            y=int(my_energy[min_idx]),
            text=f"买 ${buy_sig_px:.2f}",
            showarrow=True,
            arrowhead=2,
            ax=0,
            ay=26,
            bgcolor="#064e3b",
            bordercolor="#34d399",
            font=dict(color="#ecfdf5", size=14),
        )
        fig4.add_annotation(
            x=wk_labels[max_idx],
            y=int(my_energy[max_idx]),
            text=f"卖 ${sell_sig_px:.2f}",
            showarrow=True,
            arrowhead=2,
            ax=0,
            ay=-26,
            bgcolor="#7f1d1d",
            bordercolor="#f87171",
            font=dict(color="#fef2f2", size=14),
        )

        fig4.update_layout(
            title=dict(
                text=f"【动态滚筒6个月·{n_weeks}周】虚实双向套利模型 — {chosen_sym}（现价 ${spot:.2f}）",
                font=dict(size=18, color="#f8fafc"),
            ),
            height=420,
            margin=dict(l=58, r=28, t=72, b=58),
            paper_bgcolor="#07193b",
            plot_bgcolor="#0b1220",
            font=dict(color="#e2e8f0", size=14),
            legend=dict(orientation="h", y=1.10, x=0.01, font=dict(color="#f8fafc", size=14)),
            xaxis=dict(tickfont=dict(color="#cbd5e1", size=13)),
            yaxis=dict(title="五行综合能量 / 实体指数 (0-100)", range=[0, 108], gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=14)),
        )
        st.plotly_chart(fig4, use_container_width=True, key=f"p3_energy_26w_{chosen_sym}_{n_weeks}")

    # ==================== [7/7 -> 放在动态滚动态势能量图表正下方] 五行生肖匹配 ====================
    user_bday_dt = date(1974, 11, 28)
    _u_pillar, user_branch, user_el, user_animal = _p3_year_pillar(user_bday_dt)
    user_fav_el = "木/水"

    match_months: list[dict[str, Any]] = []
    for m_i in range(12):
        # 第1列为过去1个月，第2列为本月开始，向后共12个月
        dt_m = _p3_add_months(today_dt, m_i - 1)
        m_lbl = f"{dt_m.strftime('%m/%y')}" + (" (上月)" if m_i == 0 else (" (本月)" if m_i == 1 else ""))
        match_months.append({"dt": dt_m, "label": m_lbl})

    summary_rows: list[str] = []
    matrix_rows_html: list[str] = []
    for sym_item in tickers:
        s_el = P3_STOCK_ELEMENT_DB.get(sym_item) or _p3_calc_ganzhi(sym_item, birthdays.get(sym_item, ""))["element"]
        s_prof = _p3_calc_ganzhi(sym_item, birthdays.get(sym_item, ""))
        s_bday = _p3_parse_date(s_prof["bday_str"]) or date(2000, 1, 1)
        _s_pil, s_br, _s_el, s_animal = _p3_year_pillar(s_bday)

        cur_m_state = _p3_month_state(today_dt, s_el, user_branch, user_fav_el)
        is_match = (s_el == user_el) or (_P3_GEN.get(user_el) == s_el) or (_P3_GEN.get(s_el) == user_el)
        match_txt = "匹配" if is_match else "不匹配"
        can_buy_txt = "可以买" if cur_m_state["suit"] in ("适合买", "可分批") and not cur_m_state["is_clash"] else "不可以买"

        summary_rows.append(
            f"<div style='background:#0b1220; border:1px solid #1e293b; border-radius:8px; padding:10px 12px;'>"
            f"<div style='font-weight:900; font-size:16px; color:#f8fafc;'>{sym_item} · 属{s_animal}({s_br}) · {s_el}行</div>"
            f"<div style='font-size:14px; color:{'#34d399' if is_match else '#fbbf24'}; font-weight:800; margin-top:3px;'>"
            f"与你(1974/11/28 属{user_animal}·{user_el}木)：{match_txt}</div>"
            f"<div style='font-size:14px; color:{'#4ade80' if can_buy_txt == '可以买' else '#f87171'}; font-weight:900; margin-top:2px;'>"
            f"当前结论：{can_buy_txt}（{cur_m_state['suit']}）</div>"
            f"</div>"
        )

        cells_html = [
            f"<td style='font-weight:900; color:#f8fafc; background:#0f172a; text-align:left;'>"
            f"{sym_item} <span style='color:#94a3b8; font-size:13px;'>({s_animal}·{s_el})</span><br/>"
            f"<span style='font-size:12px; color:{'#34d399' if is_match else '#fbbf24'};'>{match_txt} · {can_buy_txt}</span></td>"
        ]
        for mm in match_months:
            ms = _p3_month_state(mm["dt"], s_el, user_branch, user_fav_el)
            if ms["is_clash"]:
                cells_html.append(
                    f"<td class='sa-clash-cell'>冲<br/><span style='font-size:12px;'>{ms['gz']}·不宜买</span></td>"
                )
            elif ms["suit"] == "适合买":
                cells_html.append(
                    f"<td class='sa-good-cell'>{ms['el_fit']}·适合买<br/><span style='font-size:12px;'>{ms['gz']}·{ms['tag']}</span></td>"
                )
            else:
                cells_html.append(
                    f"<td class='sa-caution-cell'>{ms['el_fit']}·{ms['suit']}<br/><span style='font-size:12px;'>{ms['gz']}·{ms['tag']}</span></td>"
                )
        matrix_rows_html.append("<tr>" + "".join(cells_html) + "</tr>")

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:21px; font-weight:900; color:#f8fafc;'>"
        f"☯️ 五行生肖匹配（基准：1974/11/28 属{user_animal}·{user_el}命 · 喜{user_fav_el}）</div>"
        f"<div style='color:#93c5fd; font-weight:700; font-size:15px;'>第1列：过去1个月 · 第2列：本月起 · 相冲标“冲”红底提示</div></div>",
        unsafe_allow_html=True,
    )
    sum_cols = st.columns(min(5, max(1, len(summary_rows))), gap="small")
    for idx_s, card_s in enumerate(summary_rows):
        with sum_cols[idx_s % len(sum_cols)]:
            st.markdown(card_s, unsafe_allow_html=True)

    th_12m = ["<th style='min-width:140px; text-align:left;'>个股 / 匹配 / 适买</th>"] + [
        f"<th style='min-width:105px; {'background:#fef9c3; color:#0f172a;' if idx_m == 1 else ''}'>{mm['label']}</th>"
        for idx_m, mm in enumerate(match_months)
    ]
    st.markdown(
        "<div style='overflow-x:auto; margin-top:10px; border-radius:8px;'>"
        "<table class='sa-match-table'><thead><tr>" + "".join(th_12m) + "</tr></thead><tbody>"
        + "".join(matrix_rows_html)
        + "</tbody></table></div>",
        unsafe_allow_html=True,
    )

    # ==================== [5/7] 12个月周期与假期季节性走势（深蓝色背景） ====================
    seasonal_notes = {
        1: ("新年资金回流", "机构建仓筑底"),
        2: ("财报季尾声", "资金获利抛售"),
        3: ("三巫日", "年度税务抛售"),
        4: ("财报一季", "个股财报震荡"),
        5: ("财报尾声", "机构财报调仓"),
        6: ("三巫日", "机构年度调仓"),
        7: ("财报二季", "个股财报波动"),
        8: ("夏季假期", "机构假期抛售"),
        9: ("劳动节回流", "月中砸盘抽底"),
        10: ("财报三季", "机构获利抛售"),
        11: ("感恩节假期", "机构资金调仓"),
        12: ("圣诞假期", "年底税务抛盘"),
    }
    m12_x, m12_holiday, m12_energy = [], [], []
    for k_m in range(12):
        dt_m = _p3_add_months(today_dt, k_m - 1)
        h_txt, f_txt = seasonal_notes.get(dt_m.month, ("常规交易月", "机构均衡配置"))
        m12_x.append(f"{dt_m.strftime('%m/%Y')}<br>{h_txt}<br>{f_txt}")
        base_m = 32 if dt_m.month == 12 else (37 if dt_m.month == 9 else 62 + int(20 * np.sin((dt_m.month - 1) * np.pi / 3.0)))
        m12_energy.append(int(np.clip(base_m, 28, 88)))
        m12_holiday.append(int(np.clip(64 + 14 * np.cos(dt_m.month * 0.8), 48, 84)))

    if HAS_PLOTLY:
        fig5 = go.Figure()
        fig5.add_trace(
            go.Scatter(
                x=m12_x,
                y=m12_holiday,
                mode="lines+markers",
                name="假期与季节性节奏指数",
                line=dict(color="#38bdf8", width=2.4, dash="dash"),
                marker=dict(size=8, color="#38bdf8"),
            )
        )
        fig5.add_trace(
            go.Scatter(
                x=m12_x,
                y=m12_energy,
                mode="lines+markers+text",
                name=f"{chosen_sym} 12个月周期综合能量",
                text=[str(v) for v in m12_energy],
                textposition="top center",
                textfont=dict(color="#e9d5ff", size=15),
                line=dict(color="#c084fc", width=3.0),
                marker=dict(size=9, color="#c084fc"),
            )
        )
        fig5.update_layout(
            title=dict(
                text=f"【12个月周期与假期季节性走势】— {chosen_sym}（含假期/财报/调仓窗口参考）",
                font=dict(size=18, color="#f8fafc"),
            ),
            height=400,
            margin=dict(l=58, r=28, t=72, b=82),
            paper_bgcolor="#07193b",
            plot_bgcolor="#0b1220",
            font=dict(color="#e2e8f0", size=14),
            legend=dict(orientation="h", y=1.10, x=0.01, font=dict(color="#f8fafc", size=14)),
            xaxis=dict(tickfont=dict(color="#cbd5e1", size=13)),
            yaxis=dict(title="12M 周期指数 (0-100)", range=[0, 106], gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=14)),
        )
        st.plotly_chart(fig5, use_container_width=True, key=f"p3_12m_cycle_{chosen_sym}")

    # ==================== [6/7] 3日+今+4期多空墙矩阵 & 远期期权到期日矩阵（图 2 格式） ====================
    top3_c = opt.get("top3_calls") or [(cw, 17284)]
    top3_p = opt.get("top3_puts") or [(pw, 7555)]
    cw_top3_str = " / ".join(f"${k:g}" for k, _ in top3_c[:3])
    pw_top3_str = " / ".join(f"${k:g}" for k, _ in top3_p[:3])
    days_to_earn = max(1, (earn_dt - today_dt).days)
    exps_list = list(opt.get("expirations") or [])
    weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    chain_src_label = "YF多到期日实盘期权链" if opt_is_live else "模型推演估算"

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"📈 {chosen_sym} 3日+今+4期多空墙矩阵 ({chain_src_label} · Spot: "
        f"<span style='background:#fef08a; color:#0f172a; padding:2px 8px; border-radius:4px;'>${spot:.2f}</span>)</div>"
        f"<div style='color:#fbbf24; font-weight:700; font-size:15px;'>📊 {chosen_sym} 下次财报日: {earn_date_str}（距今 {days_to_earn} 天）</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:9px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; font-size:15px; border:1px solid #cbd5e1; flex-wrap:wrap; gap:6px;'>"
        f"<span>Call墙 Top3: {cw_top3_str}</span>"
        f"<span style='color:#334155;'>— 股价 ··· 高/低 — Max Pain — Call墙 — Put墙 | 前3列: 过去3交易日（仓库快照，无则留空）</span>"
        f"<span>Put墙 Top3: {pw_top3_str}</span></div>",
        unsafe_allow_html=True,
    )

    repo_past3 = _p3_load_repo_past3_days(chosen_sym, today_dt)
    short_cols: list[dict[str, Any]] = []
    for back_i in range(3, 0, -1):
        d_b = today_dt - timedelta(days=back_i)
        matched_rec = next((r for r in repo_past3 if r["dt"] == d_b), None)
        if matched_rec is None and len(repo_past3) == 3:
            matched_rec = repo_past3[3 - back_i]

        has_rec = matched_rec is not None
        short_cols.append({
            "corner_title": "3日+今+4期",
            "date_label": d_b.strftime("%d/%m"),
            "sub_label": f"前收·{weekday_cn[d_b.weekday()]}",
            "cw_label": "—" if not has_rec else f"收 ${matched_rec['close']:.1f}",
            "is_hist": True,
            "has_repo_data": has_rec,
            "is_today": False,
            "cw_val": None,
            "mp_val": None,
            "pw_val": None,
            "hist_close": matched_rec["close"] if has_rec else None,
            "hist_high": matched_rec["high"] if has_rec else None,
            "hist_low": matched_rec["low"] if has_rec else None,
            "em_plus": 0.0,
            "em_minus": 0.0,
        })

    for fwd_i in range(5):
        exp_key = exps_list[fwd_i] if fwd_i < len(exps_list) else ""
        d_f = _p3_parse_date(exp_key) or (today_dt + timedelta(days=fwd_i * 3))
        rem_d = max(0, (d_f - today_dt).days)
        exp_data = by_exp_map.get(exp_key)

        if exp_data:
            cw_i = float(exp_data["call_wall"])
            pw_i = float(exp_data["put_wall"])
            mp_i = float(exp_data["max_pain"])
            em_p = float(exp_data["em_plus"])
            em_m = float(exp_data["em_minus"])
            c_top3 = exp_data["top3_calls"]
            p_top3 = exp_data["top3_puts"]
        else:
            cw_i = round(cw * (1.0 - fwd_i * 0.025), 0)
            pw_i = round(pw * (1.0 - fwd_i * 0.008), 0)
            mp_i = round((cw_i + pw_i) / 2.0, 0)
            em_p = round(spot * (1.032 + fwd_i * 0.012), 2)
            em_m = round(spot * (0.968 - fwd_i * 0.012), 2)
            c_top3 = None
            p_top3 = None

        short_cols.append({
            "corner_title": "3日+今+4期",
            "date_label": d_f.strftime("%d/%m"),
            "sub_label": f"今日·{weekday_cn[d_f.weekday()]}" if fwd_i == 0 else f"剩{rem_d}天·{weekday_cn[d_f.weekday()]}",
            "cw_label": f"CW {cw_i:g}",
            "is_hist": False,
            "has_repo_data": False,
            "is_today": (fwd_i == 0),
            "cw_val": cw_i,
            "mp_val": mp_i,
            "pw_val": pw_i,
            "em_plus": em_p,
            "em_minus": em_m,
            "top3_calls": c_top3,
            "top3_puts": p_top3,
        })

    _p3_render_matrix_fig2_style(
        spot=spot,
        default_top3_calls=top3_c,
        default_top3_puts=top3_p,
        columns_spec=short_cols,
        chart_key=f"p3_short_matrix_embedded_{chosen_sym}",
        include_past_ohlc=any(c.get("has_repo_data") for c in short_cols),
    )

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"📊 {chosen_sym} 远期期权到期日矩阵（近 8 个到期日真实结构 · Spot: "
        f"<span style='background:#fef08a; color:#0f172a; padding:2px 8px; border-radius:4px;'>${spot:.2f}</span>)</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:9px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; font-size:15px; border:1px solid #cbd5e1; flex-wrap:wrap; gap:6px;'>"
        f"<span>Call墙 Top3: {cw_top3_str}</span>"
        f"<span style='color:#334155;'>— 股价 ··· 高/低 — Max Pain — Call墙 — Put墙 | 自 {today_dt.strftime('%d/%m')} 起远期到期日</span>"
        f"<span>Put墙 Top3: {pw_top3_str}</span></div>",
        unsafe_allow_html=True,
    )

    far_cols: list[dict[str, Any]] = []
    for far_i in range(8):
        exp_key_f = exps_list[far_i] if far_i < len(exps_list) else ""
        d_far = _p3_parse_date(exp_key_f) or (today_dt + timedelta(days=(far_i + 1) * 4))
        rem_far = max(1, (d_far - today_dt).days)
        exp_data_f = by_exp_map.get(exp_key_f)

        if exp_data_f:
            cw_f = float(exp_data_f["call_wall"])
            pw_f = float(exp_data_f["put_wall"])
            mp_f = float(exp_data_f["max_pain"])
            em_pf = float(exp_data_f["em_plus"])
            em_mf = float(exp_data_f["em_minus"])
            c_top3_f = exp_data_f["top3_calls"]
            p_top3_f = exp_data_f["top3_puts"]
        else:
            cw_f = round(cw * (1.0 - (far_i % 3) * 0.03), 0)
            pw_f = round(pw * (1.0 - (far_i % 4) * 0.015), 0)
            mp_f = round((cw_f + pw_f) / 2.0, 0)
            em_pf = round(spot * (1.035 + far_i * 0.014), 2)
            em_mf = round(spot * (0.965 - far_i * 0.013), 2)
            c_top3_f = None
            p_top3_f = None

        far_cols.append({
            "corner_title": "远期到期日",
            "date_label": d_far.strftime("%d/%m"),
            "sub_label": f"剩{rem_far}天·{weekday_cn[d_far.weekday()]}",
            "cw_label": f"CW {cw_f:g}",
            "is_hist": False,
            "has_repo_data": False,
            "is_today": (far_i == 0),
            "cw_val": cw_f,
            "mp_val": mp_f,
            "pw_val": pw_f,
            "em_plus": em_pf,
            "em_minus": em_mf,
            "top3_calls": c_top3_f,
            "top3_puts": p_top3_f,
        })

    _p3_render_matrix_fig2_style(
        spot=spot,
        default_top3_calls=top3_c,
        default_top3_puts=top3_p,
        columns_spec=far_cols,
        chart_key=f"p3_far_matrix_embedded_{chosen_sym}",
        include_past_ohlc=False,
    )
