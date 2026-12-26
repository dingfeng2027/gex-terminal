from datetime import date
from typing import Any, Dict, List, Optional


def _is_float(val: str) -> bool:
    try:
        float(val)
        return True
    except (TypeError, ValueError):
        return False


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

    avail_snaps = sorted(tk_map.keys())
    records: List[Dict[str, Any]] = []
    for d in target_dates:
        d_str = d.isoformat()
        snap_key = d_str if d_str in tk_map else next((s for s in reversed(avail_snaps) if s <= d_str), None)
        if not snap_key:
            continue
        exp_map = tk_map.get(snap_key) or {}
        if not isinstance(exp_map, dict) or not exp_map:
            continue
        exp_key = exp_hint if (exp_hint and exp_hint in exp_map) else sorted(exp_map.keys())[0]
        sides = exp_map.get(exp_key) or {}
        calls = sides.get("c") or {}
        puts = sides.get("p") or {}

        top3_c = sorted(
            ((float(k), int(v)) for k, v in calls.items() if _is_float(k)),
            key=lambda x: x[1],
            reverse=True,
        )[:3]
        top3_p = sorted(
            ((float(k), int(v)) for k, v in puts.items() if _is_float(k)),
            key=lambda x: x[1],
            reverse=True,
        )[:3]
        cw = top3_c[0][0] if top3_c else None
        pw = top3_p[0][0] if top3_p else None
        mp = round((cw + pw) * 0.5, 2) if (cw is not None and pw is not None) else None

        records.append({
            "date": d_str,
            "snapshot_date": snap_key,
            "exp_date": exp_key,
            "call_wall": cw,
            "put_wall": pw,
            "max_pain": mp,
            "top3_calls": top3_c,
            "top3_puts": top3_p,
        })
    return records
