"""Track changes in KRX CU-basket constituent quantities.

Quantities are per CU basket evidence only. They are not ETF portfolio weights,
actual fund holdings, or investor subscription/redemption cash flows.
"""
from datetime import datetime


def append_quantity_snapshot(history, as_of, items, max_snapshots=90):
    """Append one dated snapshot and compare it with the immediately prior snapshot."""
    rows = []
    for item in items or []:
        code = str(item.get("code") or item.get("isin") or item.get("name") or "").strip()
        quantity = item.get("quantity")
        if not code or quantity is None:
            continue
        try:
            quantity = float(quantity)
        except (TypeError, ValueError):
            continue
        rows.append({"code": code, "name": item.get("name"), "quantity": quantity})
    rows.sort(key=lambda row: row["code"])
    snapshot = {"as_of": str(as_of or ""), "items": rows}

    prior = None
    for candidate in reversed(history or []):
        if candidate.get("as_of") != snapshot["as_of"]:
            prior = candidate
            break
    changes = []
    if prior:
        before = {str(x["code"]): x for x in prior.get("items", [])}
        after = {str(x["code"]): x for x in rows}
        for code in sorted(set(before) | set(after)):
            old, new = before.get(code), after.get(code)
            if old is None:
                kind, delta = "편입", new["quantity"]
            elif new is None:
                kind, delta = "제외", -old["quantity"]
            else:
                delta = new["quantity"] - old["quantity"]
                if delta == 0:
                    continue
                kind = "수량증가" if delta > 0 else "수량감소"
            changes.append({
                "code": code,
                "name": (new or old).get("name"),
                "change": kind,
                "previous_quantity": old.get("quantity") if old else None,
                "current_quantity": new.get("quantity") if new else None,
                "quantity_delta": delta,
            })
    history = [x for x in (history or []) if x.get("as_of") != snapshot["as_of"]]
    history.append(snapshot)
    history.sort(key=lambda x: x.get("as_of", ""))
    history = history[-max(1, int(max_snapshots)):]
    result = {
        "as_of": snapshot["as_of"],
        "compared_to": prior.get("as_of") if prior else None,
        "change_count": len(changes),
        "changes": changes,
        "interpretation": "CU당 구성수량 변화이며 비중·자금유입·실제 보유량 변화로 단정하지 않음",
    }
    return history, result
