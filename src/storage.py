import json
import os


class OutputError(Exception):
    """Не удалось записать результат обработки."""


def read_lines(path):
    with open(path, "r", encoding="utf-8") as file:
        for line in file:
            yield line


def write_atomic(path, text):
    # Пишем во временный файл и подменяем им старый.
    # Так при сбое не остаётся наполовину записанного файла.
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(tmp_path, path)


def to_jsonl(rows):
    parts = []
    for row in rows:
        parts.append(json.dumps(row, ensure_ascii=False) + "\n")
    return "".join(parts)


def write_outputs(out_dir, accepted, quarantine, report):
    """Пишет accepted.jsonl, quarantine.jsonl и report.json.

    Отчёт пишется последним: если он есть, значит запись прошла целиком.
    """
    report_path = os.path.join(out_dir, "report.json")
    try:
        os.makedirs(out_dir, exist_ok=True)
        # Старый отчёт удаляем, чтобы при сбое не остался прошлый успешный.
        if os.path.exists(report_path):
            os.remove(report_path)
        write_atomic(os.path.join(out_dir, "accepted.jsonl"), to_jsonl(accepted))
        write_atomic(os.path.join(out_dir, "quarantine.jsonl"), to_jsonl(quarantine))
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        write_atomic(report_path, text)
    except OSError as error:
        raise OutputError(str(error)) from error
