import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.generate_fixture import SCENARIOS, build_fixture, fixture_target, write_fixture
from benchmarks.workspace_seed import seed_export_into_workspace


DEFAULT_RESULTS_DIR = ROOT / "benchmarks" / "results"


def _python_executable():
    candidate = ROOT / ".venv" / "Scripts" / "python.exe"
    if candidate.is_file():
        return candidate
    return Path(sys.executable)


def _run_command(command, timeout=180):
    subprocess.run(
        [str(part) for part in command],
        cwd=str(ROOT),
        check=True,
        timeout=timeout,
    )


def _load_metrics(path):
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("error"):
        raise RuntimeError(data["error"])
    return data


def _prepare_run_workspace(fixture_file, run_root, prefix):
    app_dir = run_root / f"{prefix}_app"
    workspace_dir = run_root / f"{prefix}_workspace"
    backup_dir = run_root / f"{prefix}_backups"
    app_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    seed_export_into_workspace(fixture_file, workspace_dir)
    return {
        "app_dir": app_dir,
        "workspace_dir": workspace_dir,
        "backup_dir": backup_dir,
    }


def _run_python_benchmark(layout, output_path, target):
    _run_command(
        [
            _python_executable(),
            ROOT / "main.py",
            "--app-dir",
            layout["app_dir"],
            "--data-dir",
            layout["workspace_dir"],
            "--backup-dir",
            layout["backup_dir"],
            "--benchmark-category",
            target["category"],
            "--benchmark-board",
            target["board_name"],
            "--benchmark-out",
            output_path,
        ],
        timeout=300,
    )
    return _load_metrics(output_path)


def _collect_runs(iterations, fixture_file, target):
    results = {"python": []}
    with tempfile.TemporaryDirectory(prefix="kanbanpms_python_warmup_") as warmup_dir:
        warmup_root = Path(warmup_dir)
        _run_python_benchmark(
            _prepare_run_workspace(fixture_file, warmup_root, "python"),
            warmup_root / "python_warmup.json",
            target,
        )
    for run_index in range(iterations):
        with tempfile.TemporaryDirectory(prefix=f"kanbanpms_python_{run_index}_") as temp_dir:
            run_root = Path(temp_dir)
            metrics = _run_python_benchmark(
                _prepare_run_workspace(fixture_file, run_root, "python"),
                run_root / f"python_{run_index}.json",
                target,
            )
            metrics["run_index"] = run_index
            results["python"].append(metrics)
    return results


def _median_metric(records, key):
    return statistics.median(item[key] for item in records)


def _median_optional_metric(records, key):
    values = [item[key] for item in records if item.get(key) is not None]
    if not values:
        return None
    return statistics.median(values)


def _write_reports(results_dir, summary):
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "latest.json"
    md_path = results_dir / "latest.md"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    markdown = "\n".join(
        [
            "# KanbanPMS Benchmark",
            "",
            f"- Scenario: `{summary['scenario']}`",
            f"- Iterations: `{summary['iterations']}` measured + 1 warm-up",
            f"- Target category: `{summary['target']['category']}`",
            f"- Target board: `{summary['target']['board_name']}`",
            "",
            "| Metric | PyQt Median (ms) |",
            "| --- | ---: |",
            f"| workspace_load_ms | {summary['medians']['python']['workspace_load_ms']} |",
            f"| window_shown_ms | {summary['medians']['python']['window_shown_ms']} |",
            f"| board_ready_ms | {summary['medians']['python']['board_ready_ms']} |",
            "",
            f"- Loaded categories: `{summary['medians']['python']['loaded_category_count']}`",
            f"- Loaded boards: `{summary['medians']['python']['loaded_board_count']}`",
        ]
    )
    with md_path.open("w", encoding="utf-8") as handle:
        handle.write(markdown)
    return json_path, md_path


def run(iterations=5, scenario="large_board", results_dir=DEFAULT_RESULTS_DIR):
    fixture_dir = ROOT / "benchmarks" / "fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    fixture_file = fixture_dir / f"{scenario}.json"
    write_fixture(fixture_file, scenario=scenario)
    target = fixture_target(build_fixture(scenario=scenario))
    results = _collect_runs(iterations=iterations, fixture_file=fixture_file, target=target)
    summary = {
        "scenario": scenario,
        "iterations": iterations,
        "fixture_file": str(fixture_file),
        "target": target,
        "runs": results,
        "medians": {
            "python": {
                "workspace_load_ms": _median_optional_metric(results["python"], "workspace_load_ms"),
                "window_shown_ms": _median_metric(results["python"], "window_shown_ms"),
                "board_ready_ms": _median_metric(results["python"], "board_ready_ms"),
                "loaded_category_count": _median_metric(results["python"], "loaded_category_count"),
                "loaded_board_count": _median_metric(results["python"], "loaded_board_count"),
            },
        },
    }
    json_path, md_path = _write_reports(Path(results_dir), summary)
    return summary, json_path, md_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run KanbanPMS PyQt benchmark")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--scenario", choices=SCENARIOS, default="large_board")
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS_DIR))
    args = parser.parse_args(argv)
    summary, json_path, md_path = run(
        iterations=max(1, int(args.iterations)),
        scenario=args.scenario,
        results_dir=Path(args.results_dir),
    )
    print(
        json.dumps(
            {
                "json": str(json_path),
                "markdown": str(md_path),
                "summary": summary["medians"]["python"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
