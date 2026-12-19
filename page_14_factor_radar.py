from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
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

# ==================== 九紫離火運・純個股雙軌能量模組 ====================
_P9_STOCK_DB = {
    "NVDA": "火", "AMD": "火", "TSLA": "火", "AVGO": "火", "TSM": "火", "SMCI": "火", "PLTR": "火",
    "MSFT": "水", "META": "水", "NFLX": "水", "GOOGL": "水", "GOOG": "水", "CRM": "水", "AMZN": "水",
    "AAPL": "金", "ASML": "金", "JPM": "金", "GS": "金", "LMT": "金", "INTC": "金", "COIN": "金",
    "LLY": "木", "NVO": "木", "UNH": "木", "ISRG": "木", "ENPH": "木",
    "WMT": "土", "COST": "土", "CAT": "土", "HD": "土", "BRK-B": "土",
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


def _p9_weekly_bazi(dt: date, stock_el: str, ipo_branch: str, ipo_zodiac: str) -> dict:
    y, m, d = dt.year, dt.month, dt.day
    ti, by = 11, y - 1
    for i, (tm, td, tn, br, off) in enumerate(_P9_TERMS):
        if (m, d) >= (tm, td):
            ti, by = i, (y if m >= 2 else y - 1)
    tm, td, tn, br, off = _P9_TERMS[ti]
    ntm, ntd, _, _, _ = _P9_TERMS[(ti + 1) % 12]
    next_year = y + 1 if (ti == 11 and m == 12) else (y + 1 if ntm < m else y)
    edt = date(next_year, ntm, ntd) - timedelta(days=1)

    stc = _P9_STEMS[(((by - 4) % 10 % 5) * 2 + 2 + off) % 10]
    gz = f"{stc}{br}月"
    m_br_el = _P9_BR_EL[br]

    is_alert = False
    if _P9_CLASH[ipo_branch] == br:
        tag = f"天剋地沖(沖公司屬{ipo_zodiac})" if stc in ("庚", "丙", "壬") else f"公司屬{ipo_zodiac}沖月"
        is_alert = True
    elif _P9_HARM[ipo_branch] == br:
        tag = f"公司屬{ipo_zodiac}害月(防波動)"
        is_alert = True
    elif br in _P9_TRIAD[ipo_branch]:
        tag = f"公司屬{ipo_zodiac}三合旺局"
    elif _P9_SIX_H[ipo_branch] == br:
        tag = f"公司屬{ipo_zodiac}六合得助"
    else:
        tag = f"九運離火・{gz}運行"

    gen = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ctl = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
    if gen[m_br_el] == stock_el:
        rel_s = f"{m_br_el}生{stock_el}助漲"
    elif m_br_el == stock_el:
        rel_s = f"同屬{stock_el}比和"
    elif gen[stock_el] == m_br_el:
        rel_s = f"{stock_el}生{m_br_el}洩秀"
    elif ctl[m_br_el] == stock_el:
        rel_s = f"{m_br_el}剋{stock_el}受壓"
    else:
        rel_s = f"{stock_el}剋{m_br_el}求財"

    return {
        "m_br_el": m_br_el,
        "tag": tag,
        "is_alert": is_alert,
        "r3": f"{gz}[{tm:02d}/{td:02d}{tn}~{edt.month:02d}/{edt.day:02d}出口]",
        "r4": f"{tag}\n(九運{stock_el}股:{rel_s})",
    }


@st.cache_data(ttl=900, show_spinner=False)
def _p9_compute_series(tk: str, stock_el: str, suns: tuple[date, ...], today_iso: str, manual_ipo_year: int | None):
    if not HAS_YF or yf is None:
        return None
    today_dt = date.fromisoformat(today_iso)
    t_obj = yf.Ticker(tk)
    try:
        hist_df = t_obj.history(period="5y")
    except Exception:
        return None
    if hist_df is None or hist_df.empty or "Close" not in hist_df:
        return None
    if isinstance(hist_df.columns, pd.MultiIndex):
        hist_df.columns = [str(c[0]) for c in hist_df.columns]
    hist = pd.to_numeric(hist_df["Close"], errors="coerce").dropna()
    if hist.empty:
        return None

    idx = pd.DatetimeIndex(hist.index)
    if idx.tz is not None:
        idx = idx.tz_convert(None)
    hist.index = idx

    cp = round(float(hist.iloc[-1]), 2)
    try:
        intraday = t_obj.history(period="5d", interval="5m", prepost=True)
        if intraday is not None and not intraday.empty and "Close" in intraday:
            if isinstance(intraday.columns, pd.MultiIndex):
                intraday.columns = [str(c[0]) for c in intraday.columns]
            c_s = pd.to_numeric(intraday["Close"], errors="coerce").dropna()
            if not c_s.empty and float(c_s.iloc[-1]) > 0:
                cp = round(float(c_s.iloc[-1]), 2)
    except Exception:
        pass

    ipo_y = int(manual_ipo_year) if manual_ipo_year else hist.index[0].year
    ipo_dt_str = f"{ipo_y}年 (手動指定)" if manual_ipo_year else f"{ipo_y}年"
    if not manual_ipo_year:
        try:
            ipo_ts = (t_obj.info or {}).get("firstTradeDateEpochUtc")
            if ipo_ts:
                ipo_dt = datetime.fromtimestamp(float(ipo_ts), tz=timezone.utc).date()
                ipo_y = ipo_dt.year
                ipo_dt_str = str(ipo_dt)
        except Exception:
            pass

    ipo_stem = _P9_STEMS[(ipo_y - 4) % 10]
    ipo_branch = _P9_BRANCHES[(ipo_y - 4) % 12]
    ipo_zodiac = _P9_ZODIAC[(ipo_y - 4) % 12]
    ipo_el = _P9_STEM_EL[ipo_stem]
    bg_desc = f"上市基準 {ipo_dt_str} | 年柱【{ipo_stem}{ipo_branch}・屬{ipo_zodiac}・先天{ipo_el}】"

    w_close = hist.resample("W-SUN").last().dropna()
    w_ret = w_close.pct_change().dropna()
    iso_map = w_ret.groupby(w_ret.index.isocalendar().week).mean().to_dict() if not w_ret.empty else {}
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
        ws = _p9_weekly_bazi(dt, stock_el, ipo_branch, ipo_zodiac)
        if dt <= today_dt:
            sub = hist[hist.index <= pd.Timestamp(dt)]
            rp = round(float(sub.iloc[-1]), 2) if not sub.empty else cp
            prices.append(rp)
            flags.append(True)
            sp = rp
        else:
            iso_w = int(dt.isocalendar()[1])
            hist_wr = float(iso_map.get(iso_w, 0.002))
            if not np.isfinite(hist_wr):
                hist_wr = 0.002
            br_el = ws["m_br_el"]
            elem_force = (dir_rules[stock_el][br_el] * 0.65 + dir_rules[ipo_el][br_el] * 0.35) * w_vol
            clash_drag = -0.25 * w_vol if ws["is_alert"] else 0.0
            mean_rev = (cp - sp) / cp * 0.045 if cp > 0 else 0.0
            step_r = (hist_wr * 0.60) + elem_force + clash_drag + (p9_bias / 4.0) + mean_rev
            sp = round(max(cp * 0.35, sp * (1.0 + step_r)), 2)
            prices.append(sp)
            flags.append(False)

    return prices, flags, cp, ann_vol, ipo_branch, ipo_zodiac, bg_desc


def render_p9_company_dual_track(symbol: str, fallback_spot: float | None = None) -> None:
    tk = str(symbol or "NVDA").upper().strip()
    with st.expander(f"🔥 九紫離火運・{tk} 12個月雙軌能量推演（純公司自身九運背景）", expanded=False):
        c1, c2, c3 = st.columns([1.2, 1.2, 1.6])
        el_opts = ["火", "水", "金", "木", "土"]
        if st.session_state.get("p2_p9_last_tk") != tk:
            st.session_state["p2_p9_last_tk"] = tk
            st.session_state["p2_p9_el"] = _P9_STOCK_DB.get(tk, "火")
        with c1:
            stock_el = st.selectbox("公司產業五行", el_opts, key="p2_p9_el")
        with c2:
            custom_ipo = st.checkbox("手動指定上市年份", value=False, key=f"p2_p9_ipo_chk_{tk}")
        with c3:
            manual_ipo_y = (
                int(st.number_input("上市年份", min_value=1900, max_value=2026, value=1993, key=f"p2_p9_ipo_yr_{tk}"))
                if custom_ipo else None
            )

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

        res = _p9_compute_series(tk, stock_el, suns, today.isoformat(), manual_ipo_y)
        if res is None:
            st.warning(f"暫無法抓取 {tk} 的 5 年週線推演數據（部分 ETF/代碼如 VUAG.L 欄位可能受限）。")
            return
        prices, flags, cp, ann_vol, ipo_branch, ipo_zodiac, bg_desc = res
        disp_px = fallback_spot if (fallback_spot and fallback_spot > 0) else cp
        st.caption(f"{bg_desc} | 參考現價：${disp_px:.2f} | 年化波幅：±{ann_vol * 100:.1f}%")

        ymin, ymax = min(prices) * 0.90, max(prices) * 1.15

        def _draw_track(sub_bounds, title_txt):
            s_start, s_end = sub_bounds[0]["st"], sub_bounds[-1]["nst"]
            idx_list = [i for i, d in enumerate(suns) if s_start <= d < s_end]
            if not idx_list:
                return
            sub_d = [suns[i] for i in idx_list]
            sub_p = [prices[i] for i in idx_list]
            sub_f = [flags[i] for i in idx_list]

            plt.rcParams["font.sans-serif"] = [
                "Noto Sans CJK SC", "Noto Sans CJK TC", "Arial Unicode MS",
                "Microsoft YaHei", "SimHei", "DejaVu Sans",
            ]
            fig, ax = plt.subplots(figsize=(17.5, 6.2), dpi=130)
            fig.patch.set_facecolor("#0b1324")
            ax.set_facecolor("#0f1b33")
            plt.subplots_adjust(bottom=0.28)

            for b in sub_bounds:
                if b["ym"] == prev_ym:
                    ax.axvspan(b["st"], b["nst"], color="#334155", alpha=0.35)
                elif b["ym"] == curr_ym:
                    ax.axvspan(b["st"], b["nst"], color="#eab308", alpha=0.18)
                ax.axvline(b["st"], color="#64748b", lw=1.2)
            ax.axvline(s_end, color="#64748b", lw=1.2)

            acts_d = [sub_d[k] for k, f in enumerate(sub_f) if f]
            acts_p = [sub_p[k] for k, f in enumerate(sub_f) if f]
            futs_d = ([acts_d[-1]] if acts_d else []) + [sub_d[k] for k, f in enumerate(sub_f) if not f]
            futs_p = ([acts_p[-1]] if acts_d else []) + [sub_p[k] for k, f in enumerate(sub_f) if not f]

            if acts_d:
                ax.plot(acts_d, acts_p, color="#38bdf8", lw=2.6, marker="o", ms=5.5, label="真實歷史週線")
            if len(futs_d) > 1:
                ax.plot(futs_d, futs_p, color="#f87171", lw=2.4, ls="--", marker="D", ms=5.0, label="九運×公司推演")

            for d, p, f in zip(sub_d, sub_p, sub_f):
                ax.annotate(
                    f"${p}",
                    (d, p),
                    xytext=(0, 7),
                    textcoords="offset points",
                    ha="center",
                    fontsize=7.8,
                    color="#bae6fd" if f else "#fecaca",
                )

            ax.set_xticks(sub_d)
            ax.set_xticklabels([str(d.day) for d in sub_d], fontsize=8.5, color="#cbd5e1")
            ax.set_ylim(ymin, ymax)
            ax.tick_params(axis="y", colors="#cbd5e1")
            ax.set_title(title_txt, fontsize=11, fontweight="bold", loc="left", color="#e2e8f0")

            for b in sub_bounds:
                cx = mdates.date2num(b["st"]) + (mdates.date2num(b["nst"]) - mdates.date2num(b["st"])) / 2.0
                ld = _p9_weekly_bazi(b["mid"], stock_el, ipo_branch, ipo_zodiac)
                ax.text(cx, -0.12, b["r2"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=8.0, color="#7dd3fc")
                ax.text(cx, -0.22, ld["tag"], transform=ax.get_xaxis_transform(), ha="center", va="center", fontsize=7.8, color="#fca5a5" if ld["is_alert"] else "#86efac")

            ax.grid(True, axis="y", ls="--", alpha=0.22, color="#94a3b8")
            ax.legend(loc="upper left", fontsize=8.2, facecolor="#0f1b33", edgecolor="#334155", labelcolor="#e2e8f0")
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)

        _draw_track(bounds[:6], f"上軌（前 6 個月）：{bounds[0]['ym']} ~ {bounds[5]['ym']}")
        _draw_track(bounds[6:], f"下軌（後 6 個月）：{bounds[6]['ym']} ~ {bounds[11]['ym']}")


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
    """拉取实时行情、历史K线、财报基本面指标与期权链。"""
    if yf is None:
        return {}
    out: dict = {}
    try:
        tk = yf.Ticker(sym)
        hist = tk.history(period="6mo", interval="1d", auto_adjust=False)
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
    if score >= 62.0:
        light_state = "GREEN"
        status_label = "绿灯·适合进场"
    elif score >= 46.0:
        light_state = "YELLOW"
        status_label = "黄灯·谨慎观望/分批"
    else:
        light_state = "RED"
        status_label = "红灯·暂不适合进场"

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
            st.plotly_chart(fig, width="stretch", key=chart_key)
        with c_side:
            st.markdown(right_side_html, unsafe_allow_html=True)
    else:
        st.plotly_chart(fig, width="stretch", key=chart_key)

    st.markdown(f"<div class='factor-action-bar' style='font-size:17px;'>📌 <b>操盘联动结论：</b>{summary_text}</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


def _render_ticker_selector_bar(sym: str) -> None:
    options = list(dict.fromkeys([sym] + QUICK_TICKERS))
    cur_idx = options.index(sym) if sym in options else 0
    sel_key = f"p2_quick_ticker_sel_{sym}"
    inp_key = f"p2_custom_ticker_inp_{sym}"

    def _on_pick_change() -> None:
        new_sym = str(st.session_state.get(sel_key) or "").upper().strip()
        if new_sym and new_sym != sym:
            st.session_state["p2_active_ticker"] = new_sym
            st.session_state["selected_ticker"] = new_sym
            bump_calc_nonce()

    c_sel, c_inp, c_btn = st.columns([2.0, 2.2, 1.2])
    with c_sel:
        st.selectbox(
            "快捷切换标的（选择即切换）",
            options=options,
            index=cur_idx,
            key=sel_key,
            on_change=_on_pick_change,
        )
    with c_inp:
        typed = st.text_input("或输入股票/ETF代码", value="", placeholder=f"当前: {sym}，输入新代码如 NVDA", key=inp_key).upper().strip()
    with c_btn:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("切换标的", key=f"p2_switch_ticker_btn_{sym}", width="stretch"):
            picked = str(st.session_state.get(sel_key) or "").upper().strip()
            target_sym = typed if typed else picked
            if target_sym and target_sym != sym:
                st.session_state["p2_active_ticker"] = target_sym
                st.session_state["selected_ticker"] = target_sym
                bump_calc_nonce()
                st.rerun()


@st.fragment(run_every=REFRESH_INTERVAL_SEC)
def render_14_factor_radar_page(*args, **kwargs) -> None:
    sym = str(
        st.session_state.get("p2_active_ticker")
        or st.session_state.get("selected_ticker")
        or kwargs.get("symbol")
        or "NVDA"
    ).upper().strip()

    st.markdown(f"### 📊 21因子多维雷达监控 — **{sym}**")
    _render_ticker_selector_bar(sym)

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

    if isinstance(m, dict) and m:
        for _p_key in ("currentPrice", "regularMarketPrice", "last_price", "close", "price"):
            if m.get("price") in (None, "") and m.get(_p_key) not in (None, ""):
                m["price"] = m.get(_p_key)
                break
        for _alias_map in [
            ("rev_growth", ("rev_growth", "revenue_growth", "revenueGrowth", "revGrowth")),
            ("earn_growth", ("earn_growth", "earnings_growth", "earningsGrowth", "epsGrowth")),
            ("roe", ("roe", "returnOnEquity", "return_on_equity")),
            ("fcf_margin", ("fcf_margin", "freeCashflow", "free_cash_flow", "fcfMargin")),
        ]:
            _dst, _srcs = _alias_map
            if m.get(_dst) in (None, "", 0, 0.0):
                for _sk in _srcs:
                    if m.get(_sk) not in (None, "", 0, 0.0):
                        m[_dst] = m.get(_sk)
                        break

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

    # 个股选择栏之后、基本面因子之前：插入纯公司自身九紫离火运 12 个月双轨走势
    render_p9_company_dual_track(sym, fallback_spot=spot)

    chg_pct = ((spot - prev) / prev * 100.0) if prev else 0.0
    ma20 = _to_num(m.get("ma20"), spot * 1.01)
    ma50 = _to_num(m.get("ma50"), spot * 1.03)
    ma200 = _to_num(m.get("ma200"), spot * 0.95)
    hi52 = _to_num(m.get("hi52"), spot * 1.20)
    lo52 = _to_num(m.get("lo52"), spot * 0.80)
    rsi14 = _to_num(m.get("rsi"), 50.0)
    pe_val = _to_num(m.get("pe"), 22.0)
    ann_vol = _to_num(m.get("annual_vol"), 0.35)

    start_after_key, min_start_key = _compute_dynamic_exp_keys(now_dt.date())
    cols_data = []
    try:
        cols_data, _, _, _, _, _ = pull_and_filter_real_expirations(
            sym,
            spot,
            max_cols=8,
            start_after_day_key=start_after_key,
            min_start_day_key=min_start_key,
            annual_vol=ann_vol,
        )
    except Exception:
        cols_data = []

    if not cols_data and isinstance(yf_snap.get("cols_data"), list):
        cols_data = yf_snap["cols_data"]

    cw_val = round(spot * 1.06, 2)
    pw_val = round(spot * 0.94, 2)
    opt_src_label = "期权墙参考"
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
            opt_src_label = "真实期权链"
        if p_walls:
            pw_val = round(float(sum(p_walls) / len(p_walls)), 2)
            opt_src_label = "真实期权链"
        if c_walls or p_walls:
            win_status = f"实盘期权结构（{len(cols_data)}档到期）"

    bundle = None
    if callable(globals().get("compute_14_factors_bundle")):
        try:
            bundle = globals()["compute_14_factors_bundle"](sym, m, cols_data, natal, er_info)
        except TypeError:
            try:
                bundle = globals()["compute_14_factors_bundle"](sym, m, cols_data)
            except Exception:
                bundle = None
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
            "b1_pct": -2.5,
            "b2_pct": -5.0,
            "b3_pct": -8.0,
            "trail_pct": 8.0,
            "vol_tier": "高波动" if ann_vol >= 0.45 else ("常规波动" if ann_vol >= 0.22 else "低波动"),
            "d2_src": opt_src_label,
            "d2_cw": cw_val,
            "d2_pw": pw_val,
            "cur_lunar": {"r3": "当前节气", "r5": "顺势观察", "r4": "关注量能", "r6": "控制仓位"},
            "scores": {
                "pe_score": round(max(20.0, min(90.0, 80.0 - max(pe_val - 15.0, 0.0) * 1.2)), 1),
                "rsi_score": round(max(20.0, min(90.0, 100.0 - abs(rsi14 - 55.0) * 1.1)), 1),
                "ma_score": round(max(20.0, min(90.0, 55.0 + trend_bias)), 1),
                "range52_score": round(max(20.0, min(90.0, ((spot - lo52) / max(hi52 - lo52, 1e-6)) * 100.0)), 1),
                "f1_fund": 55.0, "f2_macro": 55.0, "f3_val": 55.0, "f4_chip": 55.0,
                "f5_tech": 55.0, "f6_wuxing": 55.0, "f7_season": 55.0, "f8_opt": 55.0,
                "f9_news": 55.0, "f10_er": 55.0, "f11_peer": 55.0, "f12_lvl": 55.0,
                "f13_vol": 55.0, "f14_ev": 58.0,
            },
            "metrics": {
                "rev_growth": _to_num(m.get("rev_growth"), 0.0),
                "earn_growth": _to_num(m.get("earn_growth"), 0.0),
                "roe": _to_num(m.get("roe"), 0.0),
                "fcf_margin": _to_num(m.get("fcf_margin"), 0.0),
                "pe": pe_val,
                "tgt_px": _to_num(m.get("tgt_px"), round(spot * 1.08, 2)),
                "vol_ratio": _to_num(m.get("vol_ratio"), 1.0),
                "ma20": ma20,
                "ma50": ma50,
                "ma200": ma200,
                "rsi": rsi14,
                "lo52": lo52,
                "hi52": hi52,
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
    for mk, mv in {
        "rev_growth": 0.0, "earn_growth": 0.0, "roe": 0.0, "fcf_margin": 0.0,
        "pe": pe_val, "tgt_px": _to_num(m.get("tgt_px"), round(spot * 1.08, 2)), "vol_ratio": _to_num(m.get("vol_ratio"), 1.0),
        "ma20": ma20, "ma50": ma50, "ma200": ma200, "rsi": rsi14,
        "lo52": lo52, "hi52": hi52,
    }.items():
        mt.setdefault(mk, mv)

    mt["ma20"] = _to_num(m.get("ma20"), mt.get("ma20", ma20))
    mt["ma50"] = _to_num(m.get("ma50"), mt.get("ma50", ma50))
    mt["ma200"] = _to_num(m.get("ma200"), mt.get("ma200", ma200))
    mt["rsi"] = _to_num(m.get("rsi"), mt.get("rsi", rsi14))
    mt["pe"] = _to_num(m.get("pe"), mt.get("pe", pe_val))
    mt["tgt_px"] = _to_num(m.get("tgt_px"), mt.get("tgt_px", round(spot * 1.08, 2)))
    mt["vol_ratio"] = _to_num(m.get("vol_ratio"), mt.get("vol_ratio", 1.0))
    mt["lo52"] = _to_num(m.get("lo52"), mt.get("lo52", lo52))
    mt["hi52"] = _to_num(m.get("hi52"), mt.get("hi52", hi52))

    for src_d in (m, natal, er_info):
        if isinstance(src_d, dict):
            for k_alias, mt_k in [
                ("rev_growth", "rev_growth"),
                ("revenue_growth", "rev_growth"),
                ("revenueGrowth", "rev_growth"),
                ("earn_growth", "earn_growth"),
                ("earnings_growth", "earn_growth"),
                ("earningsGrowth", "earn_growth"),
                ("roe", "roe"),
                ("returnOnEquity", "roe"),
                ("fcf_margin", "fcf_margin"),
                ("freeCashflow", "fcf_margin"),
                ("vol_ratio", "vol_ratio"),
            ]:
                if src_d.get(k_alias) not in (None, "", 0, 0.0) and _to_num(mt.get(mt_k), 0.0) == 0.0:
                    val_f = _to_num(src_d.get(k_alias), 0.0)
                    if abs(val_f) <= 1.5 and mt_k in ("rev_growth", "earn_growth", "roe", "fcf_margin"):
                        val_f = round(val_f * 100.0, 1)
                    mt[mt_k] = round(val_f, 1)

    if any(_to_num(mt.get(x), 0.0) != 0.0 for x in ("rev_growth", "earn_growth", "roe", "fcf_margin")):
        fund_raw = 50.0 + _to_num(mt.get("rev_growth"), 0.0) * 0.4 + _to_num(mt.get("roe"), 0.0) * 0.35 + _to_num(mt.get("fcf_margin"), 0.0) * 0.25
        scores["f1_fund"] = round(float(np.clip(fund_raw, 20.0, 92.0)), 1)

    opt_call_oi = 0.0
    opt_put_oi = 0.0
    opt_iv_list = []
    if isinstance(cols_data, (list, tuple)) and len(cols_data) > 0:
        for col in cols_data:
            if not isinstance(col, dict):
                continue
            opt_call_oi += _to_num(col.get("call_oi") or col.get("total_call_oi"), 0.0)
            opt_put_oi += _to_num(col.get("put_oi") or col.get("total_put_oi"), 0.0)
            iv_v = _to_num(col.get("iv") or col.get("implied_volatility"), 0.0)
            if iv_v > 0:
                opt_iv_list.append(iv_v * 100.0 if iv_v <= 2.0 else iv_v)

    bundle["d2_cw"] = cw_val
    bundle["d2_pw"] = pw_val
    bundle["d2_src"] = opt_src_label
    bundle["window_status"] = win_status

    if (opt_call_oi + opt_put_oi) > 0:
        pcr_val = opt_put_oi / max(opt_call_oi, 1.0)
        opt_score = round(max(20.0, min(90.0, 75.0 - (pcr_val - 0.85) * 30.0)), 1)
        scores["f8_opt"] = opt_score
        bundle["opt_pcr"] = round(pcr_val, 2)
        bundle["opt_call_oi"] = int(opt_call_oi)
        bundle["opt_put_oi"] = int(opt_put_oi)

    if opt_iv_list:
        avg_iv = round(float(sum(opt_iv_list) / len(opt_iv_list)), 1)
        bundle["opt_iv"] = avg_iv
        scores["f13_vol"] = round(max(20.0, min(90.0, 82.0 - max(avg_iv - 25.0, 0.0) * 1.1)), 1)

    stock_name = str(
        (bundle.get("name") if isinstance(bundle, dict) else "")
        or (m.get("name") if isinstance(m, dict) else "")
        or sym
    )
    cur_li = (
        bundle.get("cur_lunar")
        if isinstance(bundle, dict) and isinstance(bundle.get("cur_lunar"), dict)
        else {}
    )
    cur_li.setdefault("r3", "当前节气")
    cur_li.setdefault("r5", "顺势观察")
    cur_li.setdefault("r4", "关注量能")
    cur_li.setdefault("r6", "控制仓位")

    hist_df = (
        bundle.get("hist_df")
        if isinstance(bundle, dict) and isinstance(bundle.get("hist_df"), pd.DataFrame) and not bundle.get("hist_df").empty
        else (yf_snap.get("hist_df") if isinstance(yf_snap.get("hist_df"), pd.DataFrame) else pd.DataFrame())
    )

    f8_data = _build_6m_option_wall_trend(
        symbol=sym,
        spot=spot,
        cols_data=cols_data if isinstance(cols_data, list) else [],
        d2_cw=cw_val,
        d2_pw=pw_val,
        ref_date=now_dt.date(),
    )
    f15_data = _build_1y_us_rates_vs_stock_fig(sym, spot, hist_df, now_dt.date())
    f16_data = _build_volatility_amplitude_ladder(sym, spot, ann_vol, hist_df, float(f8_data.get("call_wall") or cw_val))

    # 01 基本面
    f1 = go.Figure(go.Bar(
        x=["营收增速(%)", "盈利增速(%)", "ROE(%)", "自由现金流率(%)"],
        y=[mt["rev_growth"], mt["earn_growth"], mt["roe"], mt["fcf_margin"]],
        marker_color=["#38bdf8", "#4ade80", "#facc15", "#a78bfa"],
        text=[f"{v:.1f}%" for v in [mt["rev_growth"], mt["earn_growth"], mt["roe"], mt["fcf_margin"]]],
        textposition="outside",
    ))
    _render_single_factor_card(
        1, "基本面因子（营收 / 盈利 / ROE / FCF）", scores["f1_fund"], sym, stock_name, spot, prev, f1,
        f"{sym} 营收增速 {mt['rev_growth']:.1f}%、ROE {mt['roe']:.1f}%，基本面评分 {scores['f1_fund']:.1f}。",
        f"营收 {mt['rev_growth']:+.1f}%｜盈利 {mt['earn_growth']:+.1f}%｜ROE {mt['roe']:.1f}%｜FCF率 {mt['fcf_margin']:.1f}%",
        chart_key=f"p2_f1_{sym}",
    )

    # 02 宏观环境
    f2 = go.Figure(go.Indicator(
        mode="gauge+number", value=scores["f2_macro"],
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": "#38bdf8"},
            "steps": [
                {"range": [0, 45], "color": "#2a0d14"},
                {"range": [45, 65], "color": "#1e293b"},
                {"range": [65, 100], "color": "#0b281c"},
            ],
        },
    ))
    _render_single_factor_card(
        2, "宏观环境因子（利率周期 / 流动性 / 月令）", scores["f2_macro"], sym, stock_name, spot, prev, f2,
        f"当前节气 {cur_li.get('r3', '')}（{cur_li.get('r5', '')}），宏观流动性综合得分 {scores['f2_macro']:.1f}。",
        f"节气：{cur_li.get('r3', '')}｜策论：{cur_li.get('r5', '')}｜宏观得分 {scores['f2_macro']:.1f}",
        chart_key=f"p2_f2_{sym}",
    )

    # 03 估值
    f3 = go.Figure(go.Bar(
        x=["当前市盈率 PE", "基准合理 PE", "当前现价 ($)", "机构目标价 ($)"],
        y=[mt["pe"], 28.0, spot, mt["tgt_px"]],
        marker_color=["#f97316", "#64748b", "#38bdf8", "#4ade80"],
        text=[f"{mt['pe']:.1f}x", "28.0x", f"${spot:.1f}", f"${mt['tgt_px']:.1f}"],
        textposition="outside",
    ))
    upside_pct = ((mt["tgt_px"] / spot - 1.0) * 100.0) if spot > 0 else 0.0
    _render_single_factor_card(
        3, "估值因子（PE 倍数 / 目标价空间）", scores["f3_val"], sym, stock_name, spot, prev, f3,
        f"{sym} 当前 PE {mt['pe']:.1f} 倍，机构一致目标价 ${mt['tgt_px']:.2f}（空间 {upside_pct:+.1f}%）。",
        f"PE {mt['pe']:.1f}x vs 基准 28.0x｜现价 ${spot:.2f} vs 目标价 ${mt['tgt_px']:.2f}（{upside_pct:+.1f}%）",
        chart_key=f"p2_f3_{sym}",
    )

    # 04 筹码资金
    f4 = go.Figure()
    if not hist_df.empty and "Volume" in hist_df.columns:
        dt_lbl = pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d")
        vols = pd.to_numeric(hist_df["Volume"], errors="coerce").fillna(0)
        f4.add_trace(go.Bar(x=dt_lbl, y=vols / 1e6, name="成交量(百万股)", marker_color="#38bdf8"))
        f4.update_xaxes(type="category", tickmode="auto", nticks=8)
    _render_single_factor_card(
        4, "筹码与资金因子（量比 / 成交量分布）", scores["f4_chip"], sym, stock_name, spot, prev, f4,
        f"今日量比 {mt['vol_ratio']:.2f}x（相对20日均量），资金承接评分 {scores['f4_chip']:.1f}。",
        f"量比 {mt['vol_ratio']:.2f}x｜历史样本 {len(hist_df)} 根｜资金得分 {scores['f4_chip']:.1f}",
        chart_key=f"p2_f4_{sym}",
    )

    # 05 技术面
    f5 = go.Figure()
    if not hist_df.empty and "Close" in hist_df.columns:
        dt_lbl = pd.to_datetime(hist_df["Date"]).dt.strftime("%m/%d")
        cls_s = pd.to_numeric(hist_df["Close"], errors="coerce")
        f5.add_trace(go.Scatter(x=dt_lbl, y=cls_s, mode="lines", name="收盘价", line=dict(color="#38bdf8", width=2.8)))
        f5.add_hline(y=mt["ma20"], line=dict(color="#facc15", dash="dash"), annotation_text=f"MA20 ${mt['ma20']:.1f}")
        f5.add_hline(y=mt["ma50"], line=dict(color="#4ade80", dash="dot"), annotation_text=f"MA50 ${mt['ma50']:.1f}")
        f5.update_xaxes(type="category", tickmode="auto", nticks=8)
    _render_single_factor_card(
        5, "技术面因子（均线排列 / RSI14 动量）", scores["f5_tech"], sym, stock_name, spot, prev, f5,
        f"MA20 ${mt['ma20']:.1f} / MA50 ${mt['ma50']:.1f} / MA200 ${mt['ma200']:.1f}，RSI(14)={mt['rsi']:.1f}。",
        f"MA20 ${mt['ma20']:.1f}｜MA50 ${mt['ma50']:.1f}｜MA200 ${mt['ma200']:.1f}｜RSI14 {mt['rsi']:.1f}",
        chart_key=f"p2_f5_{sym}",
    )

    # 06 五行节气
    if callable(build_6m_option_monitoring_fig):
        fig_6m_f6, trend_sig_f6, banner_6m_f6 = build_6m_option_monitoring_fig(
            symbol=sym,
            stock_elem=natal.get("element", "木"),
            spot_price=spot,
            annual_vol=ann_vol,
            natal_branches=natal.get("natal_branches", ()),
        )
    else:
        fig_6m_f6, trend_sig_f6, banner_6m_f6 = go.Figure(), f8_data["trend_label"], f8_data["banner_html"]
    _render_single_factor_card(
        6, f"五行节气因子（{natal.get('wuxing_positioning', '顺势观察')} · 6个月监控期权走势）", scores["f6_wuxing"], sym, stock_name, spot, prev, fig_6m_f6,
        f"6个月监控期权走势判定：{trend_sig_f6}；{cur_li.get('r4', '')}，{cur_li.get('r6', '')}。",
        f"标的五行：{natal.get('element', '木')}｜定位：{natal.get('wuxing_positioning', '顺势观察')}｜走势：{trend_sig_f6}",
        chart_key=f"p2_f6_{sym}",
        extra_html=banner_6m_f6,
    )

    # 07 季节规律
    if callable(build_12m_holiday_cycle_fig):
        f7 = build_12m_holiday_cycle_fig(
            sym,
            natal.get("element", "木"),
            spot,
            annual_vol=ann_vol,
            natal_branches=natal.get("natal_branches", ()),
        )
    else:
        f7 = go.Figure()
    _render_single_factor_card(
        7, "季节规律因子（12个月随月五行与假期周期）", scores["f7_season"], sym, stock_name, spot, prev, f7,
        f"未来12个月随月五行与节假日流动性分布（当前季节因子得分 {scores['f7_season']:.1f}）。",
        f"当前月份：{now_dt.strftime('%Y-%m')}｜季节因子得分 {scores['f7_season']:.1f}",
        chart_key=f"p2_f7_{sym}",
    )

    # 08 6个月期权多空墙
    _render_single_factor_card(
        8, f"期权多空墙因子（6个月走势监控 · {f8_data['trend_label']}）", scores["f8_opt"], sym, stock_name, spot, prev, f8_data["fig"],
        f8_data["summary_text"],
        f"{f8_data['src_tag']}｜{f8_data['trend_label']}（差值 {f8_data['delta_trend']:+.2f}）｜Call墙 ${f8_data['call_wall']:.2f} / Put墙 ${f8_data['put_wall']:.2f}",
        chart_key=f"p2_f8_6m_{sym}",
        extra_html=f8_data["banner_html"],
    )

    # 09 新闻舆情
    n_items = bundle.get("news_items") or [{"title": f"{sym} 暂无最新头条", "score": 0.0}]
    f9 = go.Figure(go.Bar(
        y=[str(it.get("title", ""))[:32] for it in n_items[:6]],
        x=[float(it.get("score", 0.0)) for it in n_items[:6]],
        orientation="h",
        marker_color=["#4ade80" if float(it.get("score", 0.0)) > 0 else ("#f87171" if float(it.get("score", 0.0)) < 0 else "#94a3b8") for it in n_items[:6]],
    ))
    _render_single_factor_card(
        9, "新闻舆情因子（近期头条情绪打分）", scores["f9_news"], sym, stock_name, spot, prev, f9,
        f"最新头条：{str(n_items[0].get('title', ''))[:48]}（舆情综合评分 {scores['f9_news']:.1f}）。",
        f"头条数 {len(n_items)} 条｜最新：{str(n_items[0].get('title', ''))[:38]}",
        chart_key=f"p2_f9_{sym}",
    )

    # 10 财报周期
    raw_moves = er_info.get("hist_moves")
    er_moves: list[tuple[str, float]] = []
    if isinstance(raw_moves, (list, tuple)):
        for item in raw_moves:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                val_f = _parse_float_clean(item[1])
                if val_f is not None:
                    er_moves.append((str(item[0]), float(val_f)))
    if not er_moves:
        er_moves = [("Q1", 4.0), ("Q2", -2.0), ("Q3", 5.0), ("Q4", 3.0)]
    f10 = go.Figure(go.Bar(
        x=[x[0] for x in er_moves],
        y=[x[1] for x in er_moves],
        marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in er_moves],
        text=[f"{x[1]:+.1f}%" for x in er_moves],
        textposition="outside",
    ))
    er_note = f"距下次财报（{er_info.get('next_date')}）剩 {er_info.get('days_until')} 天。" if er_info.get("next_date") else "近期暂无临近财报窗口。"
    _render_single_factor_card(
        10, "财报周期因子（历史 EPS 惊喜与下期倒计时）", scores["f10_er"], sym, stock_name, spot, prev, f10,
        f"{er_note} 财报波动风险评分 {scores['f10_er']:.1f}。",
        f"{er_note}｜历史季报波动 {len(er_moves)} 期",
        chart_key=f"p2_f10_{sym}",
    )

    # 11 关联股联动
    c_p_in1, c_p_in2 = st.columns([3.5, 1.2])
    peers_list = bundle.get("peers_list") or list(DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"]))
    peers_in = c_p_in1.text_input("自定义关联对比股（逗号分隔）", value=",".join(peers_list), key=f"p2_f14_peers_in_{sym}")
    with c_p_in2:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        if st.button("更新关联股", key=f"p2_f14_peers_btn_{sym}", width="stretch"):
            parsed_p = [x.strip().upper() for x in peers_in.split(",") if x.strip()]
            if parsed_p:
                st.session_state.setdefault("p2_custom_peers_map", {})[sym] = parsed_p[:4]
            else:
                st.session_state.get("p2_custom_peers_map", {}).pop(sym, None)
            bump_calc_nonce()
            st.rerun()

    p_rows = bundle.get("peer_rows") or [(p, 0.0) for p in DEFAULT_SUPPLY_CHAIN_PEERS.get(sym, ["SPY", "QQQ"])]
    f11 = go.Figure(go.Bar(
        x=[x[0] for x in p_rows],
        y=[x[1] for x in p_rows],
        marker_color=["#4ade80" if x[1] >= 0 else "#f87171" for x in p_rows],
        text=[f"{x[1]:+.2f}%" for x in p_rows],
        textposition="outside",
    ))
    _render_single_factor_card(
        11, "关联股与供应链联动因子（同板块强弱对比）", scores["f11_peer"], sym, stock_name, spot, prev, f11,
        f"关联标的 {', '.join([x[0] for x in p_rows])} 日内联动评分 {scores['f11_peer']:.1f}。",
        f"对比标的：{', '.join([f'{x[0]}({x[1]:+.2f}%)' for x in p_rows])}",
        chart_key=f"p2_f11_{sym}",
    )

    # 12 关键价位
    b1_p = float(bundle.get("b1_pct", -2.5))
    b2_p = float(bundle.get("b2_pct", -5.0))
    b3_p = float(bundle.get("b3_pct", -8.0))
    f12 = go.Figure(go.Bar(
        x=["52周最低", "买3深水", "买2承接", "买1基准", "当前现价", "52周最高"],
        y=[
            mt["lo52"],
            round(spot * (1 + b3_p / 100.0), 2),
            round(spot * (1 + b2_p / 100.0), 2),
            round(spot * (1 + b1_p / 100.0), 2),
            spot,
            mt["hi52"],
        ],
        marker_color=["#64748b", "#be123c", "#ea580c", "#0284c7", "#facc15", "#4ade80"],
    ))
    _render_single_factor_card(
        12, "关键价位因子（52周高低点与三档挂单阶梯）", scores["f12_lvl"], sym, stock_name, spot, prev, f12,
        f"52周区间 ${mt['lo52']:.1f} ~ ${mt['hi52']:.1f}，关键位防守评分 {scores['f12_lvl']:.1f}。",
        f"52周 ${mt['lo52']:.1f}~${mt['hi52']:.1f}｜买1 ${spot*(1+b1_p/100):.2f} / 买2 ${spot*(1+b2_p/100):.2f} / 买3 ${spot*(1+b3_p/100):.2f}",
        chart_key=f"p2_f12_{sym}",
    )

    # 13 波动率
    daily_vol_pct = (ann_vol / np.sqrt(252.0)) * 100.0
    weekly_vol_pct = (ann_vol / np.sqrt(52.0)) * 100.0
    trail_p = float(bundle.get("trail_pct", 8.0))
    f13 = go.Figure(go.Bar(
        x=["日均波动(%)", "周均波动(%)", "年化波动(%)", "建议移动止损(%)"],
        y=[round(daily_vol_pct, 2), round(weekly_vol_pct, 2), round(ann_vol * 100.0, 1), trail_p],
        marker_color=["#38bdf8", "#818cf8", "#f97316", "#4ade80"],
        text=[f"{daily_vol_pct:.2f}%", f"{weekly_vol_pct:.2f}%", f"{ann_vol*100:.1f}%", f"{trail_p:.1f}%"],
        textposition="outside",
    ))
    _render_single_factor_card(
        13, f"波动率因子（{bundle.get('vol_tier', '常规波动')} · 动态止损参数）", scores["f13_vol"], sym, stock_name, spot, prev, f13,
        f"年化波动率 {ann_vol*100:.1f}%（{bundle.get('vol_tier', '常规波动')}），建议剩余底仓 Trailing Stop 设为 {trail_p:.1f}%。",
        f"波动档位：{bundle.get('vol_tier', '常规波动')}｜日波 {daily_vol_pct:.2f}%｜年化 {ann_vol*100:.1f}%｜止损 {trail_p:.1f}%",
        chart_key=f"p2_f13_{sym}",
    )

    # 14 14因子综合共振
    comp_score = float(bundle.get("composite_score", 58.0))
    f14 = go.Figure(go.Indicator(
        mode="number+delta",
        value=comp_score,
        delta={"reference": 60.0},
        title={"text": f"{sym} 14因子综合共振分"},
    ))
    _render_single_factor_card(
        14, "重大事件与多因子综合共振因子", scores["f14_ev"], sym, stock_name, spot, prev, f14,
        f"综合所有14项因子后给出：{bundle.get('window_status', '观察窗口')}（建议严格按三档分批挂单执行）。",
        f"综合均分 {comp_score:.1f}（基准60.0，差值 {comp_score-60.0:+.1f}）｜状态：{bundle.get('window_status', '观察窗口')}",
        chart_key=f"p2_f14_{sym}",
    )

    # 15 新图：美国近1年利率走势与股市涨跌影响
    _render_single_factor_card(
        15, "美国近1年利率走势与股市涨跌影响图", f15_data["score"], sym, stock_name, spot, prev, f15_data["fig"],
        f15_data["summary"],
        f15_data["readout"],
        chart_key=f"p2_f15_rates_{sym}",
    )

    # 16 新图：历史股价波动幅度分层
    _render_single_factor_card(
        16, "历史股价波动幅度分层图（挂单 & 18周进出场参考）", f16_data["score"], sym, stock_name, spot, prev, f16_data["fig"],
        f16_data["summary"],
        f16_data["readout"],
        chart_key=f"p2_f16_vol_ladder_{sym}",
        right_side_html=f16_data["right_panel_html"],
    )

    # 17 新图：期权结构与做市商定位
    max_pain_px = round((float(f8_data["call_wall"]) + float(f8_data["put_wall"])) * 0.5, 2)
    gex_val = round(((float(f8_data["call_wall"]) - spot) - (spot - float(f8_data["put_wall"]))) / max(spot, 1.0) * 100.0, 2)
    f17 = go.Figure(go.Bar(
        x=["Put 墙支撑", "Max Pain 磁力", "当前现价", "Call 墙阻力"],
        y=[float(f8_data["put_wall"]), max_pain_px, spot, float(f8_data["call_wall"])],
        marker_color=["#f59e0b", "#a78bfa", "#facc15", "#38bdf8"],
        text=[f"${float(f8_data['put_wall']):.2f}", f"${max_pain_px:.2f}", f"${spot:.2f}", f"${float(f8_data['call_wall']):.2f}"],
        textposition="outside",
    ))
    f17_score = 64.0 if gex_val >= 0 else 45.0
    _render_single_factor_card(
        17, "期权结构与做市商定位因子（Gamma / GEX & Max Pain）", f17_score, sym, stock_name, spot, prev, f17,
        f"Max Pain 约 ${max_pain_px:.2f}，多空墙偏度 {gex_val:+.2f}%；{'偏正Gamma震荡吸筹' if gex_val >= 0 else '偏负Gamma波动放大'}。",
        f"Put墙 ${float(f8_data['put_wall']):.2f}｜MaxPain ${max_pain_px:.2f}｜Call墙 ${float(f8_data['call_wall']):.2f}｜偏度 {gex_val:+.2f}%",
        chart_key=f"p2_f17_gex_{sym}",
    )

    # 18 新图：成交量结构与资金承接
    vwap_est = round((spot + float(mt["ma20"])) * 0.5, 2)
    rvol_v = float(mt["vol_ratio"])
    f18 = go.Figure(go.Bar(
        x=["相对量能 RVOL", "VWAP 参考价", "当前现价"],
        y=[rvol_v, vwap_est, spot],
        marker_color=["#38bdf8", "#facc15", "#4ade80"],
        text=[f"{rvol_v:.2f}x", f"${vwap_est:.2f}", f"${spot:.2f}"],
        textposition="outside",
    ))
    f18_score = 65.0 if (rvol_v >= 1.1 and spot >= vwap_est * 0.99) else (46.0 if rvol_v >= 1.3 and spot < vwap_est * 0.98 else 55.0)
    _render_single_factor_card(
        18, "成交量结构与资金承接因子（RVOL & VWAP 偏离）", f18_score, sym, stock_name, spot, prev, f18,
        f"当前量比 {rvol_v:.2f}x，VWAP 参考价约 ${vwap_est:.2f}；{'量价配合偏强' if spot >= vwap_est else '位于参考均价下方需防承接不足'}。",
        f"RVOL {rvol_v:.2f}x｜VWAP参考 ${vwap_est:.2f}｜现价 ${spot:.2f}",
        chart_key=f"p2_f18_rvol_{sym}",
    )

    # 19 新图：美元指数与相对强弱
    chg_now_pct = ((spot - prev) / prev * 100.0) if prev > 0 else 0.0
    dxy_ref = 104.2
    rel_spread = round(chg_now_pct - 0.25, 2)
    f19 = go.Figure(go.Bar(
        x=[f"{sym} 日内涨跌(%)", "大盘基准参考(%)", "相对超额(%)"],
        y=[round(chg_now_pct, 2), 0.25, rel_spread],
        marker_color=["#38bdf8", "#94a3b8", "#4ade80" if rel_spread >= 0 else "#f87171"],
        text=[f"{chg_now_pct:+.2f}%", "+0.25%", f"{rel_spread:+.2f}%"],
        textposition="outside",
    ))
    f19_score = round(float(np.clip(55.0 + rel_spread * 4.0, 25.0, 85.0)), 1)
    _render_single_factor_card(
        19, "美元指数（DXY）与跨市场相对强弱因子", f19_score, sym, stock_name, spot, prev, f19,
        f"美元参考 {dxy_ref:.1f}，{sym} 相对基准超额 {rel_spread:+.2f}%；{'跑赢基准偏强' if rel_spread >= 0 else '相对走弱注意逆风'}。",
        f"DXY参考 {dxy_ref:.1f}｜{sym} {chg_now_pct:+.2f}%｜相对强弱 {rel_spread:+.2f}%",
        chart_key=f"p2_f19_dxy_{sym}",
    )

    # 20 新图：日历与结算窗口
    day_of_m = now_dt.day
    is_opex_week = 14 <= day_of_m <= 21
    win_label = "期权结算/调仓窗口" if is_opex_week else "常规交易窗口"
    f20 = go.Figure(go.Indicator(
        mode="gauge+number",
        value=float(day_of_m),
        title={"text": f"{now_dt.strftime('%Y-%m')} 月内日期进度"},
        gauge={"axis": {"range": [1, 31]}, "bar": {"color": "#facc15" if is_opex_week else "#38bdf8"}},
    ))
    f20_score = 48.0 if is_opex_week else 63.0
    _render_single_factor_card(
        20, "日历与结算窗口因子（期权月结/季结 & 资金流窗口）", f20_score, sym, stock_name, spot, prev, f20,
        f"当前处于 {win_label}（{now_dt.strftime('%Y-%m-%d')}），{'结算周注意波动放大与插针' if is_opex_week else '流动性相对平稳'}。",
        f"日期 {now_dt.strftime('%Y-%m-%d')}｜窗口：{win_label}｜财报：{er_info.get('next_date') or '无近期'}",
        chart_key=f"p2_f20_cal_{sym}",
    )

    # 21 新图：仓位与回撤缓冲
    hi52_v = max(float(mt["hi52"]), spot)
    dd_from_hi_pct = ((spot - hi52_v) / hi52_v * 100.0) if hi52_v > 0 else 0.0
    f21 = go.Figure(go.Bar(
        x=["距52周高点回撤(%)", "18周中度进场(%)", "18周大幅进场(%)", "建议移动止损(%)"],
        y=[round(dd_from_hi_pct, 2), f16_data["payload_18w_levels"]["moderate_dn_pct"], f16_data["payload_18w_levels"]["large_dn_pct"], -abs(trail_p)],
        marker_color=["#f87171", "#facc15", "#38bdf8", "#4ade80"],
        text=[
            f"{dd_from_hi_pct:.1f}%",
            f"{f16_data['payload_18w_levels']['moderate_dn_pct']:.2f}%",
            f"{f16_data['payload_18w_levels']['large_dn_pct']:.2f}%",
            f"-{abs(trail_p):.1f}%",
        ],
        textposition="outside",
    ))
    f21_score = round(float(np.clip(55.0 + abs(dd_from_hi_pct) * 0.6, 35.0, 80.0)), 1)
    _render_single_factor_card(
        21, "仓位与回撤缓冲因子（18周进出场风控参考）", f21_score, sym, stock_name, spot, prev, f21,
        f"当前距52周高点回撤 {dd_from_hi_pct:.1f}%，已同步18周进出场分档与移动止损 -{abs(trail_p):.1f}%。",
        f"距52周高 {dd_from_hi_pct:.1f}%｜18周挂单 {f16_data['payload_18w_levels']['moderate_dn_pct']:.2f}% / {f16_data['payload_18w_levels']['large_dn_pct']:.2f}%｜止损 -{abs(trail_p):.1f}%",
        chart_key=f"p2_f21_pos_{sym}",
    )

    _sync_18w_window_payload_for_p3(
        symbol=sym,
        spot=spot,
        bundle=bundle,
        er_info=er_info,
        f8_data=f8_data,
        cols_data=cols_data if isinstance(cols_data, list) else [],
        vol_ladder_levels=f16_data["payload_18w_levels"],
    )
