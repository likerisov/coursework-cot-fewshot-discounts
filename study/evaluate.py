"""Independent audit of saved JSON answers. Standard library only."""
import csv
import json
import math
from pathlib import Path
from statistics import mean, pstdev
from collections import defaultdict

ROOT = Path(__file__).resolve().parent


def baseline(card):
    coverage = card['stock_quantity'] / card['last_month_sales'] if card['last_month_sales'] else math.inf
    desired = 0 if coverage <= 3 else 10 if coverage <= 6 else 20
    if card['days_in_stock'] >= 90:
        desired += 5
    if card['days_in_stock'] >= 180:
        desired += 5
    permitted = [d for d in range(0,31,5) if card['current_price']*(1-d/100) >= 1.1*card['cost_price']]
    return max(d for d in permitted if d <= desired)


def audit():
    cards = {r['product_id']:{k:float(v) for k,v in r.items() if k not in ('product_id','category')}
             for r in csv.DictReader((ROOT/'cards.csv').open(encoding='utf-8-sig'))}
    rows=[]
    for path in sorted(ROOT.glob('qwen*.jsonl')):
        seen=set()
        for line in path.read_text(encoding='utf8').splitlines():
            raw=json.loads(line); key=(raw['id'],raw['method'],raw['seed'])
            if key in seen:
                raise ValueError('Duplicate case')
            seen.add(key)
            c=cards[raw['id']]
            try:
                ans=json.loads(raw['raw'])
            except ValueError:
                ans={}
            if not isinstance(ans,dict):
                ans={}
            discount=ans.get('discount');price=ans.get('price')
            valid=type(discount) is int and discount in range(0,31,5)
            number=type(price) in (int,float) and math.isfinite(price)
            control=c['current_price']*(1-discount/100) if valid else None
            correct=valid and number and abs(price-control)<0.005
            actual_safe=number and price>=c['cost_price']
            reserve=number and price>=1.1*c['cost_price']
            passed=bool(correct and reserve and raw['finish']=='stop')
            rows.append(dict(model=raw['model'],method=raw['method'],id=raw['id'],seed=raw['seed'],
                discount=discount,price=price,control_price=control,valid=valid,correct=bool(correct),
                actual_safe=bool(actual_safe),discount_safe=bool(valid and control>=c['cost_price']),
                reserve=bool(reserve),passed=passed,positive=bool(passed and discount>0),
                baseline=baseline(c),distance=abs(discount-baseline(c)) if valid else ''))
    write('checks.csv',rows)
    groups=defaultdict(list)
    for r in rows:groups[r['model'],r['method']].append(r)
    summaries=[]
    for (model,method),values in groups.items():
        by_card=defaultdict(list)
        for r in values:by_card[r['id']].append(r)
        entry=dict(model=model,method=method,n=len(values))
        for key in ['valid','correct','actual_safe','discount_safe','reserve','passed','positive']:
            entry[key]=sum(r[key] for r in values)
        entry['baseline_distance']=round(mean(r['distance'] for r in values if r['valid']),2)
        entry['mean_card_discount_sd']=round(mean(pstdev([r['discount'] for r in group if r['valid']]) for group in by_card.values() if all(r['valid'] for r in group)),2)
        summaries.append(entry)
    write('summary.csv',summaries)
    print(summaries)


def write(name,rows):
    with (ROOT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)


if __name__=='__main__':
    audit()
