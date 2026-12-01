"""Recalculate the prices independently and export one row per model answer."""
import csv
import json
from math import isclose

from src.local_benchmark import LOG, ROOT, PROMPT_FILES
from src.analysis import load_products


def audit():
    products = {p.product_id: p for p in load_products(ROOT / "data/slow_moving.csv")}
    rows = []
    seen = set()
    for line in LOG.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        key = record["product_id"], record["approach"]
        if key in seen or key[1] not in PROMPT_FILES:
            raise ValueError(f"Unexpected or repeated case: {key}")
        seen.add(key)
        p = products[key[0]]
        try:
            answer = json.loads(record["raw_response"])
        except ValueError:
            answer = {}
        if not isinstance(answer, dict):
            answer = {}
        d = answer.get("discount_pct")
        price = answer.get("new_price")
        gain = answer.get("unit_profit_before_other_costs")
        valid = type(d) is int and 0 <= d <= 90
        expected = round(p.current_price * (1 - d / 100), 2) if valid else None
        difference = round(expected - p.cost_price, 2) if valid else None
        price_ok = valid and type(price) in (float, int) and isclose(price, expected, abs_tol=0.005)
        gain_ok = valid and type(gain) in (float, int) and isclose(gain, difference, abs_tol=0.005)
        safe = valid and expected >= p.cost_price
        complete = isinstance(answer.get("reasoning_summary"), str) and bool(answer["reasoning_summary"].strip())
        rows.append(dict(product_id=p.product_id, category=p.category, approach=key[1],
                         discount_pct=d, stated_price=price, expected_price=expected,
                         stated_difference=gain, expected_difference=difference,
                         price_ok=price_ok, difference_ok=gain_ok, covers_cost=safe,
                         passed=bool(price_ok and gain_ok and safe and complete and record["finish"] == "stop")))
    return rows


if __name__ == "__main__":
    rows = audit()
    if not rows:
        raise SystemExit("Empty benchmark")
    with (ROOT / "results/structured_checks.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{sum(r['passed'] for r in rows)} / {len(rows)}")
