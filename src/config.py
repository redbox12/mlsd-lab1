import json
from datetime import timedelta

from src.validate import parse_timestamp


def load_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def max_age_from_config(config):
    hours = config["max_age_hours"]
    if hours <= 0:
        raise ValueError("max_age_hours должен быть больше нуля")
    return timedelta(hours=hours)


def parse_now(text):
    moment = parse_timestamp(text)
    if moment is None or moment.tzinfo is None:
        raise ValueError("now нужно задать в ISO 8601 с часовым поясом: " + text)
    return moment
