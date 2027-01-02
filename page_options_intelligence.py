from __future__ import annotations

from datetime import date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st
import json
from pathlib import Path
import requests

def _get_21_factor_composite_for_oi(symbol: str) -> dict:
    sym_u = str(symbol or "").strip().upper()
    summary_map = st.session_state.get("p2_factor_summary_by_sym") or {}
    if isinstance(summary_map.get(sym_u), dict):
        return summary_map[sym_u]

    p = Path("factor_profiles_cache.json")
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    sym_entry = (data.get(sym_u) or {}) if isinstance(data, dict) else {}
    if isinstance(sym_entry.get("composite"), dict):
        return sym_entry["composite"]

    slots = (
        (st.session_state.get("p3_factors_21_cache") or {})
        .get(sym_u, {})
        .get("factors_01_21_slots")
    ) or (sym_entry.get("factors") or {})

    scores = []
    green = yellow = red = 0
    if isinstance(slots, dict) and slots:
        for k in range(1, 22):
            item = slots.get(k) or slots.get(f"{k:02d}") or {}
            raw = item.get("score") if isinstance(item, dict) else None
            try:
                val = float(raw)
                if val > 10.0:
                    val /= 10.0
                val = max(0.0, min(10.0, val))
            except Exception:
                val = 5.5
            scores.append(val)
            if val >= 7.0:
                green += 1
            elif val <= 4.3:
                red += 1
            else:
                yellow += 1
    else:
        scores = [5.5] * 21
        yellow = 21

    avg_10 = round(sum(scores) / len(scores), 2)
    return {
        "count": len(scores),
        "avg_10": avg_10,
        "score_100": round(avg_10 * 10.0, 1),
        "green": green,
        "yellow": yellow,
        "red": red,
        "bias": "偏多·可分批进场" if avg_10 >= 6.3 else ("偏空·防守/减仓" if avg_10 <= 4.5 else "中性·等回踩或分批"),
    }

try:
    import yfinance as yf

    HAS_YF = True
except Exception:
    yf = None
    HAS_YF = False
import json
import urllib.request
from datetime import date, timedelta
from pathlib import Path

try:
    from oi_snapshot_store import build_past3_records_from_store
except Exception:
    build_past3_records_from_store = None
try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    HAS_PLOTLY = True
except Exception:
    go = None
    make_subplots = None
    HAS_PLOTLY = False
def _read_snapshot_item(symbol: str, day_str: str) -> dict | None:
    try:
        from app import load_snapshot_item as _app_load
        item = _app_load(symbol, day_str)
        if item is not None:
            return item
    except Exception:
        pass

    root_dir = Path(__file__).resolve().parent / "gex-oi-snapshots"
    json_path = root_dir / day_str / f"gex_oi_{day_str}.json"
    if not json_path.exists():
        return None
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None

    target = symbol.strip().upper()
    for row in data.get("items", []):
        if str(row.get("symbol", "")).strip().upper() == target:
            return row
    return None

# ==================== 常量、历法与五行命理引擎 ====================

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
_P3_HARM_MAP = {
    "子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅",
    "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉",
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

_P3_SEASONAL_NOTES: dict[int, tuple[str, str, float]] = {
    1: ("新年资金回流", "机构建仓筑底", 0.72),
    2: ("财报季尾声", "资金获利抛售", 0.56),
    3: ("三巫日", "年度税务抛售", 0.44),
    4: ("财报一季", "个股财报震荡", 0.62),
    5: ("财报尾声", "机构财报调仓", 0.65),
    6: ("三巫日", "机构年度调仓", 0.52),
    7: ("财报二季", "个股财报波动", 0.68),
    8: ("夏季假期", "机构假期抛售", 0.48),
    9: ("劳动节回流", "月中砸盘抽底", 0.42),
    10: ("财报三季", "机构获利抛售", 0.54),
    11: ("感恩节假期", "机构资金调仓", 0.66),
    12: ("圣诞假期", "年底税务抛盘", 0.38),
}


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
        .sa-order-card {
            background: #0b1220;
            border: 1px solid #1e293b;
            border-radius: 10px;
            padding: 14px 12px;
            text-align: center;
            margin-top: 6px;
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
        .sa-matrix-table {
            width: 100%;
            border-collapse: collapse;
            background: #ffffff;
            color: #0f172a;
            font-size: 16px;
        }
        .sa-matrix-table th, .sa-matrix-table td {
            border: 1px solid #e2e8f0;
            padding: 7px 9px;
            text-align: center;
            vertical-align: middle;
        }
        .sa-matrix-table th {
            background: #f8fafc;
        }
        .sa-col-today {
            background: #fef9c3 !important;
        }
        .sa-em-plus {
            background: #eff6ff;
            color: #1d4ed8;
            font-weight: 900;
            font-size: 16px;
        }
        .sa-em-minus {
            background: #fef2f2;
            color: #b91c1c;
            font-weight: 900;
            font-size: 16px;
        }
        .sa-match-table {
            width: 100%;
            border-collapse: collapse;
            background: #0b1220;
            color: #f8fafc;
            font-size: 15px;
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
            background: #991b1b !important;
            color: #ffffff !important;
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
        .sa-sub-header {
            margin: 6px 0 10px 0 !important;
        }
        div[data-testid="stMarkdownContainer"] > div[style*="background:#ffffff"] {
            display: block;
            line-height: 0;
        }
        div[data-testid="stMarkdownContainer"] > div[style*="background:#ffffff"] * {
            line-height: normal;
        }
        div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stPlotlyChart"]) {
            margin-bottom: -16px !important;
            padding-bottom: 0 !important;
        }
        div[data-testid="stVerticalBlock"] > div:has(table.sa-matrix-table) {
            margin-top: 0 !important;
            padding-top: 0 !important;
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
    is_harm = _P3_HARM_MAP.get(user_branch) == br
    is_triad = br in _P3_TRIAD_MAP.get(user_branch, set())
    is_six = _P3_SIX_HARMONY.get(user_branch) == br

    if is_clash and stc in ("庚", "辛"):
        tag = "天剋地沖"
    elif br == "子" and stc == "庚":
        tag = "刑月重塑"
    elif is_clash:
        tag = "冲"
    elif is_harm:
        tag = "害"
    elif is_triad:
        tag = "三合贵人"
    elif is_six:
        tag = "六合得助"
    else:
        tag = "平稳蓄势"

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

_OI_REPO_RAW_URL = (
    "https://raw.githubusercontent.com/dingfeng2027/gex-oi-snapshots/main/oi_daily_snapshots.json"
)


def _p3_load_oi_snapshot_store() -> dict[str, Any]:
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "dingfeng2027/gex-oi-snapshots")
    # 排查期先跳过旧空缓存，确认通了再恢复缓存
    url = f"https://api.github.com/repos/{repo}/contents/oi_daily_snapshots.json"
    headers = {"Accept": "application/vnd.github.v3.raw"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.get(url, headers=headers, timeout=10)
    if resp.status_code != 200:
        st.caption(f"OI fetch err: {resp.status_code}")
        return {}
    data = resp.json()
    return data if isinstance(data, dict) else {}


# ---------------- 仓库快照读取（过去3个交易日，无则留空） ----------------
def _p3_load_repo_past3_days(symbol: str, today_dt: date) -> list[dict[str, Any]]:
    sym = str(symbol or "").upper().strip()
    target_dates = [
        today_dt - timedelta(days=3),
        today_dt - timedelta(days=2),
        today_dt - timedelta(days=1),
    ]
    records: list[dict[str, Any]] = []

    # 1) 优先走 oi_snapshot_store 适配器（本地文件 -> Raw JSON）
    if callable(build_past3_records_from_store):
        store = _p3_load_oi_snapshot_store()
        if isinstance(store, dict) and store:
            adapted: list[Any] = []
            try:
                adapted = build_past3_records_from_store(
                    store=store,
                    ticker=sym,
                    target_dates=target_dates,
                ) or []
            except Exception as e:
                st.caption(f"OI adapt err: {type(e).__name__}: {e}")
                adapted = []

            for rec in adapted:
                if not isinstance(rec, dict):
                    continue
                dt_obj = _p3_parse_date(str(rec.get("dt") or rec.get("date") or ""))
                if dt_obj is None:
                    continue
                item = dict(rec)
                item["dt"] = dt_obj
                records.append(item)
            if records:
                return records
          
    # 1.5) 兜底直接读取 _matrix_exp_oi_history（兼容周六/新入库快照如 2027-01-02）
    _store_obj = store if "store" in locals() else _p3_load_oi_snapshot_store()
    if isinstance(_store_obj, dict):
        hist_map = _store_obj.get("_matrix_exp_oi_history")
        sym_hist = hist_map.get(sym) if isinstance(hist_map, dict) else None
        if isinstance(sym_hist, dict) and sym_hist:
            for dt_str in sorted(sym_hist.keys())[-3:]:
                day_obj = sym_hist.get(dt_str)
                if not isinstance(day_obj, dict):
                    continue
                parsed_dt = _p3_parse_date(str(dt_str)[:10])
                if parsed_dt is None:
                    continue
                meta = day_obj.get("_meta") if isinstance(day_obj.get("_meta"), dict) else {}
                records.append({
                    "dt": parsed_dt,
                    "date": str(dt_str)[:10],
                    "spot": meta.get("spot"),
                    "close": meta.get("close"),
                    "high": meta.get("high"),
                    "low": meta.get("low"),
                    "max_pain": meta.get("max_pain"),
                    "em_plus": meta.get("em_plus"),
                    "em_minus": meta.get("em_minus"),
                })
            if records:
                return records
    # 2) 兜底保留原本地目录扫描逻辑
    candidate_dirs = [
        Path("data/gex-oi-snapshots"),
        Path("gex-oi-snapshots"),
        Path("snapshots"),
    ]
    for base_dir in candidate_dirs:
        if not base_dir.exists() or not base_dir.is_dir():
            continue
        for jf in sorted(base_dir.rglob("*.json"), reverse=True):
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
                        if dt_obj is None:
                            continue
                        row_copy = dict(item)
                        row_copy["dt"] = dt_obj
                        records.append(row_copy)
            except Exception:
                continue
    if not records:
        return []
    dedup: dict[date, dict[str, Any]] = {}
    for r in sorted(records, key=lambda x: x["dt"]):
        dedup[r["dt"]] = r
    return list(dedup.values())[-3:]
def _p3_extract_earnings_from_payload(payload: Any, sym: str) -> date | None:
    keys = ("earnings_date", "next_earnings_date", "earningsDate", "earnings_dt")
    candidates: list[date] = []

    def _collect(obj: Any, depth: int = 0) -> None:
        if depth > 4 or obj is None:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if k in keys or ("earnings" in kl and "date" in kl):
                    dt_v = _p3_parse_date(str(v or ""))
                    if dt_v is not None:
                        candidates.append(dt_v)
                if str(k).upper() == sym:
                    _collect(v, depth + 1)
                elif isinstance(v, (dict, list)):
                    _collect(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj[:50]:
                _collect(item, depth + 1)

    _collect(payload)
    if not candidates:
        return None
    today_d = datetime.now().date()
    future_or_recent = sorted(d for d in candidates if d >= today_d - timedelta(days=7))
    return future_or_recent[0] if future_or_recent else sorted(candidates)[-1]


def _p3_load_repo_earnings_date(symbol: str, today_dt: date) -> str | None:
    _ = today_dt
    sym = str(symbol or "").upper().strip()
    candidate_dirs = [
        Path("data/gex-oi-snapshots"),
        Path("gex-oi-snapshots"),
        Path("snapshots"),
        Path("data"),
    ]
    for base_dir in candidate_dirs:
        if not base_dir.exists() or not base_dir.is_dir():
            continue
        for jf in sorted(base_dir.rglob("*.json"), reverse=True):
            name_l = jf.name.lower()
            if (
                sym.lower() not in name_l
                and "earnings" not in name_l
                and "snapshot" not in name_l
                and jf.parent.name.upper() != sym
            ):
                continue
            try:
                payload = json.loads(jf.read_text(encoding="utf-8"))
                dt_found = _p3_extract_earnings_from_payload(payload, sym)
                if dt_found is not None:
                    return dt_found.strftime("%Y-%m-%d")
            except Exception:
                continue
    return None


@st.cache_data(ttl=P3_CACHE_TTL_SEC, show_spinner=False)
def _p3_fetch_yf_earnings_date(symbol: str, today_iso: str, use_live: bool, nonce: int) -> str | None:
    _ = nonce
    if not (use_live and HAS_YF):
        return None
    sym = str(symbol or "").upper().strip()
    today_d = _p3_parse_date(today_iso) or datetime.now().date()
    try:
        tkr = yf.Ticker(sym)
        get_ed = getattr(tkr, "get_earnings_dates", None)
        if callable(get_ed):
            df_ed = get_ed(limit=8)
            if df_ed is not None and not getattr(df_ed, "empty", True):
                idx_dates = [
                    pd.to_datetime(i).tz_localize(None).date()
                    for i in df_ed.index
                    if pd.notna(i)
                ]
                upcoming = sorted(d for d in idx_dates if d >= today_d - timedelta(days=3))
                if upcoming:
                    return upcoming[0].strftime("%Y-%m-%d")
        cal = getattr(tkr, "calendar", None)
        if isinstance(cal, dict):
            for k in ("Earnings Date", "earnings_date"):
                raw_v = cal.get(k)
                vals = raw_v if isinstance(raw_v, (list, tuple)) else [raw_v]
                parsed = [d for d in (_p3_parse_date(str(x or "")) for x in vals) if d is not None]
                upcoming = sorted(d for d in parsed if d >= today_d - timedelta(days=3))
                if upcoming:
                    return upcoming[0].strftime("%Y-%m-%d")
    except Exception:
        return None
    return None


def _p3_resolve_earnings_date(
    symbol: str,
    q_row: dict[str, Any] | None,
    today_dt: date,
    use_live: bool,
    nonce: int,
) -> str:
    row = q_row or {}
    for k in ("earnings_date", "next_earnings_date", "earningsDate"):
        raw = str(row.get(k) or "").strip()
        parsed = _p3_parse_date(raw)
        if parsed is not None:
            return parsed.strftime("%Y-%m-%d")

    repo_ed = _p3_load_repo_earnings_date(symbol, today_dt)
    if repo_ed:
        return repo_ed

    yf_ed = _p3_fetch_yf_earnings_date(symbol, today_dt.isoformat(), use_live=use_live, nonce=nonce)
    if yf_ed:
        return yf_ed

    return "2027-02-24"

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
def _p3_extract_side_top_n(df: pd.DataFrame | None, n: int = 10) -> list[tuple[float, int, float, float]]:
    if df is None or df.empty or "strike" not in df or "openInterest" not in df:
        return []
    sub = df.copy()
    sub["strike"] = pd.to_numeric(sub["strike"], errors="coerce")
    sub["openInterest"] = pd.to_numeric(sub["openInterest"], errors="coerce").fillna(0)
    sub["bid"] = pd.to_numeric(sub["bid"], errors="coerce").fillna(0.0) if "bid" in sub else 0.0
    sub["ask"] = pd.to_numeric(sub["ask"], errors="coerce").fillna(0.0) if "ask" in sub else 0.0
    sub = sub.dropna(subset=["strike"])
    ranked = sub[sub["openInterest"] > 0].sort_values("openInterest", ascending=False)
    return [
        (float(r["strike"]), int(r["openInterest"]), float(r["bid"]), float(r["ask"]))
        for _, r in ranked.head(n).iterrows()
    ]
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

@st.cache_data(ttl=60, show_spinner=False)
def _p3_fetch_latest_spot(symbol: str, use_live: bool, nonce: int) -> tuple[float | None, float | None, str]:
    """优先获取最新实时价/盘前盘后最新成交价与昨收。"""
    _ = nonce
    sym = str(symbol or "NVDA").upper().strip()
    if not (use_live and HAS_YF and sym):
        return None, None, ""
    try:
        tkr = yf.Ticker(sym)
        last_px: float | None = None
        prev_px: float | None = None

        fi = getattr(tkr, "fast_info", None)
        if fi is not None:
            for k in ("lastPrice", "regularMarketPrice", "last_price"):
                v = fi.get(k) if hasattr(fi, "get") else getattr(fi, k, None)
                if v is not None and float(v) > 0:
                    last_px = round(float(v), 2)
                    break
            for pk in ("previousClose", "regularMarketPreviousClose", "previous_close"):
                pv = fi.get(pk) if hasattr(pk, "get") else getattr(pk, pk, None)
                if pv is not None and float(pv) > 0:
                    prev_px = round(float(pv), 2)
                    break

        intraday = tkr.history(period="5d", interval="5m", prepost=True)
        if intraday is not None and not intraday.empty and "Close" in intraday:
            if isinstance(intraday.columns, pd.MultiIndex):
                intraday.columns = [str(c[0]) for c in intraday.columns]
            c_s = pd.to_numeric(intraday["Close"], errors="coerce").dropna()
            if not c_s.empty and float(c_s.iloc[-1]) > 0:
                return round(float(c_s.iloc[-1]), 2), prev_px, "YF实时/盘前盘后"

        if last_px is not None and last_px > 0:
            return last_px, prev_px, "YF实时行情"
    except Exception:
        pass
    return None, None, ""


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
                    "high": pd.to_numeric(df["High"], errors="coerce") if "High" in df else pd.to_numeric(df["Close"], errors="coerce"),
                    "low": pd.to_numeric(df["Low"], errors="coerce") if "Low" in df else pd.to_numeric(df["Close"], errors="coerce"),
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
            "high": np.round(path * 1.012, 2),
            "low": np.round(path * 0.988, 2),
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
        (1, "买单普通 1 档", "常规回踩 · 资金比例 25%", d1, 25, "#38bdf8"),
        (2, "买单中度 2 档", "中度波动 · 资金比例 25%", d2, 25, "#f59e0b"),
        (3, "买单深水 3 档", "深水波动 · 资金比例 30%", d3, 30, "#f87171"),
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
                target_exps = exps[:13]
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
                                "top10_calls": _p3_extract_side_top_n(chain.calls, 10),
                                "top10_puts": _p3_extract_side_top_n(chain.puts, 10),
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
                        "top10_calls": first_valid.get("top10_calls") or first_valid["top3_calls"],
                        "top10_puts": first_valid.get("top10_puts") or first_valid["top3_puts"],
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


# ==================== 双轨周线五行推演引擎 ====================

def _p3_compute_dual_track_wuxing(
    symbol: str,
    stock_el: str,
    spot_price: float,
    today_dt: date,
    user_branch: str,
    user_fav_el: str,
    use_live: bool,
    nonce: int,
) -> dict[str, Any]:
    _ = nonce
    sym = str(symbol or "NVDA").upper().strip()
    w_vol = 0.032
    iso_w_map: dict[int, float] = {}
    hist_closes: list[float] = []
    hist_dates: list[date] = []

    if use_live and HAS_YF:
        try:
            df_5y = yf.Ticker(sym).history(period="5y", interval="1d")
            if df_5y is not None and not df_5y.empty and "Close" in df_5y:
                if isinstance(df_5y.columns, pd.MultiIndex):
                    df_5y.columns = [str(c[0]) for c in df_5y.columns]
                c_ser = pd.to_numeric(df_5y["Close"], errors="coerce").dropna()
                if not c_ser.empty:
                    c_ser.index = pd.to_datetime(c_ser.index).tz_localize(None)
                    hist_closes = [float(v) for v in c_ser.tolist()]
                    hist_dates = [d.date() for d in c_ser.index]
                    w_close = c_ser.resample("W-SUN").last().dropna()
                    w_ret = w_close.pct_change().dropna()
                    if not w_ret.empty:
                        iso_w_map = w_ret.groupby(w_ret.index.isocalendar().week).mean().to_dict()
                        v_std = float(w_ret.tail(104).std())
                        if np.isfinite(v_std) and v_std > 0:
                            w_vol = v_std
        except Exception:
            pass

    dir_rules = {
        "火": {"火": 0.35, "土": 0.15, "木": 0.45, "金": -0.25, "水": -0.50},
        "水": {"水": 0.35, "金": 0.45, "木": 0.15, "土": -0.40, "火": -0.30},
        "金": {"金": 0.30, "土": 0.45, "水": 0.12, "火": -0.45, "木": -0.20},
        "木": {"木": 0.35, "水": 0.45, "火": 0.15, "金": -0.50, "土": -0.20},
        "土": {"土": 0.30, "火": 0.45, "金": 0.15, "木": -0.45, "水": -0.20},
    }

    start_m_dt = _p3_add_months(today_dt.replace(day=1), -1)
    end_m_dt = _p3_add_months(start_m_dt, 12)
    suns: list[date] = []
    cur_d = start_m_dt
    while cur_d < end_m_dt:
        if cur_d.weekday() == 6:
            suns.append(cur_d)
        cur_d += timedelta(days=1)

    cp = round(float(spot_price), 2)
    sp = cp
    prev_energy = 50.0
    rows: list[dict[str, Any]] = []

    for step_idx, dt_s in enumerate(suns):
        ms = _p3_month_state(dt_s, stock_el, user_branch, user_fav_el)
        br_el = ms["m_br_el"]
        fav_bonus = 0.025 if (br_el in user_fav_el) else -0.012
        clash_pen = -0.020 if ms["is_clash"] else (0.012 if ms["tag"] in ("三合贵人", "六合得助") else 0.0)
        el_fit_adj = 12.0 if ms["el_fit"] == "匹配" else (-14.0 if ms["is_clash"] else 0.0)

        if dt_s <= today_dt and hist_dates:
            past_vals = [v for d_i, v in zip(hist_dates, hist_closes) if d_i <= dt_s]
            rp = round(float(past_vals[-1]), 2) if past_vals else cp
            sp = rp
            is_actual = True
            energy_score = int(
                np.clip(
                    round(50.0 + ((sp - cp) / max(cp, 1.0)) * 140.0 + el_fit_adj),
                    10,
                    98,
                )
            )
        else:
            iso_w = int(dt_s.isocalendar()[1])
            hist_wr = float(iso_w_map.get(iso_w, 0.002))
            elem_f = dir_rules.get(stock_el, dir_rules["火"]).get(br_el, 0.0) * w_vol
            mean_rev = (cp - sp) / max(cp, 1.0) * 0.045

            # 先用当前试算价格估当周势能，再把势能变化与中轴偏离耦合进价格步长
            est_energy = float(
                np.clip(
                    50.0 + ((sp - cp) / max(cp, 1.0)) * 140.0 + el_fit_adj,
                    10.0,
                    98.0,
                )
            )
            horizon_decay = max(0.25, 1.0 - (step_idx / 52.0) * 0.65)
            e_delta = (est_energy - prev_energy) / 100.0
            e_level = (est_energy - 50.0) / 100.0

            step_r = (
                (hist_wr * 0.45)
                + elem_f
                + fav_bonus
                + clash_pen
                + mean_rev
                + (e_delta * 0.22 * horizon_decay)
                + (e_level * 0.03 * horizon_decay)
            )
            step_r = float(np.clip(step_r, -0.05, 0.05))
            sp = round(max(cp * 0.35, sp * (1.0 + step_r)), 2)
            is_actual = False

            energy_score = int(
                np.clip(
                    round(50.0 + ((sp - cp) / max(cp, 1.0)) * 100.0 + el_fit_adj),
                    10,
                    98,
                )
           )
        prev_energy = float(energy_score)
        rows.append({
            "dt": dt_s,
            "wk_label": dt_s.strftime("%m/%d"),
            "gz": ms["gz"],
            "price": sp,
            "energy": energy_score,
            "is_actual": is_actual,
            "tag": ms["tag"],
            "is_clash": ms["is_clash"],
        })

    mid_dt = _p3_add_months(start_m_dt, 6)
    return {
        "upper": [r for r in rows if r["dt"] < mid_dt],
        "lower": [r for r in rows if r["dt"] >= mid_dt],
        "ann_vol": round(w_vol * np.sqrt(52) * 100.0, 1),
    }


def _p3_render_single_track_fig(
    track_rows: list[dict[str, Any]],
    symbol: str,
    stock_el: str,
    title_txt: str,
    chart_key: str,
    today_dt: date | None = None,
    earnings_date_str: str = "",
    spot: float | None = None,
    call_wall: float | None = None,
    put_wall: float | None = None,
    top3_calls: list[tuple[float, int]] | None = None,
    top3_puts: list[tuple[float, int]] | None = None,
) -> None:
    if not HAS_PLOTLY or not track_rows:
        return
    n_pts = len(track_rows)
    x_pos = list(range(n_pts))
    wk_texts = [str(r["dt"].day) for r in track_rows]
    es = [r["energy"] for r in track_rows]
    ps = [r["price"] for r in track_rows]

    min_i = int(np.argmin(es))
    max_i = int(np.argmax(es))

    gz_groups: list[tuple[int, int, str, str, bool, date]] = []
    start_g = 0
    for idx_r in range(1, n_pts + 1):
        if idx_r == n_pts or track_rows[idx_r]["gz"] != track_rows[start_g]["gz"]:
            rep = track_rows[start_g]
            mid_rep = track_rows[(start_g + idx_r - 1) // 2]
            gz_groups.append((start_g, idx_r - 1, rep["gz"], rep["tag"], bool(rep["is_clash"]), mid_rep["dt"]))
            start_g = idx_r

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # 1) 主轴：五行势能折线
    fig.add_trace(
        go.Scatter(
            x=x_pos,
            y=es,
            mode="lines+markers",
            name=f"{symbol}[属{stock_el}] 五行生克/冲合推演势能",
            text=[str(e_v) for e_v in es],
            textposition="top center",
            textfont=dict(size=16, color="#f8fafc"),
            line=dict(color="#f87171", width=2.6),
            marker=dict(
                size=8,
                color=["#ef4444" if r["is_clash"] else "#38bdf8" for r in track_rows],
            ),
            hovertemplate="%{customdata[0]}<br>势能: %{y}<br>推演价: $%{customdata[1]:.2f}<extra></extra>",
            customdata=[[f"{r['wk_label']} {r['gz']} ({r['tag']})", r["price"]] for r in track_rows],
        ),
        secondary_y=False,
    )
    
    fig.add_trace(
        go.Scatter(
            x=x_pos,
            y=ps,
            mode="lines+text",
            name="推演价 ($)",
            line=dict(color="#facc15", width=1.6, dash="dot"),
            text=[f"${v:.1f}" for v in ps],
            textposition="top center",
            textfont=dict(size=15, color="#fde047"),
            hovertemplate="%{x}: $%{y:.2f}<extra></extra>",
        ),
        secondary_y=True,
    )

    # 买/卖标注
    fig.add_annotation(
        x=x_pos[min_i], y=es[min_i], yref="y",
        text=f"买 ${ps[min_i]:.2f}", showarrow=True, arrowhead=2, ax=0, ay=28,
        bgcolor="#064e3b", bordercolor="#34d399", font=dict(color="#ecfdf5", size=13),
    )
    fig.add_annotation(
        x=x_pos[max_i], y=es[max_i], yref="y",
        text=f"卖 ${ps[max_i]:.2f}", showarrow=True, arrowhead=2, ax=0, ay=-28,
        bgcolor="#7f1d1d", bordercolor="#f87171", font=dict(color="#fef2f2", size=13),
    )

    # 2) 当天时间点竖线（在相邻周节点之间线性插值，区间外不画）
    def _calc_today_x(target_d: date | None) -> float | None:
        if target_d is None:
            return None
        pts = [(i, r["dt"]) for i, r in enumerate(track_rows) if "dt" in r and r["dt"] is not None]
        if not pts:
            return None
        if target_d < pts[0][1] or target_d > pts[-1][1]:
            return None
        for (i0, d0), (i1, d1) in zip(pts[:-1], pts[1:]):
            if d0 <= target_d <= d1:
                span = max((d1 - d0).days, 1)
                frac = (target_d - d0).days / span
                return i0 + frac * (i1 - i0)
        return float(pts[-1][0])

    today_x = _calc_today_x(today_dt)
    if today_x is not None:
        spot_txt = f" ${spot:.2f}" if (spot is not None and spot > 0) else ""
        fig.add_vline(x=today_x, line_dash="solid", line_color="#38bdf8", line_width=2.0)
        fig.add_annotation(
            x=today_x, y=1.02, xref="x", yref="paper",
            text=f"当天 {today_dt.strftime('%Y-%m-%d')}{spot_txt}",
            showarrow=False, bgcolor="#0c4a6e", bordercolor="#38bdf8",
            font=dict(color="#e0f2fe", size=16),
        )

    def _find_nearest_idx(target_d: date | None) -> int | None:
        if target_d is None:
            return None
        dated = [
            (i, abs((r["dt"] - target_d).days))
            for i, r in enumerate(track_rows)
            if "dt" in r and r["dt"] is not None
        ]
        if not dated:
            return None
        best_i, best_diff = min(dated, key=lambda t: t[1])
        return best_i if best_diff <= 21 else None

    # 3) 最近一个财报日竖线
    earn_dt = _p3_parse_date(earnings_date_str)
    earn_idx = _find_nearest_idx(earn_dt)
    # 3) 最近一个财报日竖线
    earn_dt = _p3_parse_date(earnings_date_str)
    earn_idx = _find_nearest_idx(earn_dt)
    if earn_idx is not None and earn_dt is not None:
        fig.add_vline(x=earn_idx, line_dash="dash", line_color="#f59e0b", line_width=2.0)
        fig.add_annotation(
            x=earn_idx, y=1.02, xref="x", yref="paper",
            yshift=24 if (today_x is not None and earn_idx is not None and abs(today_x - earn_idx) < 0.35) else 0,
            text=f"财报 {earn_dt.strftime('%Y-%m-%d')}",
            showarrow=False, bgcolor="#78350f", bordercolor="#fbbf24",
            font=dict(color="#fef3c7", size=16),
        )

    # 4) 副轴：上下 3 档 CALL WALL / PUT WALL + 现价水平线与价格标签
    price_refs: list[tuple[float, str, str, str]] = []
    if top3_calls:
        for rank_i, (k_px, _oi) in enumerate(top3_calls[:3], start=1):
            dash_s = "solid" if rank_i == 1 else ("dash" if rank_i == 2 else "dot")
            col_s = "#22c55e" if rank_i == 1 else ("#4ade80" if rank_i == 2 else "#86efac")
            price_refs.append((float(k_px), f"CW{rank_i} ${float(k_px):.2f}", col_s, dash_s))
    elif call_wall is not None and call_wall > 0:
        price_refs.append((float(call_wall), f"CW ${float(call_wall):.2f}", "#22c55e", "dash"))

    if spot is not None and spot > 0:
        price_refs.append((float(spot), f"现价 ${float(spot):.2f}", "#f8fafc", "solid"))

    if top3_puts:
        for rank_i, (k_px, _oi) in enumerate(top3_puts[:3], start=1):
            dash_s = "solid" if rank_i == 1 else ("dash" if rank_i == 2 else "dot")
            col_s = "#ef4444" if rank_i == 1 else ("#f87171" if rank_i == 2 else "#fca5a5")
            price_refs.append((float(k_px), f"PW{rank_i} ${float(k_px):.2f}", col_s, dash_s))
    elif put_wall is not None and put_wall > 0:
        price_refs.append((float(put_wall), f"PW ${float(put_wall):.2f}", "#ef4444", "dash"))

    if price_refs:
        all_px = [p for p, _, _, _ in price_refs] + [float(v) for v in ps]
        p_lo, p_hi = min(all_px) * 0.94, max(all_px) * 1.05
        fig.update_yaxes(
            title_text="期权墙/现价 ($)",
            secondary_y=True,
            range=[p_lo, p_hi],
            showgrid=False,
            tickfont=dict(color="#cbd5e1", size=16),
        )
        # 按价格排序后给标签做轻微 yshift 防重叠
        for idx_p, (p_val, p_lbl, p_col, p_dash) in enumerate(sorted(price_refs, key=lambda x: x[0])):
            fig.add_trace(
                go.Scatter(
                    x=[-0.5, n_pts - 0.5],
                    y=[p_val, p_val],
                    mode="lines",
                    name=p_lbl,
                    showlegend=False,
                    hoverinfo="skip",
                    line=dict(color=p_col, width=1.4 if "CW1" in p_lbl or "PW1" in p_lbl or "现价" in p_lbl else 1.0, dash=p_dash),
                ),
                secondary_y=True,
            )
            fig.add_annotation(
                xref="paper", x=1.01, xanchor="left",
                y=p_val, yref="y2",
                text=p_lbl,
                showarrow=False,
                yshift=(idx_p % 3) * 10 - 1,
                font=dict(color=p_col, size=15),
                bgcolor="rgba(11, 18, 32, 0.85)",
            )

    # 底部干支分组标签
    for g_s, g_e, gz_name, tag_name, is_cl, rep_dt in gz_groups:
        mid_x = (g_s + g_e) / 2.0
        ym_txt = f"{rep_dt.month:02d}/{rep_dt.year} {gz_name}"
        fig.add_annotation(
            x=mid_x, y=0, xref="x", yref="paper", yshift=-54,
            text=f"<b>{ym_txt}</b>", showarrow=False, font=dict(color="#93c5fd", size=15),
        )
        fig.add_annotation(
            x=mid_x, y=0, xref="x", yref="paper", yshift=-84,
            text=f"<b>{tag_name}</b>", showarrow=False,
            bgcolor="#991b1b" if is_cl else "#1e293b",
            font=dict(color="#ffffff" if is_cl else "#fde68a", size=15),
        )

    fig.update_layout(
        title=dict(text=title_txt, font=dict(size=20, color="#f8fafc")),
        height=520,
        margin=dict(l=60, r=125, t=76, b=142),
        paper_bgcolor="#07193b",
        plot_bgcolor="#0b1220",
        font=dict(color="#e2e8f0", size=15),
        showlegend=True,
        legend=dict(orientation="h", y=1.14, x=0.01, font=dict(color="#f8fafc", size=15)),
        xaxis=dict(
            tickmode="array", tickvals=x_pos, ticktext=wk_texts,
            tickangle=0, tickfont=dict(color="#cbd5e1", size=18),
            range=[-0.45, n_pts - 0.55],
            autorange=False,
            ),
        )
    fig.update_yaxes(
        title_text="五行势能 (0-100)", secondary_y=False,
        range=[0, 118], gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=15),
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)

# ==================== 18 周综合进场/出场时间表构建器（历史周读取真实价格） ====================

def _lookup_real_price_on_or_before(hist_df: pd.DataFrame | None, target_dt: date) -> float | None:
    if hist_df is None or hist_df.empty or "dt" not in hist_df or "close" not in hist_df:
        return None
    try:
        dt_series = pd.to_datetime(hist_df["dt"]).dt.date
        close_series = pd.to_numeric(hist_df["close"], errors="coerce")
        valid_mask = dt_series.notna() & close_series.notna() & (dt_series <= target_dt)
        if not bool(valid_mask.any()):
            return None
        sub_dates = dt_series[valid_mask]
        sub_closes = close_series[valid_mask]
        best_idx = sub_dates.idxmax()
        val = float(sub_closes.loc[best_idx])
        return round(val, 2) if np.isfinite(val) and val > 0 else None
    except Exception:
        return None


def _p3_build_18w_schedule(
    today_dt: date,
    spot: float,
    cw: float,
    pw: float,
    rsi14: float,
    stock_el: str,
    user_branch: str,
    user_fav_el: str,
    dual_data: dict[str, Any],
    t1: dict[str, Any],
    t2: dict[str, Any],
    t3: dict[str, Any],
    stop20_px: float,
    hist_df: pd.DataFrame | None = None,
    symbol: str = "",
    factors_21_cache: dict[str, dict[str, Any]] | None = None,
    earnings_date_str: str = "",
) -> dict[str, Any]:
    combined_rows = list(dual_data.get("upper") or []) + list(dual_data.get("lower") or [])
    start_18w = today_dt - timedelta(weeks=2)
    total_weeks = 22
    weeks_18: list[dict[str, Any]] = []

    rsi_buy_boost = float(np.clip((55.0 - rsi14) / 35.0, -0.3, 0.6))
    wall_mid = (cw + pw) / 2.0 if (cw > 0 and pw > 0) else spot
    f21_info = (factors_21_cache or {}).get((symbol or "").upper()) or {}
    bias_21 = float(np.clip(float(f21_info.get("bias_21", 0.0)), -1.0, 1.0))
    net_21 = float(np.clip(float(f21_info.get("net_signal", 0.0)), -1.0, 1.0))
    wuxing_monthly = f21_info.get("wuxing_monthly") or {}
    for w_i in range(total_weeks):
        w_dt = start_18w + timedelta(weeks=w_i)
        ms = _p3_month_state(w_dt, stock_el, user_branch, user_fav_el)
        _h_txt, _f_txt, season_score = _P3_SEASONAL_NOTES.get(w_dt.month, ("常规交易月", "机构均衡配置", 0.58))

        matched_d = min(combined_rows, key=lambda r: abs((r["dt"] - w_dt).days)) if combined_rows else None
        dyn_energy = float(matched_d["energy"]) if matched_d else 55.0
        dyn_price = float(matched_d["price"]) if matched_d else spot

        ym_key = w_dt.strftime("%Y-%m")
        wuxing_match_pts = (
            float(np.clip(float(wuxing_monthly[ym_key]), -1.0, 1.0)) * 22.0
            if ym_key in wuxing_monthly
            else (18.0 if (ms["suit"] == "适合买" and not ms["is_clash"]) else (-22.0 if ms["is_clash"] else 4.0))
        )
        season_pts = (season_score - 0.5) * 32.0
        opt_pos_pts = float(np.clip((wall_mid - spot) / max(spot, 1.0) * 90.0, -12.0, 14.0))
        sa_pts = rsi_buy_boost * 8.0 + bias_21 * 14.0 + net_21 * 8.0

        entry_score = round(
            float(np.clip(50.0 + (62.0 - dyn_energy) * 0.45 + wuxing_match_pts - season_pts * 0.4 + sa_pts, 10.0, 98.0)),
            1,
        )
        exit_score = round(
            float(np.clip(45.0 + (dyn_energy - 50.0) * 0.65 + season_pts * 0.65 - (18.0 if ms["is_clash"] else 0.0) + opt_pos_pts, 10.0, 98.0)),
            1,
        )

        is_real_px = False
        if w_i < 2:
            real_px = _lookup_real_price_on_or_before(hist_df, w_dt)
            if real_px is not None:
                proj_px = real_px
                is_real_px = True
            else:
                proj_px = round(spot * (1.0 + (w_i - 2) * 0.012), 2)
        elif w_i == 2:
            proj_px = round(spot, 2)
            is_real_px = True
        else:
            wk_step = w_i - 2
            # 1) 21因子主偏置（去掉 cos，避免与 wave_move 重复共振）
            f21_move = bias_21 * 0.011 + net_21 * 0.005

            # 2) 五行底色 + 个人/个股匹配修正（不再只在 else 生效）
            ym_key = w_dt.strftime("%Y-%m")
            base_wx = (
                float(np.clip(float(wuxing_monthly[ym_key]), -1.0, 1.0)) * 0.020
                if ym_key in wuxing_monthly
                else (0.008 if ms.get("suit") == "适合买" else -0.004)
            )
            match_tilt = -0.018 if ms.get("is_clash") else (0.006 if ms.get("suit") == "适合买" else 0.0)
            wuxing_move = base_wx + match_tilt

            # 3) 12月/季节周期 + 到期日加权的期权墙引力
            season_move = (season_score - 0.56) * 0.028
            energy_move = (dyn_energy - 55.0) * 0.0004 * (t1.get("drop_pct", 10.0) / 10.0)
            prev_px = weeks_18[-1]["price"] if weeks_18 else spot
            exp_mult = 1.0  # 安全兜底，避免未定义 w_meta 报错
            wall_pull = 0.0
            if cw and prev_px > cw * 0.98:
                wall_pull -= 0.020 * exp_mult
            if pw and prev_px < pw * 1.02:
                wall_pull += 0.016 * exp_mult

            # 4) 单一周期波浪
            wave_move = 0.015 * np.sin(wk_step * 0.65 + (bias_21 + net_21) * 1.8)

            wk_ret = float(
                np.clip(
                    f21_move + wuxing_move + season_move + energy_move + wall_pull + wave_move,
                    -0.06,
                    0.06,
                )
            )
            proj_px = round(max(stop20_px * 0.85, prev_px * (1.0 + wk_ret)), 2)

        earn_dt_obj = _p3_parse_date(earnings_date_str)
        is_earnings_wk = (earn_dt_obj is not None) and (abs((w_dt - earn_dt_obj).days) <= 3)
        weeks_18.append({
            "idx": w_i,
            "dt": w_dt,
            "label": w_dt.strftime("%m/%d"),
            "gz": ms["gz"],
            "tag": ms["tag"],
            "is_clash": ms["is_clash"],
            "price": proj_px,
            "is_real_px": is_real_px,
            "dyn_energy": dyn_energy,
            "dyn_price": dyn_price,
            "entry_score": entry_score,
            "exit_score": exit_score,
            "is_earnings": is_earnings_wk,
        })

    future_pool = [r for r in weeks_18 if 3 <= r["idx"] <= 19] or [r for r in weeks_18 if r["idx"] >= 2]
    px_min = min(r["price"] for r in future_pool)
    px_max = max(r["price"] for r in future_pool)
    px_span = max(px_max - px_min, 1e-6)

    def _adj_entry(r: dict[str, Any]) -> float:
        low_bonus = (px_max - r["price"]) / px_span * 25.0
        clash_pen = -20.0 if r.get("is_clash") else 0.0
        return float(r.get("entry_score", 0.0)) + low_bonus + clash_pen

    best_entry = max(future_pool, key=_adj_entry)

    exit_candidates = [r for r in future_pool if r["idx"] > best_entry["idx"] and r["price"] > best_entry["price"]]
    exit_pool = exit_candidates or [r for r in future_pool if r["idx"] > best_entry["idx"]] or future_pool

    def _adj_exit(r: dict[str, Any]) -> float:
        high_bonus = (r["price"] - px_min) / px_span * 25.0
        return float(r.get("exit_score", 0.0)) + high_bonus

    best_exit = max(exit_pool, key=_adj_exit)

    return {
        "weeks": weeks_18,
        "anchor_idx": 2,
        "anchor_label": weeks_18[2]["label"],
        "best_entry": best_entry,
        "best_exit": best_exit,
    }


def _p3_render_18w_timeline_chart(
    symbol: str,
    spot: float,
    cw: float,
    pw: float,
    t1: dict[str, Any],
    t2: dict[str, Any],
    t3: dict[str, Any],
    stop20_px: float,
    sched: dict[str, Any],
    chart_key: str,
    factor_tilt: float = 0.0,
) -> None:
    if not HAS_PLOTLY:
        return
    weeks = sched["weeks"]
    x_lbls = [w["label"] for w in weeks]
    px_vals = [w["price"] for w in weeks]
    anchor_idx = sched["anchor_idx"]
    best_entry = sched["best_entry"]
    best_exit = sched["best_exit"]
    
    tilt = max(-1.0, min(1.0, float(factor_tilt or 0.0)))
    if abs(tilt) > 1e-6 and px_vals:
        n_w = len(px_vals)
        px_vals = [
            round(
                float(p) * (1.0 + tilt * 0.02 * (i / max(1, n_w - 1))),
                2,
            )
            for i, p in enumerate(px_vals)
        ]

    fig = go.Figure()
    fig = go.Figure()

    fig.add_vrect(
        x0=x_lbls[max(0, best_entry["idx"] - 1)],
        x1=x_lbls[min(len(x_lbls) - 1, best_entry["idx"] + 2)],
        fillcolor="rgba(22, 163, 74, 0.28)",
        line_width=0,
    )
    fig.add_vrect(
        x0=x_lbls[max(0, best_entry["idx"] + 2)],
        x1=x_lbls[max(0, best_exit["idx"] - 1)],
        fillcolor="rgba(234, 179, 8, 0.08)",
        line_width=0,
    )
    fig.add_vrect(
        x0=x_lbls[max(0, best_exit["idx"] - 1)],
        x1=x_lbls[-1],
        fillcolor="rgba(220, 38, 38, 0.28)",
        line_width=0,
    )

    fig.add_hrect(
        y0=min(cw, pw),
        y1=max(cw, pw),
        fillcolor="rgba(34, 197, 94, 0.22)",
        line_width=0,
    )

    fig.add_vline(
        x=x_lbls[anchor_idx],
        line_color="#0f172a",
        line_width=2.4,
    )

    fig.add_trace(
        go.Scatter(
            x=x_lbls,
            y=px_vals,
            mode="lines+markers+text",
            name=f"{symbol} 18周+延伸走势",
            text=[f"${v:.1f}" if i % 2 == 0 or i in (anchor_idx, best_entry["idx"], best_exit["idx"]) else "" for i, v in enumerate(px_vals)],
            textposition="top center",
            textfont=dict(size=14, color="#0f172a"),
            line=dict(color="#0f172a", width=2.8),
            marker=dict(size=7, color="#0f172a"),
            hovertemplate="%{customdata[0]}<br>%{customdata[3]}: $%{y:.2f}<br>进场分: %{customdata[1]} · 出场分: %{customdata[2]}<extra></extra>",
            customdata=[
                [
                    f"{w['label']} ({w['gz']}·{w['tag']})",
                    w["entry_score"],
                    w["exit_score"],
                    "实际收盘价" if w.get("is_real_px") else "推演价",
                ]
                for w in weeks
            ],
        )
    )

    fig.add_trace(
        go.Scatter(
            x=[x_lbls[anchor_idx]],
            y=[spot],
            mode="markers+text",
            name="现价锚点圆圈",
            text=[f"● 现价锚点 ${spot:.2f}"],
            textposition="top left",
            textfont=dict(color="#0f172a", size=16),
            marker=dict(
                size=18,
                color="#facc15",
                line=dict(color="#0f172a", width=3.2),
                symbol="circle",
            ),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=[best_entry["label"]],
            y=[best_entry["price"]],
            mode="markers",
            name="最佳进场时间点",
            marker=dict(size=16, color="#16a34a", line=dict(color="#ffffff", width=2.5), symbol="triangle-up"),
        )
    )
    fig.add_annotation(
        x=best_entry["label"],
        y=best_entry["price"],
        text=f"最佳进场 {best_entry['label']} (${best_entry['price']:.2f})",
        showarrow=True,
        arrowhead=2,
        ax=0,
        ay=34,
        bgcolor="#052e16",
        bordercolor="#22c55e",
        font=dict(color="#dcfce7", size=14),
    )

    fig.add_trace(
        go.Scatter(
            x=[best_exit["label"]],
            y=[best_exit["price"]],
            mode="markers",
            name="最佳出场时间点",
            marker=dict(size=16, color="#dc2626", line=dict(color="#ffffff", width=2.5), symbol="triangle-down"),
        )
    )
    fig.add_annotation(
        x=best_exit["label"],
        y=best_exit["price"],
        text=f"最佳出场 {best_exit['label']} (${best_exit['price']:.2f})",
        showarrow=True,
        arrowhead=2,
        ax=0,
        ay=-34,
        bgcolor="#450a0a",
        bordercolor="#f87171",
        font=dict(color="#fee2e2", size=14),
    )

    level_lines = [
        (t3["tp_px"], f"止盈3(+{t3['tp_pct']:.1f}%) ${t3['tp_px']:.2f}", "#15803d", "dot"),
        (t1["tp_px"], f"止盈1(+{t1['tp_pct']:.1f}%) ${t1['tp_px']:.2f}", "#16a34a", "dash"),
        (spot, f"现价 ${spot:.2f}", "#0f172a", "solid"),
        (t1["buy_px"], f"买1 -{t1['drop_pct']:.1f}% ${t1['buy_px']:.2f}", "#2563eb", "dash"),
        (t2["buy_px"], f"买2 -{t2['drop_pct']:.1f}% ${t2['buy_px']:.2f}", "#d97706", "dash"),
        (t3["buy_px"], f"买3 -{t3['drop_pct']:.1f}% ${t3['buy_px']:.2f}", "#dc2626", "dash"),
        (stop20_px, f"止损 -20.0% ${stop20_px:.2f}", "#991b1b", "longdash"),
    ]
    y_shifts = [12, 0, -12, 0, 0, 0, 0]
    for idx_l, (l_px, l_txt, l_col, l_dash) in enumerate(level_lines):
        fig.add_hline(y=l_px, line_dash=l_dash, line_color=l_col, line_width=1.5)
        shift_y = y_shifts[idx_l] if idx_l < len(y_shifts) else 0
        fig.add_annotation(
            xref="paper",
            x=1.015,
            xanchor="left",
            y=l_px,
            yref="y",
            text=l_txt,
            showarrow=False,
            yshift=shift_y,
            font=dict(size=12, color=l_col, family="sans-serif"),
            bgcolor="rgba(255,255,255,0.92)",
            borderpad=1,
        )
    y_all = px_vals + [t3["tp_px"], t3["buy_px"], stop20_px, cw, pw]
    fig.update_layout(
        height=490,
        margin=dict(l=104, r=165, t=66, b=52),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a", size=15),
        showlegend=False,
        xaxis=dict(showgrid=True, gridcolor="#f1f5f9", tickfont=dict(size=13)),
        yaxis=dict(
            title=f"{symbol} 18周推演价 ($)",
            range=[min(y_all) * 0.92, max(y_all) * 1.06],
            showgrid=True,
            gridcolor="#e2e8f0",
            tickfont=dict(size=15),
        ),
    )
    earnings_labels = [w["label"] for w in weeks if w.get("is_earnings")]
    for e_lbl in earnings_labels:
        fig.add_shape(
            type="line",
            x0=e_lbl,
            x1=e_lbl,
            y0=0,
            y1=1,
            xref="x",
            yref="paper",
            line=dict(color="#7c3aed", width=1.8, dash="dash"),
        )
        fig.add_annotation(
            x=e_lbl,
            y=1.0,
            xref="x",
            yref="paper",
            text="财报日",
            showarrow=False,
            yshift=10,
            font=dict(size=12, color="#7c3aed"),
        )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


# ==================== 矩阵渲染（图 2 嵌入式中轴 + 无外框4黑线 + 无中间横线 + 当日高低收+MaxPain） ====================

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
                    name="收",
                    text=[f"收{v:.1f}" for v in hist_c],
                    textposition="top left",
                    textfont=dict(size=14, color="#0f172a"),
                    line=dict(color="#0f172a", width=2.2),
                    marker=dict(size=7, color="#0f172a"),
                    cliponaxis=False,
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=hist_x,
                    y=hist_h,
                    mode="lines+text",
                    name="高",
                    text=[f"高{v:.1f}" for v in hist_h],
                    textposition="top right",
                    textfont=dict(size=15, color="#475569"),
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
                    textfont=dict(size=15, color="#475569"),
                    line=dict(color="#64748b", width=1.4, dash="dot"),
                )
            )

    today_col = next((c for c in columns_spec if c.get("is_today")), None)

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=cw_vals,
            mode="lines+markers+text",
            name="Call墙",
            text=[f"{v:g}" if v is not None else "" for v in cw_vals],
            textposition="top center",
            textfont=dict(size=16, color="#15803d"),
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
            text=[f"MP {v:g}" if v is not None else "" for v in mp_vals],
            textposition="top center",
            textfont=dict(size=16, color="#1d4ed8"),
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
            textfont=dict(size=16, color="#b91c1c"),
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
    if today_col is not None and today_col.get("today_high") is not None and today_col.get("today_low") is not None:
        y_candidates.extend([float(today_col["today_high"]), float(today_col["today_low"])])
    y_lo = min(y_candidates) * 0.89 if y_candidates else spot * 0.85
    y_hi = max(y_candidates) * 1.14 if y_candidates else spot * 1.15

    fig.update_layout(
        height=320,
        margin=dict(l=124, r=12, t=10, b=24),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#0f172a", size=13),
        showlegend=False,
        xaxis=dict(
            type="category",
            categoryorder="array",
            categoryarray=x_labels,
            showgrid=True,
            gridcolor="#e2e8f0",
            tickfont=dict(size=13),
        ),
        yaxis=dict(
            range=[y_lo, y_hi],
            showgrid=True,
            gridcolor="#e2e8f0",
            tickfont=dict(size=13),
        ),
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
    th_cells = [f"<th style='font-size:16px;'>{columns_spec[0]['corner_title']}</th>"]
    for col in columns_spec:
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        badge = ""
        if col.get("is_today"):
            badge = (
                "<div style='font-size:12px;color:#15803d;font-weight:800;'>今日到期</div>"
                if col.get("is_today_exp")
                else "<div style='font-size:12px;color:#64748b;font-weight:700;'>非到期日</div>"
            )
        th_cells.append(
            f"<th{cls}>"
            f"<div style='font-size:18px; font-weight:900;'>{col['date_label']}</div>"
            f"<div style='font-size:15px; font-weight:700; color:#334155;'>{col['sub_label']}</div>"
            f"<div style='font-size:15px; font-weight:900; color:#1d4ed8;'>{col['cw_label']}</div>"
            f"{badge}"
            f"</th>"
        )

    call_cells = ["<td style='font-weight:900; background:#f8fafc; font-size:16px;'>上3档 Call</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist") and not col.get("has_repo_data"):
            call_cells.append(f"<td{cls} style='color:#64748b; font-weight:700;'>—</td>")
        else:
            col_calls = col.get("top3_calls")
            lines = []
            if col_calls:
                for rank_i, (k_px, oi_val) in enumerate(col_calls[:3]):
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:15px; {bg}'>"
                        f"<b>{float(k_px):g}</b><span>{int(oi_val):,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.08
                for rank_i, (k_px, base_oi) in enumerate(default_top3_calls[:3]):
                    adj_k = round(k_px + (idx - 3) * (2.5 if spot >= 100 else 1.0), 1)
                    adj_oi = int(base_oi * mult * (1.15 - rank_i * 0.1))
                    bg = "background:#dcfce7;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:15px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            call_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    def _fmt_em_cell(col: dict[str, Any], side: str) -> str:
        if col.get("is_hist") and not col.get("has_repo_data"):
            return "<td style='color:#64748b; font-weight:700'>—</td>"

        cls = "sa-em-plus" if side == "plus" else "sa-em-minus"
        label = "EM+" if side == "plus" else "EM-"
        keys = ("em_plus", "em_up") if side == "plus" else ("em_minus", "em_down")

        val = None
        for k in keys:
            raw = col.get(k)
            if raw is not None and str(raw).strip().lower() not in ("", "none", "null", "nan"):
                try:
                    val = float(raw)
                    break
                except (TypeError, ValueError):
                    pass

        if val is None and col.get("close") is not None and col.get("em_move") is not None:
            try:
                close_v = float(col["close"])
                move_v = float(col["em_move"])
                val = close_v + move_v if side == "plus" else close_v - move_v
            except (TypeError, ValueError):
                val = None

        if val is None:
            return f"<td class='{cls}'>{label} —</td>"
        return f"<td class='{cls}'>{label} ${val:.2f}</td>"

    em_plus_cells = ["<td class='sa-em-plus'>EM +</td>"] + [
        _fmt_em_cell(col, "plus") for col in columns_spec
    ]

    colgroup_html = (
        "<colgroup>"
        "<col style='width:112px;'>"
        + "".join("<col>" for _ in columns_spec)
        + "</colgroup>"
    )

    top_html = (
        "<div style='overflow-x:auto; background:#ffffff; padding:0; margin:0; border:none;'>"
        "<table class='sa-matrix-table' style='table-layout:fixed; margin:0; border:none;'>"
        + colgroup_html
        + "<thead><tr>" + "".join(th_cells) + "</tr></thead><tbody>"
        + "<tr>" + "".join(call_cells) + "</tr>"
        + "<tr>" + "".join(em_plus_cells) + "</tr>"
        + "</tbody></table></div>"
    )
    st.markdown(top_html, unsafe_allow_html=True)
    _p3_render_embedded_matrix_line_chart(
        columns_spec,
        spot,
        chart_key=chart_key,
        include_past_ohlc=include_past_ohlc,
    )

    em_minus_cells = ["<td class='sa-em-minus'>EM -</td>"] + [
        _fmt_em_cell(col, "minus") for col in columns_spec
    ]
    put_cells = ["<td style='font-weight:900; background:#f8fafc; font-size:16px;'>下3档 Put</td>"]
    for idx, col in enumerate(columns_spec):
        cls = " class='sa-col-today'" if col.get("is_today") else ""
        if col.get("is_hist") and not col.get("has_repo_data"):
            put_cells.append(f"<td{cls} style='color:#64748b; font-weight:700;'>—</td>")
        else:
            col_puts = col.get("top3_puts")
            lines = []
            if col_puts:
                for rank_i, (k_px, oi_val) in enumerate(col_puts[:3]):
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:15px; {bg}'>"
                        f"<b>{float(k_px) if k_px is not None else 0:g}</b><span>{int(float(oi_val)) if oi_val is not None else 0:,}</span></div>"
                    )
            else:
                mult = 1.0 + idx * 0.07
                for rank_i, (k_px, base_oi) in enumerate(default_top3_puts[:3]):
                    adj_k = round(max(1.0, k_px - (idx - 3) * (2.0 if spot >= 100 else 0.5)), 1)
                    adj_oi = int(base_oi * mult * (1.1 - rank_i * 0.08))
                    bg = "background:#fee2e2;" if rank_i == 0 else ""
                    lines.append(
                        f"<div style='display:flex; justify-content:space-between; padding:3px 5px; font-size:15px; {bg}'>"
                        f"<b>{adj_k:g}</b><span>{adj_oi:,}</span></div>"
                    )
            put_cells.append(f"<td{cls}>{''.join(lines)}</td>")

    bottom_html = (
        "<div style='overflow-x:auto; background:#ffffff; padding:0; margin:-18px 0 0 0; border:none; position:relative; z-index:2;'>"
        "<table class='sa-matrix-table' style='table-layout:fixed; margin:0; border:none;'>"
        + colgroup_html
        + "<tbody>"
        "<tr>" + "".join(em_minus_cells) + "</tr>"
        "<tr>" + "".join(put_cells) + "</tr>"
        "</tbody></table></div>"
    )
    st.markdown(bottom_html, unsafe_allow_html=True)


# ==================== 第 3 页主渲染函数 ====================

def render_options_intelligence_page(symbol: str, quote_row: dict[str, Any] | None = None) -> None:
    """第 3 页完整渲染函数。"""
    _p3_inject_css()
    st.session_state.setdefault("p3_timeframe", "6个月")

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

    live_spot, live_prev, spot_src_tag = _p3_fetch_latest_spot(chosen_sym, use_live=use_live, nonce=nonce)

    safe_q_row = q_row or {}
    q_today = safe_q_row.get("today")
    q_prev = safe_q_row.get("prev")

    if q_today is not None and float(q_today) > 0:
        spot = round(float(q_today), 2)
        prev = round(float(q_prev), 2) if (q_prev is not None and float(q_prev) > 0) else (
            float(live_prev) if live_prev else (float(hist_df["close"].iloc[-2]) if len(hist_df) >= 2 else spot)
        )
    elif live_spot is not None and float(live_spot) > 0:
        spot = round(float(live_spot), 2)
        prev = float(
            live_prev
            or q_prev
            or (hist_df["close"].iloc[-2] if len(hist_df) >= 2 else spot)
        )
    elif hist_is_live and not hist_df.empty:
        spot = round(float(hist_df["close"].iloc[-1]), 2)
        prev = float(hist_df["close"].iloc[-2]) if len(hist_df) >= 2 else spot
    else:
        spot = spot_seed
        prev = float(hist_df["close"].iloc[-2]) if len(hist_df) >= 2 else spot

    if not hist_df.empty and spot > 0:
        hist_df = hist_df.copy()
        hist_df.iloc[-1, hist_df.columns.get_loc("close")] = spot
        spot = round(float(hist_df["close"].iloc[-1]), 2)
        prev = round(float(hist_df["close"].iloc[-2]), 2) if len(hist_df) >= 2 else spot
        spot_src_tag = "YF历史收盘"
    else:
        spot = spot_seed
        prev = float(q_row.get("prev") or (hist_df["close"].iloc[-2] if len(hist_df) >= 2 else spot))
        spot_src_tag = "主页面/兜底价"

    chg_pct = ((spot - prev) / prev * 100.0) if prev > 0 else 0.0
    raw_hi52 = float(q_row.get("hi52") or (round(float(hist_df["close"].max()), 2) if not hist_df.empty else round(spot * 1.35, 2)))
    raw_lo52 = float(q_row.get("lo52") or (round(float(hist_df["close"].min()), 2) if not hist_df.empty else round(spot * 0.72, 2)))
    hi52 = round(max(raw_hi52, spot), 2)
    lo52 = round(min(raw_lo52, spot), 2)
    rsi14 = float(q_row.get("rsi") or 42.0)
    pe_val = q_row.get("pe")
    eps_val = q_row.get("eps")
    mkt_cap_str = str(q_row.get("mkt_cap") or "—")
    earn_date_str = _p3_resolve_earnings_date(
    symbol=chosen_sym,
    q_row=q_row,
    today_dt=datetime.now().date(),
    use_live=use_live,
    nonce=nonce,
)
    
    chg_pct = ((spot - prev) / prev * 100.0) if prev > 0 else 0.0
    hi52 = float(q_row.get("hi52") or (round(float(hist_df["close"].max()), 2) if not hist_df.empty else round(spot * 1.35, 2)))
    lo52 = float(q_row.get("lo52") or (round(float(hist_df["close"].min()), 2) if not hist_df.empty else round(spot * 0.72, 2)))
    rsi14 = float(q_row.get("rsi") or 42.0)
    pe_val = q_row.get("pe")
    eps_val = q_row.get("eps")
    mkt_cap_str = str(q_row.get("mkt_cap") or "—")
    earn_date_str = _p3_resolve_earnings_date(
    symbol=chosen_sym,
    q_row=q_row,
    today_dt=datetime.now().date(),
    use_live=use_live,
    nonce=nonce,
)
    raw_day_hi = q_row.get("high") or q_row.get("day_high")
    raw_day_lo = q_row.get("low") or q_row.get("day_low")
    if raw_day_hi is not None and raw_day_lo is not None and float(raw_day_hi) > 0 and float(raw_day_lo) > 0:
        today_hi_val: float | None = round(float(raw_day_hi), 2)
        today_lo_val: float | None = round(float(raw_day_lo), 2)
    elif not hist_df.empty and "high" in hist_df and "low" in hist_df:
        last_dt = hist_df["dt"].iloc[-1].date()
        if last_dt == datetime.now().date():
            today_hi_val = round(float(hist_df["high"].iloc[-1]), 2)
            today_lo_val = round(float(hist_df["low"].iloc[-1]), 2)
        else:
            today_hi_val = round(max(spot, float(hist_df["high"].iloc[-1])), 2)
            today_lo_val = round(min(spot, float(hist_df["low"].iloc[-1])), 2)
    else:
        today_hi_val = None
        today_lo_val = None
    if today_hi_val is not None:
        today_hi_val = round(max(today_hi_val, spot), 2)
    if today_lo_val is not None:
        today_lo_val = round(min(today_lo_val, spot), 2)
    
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

    today_dt = datetime.now().date()
    gz_prof = _p3_calc_ganzhi(chosen_sym, custom_bday=birthdays.get(chosen_sym, ""))
    user_bday_dt = date(1974, 11, 28)
    _u_pillar, user_branch, user_el, user_animal = _p3_year_pillar(user_bday_dt)
    user_fav_el = "木/水"

    dual_data = _p3_compute_dual_track_wuxing(
        symbol=chosen_sym,
        stock_el=gz_prof["element"],
        spot_price=spot,
        today_dt=today_dt,
        user_branch=user_branch,
        user_fav_el=user_fav_el,
        use_live=use_live,
        nonce=nonce,
    )

    vol_model = _p3_calc_hist_vol_tiers(chosen_sym, spot, use_live=use_live, nonce=nonce)
    tiers = vol_model["tiers"]
    t1, t2, t3 = tiers[0], tiers[1], tiers[2]
    stop20_px = float(vol_model["stop20_px"])

    sched_18w = _p3_build_18w_schedule(
        today_dt=today_dt,
        spot=spot,
        cw=cw,
        pw=pw,
        rsi14=rsi14,
        stock_el=gz_prof["element"],
        user_branch=user_branch,
        user_fav_el=user_fav_el,
        dual_data=dual_data,
        t1=t1,
        t2=t2,
        t3=t3,
        stop20_px=stop20_px,
        hist_df=hist_df,
        earnings_date_str=earn_date_str,
    )
    be_entry = sched_18w["best_entry"]
    be_exit = sched_18w["best_exit"]

    # ==================== [1] 顶部主区：18周进场/出场时间表 ====================
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-weight:900; font-size:18px; color:#f8fafc;'>"
        f"🧭 {chosen_sym} 18周进场出场时间表（融合动态能量·统计·期权·12月季节·五行生肖）"
        f"<span style='color:#4ade80;'> · 最佳进场 {be_entry['label']} (${be_entry['price']:.2f})</span>"
        f"<span style='color:#f87171;'> · 最佳出场 {be_exit['label']} (${be_exit['price']:.2f})</span></div></div>",
        unsafe_allow_html=True,
    )
    comp_21 = _get_21_factor_composite_for_oi(chosen_sym)
    base_10 = float(comp_21.get("avg_10") or 5.5)
    score_100 = float(comp_21.get("score_100") or base_10 * 10.0)
    factor_tilt = max(-1.0, min(1.0, (base_10 - 5.5) / 4.5))
    st.caption(
        f"21因子总分：{base_10:.2f}/10（{score_100:.0f}分）· "
        f"🟢 {comp_21.get('green', 0)} / 🟡 {comp_21.get('yellow', 0)} / 🔴 {comp_21.get('red', 0)} · "
        f"倾向：{comp_21.get('bias', '中性')}（倾斜系数 {factor_tilt:+.2f}）"
    )
    _p3_render_18w_timeline_chart(
        symbol=chosen_sym,
        spot=spot,
        cw=cw,
        pw=pw,
        t1=t1,
        t2=t2,
        t3=t3,
        stop20_px=stop20_px,
        sched=sched_18w,
        chart_key=f"p3_18w_timeline_{chosen_sym}",
        factor_tilt=factor_tilt,
    )

    m_badges = [
        f"<span style='background:{'#fee2e2' if (i in (0, 1, 3)) else '#fef9c3'}; "
        f"color:{'#b91c1c' if (i in (0, 1, 3)) else '#a16207'}; padding:5px 12px; border-radius:5px; font-weight:800; font-size:15px; margin-right:8px;'>"
        f"{_p3_add_months(today_dt, i).strftime('%m/%y')} {'红' if (i in (0, 1, 3)) else '黄'}</span>"
        for i in range(5)
    ]
    st.markdown(f"<div style='margin:6px 0 10px 0; font-size:15px;'><b>月份状态栏：</b> {''.join(m_badges)}</div>", unsafe_allow_html=True)

    card_cols = st.columns(4, gap="small")
    four_cards = [
        (
            t1["name"],
            f"买 -{t1['drop_pct']:.2f}% (${t1['buy_px']:.2f})",
            f"止盈 +{t1['tp_pct']:.2f}% (${t1['tp_px']:.2f}) · 资金 {t1['alloc_pct']}%",
            "#38bdf8",
        ),
        (
            t2["name"],
            f"买 -{t2['drop_pct']:.2f}% (${t2['buy_px']:.2f})",
            f"止盈 +{t2['tp_pct']:.2f}% (${t2['tp_px']:.2f}) · 资金 {t2['alloc_pct']}%",
            "#f59e0b",
        ),
        (
            t3["name"],
            f"买 -{t3['drop_pct']:.2f}% (${t3['buy_px']:.2f})",
            f"止盈 +{t3['tp_pct']:.2f}% (${t3['tp_px']:.2f}) · 资金 {t3['alloc_pct']}%",
            "#f87171",
        ),
        (
            "风控 · 硬止损线",
            f"-20.00% (${stop20_px:.2f})",
            "预留 20% 机动风控金 · 严格执行止损",
            "#ef4444",
        ),
    ]
    for c_box, (c_title, c_main, c_sub, c_col) in zip(card_cols, four_cards):
        with c_box:
            st.markdown(
                f"<div class='sa-order-card' style='border-top:4px solid {c_col};'>"
                f"<div style='color:#f8fafc; font-weight:900; font-size:17px;'>{c_title}</div>"
                f"<div style='color:{c_col}; font-weight:900; font-size:20px; margin:6px 0;'>{c_main}</div>"
                f"<div style='color:#cbd5e1; font-size:14px;'>{c_sub}</div>"
                f"</div>",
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

    # ==================== [2] 期权墙区间走势图（标题 -> 周期按钮 -> 走势图） ====================
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-weight:900; font-size:18px; color:#f8fafc;'>"
        f"🧱 {chosen_sym} 期权墙支撑与阻力区间结构（CALL Wall ${cw:.2f} / PUT Wall ${pw:.2f}）</div></div>",
        unsafe_allow_html=True,
    )
    wall_tf_cols = st.columns(len(tf_options), gap="small")
    for idx_wt, wtf_label in enumerate(tf_options):
        w_lbl = f"● {wtf_label}" if cur_tf == wtf_label else wtf_label
        if wall_tf_cols[idx_wt].button(w_lbl, key=f"p3_wall_tf_btn_{wtf_label}", use_container_width=True):
            st.session_state.p3_timeframe = wtf_label
            st.rerun()
    if HAS_PLOTLY and not hist_df.empty:
        wall_tag = "YF实盘期权墙" if opt_is_live else "估算期权墙"
        fig_wall = go.Figure()
        fig_wall.add_hrect(
            y0=min(cw, pw),
            y1=max(cw, pw),
            fillcolor="rgba(34, 197, 94, 0.16)",
            line_width=0,
        )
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
            line_width=2.2,
            annotation_text=f"● CALL Wall ({wall_tag}): ${cw:.2f}",
            annotation_position="top right",
            annotation_yshift=16,
            annotation_font=dict(color="#4ade80", size=17),
        )
        fig_wall.add_hline(
            y=pw,
            line_dash="dash",
            line_color="#f87171",
            line_width=2.2,
            annotation_text=f"● PUT Wall ({wall_tag}): ${pw:.2f}",
            annotation_position="bottom right",
            annotation_yshift=-16,
            annotation_font=dict(color="#f87171", size=17),
        )
        fig_wall.add_hline(
            y=spot,
            line_dash="dot",
            line_color="#94a3b8",
            line_width=1.6,
            annotation_text=f" ◀ 现价 ${spot:.2f} ",
            annotation_position="right",
            annotation_font=dict(color="#ffffff", size=16),
            annotation_bgcolor="#0284c7",
        )
        w_min = min(float(hist_df["close"].min()), pw, spot) * 0.92
        w_max = max(float(hist_df["close"].max()), cw, spot) * 1.06
        fig_wall.update_layout(
            height=410,
            margin=dict(l=20, r=120, t=34, b=40),
            paper_bgcolor="#07193b",
            plot_bgcolor="#0b1220",
            font=dict(color="#e2e8f0", size=15),
            showlegend=False,
            xaxis=dict(showgrid=False, tickfont=dict(color="#cbd5e1", size=14)),
            yaxis=dict(side="right", range=[w_min, w_max], showgrid=True, gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=14)),
        )
        st.plotly_chart(fig_wall, use_container_width=True, key=f"p3_wall_chart_{chosen_sym}_{cur_tf}")

    # ==================== [3] 监控期权走势（按星期显示） ====================
    factor_score = round(float(np.clip(100.0 - rsi14 * 0.65, 25.0, 92.0)), 1)
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:22px; font-weight:800; color:#38bdf8;'>8. 监控期权走势（按星期显示 · 6个月）— {chosen_sym}</div>"
        f"<div style='color:#93c5fd; font-weight:700; font-size:16px;'>现价 ${spot:.2f} · 昨收 ${prev:.2f} · 因子分 {factor_score:.1f}/100</div></div>",
        unsafe_allow_html=True,
    )
    wk_start = today_dt - timedelta(weeks=8)
    wk_axis_dates = [wk_start + timedelta(weeks=i) for i in range(26)]
    wk_axis_labels = [d.strftime("%m/%d") for d in wk_axis_dates]
    opt_wk_vals = [
        round(float(np.clip(factor_score - 8.0 + 16.0 * np.sin(i * 0.24), 35.0, 95.0)), 1)
        for i in range(26)
    ]
    if HAS_PLOTLY:
        fig3 = make_subplots(specs=[[{"secondary_y": True}]])
        now_wk_lbl = wk_axis_labels[8]
        fig3.add_vrect(x0=now_wk_lbl, x1=wk_axis_labels[-1], fillcolor="rgba(59, 130, 246, 0.08)", line_width=0)
        fig3.add_vline(x=now_wk_lbl, line_color="#eab308", line_width=2)
        fig3.add_trace(
            go.Scatter(
                x=wk_axis_labels,
                y=opt_wk_vals,
                mode="lines+markers+text",
                name="期权指数",
                text=[f"{v:.1f}" if i % 3 == 0 else "" for i, v in enumerate(opt_wk_vals)],
                textposition="top center",
                textfont=dict(size=15),
                line=dict(color="#1d4ed8", width=2.8),
                marker=dict(size=8, color="#1d4ed8"),
            ),
            secondary_y=False,
        )
        fig3.add_trace(
            go.Scatter(
                x=wk_axis_labels,
                y=[round(cw * (0.95 + 0.06 * np.sin(i * 0.3)), 2) for i in range(26)],
                mode="lines",
                name="Call 墙参考 ($)",
                line=dict(color="#15803d", width=2.2, dash="dash"),
            ),
            secondary_y=True,
        )
        fig3.add_trace(
            go.Scatter(
                x=wk_axis_labels,
                y=[round(pw * (0.98 + 0.05 * np.cos(i * 0.3)), 2) for i in range(26)],
                mode="lines",
                name="Put 墙参考 ($)",
                line=dict(color="#b91c1c", width=2.2, dash="dot"),
            ),
            secondary_y=True,
        )
        fig3.update_layout(
            title=dict(
                text=f"监控期权走势 — {chosen_sym}（按星期逐周显示 · 共26周）",
                font=dict(size=18, color="#0f172a"),
            ),
            height=360,
            margin=dict(l=55, r=55, t=68, b=44),
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            font=dict(color="#0f172a", size=15),
            legend=dict(orientation="h", y=1.10, x=0.01),
        )
        fig3.update_yaxes(title_text="期权指数", secondary_y=False)
        fig3.update_yaxes(title_text="墙位 ($)", secondary_y=True)
        st.plotly_chart(fig3, use_container_width=True, key=f"p3_opt_wk_{chosen_sym}")

    st.markdown(
        f"<div class='sa-green-banner'>监控期权走势 · {chosen_sym}（{wk_axis_labels[0]} ~ {wk_axis_labels[-1]} 按周）："
        f"当前周指数 {opt_wk_vals[8]:.1f} → 后续均势 {round(float(np.mean(opt_wk_vals[9:])), 1):.1f}</div>",
        unsafe_allow_html=True,
    )

    # ==================== [4] 动态滚动态势能量程序 ====================
    st.markdown(
        f"<div style='background:#07193b; border:1px solid #1d4ed8; border-radius:8px; padding:14px 18px; margin-top:16px; margin-bottom:10px;'>"
        f"<div style='font-size:22px; font-weight:800; color:#f8fafc;'>🔮 {chosen_sym} 动态滚动态势能量程序（上下双轨 12 个月 · 周线五行生克/冲合推演）</div>"
        f"<div style='color:#cbd5e1; font-size:15px; margin-top:5px;'>① 个股建档: 出生日 {gz_prof['bday_str']} ({gz_prof['src_label']}) · "
        f"日柱 <b>{gz_prof['day_pillar']}</b> · 属<b>{gz_prof['element']}</b> · 喜{gz_prof['xi']} · 忌{gz_prof['ji']}<br/>"
        f"② 个人基准: <b>1974-11-28（属{user_animal}·{user_el}命·喜{user_fav_el}）</b> · "
        f"年化波动 ±{dual_data['ann_vol']:.1f}% · 现价 ${spot:.2f}</div></div>",
        unsafe_allow_html=True,
    )
    top3_c = opt.get("top3_calls") or [(cw, 17284)]
    top3_p = opt.get("top3_puts") or [(pw, 7555)]
    _p3_render_single_track_fig(
        track_rows=dual_data["upper"],
        symbol=chosen_sym,
        stock_el=gz_prof["element"],
        title_txt=f"【上轨：前 6 个月】{chosen_sym} [属{gz_prof['element']}] 节气干支/五行生克/冲合推演",
        chart_key=f"p3_dual_upper_{chosen_sym}",
        today_dt=today_dt,
        earnings_date_str=earn_date_str,
        spot=spot,
        call_wall=cw,
        put_wall=pw,
        top3_calls=top3_c,
        top3_puts=top3_p,
    )
    _p3_render_single_track_fig(
        track_rows=dual_data["lower"],
        symbol=chosen_sym,
        stock_el=gz_prof["element"],
        title_txt=f"【下轨：后 6 个月】{chosen_sym} [属{gz_prof['element']}] 节气干支/五行生克/冲合推演",
        chart_key=f"p3_dual_lower_{chosen_sym}",
        today_dt=today_dt,
        earnings_date_str=earn_date_str,
        spot=spot,
        call_wall=cw,
        put_wall=pw,
        top3_calls=top3_c,
        top3_puts=top3_p,
    )

    # ==================== [5] 五行生肖匹配 ====================
    match_months: list[dict[str, Any]] = []
    for m_i in range(12):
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

    # ==================== [6] 12个月周期与假期季节性走势 ====================
    m12_x, m12_holiday, m12_energy = [], [], []
    for k_m in range(12):
        dt_m = _p3_add_months(today_dt, k_m - 1)
        h_txt, f_txt, s_sc = _P3_SEASONAL_NOTES.get(dt_m.month, ("常规交易月", "机构均衡配置", 0.58))
        m12_x.append(f"{dt_m.strftime('%m/%Y')}<br>{h_txt}<br>{f_txt}")
        base_m = int(np.clip(round(s_sc * 92 + 12 * np.sin((dt_m.month - 1) * np.pi / 3.0)), 28, 88))
        m12_energy.append(base_m)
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
                textfont=dict(color="#e9d5ff", size=16),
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
            font=dict(color="#e2e8f0", size=15),
            legend=dict(orientation="h", y=1.10, x=0.01, font=dict(color="#f8fafc", size=15)),
            xaxis=dict(tickfont=dict(color="#cbd5e1", size=14)),
            yaxis=dict(title="12M 周期指数 (0-100)", range=[0, 106], gridcolor="#1e293b", tickfont=dict(color="#cbd5e1", size=15)),
        )
        st.plotly_chart(fig5, use_container_width=True, key=f"p3_12m_cycle_{chosen_sym}")

    # ==================== [7] 3日+今+4期多空墙矩阵 & 远期期权到期日矩阵 ====================
    top3_c = opt.get("top3_calls") or [(cw, 17284)]
    top3_p = opt.get("top3_puts") or [(pw, 7555)]
    cw_top3_str = " / ".join(f"${k:g}" for k, _ in top3_c[:3])
    pw_top3_str = " / ".join(f"${k:g}" for k, _ in top3_p[:3])
    earn_dt = _p3_parse_date(earn_date_str) or (today_dt + timedelta(days=70))
    days_to_earn = max(1, (earn_dt - today_dt).days)
    exps_list = list(opt.get("expirations") or [])
    weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    chain_src_label = "YF多到期日实盘期权链" if opt_is_live else "模型推演估算"

    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"📈 {chosen_sym} 3日+今+4期多空墙矩阵 ({chain_src_label} · Spot: "
        f"<span style='background:#fef08a; color:#0f172a; padding:2px 8px; border-radius:4px;'>${spot:.2f}</span>)</div>"
        f"<div style='color:#fbbf24; font-weight:700; font-size:15px;'>📊 {chosen_sym} 下次财报日: {earn_date_str}（距今 {days_to_earn} 天）</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:9px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; font-size:16px; border:1px solid #e2e8f0; flex-wrap:wrap; gap:6px;'>"
        f"<span>Call墙 Top3: {cw_top3_str}</span>"
        f"<span style='color:#334155;'>高/低/收 + Max Pain | 前3列: 仓库快照（无则留空）</span>"
        f"<span>Put墙 Top3: {pw_top3_str}</span></div>",
        unsafe_allow_html=True,
    )

    repo_past3 = _p3_load_repo_past3_days(chosen_sym, today_dt)
    st.caption(f"DEBUG past3: sym={chosen_sym} len={len(repo_past3)} keys={[r.get('dt') or r.get('date') for r in repo_past3]}")
    short_cols: list[dict[str, Any]] = []
    _fallback_rec = repo_past3[-1] if (isinstance(repo_past3, list) and repo_past3) else None
    for back_i in range(3, 0, -1):
        d_b = today_dt - timedelta(days=back_i)
        matched_rec = next(
            (
                r for r in repo_past3
                if (
                    r.get("dt") == d_b
                    or str(r.get("dt") or r.get("date") or "")[:10] == d_b.strftime("%Y-%m-%d")
                )
            ),
            None,
        )
        snap_rec = _read_snapshot_item(chosen_sym, d_b.strftime("%Y-%m-%d"))
        if matched_rec is None and snap_rec:
            c_list = snap_rec.get("top3_calls") or snap_rec.get("top3_c") or []
            p_list = snap_rec.get("top3_puts") or snap_rec.get("top3_p") or []
            call_wall = c_list[0][0] if (c_list and isinstance(c_list[0], (list, tuple))) else (c_list[0] if c_list else None)
            put_wall = p_list[0][0] if (p_list and isinstance(p_list[0], (list, tuple))) else (p_list[0] if p_list else None)
            matched_rec = {
                "dt": d_b,
                "close": snap_rec.get("spot") or snap_rec.get("close"),
                "high": snap_rec.get("high"),
                "low": snap_rec.get("low"),
                "max_pain": snap_rec.get("max_pain"),
                "em_plus": snap_rec.get("em_plus"),
                "em_minus": snap_rec.get("em_minus"),
            }
        if matched_rec is None and back_i == 1 and isinstance(_fallback_rec, dict):
            matched_rec = {
                "dt": _fallback_rec.get("dt") or _fallback_rec.get("date") or d_b,
                "close": _fallback_rec.get("close") if _fallback_rec.get("close") is not None else _fallback_rec.get("spot"),
                "high": _fallback_rec.get("high"),
                "low": _fallback_rec.get("low"),
                "max_pain": _fallback_rec.get("max_pain"),
                "em_plus": _fallback_rec.get("em_plus"),
                "em_minus": _fallback_rec.get("em_minus"),
                "_is_fallback": True,
            }
        snap_rec = _read_snapshot_item(chosen_sym, d_b.strftime("%Y-%m-%d"))
        if matched_rec is None and snap_rec:
            c_list = snap_rec.get("top3_calls") or snap_rec.get("top3_c") or []
            p_list = snap_rec.get("top3_puts") or snap_rec.get("top3_p") or []
            call_wall = c_list[0][0] if (c_list and isinstance(c_list[0], (list, tuple))) else (c_list[0] if c_list else None)
            put_wall = p_list[0][0] if (p_list and isinstance(p_list[0], (list, tuple))) else (p_list[0] if p_list else None)
            matched_rec = {
                "dt": d_b,
                "close": snap_rec.get("spot") or snap_rec.get("close"),
                "high": snap_rec.get("high"),
                "low": snap_rec.get("low"),
                "max_pain": snap_rec.get("max_pain"),
                "em_plus": snap_rec.get("em_plus"),
                "em_minus": snap_rec.get("em_minus"),
                "call_wall": call_wall,
                "put_wall": put_wall,
            }
        has_rec = matched_rec is not None
        if matched_rec is None and len(repo_past3) == 3:
            matched_rec = repo_past3[3 - back_i]
            has_rec = matched_rec is not None

        _close_val = matched_rec.get("close") if has_rec else None
        try:
            _close_num = float(_close_val) if _close_val is not None else None
        except (TypeError, ValueError):
            _close_num = None

        short_cols.append({
            "corner_title": "3日+今+4期",
            "date_label": d_b.strftime("%d/%m"),
            "sub_label": f"前收·{weekday_cn[d_b.weekday()]}",
            "cw_label": "—" if _close_num is None else f"收 ${_close_num:.1f}",
            "is_hist": True,
            "has_repo_data": has_rec,
            "hist_close": _close_num,
            "is_today": False,
            "cw_val": matched_rec.get("call_wall") if has_rec else None,
            "mp_val": matched_rec.get("max_pain") if has_rec else None,
            "pw_val": matched_rec.get("put_wall") if has_rec else None,
            "hist_high": matched_rec.get("high") if has_rec else None,
            "hist_low": matched_rec.get("low") if has_rec else None,
            "em_plus": float(matched_rec["em_plus"]) if (has_rec and matched_rec.get("em_plus") is not None) else None,
            "em_minus": float(matched_rec["em_minus"]) if (has_rec and matched_rec.get("em_minus") is not None) else None,
            "top3_calls": matched_rec.get("top3_calls") if has_rec else None,
            "top3_puts": matched_rec.get("top3_puts") if has_rec else None,
        })

    last_short_dt: date = today_dt
    for fwd_i in range(5):
        exp_key = exps_list[fwd_i] if fwd_i < len(exps_list) else ""
        parsed_f = _p3_parse_date(exp_key)
        d_f = parsed_f if (parsed_f and parsed_f > last_short_dt) else (
            today_dt if fwd_i == 0 else max(last_short_dt + timedelta(days=2), today_dt + timedelta(days=fwd_i * 3))
        )
        last_short_dt = d_f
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
            is_today_exp = (fwd_i == 0) and (parsed_f == today_dt)
        
        short_cols.append({
            "corner_title": "3日+今+4期",
            "date_label": d_f.strftime("%d/%m"),
            "sub_label": f"今日·{weekday_cn[d_f.weekday()]}" if fwd_i == 0 else f"剩{rem_d}天·{weekday_cn[d_f.weekday()]}",
            "cw_label": f"CW {cw_i:g}",
            "is_hist": False,
            "has_repo_data": False,
            "is_today": (fwd_i == 0),
                "is_today_exp": bool(fwd_i == 0 and parsed_f is not None and parsed_f == today_dt),
            "today_high": today_hi_val if fwd_i == 0 else None,
            "today_low": today_lo_val if fwd_i == 0 else None,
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

    far_start_after = last_short_dt
    st.markdown(
        f"<div class='sa-sub-header'><div style='font-size:20px; font-weight:800; color:#f8fafc;'>"
        f"📊 {chosen_sym} 远期期权到期日矩阵（自 {far_start_after.strftime('%d/%m')} 之后顺延 · Spot: "
        f"<span style='background:#fef08a; color:#0f172a; padding:2px 8px; border-radius:4px;'>${spot:.2f}</span>)</div></div>"
        f"<div style='background:#ffffff; color:#0f172a; padding:9px 14px; border-radius:6px 6px 0 0; display:flex; justify-content:space-between; font-weight:800; font-size:16px; border:1px solid #e2e8f0; flex-wrap:wrap; gap:6px;'>"
        f"<span>Call墙 Top3: {cw_top3_str}</span>"
        f"<span style='color:#334155;'>高/低/收 + Max Pain | 接续 {far_start_after.strftime('%d/%m')} 之后远期到期日</span>"
        f"<span>Put墙 Top3: {pw_top3_str}</span></div>",
        unsafe_allow_html=True,
    )

    far_cols: list[dict[str, Any]] = []
    cur_far_dt = far_start_after
    for far_i in range(8):
        exp_key_f = exps_list[5 + far_i] if (5 + far_i) < len(exps_list) else ""
        parsed_far = _p3_parse_date(exp_key_f)
        if parsed_far and parsed_far > cur_far_dt:
            d_far = parsed_far
        else:
            d_far = cur_far_dt + timedelta(days=7 if far_i > 0 else 4)
        cur_far_dt = d_far

        rem_far = max(1, (d_far - today_dt).days)
        exp_data_f = by_exp_map.get(exp_key_f)

        if exp_data_f:
            def _num_or_none(k):
                val = exp_data_f.get(k)
                if val is None or val == "":
                    return None
                try:
                    return float(val)
                except (TypeError, ValueError):
                    return None

            cw_f = _num_or_none("call_wall")
            pw_f = _num_or_none("put_wall")
            mp_f = _num_or_none("max_pain")
            em_pf = _num_or_none("em_plus")
            em_mf = _num_or_none("em_minus")
            c_top3_f = exp_data_f.get("top3_calls")
            p_top3_f = exp_data_f.get("top3_puts")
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
            "cw_label": "CW —" if cw_f is None else f"CW {float(cw_f):g}",
            "is_hist": False,
            "has_repo_data": False,
            "is_today": False,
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
    st.session_state["p3_chosen_sym"] = locals().get("chosen_sym", "")
    st.session_state["p3_spot"] = locals().get("spot", 0.0)
    st.session_state["p3_by_exp_map"] = locals().get("by_exp_map", {})
    st.session_state["p3_opt"] = locals().get("opt", {})
    from typing import Any


def _strike_fmt_px(val: Any) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "—"
    return f"${num:,.2f}" if num > 0 else "—"


def _strike_rows_html(rows: Any, spot_px: float, bg_hi: str, fg_hi: str, tag: str) -> str:
    items = list(rows or [])[:10]
    if not items:
        return (
            "<tr><td colspan='5' style='text-align:center;color:#94a3b8;"
            "padding:14px;font-size:19px;'>暂无行权价数据</td></tr>"
        )
    out: list[str] = []
    for idx, row in enumerate(items, start=1):
        if isinstance(row, dict):
            k_px = float(row.get("strike") or row.get("price") or 0.0)
            oi_n = int(row.get("oi") or row.get("open_interest") or 0)
            bid_px = float(row.get("bid") or 0.0)
            ask_px = float(row.get("ask") or 0.0)
        else:
            seq = list(row) if isinstance(row, (list, tuple)) else [row]
            k_px = float(seq[0]) if len(seq) > 0 else 0.0
            oi_n = int(seq[1]) if len(seq) > 1 else 0
            bid_px = float(seq[2]) if len(seq) > 2 else 0.0
            ask_px = float(seq[3]) if len(seq) > 3 else 0.0

        diff_pct = ((k_px - spot_px) / spot_px * 100.0) if spot_px > 0 else 0.0
        ba_txt = f"{_strike_fmt_px(bid_px)} / {_strike_fmt_px(ask_px)}"
        hi_css = f"background:{bg_hi};color:{fg_hi};font-weight:800;" if idx <= 3 else ""
        out.append(
            f"<tr style='{hi_css}font-size:19px;line-height:1.45;'>"
            f"<td style='padding:9px 10px;text-align:center;'>{tag}{idx}</td>"
            f"<td style='padding:9px 10px;text-align:right;'>${k_px:,.2f}</td>"
            f"<td style='padding:9px 10px;text-align:right;'>{diff_pct:+.2f}%</td>"
            f"<td style='padding:9px 10px;text-align:right;white-space:nowrap;'>{ba_txt}</td>"
            f"<td style='padding:9px 10px;text-align:right;'>{oi_n:,}</td>"
            f"</tr>"
        )
    return "".join(out)


def render_strike_matrix_page(
    symbol: str,
    spot: float,
    by_exp_map: dict[str, Any] | None = None,
    opt: dict[str, Any] | None = None,
    selected_exp: str = "",
) -> None:
    exp_map = by_exp_map or {}
    opt_map = opt or {}
    spot_px = float(spot or 0.0)

    exp_options = list(exp_map.keys())
    if exp_options:
        default_idx = exp_options.index(selected_exp) if selected_exp in exp_options else 0
        sel_exp = st.selectbox(
            "选择到期日查看行权价",
            options=exp_options,
            index=default_idx,
            key=f"p3_strike_matrix_exp_{symbol}",
        )
    else:
        sel_exp = selected_exp or ""

    exp_obj = exp_map.get(sel_exp) if sel_exp else {}
    if not isinstance(exp_obj, dict):
        exp_obj = {}

    top10_c = (
        exp_obj.get("top10_calls")
        or exp_obj.get("top3_calls")
        or opt_map.get("top10_calls")
        or opt_map.get("top3_calls")
        or []
    )
    top10_p = (
        exp_obj.get("top10_puts")
        or exp_obj.get("top3_puts")
        or opt_map.get("top10_puts")
        or opt_map.get("top3_puts")
        or []
    )

    exp_suffix = f" · 到期 {sel_exp}" if sel_exp else ""
    st.markdown(
        f"<div class='sa-sub-header' style='padding:14px 18px;'>"
        f"<div style='font-size:23px;font-weight:800;color:#f8fafc;'>"
        f"🎯 {symbol} 期权行权价独立页{exp_suffix}</div>"
        f"<div style='color:#93c5fd;font-size:18px;'>现价 ${spot_px:,.2f} · 前 3 档高亮</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    th_style = "font-size:19px;padding:11px 10px;white-space:nowrap;"
    col_c, col_p = st.columns(2, gap="medium")
    with col_c:
        st.markdown(
            "<div style='overflow-x:auto;border-radius:8px;border:1px solid #1e293b;'>"
            "<table class='sa-match-table'><thead><tr>"
            f"<th style='{th_style}'>档位</th>"
            f"<th style='{th_style}text-align:right;'>Call 行权价</th>"
            f"<th style='{th_style}text-align:right;'>距现价</th>"
            f"<th style='{th_style}text-align:right;'>买卖价</th>"
            f"<th style='{th_style}text-align:right;'>OI</th>"
            "</tr></thead><tbody>"
            + _strike_rows_html(top10_c, spot_px, "#064e3b", "#a7f3d0", "C")
            + "</tbody></table></div>",
            unsafe_allow_html=True,
        )
    with col_p:
        st.markdown(
            "<div style='overflow-x:auto;border-radius:8px;border:1px solid #1e293b;'>"
            "<table class='sa-match-table'><thead><tr>"
            f"<th style='{th_style}'>档位</th>"
            f"<th style='{th_style}text-align:right;'>Put 行权价</th>"
            f"<th style='{th_style}text-align:right;'>距现价</th>"
            f"<th style='{th_style}text-align:right;'>买卖价</th>"
            f"<th style='{th_style}text-align:right;'>OI</th>"
            "</tr></thead><tbody>"
            + _strike_rows_html(top10_p, spot_px, "#7f1d1d", "#fecaca", "P")
            + "</tbody></table></div>",
            unsafe_allow_html=True,
        )


if "render_options_intelligence_page" in globals():
    _orig_render_p3 = render_options_intelligence_page

    def render_options_intelligence_page(*args, **kwargs):
        res = _orig_render_p3(*args, **kwargs)
        _payload = (
            st.session_state.get("p3_latest_payload")
            or st.session_state.get("options_intelligence_data")
            or st.session_state.get("p3_payload")
            or {}
        )
        _exp_map = (
            st.session_state.get("p3_by_exp_map")
            or (_payload.get("by_exp") if isinstance(_payload, dict) else None)
            or (_payload.get("by_exp_map") if isinstance(_payload, dict) else None)
            or {}
        )
        _opt_map = (
            st.session_state.get("p3_opt")
            or (_payload.get("opt") if isinstance(_payload, dict) else None)
            or (_payload.get("summary") if isinstance(_payload, dict) else None)
            or {}
        )
        _sym = (
            st.session_state.get("p3_chosen_sym")
            or st.session_state.get("p3_selected_symbol")
            or (kwargs.get("symbol") if kwargs else "")
            or (args[0] if args else "")
            or ""
        )
        _raw_spot = (
            st.session_state.get("p3_spot")
            or (_payload.get("spot") if isinstance(_payload, dict) else None)
            or (_opt_map.get("spot") if isinstance(_opt_map, dict) else None)
            or 0.0
        )
        try:
            _spot = float(_raw_spot or 0.0)
        except (TypeError, ValueError):
            _spot = 0.0

        _exp_keys = list(_exp_map.keys()) if isinstance(_exp_map, dict) else []
        _sel_exp = (
            st.selectbox(
                "选择到期日查看行权价",
                options=_exp_keys,
                key=f"p3_strike_matrix_exp_{_sym}",
            )
            if _exp_keys
            else ""
        )
        if _exp_keys or _spot > 0 or _opt_map:
            render_strike_matrix_page(
                symbol=str(_sym),
                spot=_spot,
                by_exp_map=_exp_map if isinstance(_exp_map, dict) else {},
                opt=_opt_map if isinstance(_opt_map, dict) else {},
                selected_exp=_sel_exp,
            )
        return res
