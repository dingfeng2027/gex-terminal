


from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
import glob
import json
import os
from typing import Any

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import core_engine as _ce

try:
    import yfinance as yf
except Exception:
    yf = None

HAS_YF = yf is not None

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

# ==================== 九紫離火運・雙軌能量模組（倉庫優先 + Yahoo 補缺 · 字體+30%） ====================
P9_FONT_SCALE = 1.3

_P9_STOCK_DB: dict[str, str] = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火", "PLTR": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水", "AMZN": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金", "COIN": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "WMT": "土", "COST": "土", "CAT": "土", "HD": "土", "BRK-B": "土",
    "VUAG.L": "金", "EQQQ.L": "火", "NG.L": "土",
}
_P9_IPO_YEAR_DB: dict[str, int] = {
    "NVDA": 1999, "GOOGL": 2004, "GOOG": 2004, "META": 2012, "AMZN": 1997,
    "MSFT": 1986, "AAPL": 1980, "TSLA": 2010, "AMD": 1972, "TSM": 1997,
    "AVGO": 2009, "SMCI": 2007, "PLTR": 2020, "NFLX": 2002, "CRM": 2004,
    "INTC": 1971, "COIN": 2021, "LLY": 1952, "NVO": 1981, "UNH": 1984,
    "ISRG": 2000, "WMT": 1972, "COST": 1986, "CAT": 1929, "HD": 1981,
    "BRK-B": 1996, "NG.L": 1990,
}
_P9_ZODIAC = ["鼠", "牛", "虎", "兔", "龍", "蛇", "馬", "羊", "猴", "雞", "狗", "豬"]
_P9_CLASH = {"子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅", "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳"}
_P9_HARM = {"子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅", "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉"}
_P9_TRIAD = {"寅": {"午", "戌"}, "午": {"寅", "戌"}, "戌": {"寅", "午"}, "申": {"子", "辰"}, "子": {"申", "辰"}, "辰": {"申", "子"}, "巳": {"酉", "丑"}, "酉": {"巳", "丑"}, "丑": {"巳", "酉"}, "亥": {"卯", "未"}, "卯": {"亥", "未"}, "未": {"亥", "卯"}}
_P9_SIX_H = {"子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯", "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午"}
_P9_STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
_P9_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_P9_STEM_EL = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
_P9_BR_EL = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
_P9_TERMS = [
    (1, 5, "小寒", "丑", 11), (2, 4, "立春", "寅", 0), (3, 6, "驚蟄", "卯", 1), (4, 5, "清明", "辰", 2),
    (5, 5, "立夏", "巳", 3), (6, 6, "芒種", "午", 4), (7, 7, "小暑", "未", 5), (8, 7, "立秋", "申", 6),
    (9, 7, "白露", "酉", 7), (10, 8, "寒露", "戌", 8), (11, 7, "立冬", "亥", 9), (12, 7, "大雪", "子", 10),
]
_P9_BIAS = {"火": 0.012, "木": 0.008, "土": 0.006, "水": -0.004, "金": -0.006}


def _norm_p9_sym(tk: str) -> str:
    return str(tk or "NVDA").upper().strip().replace(".", "-")


def _apply_p9_mpl_font() -> None:
    plt.rcParams["font.sans-serif"] = [
        "Arial Unicode MS",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
        "Noto Sans CJK TC",
        "SimHei",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def _render_ticker_switch_dropdown(sym: str) -> None:
    saved_wl = []
    for key in ("watchlist", "tickers", "market_watch_tickers"):
        raw = st.session_state.get(key)
        if isinstance(raw, (list, tuple, set)):
            saved_wl.extend([str(x).upper().strip() for x in raw if str(x).strip()])
    options = list(dict.fromkeys([sym] + saved_wl + QUICK_TICKERS))
    cur_idx = options.index(sym) if sym in options else 0
    sel_key = f"p2_quick_switch_sel_{sym}"

    def _on_pick_change() -> None:
        new_sym = str(st.session_state.get(sel_key) or "").upper().strip()
        if new_sym and new_sym != sym:
            st.session_state["p2_active_ticker"] = new_sym
            st.session_state["selected_ticker"] = new_sym
            bump_calc_nonce()

    st.selectbox(
        "切换当前分析标的（新增个股请到 1. Market Watch）",
        options=options,
        index=cur_idx,
        key=sel_key,
        on_change=_on_pick_change,
    )


def _p9_weekly_bazi(dt: date, stock_el: str, ipo_branch: str, ipo_zodiac: str) -> dict[str, Any]:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, _tn, br, off) in enumerate(_P9_TERMS):
        if (m, d) >= (tm, td):
            ti = i
            by = y if (m > 2 or (m == 2 and d >= 4)) else y - 1

    tm, td, tn, br, off = _P9_TERMS[ti]
    ntm, ntd, _, _, _ = _P9_TERMS[(ti + 1) % 12]
    if ti == 11 and m == 12:
        exit_year = y + 1
    elif ti == 11 and m == 1:
        exit_year = y
    else:
        exit_year = y + 1 if ntm < m else y
    edt = date(exit_year, ntm, ntd) - timedelta(days=1)

    stc = _P9_STEMS[(((by - 4) % 10 % 5) * 2 + 2 + off) % 10]
    gz, m_br_el = f"{stc}{br}月", _P9_BR_EL[br]

    br_safe = br if br in _P9_BR_EL else "寅"
    ipo_br_safe = ipo_branch if ipo_branch in _P9_CLASH else "寅"

    is_alert = False
    if _P9_CLASH[ipo_br_safe] == br_safe:
        tag = f"天剋地沖(沖{ipo_zodiac})" if stc in ("庚", "丙", "壬") else f"公司屬{ipo_zodiac}沖月"
        is_alert = True
    elif _P9_HARM[ipo_br_safe] == br_safe:
        tag = f"公司屬{ipo_zodiac}害月"
        is_alert = True
    elif br_safe in _P9_TRIAD[ipo_br_safe]:
        tag = f"公司屬{ipo_zodiac}三合旺"
    elif _P9_SIX_H[ipo_br_safe] == br_safe:
        tag = f"公司屬{ipo_zodiac}六合助"
    else:
        tag = f"九運離火・{gz}"

    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
    if gen[m_br_el] == stock_el:
        rel_s = f"{m_br_el}生{stock_el}"
    elif m_br_el == stock_el:
        rel_s = f"同屬{stock_el}"
    elif gen[stock_el] == m_br_el:
        rel_s = f"{stock_el}生{m_br_el}"
    elif ctl[m_br_el] == stock_el:
        rel_s = f"{m_br_el}剋{stock_el}"
    else:
        rel_s = f"{stock_el}剋{m_br_el}"

    return {
        "gz": gz,
        "m_br_el": m_br_el,
        "tag": tag,
        "is_alert": is_alert,
        "r3": f"{gz}[{tm:02d}/{td:02d}{tn}~{edt.month:02d}/{edt.day:02d}出口]",
        "r4": f"{tag}\n(九運{stock_el}股:{rel_s})",
    }


def _load_repo_snapshot_item(sym_raw: str) -> dict[str, Any]:
    sym_u = str(sym_raw or "").upper().strip()
    snap_root = getattr(_ce, "SNAPSHOT_ROOT_DIR", "gex-oi-snapshots")
    latest_path = os.path.join(snap_root, "latest.json")
    item: dict[str, Any] = {}

    if os.path.exists(latest_path):
        try:
            with open(latest_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            for rec in payload.get("items") or []:
                if str(rec.get("symbol") or "").upper().strip() == sym_u:
                    item = dict(rec)
                    break
        except Exception:
            pass

    fallback_quotes = getattr(_ce, "FALLBACK_QUOTES", {})
    if not item and sym_u in fallback_quotes:
        fb = dict(fallback_quotes[sym_u])
        item = {
            "symbol": sym_u,
            "today": fb.get("today"),
            "prev": fb.get("prev"),
            "ma20": fb.get("ma20"),
            "ma50": fb.get("ma50"),
            "ma200": fb.get("ma200"),
            "hi52": fb.get("hi52"),
            "lo52": fb.get("lo52"),
            "pe": fb.get("pe"),
            "rsi_14": fb.get("rsi"),
            "earnings_date": fb.get("earnings_date"),
        }

    hist_points: list[tuple[date, float]] = []
    for p in sorted(glob.glob(os.path.join(snap_root, "*", "gex_oi_*.json"))):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d_payload = json.load(f)
            d_str = str(d_payload.get("snapshot_date") or "")
            dt_obj = date.fromisoformat(d_str[:10]) if len(d_str) >= 10 else None
            if dt_obj is None:
                continue
            for rec in d_payload.get("items") or []:
                if str(rec.get("symbol") or "").upper().strip() == sym_u:
                    px = rec.get("today")
                    if px is not None and float(px) > 0:
                        hist_points.append((dt_obj, float(px)))
                    break
        except Exception:
            continue

    item["_repo_hist_points"] = sorted(hist_points, key=lambda x: x[0])
    return item


def _safe_date_from_ts(ts: Any) -> date | None:
    try:
        t = pd.Timestamp(ts)
        if t.tzinfo is not None:
            t = t.tz_convert("UTC").tz_localize(None)
        return t.date()
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner=False)
def _p9_fetch_walls_and_earnings_hybrid(
    tk: str,
    cp: float,
    repo_cw: float | None = None,
    repo_pw: float | None = None,
    repo_earn_date: str = "",
) -> tuple[dict[str, float], list[date], str]:
    sources: list[str] = []
    cw1 = float(repo_cw) if repo_cw not in (None, "", 0, 0.0) else round(cp * 1.08, 2)
    pw1 = float(repo_pw) if repo_pw not in (None, "", 0, 0.0) else round(cp * 0.92, 2)
    cw2 = round(max(cw1 * 1.06, cp * 1.15), 2)
    pw2 = round(min(pw1 * 0.94, cp * 0.85), 2)

    if repo_cw not in (None, "", 0, 0.0) or repo_pw not in (None, "", 0, 0.0):
        sources.append("仓库期权墙")

    earn_dates: list[date] = []
    ed_repo = str(repo_earn_date or "").strip()
    if len(ed_repo) >= 10 and ed_repo[:4].isdigit():
        try:
            earn_dates.append(date.fromisoformat(ed_repo[:10]))
            sources.append("仓库财报日")
        except Exception:
            pass

    need_yf_walls = (repo_cw in (None, "", 0, 0.0)) or (repo_pw in (None, "", 0, 0.0))
    if yf is not None and cp > 0:
        try:
            t_obj = yf.Ticker(tk)
            if need_yf_walls:
                exps = list(t_obj.options or [])
                if exps:
                    all_c, all_p = [], []
                    for e in exps[:4]:
                        ch = t_obj.option_chain(e)
                        if ch.calls is not None and not ch.calls.empty:
                            all_c.append(ch.calls[["strike", "openInterest"]].copy())
                        if ch.puts is not None and not ch.puts.empty:
                            all_p.append(ch.puts[["strike", "openInterest"]].copy())
                    if all_c:
                        df_c = pd.concat(all_c, ignore_index=True)
                        df_c["strike"] = pd.to_numeric(df_c["strike"], errors="coerce")
                        df_c["openInterest"] = pd.to_numeric(df_c["openInterest"], errors="coerce").fillna(0)
                        df_c = df_c.dropna(subset=["strike"]).groupby("strike", as_index=False)["openInterest"].sum()
                        c_above = df_c[(df_c["strike"] >= cp * 0.98) & (df_c["strike"] <= cp * 1.35)].sort_values("openInterest", ascending=False)
                        if len(c_above) >= 1:
                            cw1 = float(c_above.iloc[0]["strike"])
                            outer_c = c_above[c_above["strike"] > cw1]
                            cw2 = float(outer_c.iloc[0]["strike"]) if not outer_c.empty else (float(c_above.iloc[1]["strike"]) if len(c_above) >= 2 else cw2)
                    if all_p:
                        df_p = pd.concat(all_p, ignore_index=True)
                        df_p["strike"] = pd.to_numeric(df_p["strike"], errors="coerce")
                        df_p["openInterest"] = pd.to_numeric(df_p["openInterest"], errors="coerce").fillna(0)
                        df_p = df_p.dropna(subset=["strike"]).groupby("strike", as_index=False)["openInterest"].sum()
                        p_below = df_p[(df_p["strike"] <= cp * 1.02) & (df_p["strike"] >= cp * 0.65)].sort_values("openInterest", ascending=False)
                        if len(p_below) >= 1:
                            pw1 = float(p_below.iloc[0]["strike"])
                            outer_p = p_below[p_below["strike"] < pw1]
                            pw2 = float(outer_p.iloc[0]["strike"]) if not outer_p.empty else (float(p_below.iloc[1]["strike"]) if len(p_below) >= 2 else pw2)
                    sources.append("Yahoo补墙")
            if not earn_dates:
                ed_df = t_obj.get_earnings_dates(limit=8)
                if ed_df is not None and not ed_df.empty:
                    for ts in ed_df.index:
                        d_obj = _safe_date_from_ts(ts)
                        if d_obj is not None:
                            earn_dates.append(d_obj)
                    if earn_dates:
                        sources.append("Yahoo补财报")
        except Exception:
            pass

    walls = {"cw1": round(cw1, 2), "cw2": round(cw2, 2), "pw1": round(pw1, 2), "pw2": round(pw2, 2)}
    return walls, sorted(set(earn_dates)), (" / ".join(sources) if sources else "比例参考")


@st.cache_data(ttl=3600, show_spinner=False)
def _p9_compute_series_hybrid(
    tk: str,
    stock_el: str,
    suns: tuple[date, ...],
    today_iso: str,
    manual_ipo_y: int | None = None,
    repo_today_px: float | None = None,
    repo_hist_points: tuple[tuple[str, float], ...] = (),
):
    today_dt = date.fromisoformat(today_iso)
    sym_norm = _norm_p9_sym(tk)
    src_note = "仓库快照"

    hist_series = pd.Series(dtype=float)
    if repo_hist_points:
        idx = pd.DatetimeIndex([pd.Timestamp(d) for d, _ in repo_hist_points])
        vals = [float(p) for _, p in repo_hist_points]
        hist_series = pd.Series(vals, index=idx).sort_index()
        hist_series = hist_series[~hist_series.index.duplicated(keep="last")]

    need_yf_hist = len(hist_series) < 120
    t_obj = None
    if need_yf_hist and HAS_YF and yf is not None:
        try:
            t_obj = yf.Ticker(tk)
            raw_h = t_obj.history(period="5y", auto_adjust=False)
            if raw_h is not None and not raw_h.empty and "Close" in raw_h:
                if isinstance(raw_h.columns, pd.MultiIndex):
                    raw_h.columns = [str(c[0]) for c in raw_h.columns]
                yf_close = pd.to_numeric(raw_h["Close"], errors="coerce").dropna()
                if not yf_close.empty:
                    yf_idx = pd.DatetimeIndex(yf_close.index)
                    if yf_idx.tz is not None:
                        yf_idx = yf_idx.tz_convert(None)
                    yf_close.index = yf_idx
                    hist_series = yf_close if hist_series.empty else pd.concat([yf_close, hist_series]).sort_index()
                    hist_series = hist_series[~hist_series.index.duplicated(keep="last")]
                    src_note = "仓库+Yahoo补5Y历史"
        except Exception:
            pass

    if hist_series.empty and (repo_today_px is None or repo_today_px <= 0):
        return None

    if hist_series.empty:
        cp = round(float(repo_today_px), 2)
        hist_series = pd.Series([cp], index=pd.DatetimeIndex([pd.Timestamp(today_dt)]))
    else:
        cp = round(float(repo_today_px) if (repo_today_px and repo_today_px > 0) else float(hist_series.iloc[-1]), 2)

    founding_map = getattr(_ce, "KNOWN_FOUNDING_DATES", {})
    if manual_ipo_y:
        ipo_y, ipo_dt_str = int(manual_ipo_y), f"{manual_ipo_y}年"
    elif tk.upper() in founding_map:
        ipo_dt_str = str(founding_map[tk.upper()])
        ipo_y = int(ipo_dt_str[:4])
    elif sym_norm in _P9_IPO_YEAR_DB:
        ipo_y = _P9_IPO_YEAR_DB[sym_norm]
        ipo_dt_str = f"{ipo_y}年 (內建基準)"
    else:
        ipo_y, ipo_dt_str = int(hist_series.index[0].year), f"{hist_series.index[0].year}年"
        if HAS_YF and yf is not None:
            try:
                t_obj = t_obj or yf.Ticker(tk)
                ipo_ts = (t_obj.info or {}).get("firstTradeDateEpochUtc")
                if ipo_ts:
                    ipo_dt = datetime.fromtimestamp(float(ipo_ts), tz=timezone.utc).date()
                    ipo_y, ipo_dt_str = ipo_dt.year, str(ipo_dt)
            except Exception:
                pass

    ipo_st = _P9_STEMS[(ipo_y - 4) % 10]
    ipo_br = _P9_BRANCHES[(ipo_y - 4) % 12]
    ipo_zod = _P9_ZODIAC[(ipo_y - 4) % 12]
    ipo_el = _P9_STEM_EL[ipo_st]
    bg_desc = f"上市基準 {ipo_dt_str} | 公司年柱【{ipo_st}{ipo_br}・屬{ipo_zod}・先天{ipo_el}】"

    w_close = hist_series.resample("W-SUN").last().dropna()
    w_ret = w_close.pct_change().dropna()
    iso_w_map = w_ret.groupby(w_ret.index.isocalendar().week).mean().to_dict() if not w_ret.empty else {}
    w_vol = float(w_ret.tail(104).std()) if not w_ret.empty else 0.03
    if not np.isfinite(w_vol) or w_vol <= 0:
        w_vol = 0.03
    ann_vol = round(w_vol * np.sqrt(52), 4)

    dir_rules = {
        "火": {"火": 0.35, "土": 0.15, "木": 0.45, "金": -0.25, "水": -0.50},
        "水": {"水": 0.35, "金": 0.45, "木": 0.15, "土": -0.40, "火": -0.30},
        "金": {"金": 0.30, "土": 0.45, "水": 0.12, "火": -0.45, "木": -0.20},
        "木": {"木": 0.35, "水": 0.45, "火": 0.15, "金": -0.50, "土": -0.20},
        "土": {"土": 0.30, "火": 0.45, "金": 0.15, "木": -0.45, "水": -0.20},
    }

    prices, flags, sp = [], [], cp
    p9_bias = _P9_BIAS.get(stock_el, 0.0)
    for dt in suns:
        ws = _p9_weekly_bazi(dt, stock_el, ipo_br, ipo_zod)
        if dt <= today_dt:
            sub = hist_series[hist_series.index <= pd.Timestamp(dt)]
            rp = round(float(sub.iloc[-1]), 2) if not sub.empty else cp
            prices.append(rp)
            flags.append(True)
            sp = rp
        else:
            hist_wr = float(iso_w_map.get(dt.isocalendar()[1], 0.002))
            if not np.isfinite(hist_wr):
                hist_wr = 0.002
            br_el = ws["m_br_el"]
            elem_f = (dir_rules[stock_el][br_el] * 0.65 + dir_rules[ipo_el][br_el] * 0.35) * w_vol
            clash_drag = -0.25 * w_vol if ws["is_alert"] else 0.0
            mean_rev = (cp - sp) / cp * 0.015 if cp > 0 else 0.0
            sp = round(max(cp * 0.35, sp * (1.0 + hist_wr * 1.15 + elem_f * 1.85 + clash_drag *1.5 + p9_bias / 3.0 + mean_rev)), 2)
            prices.append(sp)
            flags.append(False)

    return prices, flags, cp, ann_vol, ipo_br, ipo_zod, bg_desc, src_note


def render_p9_company_dual_track(symbol: str, fallback_spot: float | None = None) -> dict[str, Any]:
    _apply_p9_mpl_font()
    tk = str(symbol or "NVDA").upper().strip()
    sym_norm = _norm_p9_sym(tk)
    default_el = _P9_STOCK_DB.get(tk) or _P9_STOCK_DB.get(sym_norm) or "火"
    default_ipo_y = _P9_IPO_YEAR_DB.get(tk) or _P9_IPO_YEAR_DB.get(sym_norm) or 1999

    st.markdown(
        f"<div style='background:#07193d; border:1px solid #1e3a8a; border-radius:8px; "
        f"padding:10px 14px; margin:8px 0 6px 0; font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"🔥 九紫離火運・{tk} 12個月雙軌能量推演（個股獨立五行 · 時間點與財報日標註 · 字體+30%）</div>",
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns([1.2, 1.2, 1.6])
    el_opts = ["火", "水", "金", "木", "土"]
    with c1:
        stock_el = st.selectbox(
            "公司產業五行",
            el_opts,
            index=el_opts.index(default_el) if default_el in el_opts else 0,
            key=f"p2_p9_el_{sym_norm}",
        )
    with c2:
        custom_ipo = st.checkbox("手動指定上市年份", value=False, key=f"p2_p9_ipo_chk_{sym_norm}")
    with c3:
        manual_ipo_y = (
            int(st.number_input("上市年份", min_value=1900, max_value=2026, value=default_ipo_y, key=f"p2_p9_ipo_yr_{sym_norm}"))
            if custom_ipo else None
        )

    repo_item = _load_repo_snapshot_item(tk)
    repo_today = repo_item.get("today")
    repo_hist_tuple = tuple((d.isoformat(), float(p)) for d, p in (repo_item.get("_repo_hist_points") or []))

    today = date.today()
    cur_y, cur_m = today.year, today.month
    start_y, start_m = (cur_y, cur_m - 1) if cur_m > 1 else (cur_y - 1, 12)
    prev_ym = f"{start_y:04d}-{start_m:02d}"
    curr_ym = f"{cur_y:04d}-{cur_m:02d}"

    bounds, suns_list = [], []
    cy, cm = start_y, start_m
    for _ in range(12):
        ms = date(cy, cm, 1)
        ld = calendar.monthrange(cy, cm)[1]
        me = date(cy, cm, ld)
        bounds.append({
            "ym": f"{cy:04d}-{cm:02d}",
            "st": ms,
            "nst": me + timedelta(days=1),
            "r2": f"{cm:02d}/{cy} ({cm:02d}/01~{ld:02d})",
            "mid": date(cy, cm, 15),
        })
        cur = ms
        while cur <= me:
            if cur.weekday() == 6:
                suns_list.append(cur)
            cur += timedelta(days=1)
        cm = 1 if cm == 12 else cm + 1
        if cm == 1:
            cy += 1
    suns = tuple(suns_list)

    repo_px_val = float(repo_today) if repo_today not in (None, "", 0, 0.0) else (
        float(fallback_spot) if (fallback_spot and fallback_spot > 0) else None
    )
    res = _p9_compute_series_hybrid(
        tk=tk,
        stock_el=stock_el,
        suns=suns,
        today_iso=today.isoformat(),
        manual_ipo_y=manual_ipo_y,
        repo_today_px=repo_px_val,
        repo_hist_points=repo_hist_tuple,
    )
    if res is None:
        st.warning(f"暫無法取得 {tk} 的雙軌推演數據（倉庫與 Yahoo 均無有效價格）。")
        return {}

    prices, flags, cp, ann_vol, ipo_branch, ipo_zodiac, bg_desc, hist_src = res
    walls, earn_dates, wall_src = _p9_fetch_walls_and_earnings_hybrid(
        tk=tk,
        cp=cp,
        repo_cw=repo_item.get("call_wall"),
        repo_pw=repo_item.get("put_wall"),
        repo_earn_date=str(repo_item.get("earnings_date") or ""),
    )

    future_earns = [d for d in earn_dates if d >= today]
    next_earn_str = f"{future_earns[0]} ({(future_earns[0] - today).days}天)" if future_earns else "暫無排期"
    st.caption(f"{bg_desc} | 現價：${cp:.2f} | 數據源：{hist_src} / {wall_src} | 下一財報：{next_earn_str}")

    all_vals = list(prices) + [walls["cw2"], walls["pw2"]]
    ymin, ymax = min(all_vals) * 0.92, max(all_vals) * 1.14
    act_pairs = [(d, p) for d, p, f in zip(suns, prices, flags) if f]
    spot_line_date, spot_line_price = act_pairs[-1] if act_pairs else (today, cp)

    def _draw_track(sub_bounds: list[dict[str, Any]], title_txt: str) -> None:
        s_start, s_end = sub_bounds[0]["st"], sub_bounds[-1]["nst"]
        idx_list = [i for i, d in enumerate(suns) if s_start <= d < s_end]
        if not idx_list:
            return
        sub_d = [suns[i] for i in idx_list]
        sub_p = [prices[i] for i in idx_list]
        sub_f = [flags[i] for i in idx_list]

        fig, ax = plt.subplots(figsize=(18.8, 7.8), dpi=135)
        fig.patch.set_facecolor("#0b1324")
        ax.set_facecolor("#0f1b33")
        plt.subplots_adjust(top=0.78, bottom=0.34, right=0.84, left=0.10)

        xmin, xmax = mdates.date2num(s_start), mdates.date2num(s_end)
        ax.set_xlim(xmin, xmax)

        for b in sub_bounds:
            if b["ym"] == prev_ym:
                ax.axvspan(b["st"], b["nst"], color="#334155", alpha=0.35)
            elif b["ym"] == curr_ym:
                ax.axvspan(b["st"], b["nst"], color="#eab308", alpha=0.18)
            ax.axvline(b["st"], color="#64748b", lw=1.2)
        ax.axvline(s_end, color="#64748b", lw=1.2)

        for y_val, col, ls_style, lw_val in [
            (walls["cw2"], "#ff8787", ":", 1.3),
            (walls["cw1"], "#ef4444", "-", 1.8),
            (walls["pw1"], "#22c55e", "-", 1.8),
            (walls["pw2"], "#86efac", ":", 1.3),
        ]:
            ax.axhline(y_val, color=col, ls=ls_style, lw=lw_val, alpha=0.85)
            ax.text(
                xmax + 1.2, y_val,
                f"${y_val:.2f} ({(y_val - cp) / cp * 100:+.1f}%)",
                va="center", ha="left", fontsize=8.0 * P9_FONT_SCALE, fontweight="bold", color=col, clip_on=False,
            )

        if s_start <= spot_line_date < s_end:
            ax.axvline(spot_line_date, color="#38bdf8", ls="-", lw=2.2, zorder=6)
            ax.text(
                spot_line_date, 1.12,
                f"📍 {spot_line_date.strftime('%Y-%m-%d')} ${spot_line_price:.2f}",
                transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=8.2 * P9_FONT_SCALE, fontweight="bold", color="#0f172a", clip_on=False,
                bbox=dict(boxstyle="round,pad=0.22", fc="#38bdf8", ec="#e0f2fe"),
            )

        for ed in earn_dates:
            if s_start <= ed < s_end:
                ax.axvline(ed, color="#f59e0b", ls="-.", lw=2.0, zorder=6)
                ax.text(
                    ed, 1.02,
                    f"📢 財報 {ed.strftime('%Y-%m-%d')}",
                    transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                    fontsize=8.0 * P9_FONT_SCALE, fontweight="bold", color="#1c1917", clip_on=False,
                    bbox=dict(boxstyle="round,pad=0.20", fc="#fbbf24", ec="#fef3c7"),
                )

        acts_d = [sub_d[k] for k, f in enumerate(sub_f) if f]
        acts_p = [sub_p[k] for k, f in enumerate(sub_f) if f]
        futs_d = ([acts_d[-1]] if acts_d else []) + [sub_d[k] for k, f in enumerate(sub_f) if not f]
        futs_p = ([acts_p[-1]] if acts_d else []) + [sub_p[k] for k, f in enumerate(sub_f) if not f]

        if acts_d:
            ax.plot(acts_d, acts_p, color="#38bdf8", lw=2.8, marker="o", ms=6.2, label="真實歷史週線")
        if len(futs_d) > 1:
            ax.plot(futs_d, futs_p, color="#f87171", lw=2.6, ls="--", marker="D", ms=5.6, label="九運×公司推演")

        for d, p, f in zip(sub_d, sub_p, sub_f):
            ax.annotate(
                f"{d.strftime('%m/%d')}\n${p:.2f}",
                (d, p), xytext=(0, 8), textcoords="offset points",
                ha="center", fontsize=7.6 * P9_FONT_SCALE, fontweight="bold",
                color="#bae6fd" if f else "#fecaca",
            )

        ax.set_xticks(sub_d)
        ax.set_xticklabels([d.strftime("%m/%d") for d in sub_d], fontsize=8.5 * P9_FONT_SCALE, fontweight="bold", color="#cbd5e1")
        ax.set_ylim(ymin, ymax)
        ax.tick_params(axis="y", labelsize=9.0 * P9_FONT_SCALE, colors="#cbd5e1")
        ax.set_title(title_txt, fontsize=11.5 * P9_FONT_SCALE, fontweight="bold", pad=62, loc="left", color="#e2e8f0")

        for b in sub_bounds:
            cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
            ld = _p9_weekly_bazi(b["mid"], stock_el, ipo_branch, ipo_zodiac)
            ax.text(cx, -0.11, b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.2 * P9_FONT_SCALE, color="#7dd3fc")
            ax.text(cx, -0.19, ld["r3"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.8 * P9_FONT_SCALE, color="#c4b5fd")
            ax.text(
                cx, -0.27, ld["tag"], transform=ax.get_xaxis_transform(), ha="center", va="center",
                fontsize=8.0 * P9_FONT_SCALE, fontweight="bold",
                color="#ffffff" if ld["is_alert"] else "#86efac",
                bbox=dict(boxstyle="round,pad=0.18", fc="#991b1b" if ld["is_alert"] else "#14532d", ec="none"),
            )

        ax.grid(True, axis="y", ls="--", alpha=0.22, color="#94a3b8")
        ax.legend(loc="upper left", fontsize=8.5 * P9_FONT_SCALE, facecolor="#0f1b33", edgecolor="#334155", labelcolor="#e2e8f0")
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

    _draw_track(bounds[:6], f"上軌（前 6 個月）：{bounds[0]['ym']} ~ {bounds[5]['ym']}")
    _draw_track(bounds[6:], f"下軌（後 6 個月）：{bounds[6]['ym']} ~ {bounds[11]['ym']}")

    return {
        "stock_el": stock_el,
        "ipo_zod": ipo_zodiac,
        "cp": cp,
        "ann_vol": ann_vol,
        "prices": prices,
        "flags": flags,
        "walls": walls,
        "earn_dates": earn_dates,
        "repo_item": repo_item,
    }


def _score_to_light_label(score: float) -> str:
    if score >= 62.0:
        return "绿灯·适合进场"
    if score >= 46.0:
        return "黄灯·谨慎观望/分批"
    return "红灯·暂不适合进场"


def _render_21_factors_summary_page(symbol: str, records: list[dict]) -> None:
    st.markdown(
        f"<div style='background:#07193d; border:1px solid #38bdf8; border-radius:8px; "
        f"padding:10px 14px; margin:14px 0 8px 0; font-size:19px; font-weight:800; color:#f8fafc;'>"
        f"📋 统计21个因素的结果 — {symbol}（全量统一汇总图表与明细）</div>",
        unsafe_allow_html=True,
    )

    scores = [float(r["score"]) for r in records]
    green_cnt = sum(1 for s in scores if s >= 62.0)
    yellow_cnt = sum(1 for s in scores if 46.0 <= s < 62.0)
    red_cnt = sum(1 for s in scores if s < 46.0)
    avg_score = float(np.mean(scores)) if scores else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("21因子均分", f"{avg_score:.1f}")
    k2.metric("绿灯偏多", f"{green_cnt} / 21")
    k3.metric("黄灯观望", f"{yellow_cnt} / 21")
    k4.metric("红灯防守", f"{red_cnt} / 21")

    labels = [f"{r['idx']:02d}·{r['short_title']}" for r in records]
    colors = ["#22c55e" if s >= 62.0 else ("#facc15" if s >= 46.0 else "#ef4444") for s in scores]

    fig_sum = go.Figure(
        go.Bar(
            x=labels,
            y=scores,
            marker_color=colors,
            text=[f"{s:.1f}" for s in scores],
            textposition="outside",
        )
    )
    fig_sum.add_hline(y=62.0, line_dash="dash", line_color="#22c55e", annotation_text="绿灯线 62")
    fig_sum.add_hline(y=46.0, line_dash="dot", line_color="#ef4444", annotation_text="红灯线 46")
    fig_sum.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
        height=420,
        margin=dict(l=20, r=20, t=30, b=95),
        yaxis=dict(range=[0, 108], gridcolor="#1e3a8a"),
        xaxis=dict(tickangle=-35, tickfont=dict(size=12, color="#e2e8f0")),
    )
    st.plotly_chart(fig_sum, use_container_width=True, key=f"p2_21_summary_chart_{symbol}")

    df_sum = pd.DataFrame(
        [
            {
                "序号": f"{r['idx']:02d}",
                "因素标目": r["title"],
                "得分": round(float(r["score"]), 1),
                "灯号结果": r["light"],
                "核心读取": r["readout"],
                "操盘结论": r["summary"],
            }
            for r in records
        ]
    )
    st.dataframe(df_sum, use_container_width=True, hide_index=True)


def _build_21_factor_grid_fig(
    idx_num: int,
    short_title: str,
    score: float,
    spot: float,
    cw_val: float,
    pw_val: float,
) -> go.Figure:
    sc = float(score)
    color = "#22c55e" if sc >= 62.0 else ("#facc15" if sc >= 46.0 else "#ef4444")

    if idx_num in (2, 6, 9, 14, 15, 18, 19, 20):
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=sc,
                number={"font": {"size": 28, "color": color}},
                gauge={
                    "axis": {"range": [0, 100], "tickfont": {"size": 11}},
                    "bar": {"color": color},
                    "bgcolor": "#091d42",
                },
            )
        )
        fig.update_layout(height=220, margin=dict(l=14, r=14, t=24, b=10))
    else:
        labels = ["PW", "现价", "CW", "得分"]
        vals = [round(pw_val, 2), round(spot, 2), round(cw_val, 2), round(sc, 1)]
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=vals,
                marker_color=["#f59e0b", "#38bdf8", "#ef4444", color],
                text=[f"{v:.1f}" for v in vals],
                textposition="outside",
            )
        )
        fig.update_layout(
            height=220,
            margin=dict(l=12, r=12, t=28, b=28),
            xaxis=dict(tickfont=dict(size=11, color="#e2e8f0")),
            yaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=11, color="#cbd5e1")),
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
        title=dict(text=f"F{idx_num:02d}·{short_title}", font=dict(size=13, color="#f8fafc")),
    )
    return fig


def render_21_factors_independent_grid(
    symbol: str,
    records: list[dict],
    spot: float,
    cw_val: float,
    pw_val: float,
) -> None:
    st.markdown(
        f"<div style='background:#07193d; border:1px solid #38bdf8; border-radius:8px; "
        f"padding:10px 14px; margin:14px 0 8px 0; font-size:19px; font-weight:800; color:#f8fafc;'>"
        f"🧩 21 个因素本身独立统计图表网格 — {symbol}</div>",
        unsafe_allow_html=True,
    )

    light_filter = st.radio(
        "筛选灯号",
        ["全部 21 项", "仅绿灯", "仅黄灯", "仅红灯"],
        horizontal=True,
        key=f"p2_21_grid_filter_{symbol}",
    )

    def _keep(rec: dict) -> bool:
        s = float(rec.get("score", 0.0))
        if light_filter == "仅绿灯":
            return s >= 62.0
        if light_filter == "仅黄灯":
            return 46.0 <= s < 62.0
        if light_filter == "仅红灯":
            return s < 46.0
        return True

    filtered = [r for r in records if _keep(r)] or records

    for i in range(0, len(filtered), 3):
        cols = st.columns(3, gap="medium")
        for j, rec in enumerate(filtered[i : i + 3]):
            idx_num = int(rec["idx"])
            sc = float(rec["score"])
            badge_col = "#22c55e" if sc >= 62.0 else ("#facc15" if sc >= 46.0 else "#ef4444")
            with cols[j]:
                st.markdown(
                    f"<div style='background:#07193d; border:1px solid #1e3a8a; border-radius:8px; "
                    f"padding:8px 10px; margin-bottom:6px;'>"
                    f"<div style='display:flex; justify-content:space-between; font-weight:800; color:#f8fafc;'>"
                    f"<span>[{idx_num:02d}] {rec['short_title']}</span>"
                    f"<span style='color:{badge_col};'>{sc:.1f}分</span>"
                    f"</div>"
                    f"<div style='font-size:12px; color:#cbd5e1; margin-top:3px;'>{rec['readout']}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                fig_g = _build_21_factor_grid_fig(
                    idx_num=idx_num,
                    short_title=str(rec["short_title"]),
                    score=sc,
                    spot=spot,
                    cw_val=cw_val,
                    pw_val=pw_val,
                )
                st.plotly_chart(
                    fig_g,
                    use_container_width=True,
                    key=f"p2_grid_f{idx_num:02d}_{symbol}",
                )


def _pick_row_series(df: pd.DataFrame | None, candidates: list[str]) -> pd.Series | None:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return None
    idx_map = {str(i).strip().lower(): i for i in df.index}
    for cand in candidates:
        key = cand.strip().lower()
        if key in idx_map:
            s = pd.to_numeric(df.loc[idx_map[key]], errors="coerce").dropna()
            if len(s) > 0:
                return s
    for cand in candidates:
        key = cand.strip().lower()
        for low_k, orig_i in idx_map.items():
            if key in low_k:
                s = pd.to_numeric(df.loc[orig_i], errors="coerce").dropna()
                if len(s) > 0:
                    return s
    return None


def _calc_yoy_from_series(s: pd.Series | None) -> float | None:
    if s is None or len(s) < 5:
        return None
    cur_v = float(s.iloc[0])
    prev_yoy_v = float(s.iloc[4])
    if abs(prev_yoy_v) > 1e-6:
        return round(((cur_v - prev_yoy_v) / abs(prev_yoy_v)) * 100.0, 1)
    return None


@st.cache_data(ttl=300, show_spinner=False)
def _yf_direct_snapshot(sym: str) -> dict:
    if yf is None:
        return {}
    out: dict = {}
    try:
        tk = yf.Ticker(sym)
        hist = tk.history(period="1y", interval="1d", auto_adjust=False)
        if hist is not None and not hist.empty:
            hist = hist.reset_index()
            if "Date" not in hist.columns and "Datetime" in hist.columns:
                hist["Date"] = hist["Datetime"]
            out["hist_df"] = hist
            closes = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            vols = pd.to_numeric(hist["Volume"], errors="coerce").dropna() if "Volume" in hist.columns else pd.Series(dtype=float)
            if len(closes) >= 1:
                out["price"] = round(float(closes.iloc[-1]), 2)
                out["prev"] = round(float(closes.iloc[-2]), 2) if len(closes) >= 2 else out["price"]
                out["ma20"] = round(float(closes.tail(20).mean()), 2)
                out["ma50"] = round(float(closes.tail(50).mean()), 2)
                out["ma200"] = round(float(closes.tail(200).mean()), 2)
                out["hi52"] = round(float(closes.max()), 2)
                out["lo52"] = round(float(closes.min()), 2)
                if len(closes) >= 15:
                    delta = closes.diff()
                    gain = delta.clip(lower=0).rolling(14).mean()
                    loss = (-delta.clip(upper=0)).rolling(14).mean()
                    rs = gain / loss.replace(0, np.nan)
                    rsi_s = 100.0 - (100.0 / (1.0 + rs))
                    if pd.notna(rsi_s.iloc[-1]):
                        out["rsi"] = round(float(rsi_s.iloc[-1]), 1)
                rets = closes.pct_change().dropna()
                if len(rets) >= 5:
                    out["annual_vol"] = round(float(rets.std() * np.sqrt(252.0)), 4)
            if len(vols) >= 5 and float(vols.tail(20).mean()) > 0:
                out["vol_ratio"] = round(float(vols.iloc[-1] / vols.tail(20).mean()), 2)

        info = {}
        try:
            info = tk.info or {}
        except Exception:
            info = {}

        if isinstance(info, dict) and info:
            if info.get("shortName") or info.get("longName"):
                out["name"] = info.get("shortName") or info.get("longName")
            if info.get("currentPrice") or info.get("regularMarketPrice"):
                out["price"] = round(float(info.get("currentPrice") or info.get("regularMarketPrice")), 2)
            if info.get("previousClose") or info.get("regularMarketPreviousClose"):
                out["prev"] = round(float(info.get("previousClose") or info.get("regularMarketPreviousClose")), 2)
            if info.get("trailingPE") or info.get("forwardPE"):
                out["pe"] = round(float(info.get("trailingPE") or info.get("forwardPE")), 2)
            if info.get("targetMeanPrice"):
                out["tgt_px"] = round(float(info.get("targetMeanPrice")), 2)
            if info.get("fiftyTwoWeekHigh"):
                out["hi52"] = round(float(info.get("fiftyTwoWeekHigh")), 2)
            if info.get("fiftyTwoWeekLow"):
                out["lo52"] = round(float(info.get("fiftyTwoWeekLow")), 2)
            if info.get("revenueGrowth") is not None:
                out["rev_growth"] = round(float(info.get("revenueGrowth")) * 100.0, 1)
            if info.get("earningsGrowth") is not None:
                out["earn_growth"] = round(float(info.get("earningsGrowth")) * 100.0, 1)
            if info.get("returnOnEquity") is not None:
                out["roe"] = round(float(info.get("returnOnEquity")) * 100.0, 1)
            fcf = info.get("freeCashflow")
            rev = info.get("totalRevenue")
            if fcf is not None and rev and float(rev) > 0:
                out["fcf_margin"] = round(float(fcf) / float(rev) * 100.0, 1)

        try:
            q_inc = tk.quarterly_income_stmt
            q_bs = tk.quarterly_balance_sheet
            q_cf = tk.quarterly_cashflow

            rev_s = _pick_row_series(q_inc, ["Total Revenue", "Operating Revenue", "Revenue"])
            ni_s = _pick_row_series(q_inc, ["Net Income", "Net Income Common Stockholders"])
            eq_s = _pick_row_series(q_bs, ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"])
            fcf_s = _pick_row_series(q_cf, ["Free Cash Flow"])
            if fcf_s is None:
                ocf_s = _pick_row_series(q_cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
                capex_s = _pick_row_series(q_cf, ["Capital Expenditure", "Capital Expenditures"])
                if ocf_s is not None and capex_s is not None:
                    fcf_s = ocf_s - capex_s.abs()

            if out.get("rev_growth") in (None, 0.0):
                rev_yoy = _calc_yoy_from_series(rev_s)
                if rev_yoy is not None:
                    out["rev_growth"] = rev_yoy

            if out.get("earn_growth") in (None, 0.0):
                ni_yoy = _calc_yoy_from_series(ni_s)
                if ni_yoy is not None:
                    out["earn_growth"] = ni_yoy

            if out.get("roe") in (None, 0.0) and ni_s is not None and eq_s is not None:
                ni_ttm = float(ni_s.iloc[: min(4, len(ni_s))].sum())
                eq_cur = float(eq_s.iloc[0])
                if abs(eq_cur) > 1e-6:
                    out["roe"] = round((ni_ttm / eq_cur) * 100.0, 1)

            if out.get("fcf_margin") in (None, 0.0) and fcf_s is not None and rev_s is not None:
                fcf_cur = float(fcf_s.iloc[0])
                rev_cur = float(rev_s.iloc[0])
                if abs(rev_cur) > 1e-6:
                    out["fcf_margin"] = round((fcf_cur / rev_cur) * 100.0, 1)
        except Exception:
            pass

        try:
            exps = list(tk.options or [])
            cols_yf = []
            for exp_s in exps[:6]:
                ch = tk.option_chain(exp_s)
                cdf, pdf = ch.calls, ch.puts
                cw = float(cdf.loc[cdf["openInterest"].idxmax(), "strike"]) if (cdf is not None and not cdf.empty and cdf["openInterest"].notna().any()) else None
                pw = float(pdf.loc[pdf["openInterest"].idxmax(), "strike"]) if (pdf is not None and not pdf.empty and pdf["openInterest"].notna().any()) else None
                c_oi = float(cdf["openInterest"].fillna(0).sum()) if (cdf is not None and not cdf.empty) else 0.0
                p_oi = float(pdf["openInterest"].fillna(0).sum()) if (pdf is not None and not pdf.empty) else 0.0
                iv_m = float(cdf["impliedVolatility"].dropna().median()) if (cdf is not None and not cdf.empty and cdf["impliedVolatility"].notna().any()) else 0.0
                cols_yf.append({
                    "exp": exp_s,
                    "call_wall": cw,
                    "put_wall": pw,
                    "call_oi": c_oi,
                    "put_oi": p_oi,
                    "iv": iv_m,
                })
            if cols_yf:
                out["cols_data"] = cols_yf
        except Exception:
            pass
    except Exception:
        pass
    return out


def _shift_year_month(base_dt: date, month_offset: int) -> date:
    total_m = (base_dt.year * 12 + (base_dt.month - 1)) + int(month_offset)
    y = total_m // 12
    m = total_m % 12 + 1
    return date(y, m, 15)


def _compute_dynamic_exp_keys(ref_dt: date) -> tuple[str, str]:
    prev_day = ref_dt - timedelta(days=1)
    while prev_day.weekday() >= 5:
        prev_day -= timedelta(days=1)

    min_start_day = ref_dt
    while min_start_day.weekday() >= 5:
        min_start_day += timedelta(days=1)

    return prev_day.strftime("%Y-%m-%d"), min_start_day.strftime("%Y-%m-%d")


def _extract_real_wall_series(
    cols_data: list[dict],
    spot: float,
    d2_cw: float | None,
    d2_pw: float | None,
) -> tuple[list[float], list[float], bool]:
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
            return [round(float(v), 2) for v in np.interp(np.arange(6), xp, fp)]
        base = float(vals[0]) if len(vals) == 1 else float(anchor)
        return [round(base * (1.0 + 0.012 * (i - 2)), 2) for i in range(6)]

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

    if delta_trend >= 1.5 or (abs(delta_trend) < 1.5 and float(opt_index_vals[-1]) >= cur_val):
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
            line=dict(color=line_col, width=3.2),
            marker=dict(size=10, color=line_col),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=cw_series,
            mode="lines+markers",
            name="Call 墙 ($)",
            line=dict(color="#38bdf8", width=2.2, dash="dash"),
            marker=dict(size=7, color="#38bdf8"),
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=pw_series,
            mode="lines+markers",
            name="Put 墙 ($)",
            line=dict(color="#f59e0b", width=2.2, dash="dot"),
            marker=dict(size=7, color="#f59e0b"),
        ),
        secondary_y=True,
    )
    fig.add_hline(
        y=spot,
        line_dash="dot",
        line_color="#e2e8f0",
        line_width=1.5,
        annotation_text=f"现价 ${spot:.2f}",
        annotation_position="top left",
        secondary_y=True,
    )
    fig.update_yaxes(title_text="期权指数 (0-100)", range=[0, 105], secondary_y=False)
    fig.update_yaxes(title_text="多空墙 / 现价 ($)", secondary_y=True)

    banner_bg = "#0b281c" if is_rising else "#2a0d14"
    banner_bd = "#22c55e" if is_rising else "#ef4444"
    banner_fg = "#86efac" if is_rising else "#fca5a5"
    arrow_ch = "▲" if is_rising else "▼"
    banner_html = (
        f"<div style='background:{banner_bg}; border:1px solid {banner_bd}; color:{banner_fg}; "
        f"padding:10px 14px; border-radius:8px; margin-bottom:10px; font-weight:800; font-size:17px;'>"
        f"{arrow_ch} {trend_label} · {symbol}（{month_dates[0].strftime('%Y/%m')} ~ {month_dates[-1].strftime('%Y/%m')} · {src_tag}）："
        f"过去2月~本月均分 {past_cur_avg:.1f} → 未来3月均分 {future_3m_avg:.1f}（{delta_trend:+.1f}），"
        f"现价 ${spot:.2f} | 本月 Call墙 ${cw_series[2]:.2f} / Put墙 ${pw_series[2]:.2f}"
        f"</div>"
    )

    factor_score = round(float(np.clip(50.0 + delta_trend * 2.5 + (cur_val - 50.0) * 0.35, 15.0, 95.0)), 1)
    summary_text = (
        f"[{src_tag}] 6个月期权监控判定【{trend_label}】（本月指数 {cur_val:.1f}，未来3月均值 {future_3m_avg:.1f}）；"
        f"现价 ${spot:.2f}，Call 墙 ${cw_series[2]:.2f} / Put 墙 ${pw_series[2]:.2f}。"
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
        "src_tag": src_tag,
        "summary_text": summary_text,
        "banner_html": banner_html,
    }


def _build_1y_us_rates_vs_stock_fig(symbol: str, spot: float, hist_df: pd.DataFrame, ref_date: date) -> dict:
    month_dates = [_shift_year_month(ref_date, off) for off in range(-11, 1)]
    labels = [d.strftime("%Y/%m") for d in month_dates]

    seed_v = sum(ord(c) for c in symbol.upper())
    rates_curve = np.round(
        4.75 + 0.35 * np.sin(np.linspace(-2.2, 1.4, 12) + (seed_v % 5) * 0.2),
        2,
    )
    if not hist_df.empty and "Close" in hist_df.columns and "Date" in hist_df.columns:
        tmp = hist_df.copy()
        tmp["dt"] = pd.to_datetime(tmp["Date"], errors="coerce")
        tmp["px"] = pd.to_numeric(tmp["Close"], errors="coerce")
        tmp = tmp.dropna(subset=["dt", "px"]).sort_values("dt")
        if len(tmp) >= 12:
            idx_pos = np.linspace(0, len(tmp) - 1, 12).astype(int)
            stock_1y = np.round(tmp["px"].iloc[idx_pos].to_numpy(dtype=float), 2)
        else:
            stock_1y = np.round(spot * (1.0 + np.linspace(-0.14, 0.04, 12)), 2)
    else:
        stock_1y = np.round(spot * (1.0 + np.linspace(-0.14, 0.04, 12)), 2)

    rate_chg_1y = float(rates_curve[-1] - rates_curve[0])
    rate_chg_last3m = float(rates_curve[-1] - rates_curve[-4])
    stock_chg_1y = ((float(stock_1y[-1]) - float(stock_1y[0])) / float(stock_1y[0]) * 100.0) if float(stock_1y[0]) > 0 else 0.0

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_vrect(x0=labels[0], x1=labels[5], fillcolor="rgba(248, 113, 113, 0.07)", line_width=0)
    fig.add_vrect(x0=labels[5], x1=labels[-1], fillcolor="rgba(34, 197, 94, 0.07)", line_width=0)

    fig.add_trace(
        go.Scatter(
            x=labels,
            y=rates_curve,
            mode="lines+markers",
            name="美国利率参考 (%)",
            line=dict(color="#facc15", width=3.0),
            marker=dict(size=8, color="#facc15"),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=labels,
            y=stock_1y,
            mode="lines+markers",
            name=f"{symbol} 区间股价走势 ($)",
            line=dict(color="#38bdf8", width=3.0),
            marker=dict(size=8, color="#38bdf8"),
        ),
        secondary_y=True,
    )
    fig.update_yaxes(title_text="利率水平 (%)", secondary_y=False)
    fig.update_yaxes(title_text=f"{symbol} 股价 ($)", secondary_y=True)

    if rate_chg_last3m <= -0.15:
        regime_txt = "利率下行缓解折现压力，偏利好股市估值与成长股"
        score = 68.0
    elif rate_chg_last3m >= 0.15:
        regime_txt = "利率上行抬升贴现率，压制高估值标的并增加波动"
        score = 42.0
    else:
        regime_txt = "利率高位盘整，股市更多由盈利兑现与资金面驱动"
        score = 56.0

    readout = (
        f"当前利率参考 {rates_curve[-1]:.2f}%（近3月 {rate_chg_last3m:+.2f}%，近1年 {rate_chg_1y:+.2f}%）｜"
        f"{symbol} 区间涨跌 {stock_chg_1y:+.1f}%｜{regime_txt}"
    )
    summary = (
        f"利息上涨通常抬高无风险利率与折现率、压制估值倍数；利息下跌通常降低融资与折现成本、利好估值修复。"
        f"当前：{readout}"
    )
    return {"fig": fig, "score": score, "readout": readout, "summary": summary}


def _build_volatility_amplitude_ladder(
    symbol: str,
    spot: float,
    ann_vol: float,
    hist_df: pd.DataFrame,
    call_wall: float,
) -> dict:
    daily_pcts: list[float] = []
    wick_down_pcts: list[float] = []
    up_pcts: list[float] = []

    if not hist_df.empty and "Close" in hist_df.columns:
        cl = pd.to_numeric(hist_df["Close"], errors="coerce").dropna()
        if len(cl) >= 5:
            rets = cl.pct_change().dropna() * 100.0
            daily_pcts = rets.abs().tolist()
            up_pcts = rets[rets > 0].tolist()
            wick_down_pcts = rets[rets < 0].abs().tolist()

        if "High" in hist_df.columns and "Low" in hist_df.columns:
            hi = pd.to_numeric(hist_df["High"], errors="coerce")
            lo = pd.to_numeric(hist_df["Low"], errors="coerce")
            valid = pd.DataFrame({"c": cl, "h": hi, "l": lo}).dropna()
            valid = valid[valid["c"] > 0]
            if not valid.empty:
                intraday_span = ((valid["h"] - valid["l"]) / valid["c"] * 100.0).tolist()
                wick_down_pcts.extend(intraday_span)

    est_daily = max(float(np.median(daily_pcts)) if daily_pcts else (ann_vol / np.sqrt(252.0) * 100.0), 0.8)
    est_up = max(float(np.percentile(up_pcts, 55)) if up_pcts else est_daily * 1.05, 0.9)
    est_pos_spike = max(float(np.percentile(up_pcts, 90)) if up_pcts else est_daily * 2.4, est_up * 1.8)

    normal_intraday_dn = round(est_daily, 2)
    moderate_dn = round(max(float(np.percentile(daily_pcts, 75)) if daily_pcts else est_daily * 1.8, normal_intraday_dn * 1.6), 2)
    large_dn = round(max(float(np.percentile(daily_pcts, 90)) if daily_pcts else est_daily * 2.8, moderate_dn * 1.5), 2)
    wick_spike_dn = round(max(float(np.percentile(wick_down_pcts, 92)) if wick_down_pcts else est_daily * 3.5, large_dn * 1.25), 2)
    black_swan_dn = round(max(float(np.max(wick_down_pcts)) if wick_down_pcts else est_daily * 5.5, wick_spike_dn * 1.45), 2)

    normal_intraday_up = round(est_up, 2)
    bull_news_up = round(max(est_pos_spike, normal_intraday_up * 2.2), 2)
    opt_breakout_up = round(
        max(((float(call_wall) - spot) / spot * 100.0) if (call_wall > spot > 0) else (bull_news_up * 1.35), bull_news_up * 1.15),
        2,
    )

    tiers = [
        ("期权冲破", f"+{opt_breakout_up:.2f}%", round(spot * (1.0 + opt_breakout_up / 100.0), 2), "#4ade80", "出场/止盈", "top right"),
        ("利好升幅", f"+{bull_news_up:.2f}%", round(spot * (1.0 + bull_news_up / 100.0), 2), "#38bdf8", "冲高减仓", "bottom right"),
        ("日内升幅", f"+{normal_intraday_up:.2f}%", round(spot * (1.0 + normal_intraday_up / 100.0), 2), "#a3e635", "常规拉升", "top left"),
        ("日内波动", f"-{normal_intraday_dn:.2f}%", round(spot * (1.0 - normal_intraday_dn / 100.0), 2), "#facc15", "日常轻仓", "top left"),
        ("中度波动", f"-{moderate_dn:.2f}%", round(spot * (1.0 - moderate_dn / 100.0), 2), "#fb923c", "18周第1档", "bottom left"),
        ("大幅波动", f"-{large_dn:.2f}%", round(spot * (1.0 - large_dn / 100.0), 2), "#f87171", "18周第2档", "top left"),
        ("插针幅度", f"-{wick_spike_dn:.2f}%", round(spot * (1.0 - wick_spike_dn / 100.0), 2), "#e11d48", "深水下影", "bottom left"),
        ("黑天鹅", f"-{black_swan_dn:.2f}%", round(spot * (1.0 - black_swan_dn / 100.0), 2), "#991b1b", "极端风控", "top left"),
    ]

    fig = go.Figure()
    for name_t, pct_s, px_v, col_t, role_t, ann_pos in tiers:
        fig.add_hline(
            y=px_v,
            line_dash="dash" if "波动" in name_t or "升幅" in name_t else "dot",
            line_color=col_t,
            line_width=1.8,
            annotation_text=f"{name_t} {pct_s} (${px_v:.2f}·{role_t})",
            annotation_position=ann_pos,
            annotation_font=dict(size=12, color=col_t),
        )

    if not hist_df.empty and "Close" in hist_df.columns:
        dt_lbl = pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d")
        cls_s = pd.to_numeric(hist_df["Close"], errors="coerce")
        fig.add_trace(go.Scatter(x=dt_lbl, y=cls_s, mode="lines", name=f"{symbol} 历史收盘", line=dict(color="#e2e8f0", width=2.5)))
        fig.update_xaxes(type="category", tickmode="auto", nticks=8)
    else:
        fig.add_trace(
            go.Scatter(
                x=["T-4", "T-3", "T-2", "T-1", "现价"],
                y=[spot * 0.98, spot * 0.99, spot * 1.01, spot * 0.995, spot],
                mode="lines+markers",
                name=f"{symbol} 参考序列",
            )
        )

    right_rows_html = "".join(
        [
            f"<div style='display:flex; justify-content:space-between; align-items:center; padding:6px 10px; "
            f"margin-bottom:6px; border-radius:6px; background:#091d42; border-left:4px solid {col_t};'>"
            f"<div><div style='font-size:15px; font-weight:800; color:#f8fafc;'>{name_t}</div>"
            f"<div style='font-size:13px; color:#94a3b8;'>{role_t}</div></div>"
            f"<div style='text-align:right;'><div style='font-size:16px; font-weight:800; color:{col_t};'>{pct_s}</div>"
            f"<div style='font-size:15px; font-weight:700; color:#ffffff;'>${px_v:.2f}</div></div>"
            f"</div>"
            for name_t, pct_s, px_v, col_t, role_t, _ in tiers
        ]
    )
    right_panel_html = (
        f"<div style='background:#07193d; border:1px solid #1e3a8a; border-radius:8px; padding:12px;'>"
        f"<div style='font-size:17px; font-weight:800; color:#38bdf8; margin-bottom:8px;'>"
        f"📐 {symbol} 波动幅度与挂单/18周参考（现价 ${spot:.2f}）</div>"
        f"{right_rows_html}</div>"
    )

    payload_18w_levels = {
        "normal_intraday_dn_pct": -normal_intraday_dn,
        "moderate_dn_pct": -moderate_dn,
        "large_dn_pct": -large_dn,
        "wick_spike_dn_pct": -wick_spike_dn,
        "black_swan_dn_pct": -black_swan_dn,
        "normal_intraday_up_pct": normal_intraday_up,
        "bull_news_up_pct": bull_news_up,
        "opt_breakout_up_pct": opt_breakout_up,
        "moderate_dn_px": round(spot * (1.0 - moderate_dn / 100.0), 2),
        "large_dn_px": round(spot * (1.0 - large_dn / 100.0), 2),
        "black_swan_dn_px": round(spot * (1.0 - black_swan_dn / 100.0), 2),
        "opt_breakout_up_px": round(spot * (1.0 + opt_breakout_up / 100.0), 2),
    }

    readout = (
        f"日内波动 -{normal_intraday_dn:.2f}% / 升幅 +{normal_intraday_up:.2f}%｜"
        f"中度 -{moderate_dn:.2f}% / 大幅 -{large_dn:.2f}% / 插针 -{wick_spike_dn:.2f}% / 黑天鹅 -{black_swan_dn:.2f}%｜"
        f"利好 +{bull_news_up:.2f}% / 期权冲破 +{opt_breakout_up:.2f}%"
    )
    summary = (
        f"挂单承接参考中度(-{moderate_dn:.2f}%)与大幅(-{large_dn:.2f}%)，极端防守看黑天鹅(-{black_swan_dn:.2f}%)；"
        f"冲高与18周出场参考利好升幅(+{bull_news_up:.2f}%)与期权冲破(+{opt_breakout_up:.2f}%)。"
    )
    score = round(float(np.clip(65.0 - max(0.0, large_dn - 8.0) * 1.5, 35.0, 82.0)), 1)
    return {
        "fig": fig,
        "right_panel_html": right_panel_html,
        "payload_18w_levels": payload_18w_levels,
        "readout": readout,
        "summary": summary,
        "score": score,
    }


def _sync_18w_window_payload_for_p3(
    symbol: str,
    spot: float,
    bundle: dict,
    er_info: dict,
    f8_data: dict,
    cols_data: list[dict],
    vol_ladder_levels: dict,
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
        "vol_amplitude_levels": vol_ladder_levels,
    }
    st.session_state.p2_to_p3_18w_payload = payload_store


def _build_traffic_lights_and_readout_html(score: float, readout_text: str) -> str:
    status_label = _score_to_light_label(score)
    light_state = "GREEN" if score >= 62.0 else ("YELLOW" if score >= 46.0 else "RED")

    def _lamp(color_hex: str, active: bool) -> str:
        glow = f"box-shadow:0 0 10px {color_hex}; opacity:1.0; transform:scale(1.08);" if active else "opacity:0.22;"
        return (
            f"<span style='display:inline-block; width:16px; height:16px; border-radius:50%; "
            f"background:{color_hex}; border:1px solid #ffffff; vertical-align:middle; margin-right:5px; {glow}'></span>"
        )

    return (
        f"<div style='display:flex; align-items:center; flex-wrap:wrap; gap:10px; "
        f"background:#091d42; border:1px solid #1e3a8a; border-radius:7px; padding:8px 12px; margin:8px 0 10px 0;'>"
        f"<div style='display:inline-flex; align-items:center; white-space:nowrap;'>"
        f"{_lamp('#ef4444', light_state == 'RED')}"
        f"{_lamp('#facc15', light_state == 'YELLOW')}"
        f"{_lamp('#22c55e', light_state == 'GREEN')}"
        f"<span style='font-size:16px; font-weight:800; color:#f8fafc; margin-left:4px;'>[{status_label}]</span>"
        f"</div>"
        f"<div style='font-size:16px; color:#cbd5e1; line-height:1.4;'>"
        f"<b style='color:#38bdf8;'>当前读取：</b>{readout_text}"
        f"</div>"
        f"</div>"
    )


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
    readout_text: str,
    chart_key: str,
    extra_html: str = "",
    right_side_html: str = "",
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
        font=dict(size=17, color="#f8fafc"),
        height=440,
        margin=dict(l=18, r=18, t=32, b=40),
        xaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=16, color="#e2e8f0")),
        yaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=16, color="#e2e8f0")),
    )

    lights_and_readout = _build_traffic_lights_and_readout_html(score, readout_text)

    st.markdown("<div class='factor-card'>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='factor-stock-banner'>"
        f"<div style='font-size:24px; font-weight:800; color:#f8fafc;'>"
        f"<span style='color:#38bdf8;'>[{idx_num:02d}/21]</span> {title}"
        f"</div>"
        f"<div style='display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:6px;'>"
        f"<span style='font-size:21px; font-weight:800; color:#facc15;'>{symbol}</span>"
        f"<span style='font-size:17px; color:#cbd5e1;'>({stock_name})</span>"
        f"<span style='font-size:21px; font-weight:800; color:#ffffff;'>${spot:.2f}</span>"
        f"<span style='font-size:18px; font-weight:700; color:{chg_col};'>({chg_pct:+.2f}%)</span>"
        f"<span style='background:{badge_bg}; border:1px solid {badge_col}; color:{badge_col}; padding:3px 10px; border-radius:6px; font-size:17px; font-weight:800;'>"
        f"{score:.1f}分 · {badge_txt}</span>"
        f"</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown(lights_and_readout, unsafe_allow_html=True)
    if extra_html:
        st.markdown(extra_html, unsafe_allow_html=True)

    if right_side_html:
        c_chart, c_side = st.columns([3.4, 1.6])
        with c_chart:
            st.plotly_chart(fig, use_container_width=True, key=chart_key)
        with c_side:
            st.markdown(right_side_html, unsafe_allow_html=True)
    else:
        st.plotly_chart(fig, use_container_width=True, key=chart_key)

    st.markdown(f"<div class='factor-action-bar' style='font-size:17px;'>📌 <b>操盘联动结论：</b>{summary_text}</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_14_factor_radar_page(*args, **kwargs) -> None:
    sym = str(
        st.session_state.get("p2_active_ticker")
        or st.session_state.get("selected_ticker")
        or kwargs.get("symbol")
        or "NVDA"
    ).upper().strip()

    st.markdown(f"### 📊 21因子多维雷达监控 — **{sym}**")
    _render_ticker_switch_dropdown(sym)

    for _fn_name in (
        "fetch_dual_rail_quote",
        "fetch_stock_metrics",
        "compute_14_factors_bundle",
        "fetch_earnings_dates_info",
        "pull_and_filter_real_expirations",
    ):
        if _fn_name not in globals() or not callable(globals().get(_fn_name)):
            _cand = getattr(_ce, _fn_name, None) or st.session_state.get(_fn_name)
            if callable(_cand):
                globals()[_fn_name] = _cand

    now_dt = datetime.today()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0) or st.session_state.get("refresh_nonce", 0) or 0)
    use_live = bool(
        st.session_state.get(
            "use_live_api",
            st.session_state.get("live_api_enabled", st.session_state.get("use_live", True)),
        )
    )

    natal = step1_resolve_individual_stock_fundamentals(sym, ref_dt=now_dt) or {}

    q_row = (
        (kwargs.get("quote_data") if str(kwargs.get("symbol") or "").upper().strip() == sym else None)
        or st.session_state.get(f"dual_rail_quote_{sym}")
        or {}
    )
    if not q_row and "fetch_dual_rail_quote" in globals() and callable(globals()["fetch_dual_rail_quote"]):
        try:
            q_row = globals()["fetch_dual_rail_quote"](sym, use_live, nonce) or {}
        except Exception:
            q_row = {}

    m = {}
    if callable(globals().get("fetch_stock_metrics")):
        try:
            m = globals()["fetch_stock_metrics"](sym, live=use_live, refresh_nonce=nonce) or {}
        except Exception:
            m = {}

    yf_snap = _yf_direct_snapshot(sym) if use_live else {}
    if isinstance(yf_snap, dict) and yf_snap:
        for k, v in yf_snap.items():
            if k in ("hist_df", "cols_data"):
                continue
            if m.get(k) in (None, "", 0, 0.0) and v not in (None, ""):
                m[k] = v

    if isinstance(q_row, dict) and q_row:
        if q_row.get("today") not in (None, ""):
            m["price"] = q_row.get("today")
        if q_row.get("prev") not in (None, ""):
            m["prev"] = q_row.get("prev")
        if q_row.get("name"):
            m["name"] = q_row.get("name")
        for k in ("ma20", "ma50", "ma200", "hi52", "lo52", "rsi", "pe", "earnings_date", "src"):
            if q_row.get(k) not in (None, ""):
                m[k] = q_row.get(k)

    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce) or {}

    def _to_num(val, fallback):
        try:
            if val is None or val == "":
                return float(fallback)
            f = float(str(val).replace("$", "").replace(",", "").strip())
            return f if f == f and abs(f) != float("inf") else float(fallback)
        except Exception:
            return float(fallback)

    spot = _to_num(m.get("price"), 150.0)
    prev = _to_num(m.get("prev"), spot)

    # 1. 双轨个股独立五行走势图表（带时间点标注 + 财报日时间点标注 + 字号+30%）
    p9_meta = render_p9_company_dual_track(sym, fallback_spot=spot) or {}

    chg_pct = ((spot - prev) / prev * 100.0) if prev else 0.0
    ma20 = _to_num(m.get("ma20"), spot * 1.01)
    ma50 = _to_num(m.get("ma50"), spot * 1.03)
    ma200 = _to_num(m.get("ma200"), spot * 0.95)
    hi52 = _to_num(m.get("hi52"), spot * 1.20)
    lo52 = _to_num(m.get("lo52"), spot * 0.80)
    rsi14 = _to_num(m.get("rsi"), 50.0)
    pe_val = _to_num(m.get("pe"), 22.0)
    ann_vol = _to_num(m.get("annual_vol"), float(p9_meta.get("ann_vol") or 0.35))

    start_after_key, min_start_key = _compute_dynamic_exp_keys(now_dt.date())
    cols_data = []
    try:
        exp_res = pull_and_filter_real_expirations(
            sym, spot, max_cols=8, start_after_day_key=start_after_key, min_start_day_key=min_start_key, annual_vol=ann_vol
        )
        if isinstance(exp_res, (tuple, list)) and len(exp_res) > 0 and isinstance(exp_res[0], list):
            cols_data = exp_res[0]
    except Exception:
        cols_data = []
    if not cols_data and isinstance(yf_snap.get("cols_data"), list):
        cols_data = yf_snap["cols_data"]

    p9_walls = p9_meta.get("walls") or {}
    cw_val = float(p9_walls.get("cw1") or round(spot * 1.06, 2))
    pw_val = float(p9_walls.get("pw1") or round(spot * 0.94, 2))
    has_live_px = bool((isinstance(q_row, dict) and q_row.get("today") not in (None, "")) or yf_snap.get("price"))
    win_status = "双轨实时模式" if has_live_px else "观察窗口（兜底模式）"

    if isinstance(cols_data, (list, tuple)) and len(cols_data) > 0:
        c_walls, p_walls = [], []
        for col in cols_data:
            if isinstance(col, dict):
                for ck in ("call_wall", "cw", "top_call_strike", "max_call_oi_strike"):
                    if col.get(ck) not in (None, ""):
                        c_walls.append(_to_num(col.get(ck), cw_val))
                        break
                for pk in ("put_wall", "pw", "top_put_strike", "max_put_oi_strike"):
                    if col.get(pk) not in (None, ""):
                        p_walls.append(_to_num(col.get(pk), pw_val))
                        break
        if c_walls:
            cw_val = round(float(sum(c_walls) / len(c_walls)), 2)
        if p_walls:
            pw_val = round(float(sum(p_walls) / len(p_walls)), 2)
        if c_walls or p_walls:
            win_status = f"实盘期权结构（{len(cols_data)}档到期）"

    bundle = None
    if callable(globals().get("compute_14_factors_bundle")):
        try:
            bundle = globals()["compute_14_factors_bundle"](sym, m, cols_data, natal, er_info)
        except Exception:
            bundle = None

    trend_bias = (12.0 if spot >= ma20 else -8.0) + (12.0 if spot >= ma50 else -8.0) + (10.0 if spot >= ma200 else -8.0)
    rsi_bias = max(-12.0, min(12.0, (55.0 - abs(rsi14 - 55.0)) * 0.3))
    dyn_score = round(max(25.0, min(90.0, 55.0 + trend_bias * 0.4 + rsi_bias + chg_pct * 1.2)), 1)

    if not isinstance(bundle, dict):
        bundle = {
            "name": m.get("name") or sym,
            "composite_score": dyn_score,
            "window_status": win_status,
            "b1_pct": -2.5, "b2_pct": -5.0, "b3_pct": -8.0, "trail_pct": 8.0,
            "vol_tier": "高波动" if ann_vol >= 0.45 else ("常规波动" if ann_vol >= 0.22 else "低波动"),
            "cur_lunar": {"r3": "当前节气", "r5": "顺势观察", "r4": "关注量能", "r6": "控制仓位"},
            "scores": {k: 55.0 for k in [
                "f1_fund", "f2_macro", "f3_val", "f4_chip", "f5_tech", "f6_wuxing", "f7_season",
                "f8_opt", "f9_news", "f10_er", "f11_peer", "f12_lvl", "f13_vol", "f14_ev",
            ]},
            "metrics": {
                "rev_growth": _to_num(m.get("rev_growth"), 0.0), "earn_growth": _to_num(m.get("earn_growth"), 0.0),
                "roe": _to_num(m.get("roe"), 0.0), "fcf_margin": _to_num(m.get("fcf_margin"), 0.0),
                "pe": pe_val, "tgt_px": _to_num(m.get("tgt_px"), round(spot * 1.08, 2)),
                "vol_ratio": _to_num(m.get("vol_ratio"), 1.0), "ma20": ma20, "ma50": ma50, "ma200": ma200,
                "rsi": rsi14, "lo52": lo52, "hi52": hi52,
            },
            "hist_df": yf_snap.get("hist_df") if isinstance(yf_snap.get("hist_df"), pd.DataFrame) else pd.DataFrame(),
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
    stock_name = str(bundle.get("name") or m.get("name") or sym)
    cur_li = dict(bundle.get("cur_lunar") or {"r3": "当前节气", "r5": "顺势观察", "r4": "关注量能", "r6": "控制仓位"})
    hist_df = bundle.get("hist_df") if isinstance(bundle.get("hist_df"), pd.DataFrame) and not bundle.get("hist_df").empty else (
        yf_snap.get("hist_df") if isinstance(yf_snap.get("hist_df"), pd.DataFrame) else pd.DataFrame()
    )

    f8_data = _build_6m_option_wall_trend(sym, spot, cols_data if isinstance(cols_data, list) else [], cw_val, pw_val, now_dt.date())
    f15_data = _build_1y_us_rates_vs_stock_fig(sym, spot, hist_df, now_dt.date())
    f16_data = _build_volatility_amplitude_ladder(sym, spot, ann_vol, hist_df, float(f8_data.get("call_wall") or cw_val))

    n_items = bundle.get("news_items") or [{"title": f"{sym} 暂无最新头条", "score": 0.0}]
    raw_moves = er_info.get("hist_moves") or [("Q1", 4.0), ("Q2", -2.0), ("Q3", 5.0), ("Q4", 3.0)]
    er_moves = [(str(x[0]), float(_parse_float_clean(x[1]) or 0.0)) for x in raw_moves if isinstance(x, (list, tuple)) and len(x) >= 2] or [("Q1", 4.0)]
    peers_list = bundle.get("peers_list") or list(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"]))
    p_rows = bundle.get("peer_rows") or [(p, 0.0) for p in peers_list]
    b1_p, b2_p, b3_p = float(bundle.get("b1_pct", -2.5)), float(bundle.get("b2_pct", -5.0)), float(bundle.get("b3_pct", -8.0))
    trail_p = float(bundle.get("trail_pct", 8.0))
    comp_score = float(bundle.get("composite_score", 58.0))
    max_pain_px = round((float(f8_data["call_wall"]) + float(f8_data["put_wall"])) * 0.5, 2)
    gex_val = round(((float(f8_data["call_wall"]) - spot) - (spot - float(f8_data["put_wall"]))) / max(spot, 1.0) * 100.0, 2)
    vwap_est = round((spot + float(mt.get("ma20", spot))) * 0.5, 2)
    rvol_v = float(mt.get("vol_ratio", 1.0))
    dxy_ref, rel_spread = 104.2, round(chg_pct - 0.25, 2)
    is_opex_week = 14 <= now_dt.day <= 21
    hi52_v = max(float(mt.get("hi52", hi52)), spot)
    lo52_v = float(mt.get("lo52", lo52))
    dd_from_hi_pct = ((spot - hi52_v) / hi52_v * 100.0) if hi52_v > 0 else 0.0

    records = [
        {"idx": 1, "short_title": "基本面", "title": "基本面因子（营收 / 盈利 / ROE / FCF）", "score": scores["f1_fund"],
         "readout": f"营收 {mt.get('rev_growth',0):+.1f}%｜ROE {mt.get('roe',0):.1f}%｜FCF率 {mt.get('fcf_margin',0):.1f}%",
         "summary": f"{sym} 基本面评分 {scores['f1_fund']:.1f}。"},
        {"idx": 2, "short_title": "宏观", "title": "宏观环境因子（利率周期 / 流动性 / 月令）", "score": scores["f2_macro"],
         "readout": f"节气：{cur_li.get('r3','')}｜策论：{cur_li.get('r5','')}",
         "summary": f"宏观流动性综合得分 {scores['f2_macro']:.1f}。"},
        {"idx": 3, "short_title": "估值", "title": "估值因子（PE 倍数 / 目标价空间）", "score": scores["f3_val"],
         "readout": f"PE {mt.get('pe',pe_val):.1f}x｜目标价 ${mt.get('tgt_px',spot):.2f}",
         "summary": f"估值评分 {scores['f3_val']:.1f}。"},
        {"idx": 4, "short_title": "筹码", "title": "筹码与资金因子（量比 / 成交量分布）", "score": scores["f4_chip"],
         "readout": f"量比 {rvol_v:.2f}x", "summary": f"资金承接评分 {scores['f4_chip']:.1f}。"},
        {"idx": 5, "short_title": "技术", "title": "技术面因子（均线排列 / RSI14 动量）", "score": scores["f5_tech"],
         "readout": f"MA20 ${mt.get('ma20',ma20):.1f}｜RSI14 {mt.get('rsi',rsi14):.1f}",
         "summary": f"技术动量评分 {scores['f5_tech']:.1f}。"},
        {"idx": 6, "short_title": "五行", "title": "五行节气因子（6个月监控期权走势）", "score": scores["f6_wuxing"],
         "readout": f"五行 {natal.get('element','木')}｜{f8_data['trend_label']}",
         "summary": f"五行节气评分 {scores['f6_wuxing']:.1f}。"},
        {"idx": 7, "short_title": "季节", "title": "季节规律因子（12个月随月五行与假期周期）", "score": scores["f7_season"],
         "readout": f"月份 {now_dt.strftime('%Y-%m')}", "summary": f"季节因子得分 {scores['f7_season']:.1f}。"},
        {"idx": 8, "short_title": "期权墙", "title": "期权多空墙因子（6个月走势监控）", "score": f8_data["score"],
         "readout": f"{f8_data['trend_label']}｜Call ${f8_data['call_wall']:.2f} / Put ${f8_data['put_wall']:.2f}",
         "summary": f8_data["summary_text"]},
        {"idx": 9, "short_title": "舆情", "title": "新闻舆情因子（近期头条情绪打分）", "score": scores["f9_news"],
         "readout": str(n_items[0].get("title", ""))[:36], "summary": f"舆情评分 {scores['f9_news']:.1f}。"},
        {"idx": 10, "short_title": "财报", "title": "财报周期因子（历史 EPS 惊喜与倒计时）", "score": scores["f10_er"],
         "readout": f"下次财报：{er_info.get('next_date') or '无近期'}", "summary": f"财报因子评分 {scores['f10_er']:.1f}。"},
        {"idx": 11, "short_title": "联动", "title": "关联股与供应链联动因子", "score": scores["f11_peer"],
         "readout": ", ".join([f"{x[0]}({x[1]:+.2f}%)" for x in p_rows]), "summary": f"联动评分 {scores['f11_peer']:.1f}。"},
        {"idx": 12, "short_title": "价位", "title": "关键价位因子（52周高低点与三档挂单）", "score": scores["f12_lvl"],
         "readout": f"52周 {lo52_v:.1f}~{hi52_v:.1f}",
         "summary": f"关键位防守评分 {scores['f12_lvl']:.1f}。"},
        {"idx": 13, "short_title": "波动", "title": "波动率因子（动态止损参数）", "score": scores["f13_vol"],
         "readout": f"年化 {ann_vol*100:.1f}%｜止损 {trail_p:.1f}%", "summary": f"波动率评分 {scores['f13_vol']:.1f}。"},
        {"idx": 14, "short_title": "共振", "title": "重大事件与多因子综合共振因子", "score": scores["f14_ev"],
         "readout": f"综合分 {comp_score:.1f}｜{bundle.get('window_status','观察窗口')}",
         "summary": f"综合共振评分 {scores['f14_ev']:.1f}。"},
        {"idx": 15, "short_title": "利率", "title": "美国近1年利率走势与股市涨跌影响图", "score": f15_data["score"],
         "readout": f15_data["readout"], "summary": f15_data["summary"]},
        {"idx": 16, "short_title": "波幅梯", "title": "历史股价波动幅度分层图", "score": f16_data["score"],
         "readout": f16_data["readout"], "summary": f16_data["summary"]},
        {"idx": 17, "short_title": "Gamma", "title": "期权结构与做市商定位因子", "score": 64.0 if gex_val >= 0 else 45.0,
         "readout": f"MaxPain ${max_pain_px:.2f}｜偏度 {gex_val:+.2f}%", "summary": "做市商定位监控。"},
        {"idx": 18, "short_title": "量能", "title": "成交量结构与资金承接因子", "score": 65.0 if (rvol_v >= 1.1 and spot >= vwap_est * 0.99) else 55.0,
         "readout": f"RVOL {rvol_v:.2f}x｜VWAP ${vwap_est:.2f}", "summary": "量价承接监控。"},
        {"idx": 19, "short_title": "美元", "title": "美元指数（DXY）与跨市场相对强弱因子", "score": round(float(np.clip(55.0 + rel_spread * 4.0, 25.0, 85.0)), 1),
         "readout": f"DXY参考 {dxy_ref:.1f}｜超额 {rel_spread:+.2f}%", "summary": "跨市场相对强弱监控。"},
        {"idx": 20, "short_title": "日历", "title": "日历与结算窗口因子", "score": 48.0 if is_opex_week else 63.0,
         "readout": "期权结算/调仓窗口" if is_opex_week else "常规交易窗口", "summary": "结算窗口监控。"},
        {"idx": 21, "short_title": "回撤", "title": "仓位与回撤缓冲因子", "score": round(float(np.clip(55.0 + abs(dd_from_hi_pct) * 0.6, 35.0, 80.0)), 1),
         "readout": f"距52周高 {dd_from_hi_pct:.1f}%", "summary": "回撤缓冲与止损监控。"},
    ]
    for r in records:
        r["light"] = _score_to_light_label(float(r["score"]))

    # 2. 21 个因素统一统计图表
    _render_21_factors_summary_page(sym, records)

    # 3. 21 个因素本身独立的统计图表（3列网格 + 灯号筛选）
    render_21_factors_independent_grid(
        symbol=sym,
        records=records,
        spot=spot,
        cw_val=float(f8_data.get("call_wall") or cw_val),
        pw_val=float(f8_data.get("put_wall") or pw_val),
    )

    # 4. 下方 21 因子逐卡详情（p2_f1 ~ p2_f21）
    f1 = go.Figure(go.Bar(x=["营收", "盈利", "ROE", "FCF"], y=[mt.get("rev_growth", 0), mt.get("earn_growth", 0), mt.get("roe", 0), mt.get("fcf_margin", 0)]))
    _render_single_factor_card(1, records[0]["title"], records[0]["score"], sym, stock_name, spot, prev, f1, records[0]["summary"], records[0]["readout"], f"p2_f1_{sym}")

    f2 = go.Figure(go.Indicator(mode="gauge+number", value=records[1]["score"], gauge={"axis": {"range": [0, 100]}}))
    _render_single_factor_card(2, records[1]["title"], records[1]["score"], sym, stock_name, spot, prev, f2, records[1]["summary"], records[1]["readout"], f"p2_f2_{sym}")

    f3 = go.Figure(go.Bar(x=["PE", "基准PE", "现价", "目标价"], y=[mt.get("pe", pe_val), 28.0, spot, mt.get("tgt_px", spot)]))
    _render_single_factor_card(3, records[2]["title"], records[2]["score"], sym, stock_name, spot, prev, f3, records[2]["summary"], records[2]["readout"], f"p2_f3_{sym}")

    f4 = go.Figure()
    if not hist_df.empty and "Volume" in hist_df.columns:
        f4.add_trace(go.Bar(x=pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d"), y=pd.to_numeric(hist_df["Volume"], errors="coerce").fillna(0) / 1e6))
    _render_single_factor_card(4, records[3]["title"], records[3]["score"], sym, stock_name, spot, prev, f4, records[3]["summary"], records[3]["readout"], f"p2_f4_{sym}")

    f5 = go.Figure()
    if not hist_df.empty and "Close" in hist_df.columns:
        f5.add_trace(go.Scatter(x=pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d"), y=pd.to_numeric(hist_df["Close"], errors="coerce"), mode="lines"))
    _render_single_factor_card(5, records[4]["title"], records[4]["score"], sym, stock_name, spot, prev, f5, records[4]["summary"], records[4]["readout"], f"p2_f5_{sym}")

    fig_6m_f6, trend_sig_f6, banner_6m_f6 = (
        build_6m_option_monitoring_fig(sym, natal.get("element", "木"), spot, ann_vol, natal.get("natal_branches", ()))
        if callable(build_6m_option_monitoring_fig) else (go.Figure(), f8_data["trend_label"], f8_data["banner_html"])
    )
    _render_single_factor_card(6, records[5]["title"], records[5]["score"], sym, stock_name, spot, prev, fig_6m_f6, records[5]["summary"], f"{records[5]['readout']}｜{trend_sig_f6}", f"p2_f6_{sym}", extra_html=banner_6m_f6)

    f7 = build_12m_holiday_cycle_fig(sym, natal.get("element", "木"), spot, annual_vol=ann_vol, natal_branches=natal.get("natal_branches", ())) if callable(build_12m_holiday_cycle_fig) else go.Figure()
    _render_single_factor_card(7, records[6]["title"], records[6]["score"], sym, stock_name, spot, prev, f7, records[6]["summary"], records[6]["readout"], f"p2_f7_{sym}")

    _render_single_factor_card(8, records[7]["title"], records[7]["score"], sym, stock_name, spot, prev, f8_data["fig"], records[7]["summary"], records[7]["readout"], f"p2_f8_{sym}", extra_html=f8_data["banner_html"])

    f9 = go.Figure(go.Bar(y=[str(it.get("title", ""))[:32] for it in n_items[:6]], x=[float(it.get("score", 0.0)) for it in n_items[:6]], orientation="h"))
    _render_single_factor_card(9, records[8]["title"], records[8]["score"], sym, stock_name, spot, prev, f9, records[8]["summary"], records[8]["readout"], f"p2_f9_{sym}")

    f10 = go.Figure(go.Bar(x=[x[0] for x in er_moves], y=[x[1] for x in er_moves]))
    _render_single_factor_card(10, records[9]["title"], records[9]["score"], sym, stock_name, spot, prev, f10, records[9]["summary"], records[9]["readout"], f"p2_f10_{sym}")

    f11 = go.Figure(go.Bar(x=[x[0] for x in p_rows], y=[x[1] for x in p_rows]))
    _render_single_factor_card(11, records[10]["title"], records[10]["score"], sym, stock_name, spot, prev, f11, records[10]["summary"], records[10]["readout"], f"p2_f11_{sym}")

    f12 = go.Figure(go.Bar(x=["52周低", "买3", "买2", "买1", "现价", "52周高"], y=[lo52, spot*(1+b3_p/100), spot*(1+b2_p/100), spot*(1+b1_p/100), spot, hi52]))
    _render_single_factor_card(12, records[11]["title"], records[11]["score"], sym, stock_name, spot, prev, f12, records[11]["summary"], records[11]["readout"], f"p2_f12_{sym}")

    f13 = go.Figure(go.Bar(x=["日波", "周波", "年波", "止损"], y=[round(ann_vol/np.sqrt(252)*100, 2), round(ann_vol/np.sqrt(52)*100, 2), round(ann_vol*100, 1), trail_p]))
    _render_single_factor_card(13, records[12]["title"], records[12]["score"], sym, stock_name, spot, prev, f13, records[12]["summary"], records[12]["readout"], f"p2_f13_{sym}")

    f14 = go.Figure(go.Indicator(mode="number+delta", value=comp_score, delta={"reference": 60.0}))
    _render_single_factor_card(14, records[13]["title"], records[13]["score"], sym, stock_name, spot, prev, f14, records[13]["summary"], records[13]["readout"], f"p2_f14_{sym}")

    _render_single_factor_card(15, records[14]["title"], records[14]["score"], sym, stock_name, spot, prev, f15_data["fig"], records[14]["summary"], records[14]["readout"], f"p2_f15_{sym}")
    _render_single_factor_card(16, records[15]["title"], records[15]["score"], sym, stock_name, spot, prev, f16_data["fig"], records[15]["summary"], records[15]["readout"], f"p2_f16_{sym}", right_side_html=f16_data["right_panel_html"])

    f17 = go.Figure(go.Bar(x=["Put墙", "MaxPain", "现价", "Call墙"], y=[float(f8_data["put_wall"]), max_pain_px, spot, float(f8_data["call_wall"])]))
    _render_single_factor_card(17, records[16]["title"], records[16]["score"], sym, stock_name, spot, prev, f17, records[16]["summary"], records[16]["readout"], f"p2_f17_{sym}")

    f18 = go.Figure(go.Bar(x=["RVOL", "VWAP", "现价"], y=[rvol_v, vwap_est, spot]))
    _render_single_factor_card(18, records[17]["title"], records[17]["score"], sym, stock_name, spot, prev, f18, records[17]["summary"], records[17]["readout"], f"p2_f18_{sym}")

    f19 = go.Figure(go.Bar(x=[sym, "基准", "超额"], y=[round(chg_pct, 2), 0.25, rel_spread]))
    _render_single_factor_card(19, records[18]["title"], records[18]["score"], sym, stock_name, spot, prev, f19, records[18]["summary"], records[18]["readout"], f"p2_f19_{sym}")

    f20 = go.Figure(go.Indicator(mode="gauge+number", value=float(now_dt.day), gauge={"axis": {"range": [1, 31]}}))
    _render_single_factor_card(20, records[19]["title"], records[19]["score"], sym, stock_name, spot, prev, f20, records[19]["summary"], records[19]["readout"], f"p2_f20_{sym}")

    f21 = go.Figure(go.Bar(x=["52周回撤", "18周中", "18周深", "止损"], y=[round(dd_from_hi_pct, 2), f16_data["payload_18w_levels"]["moderate_dn_pct"], f16_data["payload_18w_levels"]["large_dn_pct"], -abs(trail_p)]))
    _render_single_factor_card(21, records[20]["title"], records[20]["score"], sym, stock_name, spot, prev, f21, records[20]["summary"], records[20]["readout"], f"p2_f21_{sym}")

    _sync_18w_window_payload_for_p3(
        symbol=sym,
        spot=spot,
        bundle=bundle,
        er_info=er_info,
        f8_data=f8_data,
        cols_data=cols_data if isinstance(cols_data, list) else [],
        vol_ladder_levels=f16_data["payload_18w_levels"],
    )
