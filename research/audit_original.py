"""Recheck the original 32 answers, using each price for its named purpose."""
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent
repo=ROOT.parent
cards={r['product_id']:r for r in csv.DictReader((repo/'data/slow_moving.csv').open(encoding='utf-8-sig'))}
rows=[]
for line in (repo/'results/structured_qwen.jsonl').read_text(encoding='utf-8').splitlines():
    r=json.loads(line);c=cards[str(r['product_id'])];a=json.loads(r['raw_response'])
    d=a['discount_pct'];p=a['new_price'];cost=float(c['cost_price'])
    expected=float(c['current_price'])*(1-d/100)
    correct=abs(p-expected)<.005 and abs(a['unit_profit_before_other_costs']-(expected-cost))<.005
    passed=correct and p>=cost and 0<=d<=90 and r['finish']=='stop'
    rows.append(dict(id=r['product_id'],method=r['approach'],discount=d,stated_price=p,
                     calculated_price=expected,stated_price_safe=p>=cost,discount_safe=expected>=cost,
                     correct=correct,passed=passed,positive=passed and d>0,
                     template_copied=a.get('reasoning_summary')=='Краткие этапы анализа с расчётами'))
with (ROOT/'original_checks.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
groups=defaultdict(list)
for r in rows:groups[r['method']].append(r)
for method,group in groups.items():
    print(method, {k:sum(r[k] for r in group) for k in ['stated_price_safe','discount_safe','passed','positive','template_copied']})
