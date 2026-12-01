"""Run or resume the controlled, structured-output benchmark on local Ollama."""
import json
from datetime import datetime, timezone
from pathlib import Path

from src.run_experiments import ROOT, PROMPT_FILES, _post_json
from src.analysis import load_products
from src.prompting import load_prompt, render_prompt

LOG = ROOT / "results" / "structured_qwen.jsonl"
SCHEMA = {
    "type": "object",
    "properties": {
        "discount_pct": {"type": "integer"},
        "new_price": {"type": "number"},
        "unit_profit_before_other_costs": {"type": "number"},
        "reasoning_summary": {"type": "string"},
    },
    "required": ["discount_pct", "new_price", "unit_profit_before_other_costs", "reasoning_summary"],
}


def main():
    done = set()
    if LOG.exists():
        for line in LOG.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            done.add((record["product_id"], record["approach"]))
    with LOG.open("a", encoding="utf-8") as stream:
        for product in load_products(ROOT / "data/slow_moving.csv"):
            for approach, path in PROMPT_FILES.items():
                if (product.product_id, approach) in done:
                    continue
                prompt = render_prompt(load_prompt(path), vars(product))
                body = dict(model="qwen3:4b", stream=False, think=False, format=SCHEMA,
                            messages=[dict(role="user", content=prompt)],
                            options=dict(temperature=0, seed=42, num_predict=512))
                payload = _post_json("http://127.0.0.1:11434/api/chat", body, "", 300)
                record = dict(product_id=product.product_id, approach=approach, model=payload["model"],
                              timestamp_utc=datetime.now(timezone.utc).isoformat(),
                              finish=payload.get("done_reason"), raw_response=payload["message"]["content"])
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                stream.flush()
                print(product.product_id, approach, flush=True)


if __name__ == "__main__":
    main()
