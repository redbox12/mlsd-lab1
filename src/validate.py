from datetime import datetime, timedelta, timezone

from src.contract import ALLOWED_EVENT_TYPES, REQUIRED_FIELDS, Event

DEFAULT_MAX_AGE = timedelta(hours=24)


def parse_timestamp(value):
    # Строка ISO 8601 в datetime. При ошибке возвращает None.
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z") or text.endswith("z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def has_value(event, name):
    if name not in event:
        return False
    if event[name] is None:
        return False
    return True


def is_int(value):
    # bool в Python тоже int, его не принимаем.
    if isinstance(value, bool):
        return False
    return isinstance(value, int)


def validate_event(event, now, max_age=DEFAULT_MAX_AGE):
    """Проверяет одно событие. Пустой список значит, что ошибок нет."""
    if now.tzinfo is None:
        raise ValueError("now должен быть с часовым поясом")

    errors = []
    if not isinstance(event, dict):
        errors.append("schema:not_object")
        return errors

    # Структура: обязательные поля.
    for name in REQUIRED_FIELDS:
        if not has_value(event, name):
            errors.append("schema:" + name + "_missing")

    # event_id: непустая строка.
    if has_value(event, "event_id"):
        value = event["event_id"]
        if not isinstance(value, str):
            errors.append("schema:event_id_type")
        elif value.strip() == "":
            errors.append("range:event_id_empty")

    # user_id и item_id: положительные целые.
    for name in ["user_id", "item_id"]:
        if has_value(event, name):
            value = event[name]
            if not is_int(value):
                errors.append("schema:" + name + "_type")
            elif value <= 0:
                errors.append("range:" + name)

    # event_type: одно из разрешённых значений.
    if has_value(event, "event_type"):
        value = event["event_type"]
        if not isinstance(value, str):
            errors.append("schema:event_type_type")
        elif value not in ALLOWED_EVENT_TYPES:
            errors.append("range:event_type")

    # timestamp: дата с часовым поясом, не из будущего и не старше max_age.
    if has_value(event, "timestamp"):
        moment = parse_timestamp(event["timestamp"])
        if moment is None:
            errors.append("schema:timestamp_invalid")
        elif moment.tzinfo is None or moment.utcoffset() is None:
            errors.append("schema:timestamp_no_timezone")
        elif moment > now:
            errors.append("freshness:future")
        elif moment < now - max_age:
            errors.append("freshness:too_old")

    return errors


def to_event(record):
    # Вызывать только для записи, которая прошла validate_event.
    moment = parse_timestamp(record["timestamp"]).astimezone(timezone.utc)
    return Event(
        event_id=record["event_id"],
        timestamp=moment,
        user_id=record["user_id"],
        item_id=record["item_id"],
        event_type=record["event_type"],
    )
