import json

from src.contract import GROUPS
from src.validate import DEFAULT_MAX_AGE, to_event, validate_event

DUPLICATE_REASON = "uniqueness:duplicate_event_id"


def make_key(event_id, dedup):
    # set: храним сами строки. hash: храним 64-битный хеш строки.
    if dedup == "set":
        return event_id
    if dedup == "hash":
        return hash(event_id)
    raise ValueError("неизвестный способ поиска повторов: " + str(dedup))


def reason_group(reason):
    return reason.split(":")[0]


def process_lines(lines, now, max_age=DEFAULT_MAX_AGE, dedup="set"):
    """Проверяет набор строк JSONL. Возвращает accepted, quarantine, report."""
    accepted = []
    quarantine = []
    error_counts = {}
    for group in GROUPS:
        error_counts[group] = 0

    # Память о повторах живёт только внутри одного запуска.
    seen = set()
    processed = 0

    for line in lines:
        text = line.strip()
        # Пустые строки не считаем записями.
        if text == "":
            continue
        processed = processed + 1

        try:
            record = json.loads(text)
        except json.JSONDecodeError:
            quarantine.append({"raw": text, "reasons": ["schema:invalid_json"]})
            error_counts["schema"] = error_counts["schema"] + 1
            continue

        reasons = validate_event(record, now, max_age)

        # Повтор ищем только среди корректных событий.
        if len(reasons) == 0:
            key = make_key(record["event_id"], dedup)
            if key in seen:
                reasons.append(DUPLICATE_REASON)
            else:
                seen.add(key)
                accepted.append(to_event(record).to_dict())
                continue

        quarantine.append({"event": record, "reasons": reasons})

        # Каждую группу считаем один раз на запись.
        counted = []
        for reason in reasons:
            group = reason_group(reason)
            if group not in counted:
                counted.append(group)
                error_counts[group] = error_counts[group] + 1

    report = build_report(processed, len(accepted), len(quarantine), error_counts)
    return accepted, quarantine, report


def share(part, total):
    if total == 0:
        return 0.0
    return round(part / total, 4)


def build_report(processed, accepted, quarantined, error_counts):
    # Доли считаются от всех входных записей.
    error_shares = {}
    for group in GROUPS:
        error_shares[group] = share(error_counts[group], processed)
    return {
        "processed": processed,
        "accepted": accepted,
        "quarantined": quarantined,
        "rejected_share": share(quarantined, processed),
        "error_counts": error_counts,
        "error_shares": error_shares,
    }
