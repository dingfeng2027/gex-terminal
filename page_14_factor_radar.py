from __future__ import annotations

import calendar
import datetime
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
import yfinance as yf
import core_engine as _ce
from pathlib import Path

HAS_YF = yf is not None
_REGISTRY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "company_registry.json")


def _load_registry_date(symbol: str, custom_bday: str = "") -> str:
    bday = str(custom_bday or "").strip()
    if bday:
        return bday
    sym = str(symbol or "").upper().strip()
    if not sym:
        return ""
    aliases = [sym]
    if sym.endswith(".L"):
        aliases.append(sym[:-2])
    elif sym.endswith("."):
        aliases.extend([sym[:-1], sym + "L"])
    else:
        aliases.append(sym + ".L")
    try:
        if os.path.exists(_REGISTRY_FILE):
            with open(_REGISTRY_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                norm = {str(k).upper().strip(): v for k, v in raw.items()}
                for k in aliases:
                    item = norm.get(k)
                    if isinstance(item, dict):
                        val = str(item.get("birthday") or item.get("ipo_date") or "").strip()
                        if val:
                            return val
                    elif isinstance(item, str) and item.strip():
                        return item.strip()
    except Exception:
        pass
    return ""
_WUXING_GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
_WUXING_CONTROLS = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}


def _relation_score_10(source_el: str, target_el: str) -> float:
    """返回 source_el 对 target_el 的生克得分（0~10）。"""
    if source_el not in _WUXING_GENERATES or target_el not in _WUXING_GENERATES:
        return 5.0
    if source_el == target_el:
        return 7.5
    if _WUXING_GENERATES[source_el] == target_el:
        return 9.0
    if _WUXING_GENERATES[target_el] == source_el:
        return 6.5
    if _WUXING_CONTROLS[target_el] == source_el:
        return 8.0
    return 3.0


def calc_wuxing_3_7_score(
    stock_el: str,
    target_el: str = "木",
    ipo_el: str = "",
    era_el: str = "火",
) -> dict[str, float | str]:
    """九运背景 30%（3分） + 公司个股能量 70%（7分）。"""
    era_raw = _relation_score_10(era_el, target_el)
    stock_main = _relation_score_10(stock_el, target_el)
    if ipo_el in _WUXING_GENERATES:
        stock_raw = 0.75 * stock_main + 0.25 * _relation_score_10(ipo_el, target_el)
    else:
        stock_raw = stock_main

    era_pts = round(era_raw * 0.3, 2)
    stock_pts = round(stock_raw * 0.7, 2)
    total = round(era_pts + stock_pts, 2)

    if total >= 7.5:
        verdict = "顺势偏强"
    elif total >= 5.5:
        verdict = "中性震荡"
    else:
        verdict = "逆风谨慎"

    return {
        "era_pts": era_pts,
        "stock_pts": stock_pts,
        "total_score": total,
        "verdict": verdict,
    }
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


def _read_mw_repo_row(sym: str) -> dict[str, Any]:
    tk = str(sym or "").upper().strip()
    if not tk:
        return {}

    # 1) 内存仓库（app.py 1514-1519 行写入）
    mem = st.session_state.get("mw_rows_by_symbol")
    if isinstance(mem, dict) and isinstance(mem.get(tk), dict):
        row = dict(mem[tk])
        row["_repo_src"] = "session:mw_rows_by_symbol"
        return row

    # 2) 磁盘快照（last_snapshot_path / gex-oi-snapshots）
    paths: list[str] = []
    last_p = st.session_state.get("last_snapshot_path")
    if isinstance(last_p, str) and last_p:
        paths.append(last_p)
    snap_root = getattr(_ce, "SNAPSHOT_ROOT_DIR", None) or "gex-oi-snapshots"
    if os.path.isdir(snap_root):
        paths.extend(sorted(glob.glob(os.path.join(snap_root, "**", "*.json"), recursive=True), reverse=True)[:5])

    for fp in paths:
        if not fp or not os.path.isfile(fp):
            continue
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            rows_obj = data.get("rows") if isinstance(data, dict) else data
            if isinstance(rows_obj, dict) and isinstance(rows_obj.get(tk), dict):
                row = dict(rows_obj[tk])
                row["_repo_src"] = f"snap:{os.path.basename(fp)}"
                return row
            if isinstance(rows_obj, list):
                for r in rows_obj:
                    if isinstance(r, dict) and str(r.get("symbol") or "").upper().strip() == tk:
                        row = dict(r)
                        row["_repo_src"] = f"snap:{os.path.basename(fp)}"
                        return row
        except Exception:
            continue
    return {}


def _read_market_watch_rows() -> dict[str, dict[str, Any]]:
    """优先从 Market Watch 内存仓库读取个股信息；若未显式清空则回退列表键，不做 QUICK_TICKERS 兜底。"""
    mem = st.session_state.get("mw_rows_by_symbol")
    if isinstance(mem, dict):
        out: dict[str, dict[str, Any]] = {}
        for k, v in mem.items():
            tk = str(k or "").upper().strip()
            if tk and isinstance(v, dict):
                row = dict(v)
                row["_repo_src"] = "session:mw_rows_by_symbol"
                out[tk] = row
        if out:
            return out
        # mw_rows_by_symbol 存在但为空（例如 Market Watch 已清空），直接视为无个股
        return {}

    for key in ("watchlist", "market_watch_tickers", "tickers"):
        raw = st.session_state.get(key)
        if isinstance(raw, (list, tuple, set)):
            syms = [str(x).upper().strip() for x in raw if str(x).strip()]
            if syms:
                return {s: {"symbol": s, "_repo_src": f"session:{key}"} for s in dict.fromkeys(syms)}
    return {}


def _get_market_watch_symbols() -> list[str]:
    return list(_read_market_watch_rows().keys())


# ==================== 九運公司紅線 × 個人能量綠線（12節氣雙軌版 · 已替換） ====================
_P9_STOCK_DB: dict[str, str] = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火", "PLTR": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水", "AMZN": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金", "COIN": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "WMT": "土", "COST": "土", "CAT": "土", "HD": "土", "BRK-B": "土", "ANT": "土",
    "VUAG.L": "金", "EQQQ.L": "火", "NG.L": "土",
}
_P9_ZODIAC_NAMES = ["鼠", "牛", "虎", "兔", "龍", "蛇", "馬", "羊", "猴", "雞", "狗", "豬"]
_P9_ZODIAC_MAP = dict(zip(_P9_ZODIAC_NAMES, ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]))
_P9_CLASH_MAP = {"子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅", "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳"}
_P9_HARM_MAP = {"子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅", "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉"}
_P9_TRIAD_MAP = {"寅": {"午", "戌"}, "午": {"寅", "戌"}, "戌": {"寅", "午"}, "申": {"子", "辰"}, "子": {"申", "辰"}, "辰": {"申", "子"}, "巳": {"酉", "丑"}, "酉": {"巳", "丑"}, "丑": {"巳", "酉"}, "亥": {"卯", "未"}, "卯": {"亥", "未"}, "未": {"亥", "卯"}}
_P9_SIX_HARMONY = {"子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯", "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午"}

_P9_STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
_P9_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_P9_STEM_EL = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
_P9_BR_EL = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}

_P9_TERMS = [
    (1, 5, "小寒", "丑", 11, "❄️"), (2, 4, "立春", "寅", 0, "🌱"), (3, 6, "驚蟄", "卯", 1, "🌿"), (4, 5, "清明", "辰", 2, "🌦️"),
    (5, 5, "立夏", "巳", 3, "☀️"), (6, 6, "芒種", "午", 4, "🔥"), (7, 7, "小暑", "未", 5, "🌤️"), (8, 7, "立秋", "申", 6, "🍂"),
    (9, 7, "白露", "酉", 7, "🍁"), (10, 8, "寒露", "戌", 8, "🌾"), (11, 7, "立冬", "亥", 9, "💧"), (12, 7, "大雪", "子", 10, "❄️"),
]
_P9_PERIOD_9_BIAS = {"火": 0.012, "木": 0.008, "土": 0.006, "水": -0.004, "金": -0.006}


# ==================== 五行记忆写入与读取（供 Options Intelligence 调用） ====================
def _save_wuxing_monthly_memory(
    symbol: str,
    stock_el: str,
    ipo_br: str,
    ipo_zod: str,
    user_br: str,
    user_zod: str,
    bounds: list[dict[str, Any]],
    suns_list: list[datetime.date],
    prices: list[float],
    flags: list[bool],
) -> dict[str, float]:
    tk = str(symbol or "").upper().strip()
    if not tk:
        return {}

    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
    monthly_scores: dict[str, float] = {}

    for b in bounds:
        ym = str(b.get("ym") or "")
        mid_dt = b.get("mid")
        if not ym or not isinstance(mid_dt, datetime.date):
            continue

        info = _get_solar_term_gz(mid_dt)
        br, br_el = info["br"], info["br_el"]

        # 公司生肖与流月关系
        if _P9_CLASH_MAP[ipo_br] == br:
            zod_pts = -0.45
        elif _P9_HARM_MAP[ipo_br] == br:
            zod_pts = -0.28
        elif br in _P9_TRIAD_MAP[ipo_br]:
            zod_pts = 0.35
        elif _P9_SIX_HARMONY[ipo_br] == br:
            zod_pts = 0.25
        else:
            zod_pts = 0.0

        # 公司产业五行与当令月气生克
        if gen[br_el] == stock_el:
            el_pts = 0.30
        elif br_el == stock_el:
            el_pts = 0.20
        elif gen[stock_el] == br_el:
            el_pts = 0.05
        elif ctl[br_el] == stock_el:
            el_pts = -0.35
        else:
            el_pts = 0.08

        # 个人生肖与流月微调（保持与绿线同频）
        if _P9_CLASH_MAP[user_br] == br:
            user_pts = -0.10
        elif br in _P9_TRIAD_MAP[user_br] or _P9_SIX_HARMONY[user_br] == br:
            user_pts = 0.08
        else:
            user_pts = 0.0

        # 结合该月双轨推演价格斜率（若存在）
        s_st, s_ed = b["st"], b["nst"]
        m_prices = [prices[i] for i, d in enumerate(suns_list) if s_st <= d < s_ed]
        slope_pts = 0.0
        if len(m_prices) >= 2 and m_prices[0] > 0:
            slope_pts = float(np.clip((m_prices[-1] - m_prices[0]) / m_prices[0] * 3.0, -0.25, 0.25))

        raw = zod_pts + el_pts + user_pts + slope_pts + _P9_PERIOD_9_BIAS.get(stock_el, 0.0) * 8.0
        monthly_scores[ym] = round(float(np.clip(raw, -1.0, 1.0)), 3)

    cache = st.session_state.setdefault("p3_factors_21_cache", {})
    entry = cache.setdefault(tk, {})
    merged = dict(entry.get("wuxing_monthly") or {})
    merged.update(monthly_scores)
    entry["wuxing_monthly"] = merged
    entry["wuxing_stock_el"] = stock_el
    entry["wuxing_ipo_zod"] = ipo_zod
    entry["wuxing_user_zod"] = user_zod
    entry["wuxing_updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return merged


def get_cached_wuxing_monthly(symbol: str) -> dict[str, float]:
    tk = str(symbol or "").upper().strip()
    if not tk:
        return {}
    cache = st.session_state.get("p3_factors_21_cache")
    if isinstance(cache, dict):
        row = cache.get(tk)
        if isinstance(row, dict) and isinstance(row.get("wuxing_monthly"), dict):
            return dict(row["wuxing_monthly"])
    payload = st.session_state.get("p2_to_p3_18w_payload")
    if isinstance(payload, dict):
        row = payload.get(tk)
        if isinstance(row, dict) and isinstance(row.get("wuxing_monthly"), dict):
            return dict(row["wuxing_monthly"])
    return {}


def lookup_wuxing_month_score(symbol: str, dt: datetime.date, default: float = 0.0) -> float:
    wx_map = get_cached_wuxing_monthly(symbol)
    key = dt.strftime("%Y-%m")
    if key in wx_map:
        return float(np.clip(float(wx_map[key]), -1.0, 1.0))
    return float(default)


def _apply_p9_mpl_font() -> None:
    plt.rcParams["font.sans-serif"] = ["Arial Unicode MS", "Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def _get_solar_term_gz(dt: datetime.date) -> dict[str, str]:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, _tn, br, off, _ico) in enumerate(_P9_TERMS):
        if (m, d) >= (tm, td):
            ti, by = i, (y if m >= 2 else y - 1)
    tm, td, tn, br, off, ico = _P9_TERMS[ti]
    ntm, ntd, _, _, _, _ = _P9_TERMS[(ti + 1) % 12]
    edt = datetime.date(y + 1 if ti == 11 else y, ntm, ntd) - datetime.timedelta(days=1)
    stc = _P9_STEMS[(((by - 4) % 10 % 5) * 2 + 2 + off) % 10]
    return {
        "gz": f"{stc}{br}月",
        "stc": stc,
        "br": br,
        "tname": tn,
        "ico": ico,
        "st_el": _P9_STEM_EL[stc],
        "br_el": _P9_BR_EL[br],
        "span_short": f"{tm:02d}/{td:02d}~{edt.month:02d}/{edt.day:02d}",
        "span_full": f"{tm:02d}/{td:02d}{tn}起 ~ {edt.month:02d}/{edt.day:02d}止",
    }


def _build_current_term_banner(today: datetime.date, tk: str, stock_el: str, ipo_br: str, ipo_zod: str) -> str:
    info = _get_solar_term_gz(today)
    br, stc, br_el, gz = info["br"], info["stc"], info["br_el"], info["gz"]
    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

    if _P9_CLASH_MAP[ipo_br] == br:
        zod_msg = f"公司屬【{ipo_zod}】正逢流月【{br}】相沖（天剋地沖破月），氣場劇烈洗牌，易出現跳空與大幅震盪，宜嚴格控倉。"
    elif _P9_HARM_MAP[ipo_br] == br:
        zod_msg = f"公司屬【{ipo_zod}】遇流月【{br}】相害，表面平順但暗藏消息面干擾與獲利回吐壓力，忌盲目追高。"
    elif br in _P9_TRIAD_MAP[ipo_br]:
        zod_msg = f"公司屬【{ipo_zod}】與流月【{br}】形成三合貴人旺局，資金凝聚力強，順勢波段表現可期。"
    elif _P9_SIX_HARMONY[ipo_br] == br:
        zod_msg = f"公司屬【{ipo_zod}】與流月【{br}】六合得助，下方支撐穩固，具備抗跌修復韌性。"
    else:
        zod_msg = f"公司屬【{ipo_zod}】在【{gz}】無直接刑沖，走勢主要隨產業五行與市場財報節奏運行。"

    if gen[br_el] == stock_el:
        el_msg = f"當令月氣屬【{br_el}】生助公司產業【{stock_el}】，九運離火加持下動能偏強。"
    elif br_el == stock_el:
        el_msg = f"當令月氣與公司同屬【{stock_el}】比和當旺，抗跌力佳、易有護盤買盤。"
    elif gen[stock_el] == br_el:
        el_msg = f"公司產業【{stock_el}】生旺當令【{br_el}】（食傷洩秀），適合逢高分批鎖利、不追高。"
    elif ctl[br_el] == stock_el:
        el_msg = f"當令月氣屬【{br_el}】直接剋制公司【{stock_el}】，短期承壓較重，建議等節氣出口（{info['span_short'].split('~')[1]}）過後再觀察。"
    else:
        el_msg = f"公司產業【{stock_el}】剋當令【{br_el}】為求財之象，但若水火/土水能量過盛仍需防突發洗盤。"

    return f"{info['ico']} 【當期節氣指引】目前處於 **{gz}（{info['span_full']}）** ｜ 對 **{tk}（屬{stock_el}・公司屬{ipo_zod}）** 影響：{el_msg} {zod_msg}"


def _eval_row4_dual_lines(
    dt: datetime.date,
    stock_el: str,
    ipo_br: str,
    ipo_zod: str,
    user_br: str,
    user_zod: str,
) -> tuple[str, str, bool, bool, str]:
    info = _get_solar_term_gz(dt)
    br, stc, br_el, sp = info["br"], info["stc"], info["br_el"], info["span_short"]

    s_alert = False
    if _P9_CLASH_MAP[ipo_br] == br:
        s_line, s_alert = (f"股:天剋地沖({sp})" if stc in ["庚", "丙", "壬"] else f"股:屬{ipo_zod}沖月({sp})"), True
    elif _P9_HARM_MAP[ipo_br] == br:
        s_line, s_alert = f"股:屬{ipo_zod}害月({sp})", True
    elif br in _P9_TRIAD_MAP[ipo_br]:
        s_line = f"股:屬{ipo_zod}三合({sp})"
    elif _P9_SIX_HARMONY[ipo_br] == br:
        s_line = f"股:屬{ipo_zod}六合({sp})"
    else:
        ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
        if ctl[br_el] == stock_el:
            s_line, s_alert = f"股:{br_el}剋{stock_el}({sp})", True
        else:
            s_line = f"股:九運{stock_el}平穩({sp})"

    u_alert = False
    if _P9_CLASH_MAP[user_br] == br:
        u_line, u_alert = (f"人:天剋地沖({sp})" if stc in ["庚", "丙", "壬"] else f"人:屬{user_zod}沖月({sp})"), True
    elif _P9_HARM_MAP[user_br] == br:
        u_line, u_alert = f"人:屬{user_zod}害月({sp})", True
    elif br in _P9_TRIAD_MAP[user_br]:
        u_line = f"人:屬{user_zod}三合({sp})"
    elif _P9_SIX_HARMONY[user_br] == br:
        u_line = f"人:屬{user_zod}六合({sp})"
    else:
        u_line = f"人:屬{user_zod}平穩({sp})"

    return info["gz"], f"{s_line}\n{u_line}", (s_alert or u_alert), s_alert, br_el


def _calc_pure_personal_energy(suns: list[datetime.date], user_br: str, user_fav_el: str) -> list[float]:
    scores = []
    for dt in suns:
        info = _get_solar_term_gz(dt)
        br, st_el, br_el = info["br"], info["st_el"], info["br_el"]
        base = 55.0
        if _P9_CLASH_MAP[user_br] == br:
            base -= 32.0
        elif _P9_HARM_MAP[user_br] == br:
            base -= 20.0
        elif br in _P9_TRIAD_MAP[user_br]:
            base += 25.0
        elif _P9_SIX_HARMONY[user_br] == br:
            base += 22.0
        if st_el == user_fav_el:
            base += 10.0
        if br_el == user_fav_el:
            base += 12.0
        w_wave = np.sin(dt.day / 31.0 * np.pi) * 6.0
        scores.append(round(max(8.0, min(96.0, base + w_wave)), 1))
    return scores


@st.cache_data(ttl=900, show_spinner=False)
def _fetch_company_weekly_data(
    tk: str,
    stock_el: str,
    suns: tuple[datetime.date, ...],
    today: datetime.date,
    manual_ipo_y: int | None = None,
    fallback_spot: float | None = None,
):
    hist = pd.Series(dtype=float)
    t_obj = None
    if HAS_YF and yf is not None:
        try:
            t_obj = yf.Ticker(tk)
            raw_h = t_obj.history(period="5y", auto_adjust=False)
            if raw_h is not None and not raw_h.empty and "Close" in raw_h:
                s = pd.to_numeric(raw_h["Close"], errors="coerce").dropna()
                if not s.empty:
                    idx = pd.DatetimeIndex(s.index)
                    if idx.tz is not None:
                        idx = idx.tz_convert(None)
                    s.index = idx
                    hist = s
        except Exception:
            hist = pd.Series(dtype=float)

    if hist.empty:
        cp = round(float(fallback_spot) if (fallback_spot and fallback_spot > 0) else 150.0, 2)
        hist = pd.Series([cp], index=pd.DatetimeIndex([pd.Timestamp(today)]))
    else:
        cp = round(float(hist.iloc[-1]), 2)

    crash_info = None
    if len(hist) >= 6:
        d1_ret = (hist.iloc[-1] - hist.iloc[-2]) / hist.iloc[-2] * 100.0
        d5_ret = (hist.iloc[-1] - hist.iloc[-6]) / hist.iloc[-6] * 100.0
        if d1_ret <= -5.0 or d5_ret <= -10.0:
            crash_info = {"d1": round(float(d1_ret), 2), "d5": round(float(d5_ret), 2), "last_dt": hist.index[-1].date()}

    reg_dt = _load_registry_date(tk)
    reg_year = None
    if reg_dt:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
            try:
                reg_year = datetime.datetime.strptime(reg_dt[:10], fmt).year
                break
            except Exception:
                continue
        if reg_year is None and len(reg_dt) >= 4 and reg_dt[:4].isdigit():
            reg_year = int(reg_dt[:4])

    anchor_source = "registry"
    if manual_ipo_y:
        ipo_y, ipo_dt_str = int(manual_ipo_y), f"{manual_ipo_y}年"
        anchor_source = "manual"
    elif reg_year is not None:
        ipo_y, ipo_dt_str = reg_year, reg_dt
        anchor_source = "registry"
    else:
        ipo_y, ipo_dt_str = None, "未登記"
        anchor_source = "missing"
        if t_obj is not None:
            try:
                ipo_ts = (t_obj.info or {}).get("firstTradeDateEpochUtc")
                if ipo_ts:
                    ipo_dt = datetime.datetime.fromtimestamp(float(ipo_ts), tz=datetime.timezone.utc).date()
                    ipo_y, ipo_dt_str = ipo_dt.year, str(ipo_dt)
                    anchor_source = "yf_first_trade"
            except Exception:
                pass

    if ipo_y is None:
        ipo_y = int(hist.index[0].year)
        ipo_dt_str = f"{ipo_y}年(缺基準)"
        anchor_source = "hist_fallback"

    ipo_st = _P9_STEMS[(ipo_y - 4) % 10]
    ipo_br = _P9_BRANCHES[(ipo_y - 4) % 12]
    ipo_zod = _P9_ZODIAC_NAMES[(ipo_y - 4) % 12]
    ipo_el = _P9_STEM_EL[ipo_st]
    bg_desc = (
        f"上市基準 {ipo_dt_str} [{anchor_source}] | "
        f"公司年柱【{ipo_st}{ipo_br}・屬{ipo_zod}・先天{ipo_el}】"
    )
    w_close = hist.resample("W-SUN").last().dropna()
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
    p9_bias = _P9_PERIOD_9_BIAS.get(stock_el, 0.0)
    for dt in suns:
        _, _, _, s_al, br_el = _eval_row4_dual_lines(dt, stock_el, ipo_br, ipo_zod, "寅", "虎")
        if dt <= today:
            sub = hist[hist.index <= pd.Timestamp(dt)]
            rp = round(float(sub.iloc[-1]), 2) if not sub.empty else cp
            prices.append(rp)
            flags.append(True)
            sp = rp
        else:
                if flags and flags[-1]:
                    sp = cp
                hist_wr = float(iso_w_map.get(dt.isocalendar()[1], 0.002))
                if not np.isfinite(hist_wr):
                    hist_wr = 0.002

                # 1. 九运背景能量 (p9_energy)
                p9_energy = (p9_bias * 18.0) * w_vol

                # 2. 个股本身能量 (stock_energy)：生克、冲克与历史节奏同量纲合成
                elem_f = (dir_rules[stock_el][br_el] * 0.65 + dir_rules[ipo_el][br_el] * 0.35) * w_vol
                clash_drag = -0.35 * w_vol if s_al else 0.0
                stock_energy = (elem_f * 1.65) + clash_drag + (hist_wr * 0.45)

                # 3. 按【九运 30% + 个股 70%】合成单周驱动力
                final_weekly_force = (0.3 * p9_energy) + (0.7 * stock_energy)

                mean_rev = ((cp - sp) / cp * 0.030) if cp > 0 else 0.0
                sp = round(max(cp * 0.35, sp * (1.0 + final_weekly_force + mean_rev)), 2)
                prices.append(sp)
                flags.append(False)

    earn_dates: list[datetime.date] = []
    if t_obj is not None:
        try:
            ed_df = t_obj.get_earnings_dates(limit=8)
            if ed_df is not None and not ed_df.empty:
                for ts in ed_df.index:
                    t_ts = pd.Timestamp(ts)
                    if t_ts.tzinfo is not None:
                        t_ts = t_ts.tz_convert("UTC").tz_localize(None)
                    earn_dates.append(t_ts.date())
        except Exception:
            pass

    return prices, flags, cp, ann_vol, ipo_br, ipo_zod, bg_desc, sorted(set(earn_dates)), crash_info


def _extract_mw_element(mw_row: dict[str, Any], fallback: str) -> str:
    el_opts = ["火", "水", "金", "木", "土"]
    for k in ("wuxing", "element", "stock_el", "industry_element", "五行"):
        raw = str(mw_row.get(k) or "").strip()
        for opt in el_opts:
            if opt in raw:
                return opt
    return fallback
def _extract_mw_zodiac_and_element(mw_row: dict[str, Any]) -> tuple[str | None, str | None]:
    if not isinstance(mw_row, dict) or not mw_row:
        return None, None
    zod, el = None, None
    combo_keys = (
        "生肖五行", "zodiac_wuxing", "zodiac_element", "sx_wx",
        "zodiac_info", "wuxing_zodiac", "display_zodiac_el",
    )
    for k in combo_keys:
        raw = str(mw_row.get(k) or "").strip()
        if not raw:
            continue
        norm = raw.replace("猪", "豬").replace("龙", "龍").replace("鸡", "雞").replace("马", "馬").replace("羊", "羊")
        parts = [p.strip() for p in norm.replace("・", "·").replace("/", "·").replace("|", "·").replace("-", "·").split("·") if p.strip()]
        for p in parts:
            if p in _P9_ZODIAC_NAMES and zod is None:
                zod = p
            for opt in ("火", "水", "金", "木", "土"):
                if opt in p and el is None:
                    el = opt
        if zod or el:
            break
    if not zod:
        for k in ("zodiac", "animal", "ipo_zod", "生肖", "属相", "屬相"):
            raw = str(mw_row.get(k) or "").strip().replace("猪", "豬").replace("龙", "龍").replace("鸡", "雞").replace("马", "馬")
            if raw in _P9_ZODIAC_NAMES:
                zod = raw
                break
    if not el:
        tmp_el = _extract_mw_element(mw_row, "")
        if tmp_el in ("火", "水", "金", "木", "土"):
            el = tmp_el
    return zod, el

def _extract_mw_birthday(mw_row: dict[str, Any], fallback: datetime.date) -> datetime.date:
    for k in ("birthday", "birth_date", "dob", "生日"):
        raw = mw_row.get(k)
        if isinstance(raw, datetime.date):
            return raw
        if isinstance(raw, str) and raw.strip():
            try:
                return datetime.date.fromisoformat(raw.strip()[:10])
            except Exception:
                pass
    return fallback
def _extract_mw_company_birth_year(mw_row: dict[str, Any]) -> tuple[int | None, str]:
    if not isinstance(mw_row, dict) or not mw_row:
        return None, ""
    keys = (
            "company_birthday", "company_dob", "birth_date", "birthday", "dob",
            "生日", "公司生日", "founded_date", "ipo_date", "listing_date",
        )
    for k in keys:
        raw = mw_row.get(k)
        if raw is None:
            continue
        if isinstance(raw, datetime.date):
            return raw.year, raw.isoformat()
        s = str(raw).strip()
        if not s:
            continue
        norm = s.replace("/", "-").replace(".", "-")[:10]
        try:
            dt = datetime.date.fromisoformat(norm)
            return dt.year, dt.isoformat()
        except Exception:
            pass
        for ch in s:
            if ch.isdigit():
                pass
        digits = "".join(c for c in s[:4] if c.isdigit())
        if len(digits) == 4:
            yr = int(digits)
            if 1850 <= yr <= 2100:
                return yr, f"{yr}年"
    return None, ""

def render_p9_company_dual_track(
    symbol: str,
    fallback_spot: float | None = None,
    mw_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _apply_p9_mpl_font()
    tk = str(symbol).upper().strip()
    mw_info = mw_row if isinstance(mw_row, dict) else _read_mw_repo_row(tk)
    try:
        from core_engine import get_company_profile
        _reg_profile = get_company_profile(tk)
    except Exception:
        _reg_profile = {}

    merged_mw_info = dict(mw_info) if isinstance(mw_info, dict) else {}
    if _reg_profile.get("name") and not merged_mw_info.get("name"):
        merged_mw_info["name"] = _reg_profile["name"]
    if _reg_profile.get("birthday"):
        merged_mw_info["birthday"] = _reg_profile["birthday"]
    if _reg_profile.get("ipo_date"):
        merged_mw_info["ipo_date"] = _reg_profile["ipo_date"]
        merged_mw_info["listing_date"] = _reg_profile["ipo_date"]
    mw_info = merged_mw_info

    mw_zod, mw_el = _extract_mw_zodiac_and_element(mw_info)
    default_el = mw_el or _P9_STOCK_DB.get(tk, "火")
    default_bdt = datetime.date(1974, 11, 28)
    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.2, 1.4])
    el_opts = ["火", "水", "金", "木", "土"]
    with c1:
        stock_el = st.selectbox("公司產業五行", el_opts, index=el_opts.index(default_el) if default_el in el_opts else 0, key=f"p2_p9_el_{tk}")
    with c2:
        b_dt = st.date_input(
            "出生日期 (綠線)",
            value=datetime.date(1974, 11, 28),
            min_value=datetime.date(1940, 1, 1),
            key="p2_p9_bdt_user",
        )
    with c3:
        user_zod = st.selectbox(
            "生肖屬相",
            _P9_ZODIAC_NAMES,
            index=_P9_ZODIAC_NAMES.index("虎") if "虎" in _P9_ZODIAC_NAMES else (b_dt.year - 4) % 12,
            key="p2_p9_zod_user",
        )
    with c4:
        user_fav_el = st.selectbox(
            "本命喜用五行",
            ["水", "木", "火", "土", "金"],
            index=1,
            key="p2_p9_fav_user",
        )
    mw_ipo_y, mw_ipo_str = _extract_mw_company_birth_year(mw_info)
    manual_ipo_y = mw_ipo_y
    today = datetime.date.today()
    cur_y, cur_m = today.year, today.month
    start_y, start_m = (cur_y, cur_m - 1) if cur_m > 1 else (cur_y - 1, 12)

    bounds, suns_list = [], []
    cy, cm = start_y, start_m
    for _ in range(12):
        ms = datetime.date(cy, cm, 1)
        ld = calendar.monthrange(cy, cm)[1]
        me = datetime.date(cy, cm, ld)
        nms = me + datetime.timedelta(days=1)
        bounds.append({"ym": f"{cy:04d}-{cm:02d}", "st": ms, "nst": nms, "r2": f"{cm:02d}/{cy}", "mid": datetime.date(cy, cm, 15)})
        cur = ms
        while cur <= me:
            if cur.weekday() == 6:
                suns_list.append(cur)
            cur += datetime.timedelta(days=1)
        cm = 1 if cm == 12 else cm + 1
        if cm == 1:
            cy += 1
    suns = tuple(suns_list)

    prices, flags, cp, ann_vol, ipo_br, ipo_zod, bg_desc, earn_dates, crash_info = _fetch_company_weekly_data(
        tk, stock_el, suns, today, manual_ipo_y, fallback_spot=fallback_spot
    )
    user_br = _P9_ZODIAC_MAP[user_zod]
    personal_scores = _calc_pure_personal_energy(suns_list, user_br, user_fav_el)

    # 记忆写入：保存个股 12 个月五行轨迹供 Options Intelligence 读取
    wuxing_monthly = _save_wuxing_monthly_memory(
        symbol=tk,
        stock_el=stock_el,
        ipo_br=ipo_br,
        ipo_zod=ipo_zod,
        user_br=user_br,
        user_zod=user_zod,
        bounds=bounds,
        suns_list=suns_list,
        prices=prices,
        flags=flags,
    )

    future_earns = [d for d in earn_dates if d >= today]
    next_earn_str = f"{future_earns[0]} (還有 {(future_earns[0] - today).days} 天)" if future_earns else "暫無排期"

    st.info(_build_current_term_banner(today, tk, stock_el, ipo_br, ipo_zod))
    if crash_info:
        st.error(f"🚨 【突發暴跌警報】{tk} 最新交易日 ({crash_info['last_dt']}) 單日 **{crash_info['d1']}%**，近5日 **{crash_info['d5']}%**，現價 **${cp}**。")

    st.markdown(f"#### 📊 {tk} 週線雙軌推演 [紅線:公司屬{stock_el}・{ipo_zod}] vs. [綠線:個人屬{user_zod}]")
    st.caption(f"{bg_desc} | 當天 ({today}) 真實價：${cp} | 下一財報日：{next_earn_str}")

    def _render_solar_term_dual_track(sub_bounds: list[dict[str, Any]], title_txt: str) -> None:
        s_st, s_ed = sub_bounds[0]["st"], sub_bounds[-1]["nst"]
        sub_idx = [i for i, d in enumerate(suns_list) if s_st <= d < s_ed]
        if not sub_idx:
            st.warning(f"{title_txt} 區間內無週日採樣點")
            return
        s_suns = [suns_list[i] for i in sub_idx]
        s_prices = [prices[i] for i in sub_idx]
        s_flags = [flags[i] for i in sub_idx]
        s_pers = [personal_scores[i] for i in sub_idx]

        # ✅ 在函数内兜底计算 g_ymin / g_ymax，避免闭包丢失报错
        track_vals = [v for v in (s_prices + [cp]) if v is not None]
        y_lo = min(track_vals) if track_vals else 100.0
        y_hi = max(track_vals) if track_vals else 120.0
        y_pad = max((y_hi - y_lo) * 0.45, y_hi * 0.025)
        g_ymin = y_lo - y_pad
        g_ymax = y_hi + y_pad * 1.45

        fig, ax1 = plt.subplots(figsize=(18.5, 7.6), dpi=150)
        plt.subplots_adjust(bottom=0.35)
        xmin, xmax = mdates.date2num(s_st), mdates.date2num(s_ed)
        ax1.set_xlim(xmin, xmax)

        cd = s_st
        y_term_top = g_ymax - (g_ymax - g_ymin) * 0.04
        while cd < s_ed:
            for tm, td, tn, _, _, ico in _P9_TERMS:
                if (cd.month, cd.day) == (tm, td):
                    ax1.axvline(cd, color="#7950f2", ls=":", lw=1.4, alpha=0.85, zorder=4)
                    ax1.text(
                        cd, y_term_top, f"{ico}{tn} {tm:02d}/{td:02d}",
                        ha="center", va="center", fontsize=10.8, fontweight="bold", color="#5f3dc4",
                        bbox=dict(boxstyle="round,pad=0.18", fc="#f3f0ff", ec="#7950f2", lw=0.9), zorder=8,
                    )
            cd += datetime.timedelta(days=1)

        if s_st <= today < s_ed:
            ax1.axvline(today, color="#1864ab", ls="-", lw=2.2, zorder=7)
            ax1.scatter([today], [cp], color="#c92a2a" if crash_info else "#1864ab", s=110, zorder=8)
            t_lbl = f" 🚨暴跌 {today.strftime('%m/%d')}\n 現價 ${cp} ({crash_info['d1']}%)" if crash_info else f" 📍今天 {today.strftime('%m/%d')}\n 真實價 ${cp}"
            ax1.text(
                today, g_ymax - (g_ymax - g_ymin) * 0.15, t_lbl,
                color="#ffffff", fontsize=9.8, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.22", fc="#c92a2a" if crash_info else "#1864ab", ec="none"), zorder=9,
            )

        for ed in earn_dates:
            if s_st <= ed < s_ed:
                ax1.axvline(ed, color="#f08c00", ls="-.", lw=2.2, zorder=7)
                ax1.text(
                    ed, g_ymax - (g_ymax - g_ymin) * 0.26, f" 📢財報日\n ({ed.strftime('%m/%d')})",
                    color="#d9480f", fontsize=9.8, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.20", fc="#fff4e6", ec="#f08c00", lw=1.2), zorder=9,
                )

        acts_d = [s_suns[k] for k, f in enumerate(s_flags) if f]
        acts_p = [s_prices[k] for k, f in enumerate(s_flags) if f]
        if s_st <= today < s_ed and (not acts_d or acts_d[-1] < today):
            acts_d.append(today)
            acts_p.append(cp)

        futs_d = ([acts_d[-1]] if acts_d else []) + [s_suns[k] for k, f in enumerate(s_flags) if not f]
        futs_p = ([acts_p[-1]] if acts_d else []) + [s_prices[k] for k, f in enumerate(s_flags) if not f]
        if not acts_d and sub_idx[0] > 0:
            futs_d, futs_p = [suns_list[sub_idx[0] - 1]] + futs_d, [prices[sub_idx[0] - 1]] + futs_p

        if acts_d:
            ax1.plot(acts_d, acts_p, color="#c92a2a", lw=3.2, marker="o", ms=6.8, zorder=5, label=f"紅線(實):{tk} 歷史真實收盤")
        if len(futs_d) > 1:
            ax1.plot(futs_d, futs_p, color="#e03131", lw=3.0, ls="--", marker="o", ms=6.2, zorder=5, label=f"紅線(虛):九運×{tk}[屬{stock_el}] 走勢")

        for dt, p in zip(s_suns, s_prices):
            ax1.annotate(f"${p}", (dt, p), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=11.5, fontweight="bold", color="#c92a2a")

        ax2 = ax1.twinx()
        pers_d, pers_v = list(s_suns), list(s_pers)
        if sub_idx[0] > 0:
            pers_d, pers_v = [suns_list[sub_idx[0] - 1]] + pers_d, [personal_scores[sub_idx[0] - 1]] + pers_v
        ax2.plot(pers_d, pers_v, color="#2b8a3e", lw=2.6, ls="-", marker="s", ms=5.8, alpha=0.85, zorder=4, label=f"綠線:個人[屬{user_zod}·喜{user_fav_el}] 能量線")
        ax2.set_ylim(0, 118)
        ax2.set_ylabel("個人本命能量指數 (0 - 100)", fontsize=10.5, fontweight="bold", color="#2b8a3e")
        ax2.tick_params(axis="y", labelcolor="#2b8a3e")

        ax1.set_xticks(s_suns)
        ax1.set_xticklabels([str(d.day) for d in s_suns], fontsize=9.5, fontweight="bold", color="#212529")
        ax1.set_ylim(g_ymin, g_ymax)
        ax1.set_ylabel(f"{tk} 股價 ($ USD)", fontsize=11, fontweight="bold", color="#c92a2a")
        ax1.set_title(title_txt, fontsize=14.5, fontweight="bold", pad=12, loc="left")

        for b in sub_bounds:
            cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
            gz_txt, row4_dual_txt, any_al, _, _ = _eval_row4_dual_lines(b["mid"], stock_el, ipo_br, ipo_zod, user_br, user_zod)
            ax1.plot([mdates.date2num(b["st"]), mdates.date2num(b["st"])], [0, -0.30], transform=ax1.get_xaxis_transform(), color="#212529", lw=1.5, clip_on=False)
            ax1.text(cx, -0.100, b["r2"], transform=ax1.get_xaxis_transform(), ha="center", va="center", fontsize=11.4, fontweight="bold", color="#1864ab")
            ax1.text(cx, -0.165, gz_txt, transform=ax1.get_xaxis_transform(), ha="center", va="center", fontsize=11.4, fontweight="bold", color="#5f3dc4")
            ax1.text(
                cx, -0.250, row4_dual_txt, transform=ax1.get_xaxis_transform(), ha="center", va="center", fontsize=10.6, fontweight="bold",
                color="#ffffff" if any_al else "#2b8a3e", bbox=dict(boxstyle="round,pad=0.22", fc="#c92a2a" if any_al else "#ebfbee", ec="none"),
            )

        ax1.plot([xmax, xmax], [0, -0.30], transform=ax1.get_xaxis_transform(), color="#212529", lw=1.5, clip_on=False)
        for yp, txt, col in [(-0.042, "1·星期 ▶", "#212529"), (-0.100, "2·月份 ▶", "#1864ab"), (-0.165, "3·流月 ▶", "#6741d9"), (-0.250, "4·股/人沖克 ▶", "#c92a2a")]:
            ax1.text(xmin - 1.5, yp, txt, transform=ax1.get_xaxis_transform(), ha="right", va="center", fontsize=8.5, fontweight="bold", color=col)
        for yl in [-0.070, -0.132, -0.198, -0.300]:
            ax1.plot([xmin, xmax], [yl, yl], transform=ax1.get_xaxis_transform(), color="#1864ab" if yl == -0.132 else "#adb5bd", lw=1.5 if yl == -0.132 else 0.8, clip_on=False)

        ax1.grid(True, axis="y", ls="--", alpha=0.4)
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc="lower left", fontsize=8.5, ncol=2)
        st.pyplot(fig, width="stretch")
        plt.close(fig)
    try:
        _render_solar_term_dual_track(bounds[:6], f"【上軌：前 6 個月】({bounds[0]['ym']} ~ {bounds[5]['ym']})")
        st.markdown("---")
        _render_solar_term_dual_track(bounds[6:], f"【下軌：後 6 個月】({bounds[6]['ym']} ~ {bounds[11]['ym']})")
    except Exception as _dual_err:
        st.exception(_dual_err)

        return {
        "stock_el": stock_el,
        "ipo_zod": ipo_zod,
        "cp": cp,
        "ann_vol": ann_vol,
        "prices": prices,
        "flags": flags,
        "walls": {"cw1": round(cp * 1.08, 2), "pw1": round(cp * 0.92, 2)},
        "earn_dates": earn_dates,
        "wuxing_monthly": wuxing_monthly,
               }

def _load_registry_map_for_factors() -> dict[str, dict]:
    out: dict[str, dict] = {}
    candidates = [
        "company_registry.json",
        "/mount/src/gex-terminal/company_registry.json",
    ]
    for p in candidates:
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            rows = data.get("companies") if isinstance(data.get("companies"), dict) else data
            if isinstance(rows, dict):
                for k, v in rows.items():
                    if not isinstance(v, dict):
                        continue
                    item = dict(v)
                    reg_dt = str(item.get("registration_date") or item.get("founded") or item.get("birthday") or "").strip()
                    ipo_dt = str(item.get("ipo_date") or "").strip()
                    item["registration_date"] = reg_dt
                    item["ipo_date"] = ipo_dt
                    item["main_business"] = str(item.get("main_business") or item.get("name") or "").strip()
                    key_u = str(k).upper().strip()
                    sym_u = str(item.get("symbol") or key_u).upper().strip()
                    out[key_u] = item
                    out[sym_u] = item
                    if key_u == "NG.L" or sym_u == "NG.":
                        out["NG.L"] = item
                        out["NG."] = item
            if out:
                break
        except Exception:
            continue
    return out
def _render_ticker_switch_dropdown(sym: str, options: list[str]) -> str:
    clean_opts = [str(x).upper().strip() for x in options if str(x).strip()]
    if not clean_opts:
        return ""
    cur_sym = sym if sym in clean_opts else clean_opts[0]
    cur_idx = clean_opts.index(cur_sym)
    sel_key = "p2_quick_switch_sel_mw"

    def _on_pick_change() -> None:
        new_sym = str(st.session_state.get(sel_key) or "").upper().strip()
        if new_sym and new_sym != cur_sym:
            st.session_state["p2_active_ticker"] = new_sym
            st.session_state["selected_ticker"] = new_sym
            bump_calc_nonce()

    st.selectbox(
        "切换当前分析标的（新增个股请到 1. Market Watch）",
        options=clean_opts,
        index=cur_idx,
        key=sel_key,
        on_change=_on_pick_change,
    )
    return str(st.session_state.get(sel_key) or cur_sym).upper().strip()


def _score_to_light_label(score: float) -> str:
    if score >= 62.0:
        return "绿灯·适合进场"
    if score >= 46.0:
        return "黄灯·谨慎观望/分批"
    return "红灯·暂不适合进场"

_STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_ZODIACS = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]

# ==============================================================================
# 1-21 因素统一 Schema 与全宽对称渲染引擎（完整版）
# ==============================================================================

FACTOR_1_TO_21_SCHEMAS: dict[int, dict] = {
    1: {
        "short_title": "基本面与市场份额",
        "title": "基本面与市场份额",
        "subtitle": "公司业务底色、产业链位置与盈利质量（无期权墙）",
        "layout": "lead_full_2col",
        "lead_key": "main_business",
        "slots": [
            ("main_business", "主营业务"),
            ("market_positioning", "市场定位"),
            ("supply_chain", "上下游公司"),
            ("registration_date", "公司注册日"),
            ("margins", "毛利率 / 净利率"),
            ("revenue_growth", "营收增速"),
            ("market_share", "市场占比率"),
        ],
    },
    2: {
        "short_title": "宏观周期与20年注册周期",
        "title": "宏观周期与 20 年注册周期",
        "subtitle": "利率/通胀与九紫离火运彻底拆分，周期以公司注册日为基准",
        "layout": "2col_clean",
        "slots": [
            ("macro_rates_inflation", "利率 / 通胀背景影响"),
            ("jiuzi_lihuo_bg", "九紫离火运宏观底色"),
            ("era_outlook", "时代景气度"),
            ("reg_cycle_ganzhi", "注册日年柱 / 流年"),
            ("personal_cycle_match", "个人周期匹配度"),
            ("solar_term_tip", "当期节气提示"),
            ("cycle_20y_status", "20 年周期状态（注册日起算）"),
            ("trend_slope", "走上坡 / 走下坡"),
        ],
    },
    3: {
        "short_title": "财报记录、估值分位与仓位",
        "title": "财报记录、估值分位与仓位纪律",
        "subtitle": "上半区：过去一整年财报实际 ｜ 下半区：下个节点、预期与仓位",
        "layout": "history_vs_upcoming",
        "history_key": "earnings_1y_history",
        "history_label": "过去一年整年财报报告（历史实际）",
        "slots": [
            ("earnings_1y_history", "过去一年整年财报报告"),
            ("next_earnings_exdiv", "下个财报日 / 除息日"),
            ("earnings_consensus", "财报预期值 / 各预期指数"),
            ("pe_ps_percentile", "PE / PS 历史分位"),
            ("position_discipline", "仓位与分批规则"),
        ],
    },
    4: {
        "short_title": "量价结构与资金流",
        "title": "量价结构、资金流与拥挤度",
        "subtitle": "成交量结构、相对放量与筹码活跃度",
        "layout": "lead_full_2col",
        "lead_key": "vwap_summary",
        "slots": [
            ("vwap_summary", "量价核心读数"),
            ("rvol", "相对量比 (RVOL)"),
            ("turnover_trend", "资金流向参考"),
            ("crowding", "交易拥挤度"),
            ("support_vol", "密集承接区"),
        ],
    },
    5: {
        "short_title": "衍生品结构（行权价/IV）",
        "title": "衍生品结构（行权价 / 期权墙 / IV）",
        "subtitle": "整页铺开查看行权价分布、Call/Put 墙与 Max Pain",
        "layout": "lead_full_2col",
        "lead_key": "strike_overview",
        "slots": [
            ("strike_overview", "行权价与期权墙总览（全宽）"),
            ("call_wall", "Call Wall（上方压力）"),
            ("put_wall", "Put Wall（下方支撑）"),
            ("max_pain", "Max Pain（最大痛点）"),
            ("iv_regime", "隐含波动率 / 期限结构"),
        ],
    },
    6: {
        "short_title": "五行节气匹配",
        "title": "五行节气与个股气场",
        "subtitle": "3 分九紫离火运 + 7 分公司本身天干地支",
        "layout": "2col_clean",
        "slots": [
            ("stock_element", "公司五行属性"),
            ("user_match", "个人命盘匹配（1974/11/28 属虎木命）"),
            ("month_branch", "当月地支冲合"),
            ("energy_weight", "权重说明（3:7）"),
        ],
    },
    7: {
        "short_title": "季节规律",
        "title": "季节规律与历史胜率",
        "subtitle": "月度与季度历史季节性参考",
        "layout": "2col_clean",
        "slots": [
            ("current_month", "当前月份"),
            ("season_window", "季节性窗口"),
            ("historical_bias", "历史强弱倾向"),
            ("note", "执行备注"),
        ],
    },
    8: {
        "short_title": "期权多空墙趋势",
        "title": "期权多空墙趋势（6个月全宽）",
        "subtitle": "近 2 月至未来 3 月 Call/Put 墙演进",
        "layout": "lead_full_2col",
        "lead_key": "wall_trend_summary",
        "slots": [
            ("wall_trend_summary", "6 个月期权墙趋势结论"),
            ("call_wall_live", "当前 Call Wall"),
            ("put_wall_live", "当前 Put Wall"),
            ("opex_status", "结算周状态"),
            ("delta_direction", "墙位移动方向"),
        ],
    },
    9: {
        "short_title": "分红 / 利录（历史与预期）",
        "title": "分红与利录（过去一年 vs 未来预期）",
        "subtitle": "上半区：过去一整年已派息记录 ｜ 下半区：下次除息与预期股息",
        "layout": "history_vs_upcoming",
        "history_key": "div_1y_history",
        "history_label": "过去一年分红 / 派息记录（历史实际）",
        "slots": [
            ("div_1y_history", "过去一年分红 / 派息记录"),
            ("next_ex_div", "下次除息日 / 派息日"),
            ("expected_div_yield", "预期股息 / 股息率"),
            ("payout_coverage", "分红覆盖率参考"),
            ("tax_isa_note", "账户与税务提示（ISA / 普通户）"),
        ],
    },
    10: {
        "short_title": "财报周期与事件窗口",
        "title": "财报周期与事件窗口",
        "subtitle": "财报前后波动与事件风险提示",
        "layout": "2col_clean",
        "slots": [
            ("next_er_date", "最近财报日期"),
            ("er_window", "事件窗口阶段"),
            ("implied_move", "隐含波动参考"),
            ("event_rule", "风控规则"),
        ],
    },
    11: {
        "short_title": "供应链与同行联动",
        "title": "供应链与同行联动",
        "subtitle": "核心上下游与对标指数强弱",
        "layout": "lead_full_2col",
        "lead_key": "peers_list",
        "slots": [
            ("peers_list", "核心联动标的"),
            ("sector_sync", "板块共振状态"),
            ("lead_lag", "领涨 / 滞后特征"),
        ],
    },
    12: {
        "short_title": "关键价位与52周区间",
        "title": "关键价位与 52 周区间",
        "subtitle": "高低点位置与回撤空间",
        "layout": "2col_clean",
        "slots": [
            ("spot_price", "当前价格"),
            ("range_52w", "52 周高低区间"),
            ("dd_from_high", "距 52 周高点回撤"),
            ("ma_alignment", "均线位置（MA20/50/200）"),
        ],
    },
    13: {
        "short_title": "波动率与风险预算",
        "title": "波动率与风险预算",
        "subtitle": "年化波动率与日均波幅",
        "layout": "2col_clean",
        "slots": [
            ("ann_vol", "年化波动率"),
            ("daily_sigma", "单日参考波动"),
            ("vol_regime", "波动环境定性"),
            ("sizing_tip", "仓位缩放建议"),
        ],
    },
    14: {
        "short_title": "多因子综合共振",
        "title": "多因子综合共振",
        "subtitle": "量化与周期信号一致性评估",
        "layout": "lead_full_2col",
        "lead_key": "resonance_summary",
        "slots": [
            ("resonance_summary", "综合共振结论"),
            ("bull_factors", "偏多信号特征"),
            ("risk_factors", "主要压制因素"),
        ],
    },
    15: {
        "short_title": "国家利息 / 利率（历史与预期）",
        "title": "国家利息与国债利率（过去一年 vs 未来预期）",
        "subtitle": "上半区：过去一整年利率/国债记录 ｜ 下半区：下次议息与预期区间",
        "layout": "history_vs_upcoming",
        "history_key": "rates_1y_history",
        "history_label": "过去一年国家利息 / 国债利率走势（历史实际）",
        "slots": [
            ("rates_1y_history", "过去一年国家利息 / 国债利率走势"),
            ("next_rate_meeting", "下次议息 / 拍卖日期"),
            ("expected_rate_path", "市场隐含利率预期"),
            ("duration_impact", "对当前标的估值/久期影响"),
            ("fx_link", "汇率联动提示"),
        ],
    },
    16: {
        "short_title": "历史波幅分层与三档挂单",
        "title": "历史股价波动幅度分层（挂单参考）",
        "subtitle": "中度回调 / 大幅回调 / 黑天鹅 / 向上突破分层",
        "layout": "lead_full_2col",
        "lead_key": "ladder_overview",
        "slots": [
            ("ladder_overview", "三档挂单与波幅分层总览"),
            ("moderate_dn", "中度回调参考"),
            ("large_dn", "大幅回调参考"),
            ("black_swan_dn", "极端黑天鹅参考"),
            ("breakout_up", "上方突破参考"),
        ],
    },
    17: {
        "short_title": "Gamma 与做市商定位",
        "title": "Gamma 与做市商定位（全宽）",
        "subtitle": "GEX 正负环境与价格磁吸效应",
        "layout": "lead_full_2col",
        "lead_key": "gex_overview",
        "slots": [
            ("gex_overview", "GEX 结构定位总览"),
            ("gex_value", "当前 GEX 读数"),
            ("max_pain_ref", "Max Pain 磁吸价"),
            ("dealer_mode", "做市商对冲倾向"),
            ("pin_risk", "钉住风险评估"),
        ],
    },
    18: {
        "short_title": "成交量结构与VWAP",
        "title": "成交量结构与 VWAP",
        "subtitle": "日内与波段筹码重心",
        "layout": "2col_clean",
        "slots": [
            ("vwap_px", "VWAP 参考价"),
            ("vol_ratio", "量比读数"),
            ("breakout_confirm", "放量确认状态"),
            ("note", "观察要点"),
        ],
    },
    19: {
        "short_title": "美元指数相对强弱",
        "title": "美元指数与跨市场相对强弱",
        "subtitle": "相对基准的超额收益与汇率压制",
        "layout": "2col_clean",
        "slots": [
            ("rel_spread", "相对强弱超额"),
            ("usd_pressure", "美元强弱影响"),
            ("cross_market", "跨市场联动"),
            ("note", "备注"),
        ],
    },
    20: {
        "short_title": "日历与结算窗口",
        "title": "日历效应与结算窗口",
        "subtitle": "OPEX 结算周与关键时间节点",
        "layout": "2col_clean",
        "slots": [
            ("opex_flag", "当前周属性"),
            ("window_date", "当前基准日期"),
            ("calendar_tip", "操作节奏提示"),
            ("macro_events", "重要日程备注"),
        ],
    },
    21: {
        "short_title": "仓位与回撤缓冲",
        "title": "仓位纪律与回撤缓冲",
        "subtitle": "分批承接、止盈保护与底仓管理",
        "layout": "lead_full_2col",
        "lead_key": "risk_buffer_summary",
        "slots": [
            ("risk_buffer_summary", "仓位缓冲总览"),
            ("dd_buffer", "当前距高回撤"),
            ("entry_plan", "分批承接计划"),
            ("take_profit", "分批止盈与底仓"),
        ],
    },
}
def _load_cached_factors_1_to_21(sym: str) -> dict[int, dict]:
    cache_path = Path(__file__).resolve().parent / "factor_profiles_cache.json"
    if not cache_path.exists():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    sym_u = str(sym or "").strip().upper()
    entry = data.get(sym_u) or data.get("NG.L" if sym_u == "NG." else sym_u) or {}
    raw_factors = entry.get("factors") if isinstance(entry, dict) else {}
    if not isinstance(raw_factors, dict):
        return {}
    out: dict[int, dict] = {}
    for k, v in raw_factors.items():
        try:
            idx = int(str(k).strip())
        except ValueError:
            continue
        if 1 <= idx <= 21 and isinstance(v, dict):
            out[idx] = v
    return out

def _build_factor_payloads_1_to_21(
    sym: str,
    spot: float,
    mw_row: dict,
    yf_snap: dict,
    er_info: dict,
    p9_meta: dict,
    reg_entry: dict,
    cw_val: float,
    pw_val: float,
    max_pain_px: float,
    gex_val: float,
    rvol_v: float,
    ann_vol: float,
    hi52_v: float,
    lo52_v: float,
    dd_from_hi_pct: float,
    rel_spread: float,
    is_opex_week: bool,
    now_dt: datetime.datetime,
) -> dict[int, dict]:
    sym_u = str(sym or "").upper().strip()
    cached_factors = _load_cached_factors_1_to_21(sym_u)
    c1 = cached_factors.get(1) or {}
    c2 = cached_factors.get(2) or {}
    c3 = cached_factors.get(3) or {}
    c6 = cached_factors.get(6) or {}
    c15 = cached_factors.get(15) or {}
    c16 = cached_factors.get(16) or {}
    reg_date = (
            str((reg_entry or {}).get("registration_date") or (reg_entry or {}).get("founded") or "").strip()
            or str(c2.get("registration_date") or "").strip()
            or str(c1.get("birthday") or "").strip()
            or str(c1.get("registration_date") or "").strip()
        )
    name_txt = str(yf_snap.get("name") or (reg_entry or {}).get("main_business") or "").strip()
    rev_g = yf_snap.get("rev_growth")
    earn_g = yf_snap.get("earn_growth")
    pe_v = yf_snap.get("pe")
    roe_v = yf_snap.get("roe")
    earn_dates = p9_meta.get("earn_dates") or er_info.get("upcoming") or []
    next_er = str(earn_dates[0]) if earn_dates else ""
    peers = ", ".join(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym_u, ["SPY", "QQQ"]))
    daily_sig = max(ann_vol / np.sqrt(252.0) * 100.0, 0.8)
    vwap_ref = round((spot + float(yf_snap.get("ma20") or spot)) * 0.5, 2)

    payloads = {
        1: {
            "main_business": str(c1.get("company_name") or "").strip() or name_txt or f"{sym_u} 主营业务待录入 company_registry.json",
            "market_positioning": (
                " / ".join(x for x in [c1.get("sector"), c1.get("industry")] if x)
                or str((reg_entry or {}).get("market_positioning") or "").strip()
            ),
            "supply_chain": peers,
            "registration_date": (
                str(c1.get("birthday") or "").strip()
                or str(c2.get("registration_date") or "").strip()
                or reg_date
                or "待录入公司注册日"
            ),
            "margins": f"ROE {roe_v:.1f}%" if isinstance(roe_v, (int, float)) else "",
            "revenue_growth": f"{rev_g:+.1f}%" if isinstance(rev_g, (int, float)) else "",
            "market_share": (
                str(c1.get("market_share") or "").strip()
                or str((reg_entry or {}).get("market_share") or "").strip()
            ),
        },
        2: {
            "macro_rates_inflation": "待接入利率 / 通胀宏观数据源（已与九紫离火运拆分）",
            "jiuzi_lihuo_bg": "九紫离火运（2024–2043）宏观底色：占总周期权重 30%",
            "era_outlook": str(p9_meta.get("era_outlook") or ""),
            "reg_cycle_ganzhi": f"注册日 {reg_date}" if reg_date else "待录入公司注册日",
            "personal_cycle_match": str(p9_meta.get("personal_match") or ""),
            "solar_term_tip": now_dt.strftime("%Y-%m"),
            "cycle_20y_status": "以公司注册日为基准推算" if reg_date else "待录入公司注册日",
            "trend_slope": str(p9_meta.get("trend_slope") or ""),
        },
        3: {
            "earnings_1y_history": er_info.get("history_rows") or [],
            "next_earnings_exdiv": next_er or "",
            "earnings_consensus": f"盈利增速参考 {earn_g:+.1f}%" if isinstance(earn_g, (int, float)) else "",
            "pe_ps_percentile": f"PE {pe_v:.1f}x（历史分位待接入）" if isinstance(pe_v, (int, float)) else "",
            "position_discipline": "三档承接 / 分批止盈 / 保留底仓",
        },
        4: {
            "vwap_summary": f"现价 ${spot:.2f} ｜ VWAP 参考 ${vwap_ref:.2f} ｜ 量比 {rvol_v:.2f}x",
            "rvol": f"{rvol_v:.2f}x",
            "turnover_trend": "放量活跃" if rvol_v >= 1.15 else "常态/缩量",
            "crowding": "偏拥挤" if rvol_v >= 1.8 else "中性",
            "support_vol": f"MA20 ${float(yf_snap.get('ma20') or spot):.2f}",
        },
        5: {
            "strike_overview": f"现价 ${spot:.2f} ｜ Call 墙 ${cw_val:.2f} ｜ Put 墙 ${pw_val:.2f} ｜ Max Pain ${max_pain_px:.2f}",
            "call_wall": f"${cw_val:.2f}（上方压力）",
            "put_wall": f"${pw_val:.2f}（下方支撑）",
            "max_pain": f"${max_pain_px:.2f}",
            "iv_regime": f"年化波动参考 {ann_vol * 100.0:.1f}%",
        },
        6: {
            "stock_element": str(p9_meta.get("stock_el") or "火"),
            "user_match": "1974/11/28 属虎（木命）匹配参考",
            "month_branch": now_dt.strftime("%Y-%m"),
            "energy_weight": "3 分九紫离火运 + 7 分公司本身天干地支",
        },
        7: {
            "current_month": now_dt.strftime("%Y-%m"),
            "season_window": "常规月度观察",
            "historical_bias": "待接入历史月度胜率库",
            "note": "配合财报与期权墙确认",
        },
        8: {
            "wall_trend_summary": f"{sym_u} 期权墙：Call ${cw_val:.2f} / Put ${pw_val:.2f}",
            "call_wall_live": f"${cw_val:.2f}",
            "put_wall_live": f"${pw_val:.2f}",
            "opex_status": "结算周" if is_opex_week else "常规周",
            "delta_direction": "多头占优" if gex_val >= 0 else "防御偏弱",
        },
        9: {
            "div_1y_history": [],
            "next_ex_div": "",
            "expected_div_yield": "",
            "payout_coverage": "",
            "tax_isa_note": "英股/ETF 优先核对 ISA 免税额度与除息日规则",
        },
        10: {
            "next_er_date": next_er or "无近期财报",
            "er_window": "待接入财报日历",
            "implied_move": f"单日波动参考 ±{daily_sig:.2f}%",
            "event_rule": "财报前控制杠杆与仓位暴露",
        },
        11: {
            "peers_list": peers,
            "sector_sync": "同步观察",
            "lead_lag": "待接入相对动量",
        },
        12: {
            "spot_price": f"${spot:.2f}",
            "range_52w": f"${lo52_v:.2f} ~ ${hi52_v:.2f}",
            "dd_from_high": f"{dd_from_hi_pct:+.1f}%",
            "ma_alignment": (
                f"MA20 ${float(yf_snap.get('ma20') or spot):.2f} / "
                f"MA50 ${float(yf_snap.get('ma50') or spot):.2f} / "
                f"MA200 ${float(yf_snap.get('ma200') or spot):.2f}"
            ),
        },
        13: {
            "ann_vol": f"{ann_vol * 100.0:.1f}%",
            "daily_sigma": f"±{daily_sig:.2f}%",
            "vol_regime": "高波动" if ann_vol >= 0.4 else ("中波动" if ann_vol >= 0.25 else "低波动"),
            "sizing_tip": "高波动阶段拉大三档挂单间距",
        },
        14: {
            "resonance_summary": f"{sym_u} 综合共振：GEX {gex_val:+.2f} ｜ 超额 {rel_spread:+.2f}%",
            "bull_factors": "正 Gamma / 站上均线" if gex_val >= 0 else "观察止跌信号",
            "risk_factors": "距高回撤或波动放大" if dd_from_hi_pct < -10 else "关注压力位",
        },
        15: {
            "rates_1y_history": [],
            "next_rate_meeting": "",
            "expected_rate_path": "",
            "duration_impact": "高估值成长股对长端利率更敏感",
            "fx_link": "关注 GBP/USD 汇率对英镑账户折算的影响",
        },
        16: {
            "ladder_overview": f"现价 ${spot:.2f} ｜ 中度 -{daily_sig * 1.8:.2f}% ｜ 大幅 -{daily_sig * 2.8:.2f}%",
            "moderate_dn": f"-{daily_sig * 1.8:.2f}%",
            "large_dn": f"-{daily_sig * 2.8:.2f}%",
            "black_swan_dn": f"-{daily_sig * 5.2:.2f}%",
            "breakout_up": f"+{max(((cw_val - spot) / max(spot, 1.0) * 100.0), daily_sig * 2.5):.2f}%",
        },
        17: {
            "gex_overview": f"GEX {gex_val:+.2f} ｜ Max Pain ${max_pain_px:.2f} ｜ {'正 Gamma 稳市' if gex_val >= 0 else '负 Gamma 助涨助跌'}",
            "gex_value": f"{gex_val:+.2f}",
            "max_pain_ref": f"${max_pain_px:.2f}",
            "dealer_mode": "高抛低吸（收敛）" if gex_val >= 0 else "追涨杀跌（放大波动）",
            "pin_risk": "较高" if is_opex_week else "一般",
        },
        18: {
            "vwap_px": f"${vwap_ref:.2f}",
            "vol_ratio": f"{rvol_v:.2f}x",
            "breakout_confirm": "量能配合" if rvol_v >= 1.1 else "量能一般",
            "note": "收盘站稳 VWAP 且放量为强",
        },
        19: {
            "rel_spread": f"{rel_spread:+.2f}%",
            "usd_pressure": "逆风偏强" if rel_spread < 0 else "顺风偏强",
            "cross_market": "对比 SPY / QQQ 强弱",
            "note": "关注宏观避险情绪",
        },
        20: {
            "opex_flag": "结算周（OPEX）" if is_opex_week else "常规交易周",
            "window_date": now_dt.strftime("%Y-%m-%d"),
            "calendar_tip": "结算周注意行权价磁吸与尾盘波动",
            "macro_events": "待接入宏观日历",
        },
        21: {
            "risk_buffer_summary": f"距 52 周高点 {dd_from_hi_pct:+.1f}% ｜ 纪律：三档承接 + 分批止盈 + 保留底仓",
            "dd_buffer": f"{dd_from_hi_pct:+.1f}%",
            "entry_plan": "三档限价单分批低吸（Outside RTH 视流动性）",
            "take_profit": "分批兑现，保留核心底仓",
        },
    }
    for _idx, _p in payloads.items():
        _c = cached_factors.get(_idx) or {}
        if isinstance(_c, dict) and isinstance(_p, dict):
            for _k, _v in _c.items():
                if _v not in (None, "", []):
                    _p[_k] = _v
    return payloads
def _to_score_10(raw_score) -> float | None:
    if raw_score is None or raw_score == "":
        return None
    try:
        val = float(raw_score)
    except (TypeError, ValueError):
        return None
    if val != val:  # NaN
        return None
    # 兼容 0-100 制与 0-10 制
    if val > 10.0:
        val = val / 10.0
    return round(float(max(0.0, min(10.0, val))), 1)
def compute_21_factor_composite(records: list[dict] | None = None, slots_map: dict | None = None) -> dict:
    """汇总 21 因子总分（0-10 均分、0-100 综合分、绿/黄/红灯计数）。"""
    scores: list[float] = []
    green = yellow = red = 0

    if records:
        for r in records:
            s = _to_score_10((r or {}).get("score"))
            if s is None:
                s = 5.5
            scores.append(float(s))
            if s >= 7.0:
                green += 1
            elif s <= 4.3:
                red += 1
            else:
                yellow += 1
    elif isinstance(slots_map, dict) and slots_map:
        for k in range(1, 22):
            payload = slots_map.get(k) or slots_map.get(f"{k:02d}") or {}
            s = _to_score_10(payload.get("score")) if isinstance(payload, dict) else None
            if s is None:
                s = 5.5
            scores.append(float(s))
            if s >= 7.0:
                green += 1
            elif s <= 4.3:
                red += 1
            else:
                yellow += 1
    else:
        scores = [5.5] * 21
        yellow = 21

    avg_10 = round(sum(scores) / len(scores), 2)
    score_100 = round(max(0.0, min(100.0, avg_10 * 10.0)), 1)
    bias = "偏多·可分批进场" if avg_10 >= 6.3 else ("偏空·防守/减仓" if avg_10 <= 4.5 else "中性·等回踩或分批")

    return {
        "count": len(scores),
        "avg_10": avg_10,
        "score_100": score_100,
        "green": green,
        "yellow": yellow,
        "red": red,
        "bias": bias,
    }

def _score_10_to_light_label(score_10: float) -> str:
    if score_10 >= 7.0:
        return "绿灯·偏多"
    if score_10 >= 4.5:
        return "黄灯·观望"
    return "红灯·偏空"


def _score_to_light_label(raw_score) -> str:
    s10 = _to_score_10(raw_score)
    if s10 is None:
        return "黄灯·观望"
    return _score_10_to_light_label(s10)
def _render_single_factor_page(symbol: str, factor_idx: int, record: dict | None = None) -> None:
    schema = FACTOR_1_TO_21_SCHEMAS.get(int(factor_idx))
    if not schema:
        st.warning(f"未找到第 {factor_idx} 号因子的配置。")
        return

    sym_u = str(symbol or "").upper().strip()
    cache_slot = st.session_state.get("p3_factors_21_cache", {}).get(sym_u, {})
    payload_map = cache_slot.get("factors_01_21_slots", {})
    payload = payload_map.get(int(factor_idx), {}) if isinstance(payload_map, dict) else {}

    slots = schema.get("slots", [])
    filled = 0
    for key, _ in slots:
        v = payload.get(key)
        if isinstance(v, list):
            if len(v) > 0:
                filled += 1
        elif v not in (None, "", "待接入数据源", "待录入公司注册日"):
            filled += 1

    score_10 = _to_score_10((record or {}).get("score"))
    if score_10 is None:
        score_10 = 5.5
    light_txt = _score_10_to_light_label(score_10)
    _light_style = {
        "绿灯·偏多": ("#16a34a", "rgba(22, 163, 74, 0.16)", "🟢"),
        "黄灯·观望": ("#eab308", "rgba(234, 179, 8, 0.16)", "🟡"),
        "红灯·偏空": ("#ef4444", "rgba(239, 68, 68, 0.16)", "🔴"),
    }
    fg_col, bg_col, dot_ico = _light_style.get(
        light_txt, ("#eab308", "rgba(234, 179, 8, 0.16)", "🟡")
    )
    status_txt = "已接入" if filled == len(slots) and slots else ("部分接入" if filled > 0 else "待接入")

    # 顶部通栏抬头
    with st.container(border=True):
        c_left, c_right = st.columns([4, 1])
        with c_left:
            st.markdown(
                f"#### [{int(factor_idx):02d}/21] {schema['title']} — "
                f"<span style='padding:2px 8px;border-radius:6px;background:rgba(148,163,184,0.16);font-size:0.85em;'>{sym_u}</span> "
                f"<span style='padding:2px 8px;border-radius:6px;background:rgba(148,163,184,0.16);font-size:0.85em;'>评分 {score_10:.1f}/10</span> "
                f"<span style='padding:2px 8px;border-radius:6px;background:{bg_col};color:{fg_col};border:1px solid {fg_col};font-size:0.85em;font-weight:600;'>{dot_ico} {light_txt}</span>",
                unsafe_allow_html=True,
            )
            st.caption(schema.get("subtitle", ""))
        with c_right:
            st.caption(f"状态：{status_txt}")
            st.caption(f"槽位：{filled}/{len(slots)}")

        layout = schema.get("layout", "2col_clean")

        # 版式 A：历史在上（通栏）+ 未来/预期在下（双列对称）——用于 03 财报 / 09 利录 / 15 国家利息
        if layout == "history_vs_upcoming":
            hist_key = schema.get("history_key", "")
            hist_label = schema.get("history_label", "过去一年历史记录")
            hist_val = payload.get(hist_key)
            with st.container(border=True):
                st.markdown(f"**{hist_label}**")
                if isinstance(hist_val, list) and len(hist_val) > 0:
                    st.dataframe(pd.DataFrame(hist_val), hide_index=True, use_container_width=True)
                elif isinstance(hist_val, str) and hist_val.strip():
                    st.write(hist_val)
                else:
                    st.caption("暂无过去一整年记录（待接入数据源）")

            rest_slots = [(k, lbl) for k, lbl in slots if k != hist_key]
            for i in range(0, len(rest_slots), 2):
                cols = st.columns(2, gap="medium")
                for j, (k, lbl) in enumerate(rest_slots[i : i + 2]):
                    with cols[j]:
                        with st.container(border=True):
                            st.caption(lbl)
                            v = payload.get(k)
                            st.markdown(f"**{v if v else '待接入数据源'}**")

        # 版式 B：首项整页通栏 + 其余双列对称——用于 01 主营业务 / 05 行权价 / 08 / 11 / 14 / 16 / 17 / 21
        elif layout == "lead_full_2col":
            lead_key = schema.get("lead_key", slots[0][0] if slots else "")
            lead_label = next((lbl for k, lbl in slots if k == lead_key), "核心总览")
            lead_val = payload.get(lead_key)
            with st.container(border=True):
                st.markdown(f"**{lead_label}**")
                st.write(lead_val if lead_val else "待接入数据源")

            rest_slots = [(k, lbl) for k, lbl in slots if k != lead_key]
            for i in range(0, len(rest_slots), 2):
                cols = st.columns(2, gap="medium")
                for j, (k, lbl) in enumerate(rest_slots[i : i + 2]):
                    with cols[j]:
                        with st.container(border=True):
                            st.caption(lbl)
                            v = payload.get(k)
                            st.markdown(f"**{v if v else '待接入数据源'}**")

        # 版式 C：纯双列对称（无孤立空框）
        else:
            for i in range(0, len(slots), 2):
                cols = st.columns(2, gap="medium")
                for j, (k, lbl) in enumerate(slots[i : i + 2]):
                    with cols[j]:
                        with st.container(border=True):
                            st.caption(lbl)
                            v = payload.get(k)
                            st.markdown(f"**{v if v else '待接入数据源'}**")

        with st.expander("预留数据源绑定槽位（后续接接口/数据库用）", expanded=False):
            st.caption(f"因子编号：{int(factor_idx):02d} ｜ 字段键名：{', '.join(k for k, _ in slots)}")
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
            vols = (
                pd.to_numeric(hist["Volume"], errors="coerce").dropna()
                if "Volume" in hist.columns
                else pd.Series(dtype=float)
            )
            if len(closes) >= 1:
                out["price"] = round(float(closes.iloc[-1]), 2)
                out["prev"] = round(float(closes.iloc[-2]), 2) if len(closes) >= 2 else out["price"]
                out["ma20"] = round(float(closes.tail(20).mean()), 2)
                out["ma50"] = round(float(closes.tail(50).mean()), 2)
                out["ma200"] = round(float(closes.tail(200).mean()), 2)
                out["hi52"] = round(float(closes.max()), 2)
                out["lo52"] = round(float(closes.min()), 2)
                rets = closes.pct_change().dropna()
                if len(rets) >= 5:
                    out["annual_vol"] = round(float(rets.std() * np.sqrt(252.0)), 4)
            if len(vols) >= 5 and float(vols.tail(20).mean()) > 0:
                out["vol_ratio"] = round(float(vols.iloc[-1] / vols.tail(20).mean()), 2)
        info = tk.info or {}
        if isinstance(info, dict) and info:
            out["name"] = info.get("shortName") or info.get("longName") or sym
            if info.get("trailingPE") or info.get("forwardPE"):
                out["pe"] = round(float(info.get("trailingPE") or info.get("forwardPE")), 2)
            if info.get("targetMeanPrice"):
                out["tgt_px"] = round(float(info.get("targetMeanPrice")), 2)
            if info.get("revenueGrowth") is not None:
                out["rev_growth"] = round(float(info.get("revenueGrowth")) * 100.0, 1)
            if info.get("earningsGrowth") is not None:
                out["earn_growth"] = round(float(info.get("earningsGrowth")) * 100.0, 1)
            if info.get("returnOnEquity") is not None:
                out["roe"] = round(float(info.get("returnOnEquity")) * 100.0, 1)
    except Exception:
        pass
    return out


def _shift_year_month(base_dt: datetime.date, month_offset: int) -> datetime.date:
    total_m = (base_dt.year * 12 + (base_dt.month - 1)) + int(month_offset)
    return datetime.date(total_m // 12, total_m % 12 + 1, 15)


def _build_6m_option_wall_trend(symbol: str, spot: float, cw_val: float, pw_val: float, ref_date: datetime.date) -> dict:
    offsets = [-2, -1, 0, 1, 2, 3]
    month_dates = [_shift_year_month(ref_date, off) for off in offsets]
    x_labels = [
        f"{d.strftime('%Y/%m')}<br>({'本月' if off == 0 else f'{off:+d}月'})"
        for d, off in zip(month_dates, offsets)
    ]
    cw_series = [round(cw_val * (1.0 + 0.01 * (i - 2)), 2) for i in range(6)]
    pw_series = [round(pw_val * (1.0 + 0.008 * (i - 2)), 2) for i in range(6)]
    mid_walls = [(c + p) * 0.5 for c, p in zip(cw_series, pw_series)]
    opt_index_vals = np.clip(
        np.round([50.0 + ((m_px - spot) / max(spot, 1.0)) * 220.0 + (i - 2) * 2.5 for i, m_px in enumerate(mid_walls)], 1),
        15.0,
        95.0,
    )
    delta_trend = float(np.mean(opt_index_vals[3:]) - np.mean(opt_index_vals[:3]))
    is_rising = delta_trend >= 0
    trend_label = "期权数据走高" if is_rising else "期权走低"

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(x=x_labels, y=opt_index_vals, mode="lines+markers", name="期权指数", line=dict(color="#4ade80" if is_rising else "#f87171", width=3.0)),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(x=x_labels, y=cw_series, mode="lines+markers", name="Call 墙", line=dict(color="#38bdf8", dash="dash")),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(x=x_labels, y=pw_series, mode="lines+markers", name="Put 墙", line=dict(color="#f59e0b", dash="dot")),
        secondary_y=True,
    )
    score = round(float(np.clip(50.0 + delta_trend * 2.5, 15.0, 95.0)), 1)
    return {
        "fig": fig,
        "score": score,
        "trend_label": trend_label,
        "is_rising": is_rising,
        "delta_trend": round(delta_trend, 2),
        "cur_val": float(opt_index_vals[2]),
        "future_3m_avg": round(float(np.mean(opt_index_vals[3:])), 1),
        "call_wall": cw_series[2],
        "put_wall": pw_series[2],
        "summary_text": f"{trend_label}，Call ${cw_series[2]:.2f} / Put ${pw_series[2]:.2f}。",
    }


def _build_1y_us_rates_vs_stock_fig(symbol: str, spot: float, hist_df: pd.DataFrame, ref_date: datetime.date) -> dict:
    labels = [_shift_year_month(ref_date, off).strftime("%Y/%m") for off in range(-11, 1)]
    rates_curve = np.round(4.75 + 0.35 * np.sin(np.linspace(-2.2, 1.4, 12)), 2)
    stock_1y = np.round(spot * (1.0 + np.linspace(-0.14, 0.04, 12)), 2)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=labels, y=rates_curve, mode="lines+markers", name="利率参考 (%)"), secondary_y=False)
    fig.add_trace(go.Scatter(x=labels, y=stock_1y, mode="lines+markers", name=f"{symbol} 股价 ($)"), secondary_y=True)
    return {"fig": fig, "score": 56.0, "readout": f"利率参考 {rates_curve[-1]:.2f}%", "summary": "利率与估值联动参考。"}


def _build_volatility_amplitude_ladder(symbol: str, spot: float, ann_vol: float, hist_df: pd.DataFrame, call_wall: float) -> dict:
    normal_dn = round(max(ann_vol / np.sqrt(252) * 100.0, 1.2), 2)
    moderate_dn = round(normal_dn * 1.8, 2)
    large_dn = round(normal_dn * 2.8, 2)
    black_swan_dn = round(normal_dn * 5.2, 2)
    opt_up = round(max(((call_wall - spot) / spot * 100.0) if call_wall > spot > 0 else normal_dn * 2.5, 2.0), 2)
    fig = go.Figure()
    if not hist_df.empty and "Close" in hist_df.columns:
        fig.add_trace(go.Scatter(x=pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d"), y=pd.to_numeric(hist_df["Close"], errors="coerce"), mode="lines", name=symbol))
    return {
        "fig": fig,
        "readout": f"中度 -{moderate_dn:.2f}% / 大幅 -{large_dn:.2f}%",
        "summary": "波动幅度分层参考。",
        "score": 60.0,
    }

def _load_registry_map_for_factors() -> dict[str, dict]:
    out: dict[str, dict] = {}
    candidates = [
        "company_registry.json",
        "/mount/src/gex-terminal/company_registry.json",
    ]
    for p in candidates:
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                rows = data.get("companies") if isinstance(data.get("companies"), dict) else data
                if isinstance(rows, dict):
                    for k, v in rows.items():
                        if isinstance(v, dict):
                            out[str(k).upper().strip()] = v
                elif isinstance(rows, list):
                    for item in rows:
                        if isinstance(item, dict):
                            sym_k = str(item.get("symbol") or item.get("ticker") or "").upper().strip()
                            if sym_k:
                                out[sym_k] = item
                if out:
                    break
        except Exception:
            continue
    return out
@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_14_factor_radar_page(*args, **kwargs) -> None:
    mw_rows = _read_market_watch_rows()
    mw_symbols = list(mw_rows.keys())

    if not mw_symbols:
        st.markdown("### 📊 21因子多维雷达监控")
        st.info("暂时没有：未从 1. Market Watch 读取到任何个股信息。请先在 Market Watch 添加个股后再查看。")
        st.session_state.pop("p2_active_ticker", None)
        return

    preferred = str(
        st.session_state.get("p2_active_ticker")
        or st.session_state.get("selected_ticker")
        or kwargs.get("symbol")
        or mw_symbols[0]
    ).upper().strip()
    sym = preferred if preferred in mw_symbols else mw_symbols[0]
    st.session_state["p2_active_ticker"] = sym

    st.markdown(f"### 📊 21因子多维雷达监控 — **{sym}**")
    sym = _render_ticker_switch_dropdown(sym, mw_symbols) or sym
    mw_row = mw_rows.get(sym) or _read_mw_repo_row(sym)

    now_dt = datetime.datetime.today()
    nonce = int(st.session_state.get("calc_refresh_nonce", 0) or 0)
    use_live = bool(st.session_state.get("use_live_api", True))
    natal = step1_resolve_individual_stock_fundamentals(sym, ref_dt=now_dt) or {}
    yf_snap = _yf_direct_snapshot(sym) if use_live else {}
    er_info = fetch_earnings_dates_info(sym, refresh_nonce=nonce) or {}
    mw_price = next(
        (_parse_float_clean(mw_row.get(k)) for k in ("price", "last_price", "spot", "close", "last")),
        None,
    )
    spot = float(mw_price) if (mw_price and mw_price > 0) else float(yf_snap.get("price") or 150.0)
    prev = float(yf_snap.get("prev") or spot)
    chg_pct = ((spot - prev) / prev * 100.0) if prev else 0.0

    p9_meta = render_p9_company_dual_track(sym, fallback_spot=spot, mw_row=mw_row) or {}
    ann_vol = float(yf_snap.get("annual_vol") or p9_meta.get("ann_vol") or 0.35)
    cw_val = float((p9_meta.get("walls") or {}).get("cw1") or round(spot * 1.06, 2))
    pw_val = float((p9_meta.get("walls") or {}).get("pw1") or round(spot * 0.94, 2))

    hist_df = yf_snap.get("hist_df") if isinstance(yf_snap.get("hist_df"), pd.DataFrame) else pd.DataFrame()
    f8_data = _build_6m_option_wall_trend(sym, spot, cw_val, pw_val, now_dt.date())
    f15_data = _build_1y_us_rates_vs_stock_fig(sym, spot, hist_df, now_dt.date())
    f16_data = _build_volatility_amplitude_ladder(sym, spot, ann_vol, hist_df, cw_val)

    bundle = compute_14_factors_bundle(sym, yf_snap, [], natal, er_info) if callable(compute_14_factors_bundle) else None
    scores = dict((bundle or {}).get("scores") or {})
    for k in [
        "f1_fund", "f2_macro", "f3_val", "f4_chip", "f5_tech", "f6_wuxing", "f7_season",
        "f8_opt", "f9_news", "f10_er", "f11_peer", "f12_lvl", "f13_vol", "f14_ev",
    ]:
        scores.setdefault(k, 55.0)

    mt = dict((bundle or {}).get("metrics") or {})
    rvol_v = float(yf_snap.get("vol_ratio") or 1.0)
    hi52_v = float(yf_snap.get("hi52") or spot * 1.2)
    lo52_v = float(yf_snap.get("lo52") or spot * 0.8)
    dd_from_hi_pct = ((spot - hi52_v) / hi52_v * 100.0) if hi52_v > 0 else 0.0
    max_pain_px = round((cw_val + pw_val) * 0.5, 2)
    gex_val = round(((cw_val - spot) - (spot - pw_val)) / max(spot, 1.0) * 100.0, 2)
    rel_spread = round(chg_pct - 0.25, 2)
    is_opex_week = 14 <= now_dt.day <= 21

    records = [
        {"idx": 1, "short_title": "基本面", "title": "基本面与市场份额", "score": scores["f1_fund"], "readout": f"营收 {mt.get('rev_growth', yf_snap.get('rev_growth', 0)):+.1f}%", "summary": "基本面监控。"},
        {"idx": 2, "short_title": "宏观", "title": "宏观周期与20年注册周期", "score": scores["f2_macro"], "readout": "利率与九紫拆分", "summary": "宏观监控。"},
        {"idx": 3, "short_title": "财报", "title": "财报记录、估值分位与仓位", "score": scores["f3_val"], "readout": f"PE {yf_snap.get('pe', 22.0):.1f}x", "summary": "财报监控。"},
        {"idx": 4, "short_title": "量价", "title": "量价结构与资金流", "score": scores["f4_chip"], "readout": f"量比 {rvol_v:.2f}x", "summary": "量价监控。"},
        {"idx": 5, "short_title": "衍生品", "title": "衍生品结构（行权价/IV）", "score": scores["f5_tech"], "readout": f"Call ${cw_val:.2f}", "summary": "期权结构。"},
        {"idx": 6, "short_title": "五行", "title": "五行节气匹配", "score": scores["f6_wuxing"], "readout": f"公司屬{p9_meta.get('stock_el','火')}", "summary": "五行监控。"},
        {"idx": 7, "short_title": "季节", "title": "季节规律", "score": scores["f7_season"], "readout": now_dt.strftime("%Y-%m"), "summary": "季节监控。"},
        {"idx": 8, "short_title": "期权墙", "title": "期权多空墙趋势", "score": f8_data["score"], "readout": f"Call ${cw_val:.2f} / Put ${pw_val:.2f}", "summary": f8_data["summary_text"]},
        {"idx": 9, "short_title": "利录", "title": "分红与利录", "score": scores["f9_news"], "readout": "历史/预期", "summary": "分红监控。"},
        {"idx": 10, "short_title": "财报日", "title": "财报周期与事件窗口", "score": scores["f10_er"], "readout": str((p9_meta.get("earn_dates") or ["无近期"])[0]), "summary": "财报窗口。"},
        {"idx": 11, "short_title": "联动", "title": "供应链与同行联动", "score": scores["f11_peer"], "readout": ", ".join(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"])), "summary": "联动监控。"},
        {"idx": 12, "short_title": "价位", "title": "关键价位与52周区间", "score": scores["f12_lvl"], "readout": f"52周 {lo52_v:.1f}~{hi52_v:.1f}", "summary": "价位监控。"},
        {"idx": 13, "short_title": "波动", "title": "波动率与风险预算", "score": scores["f13_vol"], "readout": f"年化 {ann_vol*100:.1f}%", "summary": "波动监控。"},
        {"idx": 14, "short_title": "共振", "title": "多因子综合共振", "score": scores["f14_ev"], "readout": "综合共振", "summary": "共振监控。"},
        {"idx": 15, "short_title": "国家利息", "title": "国家利息与国债利率", "score": f15_data["score"], "readout": f15_data["readout"], "summary": f15_data["summary"]},
        {"idx": 16, "short_title": "波幅梯", "title": "历史波幅分层与三档挂单", "score": f16_data["score"], "readout": f16_data["readout"], "summary": f16_data["summary"]},
        {"idx": 17, "short_title": "Gamma", "title": "Gamma与做市商定位", "score": 64.0 if gex_val >= 0 else 45.0, "readout": f"MaxPain ${max_pain_px:.2f}", "summary": "做市商定位。"},
        {"idx": 18, "short_title": "量能", "title": "成交量结构与VWAP", "score": 65.0 if rvol_v >= 1.1 else 55.0, "readout": f"VWAP ${round((spot + float(yf_snap.get('ma20') or spot)) * 0.5, 2):.2f}", "summary": "量能监控。"},
        {"idx": 19, "short_title": "美元", "title": "美元指数相对强弱", "score": round(float(np.clip(55.0 + rel_spread * 4.0, 25.0, 85.0)), 1), "readout": f"超额 {rel_spread:+.2f}%", "summary": "跨市场强弱。"},
        {"idx": 20, "short_title": "日历", "title": "日历与结算窗口", "score": 48.0 if is_opex_week else 63.0, "readout": "结算周" if is_opex_week else "常规周", "summary": "日历监控。"},
        {"idx": 21, "short_title": "回撤", "title": "仓位与回撤缓冲", "score": round(float(np.clip(55.0 + abs(dd_from_hi_pct) * 0.6, 35.0, 80.0)), 1), "readout": f"距高 {dd_from_hi_pct:.1f}%", "summary": "回撤监控。"},
    ]
    for r in records:
        r["light"] = _score_to_light_label(float(r["score"]))

    _reg_map_live = _load_registry_map_for_factors()
    _payloads_live = _build_factor_payloads_1_to_21(
        sym=sym,
        spot=spot,
        mw_row=mw_row,
        yf_snap=yf_snap,
        er_info=er_info,
        p9_meta=p9_meta,
        reg_entry=_reg_map_live.get(sym.upper(), {}),
        cw_val=cw_val,
        pw_val=pw_val,
        max_pain_px=max_pain_px,
        gex_val=gex_val,
        rvol_v=rvol_v,
        ann_vol=ann_vol,
        hi52_v=hi52_v,
        lo52_v=lo52_v,
        dd_from_hi_pct=dd_from_hi_pct,
        rel_spread=rel_spread,
        is_opex_week=is_opex_week,
        now_dt=now_dt,
    )
    _cache_slot = st.session_state.setdefault("p3_factors_21_cache", {}).setdefault(sym.upper(), {})
    _cache_slot["factors_01_21_slots"] = _payloads_live
    _comp = compute_21_factor_composite(records=records, slots_map=_payloads_live)
    st.session_state.setdefault("p2_factor_summary_by_sym", {})[sym.upper()] = _comp
    _comp = compute_21_factor_composite(records=records, slots_map=_payloads_live)
    st.session_state.setdefault("p2_factor_summary_by_sym", {})[sym.upper()] = _comp

    # 同步把总分 summary 写进 factor_profiles_cache.json，防直接进第 3 页时没数据
    try:
        import json
        from pathlib import Path

        _fp = Path("factor_profiles_cache.json")
        _all_cache = json.loads(_fp.read_text(encoding="utf-8")) if _fp.exists() else {}
        if isinstance(_all_cache, dict):
            _sym_u = sym.upper()
            _entry = dict(_all_cache.get(_sym_u) or {"symbol": _sym_u, "factor_count": 21, "factors": {}})
            _entry["composite"] = _comp
            _all_cache[_sym_u] = _entry
            _fp.write_text(json.dumps(_all_cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
    # 直接按 1-21 按钮切换渲染
    sel_idx = int(st.session_state.get("p2_selected_factor_idx", 1) or 1)
    sel_rec = next((r for r in records if int(r["idx"]) == sel_idx), records[0])
    btn_cols = st.columns(7)
    for idx_i in range(1, 22):
        rec_i = next((r for r in records if int(r["idx"]) == idx_i), {})
        dot = {"绿灯·偏多": "🟢", "黄灯·观望": "🟡", "红灯·偏空": "🔴"}.get(
            str(rec_i.get("light") or ""), "🟡"
        )
        label = f"{dot} {idx_i:02d}"
        with btn_cols[(idx_i - 1) % 7]:
            if st.button(label, key=f"f_btn_{sym}_{idx_i}", use_container_width=True):
                st.session_state["p2_selected_factor_idx"] = idx_i
                st.rerun()

    _render_single_factor_page(sym, sel_idx, sel_rec)
