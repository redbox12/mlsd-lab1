import argparse
import json
import random
from datetime import timedelta

from src.config import parse_now

# Виды ошибок, которые генератор вставляет в данные.
ERROR_KINDS = [
    "duplicate",
    "user_zero",
    "bad_type",
    "too_old",
    "future",
    "missing_timestamp",
    "bad_date",
    "invalid_json",
]
EVENT_TYPES = ["view", "click", "purchase"]


def format_time(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_lines(n_events, error_share, seed, now):
    """Строки JSONL. Одинаковые параметры дают одинаковый результат."""
    rng = random.Random(seed)
    lines = []
    used_ids = []

    for index in range(n_events):
        # Корректное событие в пределах последних 23 часов.
        seconds_ago = rng.randint(0, 23 * 3600)
        event = {
            "event_id": "evt-" + str(index).zfill(8),
            "timestamp": format_time(now - timedelta(seconds=seconds_ago)),
            "user_id": rng.randint(1, 100000),
            "item_id": rng.randint(1, 50000),
            "event_type": rng.choice(EVENT_TYPES),
        }

        if rng.random() < error_share:
            kind = rng.choice(ERROR_KINDS)
            if kind == "duplicate" and len(used_ids) > 0:
                event["event_id"] = rng.choice(used_ids)
            elif kind == "user_zero":
                event["user_id"] = 0
            elif kind == "bad_type":
                event["event_type"] = "like"
            elif kind == "too_old":
                event["timestamp"] = format_time(now - timedelta(days=3))
            elif kind == "future":
                event["timestamp"] = format_time(now + timedelta(hours=1))
            elif kind == "missing_timestamp":
                del event["timestamp"]
            elif kind == "bad_date":
                event["timestamp"] = "вчера"
            elif kind == "invalid_json":
                lines.append('{"event_id": "broken-' + str(index) + '"')
                continue

        used_ids.append(event["event_id"])
        lines.append(json.dumps(event, ensure_ascii=False))

    return lines


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as file:
        for line in lines:
            file.write(line + "\n")


def main():
    parser = argparse.ArgumentParser(description="Генератор тестовых событий")
    parser.add_argument("--output", required=True)
    parser.add_argument("--n-events", type=int, default=1000)
    parser.add_argument("--error-share", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--now", default="2026-01-01T12:00:00Z")
    args = parser.parse_args()

    now = parse_now(args.now)
    lines = generate_lines(args.n_events, args.error_share, args.seed, now)
    write_lines(args.output, lines)
    print("Записано строк: " + str(len(lines)))


if __name__ == "__main__":
    main()
