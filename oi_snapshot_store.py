import json
import os
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_STORE_PATH = Path("oi_daily_snapshots.json")

# (strike, oi, bid, ask)
QuoteTuple = Tuple[float, int, Optional[float], Optional[float]]


def _is_float(val: Any) -> bool:
    try:
        f = float(val)
        return f == f and abs(f) != float("inf")
    except (TypeError, ValueError):
        return False


def _to_opt_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        if f != f or abs(f) == float("inf"):
            return None
        return round(f, 4)
    except (TypeError, ValueError):
        return None


def _pick_num(*sources: Any, keys: Tuple[str, ...]) -> Optional[float]:
    for src in sources:
        if not isinstance(src, dict):
            continue
        for k in keys:
            v = src.get(k)
            if v is not None and _is_float(v):
                return float(v)
    return None


def _normalize_strike_entry(raw_val: Any) -> Dict[str, Any]:
    """兼容旧整数 OI 与新买卖价结构：{"oi": int, "bid": float|None, "ask": float|None}。"""
    if isinstance(raw_val, dict):
        oi_raw = raw_val.get("oi", raw_val.get("openInterest", raw_val.get("open_interest", 0)))
        oi_val = int(round(float(oi_raw))) if _is_float(oi_raw) else 0
        bid_val = _to_opt_float(raw_val.get("bid", raw_val.get("b")))
        ask_val = _to_opt_float(raw_val.get("ask", raw_val.get("a")))
        return {"oi": max(0, oi_val), "bid": bid_val, "ask": ask_val}

    oi_val = int(round(float(raw_val))) if _is_float(raw_val) else 0
    return {"oi": max(0, oi_val), "bid": None, "ask": None}


def _normalize_strike_map(raw_map: Optional[Dict[Any, Any]]) -> Dict[str, Dict[str, Any]]:
    """将 {strike: oi | {oi, bid, ask}} 标准化并按行权价升序排列。"""
    if not isinstance(raw_map, dict):
        return {}
    cleaned: Dict[str, Dict[str, Any]] = {}
    for k, v in raw_map.items():
        strike_str = str(k).strip()
        if not strike_str or not _is_float(strike_str):
            continue
        norm_k = f"{float(strike_str):g}"
        cleaned[norm_k] = _normalize_strike_entry(v)
    return dict(sorted(cleaned.items(), key=lambda item: float(item[0])))


def build_sample_payload() -> Dict[str, Any]:
    """构建一份干净、完整的初始 _matrix_exp_oi_history 示例数据（含 expirations 与买卖价占位）。"""
    return {
        "_matrix_exp_oi_history": {
            "NVDA": {
                "2026-12-08": {
                    "expirations": {
                        "2026-12-11": {
                            "c": {
                                "170": {"oi": 18420, "bid": None, "ask": None},
                                "175": {"oi": 24150, "bid": None, "ask": None},
                                "180": {"oi": 31200, "bid": None, "ask": None},
                                "185": {"oi": 19840, "bid": None, "ask": None},
                                "190": {"oi": 22500, "bid": None, "ask": None},
                            },
                            "p": {
                                "160": {"oi": 15200, "bid": None, "ask": None},
                                "165": {"oi": 21300, "bid": None, "ask": None},
                                "170": {"oi": 26800, "bid": None, "ask": None},
                                "175": {"oi": 14100, "bid": None, "ask": None},
                                "180": {"oi": 9500, "bid": None, "ask": None},
                            },
                        },
                        "2026-12-18": {
                            "c": {
                                "170": {"oi": 72100, "bid": None, "ask": None},
                                "180": {"oi": 61800, "bid": None, "ask": None},
                                "190": {"oi": 81400, "bid": None, "ask": None},
                                "200": {"oi": 88500, "bid": None, "ask": None},
                            },
                            "p": {
                                "120": {"oi": 65400, "bid": None, "ask": None},
                                "150": {"oi": 42800, "bid": None, "ask": None},
                                "160": {"oi": 49600, "bid": None, "ask": None},
                                "170": {"oi": 35200, "bid": None, "ask": None},
                            },
                        },
                    }
                }
            },
            "MSFT": {
                "2026-12-08": {
                    "expirations": {
                        "2026-12-18": {
                            "c": {
                                "500": {"oi": 41200, "bid": None, "ask": None},
                                "525": {"oi": 53400, "bid": None, "ask": None},
                                "550": {"oi": 68900, "bid": None, "ask": None},
                                "575": {"oi": 124000, "bid": None, "ask": None},
                                "625": {"oi": 98500, "bid": None, "ask": None},
                            },
                            "p": {
                                "450": {"oi": 32100, "bid": None, "ask": None},
                                "475": {"oi": 38600, "bid": None, "ask": None},
                                "500": {"oi": 44200, "bid": None, "ask": None},
                                "525": {"oi": 19500, "bid": None, "ask": None},
                            },
                        }
                    }
                },
                "2026-12-09": {
                    "expirations": {
                        "2026-12-11": {
                            "c": {
                                "500": {"oi": 12400, "bid": None, "ask": None},
                                "510": {"oi": 15800, "bid": None, "ask": None},
                                "520": {"oi": 19200, "bid": None, "ask": None},
                                "640": {"oi": 4200, "bid": None, "ask": None},
                            },
                            "p": {
                                "480": {"oi": 9800, "bid": None, "ask": None},
                                "490": {"oi": 11600, "bid": None, "ask": None},
                                "500": {"oi": 14300, "bid": None, "ask": None},
                                "640": {"oi": 1500, "bid": None, "ask": None},
                            },
                        },
                        "2026-12-18": {
                            "c": {
                                "500": {"oi": 43800, "bid": None, "ask": None},
                                "525": {"oi": 56800, "bid": None, "ask": None},
                                "550": {"oi": 72100, "bid": None, "ask": None},
                                "575": {"oi": 130500, "bid": None, "ask": None},
                                "625": {"oi": 104700, "bid": None, "ask": None},
                            },
                            "p": {
                                "450": {"oi": 34500, "bid": None, "ask": None},
                                "475": {"oi": 40200, "bid": None, "ask": None},
                                "500": {"oi": 46800, "bid": None, "ask": None},
                                "525": {"oi": 21100, "bid": None, "ask": None},
                            },
                        },
                    }
                },
            },
        }
    }


def load_matrix_store(file_path: Path = DEFAULT_STORE_PATH) -> Dict[str, Any]:
    """读取本地 JSON 仓库；若不存在或损坏，则返回标准空结构。"""
    if not file_path.exists():
        return {"_matrix_exp_oi_history": {}}
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            if "_matrix_exp_oi_history" in data and isinstance(data["_matrix_exp_oi_history"], dict):
                return data
            return {"_matrix_exp_oi_history": data}
    except (json.JSONDecodeError, OSError):
        pass
    return {"_matrix_exp_oi_history": {}}


def save_matrix_store(payload: Dict[str, Any], file_path: Path = DEFAULT_STORE_PATH) -> Path:
    """原子写入 JSON 文件，避免写入中途截断损坏原文件。"""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    root = (
        payload
        if isinstance(payload, dict) and "_matrix_exp_oi_history" in payload
        else {"_matrix_exp_oi_history": payload}
    )

    fd, tmp_name = tempfile.mkstemp(prefix=".oi_matrix_", suffix=".json", dir=str(file_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            json.dump(root, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, file_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise
    return file_path


def upsert_expiration_quotes(
    store: Dict[str, Any],
    ticker: str,
    snapshot_date: str,
    exp_date: str,
    calls_quotes: Dict[Any, Any],
    puts_quotes: Dict[Any, Any],
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """写入或更新指定标的 / 交易日 / 到期日的 Call & Put 行权价 OI 及买卖价。"""
    tk = str(ticker or "").strip().upper()
    snap = str(snapshot_date or "").strip()
    exp = str(exp_date or "").strip()
    if not tk or not snap or not exp:
        return store

    history = store.setdefault("_matrix_exp_oi_history", {})
    tk_map = history.setdefault(tk, {})
    snap_map = tk_map.setdefault(snap, {})
    if not isinstance(snap_map, dict):
        snap_map = {}
        tk_map[snap] = snap_map

    exp_map = snap_map.setdefault("expirations", {})
    exp_map[exp] = {
        "c": _normalize_strike_map(calls_quotes),
        "p": _normalize_strike_map(puts_quotes),
    }
    if isinstance(meta, dict) and meta:
        snap_meta = snap_map.setdefault("_meta", {})
        snap_meta.update(meta)
    return store


def extract_side_top_n_quotes(
    side_map: Optional[Dict[str, Any]],
    n: int = 10,
) -> List[QuoteTuple]:
    """按 OI 降序提取前 N 档：(strike, oi, bid, ask)。"""
    if not isinstance(side_map, dict) or not side_map:
        return []
    rows: List[QuoteTuple] = []
    for k, v in side_map.items():
        if not _is_float(k):
            continue
        entry = _normalize_strike_entry(v)
        rows.append((float(k), entry["oi"], entry["bid"], entry["ask"]))
    rows.sort(key=lambda r: r[1], reverse=True)
    return rows[:n]

def load_symbol_past_days(
    ticker: str,
    limit: int = 3,
    file_path: Path = DEFAULT_STORE_PATH,
    max_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """从 _matrix_exp_oi_history 提取指定标的最近 N 条历史记录（按日期升序）。"""
    tk = str(ticker or "").strip().upper()
    if not tk:
        return []
    store = load_matrix_store(file_path)
    history = store.get("_matrix_exp_oi_history") or {}
    tk_map = history.get(tk) or {}
    if not isinstance(tk_map, dict):
        return []

    cutoff = max_date.isoformat() if isinstance(max_date, date) else None
    dates = sorted(
        d for d in tk_map.keys()
        if isinstance(d, str) and (cutoff is None or d <= cutoff)
    )
    rows: List[Dict[str, Any]] = []
    for d in dates[-max(1, limit):]:
        day_obj = tk_map.get(d) or {}
        meta = day_obj.get("_meta") if isinstance(day_obj, dict) else {}
        if not isinstance(meta, dict):
            meta = {}
        rows.append({
            "dt": d,
            "date": d,
            "spot": _to_opt_float(meta.get("spot")),
            "close": _to_opt_float(meta.get("close")),
            "high": _to_opt_float(meta.get("high")),
            "low": _to_opt_float(meta.get("low")),
            "max_pain": _to_opt_float(meta.get("max_pain")),
            "em_plus": _to_opt_float(meta.get("em_plus")),
            "em_minus": _to_opt_float(meta.get("em_minus")),
        })
    return rows


def read_snapshot_item(
    ticker: str,
    snapshot_date: str,
    file_path: Path = DEFAULT_STORE_PATH,
) -> Optional[Dict[str, Any]]:
    """读取单日 _meta 摘要，供 _read_snapshot_item 回退使用。"""
    tk = str(ticker or "").strip().upper()
    snap = str(snapshot_date or "").strip()
    store = load_matrix_store(file_path)
    day_obj = ((store.get("_matrix_exp_oi_history") or {}).get(tk) or {}).get(snap)
    if not isinstance(day_obj, dict):
        return None
    meta = day_obj.get("_meta") or {}
    if not isinstance(meta, dict):
        return None
    return {
        "dt": snap,
        "date": snap,
        "spot": _to_opt_float(meta.get("spot")),
        "close": _to_opt_float(meta.get("close")),
        "high": _to_opt_float(meta.get("high")),
        "low": _to_opt_float(meta.get("low")),
        "max_pain": _to_opt_float(meta.get("max_pain")),
        "em_plus": _to_opt_float(meta.get("em_plus")),
        "em_minus": _to_opt_float(meta.get("em_minus")),
    }
if __name__ == "__main__":
    store = build_sample_payload()
    upsert_expiration_quotes(
        store=store,
        ticker="MSFT",
        snapshot_date=date.today().isoformat(),
        exp_date="2026-12-31",
        calls_quotes={"500": {"oi": 16547, "bid": 0.42, "ask": 0.45}},
        puts_quotes={"450": {"oi": 5381, "bid": 0.85, "ask": 0.90}},
        meta={"spot": 461.75, "em_plus": 469.39, "em_minus": 454.11},
    )
    saved_path = save_matrix_store(store, DEFAULT_STORE_PATH)
    print(f"已保存至: {saved_path.resolve()}")
