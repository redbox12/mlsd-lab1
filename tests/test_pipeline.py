import json
import os
from datetime import datetime, timezone

from src.generate import generate_lines
from src.pipeline import process_lines
from src.run import main

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW_TEXT = "2026-01-01T12:00:00Z"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "data", "sample.jsonl")
CONFIG = os.path.join(ROOT, "configs", "config.json")


def line(event_id, timestamp="2026-01-01T11:00:00Z", user_id=1):
    event = {
        "event_id": event_id,
        "timestamp": timestamp,
        "user_id": user_id,
        "item_id": 2,
        "event_type": "view",
    }
    return json.dumps(event)


def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as file:
        for text in file:
            rows.append(json.loads(text))
    return rows


def test_correct_event_is_accepted():
    accepted, quarantine, report = process_lines([line("a")], NOW)
    assert len(accepted) == 1
    assert accepted[0]["event_id"] == "a"
    assert quarantine == []


def test_sample_from_lab():
    with open(SAMPLE, "r", encoding="utf-8") as file:
        lines = file.readlines()
    accepted, quarantine, report = process_lines(lines, NOW)
    assert report == {
        "processed": 5,
        "accepted": 2,
        "quarantined": 3,
        "rejected_share": 0.6,
        "error_counts": {"schema": 0, "range": 1, "uniqueness": 1, "freshness": 1},
        "error_shares": {
            "schema": 0.0,
            "range": 0.2,
            "uniqueness": 0.2,
            "freshness": 0.2,
        },
    }


def test_duplicate_keeps_one_event():
    lines = [line("a"), line("a"), line("a")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert len(accepted) == 1
    assert len(quarantine) == 2
    assert quarantine[0]["reasons"] == ["uniqueness:duplicate_event_id"]


def test_bad_record_does_not_block_fixed_one():
    # Первая запись с ошибкой, вторая с тем же id исправлена.
    lines = [line("a", user_id=0), line("a")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert len(accepted) == 1
    assert report["error_counts"]["uniqueness"] == 0


def test_invalid_json_does_not_stop_processing():
    lines = ['{"event_id": "x"', line("a")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert len(accepted) == 1
    assert quarantine[0] == {
        "raw": '{"event_id": "x"',
        "reasons": ["schema:invalid_json"],
    }


def test_bad_date_does_not_stop_processing():
    lines = [line("a", timestamp="вчера"), line("b")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert len(accepted) == 1
    assert accepted[0]["event_id"] == "b"
    assert quarantine[0]["reasons"] == ["schema:timestamp_invalid"]


def test_future_event_goes_to_quarantine():
    lines = [line("a", timestamp="2026-01-01T13:00:00Z")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert accepted == []
    assert quarantine[0]["reasons"] == ["freshness:future"]


def test_empty_input():
    accepted, quarantine, report = process_lines([], NOW)
    assert accepted == []
    assert quarantine == []
    assert report["processed"] == 0
    assert report["rejected_share"] == 0.0
    for value in report["error_shares"].values():
        assert value == 0.0


def test_blank_lines_are_skipped():
    accepted, quarantine, report = process_lines(["\n", line("a"), "   "], NOW)
    assert report["processed"] == 1


def test_groups_counted_once_per_record():
    # Две ошибки range и одна schema в одной записи.
    event = {"event_id": "", "user_id": 0, "item_id": 1, "event_type": "view"}
    accepted, quarantine, report = process_lines([json.dumps(event)], NOW)
    assert report["quarantined"] == 1
    assert report["error_counts"]["range"] == 1
    assert report["error_counts"]["schema"] == 1


def test_quarantine_keeps_original_record():
    event = {"event_id": "a", "user_id": 0, "extra": "x"}
    accepted, quarantine, report = process_lines([json.dumps(event)], NOW)
    assert quarantine[0]["event"] == event


def test_accepted_timestamp_normalized_to_utc():
    lines = [line("a", timestamp="2026-01-01T14:00:00+03:00")]
    accepted, quarantine, report = process_lines(lines, NOW)
    assert accepted[0]["timestamp"] == "2026-01-01T11:00:00Z"


def test_hash_dedup_gives_same_result():
    lines = generate_lines(2000, 0.2, 7, NOW)
    result_set = process_lines(lines, NOW, dedup="set")
    result_hash = process_lines(lines, NOW, dedup="hash")
    assert result_set == result_hash


def test_generator_is_reproducible():
    assert generate_lines(100, 0.3, 1, NOW) == generate_lines(100, 0.3, 1, NOW)


def test_full_run_writes_all_outputs(tmp_path, capsys):
    out_dir = str(tmp_path / "reports")
    args = ["--input", SAMPLE, "--output-dir", out_dir]
    code = main(args + ["--config", CONFIG, "--now", NOW_TEXT])
    assert code == 0
    accepted = read_jsonl(os.path.join(out_dir, "accepted.jsonl"))
    quarantine = read_jsonl(os.path.join(out_dir, "quarantine.jsonl"))
    with open(os.path.join(out_dir, "report.json"), "r", encoding="utf-8") as file:
        report = json.load(file)
    assert len(accepted) == 2
    assert len(quarantine) == 3
    assert report["processed"] == 5


def test_rerun_gives_same_files(tmp_path):
    out_dir = str(tmp_path / "reports")
    args = ["--input", SAMPLE, "--output-dir", out_dir]
    args = args + ["--config", CONFIG, "--now", NOW_TEXT]
    main(args)
    first = read_jsonl(os.path.join(out_dir, "accepted.jsonl"))
    main(args)
    second = read_jsonl(os.path.join(out_dir, "accepted.jsonl"))
    assert first == second


def test_write_error_is_reported(tmp_path, capsys):
    # Папку результатов нельзя создать: на её месте лежит файл.
    blocker = tmp_path / "blocker"
    blocker.write_text("not a folder")
    out_dir = str(blocker / "reports")
    args = ["--input", SAMPLE, "--output-dir", out_dir]
    code = main(args + ["--config", CONFIG, "--now", NOW_TEXT])
    captured = capsys.readouterr()
    assert code == 1
    assert "Ошибка записи результата" in captured.err
    assert captured.out == ""
    assert not os.path.exists(os.path.join(out_dir, "report.json"))


def test_missing_input_is_reported(tmp_path, capsys):
    args = ["--input", str(tmp_path / "nope.jsonl")]
    args = args + ["--output-dir", str(tmp_path), "--config", CONFIG]
    code = main(args + ["--now", NOW_TEXT])
    assert code == 2
    assert "Ошибка чтения входа" in capsys.readouterr().err
