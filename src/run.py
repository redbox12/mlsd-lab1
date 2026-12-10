import argparse
import json
import sys
from datetime import datetime, timezone

from src.config import load_json, max_age_from_config, parse_now
from src.pipeline import process_lines
from src.storage import OutputError, read_lines, write_outputs


def build_parser():
    parser = argparse.ArgumentParser(description="Quality gate для событий JSONL")
    parser.add_argument("--input", required=True, help="входной файл JSONL")
    parser.add_argument("--output-dir", default="reports", help="папка результатов")
    parser.add_argument("--config", default="configs/config.json")
    parser.add_argument("--now", default=None, help="текущее время, ISO 8601")
    parser.add_argument("--dedup", default="set", choices=["set", "hash"])
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    try:
        config = load_json(args.config)
        max_age = max_age_from_config(config)
        if args.now is None:
            now = datetime.now(timezone.utc)
        else:
            now = parse_now(args.now)
    except (OSError, ValueError, KeyError) as error:
        print("Ошибка конфигурации: " + str(error), file=sys.stderr)
        return 2

    try:
        lines = read_lines(args.input)
        accepted, quarantine, report = process_lines(lines, now, max_age, args.dedup)
    except OSError as error:
        print("Ошибка чтения входа: " + str(error), file=sys.stderr)
        return 2

    try:
        write_outputs(args.output_dir, accepted, quarantine, report)
    except OutputError as error:
        print("Ошибка записи результата: " + str(error), file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
