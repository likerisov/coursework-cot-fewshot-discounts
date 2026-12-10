"""Reproducible local experiment. Uses only Python's standard library."""
import argparse
import csv
import hashlib
import json
import platform
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
MODELS = ['qwen3:4b', 'qwen2.5:0.5b']
METHODS = ['zero_shot', 'few_shot', 'cot', 'few_shot_cot']
SEEDS = [17, 42, 83]
REPORT_IDS = {str(n) for n in [*range(1, 25), 25, 28, 33, 36, 57, 60, 65, 68]}
REPORT_SEEDS = [17, 42]
OPTIONS = dict(temperature=0.4, top_p=0.9, top_k=40, seed=17,
               num_predict=350, num_ctx=4096, repeat_penalty=1.0)
SCHEMA = {
    'type': 'object',
    'properties': {
        'explanation': {'type': 'string'},
        'discount_pct': {'type': 'integer'},
        'new_price': {'type': 'number'},
    },
    'required': ['explanation', 'discount_pct', 'new_price'],
    'additionalProperties': False,
}
COMMON = '''Ты помогаешь товароведу выбрать скидку. Чем дольше товар лежит и чем больше остаток относительно продаж за месяц, тем сильнее повод рассмотреть уценку. Сохрани новую цену не ниже закупочной стоимости, увеличенной на 10%. Если уже текущая цена ниже этой границы, выбери скидку 0 и отметь проблему в explanation. Допустимые скидки: 0, 5, 10, 15, 20, 25, 30 процентов. Оценивать фактический рост продаж по этим данным нельзя.'''
FORMAT = '''Верни один JSON с тремя полями. explanation — краткое обоснование на русском языке, до 60 слов. discount_pct — выбранный целый процент. new_price — рассчитанная цена после скидки в рублях. Вычисли значения для текущего товара. Новая цена равна текущей цене, умноженной на (1 минус скидка, делённая на 100).'''
STEPS = '''В explanation кратко покажи проверяемые этапы решения: сопоставь остаток с продажами и сроком хранения, сравни новую цену с закупкой плюс 10%, затем покажи расчёт цены для выбранного процента. При нулевых продажах отметь отсутствие конечного срока распродажи.'''
EXAMPLE_CARDS = [
    'Учебный пример A. Тетради: остаток 40, продажи за месяц 80, на складе 20 дней, цена 100, закупка 60.',
    'Учебный пример B. Вазы: остаток 90, продажи за месяц 3, на складе 210 дней, цена 2000, закупка 1000.',
]
EXAMPLE_ANSWERS = [
    dict(explanation='Свежий товар продаётся быстро. Оставить прежнюю цену.', discount_pct=0, new_price=100),
    dict(explanation='Товар долго хранится, продажи низкие. Скидка оставляет запас над закупкой.', discount_pct=30, new_price=1400),
]
STEP_ANSWERS = [
    dict(explanation='40 / 80 = 0,5 месяца запаса. Срок 20 дней небольшой. При скидке 0% цена 100; граница 60 × 1,1 = 66. Цена выше границы.', discount_pct=0, new_price=100),
    dict(explanation='90 / 3 = 30 месяцев запаса, хранение 210 дней. При скидке 30% цена 2000 × 0,7 = 1400; граница 1000 × 1,1 = 1100. Условие выполнено.', discount_pct=30, new_price=1400),
]


def template(method):
    parts = [COMMON, FORMAT]
    if method in ('cot', 'few_shot_cot'):
        parts.append(STEPS)
    if method in ('few_shot', 'few_shot_cot'):
        examples = STEP_ANSWERS if method == 'few_shot_cot' else EXAMPLE_ANSWERS
        for card, answer in zip(EXAMPLE_CARDS, examples):
            parts.extend([card, 'Ответ: ' + json.dumps(answer, ensure_ascii=False)])
    parts.append('Текущий товар: {category}. Остаток {stock_quantity} шт. На складе {days_in_stock} дней. Цена {current_price} руб. Закупка {cost_price} руб. Продажи за месяц {last_month_sales} шт.')
    return '\n\n'.join(parts)


def render(method, card):
    text = template(method)
    for key, value in card.items():
        text = text.replace('{' + key + '}', str(value))
    return text


def request(endpoint, body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    req = Request('http://127.0.0.1:11434/api/' + endpoint, data,
                  {'Content-Type': 'application/json'})
    with urlopen(req, timeout=300) as response:
        return json.load(response)


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def prepare():
    cards = list(csv.DictReader((ROOT.parent / 'study/cards.csv').open(encoding='utf-8-sig')))
    for card in cards:
        card['group'] = 'paired'
        card['family'] = str((int(card['product_id']) - 1) % 8 + 1)
    for age in (30, 120, 240):
        for sales in (120, 30, 10, 0):
            for cost in (500, 700, 850, 980):
                cards.append(dict(product_id=str(len(cards)+1), category='Учебный товар',
                                  stock_quantity='120', days_in_stock=str(age), current_price='1000',
                                  cost_price=str(cost), last_month_sales=str(sales), group='factorial',
                                  family=f'{age}-{sales}-{cost}'))
    with (ROOT / 'cards.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cards[0]); w.writeheader(); w.writerows(cards)
    for method in METHODS:
        (ROOT / (method + '.txt')).write_text(template(method), encoding='utf-8')
    write_json(ROOT / 'config.json', dict(models=MODELS, seeds=SEEDS, options=OPTIONS,
                                        schema=SCHEMA, order_seed=20261210, thinking=False))


def run(model, report_only=False):
    cards = list(csv.DictReader((ROOT / 'cards.csv').open(encoding='utf-8-sig')))
    config_hash = hashlib.sha256((ROOT / 'config.json').read_bytes() + (ROOT / 'cards.csv').read_bytes()
                                + ''.join(template(m) for m in METHODS).encode()).hexdigest()
    name = model.replace(':', '_')
    logfile = ROOT / (name + '.jsonl')
    completed = set()
    if logfile.exists():
        for line in logfile.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            if r['config_hash'] != config_hash:
                raise ValueError('Configuration changed. Use a new output directory.')
            key = (r['id'], r['method'], r['seed'])
            if key in completed:
                raise ValueError('Duplicate case in journal')
            completed.add(key)
    metadata = ROOT / (name + '_environment.json')
    if not metadata.exists():
        write_json(metadata, dict(time=datetime.now(timezone.utc).isoformat(), python=sys.version,
                                platform=platform.platform(), ollama=request('version'),
                                tags=request('tags'), model=request('show', {'model': model}),
                                config_hash=config_hash))
    cases = [(card, method, seed) for card in cards for method in METHODS for seed in SEEDS]
    if report_only:
        cases = [case for case in cases if case[0]['product_id'] in REPORT_IDS and case[2] in REPORT_SEEDS]
    random.Random(20261210).shuffle(cases)
    with logfile.open('a', encoding='utf-8') as stream:
        for card, method, seed in cases:
            key = (card['product_id'], method, seed)
            if key in completed:
                continue
            prompt = render(method, card)
            body = dict(model=model, stream=False, format=SCHEMA, options=dict(OPTIONS, seed=seed),
                        messages=[dict(role='user', content=prompt)])
            if model.startswith('qwen3'):
                body['think'] = False
            start = time.perf_counter()
            for attempt in range(3):
                try:
                    result = request('chat', body)
                    break
                except HTTPError as exc:
                    if exc.code != 500:
                        raise
                    if attempt == 2:
                        result = dict(done_reason='server_error', message=dict(content=''),
                                      error=exc.read().decode('utf-8', errors='replace'))
                except (URLError, TimeoutError):
                    if attempt == 2:
                        raise
                    time.sleep(2 * (attempt + 1))
            row = dict(id=key[0], method=method, seed=seed, model=model, prompt=prompt,
                       config_hash=config_hash, response=result, seconds=time.perf_counter()-start)
            stream.write(json.dumps(row, ensure_ascii=False) + '\n'); stream.flush()
            completed.add(key)
            if len(completed) % 48 == 0:
                print(model, len(completed), '/', len(cases), flush=True)
    write_json(ROOT / (name + '_loaded.json'), request('ps'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--model', choices=MODELS)
    parser.add_argument('--report-only', action='store_true')
    args = parser.parse_args()
    if args.prepare:
        prepare()
    else:
        for model in ([args.model] if args.model else MODELS):
            run(model, args.report_only)
