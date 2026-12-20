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
import streamlit as st

import core_engine as _ce

try:
    import yfinance as yf

    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False

# ==================== 干支、五行、生肖与九紫离火运配置 ====================

STOCK_DB: dict[str, str] = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火", "PLTR": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水", "AMZN": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金", "COIN": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "WMT": "土", "COST": "土", "CAT": "土", "HD": "土", "BRK-B": "土",
    "VUAG.L": "金", "EQQQ.L": "火", "NG.L": "土",
}

DEFAULT_IPO_YEAR_DB: dict[str, int] = {
    "NVDA": 1999, "GOOGL": 2004, "GOOG": 2004, "META": 2012, "AMZN": 1997,
    "MSFT": 1986, "AAPL": 1980, "TSLA": 2010, "AMD": 1972, "TSM": 1997,
    "AVGO": 2009, "SMCI": 2007, "PLTR": 2020, "NFLX": 2002, "CRM": 2004,
    "INTC": 1971, "COIN": 2021, "LLY": 1952, "NVO": 1981, "UNH": 1984,
    "ISRG": 2000, "WMT": 1972, "COST": 1986, "CAT": 1929, "HD": 1981,
    "BRK-B": 1996, "NG.L": 1990,
}

ZODIAC_NAMES = ["鼠", "牛", "虎", "兔", "龍", "蛇", "馬", "羊", "猴", "雞", "狗", "豬"]
CLASH_MAP = {
    "子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅",
    "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳",
}
HARM_MAP = {
    "子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅",
    "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉",
}
TRIAD_MAP = {
    "寅": {"午", "戌"}, "午": {"寅", "戌"}, "戌": {"寅", "午"},
    "申": {"子", "辰"}, "子": {"申", "辰"}, "辰": {"申", "子"},
    "巳": {"酉", "丑"}, "酉": {"巳", "丑"}, "丑": {"巳", "酉"},
    "亥": {"卯", "未"}, "卯": {"亥", "未"}, "未": {"亥", "卯"},
}
SIX_HARMONY = {
    "子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯",
    "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午",
}
STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
STEM_EL = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土", "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
BR_EL = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
TERMS = [
    (1, 5, "小寒", "丑", 11), (2, 4, "立春", "寅", 0), (3, 6, "驚蟄", "卯", 1), (4, 5, "清明", "辰", 2),
    (5, 5, "立夏", "巳", 3), (6, 6, "芒種", "午", 4), (7, 7, "小暑", "未", 5), (8, 7, "立秋", "申", 6),
    (9, 7, "白露", "酉", 7), (10, 8, "寒露", "戌", 8), (11, 7, "立冬", "亥", 9), (12, 7, "大雪", "子", 10),
]
PERIOD_9_BIAS = {"火": 0.012, "木": 0.008, "土": 0.006, "水": -0.004, "金": -0.006}
# 在原有 1.3 基础上再放大 30%
FONT_SCALE = round(1.3 * 1.3, 4)


def _norm_sym(tk: str) -> str:
    return str(tk or "NVDA").upper().strip().replace(".", "-")


def _apply_mpl_font() -> None:
    plt.rcParams["font.sans-serif"] = [
        "Arial Unicode MS",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
        "Noto Sans CJK TC",
        "SimHei",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


# ==================== 节气月令（已修跨年出口日期） ====================

def get_company_weekly_bazi(
    dt: datetime.date,
    stock_el: str,
    ipo_branch: str,
    ipo_zodiac: str,
) -> dict[str, Any]:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, _tn, br, off) in enumerate(TERMS):
        if (m, d) >= (tm, td):
            ti = i
            by = y if (m > 2 or (m == 2 and d >= 4)) else y - 1

    tm, td, tn, br, off = TERMS[ti]
    ntm, ntd, _, _, _ = TERMS[(ti + 1) % 12]
    if ti == 11 and m == 12:
        exit_year = y + 1
    elif ti == 11 and m == 1:
        exit_year = y
    else:
        exit_year = y + 1 if ntm < m else y
    edt = datetime.date(exit_year, ntm, ntd) - datetime.timedelta(days=1)

    stc = STEMS[(((by - 4) % 10 % 5) * 2 + 2 + off) % 10]
    gz, m_br_el = f"{stc}{br}月", BR_EL[br]

    is_alert = False
    if CLASH_MAP[ipo_branch] == br:
        tag = f"天剋地沖(沖{ipo_zodiac})" if stc in ("庚", "丙", "壬") else f"公司屬{ipo_zodiac}沖月"
        is_alert = True
    elif HARM_MAP[ipo_branch] == br:
        tag = f"公司屬{ipo_zodiac}害月"
        is_alert = True
    elif br in TRIAD_MAP[ipo_branch]:
        tag = f"公司屬{ipo_zodiac}三合旺"
    elif SIX_HARMONY[ipo_branch] == br:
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


# ==================== 第 1 步：仓库优先，Yahoo 补缺 ====================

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

    hist_points: list[tuple[datetime.date, float]] = []
    for p in sorted(glob.glob(os.path.join(snap_root, "*", "gex_oi_*.json"))):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d_payload = json.load(f)
            d_str = str(d_payload.get("snapshot_date") or "")
            dt_obj = datetime.date.fromisoformat(d_str[:10]) if len(d_str) >= 10 else None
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


def _safe_date_from_ts(ts: Any) -> datetime.date | None:
    try:
        t = pd.Timestamp(ts)
        if t.tzinfo is not None:
            t = t.tz_convert("UTC").tz_localize(None)
        return t.date()
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_two_tier_options_and_earnings_hybrid(
    tk: str,
    cp: float,
    repo_item: dict[str, Any] | None = None,
) -> tuple[dict[str, float], list[datetime.date], str]:
    repo_item = repo_item or {}
    sources: list[str] = []

    repo_cw = repo_item.get("call_wall")
    repo_pw = repo_item.get("put_wall")

    cw1 = float(repo_cw) if repo_cw not in (None, "", 0, 0.0) else round(cp * 1.08, 2)
    pw1 = float(repo_pw) if repo_pw not in (None, "", 0, 0.0) else round(cp * 0.92, 2)
    cw2 = round(max(cw1 * 1.06, cp * 1.15), 2)
    pw2 = round(min(pw1 * 0.94, cp * 0.85), 2)

    if repo_cw not in (None, "", 0, 0.0) or repo_pw not in (None, "", 0, 0.0):
        sources.append("仓库期权墙")

    earn_dates: list[datetime.date] = []
    ed_repo = str(repo_item.get("earnings_date") or "").strip()
    if len(ed_repo) >= 10 and ed_repo[:4].isdigit():
        try:
            earn_dates.append(datetime.date.fromisoformat(ed_repo[:10]))
            sources.append("仓库财报日")
        except Exception:
            pass

    need_yf_walls = (repo_cw in (None, "", 0, 0.0)) or (repo_pw in (None, "", 0, 0.0))
    if HAS_YF and yf is not None and cp > 0:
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
                            if not outer_c.empty:
                                cw2 = float(outer_c.iloc[0]["strike"])
                            elif len(c_above) >= 2:
                                cw2 = float(c_above.iloc[1]["strike"])
                    if all_p:
                        df_p = pd.concat(all_p, ignore_index=True)
                        df_p["strike"] = pd.to_numeric(df_p["strike"], errors="coerce")
                        df_p["openInterest"] = pd.to_numeric(df_p["openInterest"], errors="coerce").fillna(0)
                        df_p = df_p.dropna(subset=["strike"]).groupby("strike", as_index=False)["openInterest"].sum()
                        p_below = df_p[(df_p["strike"] <= cp * 1.02) & (df_p["strike"] >= cp * 0.65)].sort_values("openInterest", ascending=False)
                        if len(p_below) >= 1:
                            pw1 = float(p_below.iloc[0]["strike"])
                            outer_p = p_below[p_below["strike"] < pw1]
                            if not outer_p.empty:
                                pw2 = float(outer_p.iloc[0]["strike"])
                            elif len(p_below) >= 2:
                                pw2 = float(p_below.iloc[1]["strike"])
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
def compute_company_series_hybrid(
    tk: str,
    stock_el: str,
    suns: tuple[datetime.date, ...],
    today_iso: str,
    manual_ipo_y: int | None = None,
    repo_today_px: float | None = None,
    repo_hist_points: tuple[tuple[str, float], ...] = (),
) -> tuple[list[float] | None, list[bool] | None, float | None, float | None, str | None, str | None, str, str]:
    today = datetime.date.fromisoformat(today_iso)
    sym_norm = _norm_sym(tk)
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
        return None, None, None, None, None, None, "未知", "无数据"

    if hist_series.empty:
        cp = round(float(repo_today_px), 2)
        hist_series = pd.Series([cp], index=pd.DatetimeIndex([pd.Timestamp(today)]))
    else:
        cp = round(float(repo_today_px) if (repo_today_px and repo_today_px > 0) else float(hist_series.iloc[-1]), 2)

    founding_map = getattr(_ce, "KNOWN_FOUNDING_DATES", {})
    if manual_ipo_y:
        ipo_y, ipo_dt_str = int(manual_ipo_y), f"{manual_ipo_y}年"
    elif tk.upper() in founding_map:
        ipo_dt_str = str(founding_map[tk.upper()])
        ipo_y = int(ipo_dt_str[:4])
    elif sym_norm in DEFAULT_IPO_YEAR_DB:
        ipo_y = DEFAULT_IPO_YEAR_DB[sym_norm]
        ipo_dt_str = f"{ipo_y}年 (內建基準)"
    else:
        ipo_y, ipo_dt_str = int(hist_series.index[0].year), f"{hist_series.index[0].year}年"
        if HAS_YF and yf is not None:
            try:
                t_obj = t_obj or yf.Ticker(tk)
                ipo_ts = (t_obj.info or {}).get("firstTradeDateEpochUtc")
                if ipo_ts:
                    ipo_dt = datetime.datetime.fromtimestamp(float(ipo_ts), tz=datetime.timezone.utc).date()
                    ipo_y, ipo_dt_str = ipo_dt.year, str(ipo_dt)
            except Exception:
                pass

    ipo_st = STEMS[(ipo_y - 4) % 10]
    ipo_br = BRANCHES[(ipo_y - 4) % 12]
    ipo_zod = ZODIAC_NAMES[(ipo_y - 4) % 12]
    ipo_el = STEM_EL[ipo_st]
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
    p9_bias = PERIOD_9_BIAS.get(stock_el, 0.0)
    for dt in suns:
        ws = get_company_weekly_bazi(dt, stock_el, ipo_br, ipo_zod)
        if dt <= today:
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
            mean_rev = (cp - sp) / cp * 0.045 if cp > 0 else 0.0
            sp = round(max(cp * 0.35, sp * (1.0 + hist_wr * 0.60 + elem_f + clash_drag + p9_bias / 4.0 + mean_rev)), 2)
            prices.append(sp)
            flags.append(False)

    return prices, flags, cp, ann_vol, ipo_br, ipo_zod, bg_desc, src_note


# ==================== 21 因子汇总表 + 独立 21 因子页面 ====================

def _score_to_light(score: float) -> str:
    if score >= 62.0:
        return "绿灯·适合进场"
    if score >= 46.0:
        return "黄灯·谨慎观望/分批"
    return "红灯·暂不适合进场"


def _build_21_factor_records_from_dual_track(
    tk: str,
    stock_el: str,
    ipo_zod: str,
    cp: float,
    ann_vol: float,
    prices: list[float],
    flags: list[bool],
    walls: dict[str, float],
    earn_dates: list[datetime.date],
    repo_item: dict[str, Any],
    today: datetime.date,
) -> list[dict[str, Any]]:
    cw1, cw2, pw1, pw2 = walls["cw1"], walls["cw2"], walls["pw1"], walls["pw2"]
    pct_cw1 = (cw1 - cp) / cp * 100.0 if cp > 0 else 0.0
    pct_pw1 = (pw1 - cp) / cp * 100.0 if cp > 0 else 0.0

    fut_prices = [p for p, f in zip(prices, flags) if not f]
    proj_pct = ((fut_prices[-1] - cp) / cp * 100.0) if (fut_prices and cp > 0) else 0.0
    hi_12m = max(prices) if prices else cp
    lo_12m = min(prices) if prices else cp
    dd_12m = ((cp - hi_12m) / hi_12m * 100.0) if hi_12m > 0 else 0.0

    future_earns = [d for d in earn_dates if d >= today]
    next_earn = future_earns[0] if future_earns else None
    days_to_earn = (next_earn - today).days if next_earn else None

    ma20 = float(repo_item.get("ma20") or cp)
    ma50 = float(repo_item.get("ma50") or cp)
    ma200 = float(repo_item.get("ma200") or cp)
    rsi14 = float(repo_item.get("rsi_14") or 50.0)
    pe_val = repo_item.get("pe")
    pe_num = float(pe_val) if pe_val not in (None, "", "—") else 22.0
    pe_txt = f"{pe_num:.1f}x" if pe_val not in (None, "", "—") else "—"
    pcr_val = repo_item.get("pcr")
    pcr_num = float(pcr_val) if pcr_val not in (None, "", "—") else 1.0
    gex_val = repo_item.get("gex_proxy")
    gex_num = float(gex_val) if gex_val not in (None, "", "—") else 0.0

    wall_mid = (cw1 + pw1) * 0.5
    opt_score = float(np.clip(50.0 + ((wall_mid - cp) / cp * 180.0 if cp > 0 else 0.0), 20.0, 90.0))
    proj_score = float(np.clip(55.0 + proj_pct * 1.4, 20.0, 92.0))
    earn_score = 45.0 if (days_to_earn is not None and days_to_earn <= 7) else (58.0 if days_to_earn is not None else 55.0)
    vol_score = float(np.clip(78.0 - max(0.0, ann_vol * 100.0 - 25.0) * 1.1, 25.0, 85.0))
    tech_score = float(np.clip(50.0 + (12.0 if cp >= ma20 else -8.0) + (10.0 if cp >= ma50 else -6.0) + (8.0 if cp >= ma200 else -6.0), 20.0, 90.0))

    raw_rows = [
        (1, "基本面", "基本面与盈利质量因子", 60.0, f"PE {pe_txt}｜现价 ${cp:.2f}", "结合财报预期与估值锚点核查", "bar", ["PE参考", "现价/10", "MA50/10"], [pe_num, cp / 10.0, ma50 / 10.0]),
        (2, "宏观", "九紫离火运与月令宏观因子", round(proj_score, 1), f"九运{stock_el}股·公司屬{ipo_zod}", "参考干支月令与冲合提示控制节奏", "gauge", ["宏观分"], [proj_score]),
        (3, "估值", "双档期权墙与估值空间因子", round(opt_score, 1), f"1st CW ${cw1:.2f}({pct_cw1:+.1f}%) / PW ${pw1:.2f}({pct_pw1:+.1f}%)", "靠近 CW1 减仓、靠近 PW1 观察承接", "bar", ["PW2", "PW1", "现价", "CW1", "CW2"], [pw2, pw1, cp, cw1, cw2]),
        (4, "筹码", "未平仓 OI 与 GEX 代理因子", 63.0 if gex_num >= 0 else 50.0, f"GEX {gex_val if gex_val is not None else '—'}｜PCR {pcr_val if pcr_val is not None else '—'}", "观察做市商对冲方向与墙体稳固度", "bar", ["GEX代理", "PCR×50"], [gex_num, pcr_num * 50.0]),
        (5, "技术", "均线排列与 RSI14 动量因子", round(tech_score, 1), f"MA20 ${ma20:.2f}｜MA50 ${ma50:.2f}｜RSI {rsi14:.1f}", "顺均线趋势分批，避免 RSI 极端追高", "bar", ["MA20", "MA50", "MA200", "现价"], [ma20, ma50, ma200, cp]),
        (6, "五行", "公司先天五行与产业共振", round((proj_score + opt_score) * 0.5, 1), f"产业{stock_el} × 12M推演 {proj_pct:+.1f}%", "双轨未来路径斜率交叉验证", "gauge", ["五行共振"], [(proj_score + opt_score) * 0.5]),
        (7, "季节", "12个月节气与出口窗口因子", 58.0, f"12M区间 ${lo_12m:.2f}~${hi_12m:.2f}", "避开节气交割与流动性偏淡时段", "bar", ["12M低", "现价", "12M高"], [lo_12m, cp, hi_12m]),
        (8, "期权墙", "1st/2nd Call & Put Wall 结构", round(opt_score, 1), f"2nd PW ${pw2:.2f} ~ 2nd CW ${cw2:.2f}", "两档墙决定波段止盈与极限地板", "bar", ["2nd PW", "1st PW", "1st CW", "2nd CW"], [pw2, pw1, cw1, cw2]),
        (9, "舆情", "新闻与事件催化因子", 55.0, "同步 Market Watch 突发跳出栏", "重大消息落地后再确认方向", "gauge", ["舆情分"], [55.0]),
        (10, "财报", "财报日历与事件波动因子", earn_score, f"下一财报：{next_earn} ({days_to_earn}天)" if next_earn else "暂无近期财报日", "财报前降杠杆或分批锁利", "bar", ["距财报天", "安全线"], [float(days_to_earn if days_to_earn is not None else 30), 14.0]),
        (11, "联动", "供应链与同板块联动因子", 57.0, f"标的 {tk} 跨周期对照", "对比龙头与 ETF 相对强弱", "gauge", ["联动分"], [57.0]),
        (12, "价位", "挂单承接与止盈梯队因子", round(float(np.clip(50.0 + abs(pct_pw1) * 1.2, 35.0, 82.0)), 1), f"买防 PW1 ${pw1:.2f} / PW2 ${pw2:.2f}", "预留阶梯限价单，不一次性打满", "bar", ["PW2", "PW1", "现价"], [pw2, pw1, cp]),
        (13, "波动", "年化波动率与动态止损因子", round(vol_score, 1), f"年化波幅 {ann_vol * 100:.1f}%", "高波标的拉宽止损或降低单笔仓位", "bar", ["日波%", "周波%", "年波%"], [round(ann_vol / np.sqrt(252) * 100, 2), round(ann_vol / np.sqrt(52) * 100, 2), round(ann_vol * 100, 1)]),
        (14, "共振", "双轨推演与期权墙综合共振", round((proj_score * 0.45 + opt_score * 0.55), 1), f"推演终点 {proj_pct:+.1f}%", "多因子同向再放大仓位", "gauge", ["共振分"], [(proj_score * 0.45 + opt_score * 0.55)]),
        (15, "利率", "利率与折现率环境因子", 55.0, "结合美债/资金成本观察", "利率波动期优先现金流与核心资产", "gauge", ["利率分"], [55.0]),
        (16, "波幅梯", "历史与推演振幅分层因子", round(vol_score, 1), f"12M振幅 {((hi_12m - lo_12m) / cp * 100.0 if cp > 0 else 0.0):.1f}%", "按振幅档位拆解日内与波段仓位", "bar", ["12M振幅%", "推演%"], [round((hi_12m - lo_12m) / cp * 100.0 if cp > 0 else 0.0, 1), round(proj_pct, 1)]),
        (17, "Gamma", "Gamma 翻转与墙体吸力因子", 60.0 if cw1 > cp > pw1 else 45.0, f"现价处于 PW1~CW1 {'内' if pw1 <= cp <= cw1 else '外'}", "突破或跌破主墙后关注加速段", "bar", ["PW1距%", "CW1距%"], [round(pct_pw1, 1), round(pct_cw1, 1)]),
        (18, "量能", "量价承接与流动性因子", 56.0, "结合盘中成交量与快照同步", "放量突破墙体有效性更高", "gauge", ["量能分"], [56.0]),
        (19, "美元", "汇率与跨市场相对强弱", 55.0, "USD / GBP 资金成本参考", "英区账户兼顾汇率与结算成本", "gauge", ["美元分"], [55.0]),
        (20, "日历", "到期结算与调仓窗口因子", 54.0 if (14 <= today.day <= 21) else 62.0, f"当前日期 {today.isoformat()}", "结算周注意尾盘波动放大", "bar", ["当月日", "结算窗"], [float(today.day), 21.0]),
        (21, "回撤", "12M 高点回撤缓冲因子", round(float(np.clip(55.0 + abs(dd_12m) * 0.7, 35.0, 82.0)), 1), f"距12M高点 {dd_12m:.1f}%", "保留现金缓冲应对深水插针", "bar", ["12M回撤%", "PW1距%"], [round(dd_12m, 1), round(pct_pw1, 1)]),
    ]

    records: list[dict[str, Any]] = []
    for idx, short_t, title, sc, readout, summary, kind, labels, vals in raw_rows:
        sc_f = float(sc)
        records.append({
            "idx": idx,
            "short_title": short_t,
            "title": title,
            "score": round(sc_f, 1),
            "light": _score_to_light(sc_f),
            "readout": readout,
            "summary": summary,
            "kind": kind,
            "labels": labels,
            "vals": vals,
        })
    return records


def _build_mini_factor_fig(rec: dict[str, Any]) -> go.Figure:
    sc = float(rec["score"])
    accent = "#22c55e" if sc >= 62.0 else ("#facc15" if sc >= 46.0 else "#ef4444")
    if rec.get("kind") == "gauge":
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=sc,
                number=dict(font=dict(size=32, color=accent)),
                gauge=dict(
                    axis=dict(range=[0, 100], tickfont=dict(size=12)),
                    bar=dict(color=accent),
                    bgcolor="#091d42",
                ),
            )
        )
        fig.update_layout(height=250, margin=dict(l=18, r=18, t=24, b=10))
    else:
        labels = rec.get("labels") or ["指标"]
        vals = rec.get("vals") or [sc]
        fig = go.Figure(
            go.Bar(
                x=labels,
                y=vals,
                marker_color=accent,
                text=[f"{float(v):.1f}" for v in vals],
                textposition="outside",
            )
        )
        fig.update_layout(
            height=250,
            margin=dict(l=16, r=16, t=26, b=36),
            xaxis=dict(tickfont=dict(size=12, color="#e2e8f0")),
            yaxis=dict(gridcolor="#1e3a8a", tickfont=dict(size=12, color="#cbd5e1")),
        )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
    )
    return fig


def _build_factor_detail_chart(
    tk: str,
    rec: dict[str, Any],
    cp: float,
    prices: list[float],
    walls: dict[str, float],
) -> go.Figure:
    idx = int(rec["idx"])
    sc = float(rec["score"])
    accent = "#22c55e" if sc >= 62.0 else ("#facc15" if sc >= 46.0 else "#ef4444")

    steps = list(range(1, 13))
    base_curve = np.linspace(max(20.0, sc - 8.0), min(95.0, sc + 6.0), 12)
    if prices and cp > 0:
        tail_p = np.asarray(prices[-12:] if len(prices) >= 12 else prices, dtype=float)
        rel_shift = np.clip((tail_p - cp) / cp * 120.0, -18.0, 18.0)
        if len(rel_shift) == 12:
            curve = np.clip(base_curve * 0.65 + (sc + rel_shift) * 0.35, 5.0, 100.0)
        else:
            curve = base_curve
    else:
        curve = base_curve

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[f"M{m:02d}" for m in steps],
            y=np.round(curve, 1),
            mode="lines+markers",
            name=f"F{idx:02d} 轨迹",
            line=dict(color=accent, width=3),
            marker=dict(size=7),
        )
    )
    fig.add_hline(y=62.0, line_dash="dash", line_color="#22c55e", annotation_text="绿灯 62")
    fig.add_hline(y=46.0, line_dash="dot", line_color="#ef4444", annotation_text="红灯 46")
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#07193d",
        plot_bgcolor="#091d42",
        height=290,
        margin=dict(l=18, r=18, t=34, b=28),
        title=dict(
            text=f"p2_f{idx:02d} · {rec['title']}（现价 ${cp:.2f} / CW1 ${walls['cw1']:.2f} / PW1 ${walls['pw1']:.2f}）",
            font=dict(size=14, color="#f8fafc"),
        ),
        yaxis=dict(range=[0, 105], gridcolor="#1e3a8a"),
        showlegend=False,
    )
    return fig


def _render_21_factors_summary_section(tk: str, records: list[dict[str, Any]], include_mini_grid: bool = True) -> None:
    st.markdown(
        f"<div style='background:#07193d; border:1px solid #38bdf8; border-radius:8px; "
        f"padding:12px 16px; margin:18px 0 10px 0; font-size:24px; font-weight:800; color:#f8fafc;'>"
        f"📋 统计21个因素的结果 — {tk}（双轨 walls / earn_dates / prices 联动汇总）</div>",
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
        height=460,
        margin=dict(l=24, r=24, t=36, b=108),
        yaxis=dict(range=[0, 110], gridcolor="#1e3a8a", tickfont=dict(size=15)),
        xaxis=dict(tickangle=-35, tickfont=dict(size=15, color="#e2e8f0")),
    )
    st.plotly_chart(fig_sum, use_container_width=True, key=f"p9_21_summary_chart_{tk}")

    df_sum = pd.DataFrame(
        [
            {
                "序号": f"{r['idx']:02d}",
                "因素标目": r["title"],
                "得分": r["score"],
                "灯号结果": r["light"],
                "核心读取": r["readout"],
                "操盘结论": r["summary"],
            }
            for r in records
        ]
    )
    st.dataframe(df_sum, use_container_width=True, hide_index=True)

    if include_mini_grid:
        st.markdown(
            f"<div style='margin:18px 0 8px 0; font-size:21px; font-weight:800; color:#38bdf8;'>"
            f"🧩 21 个因素独立小图表（逐项灯号 + 指标联动）</div>",
            unsafe_allow_html=True,
        )
        for i in range(0, len(records), 3):
            cols = st.columns(3, gap="medium")
            for j, rec in enumerate(records[i : i + 3]):
                sc = float(rec["score"])
                dot_col = "#22c55e" if sc >= 62.0 else ("#facc15" if sc >= 46.0 else "#ef4444")
                with cols[j]:
                    st.markdown(
                        f"<div style='background:#07193d; border:1px solid #1e3a8a; border-radius:8px; padding:10px 12px; margin-bottom:10px;'>"
                        f"<div style='display:flex; justify-content:space-between; align-items:center; font-weight:800; color:#f8fafc;'>"
                        f"<span>[{rec['idx']:02d}] {rec['short_title']}</span>"
                        f"<span style='color:{dot_col};'>● {sc:.1f}分</span>"
                        f"</div>"
                        f"<div style='font-size:13px; color:#cbd5e1; margin:4px 0 6px 0;'>{rec['readout']}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    st.plotly_chart(
                        _build_mini_factor_fig(rec),
                        use_container_width=True,
                        key=f"p9_mini_f_{tk}_{rec['idx']:02d}",
                    )


def render_21_factors_page(
    symbol: str | None = None,
    stock_el: str = "火",
    ipo_zod: str = "虎",
    cp: float | None = None,
    ann_vol: float = 0.35,
    prices: list[float] | None = None,
    flags: list[bool] | None = None,
    walls: dict[str, float] | None = None,
    earn_dates: list[datetime.date] | None = None,
    repo_item: dict[str, Any] | None = None,
) -> None:
    today = datetime.date.today()
    tk = str(symbol or st.session_state.get("selected_ticker") or "NVDA").upper().strip()
    repo_item = repo_item or _load_repo_snapshot_item(tk)

    if cp is None or prices is None or flags is None:
        cp_val = float(repo_item.get("today") or 100.0)
        prices = [cp_val] * 12
        flags = [True] * 6 + [False] * 6
        cp = cp_val

    if walls is None:
        walls, loaded_earns, _ = fetch_two_tier_options_and_earnings_hybrid(tk, cp, repo_item=repo_item)
        earn_dates = earn_dates if earn_dates is not None else loaded_earns
    else:
        earn_dates = earn_dates or []

    records_21 = _build_21_factor_records_from_dual_track(
        tk=tk,
        stock_el=stock_el,
        ipo_zod=ipo_zod,
        cp=cp,
        ann_vol=ann_vol,
        prices=list(prices),
        flags=list(flags),
        walls=walls,
        earn_dates=earn_dates,
        repo_item=repo_item,
        today=today,
    )

    st.markdown(f"## 🧭 独立页面 · 21 个因素深度雷达（{tk}）")
    filter_light = st.radio(
        "灯号筛选",
        ["全部 21 项", "仅绿灯", "仅黄灯", "仅红灯"],
        horizontal=True,
        key=f"p21_filter_{tk}",
    )

    def _match(rec: dict[str, Any]) -> bool:
        sc = float(rec["score"])
        if filter_light == "仅绿灯":
            return sc >= 62.0
        if filter_light == "仅黄灯":
            return 46.0 <= sc < 62.0
        if filter_light == "仅红灯":
            return sc < 46.0
        return True

    filtered = [r for r in records_21 if _match(r)]
    _render_21_factors_summary_section(tk, filtered or records_21, include_mini_grid=False)

    st.markdown("### 📈 逐因子独立图表（p2_f01 ~ p2_f21）")
    for i in range(0, len(filtered), 2):
        cols = st.columns(2, gap="medium")
        for j, rec in enumerate(filtered[i : i + 2]):
            with cols[j]:
                st.markdown(f"**[{rec['idx']:02d}] {rec['title']}** — `{rec['light']}` | {rec['readout']}")
                st.plotly_chart(
                    _build_factor_detail_chart(tk, rec, cp, list(prices), walls),
                    use_container_width=True,
                    key=f"p2_f{rec['idx']:02d}_{tk}",
                )
                st.caption(f"操盘结论：{rec['summary']}")


# ==================== 第 2 步：双轨图（字体再放大 30%） + 竖线标签上方 ====================

def render_dual_track_page(default_symbol: str | None = None) -> None:
    _apply_mpl_font()

    tickers = list(st.session_state.get("tickers") or getattr(_ce, "DEFAULT_TICKERS", ["NVDA"]))
    cur_sym = str(
        default_symbol
        or st.session_state.get("selected_ticker")
        or (tickers[0] if tickers else "NVDA")
    ).upper().strip()

    st.sidebar.header("🔥 九紫離火運・個股與期權牆端口")
    tk_options = list(dict.fromkeys([cur_sym] + tickers))
    tk_pick = st.sidebar.selectbox(
        "1. 選擇標的（同步 Market Watch）",
        options=tk_options,
        index=tk_options.index(cur_sym) if cur_sym in tk_options else 0,
        key="p9_ticker_select",
    )
    tk_manual = st.sidebar.text_input("或手動輸入代號", value="", placeholder="如 PLTR, SMCI", key="p9_ticker_input").upper().strip()
    tk = tk_manual or tk_pick
    if tk != st.session_state.get("selected_ticker"):
        st.session_state.selected_ticker = tk

    sym_norm = _norm_sym(tk)
    el_opts = ["火", "水", "金", "木", "土"]
    default_el = STOCK_DB.get(tk) or STOCK_DB.get(sym_norm) or "火"
    stock_el = st.sidebar.selectbox(
        "2. 公司產業五行屬性",
        el_opts,
        index=el_opts.index(default_el) if default_el in el_opts else 0,
        key=f"p9_el_{sym_norm}",
    )

    default_ipo = DEFAULT_IPO_YEAR_DB.get(tk) or DEFAULT_IPO_YEAR_DB.get(sym_norm) or 1999
    use_custom_ipo = st.sidebar.checkbox("手動指定公司上市年份", value=False, key=f"p9_ipo_chk_{sym_norm}")
    manual_ipo_y = (
        int(st.sidebar.number_input("上市年份", 1900, 2026, default_ipo, key=f"p9_ipo_yr_{sym_norm}"))
        if use_custom_ipo else None
    )

    repo_item = _load_repo_snapshot_item(tk)
    repo_today = repo_item.get("today")
    repo_hist_tuple = tuple((d.isoformat(), float(p)) for d, p in (repo_item.get("_repo_hist_points") or []))

    today = datetime.date.today()
    cur_y, cur_m = today.year, today.month
    start_y, start_m = (cur_y, cur_m - 1) if cur_m > 1 else (cur_y - 1, 12)
    current_ym_str, prev_ym_str = f"{cur_y:04d}-{cur_m:02d}", f"{start_y:04d}-{start_m:02d}"

    bounds, suns_list = [], []
    cy, cm = start_y, start_m
    for _ in range(12):
        ms = datetime.date(cy, cm, 1)
        ld = calendar.monthrange(cy, cm)[1]
        me = datetime.date(cy, cm, ld)
        nms = me + datetime.timedelta(days=1)
        bounds.append({
            "ym": f"{cy:04d}-{cm:02d}",
            "st": ms,
            "nst": nms,
            "r2": f"{cm:02d}/{cy} ({cm:02d}/01~{ld:02d})",
            "mid": datetime.date(cy, cm, 15),
        })
        cur = ms
        while cur <= me:
            if cur.weekday() == 6:
                suns_list.append(cur)
            cur += datetime.timedelta(days=1)
        cm = 1 if cm == 12 else cm + 1
        if cm == 1:
            cy += 1
    suns = tuple(suns_list)

    prices, flags, cp, ann_vol, ipo_br, ipo_zod, bg_desc, hist_src = compute_company_series_hybrid(
        tk=tk,
        stock_el=stock_el,
        suns=suns,
        today_iso=today.isoformat(),
        manual_ipo_y=manual_ipo_y,
        repo_today_px=float(repo_today) if repo_today not in (None, "", 0, 0.0) else None,
        repo_hist_points=repo_hist_tuple,
    )
    if prices is None or cp is None or ann_vol is None:
        st.error("無法取得行情數據")
        st.stop()

    walls, earn_dates, wall_src = fetch_two_tier_options_and_earnings_hybrid(tk, cp, repo_item=repo_item)

    pct_cw1 = round((walls["cw1"] - cp) / cp * 100, 2)
    pct_cw2 = round((walls["cw2"] - cp) / cp * 100, 2)
    pct_pw1 = round((walls["pw1"] - cp) / cp * 100, 2)
    pct_pw2 = round((walls["pw2"] - cp) / cp * 100, 2)

    future_earns = [d for d in earn_dates if d >= today]
    next_earn_str = f"{future_earns[0]} (還有 {(future_earns[0] - today).days} 天)" if future_earns else "暫無排期"

    view_mode = st.radio(
        "页面视图切换",
        ["双轨推演 + 21因子汇总", "独立 21 因子深度页 (p2_f01~p2_f21)"],
        horizontal=True,
        key=f"p9_view_mode_{tk}",
    )
    if view_mode.startswith("独立 21 因子"):
        render_21_factors_page(
            symbol=tk,
            stock_el=stock_el,
            ipo_zod=ipo_zod,
            cp=cp,
            ann_vol=ann_vol,
            prices=list(prices),
            flags=list(flags),
            walls=walls,
            earn_dates=earn_dates,
            repo_item=repo_item,
        )
        return

    st.title(f"🔥 九紫離火運・{tk} [屬{stock_el}・公司屬{ipo_zod}] 12個月雙軌推演")
    st.caption(f"{bg_desc} | 最新價格：${cp:.2f} | 數據源：{hist_src} / {wall_src} | 下一財報日：{next_earn_str}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🛡️ 第1檔支撐標準 (1st PW)", f"${walls['pw1']:.2f} ({pct_pw1:+.2f}%)", "分批觀察買入主標準")
    c2.metric("🎯 第1檔阻力標準 (1st CW)", f"${walls['cw1']:.2f} ({pct_cw1:+.2f}%)", "波段減倉鎖利主標準")
    c3.metric("🌊 第2檔深水支撐 (2nd PW)", f"${walls['pw2']:.2f} ({pct_pw2:+.2f}%)", "跌破第1檔後的極限地板")
    c4.metric("🚀 第2檔終極阻力 (2nd CW)", f"${walls['cw2']:.2f} ({pct_cw2:+.2f}%)", "突破第1檔後的終極目標")

    all_vals = list(prices) + [walls["cw2"], walls["pw2"]]
    g_ymin, g_ymax = min(all_vals) * 0.92, max(all_vals) * 1.14

    act_pairs = [(d, p) for d, p, f in zip(suns, prices, flags) if f]
    spot_line_date, spot_line_price = act_pairs[-1] if act_pairs else (today, cp)

    def render_track(sub_bounds: list[dict[str, Any]], title_txt: str) -> None:
        s_st, s_ed = sub_bounds[0]["st"], sub_bounds[-1]["nst"]
        sub_idx = [i for i, d in enumerate(suns) if s_st <= d < s_ed]
        if not sub_idx:
            return
        s_suns = [suns[i] for i in sub_idx]
        s_prices = [prices[i] for i in sub_idx]
        s_flags = [flags[i] for i in sub_idx]

        fig, ax = plt.subplots(figsize=(20.0, 10.8), dpi=140)
        fig.patch.set_facecolor("#0b1324")
        ax.set_facecolor("#0f1b33")
        plt.subplots_adjust(top=0.79, bottom=0.36, right=0.84, left=0.10)

        xmin, xmax = mdates.date2num(s_st), mdates.date2num(s_ed)
        ax.set_xlim(xmin, xmax)

        for b in sub_bounds:
            if b["ym"] == prev_ym_str:
                ax.axvspan(b["st"], b["nst"], color="#334155", alpha=0.35, label=f"過去真實月 ({b['ym']})")
            elif b["ym"] == current_ym_str:
                ax.axvspan(b["st"], b["nst"], color="#eab308", alpha=0.18, label=f"★ 本月所在 ({b['ym']})")
            ax.axvline(b["st"], color="#64748b", lw=1.4, alpha=0.85, zorder=4)
        ax.axvline(s_ed, color="#64748b", lw=1.4, alpha=0.85, zorder=4)

        wall_lines = [
            (walls["cw2"], "#ff8787", ":", 1.4, f"2nd CW: ${walls['cw2']:.2f} ({pct_cw2:+.2f}%)"),
            (walls["cw1"], "#ef4444", "-", 1.9, f"★ 1st CW: ${walls['cw1']:.2f} ({pct_cw1:+.2f}%)"),
            (walls["pw1"], "#22c55e", "-", 1.9, f"★ 1st PW: ${walls['pw1']:.2f} ({pct_pw1:+.2f}%)"),
            (walls["pw2"], "#86efac", ":", 1.4, f"2nd PW: ${walls['pw2']:.2f} ({pct_pw2:+.2f}%)"),
        ]
        for y_val, col, ls_style, lw_val, lbl in wall_lines:
            ax.axhline(y_val, color=col, ls=ls_style, lw=lw_val, alpha=0.88, label=lbl)
            ax.text(
                xmax + 1.4, y_val,
                f"${y_val:.2f}\n({(y_val - cp) / cp * 100:+.1f}%)",
                va="center", ha="left", fontsize=8.0 * FONT_SCALE, fontweight="bold", color=col, clip_on=False,
            )

        if s_st <= spot_line_date < s_ed:
            ax.axvline(spot_line_date, color="#38bdf8", ls="-", lw=2.3, zorder=6)
            ax.text(
                spot_line_date, 1.13,
                f"📍 {spot_line_date.strftime('%m/%d')} 真實價 ${spot_line_price:.2f}",
                transform=ax.get_xaxis_transform(),
                ha="center", va="bottom", fontsize=8.5 * FONT_SCALE, fontweight="bold",
                color="#0f172a", clip_on=False,
                bbox=dict(boxstyle="round,pad=0.25", fc="#38bdf8", ec="#e0f2fe", lw=1.1),
            )

        for ed in earn_dates:
            if s_st <= ed < s_ed:
                ax.axvline(ed, color="#f59e0b", ls="-.", lw=2.1, zorder=6)
                ax.text(
                    ed, 1.02,
                    f"📢 財報日 {ed.strftime('%m/%d')}",
                    transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=8.3 * FONT_SCALE, fontweight="bold",
                    color="#1c1917", clip_on=False,
                    bbox=dict(boxstyle="round,pad=0.23", fc="#fbbf24", ec="#fef3c7", lw=1.1),
                )

        acts_d = [s_suns[k] for k, f in enumerate(s_flags) if f]
        acts_p = [s_prices[k] for k, f in enumerate(s_flags) if f]
        futs_d = ([acts_d[-1]] if acts_d else []) + [s_suns[k] for k, f in enumerate(s_flags) if not f]
        futs_p = ([acts_p[-1]] if acts_d else []) + [s_prices[k] for k, f in enumerate(s_flags) if not f]
        if not acts_d and sub_idx[0] > 0:
            futs_d = [suns[sub_idx[0] - 1]] + futs_d
            futs_p = [prices[sub_idx[0] - 1]] + futs_p

        if acts_d:
            ax.plot(acts_d, acts_p, color="#38bdf8", lw=3.0, marker="o", ms=7.2, zorder=5, label=f"{tk} 歷史收盤")
        if len(futs_d) > 1:
            ax.plot(futs_d, futs_p, color="#f87171", lw=2.8, ls="--", marker="D", ms=6.4, zorder=5, label=f"九運×{tk}[屬{stock_el}] 推演")

        for dt, p, f in zip(s_suns, s_prices, s_flags):
            ax.annotate(
                f"${p:.2f}", (dt, p), xytext=(0, 10), textcoords="offset points",
                ha="center", fontsize=8.5 * FONT_SCALE, fontweight="bold",
                color="#bae6fd" if f else "#fca5a5",
            )

        ax.set_xticks(s_suns)
        ax.set_xticklabels([str(d.day) for d in s_suns], fontsize=9.5 * FONT_SCALE, fontweight="bold", color="#e2e8f0")
        ax.set_ylim(g_ymin, g_ymax)
        ax.set_ylabel(f"{tk} 股價 ($ USD)", fontsize=11.0 * FONT_SCALE, fontweight="bold", color="#e2e8f0")
        ax.tick_params(axis="y", labelsize=9.5 * FONT_SCALE, colors="#cbd5e1")
        ax.set_title(title_txt, fontsize=12.5 * FONT_SCALE, fontweight="bold", pad=68, loc="left", color="#f8fafc")

        for b in sub_bounds:
            cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
            ld = get_company_weekly_bazi(b["mid"], stock_el, ipo_br, ipo_zod)
            ax.plot([mdates.date2num(b["st"]), mdates.date2num(b["st"])], [0, -0.34], transform=ax.get_xaxis_transform(), color="#64748b", lw=1.4, clip_on=False)
            ax.text(cx, -0.12, b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.8 * FONT_SCALE, fontweight="bold", color="#7dd3fc")
            ax.text(cx, -0.20, ld["r3"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.2 * FONT_SCALE, fontweight="bold", color="#c4b5fd")
            ax.text(
                cx, -0.29, ld["r4"], transform=ax.get_xaxis_transform(),
                ha="center", va="center", fontsize=8.4 * FONT_SCALE, fontweight="bold",
                color="#ffffff" if ld["is_alert"] else "#86efac",
                bbox=dict(boxstyle="round,pad=0.20", fc="#991b1b" if ld["is_alert"] else "#14532d", ec="none"),
            )

        ax.plot([xmax, xmax], [0, -0.34], transform=ax.get_xaxis_transform(), color="#64748b", lw=1.4, clip_on=False)
        for yp, txt, col in [
            (-0.052, "1·星期 ▶", "#e2e8f0"),
            (-0.120, "2·月份 ▶", "#7dd3fc"),
            (-0.200, "3·什麼月份 ▶", "#c4b5fd"),
            (-0.290, "4·標籤 ▶", "#fca5a5"),
        ]:
            ax.text(xmin - 1.5, yp, txt, transform=ax.get_xaxis_transform(), ha="right", va="center", fontsize=8.8 * FONT_SCALE, fontweight="bold", color=col)
        for yl in [-0.085, -0.160, -0.242, -0.340]:
            ax.plot([xmin, xmax], [yl, yl], transform=ax.get_xaxis_transform(), color="#334155", lw=1.0, clip_on=False)

        ax.grid(True, axis="y", ls="--", alpha=0.25, color="#94a3b8")
        ax.legend(
            loc="upper center", bbox_to_anchor=(0.5, -0.37), ncol=4,
            fontsize=8.5 * FONT_SCALE, facecolor="#0f1b33", edgecolor="#334155", labelcolor="#e2e8f0",
        )
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

    render_track(bounds[:6], f"【上軌：前 6 個月】({bounds[0]['ym']} ~ {bounds[5]['ym']})")
    st.markdown("---")
    render_track(bounds[6:], f"【下軌：後 6 個月】({bounds[6]['ym']} ~ {bounds[11]['ym']})")

    records_21 = _build_21_factor_records_from_dual_track(
        tk=tk,
        stock_el=stock_el,
        ipo_zod=ipo_zod,
        cp=cp,
        ann_vol=ann_vol,
        prices=list(prices),
        flags=list(flags),
        walls=walls,
        earn_dates=earn_dates,
        repo_item=repo_item,
        today=today,
    )
    _render_21_factors_summary_section(tk, records_21, include_mini_grid=True)
