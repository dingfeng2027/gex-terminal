from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

import numpy as np

try:
    import yfinance as yf
except Exception:  # pragma: no cover
    yf = None

REGISTRY_PATH = Path("company_registry.json")
FACTOR_STORE_PATH = Path("factor_profiles_cache.json")

_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_ZHI_WUXING = {
    "子": "水", "亥": "水",
    "寅": "木", "卯": "木",
    "巳": "火", "午": "火",
    "申": "金", "酉": "金",
    "辰": "土", "戌": "土", "丑": "土", "未": "土",
}
_MONTH_SEASON_HINT = {
    1: "冬季偏寒·跨年再平衡", 2: "春节前后·流动性切换", 3: "季末调仓·春分窗口",
    4: "财报季开启·税期扰动", 5: "Sell in May 观察期", 6: "半年结·夏至节点",
    7: "暑期成交偏淡·Q2 财报", 8: "夏末避险·波动抬升", 9: "Q3 季末·机构调仓",
    10: "三季报密集·秋收窗口", 11: "税损收割与感恩节流动性", 12: "圣诞行情与年终结算",
}
_DEFAULT_PEERS = {
    "MSFT": "AAPL, GOOGL, AMZN, META, NVDA",
    "NVDA": "AMD, TSM, AVGO, MRVL, SMCI",
    "AAPL": "MSFT, GOOGL, TSM, QCOM",
    "AMZN": "MSFT, GOOGL, SHOP, WMT",
    "GOOGL": "META, MSFT, AMZN, NFLX",
    "META": "GOOGL, SNAP, PINS, TTWO",
    "TSLA": "RIVN, LCID, BYD, GM",
    "AMD": "NVDA, INTC, TSM, AVGO",
    "TSM": "ASML, NVDA, AMD, AMAT",
    "NG.L": "SSE.L, CNA.L, SVT.L, UU.L",
    "VUAG.L": "SPY, VOO, CSPX.L, EQQQ.L",
    "EQQQ.L": "QQQ, QQQM, IUXT.L",
    "CSH2.L": "SONIA / 货币市场基准",
}


def normalize_symbol(sym: str) -> str:
    s = str(sym or "").strip().upper()
    return "NG.L" if s in {"NG.", "NG.L"} else s


def _yf_ticker_symbol(sym: str) -> str:
    norm = normalize_symbol(sym)
    return "NG." if norm == "NG.L" else norm


def _year_ganzhi(year: int) -> str:
    return f"{_GAN[(year - 4) % 10]}{_ZHI[(year - 4) % 12]}"


def _infer_asset_type(sym: str, info: dict[str, Any]) -> str:
    qtype = str(info.get("quoteType") or "").upper()
    if qtype == "ETF" or sym in {"VUAG.L", "EQQQ.L", "CSH2.L"}:
        return "etf"
    return "equity"


def _infer_currency(sym: str, info: dict[str, Any]) -> str:
    curr = str(info.get("currency") or "").upper()
    if curr:
        return curr
    return "GBP" if sym.endswith(".L") else "USD"


def _safe_date_str(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, (datetime.date, datetime.datetime)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, (int, float)) and val > 0:
        try:
            return datetime.datetime.fromtimestamp(float(val), tz=datetime.timezone.utc).strftime("%Y-%m-%d")
        except Exception:
            return ""
    s = str(val).strip()
    return s[:10] if len(s) >= 10 else s


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _fetch_light_yf_bundle(sym: str) -> dict[str, Any]:
    """只抓轻量基础信息与近 1 年统计指标，不返回/不保存历史 K 线序列。"""
    out: dict[str, Any] = {
        "info": {},
        "hist_stats": {},
        "earnings_1y": [],
        "dividends_1y": [],
        "next_earnings": "",
        "next_ex_div": "",
    }
    if yf is None:
        return out
    try:
        tk = yf.Ticker(_yf_ticker_symbol(sym))
        info = tk.info or {}
        if isinstance(info, dict):
            out["info"] = info
            out["next_ex_div"] = _safe_date_str(info.get("exDividendDate"))

        hist = tk.history(period="1y", interval="1d", auto_adjust=False)
        if hist is not None and not hist.empty and "Close" in hist.columns:
            closes = hist["Close"].dropna().astype(float)
            vols = hist["Volume"].dropna().astype(float) if "Volume" in hist.columns else None
            if len(closes) >= 2:
                rets = closes.pct_change().dropna()
                ann_vol = float(rets.std() * np.sqrt(252.0)) if len(rets) >= 5 else 0.0
                daily_sig = float(rets.std()) if len(rets) >= 5 else 0.0
                hi = float(closes.max())
                lo = float(closes.min())
                last = float(closes.iloc[-1])
                first = float(closes.iloc[0])
                ma20 = float(closes.tail(20).mean())
                ma50 = float(closes.tail(min(50, len(closes))).mean())
                ma200 = float(closes.tail(min(200, len(closes))).mean())
                dd_hi = ((last / hi) - 1.0) * 100.0 if hi > 0 else 0.0
                ret_1y = ((last / first) - 1.0) * 100.0 if first > 0 else 0.0
                rvol = 1.0
                if vols is not None and len(vols) >= 20 and float(vols.tail(20).mean()) > 0:
                    rvol = float(vols.iloc[-1] / vols.tail(20).mean())
                out["hist_stats"] = {
                    "last": round(last, 4),
                    "high_52w": round(hi, 4),
                    "low_52w": round(lo, 4),
                    "ma20": round(ma20, 4),
                    "ma50": round(ma50, 4),
                    "ma200": round(ma200, 4),
                    "dd_from_52w_high_pct": round(dd_hi, 2),
                    "ann_vol_pct": round(ann_vol * 100.0, 2),
                    "daily_sigma_pct": round(daily_sig * 100.0, 2),
                    "ret_1y_pct": round(ret_1y, 2),
                    "rvol": round(rvol, 2),
                }

        try:
            edf = tk.get_earnings_dates(limit=8)
            if edf is not None and not edf.empty:
                now_ts = datetime.datetime.now(datetime.timezone.utc)
                rows = []
                for idx, r in edf.head(6).iterrows():
                    dt_str = _safe_date_str(idx)
                    eps_est = r.get("EPS Estimate")
                    eps_act = r.get("Reported EPS")
                    surp = r.get("Surprise(%)")
                    rows.append({
                        "date": dt_str,
                        "eps_est": None if eps_est is None or eps_est != eps_est else round(float(eps_est), 3),
                        "eps_act": None if eps_act is None or eps_act != eps_act else round(float(eps_act), 3),
                        "surprise_pct": None if surp is None or surp != surp else round(float(surp), 2),
                    })
                    try:
                        dt_obj = datetime.datetime.fromisoformat(dt_str[:10]).replace(tzinfo=datetime.timezone.utc)
                        if dt_obj >= now_ts and not out["next_earnings"]:
                            out["next_earnings"] = dt_str[:10]
                    except Exception:
                        pass
                out["earnings_1y"] = rows
        except Exception:
            pass

        try:
            divs = tk.dividends
            if divs is not None and not divs.empty:
                tail_divs = divs.tail(6)
                out["dividends_1y"] = [
                    {"date": _safe_date_str(idx), "amount": round(float(val), 4)}
                    for idx, val in tail_divs.items()
                ]
        except Exception:
            pass
    except Exception:
        pass
    return out


def build_all_21_factors(
    sym: str,
    reg_entry: dict[str, Any],
    bundle: dict[str, Any],
    *,
    user_birth_year: int = 1974,
    user_wuxing: str = "木",
    ref_date: datetime.date | None = None,
) -> dict[str, Any]:
    sym_u = normalize_symbol(sym)
    ref = ref_date or datetime.date.today()
    info = bundle.get("info") or {}
    stats = bundle.get("hist_stats") or {}
    asset_type = reg_entry.get("asset_type") or _infer_asset_type(sym_u, info)
    currency = reg_entry.get("currency") or _infer_currency(sym_u, info)
    is_uk = currency == "GBP" or sym_u.endswith(".L")
    px_prefix = "£" if is_uk else "$"

    bday = str(reg_entry.get("birthday") or "").strip()
    ipo = str(reg_entry.get("ipo_date") or "").strip()
    reg_date_val = bday or ipo
    anchor_year_str = reg_date_val[:4]
    anchor_year = int(anchor_year_str) if anchor_year_str.isdigit() else None
    reg_pillar = _year_ganzhi(anchor_year) if anchor_year else "未录入"
    flow_pillar = _year_ganzhi(ref.year)
    years_since = (ref.year - anchor_year) if anchor_year else None

    last_px = stats.get("last")
    ma20 = stats.get("ma20")
    ma50 = stats.get("ma50")
    ma200 = stats.get("ma200")
    hi52 = stats.get("high_52w")
    lo52 = stats.get("low_52w")
    dd_hi = stats.get("dd_from_52w_high_pct")
    rvol = stats.get("rvol")
    ann_vol = float(stats.get("ann_vol_pct") or 28.0)
    daily_sig = float(stats.get("daily_sigma_pct") or max(ann_vol / np.sqrt(252.0), 1.2))
    moderate_dn = round(max(daily_sig * 2.5, 4.0), 2)
    heavy_dn = round(max(daily_sig * 4.5, 8.0), 2)
    tail_dn = round(max(daily_sig * 8.0, 15.0), 2)
    breakout_up = round(max(daily_sig * 4.0, 6.0), 2)

    month_zhi = _ZHI[(ref.month + 1) % 12]
    month_wx = _ZHI_WUXING.get(month_zhi, "土")
    sector_val = str(reg_entry.get("sector") or info.get("sector") or "").strip()
    industry_val = str(reg_entry.get("industry") or info.get("industry") or "").strip()
    company_name = str(reg_entry.get("name") or info.get("longName") or info.get("shortName") or sym_u).strip()
    sector_txt = f"{sector_val} {industry_val}".lower()

    if asset_type == "etf":
        stock_wx = "土"
    elif any(k in sector_txt for k in ("tech", "semiconductor", "communicat", "utilit", "software", "cloud")):
        stock_wx = "火"
    elif any(k in sector_txt for k in ("energy", "material", "industrial", "mining")):
        stock_wx = "金"
    elif any(k in sector_txt for k in ("health", "consumer", "biotech")):
        stock_wx = "木"
    else:
        stock_wx = "水"

    pe = info.get("trailingPE") or info.get("forwardPE")
    ps = info.get("priceToSalesTrailing12Months")
    roe = info.get("returnOnEquity")
    rev_g = info.get("revenueGrowth")
    earn_g = info.get("earningsGrowth")
    div_yield = info.get("dividendYield")

    market_pos = " / ".join(x for x in [sector_val, industry_val] if x) or (
        "ETF 指数篮子" if asset_type == "etf" else "待补充行业定位"
    )
    market_share = (
        "指数跟踪 / 资产配置工具"
        if asset_type == "etf"
        else str(reg_entry.get("market_share") or "待补充市场份额定位")
    )
    peers_str = str(reg_entry.get("peers") or _DEFAULT_PEERS.get(sym_u) or "SPY, QQQ")
    earnings_1y = [] if asset_type == "etf" else (bundle.get("earnings_1y") or [])
    next_er = "" if asset_type == "etf" else (bundle.get("next_earnings") or "")
    next_ex_div = bundle.get("next_ex_div") or ""
    cycle_20y_phase = (
        f"第 {(years_since // 20) + 1} 个20年段（已历 {years_since} 年）"
        if years_since is not None and years_since >= 0
        else ("ETF/无成立日" if asset_type == "etf" else "待补注册日")
    )
    cycle_slope = f"{stats['ret_1y_pct']:+.1f}%/年" if isinstance(stats.get("ret_1y_pct"), (int, float)) else "待接入"
    rate_infl_impact = "GBP/USD 与折现率双向传导" if is_uk else "长端利率对估值久期敏感"

    factors: dict[str, dict[str, Any]] = {
        "01": {
            "name": "基本面与市场份额",
            "company_name": company_name,
            "main_business": company_name,
            "asset_type": asset_type,
            "birthday": bday,
            "ipo_date": ipo,
            "registration_date": reg_date_val,
            "sector": sector_val,
            "industry": industry_val,
            "market_positioning": market_pos,
            "market_share": market_share,
            "supply_chain": peers_str,
            "gross_margins": info.get("grossMargins"),
            "operating_margins": info.get("operatingMargins"),
            "revenue_growth": rev_g,
            "margins": f"ROE {float(roe) * 100:.1f}%" if isinstance(roe, (int, float)) else "",
        },
        "02": {
            "name": "宏观周期与20年注册周期",
            "macro_regime": "九紫离火运（2024–2043）· 结合利率与通胀斜率",
            "macro_rates_inflation": rate_infl_impact,
            "jiuzi_base": "离火运底色",
            "era_outlook": "九紫离火运（2024–2043）宏观底色：占总周期权重 30%",
            "reg_pillar": reg_pillar,
            "flow_pillar": flow_pillar,
            "registration_date": reg_date_val,
            "reg_cycle_ganzhi": f"{reg_pillar}年柱 / 流年{flow_pillar}" if anchor_year else (f"注册日 {reg_date_val}" if reg_date_val else ""),
            "cycle_20y_phase": cycle_20y_phase,
            "cycle_slope": cycle_slope,
            "trend_slope": cycle_slope,
            "rate_infl_impact": rate_infl_impact,
            "personal_cycle_match": f"{user_birth_year} {user_wuxing}命 · 标的属{stock_wx}",
        },
        "03": {
            "name": "财报记录、估值分位与仓位",
            "earnings_history_1y": earnings_1y,
            "earnings_1y_history": earnings_1y,
            "next_earnings_date": next_er,
            "next_ex_div_date": next_ex_div,
            "next_earnings_exdiv": " / ".join(x for x in [next_er, next_ex_div] if x) or ("ETF 无财报窗口" if asset_type == "etf" else ""),
            "earnings_consensus": (
                f"盈利增速参考 {float(earn_g) * 100:+.1f}%"
                if isinstance(earn_g, (int, float))
                else ("ETF 无个股盈利预期" if asset_type == "etf" else "")
            ),
            "pe_ps_percentile": (
                f"PE {float(pe):.1f}x（历史分位待接入）"
                if isinstance(pe, (int, float))
                else ("ETF 无 PE 估值" if asset_type == "etf" else "")
            ),
            "consensus_expectation": {
                "target_mean_price": info.get("targetMeanPrice"),
                "revenue_growth_pct": round(float(rev_g) * 100, 1) if isinstance(rev_g, (int, float)) else None,
                "earnings_growth_pct": round(float(earn_g) * 100, 1) if isinstance(earn_g, (int, float)) else None,
            },
            "valuation_snapshot": {
                "pe": round(float(pe), 2) if isinstance(pe, (int, float)) else None,
                "ps": round(float(ps), 2) if isinstance(ps, (int, float)) else None,
                "note": "ETF 无个股财报表" if asset_type == "etf" else "估值分位待历史库校准",
            },
            "position_discipline": "分批建仓 + 移动止盈，控单票上限",
        },
        "04": {
            "name": "量价结构与资金流",
            "last": last_px,
            "ma20": ma20,
            "rvol": rvol,
            "trend_vs_ma20": "above" if (last_px and ma20 and last_px >= ma20) else "below_or_na",
            "vwap_summary": (
                f"现价 {px_prefix}{float(last_px):.2f} ｜ MA20 {px_prefix}{float(ma20 or last_px):.2f} ｜ 量比 {float(rvol or 1.0):.2f}x"
                if isinstance(last_px, (int, float))
                else ""
            ),
            "support_vol": f"MA20 {px_prefix}{float(ma20 or last_px):.2f}" if isinstance(last_px, (int, float)) else "",
        },
        "05": {
            "name": "衍生品结构",
            "source": "gex-oi-snapshots / 实时链",
            "status": "待接入当日期权快照",
            "iv_regime": f"年化波动参考 {ann_vol:.1f}%",
        },
        "06": {
            "name": "五行节气匹配",
            "stock_wuxing": stock_wx,
            "stock_element": stock_wx,
            "month_zhi": month_zhi,
            "month_wuxing": month_wx,
            "month_branch": ref.strftime("%Y-%m"),
            "zhi_relation": f"当月月支 {month_zhi}（{month_wx}）",
            "weight_rule": "3:7（个人命盘与标的五行加权，雷达页实时计算）",
            "energy_weight": "3 分九紫离火运 + 7 分公司本身天干地支",
            "user_anchor": {"birth_year": user_birth_year, "wuxing": user_wuxing},
            "user_match": f"{user_birth_year}/11/28 属虎（{user_wuxing}命）匹配参考",
            "jiuyun_trend": "九运火象背景下跟踪景气与回撤节奏",
        },
        "07": {
            "name": "季节规律",
            "month": ref.month,
            "current_month": ref.strftime("%Y-%m"),
            "season_hint": _MONTH_SEASON_HINT.get(ref.month, ""),
            "season_window": _MONTH_SEASON_HINT.get(ref.month, "常规月度观察"),
        },
        "08": {
            "name": "期权多空墙趋势",
            "source": "gex-oi-snapshots",
            "status": "待按日快照序列聚合",
        },
        "09": {
            "name": "分红与利录",
            "dividends_1y": bundle.get("dividends_1y") or [],
            "div_1y_history": bundle.get("dividends_1y") or [],
            "next_ex_div_date": next_ex_div,
            "next_ex_div": next_ex_div,
            "dividend_yield_pct": round(float(div_yield) * 100, 2) if isinstance(div_yield, (int, float)) else None,
            "expected_div_yield": f"{float(div_yield) * 100:.2f}%" if isinstance(div_yield, (int, float)) else "",
            "account_note": "英股/ETF 留意 ISA 与预扣税规则",
            "tax_isa_note": "英股/ETF 优先核对 ISA 免税额度与除息日规则",
        },
        "10": {
            "name": "财报周期与事件窗口",
            "next_earnings_date": next_er,
            "next_er_date": next_er or ("ETF 无财报" if asset_type == "etf" else "无近期财报"),
            "er_window": "ETF 无财报窗口" if asset_type == "etf" else "按财报日历监控",
            "implied_move": f"单日波动参考 ±{daily_sig:.2f}%",
            "status": "ETF 无财报窗口" if asset_type == "etf" else "按财报日历监控",
        },
        "11": {
            "name": "供应链与同行联动",
            "currency": currency,
            "sector": sector_val,
            "peers": [x.strip() for x in peers_str.split(",") if x.strip()],
            "peers_list": peers_str,
        },
        "12": {
            "name": "关键价位与52周区间",
            "high_52w": hi52,
            "low_52w": lo52,
            "dd_from_52w_high_pct": dd_hi,
            "ma50": ma50,
            "ma200": ma200,
            "spot_price": f"{px_prefix}{float(last_px):.2f}" if isinstance(last_px, (int, float)) else "",
            "range_52w": (
                f"{px_prefix}{float(lo52):.2f} ~ {px_prefix}{float(hi52):.2f}"
                if isinstance(lo52, (int, float)) and isinstance(hi52, (int, float))
                else ""
            ),
            "dd_from_high": f"{float(dd_hi):+.1f}%" if isinstance(dd_hi, (int, float)) else "",
            "ma_alignment": (
                f"MA20 {px_prefix}{float(ma20 or last_px):.2f} / "
                f"MA50 {px_prefix}{float(ma50 or last_px):.2f} / "
                f"MA200 {px_prefix}{float(ma200 or last_px):.2f}"
                if isinstance(last_px, (int, float))
                else ""
            ),
        },
        "13": {
            "name": "波动率与风险预算",
            "ann_vol_pct": stats.get("ann_vol_pct"),
            "daily_sigma_pct": stats.get("daily_sigma_pct"),
            "ann_vol": f"{ann_vol:.1f}%",
            "daily_sigma": f"±{daily_sig:.2f}%",
            "vol_regime": "高波动" if ann_vol >= 40.0 else ("中波动" if ann_vol >= 25.0 else "低波动"),
        },
        "14": {
            "name": "多因子综合共振",
            "mode": "21-factor-radar",
            "status": "页面聚合计算",
            "resonance_summary": f"{sym_u} 档案已建档（{market_pos}）",
        },
        "15": {
            "name": "国家利息与国债利率",
            "market": "UK Gilts / BoE" if is_uk else "US Treasuries / Fed",
            "rates_history_1y_note": "宏观利率接口按月刷新，不写静态档案",
            "next_meeting_date": "",
            "implied_path": "待接入利率路径",
            "duration_fx_impact": "GBP/USD 汇兑传导" if is_uk else "美债实际利率与久期传导",
            "duration_impact": "GBP/USD 汇兑传导" if is_uk else "高估值成长股对长端利率更敏感",
            "fx_link": "关注 GBP/USD 汇率对英镑账户折算的影响" if is_uk else "关注美元指数与美债收益率联动",
            "rate_hike_impact": "走高：估值折现承压（偏负）",
            "rate_cut_impact": "走低：久期与流动性修复（偏正）",
        },
        "16": {
            "name": "历史波幅分层与三档挂单百分比",
            "hist_ann_vol_pct": round(ann_vol, 2),
            "hist_daily_sigma_pct": round(daily_sig, 2),
            "moderate_dn": f"-{moderate_dn:.2f}%",
            "large_dn": f"-{heavy_dn:.2f}%",
            "black_swan_dn": f"-{tail_dn:.2f}%",
            "breakout_up": f"+{breakout_up:.2f}%",
            "pullback_tiers_pct": {
                "moderate_pullback_pct": -moderate_dn,
                "heavy_pullback_pct": -heavy_dn,
                "black_swan_pct": -tail_dn,
            },
            "breakout_target_pct": f"+{breakout_up:.2f}%",
            "order_ladder_pct": [
                {"tier": 1, "trigger_pct": -moderate_dn, "size_hint": "首档试探/补仓"},
                {"tier": 2, "trigger_pct": -heavy_dn, "size_hint": "二档加仓"},
                {"tier": 3, "trigger_pct": -tail_dn, "size_hint": "三档极端承接"},
            ],
        },
        "17": {
            "name": "Gamma 与做市商定位",
            "source": "gex-oi-snapshots",
            "status": "待接入 GEX 读数",
        },
        "18": {
            "name": "成交量结构与 VWAP",
            "rvol": rvol,
            "vol_ratio": f"{float(rvol):.2f}x" if isinstance(rvol, (int, float)) else "",
            "vwap_ref": ma20,
            "vwap_px": f"{px_prefix}{float(ma20):.2f}" if isinstance(ma20, (int, float)) else "",
        },
        "19": {
            "name": "美元指数相对强弱",
            "ret_1y_pct": stats.get("ret_1y_pct"),
            "rel_spread": f"{float(stats['ret_1y_pct']):+.2f}%" if isinstance(stats.get("ret_1y_pct"), (int, float)) else "",
            "fx_pair": "GBP/USD" if is_uk else "DXY/USD",
        },
        "20": {
            "name": "日历与结算窗口",
            "ref_date": ref.isoformat(),
            "window_date": ref.isoformat(),
            "status": "按 OPEX/节气日历对齐",
        },
        "21": {
            "name": "仓位与回撤缓冲",
            "dd_from_52w_high_pct": dd_hi,
            "dd_buffer": f"{float(dd_hi):+.1f}%" if isinstance(dd_hi, (int, float)) else "",
            "buffer_rule": "保留现金与分批止盈缓冲",
            "entry_plan": "三档限价单分批低吸（Outside RTH 视流动性）",
            "take_profit": "分批兑现，保留核心底仓",
        },
    }

    return {
        "symbol": sym_u,
        "factor_count": 21,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "factors": factors,
    }


def add_ticker_and_persist_profiles(
    raw_symbol: str,
    *,
    user_birth_year: int = 1974,
    user_wuxing: str = "木",
    registry_path: Path = REGISTRY_PATH,
    factor_store_path: Path = FACTOR_STORE_PATH,
) -> dict[str, Any]:
    sym = normalize_symbol(raw_symbol)
    if not sym:
        raise ValueError("Ticker symbol is empty")

    bundle = _fetch_light_yf_bundle(sym)
    info = bundle.get("info") or {}

    registry = _read_json(registry_path)
    existing = dict(registry.get(sym) or registry.get("NG." if sym == "NG.L" else sym) or {})

    registry[sym] = {
        "name": existing.get("name") or info.get("longName") or info.get("shortName") or sym,
        "symbol": sym,
        "yf_symbol": _yf_ticker_symbol(sym),
        "asset_type": existing.get("asset_type") or _infer_asset_type(sym, info),
        "birthday": existing.get("birthday") or "",
        "ipo_date": existing.get("ipo_date") or _safe_date_str(info.get("ipoDate") or info.get("firstTradeDateEpochUtc")),
        "sector": existing.get("sector") or str(info.get("sector") or ""),
        "industry": existing.get("industry") or str(info.get("industry") or ""),
        "currency": existing.get("currency") or _infer_currency(sym, info),
        "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
    }
    _write_json(registry_path, registry)

    factor_store = _read_json(factor_store_path)
    factor_store[sym] = build_all_21_factors(
        sym,
        registry[sym],
        bundle,
        user_birth_year=user_birth_year,
        user_wuxing=user_wuxing,
    )
    _write_json(factor_store_path, factor_store)
    if isinstance(factor_store.get(sym), dict):
        factor_store[sym]["composite"] = _calc_composite_from_factors(
            factor_store[sym].get("factors") or {}
        )
        _write_json(factor_store_path, factor_store)
    return {
        "symbol": sym,
        "registry_entry": registry[sym],
        "factor_profile": factor_store[sym],
    }

def _calc_composite_from_factors(factors_map: dict) -> dict:
    scores: list[float] = []
    green = yellow = red = 0

    for k in range(1, 22):
        key = f"{k:02d}"
        item = (factors_map or {}).get(key) or (factors_map or {}).get(k) or {}
        raw = item.get("score") if isinstance(item, dict) else None
        try:
            val = float(raw)
            if val > 10.0:
                val /= 10.0
            val = round(max(0.0, min(10.0, val)), 1)
        except Exception:
            val = 5.5

        scores.append(val)
        if val >= 7.0:
            green += 1
        elif val <= 4.3:
            red += 1
        else:
            yellow += 1

    avg_10 = round(sum(scores) / 21.0, 2)
    score_100 = round(avg_10 * 10.0, 1)
    bias = (
        "偏多·可分批进场"
        if avg_10 >= 6.3
        else ("偏空·防守/减仓" if avg_10 <= 4.5 else "中性·等回踩或分批")
    )
    return {
        "count": 21,
        "avg_10": avg_10,
        "score_100": score_100,
        "green": green,
        "yellow": yellow,
        "red": red,
        "bias": bias,
    }


def ensure_21_factor_profile(
    symbol: str,
    *,
    reg_entry: dict | None = None,
    cache_path: str = "factor_profiles_cache.json",
    write_disk: bool = True,
) -> dict:
    sym_u = str(symbol or "").strip().upper()
    if not sym_u:
        return {}

    fp = Path(cache_path)
    all_cache: dict = {}
    if fp.exists():
        try:
            loaded = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                all_cache = loaded
        except Exception:
            all_cache = {}

    entry = dict(all_cache.get(sym_u) or {})
    factors = dict(entry.get("factors") or {})

    reg = dict(reg_entry or {})
    bday = str(reg.get("birthday") or reg.get("founding_date") or "").strip()
    ipo = str(reg.get("ipo_date") or "").strip()
    name = str(reg.get("name") or reg.get("company_name") or sym_u).strip()

    # 补齐 01-21 骨架（只用公司注册/IPO 信息，不混入个人生日）
    for k in range(1, 22):
        key = f"{k:02d}"
        slot = dict(factors.get(key) or {})
        if k == 1:
            slot.setdefault("company_name", name)
            if bday:
                slot.setdefault("birthday", bday)
            if ipo:
                slot.setdefault("ipo_date", ipo)
        elif k == 2 and bday:
            slot.setdefault("registration_date", bday)
        slot.setdefault("score", 5.5)
        slot.setdefault("status", "待接入")
        factors[key] = slot

    composite = _calc_composite_from_factors(factors)
    entry["symbol"] = sym_u
    entry["factor_count"] = 21
    entry["factors"] = factors
    entry["composite"] = composite
    entry["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    all_cache[sym_u] = entry
    if write_disk:
        fp.write_text(json.dumps(all_cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return entry
