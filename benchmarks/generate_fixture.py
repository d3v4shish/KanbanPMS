import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import SCHEMA_VERSION


FIXTURE_CATEGORY = "Benchmark"
FIXTURE_PRIMARY_BOARD = "Benchmark Large Board"
SCENARIOS = ["smoke", "large_board", "many_files_2000", "many_files_5000"]


def _fixed_now():
    return datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def _iso_at(offset_minutes=0):
    return (_fixed_now() + timedelta(minutes=offset_minutes)).isoformat(timespec="seconds")


def _make_task(column_index, task_index):
    priority_cycle = ["", "low", "medium", "high"]
    priority = priority_cycle[(column_index + task_index) % len(priority_cycle)]
    return {
        "task_id": f"task-benchmark-{column_index:02d}-{task_index:04d}",
        "text": (
            f"Task {task_index + 1} for column {column_index + 1}\n\n"
            f"- workload: {(task_index % 7) + 1}\n"
            f"- owner: bench-{column_index % 4}\n"
            f"- notes: validate PyQt workspace loading against representative boards."
        ),
        "tags": [f"col-{column_index + 1}", f"group-{task_index % 5}"],
        "priority": priority,
        "due": (_fixed_now().date() + timedelta(days=(task_index % 12))).isoformat(),
        "archived": False,
        "created_at": _iso_at(column_index + task_index),
        "updated_at": _iso_at(column_index + task_index + 1),
        "position": task_index,
    }


def _make_column(column_index, task_count):
    return {
        "column_id": f"column-benchmark-{column_index:02d}",
        "column_name": f"Column {column_index + 1}",
        "position": column_index,
        "column_type": "",
        "accent_color": ["#5b8fd6", "#63a06d", "#d7864e", "#946dd2"][column_index % 4],
        "tasks": [_make_task(column_index, task_index) for task_index in range(task_count)],
    }


def _make_board(board_id, name, index, column_count, task_count):
    return {
        "schema_version": SCHEMA_VERSION,
        "index": index,
        "board_id": board_id,
        "board_name": name,
        "archived": False,
        "archived_at": "",
        "archived_from_category": "",
        "pinned": index == 0,
        "column_type_catalog_overrides": {},
        "columns": [_make_column(column_index, task_count) for column_index in range(column_count)],
    }


def _single_category_fixture(scenario):
    if scenario == "smoke":
        column_count = 4
        primary_task_count = 12
        secondary_task_count = 5
    else:
        column_count = 8
        primary_task_count = 120
        secondary_task_count = 32
    boards = [
        _make_board(
            board_id="board-benchmark-primary",
            name=FIXTURE_PRIMARY_BOARD,
            index=0,
            column_count=column_count,
            task_count=primary_task_count,
        ),
        _make_board(
            board_id="board-benchmark-secondary",
            name="Benchmark Secondary Board",
            index=1,
            column_count=max(4, column_count // 2),
            task_count=secondary_task_count,
        ),
    ]
    return {
        "fixture_kind": "category_export",
        "scenario": scenario,
        "schema_version": SCHEMA_VERSION,
        "category": FIXTURE_CATEGORY,
        "benchmark_target": {
            "category": FIXTURE_CATEGORY,
            "board_name": FIXTURE_PRIMARY_BOARD,
        },
        "exported_at": _fixed_now().isoformat(timespec="seconds"),
        "boards": boards,
    }


def _many_files_fixture(scenario):
    if scenario == "many_files_2000":
        category_count = 10
        boards_per_category = 200
        column_count = 4
        task_count = 6
    else:
        category_count = 10
        boards_per_category = 500
        column_count = 2
        task_count = 2

    categories = []
    for category_index in range(category_count):
        category_name = f"Load Category {category_index + 1:02d}"
        boards = []
        for board_index in range(boards_per_category):
            board_name = f"Load Board {category_index + 1:02d}-{board_index + 1:04d}"
            board_id = f"board-load-{category_index + 1:02d}-{board_index + 1:04d}"
            boards.append(
                _make_board(
                    board_id=board_id,
                    name=board_name,
                    index=board_index,
                    column_count=column_count,
                    task_count=task_count,
                )
            )
        categories.append({"name": category_name, "boards": boards})

    return {
        "fixture_kind": "workspace",
        "scenario": scenario,
        "schema_version": SCHEMA_VERSION,
        "benchmark_target": {
            "category": categories[0]["name"],
            "board_name": categories[0]["boards"][0]["board_name"],
        },
        "exported_at": _fixed_now().isoformat(timespec="seconds"),
        "categories": categories,
    }


def build_fixture(scenario="large_board"):
    scenario = str(scenario or "large_board").strip().lower()
    if scenario in ("smoke", "large_board"):
        return _single_category_fixture(scenario)
    if scenario in ("many_files_2000", "many_files_5000"):
        return _many_files_fixture(scenario)
    raise ValueError(f"Unsupported scenario: {scenario}")


def fixture_target(fixture):
    target = dict(fixture.get("benchmark_target") or {})
    return {
        "category": str(target.get("category") or FIXTURE_CATEGORY).strip() or FIXTURE_CATEGORY,
        "board_name": str(target.get("board_name") or FIXTURE_PRIMARY_BOARD).strip()
        or FIXTURE_PRIMARY_BOARD,
    }


def write_fixture(output_path, scenario="large_board"):
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(build_fixture(scenario=scenario), handle, ensure_ascii=False, indent=2)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a deterministic benchmark fixture export.")
    parser.add_argument("--output", required=True, help="Target JSON path")
    parser.add_argument("--scenario", default="large_board", choices=SCENARIOS)
    args = parser.parse_args(argv)
    path = write_fixture(args.output, scenario=args.scenario)
    print(path)


if __name__ == "__main__":
    main()
