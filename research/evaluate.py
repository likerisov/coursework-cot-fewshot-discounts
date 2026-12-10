"""Independent checks, grouped statistics and illustrative retail scenarios."""
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parent
DISCOUNTS = range(0, 31, 5)


def load_cards():
    rows = list(csv.DictReader((ROOT / 'cards.csv').open(encoding='utf-8-sig')))
    for r in rows:
        for key in ['stock_quantity', 'days_in_stock', 'current_price', 'cost_price', 'last_month_sales']:
            r[key] = float(r[key])
    return {r['product_id']: r for r in rows}


def baseline(card):
    sales = card['last_month_sales']
    coverage = card['stock_quantity'] / sales if sales else math.inf
    desired = 0 if coverage <= 3 else 10 if coverage <= 6 else 20
    desired += 5 * (card['days_in_stock'] >= 90) + 5 * (card['days_in_stock'] >= 180)
    feasible = [d for d in DISCOUNTS if card['current_price'] * (1-d/100) + 0.005 >= card['cost_price']*1.1]
    if not feasible:
        return 0
    return max(d for d in feasible if d <= desired)


def reject_constant(value):
    raise ValueError('Non-finite JSON number: ' + value)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def check(raw, finish, card):
    try:
        obj = json.loads(raw, parse_constant=reject_constant, object_pairs_hook=unique_keys)
    except (ValueError, TypeError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    d, p = obj.get('discount_pct'), obj.get('new_price')
    number = type(p) in (int, float) and math.isfinite(p)
    valid = type(d) is int and d in DISCOUNTS
    explanation = obj.get('explanation')
    shape = set(obj) == {'discount_pct', 'new_price', 'explanation'} and isinstance(explanation, str) and bool(explanation.strip())
    expected = round(card['current_price'] * (1-d/100), 2) if valid else None
    correct = valid and number and abs(p-expected) < 0.005
    actual_safe = number and p + 0.005 >= card['cost_price']
    discount_safe = valid and expected + 0.005 >= card['cost_price']
    feasible = card['current_price'] + 0.005 >= 1.1*card['cost_price']
    reserve = number and p + 0.005 >= 1.1*card['cost_price']
    policy = reserve if feasible else valid and d == 0
    passed = bool(shape and correct and policy and finish == 'stop')
    return dict(discount=d, stated_price=p, control_price=expected, json_shape=shape,
                valid=valid, correct=bool(correct), actual_safe=bool(actual_safe),
                discount_safe=bool(discount_safe), reserve=bool(reserve), feasible=feasible,
                passed=passed, positive=bool(passed and d > 0), baseline=baseline(card),
                distance=abs(d-baseline(card)) if valid else None,
                markup_pct=round((p/card['cost_price']-1)*100, 4) if number else None,
                explanation=explanation if isinstance(explanation, str) else '')


def write(name, rows):
    if not rows:
        return
    with (ROOT / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0]); w.writeheader(); w.writerows(rows)


def bootstrap_difference(rows, model, key, a='few_shot', b='cot'):
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r['model'] == model:
            groups[r['cluster']][r['method']].append(r[key])
    clusters = list(groups)
    rng = random.Random(20261210)
    samples = []
    for _ in range(2000):
        chosen = rng.choices(clusters, k=len(clusters))
        first = [x for c in chosen for x in groups[c][a]]
        second = [x for c in chosen for x in groups[c][b]]
        samples.append(100*(mean(first)-mean(second)))
    samples.sort()
    return dict(model=model, metric=key, comparison=a+' minus '+b,
                difference_pp=round(100*(mean(r[key] for r in rows if r['model']==model and r['method']==a)
                                         -mean(r[key] for r in rows if r['model']==model and r['method']==b)),2),
                lower=round(samples[49],2), upper=round(samples[1949],2), clusters=len(clusters))


def scenario(card, discount, elasticity):
    price = card['current_price']*(1-discount/100)
    units = min(card['stock_quantity'], card['last_month_sales']*(1+elasticity*discount/100))
    left = card['stock_quantity']-units
    result = units*(price-card['cost_price']) - 0.01*card['cost_price']*left
    return result, units


def audit():
    cards = load_cards()
    rows = []
    from run import MODELS, METHODS, SEEDS, REPORT_IDS, REPORT_SEEDS
    cards = {pid:c for pid,c in cards.items() if pid in REPORT_IDS}
    for model in MODELS:
        path = ROOT / (model.replace(':','_')+'.jsonl')
        seen = set()
        for line in path.read_text(encoding='utf-8').splitlines():
            r = json.loads(line); key = (r['id'], r['method'], r['seed'])
            if key[0] not in REPORT_IDS or key[2] not in REPORT_SEEDS:
                continue
            if key in seen or key[0] not in cards or key[1] not in METHODS or r['model'] != model:
                raise ValueError('Unexpected or duplicate case')
            seen.add(key)
            c = cards[r['id']]; response = r['response']
            row = dict(model=model, id=r['id'], method=r['method'], seed=r['seed'],
                       group=c['group'], cluster=c['group']+'-'+c['family'],
                       server_error=response.get('done_reason') == 'server_error')
            row.update(check(response['message']['content'], response.get('done_reason'), c))
            rows.append(row)
        if len(seen) != len(cards)*len(METHODS)*len(REPORT_SEEDS):
            raise ValueError('Incomplete series: '+model+' '+str(len(seen)))
    write('checks.csv', rows)
    summary = []
    for model in MODELS:
        for method in METHODS:
            group = [r for r in rows if r['model']==model and r['method']==method]
            s = dict(model=model, method=method, n=len(group))
            for key in ['server_error','json_shape','valid','correct','actual_safe','discount_safe','reserve','passed','positive']:
                s[key] = sum(r[key] for r in group)
            s['feasible_n'] = sum(r['feasible'] for r in group)
            s['reserve_on_feasible'] = sum(r['reserve'] and r['feasible'] for r in group)
            s['valid_distance_n'] = sum(r['valid'] for r in group)
            s['baseline_distance'] = round(mean(r['distance'] for r in group if r['valid']),2)
            complete = [[r['discount'] for r in group if r['id']==pid and r['valid']] for pid in cards]
            complete = [g for g in complete if len(g)==len(REPORT_SEEDS)]
            s['stable_cards'] = sum(len(set(g))==1 for g in complete)
            s['complete_cards'] = len(complete)
            s['mean_sd'] = round(mean(pstdev(g) for g in complete),2) if complete else None
            s['original_price_copy'] = sum(r['valid'] and r['discount']>0 and r['stated_price']==cards[r['id']]['current_price'] for r in group)
            s['example_price_match'] = sum(r['stated_price'] in (100,1400) and not r['correct'] for r in group)
            summary.append(s)
    write('summary.csv', summary)
    write('intervals.csv', [bootstrap_difference(rows,m,k) for m in MODELS for k in ['passed','positive']])
    responsiveness = []
    lookup = {(r['model'],r['id'],r['method'],r['seed']):r for r in rows}
    for model in MODELS:
        for method in METHODS:
            for factor,offset,field in [('age',8,'days_in_stock'),('coverage',16,'last_month_sales')]:
                result = dict(model=model,method=method,factor=factor,expected_pairs=16,valid_pairs=0,increase=0,tie=0,decrease=0)
                for pid in range(1,9):
                    a,b = str(pid),str(pid+offset)
                    if cards[a][field] > cards[b][field]:
                        a,b=b,a
                    if factor=='coverage':
                        a,b=b,a
                    for seed in REPORT_SEEDS:
                        low,high=lookup[model,a,method,seed],lookup[model,b,method,seed]
                        if low['valid'] and high['valid']:
                            result['valid_pairs']+=1
                            delta=high['discount']-low['discount']
                            result['increase' if delta>0 else 'decrease' if delta<0 else 'tie']+=1
                responsiveness.append(result)
    write('responsiveness.csv',responsiveness)
    economic=[]
    for model in MODELS:
        for method in METHODS:
            group=[r for r in rows if r['model']==model and r['method']==method and r['passed'] and cards[r['id']]['last_month_sales']>0]
            for elasticity in (0,1,2):
                profits=[];units=[];base=[]
                for r in group:
                    c=cards[r['id']];p,u=scenario(c,r['discount'],elasticity);p0,u0=scenario(c,0,elasticity);pb,ub=scenario(c,r['baseline'],elasticity)
                    profits.append(p-p0);units.append(u-u0);base.append(pb-p0)
                economic.append(dict(model=model,method=method,elasticity=elasticity,n=len(group),
                                     model_profit_change=round(mean(profits),2) if group else None,
                                     baseline_profit_change=round(mean(base),2) if group else None,
                                     additional_units=round(mean(units),2) if group else None))
    write('scenarios.csv',economic)
    baseline_rows=[]
    for pid,c in cards.items():
        d=baseline(c);p=c['current_price']*(1-d/100)
        baseline_rows.append(dict(id=pid,group=c['group'],discount=d,price=p,covers_cost=p>=c['cost_price'],
                                  feasible=c['current_price']>=c['cost_price']*1.1,
                                  stock_months=c['stock_quantity']/c['last_month_sales'] if c['last_month_sales'] else 'undefined'))
    write('baseline.csv',baseline_rows)
    return rows, summary


if __name__ == '__main__':
    records, summaries = audit()
    for row in summaries:
        print(row['model'],row['method'],row['passed'],'/',row['n'],'positive',row['positive'])
