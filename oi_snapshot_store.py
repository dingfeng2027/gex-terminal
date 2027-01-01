from datetime import date
from typing import Any, Dict, List, Optional


def _is_float(val: Any) -> bool:
    try:
        float(val)
        return True
    except (TypeError, ValueError):
        return False


def _pick_num(*sources: Any, keys: tuple[str, ...]) -> Optional[float]:
    for src in sources:
        if not isinstance(src, dict):
            continue
        for k in keys:
            v = src.get(k)
            if v is not None and _is_float(v):
                return float(v)
    return None


def _to_oi_int(val: Any) -> Optional[int]:
    if isinstance(val, dict):
        for k in ("oi", "open_interest", "value", "count"):
            if k in val and val[k] is not None and _is_float(val[k]):
                return int(float(val[k]))
        return None
    if val is not None and _is_float(val):
        return int(float(val))
    return None


def build_past3_records_from_store(
    store: Dict[str, Any],
    ticker: str,
    target_dates: List[date],
    exp_hint: Optional[str] = None,
) -> List[Dict[str, Any]]:
    tk = str(ticker or "").strip().upper()
    root = store.get("_matrix_exp_oi_history", store) if isinstance(store, dict) else {}
    tk_map = root.get(tk, {}) if isinstance(root, dict) else {}
    if not isinstance(tk_map, dict) or not tk_map:
        return []

    root_meta = root.get("_meta", {}) if isinstance(root, dict) and isinstance(root.get("_meta"), dict) else {}
    tk_meta = root_meta.get(tk, {}) if isinstance(root_meta.get(tk), dict) else {}

    avail_snaps = sorted(tk_map.keys())
    records: List[Dict[str, Any]] = []
    for d in target_dates:
        d_str = d.isoformat()
        snap_key = d_str if d_str in tk_map else next((s for s in reversed(avail_snaps) if s <= d_str), None)
        if not snap_key:
            continue
        snap_node = tk_map.get(snap_key)
        if not isinstance(snap_node, dict) or not snap_node:
            continue
        exp_map = snap_node.get("expirations") if isinstance(snap_node.get("expirations"), dict) else snap_node
        if not isinstance(exp_map, dict) or not exp_map:
            continue
        exp_keys = [k for k in exp_map.keys() if isinstance(exp_map.get(k), dict) and ("c" in exp_map[k] or "p" in exp_map[k])]
        if not exp_keys:
            continue
        exp_key = exp_hint if (exp_hint and exp_hint in exp_keys) else sorted(exp_keys)[0]
        sides = exp_map.get(exp_key) or {}
        calls = sides.get("c") if isinstance(sides.get("c"), dict) else {}
        puts = sides.get("p") if isinstance(sides.get("p"), dict) else {}

        top3_c = sorted(
            (
                (float(k), oi_val)
                for k, v in calls.items()
                if _is_float(k) and (oi_val := _to_oi_int(v)) is not None
            ),
            key=lambda x: x[1],
            reverse=True,
        )[:3]
        top3_p = sorted(
            (
                (float(k), oi_val)
                for k, v in puts.items()
                if _is_float(k) and (oi_val := _to_oi_int(v)) is not None
            ),
            key=lambda x: x[1],
            reverse=True,
        )[:3]
        cw = top3_c[0][0] if top3_c else None
        pw = top3_p[0][0] if top3_p else None
        mp_fallback = round((cw + pw) * 0.5, 2) if (cw is not None and pw is not None) else None

        snap_meta = snap_node.get("_meta") if isinstance(snap_node.get("_meta"), dict) else {}
        exp_meta = exp_map.get("_meta") if isinstance(exp_map.get("_meta"), dict) else {}
        spot_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("spot", "close", "price", "last"))
        high_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("high", "day_high", "h"))
        low_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("low", "day_low", "l"))
        close_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("close", "spot", "c"))
        em_plus_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("em_plus", "em+", "expected_move_up"))
        em_minus_val = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("em_minus", "em-", "expected_move_down"))
        mp_real = _pick_num(sides, exp_meta, snap_meta, snap_node, tk_meta, keys=("max_pain", "mp"))
        mp_final = mp_real if mp_real is not None else mp_fallback

        records.append({
            "date": d_str,
            "snapshot_date": snap_key,
            "exp_date": exp_key,
            "call_wall": cw,
            "put_wall": pw,
            "max_pain": mp_final,
            "mp": mp_final,
            "spot": spot_val,
            "close": close_val,
            "high": high_val,
            "low": low_val,
            "em_plus": em_plus_val,
            "em_minus": em_minus_val,
            "top3_calls": top3_c,
            "top3_puts": top3_p,
        })
    return records
