from __future__ import annotations

from datetime import date, datetime, timedelta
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


# ==================== 第 3 页独立常量与历法推算 ====================

P3_CACHE_TTL_SEC = 600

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
    "CEG": "2022-02-02",
    "NG.L": "1990-01-01",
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
_P3_WUXING_XI_JI = {
    "木": ("水/木", "金"),
    "火": ("木/火", "水"),
    "土": ("火/土", "木"),
    "金": ("土/金", "火"),
    "水": ("金/水", "土"),
}


def _p3_inject_fallback_css() -> None:
    """确保第 3 页在单独运行或主样式未覆盖时，仍具备完整的深色卡片、Trading 212 面板与矩阵表格样式。"""
    st.markdown(
        """
        <style>
        .sa-kpi-card {
            background: #0f172a;
            border: 1px solid #1e293b;
            border-radius: 8px;
            padding: 10px 12px;
            text-align: center;
            margin-top: 6px;
        }
        .sa-kpi-label {
            color: #94a3b8;
            font-size: 13px;
            font-weight: 700;
        }
        .sa-kpi-val {
            color: #f8fafc;
            font-size: 20px;
            font-weight: 900;
            margin-top: 2px;
        }
        .sa-sub-header {
            background: #0f172a;
            border-left: 4px solid #38bdf8;
            border-radius: 6px;
            padding: 10px 14px;
            margin: 14px 0 8px 0;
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
            padding: 12px;
        }
        .sa-vol-card {
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 8px;
            padding: 10px 12px;
            margin-bottom: 8px;
        }
        .sa-green-banner {
            background: #052e16;
            border: 1px solid #16a34a;
            color: #86efac;
            padding: 10px 14px;
            border-radius: 6px;
            font-weight: 800;
            margin-top: 6px;
        }
        .sa-red-banner {
            background: #3b0a0a;
            border: 1px solid #dc2626;
            color: #fecaca;
            padding: 10px 14px;
            border-radius: 6px;
            font-weight: 800;
            margin-bottom: 8px;
        }
        .sa-matrix-table {
            width: 100%;
            border-collapse: collapse;
            background: #ffffff;
            color: #0f172a;
            font-size: 13px;
        }
        .sa-matrix-table th, .sa-matrix-table td {
            border: 1px solid #cbd5e1;
            padding: 6px 8px;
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
            font-weight: 800;
        }
        .sa-em-minus {
            background: #fef2f2;
            color: #b91c1c;
            font-weight: 800;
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
    """精确自然月加减，避免固定 30 天造成的月份漂移。"""
    month_idx = (d.year * 12 + (d.month - 1)) + months
    y = month_idx // 12
    m = (month_idx % 12) + 1
    next_month_first = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    last_day = (next_month_first - timedelta(days=1)).day
    return date(y, m, min(d.day, last_day))


def _p3_calc_ganzhi(symbol: str, custom_bday: str = "") -> dict[str, str]:
    sym = str(symbol or "").upper().strip()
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
    wx = _P3_GAN_WUXING.get(gan, "火")
    xi, ji = _P3_WUXING_XI_JI.get(wx, ("木/火", "水"))
    return {
        "bday_str": dt.strftime("%Y-%m-%d"),
        "src_label": src_label,
        "day_pillar": f"{gan}{zhi}",
        "element": wx,
        "xi": xi,
        "ji": ji,
    }


def _p3_month_ganzhi(year: int, month: int) -> str:
    y_gan_idx = (year - 4) % 10
    start_m_gan = ((y_gan_idx % 5) * 2 + 2) % 10
    m_offset = (month - 2) % 12
    return f"{_P3_GAN[(start_m_gan + m_offset) % 10]}{_P3_ZHI[(2 + m_offset) % 12]}月"


# ==================== 第 3 页独立数据与历史波动分档读取 ====================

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
    """
    基于该个股过去 1 年真实历史日线波动幅度统计，通用生成 1/2/3 档低吸比例与独立同比例止盈价：
    - 仓位分配固定为: 第1档 25% | 第2档 25% | 第3档 30%（预留 20% 机动风控金）
    - 每档止盈价 = 该档自身买入价 * (1 + 该档买入回撤比例)
    - 最底部固定附带 -20% 止损标价
    """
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

    stop20_px = round(spot_price * 0.80, 2)
    return {
        "is_live_vol": is_live_vol,
        "tiers": tiers,
        "stop20_px": stop20_px,
        "reserve_pct": 20,
    }


@st.cache_data(ttl=P3_CACHE_TTL_SEC, show_spinner=False)
def _p3_fetch_options_detail(symbol: str, spot_price: float, use_live: bool, nonce: int) -> dict[str, Any]:
    """读取最近及后续最多 8 个到期日的真实期权链数据（墙位、Top3、Max Pain 与预期波动）。"""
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
                                "atm_iv": round(atm_iv * 100.0, 1),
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


def _p3_build_matrix_html(
    spot: float,
    default_top3_calls: list[tuple[float, int]],
    default_top3_puts: list[tuple[float, int]],
    columns_spec: list[dict[str, Any]],
) -> str:
    th_cells = [f"<th>{columns_spec[0]['corner_title']}</th>"]
    for col in columns_spec:
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        th_cells.append(
            f"<th{cls}>"
            f"<div style='font-size:16px; font-weight:900;'>{col['date_label']}</div>"
            f"<div style='font-size:13px; font-weight:600; color:#334155;'>{col['sub_label']}</div>"
            f"<div style='font-size:13px; font-weight:800; color:#1d4ed8;'>{col['cw_label']}</div>"
            f"</th>"
        )

    call_cells = ["<td style='font-weight:800; background:#f8fafc;'>上3档 Call</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist"):
            call_cells.append(f"<td{cls}>—</td>")
        else:
            col_calls = col.get("top3_calls")
            lines = []
            if col_calls:
                for rank_i, (k_px, oi_val) in enumerate(col_calls[:3]):
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 4px; {bg}'>"
                        f"<b>{k_px:g}</b><span>{oi_val:,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.08
                for rank_i, (k_px, base_oi) in enumerate(default_top3_calls[:3]):
                    adj_k = round(k_px + (idx - 3) * (2.5 if spot >= 100 else 1.0), 1)
                    adj_oi = int(base_oi * mult * (1.15 - rank_i * 0.1))
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 4px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            call_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    em_plus_cells = ["<td class='sa-em-plus'>EM +</td>"] + [
        "<td>—</td>" if col.get("is_hist") else f"<td class='sa-em-plus'>EM+ ${col['em_plus']:.2f}</td>"
        for col in columns_spec
    ]
    em_minus_cells = ["<td class='sa-em-minus'>EM -</td>"] + [
        "<td>—</td>" if col.get("is_hist") else f"<td class='sa-em-minus'>EM- ${col['em_minus']:.2f}</td>"
        for col in columns_spec
    ]

    put_cells = ["<td style='font-weight:800; background:#f8fafc;'>下3档 Put</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist"):
            put_cells.append(f"<td{cls}>—</td>")
        else:
            col_puts = col.get("top3_puts")
            lines = []
            if col_puts:
                for rank_i, (k_px, oi_val) in enumerate(col_puts[:3]):
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 4px; {bg}'>"
                        f"<b>{k_px:g}</b><span>{oi_val:,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.07
                for rank_i, (k_px, base_oi) in enumerate(default_top3_puts[:3]):
                    adj_k = round(max(1.0, k_px - (idx - 3) * (2.0 if spot >= 100 else 0.5)), 1)
                    adj_oi = int(base_oi * mult * (1.1 - rank_i * 0.08))
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 4px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            put_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    return (
        "<div style='overflow-x:auto; border-radius:6px; margin-bottom:4px;'>"
        "<table class='sa-matrix-table'><thead><tr>" + "".join(th_cells) + "</tr></thead><tbody>"
        "<tr>" + "".join(call_cells) + "</tr>"
        "<tr>" + "".join(em_plus_cells) + "</tr>"
        "<tr>" + "".join(em_minus_cells) + "</tr>"
        "<tr>" + "".join(put_cells) + "</tr>"
        "</tbody></table></div>"
    )


def _p3_render_matrix_line_chart(columns_spec: list[dict[str, Any]], spot: float, chart_key: str) -> None:
    if not HAS_PLOTLY:
        return
    x_labels = [c["date_label"] for c in columns_spec]
    cw_vals = [c["cw_val"] for c in columns_spec]
    mp_vals = [c["mp_val"] for c in columns_spec]
    pw_vals = [c["pw_val"] for c in columns_spec]

    fig = go.Figure()
    fig.add_hline(y=spot, line_color="#334155", line_width=1.5)
    for idx, c in enumerate(columns_spec):
        if c.get("is_today"):
            fig.add_vrect(
                x0=max(0, idx - 0.5),
                x1=min(len(x_labels) - 1, idx + 0.5),
                fillcolor="rgba(250, 204, 21, 0.25)",
                line_width=0,
            )

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=cw_vals,
            mode="lines+markers+text",
            name="Call墙",
            text=[f"{v:g}" if v is not None else "" for v in cw_vals],
            textposition="top center",
            line=dict(color="#15803d", width=2.5),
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
            line=dict(color="#2563eb", width=2.5),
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
            line=dict(color="#b91c1c", width=2.5),
            marker=dict(size=8, color="#b91c1c"),
        )
    )
    fig.update_layout(
        height=270,
        margin=dict(l=45, r=20, t=22, b=28),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a", size=14),
        showlegend=False,
        xaxis=dict(showgrid=True, gridcolor="#e2e8f0"),
        yaxis=dict(showgrid=True, gridcolor="#e2e8f0"),
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


def render_options_intelligence_page(symbol: str, quote_row: dict[str, Any] | None = None) -> None:
    """第 3 页独立渲染函数（放于 3. Options Intelligence，7大模块按顺序整合）。"""
    _p3_inject_fallback_css()
    st.session_state.setdefault("p3_timeframe", "6个月")
    st.session_state.setdefault("p3_energy_weeks", 26)

    tickers: list[str] = list(st.session_state.get("tickers") or ["NVDA", "GOOGL", "AAPL"])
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
    spot_seed = float(raw_spot) if raw_spot and float(raw_spot) > 0 else 132.82

    # 先拉取当前选定周期的价格序列，确保当外部 quote_row 无有效现价时，用真实最新收盘价对齐折线终点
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
            "<span style='background:#0c4a6e; color:#7dd3fc; padding:2px 8px; border-radius:4px; font-size:13px; margin-right:6px;'>● YF实盘股价</span>"
            if hist_is_live
            else "<span style='background:#334155; color:#cbd5e1; padding:2px 8px; border-radius:4px; font-size:13px; margin-right:6px;'>● 模拟股价</span>"
        )
        opt_badge = (
            "<span style='background:#14532d; color:#86efac; padding:2px 8px; border-radius:4px; font-size:13px;'>● YF多期实盘期权链</span>"
            if opt_is_live
            else "<span style='background:#78350f; color:#fde68a; padding:2px 8px; border-radius:4px; font-size:13px;'>● 期权推演兜底</span>"
        )
        st.markdown(
            f"<div style='padding-top:6px; color:#93c5fd;'>⚡ <b>Options Intelligence（第3页）</b> · 当前标的：<b>{chosen_sym}</b> · {px_badge}{opt_badge}</div>",
            unsafe_allow_html=True,
        )

    # ==================== [1/7] 顶部位置（原图2调至第1位）：Trading 212 走势主图 + 右侧历史波动分档买卖卡片 + 6指标卡 ====================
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
        f"<div class='sa-sub-header'><div style='font-weight:800; color:#f8fafc;'>"
        f"🧭 {chosen_sym} Trading 212 走势与历史波动分档买卖（{cur_tf} · {vol_src_txt}）"
        f"<span style='color:#93c5fd; font-weight:600;'> · 锚点 {anchor_dt.strftime('%d/%m')} · CW ${cw:.2f} / PW ${pw:.2f}</span></div></div>",
        unsafe_allow_html=True,
    )

    col_t212, col_tiers = st.columns([2.25, 1.35], gap="medium")
    with col_t212:
        if HAS_PLOTLY and not hist_df.empty:
            dt_fmt = "%m/%d %H:%M" if cur_tf in ("1日", "1星期") else "%m/%d"
            x_dates_str = [d.strftime(dt_fmt) for d in hist_df["dt"]]
            y_closes = [round(float(v), 2) for v in hist_df["close"].tolist()]
            # 强制末点对齐当前校准后的 spot，保证箭头标示与右侧卡片完全一致
            y_closes[-1] = spot

            fig_t212 = go.Figure()
            fig_t212.add_trace(
                go.Scatter(
                    x=x_dates_str,
                    y=y_closes,
                    mode="lines",
                    name=f"{chosen_sym} 股价走势",
                    line=dict(color="#ffffff", width=2.3),
                    hovertemplate="%{x}<br>$%{y:.2f}<extra></extra>",
                )
            )

            # 在折线最后一个点添加醒目高亮圆点与带向左箭头的现价标示
            last_x = x_dates_str[-1]
            fig_t212.add_trace(
                go.Scatter(
                    x=[last_x],
                    y=[spot],
                    mode="markers",
                    marker=dict(size=9, color="#38bdf8", line=dict(color="#ffffff", width=2)),
                    hoverinfo="skip",
                )
            )
            fig_t212.add_annotation(
                x=last_x,
                y=spot,
                text=f"<b>◀ ${spot:.2f}</b>",
                showarrow=True,
                arrowhead=2,
                arrowsize=1.1,
                arrowwidth=1.8,
                arrowcolor="#38bdf8",
                ax=48,
                ay=0,
                bgcolor="#0284c7",
                bordercolor="#7dd3fc",
                borderwidth=1,
                borderpad=4,
                font=dict(color="#ffffff", size=13),
            )

            # 叠加分档买入线、1档止盈线与 -20% 止损线
            h_levels = [
                (t1["tp_px"], f"1档止盈 +{t1['tp_pct']:.2f}% (${t1['tp_px']:.2f})", "#4ade80", "dot"),
                (t1["buy_px"], f"第1档(25%) -{t1['drop_pct']:.2f}% (${t1['buy_px']:.2f})", "#38bdf8", "dash"),
                (t2["buy_px"], f"第2档(25%) -{t2['drop_pct']:.2f}% (${t2['buy_px']:.2f})", "#f59e0b", "dash"),
                (t3["buy_px"], f"第3档(30%) -{t3['drop_pct']:.2f}% (${t3['buy_px']:.2f})", "#f87171", "dash"),
                (stop20_px, f"硬止损 -20.00% (${stop20_px:.2f})", "#dc2626", "dot"),
            ]
            for lv_px, lv_txt, lv_col, lv_dash in h_levels:
                fig_t212.add_hline(
                    y=lv_px,
                    line_dash=lv_dash,
                    line_color=lv_col,
                    line_width=1.2,
                    annotation_text=lv_txt,
                    annotation_position="top left" if lv_px >= spot else "bottom left",
                    annotation_font=dict(color=lv_col, size=11),
                )

            all_y_vals = y_closes + [t1["tp_px"], stop20_px]
            y_min, y_max = min(all_y_vals) * 0.97, max(all_y_vals) * 1.03
            tick_step = max(1, len(x_dates_str) // 7)

            fig_t212.update_layout(
                height=485,
                margin=dict(l=16, r=82, t=18, b=34),
                paper_bgcolor="#0b1220",
                plot_bgcolor="#0b1220",
                font=dict(color="#cbd5e1", size=12),
                showlegend=False,
                xaxis=dict(
                    showgrid=False,
                    tickmode="array",
                    tickvals=x_dates_str[::tick_step],
                    tickfont=dict(color="#94a3b8", size=12),
                ),
                yaxis=dict(
                    side="right",
                    range=[y_min, y_max],
                    showgrid=True,
                    gridcolor="#1e293b",
                    gridwidth=1,
                    tickfont=dict(color="#94a3b8", size=12),
                ),
            )
            st.plotly_chart(fig_t212, use_container_width=True, key=f"p3_t212_main_{chosen_sym}_{cur_tf}")

    with col_tiers:
        cards_html = [
            f"<div class='sa-vol-panel'>"
            f"<div style='display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;'>"
            f"<span style='color:#38bdf8; font-weight:900; font-size:15px;'>📊 {chosen_sym} 波动分档挂单</span>"
            f"<span style='color:#ffffff; background:#0284c7; padding:2px 8px; border-radius:4px; font-weight:800; font-size:12px;'>现价 ${spot:.2f}</span>"
            f"</div>"
        ]

        for tr in tiers:
            cards_html.append(
                f"<div class='sa-vol-card' style='border-left:4px solid {tr['accent']};'>"
                f"<div style='display:flex; justify-content:space-between; align-items:center;'>"
                f"<span style='color:#f8fafc; font-weight:800; font-size:14px;'>{tr['name']}</span>"
                f"<span style='color:{tr['accent']}; font-weight:900; font-size:14px;'>-{tr['drop_pct']:.2f}%</span>"
                f"</div>"
                f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:3px;'>"
                f"<span style='color:#94a3b8; font-size:12px;'>{tr['desc']}</span>"
                f"<span style='color:#ffffff; font-weight:900; font-size:16px;'>买 ${tr['buy_px']:.2f}</span>"
                f"</div>"
                f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:5px; padding-top:4px; border-top:1px dashed #334155;'>"
                f"<span style='color:#86efac; font-size:12px; font-weight:700;'>独立止盈 (+{tr['tp_pct']:.2f}%)</span>"
                f"<span style='color:#4ade80; font-weight:900; font-size:14px;'>卖 ${tr['tp_px']:.2f}</span>"
                f"</div>"
                f"</div>"
            )

        cards_html.append(
            f"<div class='sa-vol-card' style='border-left:4px solid #dc2626; background:#230b0b; margin-bottom:4px;'>"
            f"<div style='display:flex; justify-content:space-between; align-items:center;'>"
            f"<span style='color:#fecaca; font-weight:800; font-size:14px;'>止损 · 硬风控线</span>"
            f"<span style='color:#f87171; font-weight:900; font-size:14px;'>-20.00%</span>"
            f"</div>"
            f"<div style='display:flex; justify-content:space-between; align-items:center; margin-top:3px;'>"
            f"<span style='color:#fca5a5; font-size:12px;'>预留 20% 机动风控金</span>"
            f"<span style='color:#ffffff; font-weight:900; font-size:16px;'>${stop20_px:.2f}</span>"
            f"</div>"
            f"</div>"
            f"</div>"
        )
        st.markdown("".join(cards_html), unsafe_allow_html=True)

    m_badges = [
        f"<span style='background:{'#fee2e2' if (i in (0, 1, 3)) else '#fef9c3'}; "
        f"color:{'#b91c1c' if (i in (0, 1, 3)) else '#a16207'}; padding:4px 10px; border-radius:4px; font-weight:800; margin-right:8px;'>"
        f"{_p3_add_months(today_dt, i).strftime('%m/%y')} {'红' if (i in (0, 1, 3)) else '黄'}</span>"
        for i in range(5)
    ]
    st.markdown(
        f"<div style='margin:6px 0 8px 0; color:#cbd5e1; font-size:14px;'>"
        f"📌 <b>操盘联动结论：</b>报警触发后按 <b>25% / 25% / 30%</b> 分批低吸（<b>${t1['buy_px']:.2f} / ${t2['buy_px']:.2f} / ${t3['buy_px']:.2f}</b>），"
        f"每档成交后各自独立挂买入价反弹同比例止盈（<b>${t1['tp_px']:.2f} / ${t2['tp_px']:.2f} / ${t3['tp_px']:.2f}</b>），保留 20% 现金并严守 <b>-20%（${stop20_px:.2f}）</b>风控底线。"
        f"</div>"
        f"<div style='margin:4px 0 10px 0;'><b>月份状态栏：</b> {''.join(m_badges)}</div>",
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4, k5, k6 = st.columns(6, gap="small")
    chg_color = "#4ade80" if chg_pct >= 0 else "#f87171"
    pe_disp = f"{float(pe_val):.1f}" if pe_val is not None else "—"
    eps_disp = f"{float(eps_val):.1f}" if eps_val is not None else "—"
    for box, title_k, val_k, sub_k in [
        (k1, "Current Price", f"{spot:.2f}", f"<div style='color:{chg_color}; font-weight:800;'>({chg_pct:+.2f}%)</div>"),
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

    # ==================== [2/7] 下方第2位置（原图1调至第2位）：期权墙区间参考走势图 ====================
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-weight:800; color:#f8fafc;'>"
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
                line=dict(color="#1d70b8", width=2.4),
            )
        )
        fig_wall.add_hline(
            y=cw,
            line_dash="dash",
            line_color="#16a34a",
            line_width=2,
            annotation_text=f"● CALL Wall ({wall_tag}): ${cw:.2f}",
            annotation_position="bottom right",
            annotation_font=dict(color="#15803d", size=14),
        )
        fig_wall.add_hline(
            y=pw,
            line_dash="dash",
            line_color="#dc2626",
            line_width=2,
            annotation_text=f"● PUT Wall ({wall_tag}): ${pw:.2f}",
            annotation_position="bottom right",
            annotation_font=dict(color="#b91c1c", size=14),
        )
        fig_wall.add_hline(
            y=spot,
            line_dash="dot",
            line_color="#334155",
            line_width=1.5,
            annotation_text=f" ◀ ${spot:.2f} ",
            annotation_position="right",
            annotation_font=dict(color="#ffffff", size=14),
            annotation_bgcolor="#334155",
        )
        fig_wall.update_layout(
            height=360,
            margin=dict(l=20, r=80, t=24, b=36),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#334155", size=14),
            showlegend=False,
            xaxis=dict(showgrid=False),
            yaxis=dict(side="right", showgrid=True, gridcolor="#f1f5f9"),
        )
        st.plotly_chart(fig_wall, use_container_width=True, key=f"p3_wall_chart_{chosen_sym}_{cur_tf}")

    # ==================== [3/7] 8. 监控期权走势（6个月自然月时间轴） ====================
    factor_score = round(float(np.clip(100.0 - rsi14 * 0.65, 25.0, 92.0)), 1)
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:22px; font-weight:800; color:#38bdf8;'>8. 监控期权走势（6个月时间轴）— {chosen_sym}</div>"
        f"<div style='color:#93c5fd; font-weight:700;'>现价 ${spot:.2f} · 昨收 ${prev:.2f} · 因子分 {factor_score:.1f}/100</div></div>",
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
                font=dict(size=17, color="#0f172a"),
            ),
            height=340,
            margin=dict(l=55, r=55, t=65, b=40),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a", size=13),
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

    # ==================== [4/7] 动态滚动态势能量程序（6个月 26周） ====================
    gz_prof = _p3_calc_ganzhi(chosen_sym, custom_bday=birthdays.get(chosen_sym, ""))
    n_weeks = int(st.session_state.get("p3_energy_weeks") or 26)
    seed_e = sum(ord(ch) for ch in f"p3_{chosen_sym}_{gz_prof['day_pillar']}")
    rng_e = np.random.default_rng(seed_e)
    wk_dates = [today_dt - timedelta(days=14) + timedelta(days=i * 7) for i in range(n_weeks)]
    wk_labels = [
        f"{d.strftime('%m/%d')}-{_p3_month_ganzhi(d.year, d.month)}" if i % 2 == 0 else d.strftime("%m/%d")
        for i, d in enumerate(wk_dates)
    ]
    base_wave = 52.0 + 28.0 * np.sin(np.linspace(-1.3, 3.8, n_weeks) + (seed_e % 7) * 0.3)
    my_energy = np.clip(np.round(base_wave + rng_e.normal(0.0, 4.5, size=n_weeks)).astype(int), 15, 92)
    macro_energy = np.clip(np.round(my_energy * 0.88 + 6.0).astype(int), 18, 90)
    cash_energy = np.clip(np.round(74.0 - 12.0 * np.sin(np.linspace(0.0, 3.2, n_weeks))).astype(int), 45, 95)
    min_idx = int(np.argmin(my_energy[: max(6, n_weeks // 2)]))
    max_idx = int(np.argmax(my_energy[min_idx:])) + min_idx
    buy_sig_px = round(spot * (0.68 + my_energy[min_idx] / 250.0), 2)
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
            f"<div style='background:#07193b; border:1px solid #1d4ed8; border-radius:8px; padding:12px 16px;'>"
            f"<div style='font-size:21px; font-weight:800; color:#f8fafc;'>🔮 {chosen_sym} 动态滚动态势能量程序 (ENG_{chosen_sym}) · 显示 6 个月 ({n_weeks} 周)</div>"
            f"<div style='color:#cbd5e1; font-size:15px; margin-top:4px;'>① 个股五行建档: 出生日 {gz_prof['bday_str']} ({gz_prof['src_label']}) · "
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
        sig_texts = [
            f"买 ${buy_sig_px:.2f}" if idx_w == min_idx else (f"卖 ${sell_sig_px:.2f}" if idx_w == max_idx else str(val_w))
            for idx_w, val_w in enumerate(my_energy)
        ]
        fig4 = go.Figure()
        fig4.add_vrect(x0=wk_labels[2], x1=wk_labels[min(6, n_weeks - 1)], fillcolor="rgba(250, 204, 21, 0.22)", line_width=0)
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=macro_energy,
                mode="lines",
                name="美股大环境基准线 (Macro)",
                line=dict(color="#94a3b8", width=1.8, dash="dash"),
            )
        )
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=my_energy,
                mode="lines+markers+text",
                name=f"{chosen_sym} [属{gz_prof['element']}] × 1974甲寅本命推演线",
                text=sig_texts,
                textposition="top center",
                line=dict(color="#dc2626", width=2.8),
                marker=dict(size=7, color="#dc2626"),
            )
        )
        fig4.add_trace(
            go.Scatter(
                x=wk_labels,
                y=cash_energy,
                mode="lines+markers",
                name="实体现金流防守模型 (实/多巴胺)",
                line=dict(color="#16a34a", width=2.4),
                marker=dict(size=6, color="#16a34a"),
            )
        )
        fig4.update_layout(
            title=dict(
                text=f"【动态滚筒6个月·{n_weeks}周】虚实双向套利模型 — {chosen_sym}（现价 ${spot:.2f}）",
                font=dict(size=17, color="#0f172a"),
            ),
            height=400,
            margin=dict(l=55, r=25, t=68, b=50),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a", size=13),
            legend=dict(orientation="h", y=1.10, x=0.01),
            yaxis=dict(title="五行综合能量 / 实体指数 (0-100)", range=[0, 105]),
        )
        st.plotly_chart(fig4, use_container_width=True, key=f"p3_energy_26w_{chosen_sym}_{n_weeks}")

    # ==================== [5/7] 12个月周期与假期季节性走势 ====================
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
                line=dict(color="#0284c7", width=2.2, dash="dash"),
                marker=dict(size=7, color="#0284c7"),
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
                line=dict(color="#6d28d9", width=2.8),
                marker=dict(size=8, color="#6d28d9"),
            )
        )
        fig5.update_layout(
            title=dict(
                text=f"【12个月周期与假期季节性走势】— {chosen_sym}（含假期/财报/调仓窗口参考）",
                font=dict(size=17, color="#0f172a"),
            ),
            height=380,
            margin=dict(l=55, r=25, t=68, b=75),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a", size=13),
            legend=dict(orientation="h", y=1.10, x=0.01),
            yaxis=dict(title="12M 周期指数 (0-100)", range=[0, 105]),
        )
        st.plotly_chart(fig5, use_container_width=True, key=f"p3_12m_cycle_{chosen_sym}")

    # ==================== [6/7] 3日+今+4期多空墙矩阵 + [7/7] 远期期权到期日矩阵 ====================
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
        f"<div style='color:#fbbf24; font-weight:700;'>📊 {chosen_sym} 下次财报日: {earn_date_str}（距今 {days_to_earn} 天）</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:8px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; border:1px solid #cbd5e1; flex-wrap:wrap; gap:6px;'>"
        f"<span>首期Call墙 Top3: {cw_top3_str}</span><span style='color:#475569;'>前3列: 过去3交易日 | 第4列: 最近到期 | 后4列: 后续4到期日</span><span>首期Put墙 Top3: {pw_top3_str}</span></div>",
        unsafe_allow_html=True,
    )

    short_cols: list[dict[str, Any]] = []
    for back_i in range(3, 0, -1):
        d_b = today_dt - timedelta(days=back_i)
        px_b = round(spot * (1.0 + back_i * 0.008), 1)
        short_cols.append({
            "corner_title": "3日+今+4期",
            "date_label": d_b.strftime("%d/%m"),
            "sub_label": f"前收·{weekday_cn[d_b.weekday()]}",
            "cw_label": "—",
            "is_hist": True,
            "is_today": False,
            "cw_val": None,
            "mp_val": px_b,
            "pw_val": round(px_b * 0.96, 1),
            "em_plus": round(px_b * 1.03, 2),
            "em_minus": round(px_b * 0.97, 2),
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
            "sub_label": f"近期·{weekday_cn[d_f.weekday()]}" if fwd_i == 0 else f"剩{rem_d}天·{weekday_cn[d_f.weekday()]}",
            "cw_label": f"CW {cw_i:g}",
            "is_hist": False,
            "is_today": (fwd_i == 0),
            "cw_val": cw_i,
            "mp_val": mp_i,
            "pw_val": pw_i,
            "em_plus": em_p,
            "em_minus": em_m,
            "top3_calls": c_top3,
            "top3_puts": p_top3,
        })

    st.markdown(_p3_build_matrix_html(spot, top3_c, top3_p, short_cols), unsafe_allow_html=True)
    _p3_render_matrix_line_chart(short_cols, spot, chart_key=f"p3_short_matrix_chart_{chosen_sym}")

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"📊 {chosen_sym} 远期期权到期日矩阵（近 8 个到期日真实结构 · Spot: "
        f"<span style='background:#fef08a; color:#0f172a; padding:2px 8px; border-radius:4px;'>${spot:.2f}</span>)</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:8px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; border:1px solid #cbd5e1; flex-wrap:wrap; gap:6px;'>"
        f"<span>首期Call墙 Top3: {cw_top3_str}</span><span style='color:#475569;'>多到期日真实墙位与 Max Pain 结构（含 ATM IV 预期波动区间）</span><span>首期Put墙 Top3: {pw_top3_str}</span></div>",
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
            "is_today": (far_i == 0),
            "cw_val": cw_f,
            "mp_val": mp_f,
            "pw_val": pw_f,
            "em_plus": em_pf,
            "em_minus": em_mf,
            "top3_calls": c_top3_f,
            "top3_puts": p_top3_f,
        })

    st.markdown(_p3_build_matrix_html(spot, top3_c, top3_p, far_cols), unsafe_allow_html=True)
    _p3_render_matrix_line_chart(far_cols, spot, chart_key=f"p3_far_matrix_chart_{chosen_sym}")
