import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import time
import tracemalloc

from src import VERSION
from src.config import load_json, max_age_from_config, parse_now
from src.generate import generate_lines, write_lines
from src.pipeline import make_key, process_lines
from src.storage import read_lines

VARIANTS = ["set", "hash"]


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while True:
            chunk = file.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def git_commit():
    # Если проект не в git, вернём None.
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run_once(path, now, max_age, dedup):
    # Меряем чтение файла, проверки и поиск повторов. Запись не входит.
    start = time.perf_counter()
    accepted, quarantine, report = process_lines(read_lines(path), now, max_age, dedup)
    elapsed = time.perf_counter() - start
    return elapsed, report


def seen_memory(path, dedup):
    # Сколько памяти остаётся занято множеством увиденных event_id.
    # Строки создаются внутри замера, как при настоящей обработке:
    # в варианте set они живут в множестве, в варианте hash освобождаются.
    tracemalloc.start()
    seen = set()
    for line in read_lines(path):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and isinstance(record.get("event_id"), str):
            seen.add(make_key(record["event_id"], dedup))
    record = None
    line = None
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"keys": len(seen), "bytes": current}


def measure_variant(path, now, max_age, dedup, warmup_runs, runs):
    for _ in range(warmup_runs):
        run_once(path, now, max_age, dedup)

    times = []
    report = None
    for _ in range(runs):
        elapsed, report = run_once(path, now, max_age, dedup)
        times.append(round(elapsed, 4))

    median = statistics.median(times)
    memory = seen_memory(path, dedup)
    return {
        "runs_sec": times,
        "median_sec": round(median, 4),
        "min_sec": min(times),
        "max_sec": max(times),
        "events_per_sec_median": round(report["processed"] / median),
        "seen_keys": memory["keys"],
        "seen_memory_bytes": memory["bytes"],
        "seen_memory_mb": round(memory["bytes"] / (1024 * 1024), 2),
        "accepted": report["accepted"],
        "quarantined": report["quarantined"],
    }, report


def decide(base, other):
    # Правило выбора записано до запуска, см. README.
    same_result = (
        base["accepted"] == other["accepted"]
        and base["quarantined"] == other["quarantined"]
    )
    memory_gain = 1 - other["seen_memory_bytes"] / base["seen_memory_bytes"]
    speed_change = other["median_sec"] / base["median_sec"] - 1
    if same_result and memory_gain >= 0.2 and speed_change <= 0.05:
        choice = "hash"
    else:
        choice = "set"
    return {
        "same_result": same_result,
        "memory_gain_share": round(memory_gain, 4),
        "median_time_change_share": round(speed_change, 4),
        "choice_by_rule": choice,
    }


def main():
    parser = argparse.ArgumentParser(description="Замер скорости quality gate")
    parser.add_argument("--bench-config", default="configs/benchmark.json")
    parser.add_argument("--config", default="configs/config.json")
    parser.add_argument("--output", default="reports/metrics.json")
    args = parser.parse_args()

    bench = load_json(args.bench_config)
    config = load_json(args.config)
    max_age = max_age_from_config(config)
    now = parse_now(bench["now"])

    # Данные генерируются заново, в архив их не кладём.
    data_path = bench["data_path"]
    os.makedirs(os.path.dirname(data_path), exist_ok=True)
    lines = generate_lines(bench["n_events"], bench["error_share"], bench["seed"], now)
    write_lines(data_path, lines)

    variants = {}
    quality = None
    for dedup in VARIANTS:
        print("Замер варианта: " + dedup)
        result, report = measure_variant(
            data_path, now, max_age, dedup, bench["warmup_runs"], bench["runs"]
        )
        variants[dedup] = result
        if dedup == "set":
            quality = report

    metrics = {
        "code_version": {"version": VERSION, "git_commit": git_commit()},
        "data": {
            "generator": "src/generate.py",
            "n_events": bench["n_events"],
            "error_share_target": bench["error_share"],
            "seed": bench["seed"],
            "now": bench["now"],
            "data_version_sha256": file_sha256(data_path),
        },
        "config": config,
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "method": {
            "measured": "чтение файла, проверки, поиск повторов; без записи",
            "warmup_runs": bench["warmup_runs"],
            "runs": bench["runs"],
            "timer": "time.perf_counter",
            "memory": "tracemalloc, только множество event_id",
        },
        "units": {
            "runs_sec": "секунды",
            "events_per_sec_median": "событий в секунду",
            "seen_memory_bytes": "байты",
        },
        "quality": quality,
        "experiment": {
            "factor": "способ хранения увиденных event_id",
            "baseline": "set: множество строк",
            "variant": "hash: множество хешей строк",
            "hypothesis": "hash снизит память на 20% и больше, скорость не хуже 5%",
            "must_not_degrade": ["accepted", "quarantined", "median_sec"],
            "results": variants,
            "comparison": decide(variants["set"], variants["hash"]),
        },
    }

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as file:
        json.dump(metrics, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(metrics["experiment"]["comparison"], ensure_ascii=False))


if __name__ == "__main__":
    main()
