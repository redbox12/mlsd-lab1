from datetime import datetime, timedelta, timezone

import pytest

from src.validate import validate_event

# Время в тестах всегда фиксировано.
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def make_event():
    return {
        "event_id": "evt-001",
        "timestamp": "2026-01-01T11:55:00Z",
        "user_id": 17,
        "item_id": 42,
        "event_type": "click",
    }


def test_valid_event_has_no_errors():
    assert validate_event(make_event(), NOW) == []


def test_missing_field_is_named():
    event = make_event()
    del event["timestamp"]
    assert validate_event(event, NOW) == ["schema:timestamp_missing"]


def test_null_field_counts_as_missing():
    event = make_event()
    event["user_id"] = None
    assert validate_event(event, NOW) == ["schema:user_id_missing"]


def test_unparseable_date():
    event = make_event()
    event["timestamp"] = "вчера"
    assert validate_event(event, NOW) == ["schema:timestamp_invalid"]


def test_date_without_timezone():
    event = make_event()
    event["timestamp"] = "2026-01-01T11:55:00"
    assert validate_event(event, NOW) == ["schema:timestamp_no_timezone"]


def test_other_timezone_is_accepted():
    event = make_event()
    event["timestamp"] = "2026-01-01T14:55:00+03:00"
    assert validate_event(event, NOW) == []


def test_user_id_zero_is_range_error():
    event = make_event()
    event["user_id"] = 0
    assert validate_event(event, NOW) == ["range:user_id"]


def test_wrong_types():
    event = make_event()
    event["user_id"] = True
    event["item_id"] = "42"
    event["event_id"] = 1
    errors = validate_event(event, NOW)
    assert "schema:user_id_type" in errors
    assert "schema:item_id_type" in errors
    assert "schema:event_id_type" in errors


def test_unknown_event_type():
    event = make_event()
    event["event_type"] = "like"
    assert validate_event(event, NOW) == ["range:event_type"]


def test_empty_event_id():
    event = make_event()
    event["event_id"] = "  "
    assert validate_event(event, NOW) == ["range:event_id_empty"]


def test_event_from_future():
    event = make_event()
    event["timestamp"] = "2026-01-01T12:00:01Z"
    assert validate_event(event, NOW) == ["freshness:future"]


def test_event_exactly_now_passes():
    event = make_event()
    event["timestamp"] = "2026-01-01T12:00:00Z"
    assert validate_event(event, NOW) == []


def test_event_on_age_border_passes():
    event = make_event()
    event["timestamp"] = "2025-12-31T12:00:00Z"
    assert validate_event(event, NOW) == []


def test_event_just_older_than_border_fails():
    event = make_event()
    event["timestamp"] = "2025-12-31T11:59:59.999999Z"
    assert validate_event(event, NOW) == ["freshness:too_old"]


def test_custom_max_age():
    event = make_event()
    event["timestamp"] = "2026-01-01T10:00:00Z"
    errors = validate_event(event, NOW, timedelta(hours=1))
    assert errors == ["freshness:too_old"]


def test_several_errors_in_one_event():
    event = {"event_id": "evt-003", "user_id": 0}
    errors = validate_event(event, NOW)
    assert "schema:timestamp_missing" in errors
    assert "range:user_id" in errors


def test_not_object():
    assert validate_event([1, 2, 3], NOW) == ["schema:not_object"]


def test_naive_now_is_rejected():
    with pytest.raises(ValueError):
        validate_event(make_event(), datetime(2026, 1, 1, 12, 0, 0))
