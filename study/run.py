"""Run the paired experiment from the project root with Python 3.10+."""
import csv
import json
import sys
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
MODELS = ['qwen3:4b', 'qwen2.5:0.5b']
SEEDS = [17, 42, 83]
METHODS = ['direct', 'examples', 'steps', 'both']
OPTIONS = dict(temperature=0.4, top_p=0.9, top_k=40, num_predict=100, num_ctx=2048)
SCHEMA = dict(type='object', required=['discount','price'],
              properties={'discount':dict(type='integer'), 'price':dict(type='number')},
              additionalProperties=False)
COMMON = """Выбери скидку для магазина. Чем дольше лежит товар и чем больше запас по сравнению с продажами за месяц, тем важнее уценка. Сохрани минимум 10% сверх закупки. Допустимые скидки в процентах: 0, 5, 10, 15, 20, 25, 30. Цены в рублях."""
EXAMPLES = """Два примера выбора направления решения. Свежая партия тетрадей, которой хватит на неделю продаж: оставить цену. Старые вазы, запас на несколько лет, большая разница между ценой и закупкой: значительная уценка."""
STEPS = """Перед ответом по шагам сравни остаток с продажами, учти возраст товара, проверь запас над закупкой, выбери процент и пересчитай цену."""
END = """Верни только JSON. discount — целое число процентов скидки, price — новая цена в рублях. Обязательно вычисли оба значения для указанного товара."""
CARD = "Товар: {category}. Остаток: {stock_quantity} шт. На складе: {days_in_stock} дней. Цена: {current_price}. Закупка: {cost_price}. Продано за месяц: {last_month_sales} шт."


def template(method):
    lines = [COMMON]
    if method in ('examples','both'):
        lines.append(EXAMPLES)
    if method in ('steps','both'):
        lines.append(STEPS)
    return '\n'.join(lines+[CARD,END])


def run(model):
    log = ROOT / (model.replace(':','_')+'.jsonl')
    seen = set()
    if log.exists():
        for line in log.read_text(encoding='utf8').splitlines():
            r = json.loads(line)
            seen.add((r['id'],r['method'],r['seed']))
    cards = list(csv.DictReader((ROOT/'cards.csv').open(encoding='utf-8-sig')))
    with log.open('a', encoding='utf8') as stream:
        for method in METHODS:
            prompt = template(method)
            for card in cards:
                for seed in SEEDS:
                    key = (card['product_id'],method,seed)
                    if key in seen:
                        continue
                    body = dict(model=model, stream=False, format=SCHEMA, options=dict(OPTIONS,seed=seed),
                                messages=[dict(role='user',content=prompt.format(**card))])
                    if model.startswith('qwen3'):
                        body['think'] = False
                    req = urllib.request.Request('http://127.0.0.1:11434/api/chat',json.dumps(body).encode(),{'Content-Type':'application/json'})
                    with urllib.request.urlopen(req,timeout=180) as response:
                        result = json.load(response)
                    row = dict(id=key[0],method=method,seed=seed,model=model,time=result['created_at'],
                               finish=result.get('done_reason'),raw=result['message']['content'])
                    stream.write(json.dumps(row,ensure_ascii=False)+'\n')
                    stream.flush()
                print(method,key[0],flush=True)


if __name__ == '__main__':
    for model in MODELS:
        if len(sys.argv)==1 or model in sys.argv:
            run(model)
