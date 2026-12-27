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

    if manual_ipo_y:
        ipo_y, ipo_dt_str = int(manual_ipo_y), f"{manual_ipo_y}年"
    elif reg_year is not None:
        ipo_y, ipo_dt_str = reg_year, reg_dt
    else:
        ipo_y, ipo_dt_str = int(hist.index[0].year), f"{hist.index[0].year}年"
        if t_obj is not None:
            try:
                ipo_ts = (t_obj.info or {}).get("firstTradeDateEpochUtc")
                if ipo_ts:
                    ipo_dt = datetime.datetime.fromtimestamp(float(ipo_ts), tz=datetime.timezone.utc).date()
                    ipo_y, ipo_dt_str = ipo_dt.year, str(ipo_dt)
            except Exception:
                pass

    ipo_st = _P9_STEMS[(ipo_y - 4) % 10]
    ipo_br = _P9_BRANCHES[(ipo_y - 4) % 12]
    ipo_zod = _P9_ZODIAC_NAMES[(ipo_y - 4) % 12]
    ipo_el = _P9_STEM_EL[ipo_st]
    bg_desc = f"上市基準 {ipo_dt_str} | 公司年柱【{ipo_st}{ipo_br}・屬{ipo_zod}・先天{ipo_el}】"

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

FACTOR_1_TO_5_SCHEMAS: dict[int, dict[str, Any]] = {
    1: {
        "code": "01/21",
        "title": "基本面与市场份额",
        "subtitle": "公司业务底色、产业链位置与盈利质量（无期权墙）",
        "cols": 3,
        "slots": [
            ("主营业务", "main_business"),
            ("市场定位", "market_positioning"),
            ("上下游公司", "supply_chain"),
            ("公司注册日", "registration_date"),
            ("毛利率 / 净利率", "margins"),
            ("营收增速", "revenue_growth"),
            ("市场占比率", "market_share"),
        ],
    },
    2: {
        "code": "02/21",
        "title": "宏观周期与 20 年注册周期",
        "subtitle": "全部以公司注册日为基准推算周期、干支与坡向（无期权墙）",
        "cols": 3,
        "slots": [
            ("利率 / 通胀背景影响", "macro_impact"),
            ("时代景气度", "era_outlook"),
            ("注册日年柱 / 流年", "reg_pillar"),
            ("个人周期匹配度", "personal_match"),
            ("当期节气提示", "solar_term_tip"),
            ("20 年周期状态（注册日起算）", "cycle_20y"),
            ("走上坡 / 走下坡", "trend_slope"),
        ],
    },
    3: {
        "code": "03/21",
        "title": "财报记录、估值分位与仓位纪律",
        "subtitle": "历史财报表现、事件节点、估值水位与执行规则（无期权墙）",
        "cols": 2,
        "slots": [
            ("过去一年财报记录", "earnings_1y"),
            ("下个财报 / 除息日", "next_events"),
            ("PE / PS 历史分位", "valuation_percentile"),
            ("仓位与分批规则", "position_rules"),
        ],
    },
    4: {
        "code": "04/21",
        "title": "量价结构、资金流与拥挤度",
        "subtitle": "趋势框架、相对强弱、回撤控制与市场参与度（无期权墙）",
        "cols": 3,
        "slots": [
            ("均线 / 高低点", "ma_and_extremes"),
            ("相对强弱", "relative_strength"),
            ("最大回撤", "max_drawdown"),
            ("成交额 / 资金净流", "turnover_and_flows"),
            ("行业强弱", "sector_strength"),
            ("拥挤度", "crowding"),
        ],
    },
    5: {
        "code": "05/21",
        "title": "衍生品结构（期权墙 / IV 曲面 / 到期日）",
        "subtitle": "仅在第 5 因子展示期权墙、行权价分布、IV 曲面与到期日结构",
        "cols": 2,
        "slots": [
            ("期权墙（Call / Put Wall）", "option_walls"),
            ("行权价分布", "strike_distribution"),
            ("IV 曲面", "iv_surface"),
            ("到期日结构", "expiry_structure"),
        ],
    },
}


def _parse_registration_date(val: Any) -> datetime.date | None:
    if isinstance(val, datetime.datetime):
        return val.date()
    if isinstance(val, datetime.date):
        return val
    if not val:
        return None
    try:
        return datetime.datetime.strptime(str(val).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _calc_registration_pillar(reg_date: datetime.date | None) -> str:
    if not reg_date:
        return "待录入公司注册日"
    idx = (reg_date.year - 4) % 60
    return f"{_STEMS[idx % 10]}{_BRANCHES[idx % 12]}・{_ZODIACS[idx % 12]}"


def _calc_20y_from_registration(reg_date: datetime.date | None, today_ref: datetime.date | None = None) -> str:
    if not reg_date:
        return "待录入公司注册日"
    ref = today_ref or datetime.date.today()
    years = ref.year - reg_date.year - ((ref.month, ref.day) < (reg_date.month, reg_date.day))
    years = max(0, years)
    if years < 20:
        return f"注册 {reg_date.isoformat()} · 第 {years + 1}/20 年（剩余 {20 - years} 年）"
    return f"注册 {reg_date.isoformat()} · 已满 {years} 年（超出首轮 20 年）"


def _format_slot_value(value: Any) -> str:
    if value is None or value == "":
        return "待接入数据源"
    if isinstance(value, (list, tuple)):
        items = [str(x).strip() for x in value if x not in (None, "")]
        return "；".join(items) if items else "待接入数据源"
    if isinstance(value, dict):
        items = [f"{k}: {v}" for k, v in value.items() if v not in (None, "")]
        return " | ".join(items) if items else "待接入数据源"
    return str(value)


def _format_section_score_10(val: Any) -> str:
    if val is None or val == "":
        return "—/10"
    try:
        num = max(0.0, min(10.0, float(val)))
        return f"{num:.1f}/10"
    except (TypeError, ValueError):
        return f"{val}/10"


def _render_single_factor_page(
    factor_idx: int,
    ticker: str,
    registry_entry: dict[str, Any] | None = None,
    factor_payload: dict[str, Any] | None = None,
    status_badge: str = "骨架待填数",
    score_10: float | int | None = None,
) -> None:
    schema = FACTOR_1_TO_5_SCHEMAS[factor_idx]
    reg = registry_entry or {}
    payload = dict(factor_payload or {})
    reg_date = _parse_registration_date(
        reg.get("registration_date") or payload.get("registration_date")
    )

    if factor_idx == 1 and not payload.get("registration_date"):
        payload["registration_date"] = (
            reg_date.isoformat() if reg_date else "待录入公司注册日"
        )
    if factor_idx == 2:
        if not payload.get("reg_pillar"):
            payload["reg_pillar"] = _calc_registration_pillar(reg_date)
        if not payload.get("cycle_20y"):
            payload["cycle_20y"] = _calc_20y_from_registration(reg_date)

    raw_score = (
        score_10
        if score_10 is not None
        else payload.get("score_10", payload.get("section_score_10"))
    )
    score_badge = _format_section_score_10(raw_score)

    slots: list[tuple[str, str]] = schema["slots"]
    filled = sum(1 for _, key in slots if payload.get(key) not in (None, "", [], {}))

    with st.container(border=True):
        h_left, h_right = st.columns([4.2, 1.0], vertical_alignment="center")
        with h_left:
            st.markdown(
                f"<div style='display:flex; align-items:center; gap:12px; flex-wrap:wrap;'>"
                f"<span style='font-size:22px; font-weight:700; color:#f8fafc;'>"
                f"[{schema['code']}] {schema['title']} — "
                f"<code style='font-size:16px; padding:2px 6px; border-radius:6px;'>{ticker}</code>"
                f"</span>"
                f"<span style='font-size:14px; font-weight:700; color:#38bdf8; "
                f"background:#0f172a; border:1px solid #38bdf8; "
                f"padding:3px 10px; border-radius:999px;'>"
                f"评分 {score_badge}"
                f"</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
            st.caption(schema["subtitle"])
        with h_right:
            st.caption(f"状态：{status_badge}")
            st.caption(f"槽位：{filled}/{len(slots)}")

        col_count = schema["cols"]
        for row_start in range(0, len(slots), col_count):
            row_slots = slots[row_start : row_start + col_count]
            cols = st.columns(col_count, border=True)
            for col, (label, key) in zip(cols, row_slots):
                with col:
                    st.markdown(f"**{label}**")
                    st.write(_format_slot_value(payload.get(key)))

        with st.expander("预留数据源绑定槽位（后续接接口用）", expanded=False):
            st.json(
                {
                    "ticker": ticker,
                    "factor_idx": factor_idx,
                    "section_score_10": raw_score,
                    "registration_date_source": "company_registry.json -> registration_date",
                    "slot_keys": [key for _, key in slots],
                }
            )


def render_factors_1_to_5_pages(
    ticker: str,
    registry_map: dict[str, dict[str, Any]] | None = None,
    payloads_by_factor: dict[int, dict[str, Any]] | None = None,
    mode: str = "tabs",
) -> None:
    sym = ticker.upper()
    reg_entry = (registry_map or {}).get(sym, {})
    payloads = payloads_by_factor or {}

    if mode == "stack":
        for idx in range(1, 6):
            _render_single_factor_page(idx, sym, reg_entry, payloads.get(idx))
        return

    tab_labels = [
        f"{FACTOR_1_TO_5_SCHEMAS[i]['code']} {FACTOR_1_TO_5_SCHEMAS[i]['title']}"
        for i in range(1, 6)
    ]
    tabs = st.tabs(tab_labels)
    for idx, tab in enumerate(tabs, start=1):
        with tab:
            _render_single_factor_page(idx, sym, reg_entry, payloads.get(idx))
def _load_registry_map_for_factors() -> dict[str, dict[str, Any]]:
    if not os.path.exists(_REGISTRY_FILE):
        return {}
    try:
        with open(_REGISTRY_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return {}
        return {str(k).upper(): v for k, v in raw.items() if isinstance(v, dict)}
    except Exception:
        return {}


FACTOR_6_TO_21_SCHEMAS: dict[int, dict[str, Any]] = {
    # 06-11: 衍生品与波动率深挖
    6: {
        "code": "06/21",
        "group": "06-11 衍生品与波动率",
        "title": "IV 期限结构与偏度",
        "subtitle": "近月/次月 IV 差、25D Skew、事件溢价与对冲成本",
        "slots": [
            ("term_structure", "近月 vs 次月 IV", "待接入数据源"),
            ("skew_25d", "25D Skew 偏度", "待接入数据源"),
            ("event_iv_prem", "财报/事件 IV 溢价", "待接入数据源"),
            ("iv_regime_pct", "IV 分位与对冲成本", "待接入数据源"),
        ],
    },
    7: {
        "code": "07/21",
        "group": "06-11 衍生品与波动率",
        "title": "Gamma 敞口与翻转位",
        "subtitle": "净 Gamma 方向、Zero Gamma 价位与做市商对冲路径",
        "slots": [
            ("gamma_regime", "净 Gamma 方向", "待接入数据源"),
            ("zero_gamma", "Zero Gamma 翻转位", "待接入数据源"),
            ("intraday_amp", "日内放大系数", "待接入数据源"),
            ("cliff_level", "断崖风险与磁吸位", "待接入数据源"),
        ],
    },
    8: {
        "code": "08/21",
        "group": "06-11 衍生品与波动率",
        "title": "未平仓合约与快照变化",
        "subtitle": "Call/Put OI 净变动、墙体迁移与主力行权价集中度",
        "slots": [
            ("oi_delta", "Call/Put OI 净变动", "待接入数据源"),
            ("wall_shift", "墙体迁移方向", "待接入数据源"),
            ("strike_conc", "主力行权价集中度", "待接入数据源"),
            ("unusual_oi", "异常大单标记", "待接入数据源"),
        ],
    },
    9: {
        "code": "09/21",
        "group": "06-11 衍生品与波动率",
        "title": "成交量/持仓比与活跃度",
        "subtitle": "Vol/OI 比率、主买主卖占比、末日期权与流动性深度",
        "slots": [
            ("vol_oi_ratio", "Vol/OI 比率", "待接入数据源"),
            ("aggressor_flow", "主动买卖盘占比", "待接入数据源"),
            ("zero_dte_share", "末日期权占比", "待接入数据源"),
            ("depth_score", "流动性深度", "待接入数据源"),
        ],
    },
    10: {
        "code": "10/21",
        "group": "06-11 衍生品与波动率",
        "title": "Max Pain 与结算引力",
        "subtitle": "Max Pain 价位、现价偏离幅度与结算日历史表现",
        "slots": [
            ("max_pain_px", "Max Pain 价位", "待接入数据源"),
            ("spot_dist_pct", "现价偏离幅度", "待接入数据源"),
            ("expiry_hist", "结算日历史表现", "待接入数据源"),
            ("roll_pressure", "展期压力", "待接入数据源"),
        ],
    },
    11: {
        "code": "11/21",
        "group": "06-11 衍生品与波动率",
        "title": "期权情绪与 PCR 结构",
        "subtitle": "Volume/OI PCR、极端恐慌贪婪标记与反转确认",
        "slots": [
            ("vol_pcr", "Volume PCR", "待接入数据源"),
            ("oi_pcr", "OI PCR", "待接入数据源"),
            ("sentiment_tag", "情绪极值标记", "待接入数据源"),
            ("reversal_cond", "反转确认条件", "待接入数据源"),
        ],
    },
    # 12-16: 技术面与动量结构
    12: {
        "code": "12/21",
        "group": "12-16 技术面与动量",
        "title": "多周期趋势与均线排列",
        "subtitle": "日/周线均线排列、动态支撑阻力与结构破坏点",
        "slots": [
            ("ma_alignment", "短/中/长均线排列", "待接入数据源"),
            ("weekly_trend", "周线趋势方向", "待接入数据源"),
            ("sr_levels", "支撑 / 阻力位", "待接入数据源"),
            ("invalidation_px", "结构破坏点", "待接入数据源"),
        ],
    },
    13: {
        "code": "13/21",
        "group": "12-16 技术面与动量",
        "title": "动量指标与背离监测",
        "subtitle": "RSI 状态/背离、MACD 柱状动能与假突破过滤",
        "slots": [
            ("rsi_state", "RSI 状态与背离", "待接入数据源"),
            ("macd_momentum", "MACD 动能", "待接入数据源"),
            ("inflection_tag", "加速/减速拐点", "待接入数据源"),
            ("fakeout_filter", "假突破过滤", "待接入数据源"),
        ],
    },
    14: {
        "code": "14/21",
        "group": "12-16 技术面与动量",
        "title": "波动通道与 ATR 仓位尺",
        "subtitle": "ATR(14) 绝对值与占比、通道位置与分批步长",
        "slots": [
            ("atr_abs_pct", "ATR(14) 与占比", "待接入数据源"),
            ("channel_pos", "布林/通道位置", "待接入数据源"),
            ("step_sizing", "建议分批步长", "待接入数据源"),
            ("gap_risk", "跳空风险提示", "待接入数据源"),
        ],
    },
    15: {
        "code": "15/21",
        "group": "12-16 技术面与动量",
        "title": "成交量确认与突破质量",
        "subtitle": "量能相对均量、OBV/资金累积与尾盘承接力度",
        "slots": [
            ("rel_volume", "量能相对均量", "待接入数据源"),
            ("obv_flow", "OBV / 资金累积", "待接入数据源"),
            ("breakout_q", "突破有效性", "待接入数据源"),
            ("close_absorb", "尾盘承接力度", "待接入数据源"),
        ],
    },
    16: {
        "code": "16/21",
        "group": "12-16 技术面与动量",
        "title": "关键价位与分批挂单映射",
        "subtitle": "ATR(14) 与期权墙自动映射：承接区、止盈区、底仓与盘前盘后",
        "slots": [
            ("buy_tiers_text", "三档/多档承接区", "待计算"),
            ("tp_tiers_text", "分批止盈区", "待计算"),
            ("core_keep_text", "核心仓保留比例", "待计算"),
            ("ext_liq_text", "盘前盘后流动性提示", "待计算"),
        ],
    },
    # 17-21: 情绪、宏观与命盘共振
    17: {
        "code": "17/21",
        "group": "17-21 情绪、宏观与命盘",
        "title": "机构持仓与股东变化",
        "subtitle": "机构增减持倾向、内部人线索、ETF 权重与筹码集中度",
        "slots": [
            ("inst_flow", "机构增减持倾向", "待接入数据源"),
            ("insider_clue", "内部人交易线索", "待接入数据源"),
            ("etf_weight", "ETF 被动权重变化", "待接入数据源"),
            ("chip_conc", "筹码集中度评价", "待接入数据源"),
        ],
    },
    18: {
        "code": "18/21",
        "group": "17-21 情绪、宏观与命盘",
        "title": "舆情热度与预期差",
        "subtitle": "新闻/社交情绪、预期差方向、催化剂日历与噪音过滤",
        "slots": [
            ("news_sentiment", "舆情热度与情绪", "待接入数据源"),
            ("expect_gap", "预期差方向", "待接入数据源"),
            ("catalyst_cal", "催化剂日历", "待接入数据源"),
            ("noise_filter", "噪音过滤提示", "待接入数据源"),
        ],
    },
    19: {
        "code": "19/21",
        "group": "17-21 情绪、宏观与命盘",
        "title": "跨资产与供应链联动",
        "subtitle": "利率/汇率敏感度、同行龙头联动与上下游传导滞后",
        "slots": [
            ("rates_fx_sens", "利率/汇率敏感度", "待接入数据源"),
            ("peer_leader", "同行龙头联动", "待接入数据源"),
            ("supply_lag", "上下游传导滞后", "待接入数据源"),
            ("risk_off_sig", "避险切换信号", "待接入数据源"),
        ],
    },
    20: {
        "code": "20/21",
        "group": "17-21 情绪、宏观与命盘",
        "title": "九紫离火与宏观底色",
        "subtitle": "离火运行业契合度、大周期顺逆风与估值容忍度",
        "slots": [
            ("lihuo_fit", "离火运行业契合度", "待接入数据源"),
            ("macro_wind", "大周期顺逆风", "待接入数据源"),
            ("val_tol", "估值容忍度变化", "待接入数据源"),
            ("stage_focus", "阶段观察重点", "待接入数据源"),
        ],
    },
    21: {
        "code": "21/21",
        "group": "17-21 情绪、宏观与命盘",
        "title": "个股干支与个人命盘共振",
        "subtitle": "各股独立干支/注册日基准、个人匹配度与重点窗口",
        "slots": [
            ("entity_ganzhi", "个股干支/注册日基准", "待接入数据源"),
            ("personal_match", "个人匹配度结论", "待接入数据源"),
            ("window_alert", "重点窗口提示", "待接入数据源"),
            ("exec_summary", "综合执行结论", "待接入数据源"),
        ],
    },
}


def _pct_from_spot(price: float, spot: float) -> float:
    return round(((price - spot) / spot) * 100.0, 2) if spot > 0 else 0.0


def build_factor_16_plan(
    spot: float,
    atr_14: float | None = None,
    put_wall: float | None = None,
    call_wall: float | None = None,
    max_pain: float | None = None,
    gamma_regime: str = "neutral",
    currency: str = "$",
    spread_pct: float | None = None,
    ext_vol_ratio: float | None = None,
) -> dict[str, Any]:
    spot = float(spot or 0.0)
    if spot <= 0:
        return {"ready": False, "reason": "缺少有效现价"}

    atr = float(atr_14) if (atr_14 and atr_14 > 0) else spot * 0.025
    atr_pct = (atr / spot) * 100.0

    if atr_pct >= 5.0:
        allocs = (20.0, 35.0, 45.0)
        base_keep = 18.0
    elif atr_pct <= 2.0:
        allocs = (35.0, 40.0, 25.0)
        base_keep = 32.0
    else:
        allocs = (30.0, 40.0, 30.0)
        base_keep = 25.0

    if gamma_regime == "positive":
        base_keep = min(40.0, base_keep + 5.0)
    elif gamma_regime == "negative":
        base_keep = max(15.0, base_keep - 5.0)

    l1_base = spot - 1.0 * atr
    if max_pain and 0 < float(max_pain) < spot:
        l1 = 0.6 * l1_base + 0.4 * float(max_pain)
    else:
        l1 = l1_base

    l2 = spot - 2.2 * atr
    if put_wall and 0 < float(put_wall) < spot:
        l2 = 0.5 * l2 + 0.5 * max(float(put_wall), spot - 3.2 * atr)

    l3 = spot - 3.6 * atr
    if put_wall and 0 < float(put_wall) < spot:
        pw = float(put_wall)
        l3 = min(pw * 1.01, l2 * 0.96) if l2 > pw else pw

    # 防倒挂排序
    buy_px = sorted([p for p in (l1, l2, l3) if p > 0], reverse=True)
    while len(buy_px) < 3:
        last_p = buy_px[-1] if buy_px else spot * 0.9
        buy_px.append(last_p * 0.95)

    buy_tiers = [
        {"tier": "L1", "price": round(buy_px[0], 2), "pct": _pct_from_spot(buy_px[0], spot), "alloc_pct": allocs[0], "src": "ATR/MaxPain"},
        {"tier": "L2", "price": round(buy_px[1], 2), "pct": _pct_from_spot(buy_px[1], spot), "alloc_pct": allocs[1], "src": "ATR/PutWall"},
        {"tier": "L3", "price": round(buy_px[2], 2), "pct": _pct_from_spot(buy_px[2], spot), "alloc_pct": allocs[2], "src": "PutWall" if put_wall else "ATR兜底"},
    ]

    t1 = spot + 1.5 * atr
    t2 = spot + 3.0 * atr
    if call_wall and float(call_wall) > spot:
        cw = float(call_wall)
        if cw > t1 * 1.03:
            t2 = min(t2, cw * 0.98)
    t3 = float(call_wall) if (call_wall and float(call_wall) > t2) else (spot + 4.8 * atr)

    tp_px = sorted([t1, t2, t3])
    tp_tiers = [
        {"tier": "T1", "price": round(tp_px[0], 2), "pct": _pct_from_spot(tp_px[0], spot), "trim_pct": 20.0, "src": "ATR(14)"},
        {"tier": "T2", "price": round(tp_px[1], 2), "pct": _pct_from_spot(tp_px[1], spot), "trim_pct": 30.0, "src": "ATR/CallWall"},
        {"tier": "T3", "price": round(tp_px[2], 2), "pct": _pct_from_spot(tp_px[2], spot), "trim_pct": 20.0, "src": "CallWall" if (call_wall and float(call_wall) > t2) else "ATR延伸"},
    ]

    if spread_pct is not None and ext_vol_ratio is not None:
        if spread_pct > 0.6 or ext_vol_ratio < 0.03:
            liq_hint = f"流动性偏薄（点差 {spread_pct:.2f}%）：仅限价单，暂停追单"
        else:
            liq_hint = f"盘前盘后可分批限价（点差 {spread_pct:.2f}%），控制单笔尺寸"
    else:
        liq_hint = "待接入盘口；默认仅限价（Outside RTH），点差 >0.5% 或量能极低时降半"

    return {
        "ready": True,
        "currency": currency,
        "atr_pct": round(atr_pct, 2),
        "has_options_wall": bool(put_wall or call_wall or max_pain),
        "buy_tiers": buy_tiers,
        "tp_tiers": tp_tiers,
        "core_keep_pct": round(base_keep, 1),
        "liq_hint": liq_hint,
    }


def _factor_16_slots_from_plan(plan: dict[str, Any]) -> dict[str, str]:
    if not plan.get("ready"):
        return {}
    cur = plan.get("currency", "$")
    buy_txt = " · ".join(
        f"{t['tier']} {cur}{t['price']:.2f} ({t['pct']:+.1f}%, {t['alloc_pct']:.0f}%)"
        for t in plan["buy_tiers"]
    )
    tp_txt = " · ".join(
        f"{t['tier']} {cur}{t['price']:.2f} ({t['pct']:+.1f}%, 减{t['trim_pct']:.0f}%)"
        for t in plan["tp_tiers"]
    )
    anchor_txt = "ATR+期权墙" if plan.get("has_options_wall") else "纯ATR通道"
    return {
        "buy_tiers_text": buy_txt,
        "tp_tiers_text": tp_txt,
        "core_keep_text": f"保留 {plan['core_keep_pct']:.1f}% 底仓（ATR {plan['atr_pct']:.2f}% · {anchor_txt}）",
        "ext_liq_text": plan["liq_hint"],
    }


def render_factors_6_to_21_panel(
    symbol: str,
    cache_entry: dict[str, Any] | None = None,
    spot: float | None = None,
    atr_14: float | None = None,
    put_wall: float | None = None,
    call_wall: float | None = None,
    max_pain: float | None = None,
    gamma_regime: str = "neutral",
    currency: str = "$",
    records: list[dict[str, Any]] | None = None,
) -> None:
    entry = cache_entry if isinstance(cache_entry, dict) else {}
    score_map: dict[int, float] = {}
    for rec in (records or []):
        if isinstance(rec, dict) and rec.get("factor_id") is not None and rec.get("score") is not None:
            try:
                score_map[int(rec["factor_id"])] = float(rec["score"])
            except (TypeError, ValueError):
                pass

    groups = [
        ("06–11 衍生品", [6, 7, 8, 9, 10, 11]),
        ("12–16 技术面", [12, 13, 14, 15, 16]),
        ("17–21 宏观命盘", [17, 18, 19, 20, 21]),
    ]

    g_key = f"p14_6_21_group_{symbol}"
    g_idx = int(st.session_state.get(g_key, 0))
    if not (0 <= g_idx < len(groups)):
        g_idx = 0

    g_cols = st.columns(len(groups), gap="small")
    for gi, (g_label, g_ids) in enumerate(groups):
        with g_cols[gi]:
            if st.button(
                g_label,
                key=f"p14_6_21_gbtn_{symbol}_{gi}",
                type="primary" if gi == g_idx else "secondary",
                use_container_width=True,
            ):
                st.session_state[g_key] = gi
                st.session_state[f"p14_6_21_factor_{symbol}"] = g_ids[0]
                st.rerun()

    cur_ids = groups[g_idx][1]
    f_key = f"p14_6_21_factor_{symbol}"
    active_id = int(st.session_state.get(f_key, cur_ids[0]))
    if active_id not in cur_ids:
        active_id = cur_ids[0]

    f_cols = st.columns(len(cur_ids), gap="small")
    for fi, fid in enumerate(cur_ids):
        schema = FACTOR_6_TO_21_SCHEMAS[fid]
        with f_cols[fi]:
            if st.button(
                f"{schema['code']} {schema['title']}",
                key=f"p14_6_21_fbtn_{symbol}_{fid}",
                type="primary" if fid == active_id else "secondary",
                use_container_width=True,
            ):
                st.session_state[f_key] = fid
                st.rerun()

    schema = FACTOR_6_TO_21_SCHEMAS[active_id]
    raw_slots = entry.get(f"factor_{active_id:02d}_slots")
    slots_val = dict(raw_slots) if isinstance(raw_slots, dict) else {}

    if active_id == 16 and spot:
        plan_16 = build_factor_16_plan(
            spot=spot,
            atr_14=atr_14,
            put_wall=put_wall,
            call_wall=call_wall,
            max_pain=max_pain,
            gamma_regime=gamma_regime,
            currency=currency,
        )
        auto_16 = _factor_16_slots_from_plan(plan_16)
        for k, v in auto_16.items():
            slots_val.setdefault(k, v)

    rating_txt = f"{score_map[active_id] / 10.0:.1f}/10" if active_id in score_map else "—/10"
    st.markdown(
        f"<div style='background:#07193d;border:1px solid #334155;border-radius:10px;"
        f"padding:12px 16px;margin:8px 0 10px 0;'>"
        f"<div style='font-size:18px;font-weight:800;color:#f8fafc;'>"
        f"[{schema['code']}] {schema['title']} — "
        f"<span style='background:#0f172a;padding:2px 8px;border-radius:6px;border:1px solid #38bdf8;'>{symbol}</span> "
        f"<span style='font-size:13px;padding:2px 8px;border-radius:999px;background:#0c4a6e;color:#e0f2fe;'>评分 {rating_txt}</span>"
        f"</div>"
        f"<div style='color:#94a3b8;font-size:13px;margin-top:4px;'>{schema['subtitle']}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    slot_defs = schema["slots"]
    for row_start in range(0, len(slot_defs), 2):
        row_cols = st.columns(2, gap="medium")
        for col_i in range(2):
            if row_start + col_i >= len(slot_defs):
                continue
            s_key, s_title, s_default = slot_defs[row_start + col_i]
            s_val = slots_val.get(s_key, s_default)
            with row_cols[col_i]:
                st.markdown(
                    f"<div style='background:#0b1220;border:1px solid #334155;border-radius:10px;"
                    f"padding:12px 14px;margin-bottom:10px;min-height:84px;'>"
                    f"<div style='font-weight:700;color:#f8fafc;margin-bottom:6px;'>{s_title}</div>"
                    f"<div style='color:#cbd5e1;font-size:14px;'>{s_val}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
def _render_21_factors_summary_page(symbol: str, records: list[dict]) -> None:
    st.markdown(
        f"<div style='background:#07193d; border:1px solid #38bdf8; border-radius:8px; "
        f"padding:10px 14px; margin:14px 0 8px 0; font-size:19px; font-weight:800; color:#f8fafc;'>"
        f"📋 统计21个因素的结果 — {symbol}（全量统一汇总图表与明细）</div>",
        unsafe_allow_html=True,
    )
    _reg_map = _load_registry_map_for_factors()
    _cache_entry = (
        st.session_state.get("p3_factors_21_cache", {})
        .get(symbol.upper(), {})
    )
    _active_key = f"p14_factor_1_5_active_{symbol}"
    active_idx = int(st.session_state.get(_active_key, 1))
    if active_idx not in FACTOR_1_TO_5_SCHEMAS:
        active_idx = 1

    btn_cols = st.columns(5, gap="small")
    for idx in range(1, 6):
        schema = FACTOR_1_TO_5_SCHEMAS[idx]
        label = f"{schema['code']} {schema['title']}"
        btn_type = "primary" if idx == active_idx else "secondary"
        with btn_cols[idx - 1]:
            if st.button(label, key=f"p14_btn_{symbol}_{idx}", type=btn_type, use_container_width=True):
                st.session_state[_active_key] = idx
                active_idx = idx
    _cache_entry = (
        st.session_state.get("p3_factors_21_cache", {})
        .get(symbol.upper(), {})
    )
    slots_raw = _cache_entry.get("factors_01_05_slots") if isinstance(_cache_entry, dict) else None
    _payloads_1_5 = slots_raw if isinstance(slots_raw, dict) else {}
    _render_single_factor_page(
        active_idx,
        symbol,
        _reg_map.get(symbol.upper(), {}),
        _payloads_1_5.get(active_idx),
    )
    scores = [
    float(r.get("score"))
    for r in (records or [])
    if isinstance(r, dict) and r.get("score") is not None
    ]
    mean_21 = (sum(scores) / len(scores)) if scores else 50.0
    mean_21 = (sum(scores) / len(scores)) if scores else 50.0
    green_cnt = sum(1 for s in scores if s >= 62.0)
    red_cnt = sum(1 for s in scores if s < 46.0)
    entry = st.session_state.setdefault("p3_factors_21_cache", {}).setdefault(symbol.upper(), {})
    entry["factors_01_05_slots"] = _payloads_1_5
    entry.update({
        "score_21": mean_21,
        "bias_21": max(-1.0, min(1.0, (mean_21 - 54.0) / 18.0)),
        "net_signal": (green_cnt - red_cnt) / 21.0,
    })
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("21因子均分", f"{(sum(scores) / len(scores)) if scores else 0.0:.1f}")
    k2.metric("绿灯偏多", f"{sum(1 for s in scores if s >= 62.0)} / 21")
    k3.metric("黄灯观望", f"{sum(1 for s in scores if 46.0 <= s < 62.0)} / 21")
    k4.metric("红灯防守", f"{sum(1 for s in scores if s < 46.0)} / 21")
    render_factors_6_to_21_panel(
        symbol=symbol,
        cache_entry=entry,
        spot=globals().get("spot"),
        records=records,
    )
    labels = [f"{r['idx']:02d}·{r['short_title']}" for r in records]
    colors = ["#22c55e" if s >= 62.0 else ("#facc15" if s >= 46.0 else "#ef4444") for s in scores]
    fig_sum = go.Figure(go.Bar(x=labels, y=scores, marker_color=colors, text=[f"{s:.1f}" for s in scores], textposition="outside"))
    fig_sum.add_hline(y=62.0, line_dash="dash", line_color="#22c55e", annotation_text="绿灯线 62")
    fig_sum.add_hline(y=46.0, line_dash="dot", line_color="#ef4444", annotation_text="红灯线 46")
    fig_sum.update_layout(
        template="plotly_dark", paper_bgcolor="#07193d", plot_bgcolor="#091d42", height=420,
        margin=dict(l=20, r=20, t=30, b=95), yaxis=dict(range=[0, 108], gridcolor="#1e3a8a"),
        xaxis=dict(tickangle=-35, tickfont=dict(size=12, color="#e2e8f0")),
    )
    st.plotly_chart(fig_sum, use_container_width=True, key=f"p2_21_summary_chart_{symbol}")

    df_sum = pd.DataFrame([
        {"序号": f"{r['idx']:02d}", "因素标目": r["title"], "得分": round(float(r["score"]), 1), "灯号结果": r["light"], "核心读取": r["readout"], "操盘结论": r["summary"]}
        for r in records
    ])
    st.dataframe(df_sum, use_container_width=True, hide_index=True)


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
    x_labels = [f"{d.strftime('%Y/%m')}<br>({'本月' if off == 0 else f'{off:+d}月'})" for d, off in zip(month_dates, offsets)]
    cw_series = [round(cw_val * (1.0 + 0.01 * (i - 2)), 2) for i in range(6)]
    pw_series = [round(pw_val * (1.0 + 0.008 * (i - 2)), 2) for i in range(6)]
    mid_walls = [(c + p) * 0.5 for c, p in zip(cw_series, pw_series)]
    opt_index_vals = np.clip(np.round([50.0 + ((m_px - spot) / max(spot, 1.0)) * 220.0 + (i - 2) * 2.5 for i, m_px in enumerate(mid_walls)], 1), 15.0, 95.0)
    delta_trend = float(np.mean(opt_index_vals[3:]) - np.mean(opt_index_vals[:3]))
    is_rising = delta_trend >= 0
    trend_label = "期权数据走高" if is_rising else "期权走低"

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=x_labels, y=opt_index_vals, mode="lines+markers", name="期权指数", line=dict(color="#4ade80" if is_rising else "#f87171", width=3.0)), secondary_y=False)
    fig.add_trace(go.Scatter(x=x_labels, y=cw_series, mode="lines+markers", name="Call 墙", line=dict(color="#38bdf8", dash="dash")), secondary_y=True)
    fig.add_trace(go.Scatter(x=x_labels, y=pw_series, mode="lines+markers", name="Put 墙", line=dict(color="#f59e0b", dash="dot")), secondary_y=True)
    score = round(float(np.clip(50.0 + delta_trend * 2.5, 15.0, 95.0)), 1)
    banner_html = f"<div style='background:#07193d;border:1px solid #38bdf8;color:#e2e8f0;padding:8px 12px;border-radius:6px;margin-bottom:8px;'>{trend_label} · {symbol} · Call ${cw_series[2]:.2f} / Put ${pw_series[2]:.2f}</div>"
    return {"fig": fig, "score": score, "trend_label": trend_label, "is_rising": is_rising, "delta_trend": round(delta_trend, 2), "cur_val": float(opt_index_vals[2]), "future_3m_avg": round(float(np.mean(opt_index_vals[3:])), 1), "call_wall": cw_series[2], "put_wall": pw_series[2], "summary_text": f"{trend_label}，Call ${cw_series[2]:.2f} / Put ${pw_series[2]:.2f}。", "banner_html": banner_html}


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
    levels = {"moderate_dn_pct": -moderate_dn, "large_dn_pct": -large_dn, "black_swan_dn_pct": -black_swan_dn, "opt_breakout_up_pct": opt_up}
    right_html = f"<div style='background:#07193d;border:1px solid #1e3a8a;border-radius:8px;padding:12px;color:#e2e8f0;'>中度 -{moderate_dn:.2f}%<br>大幅 -{large_dn:.2f}%<br>黑天鹅 -{black_swan_dn:.2f}%<br>冲破 +{opt_up:.2f}%</div>"
    return {"fig": fig, "right_panel_html": right_html, "payload_18w_levels": levels, "readout": f"中度 -{moderate_dn:.2f}% / 大幅 -{large_dn:.2f}%", "summary": "波动幅度分层参考。", "score": 60.0}


def _sync_18w_window_payload_for_p3(
    symbol: str,
    spot: float,
    bundle: dict,
    er_info: dict,
    f8_data: dict,
    cols_data: list[dict],
    vol_ladder_levels: dict,
    wuxing_monthly: dict[str, float] | None = None,
) -> None:
    payload_store = dict(st.session_state.get("p2_to_p3_18w_payload") or {})
    wx_map = dict(wuxing_monthly or get_cached_wuxing_monthly(symbol))
    payload_store[symbol] = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol": symbol,
        "spot": spot,
        "vol_amplitude_levels": vol_ladder_levels,
        "wuxing_monthly": wx_map,
    }
    st.session_state.p2_to_p3_18w_payload = payload_store


def _render_single_factor_card(idx_num: int, title: str, score: float, symbol: str, stock_name: str, spot: float, prev: float, fig: go.Figure, summary_text: str, readout_text: str, chart_key: str, extra_html: str = "", right_side_html: str = "") -> None:
    fig.update_layout(template="plotly_dark", paper_bgcolor="#07193d", plot_bgcolor="#091d42", height=380, margin=dict(l=18, r=18, t=28, b=36))
    st.markdown(f"**[{idx_num:02d}/21] {title}** — `{_score_to_light_label(score)}` ({score:.1f}分) | {readout_text}")
    if extra_html:
        st.markdown(extra_html, unsafe_allow_html=True)
    if right_side_html:
        c1, c2 = st.columns([3.4, 1.6])
        with c1:
            st.plotly_chart(fig, use_container_width=True, key=chart_key)
        with c2:
            st.markdown(right_side_html, unsafe_allow_html=True)
    else:
        st.plotly_chart(fig, use_container_width=True, key=chart_key)
    st.caption(f"📌 {summary_text}")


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

    # 1. 新替换的双轨五行走势（红线公司 × 绿线个人 + 12节气竖线 + 财报日）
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
    for k in ["f1_fund", "f2_macro", "f3_val", "f4_chip", "f5_tech", "f6_wuxing", "f7_season", "f8_opt", "f9_news", "f10_er", "f11_peer", "f12_lvl", "f13_vol", "f14_ev"]:
        scores.setdefault(k, 55.0)

    mt = dict((bundle or {}).get("metrics") or {})
    stock_name = str(mw_row.get("name") or mw_row.get("company_name") or yf_snap.get("name") or sym)
    rvol_v = float(yf_snap.get("vol_ratio") or 1.0)
    hi52_v = float(yf_snap.get("hi52") or spot * 1.2)
    lo52_v = float(yf_snap.get("lo52") or spot * 0.8)
    dd_from_hi_pct = ((spot - hi52_v) / hi52_v * 100.0) if hi52_v > 0 else 0.0
    max_pain_px = round((cw_val + pw_val) * 0.5, 2)
    gex_val = round(((cw_val - spot) - (spot - pw_val)) / max(spot, 1.0) * 100.0, 2)
    vwap_est = round((spot + float(yf_snap.get("ma20") or spot)) * 0.5, 2)
    rel_spread = round(chg_pct - 0.25, 2)
    is_opex_week = 14 <= now_dt.day <= 21

    records = [
        {"idx": 1, "short_title": "基本面", "title": "基本面因子", "score": scores["f1_fund"], "readout": f"营收 {mt.get('rev_growth', yf_snap.get('rev_growth', 0)):+.1f}%", "summary": "基本面监控。"},
        {"idx": 2, "short_title": "宏观", "title": "宏观环境因子", "score": scores["f2_macro"], "readout": "九紫离火运", "summary": "宏观监控。"},
        {"idx": 3, "short_title": "估值", "title": "估值因子", "score": scores["f3_val"], "readout": f"PE {yf_snap.get('pe', 22.0):.1f}x", "summary": "估值监控。"},
        {"idx": 4, "short_title": "筹码", "title": "筹码与资金因子", "score": scores["f4_chip"], "readout": f"量比 {rvol_v:.2f}x", "summary": "筹码监控。"},
        {"idx": 5, "short_title": "技术", "title": "技术面因子", "score": scores["f5_tech"], "readout": f"现价 ${spot:.2f}", "summary": "技术监控。"},
        {"idx": 6, "short_title": "五行", "title": "五行节气因子", "score": scores["f6_wuxing"], "readout": f"公司屬{p9_meta.get('stock_el','火')}", "summary": "五行监控。"},
        {"idx": 7, "short_title": "季节", "title": "季节规律因子", "score": scores["f7_season"], "readout": now_dt.strftime("%Y-%m"), "summary": "季节监控。"},
        {"idx": 8, "short_title": "期权墙", "title": "期权多空墙因子", "score": f8_data["score"], "readout": f"Call ${cw_val:.2f} / Put ${pw_val:.2f}", "summary": f8_data["summary_text"]},
        {"idx": 9, "short_title": "舆情", "title": "新闻舆情因子", "score": scores["f9_news"], "readout": "头条情绪", "summary": "舆情监控。"},
        {"idx": 10, "short_title": "财报", "title": "财报周期因子", "score": scores["f10_er"], "readout": str((p9_meta.get("earn_dates") or ["无近期"])[0]), "summary": "财报监控。"},
        {"idx": 11, "short_title": "联动", "title": "供应链联动因子", "score": scores["f11_peer"], "readout": ", ".join(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"])), "summary": "联动监控。"},
        {"idx": 12, "short_title": "价位", "title": "关键价位因子", "score": scores["f12_lvl"], "readout": f"52周 {lo52_v:.1f}~{hi52_v:.1f}", "summary": "价位监控。"},
        {"idx": 13, "short_title": "波动", "title": "波动率因子", "score": scores["f13_vol"], "readout": f"年化 {ann_vol*100:.1f}%", "summary": "波动监控。"},
        {"idx": 14, "short_title": "共振", "title": "多因子共振因子", "score": scores["f14_ev"], "readout": "综合共振", "summary": "共振监控。"},
        {"idx": 15, "short_title": "利率", "title": "美国近1年利率走势因子", "score": f15_data["score"], "readout": f15_data["readout"], "summary": f15_data["summary"]},
        {"idx": 16, "short_title": "波幅梯", "title": "历史股价波动幅度分层", "score": f16_data["score"], "readout": f16_data["readout"], "summary": f16_data["summary"]},
        {"idx": 17, "short_title": "Gamma", "title": "期权结构定位因子", "score": 64.0 if gex_val >= 0 else 45.0, "readout": f"MaxPain ${max_pain_px:.2f}", "summary": "做市商定位。"},
        {"idx": 18, "short_title": "量能", "title": "成交量结构因子", "score": 65.0 if rvol_v >= 1.1 else 55.0, "readout": f"VWAP ${vwap_est:.2f}", "summary": "量能监控。"},
        {"idx": 19, "short_title": "美元", "title": "美元指数相对强弱", "score": round(float(np.clip(55.0 + rel_spread * 4.0, 25.0, 85.0)), 1), "readout": f"超额 {rel_spread:+.2f}%", "summary": "跨市场强弱。"},
        {"idx": 20, "short_title": "日历", "title": "日历与结算窗口", "score": 48.0 if is_opex_week else 63.0, "readout": "结算周" if is_opex_week else "常规周", "summary": "日历监控。"},
        {"idx": 21, "short_title": "回撤", "title": "仓位与回撤缓冲", "score": round(float(np.clip(55.0 + abs(dd_from_hi_pct) * 0.6, 35.0, 80.0)), 1), "readout": f"距高 {dd_from_hi_pct:.1f}%", "summary": "回撤监控。"},
    ]
    for r in records:
        r["light"] = _score_to_light_label(float(r["score"]))

    # 2. 21 个因素统一统计图表
    _render_21_factors_summary_page(sym, records)

    # 3. 21 个因素独立的 21 个图表（已去掉 3 列网格，保留灯号筛选）
    st.markdown(f"#### 🧩 21 个因素独立统计图表 — **{sym}**")
    light_filter = st.radio("筛选灯号", ["全部 21 项", "仅绿灯", "仅黄灯", "仅红灯"], horizontal=True, key=f"p2_21_single_filter_{sym}")

    def _keep(rec: dict) -> bool:
        s = float(rec.get("score", 0.0))
        if light_filter == "仅绿灯":
            return s >= 62.0
        if light_filter == "仅黄灯":
            return 46.0 <= s < 62.0
        if light_filter == "仅红灯":
            return s < 46.0
        return True

    for idx_i, rec in enumerate(records, start=1):
        if not _keep(rec):
            continue
        if idx_i == 8:
            fig_i, extra_i, right_i = f8_data["fig"], f8_data["banner_html"], ""
        elif idx_i == 15:
            fig_i, extra_i, right_i = f15_data["fig"], "", ""
        elif idx_i == 16:
            fig_i, extra_i, right_i = f16_data["fig"], "", f16_data["right_panel_html"]
        else:
            fig_i = go.Figure(go.Bar(x=["PW", "现价", "CW", "得分"], y=[pw_val, spot, cw_val, float(rec["score"])]))
            extra_i, right_i = "", ""
        _render_single_factor_card(
            idx_i, rec["title"], float(rec["score"]), sym, stock_name, spot, prev,
            fig_i, rec["summary"], rec["readout"], f"p2_f{idx_i}_{sym}",
            extra_html=extra_i, right_side_html=right_i,
        )

    _sync_18w_window_payload_for_p3(
        sym,
        spot,
        bundle or {},
        er_info,
        f8_data,
        [],
        f16_data["payload_18w_levels"],
        wuxing_monthly=p9_meta.get("wuxing_monthly"),
    )
