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


def _rust_binary_path():
    return ROOT / "rust_kanban_pms_egui" / "target" / "release" / "kanbanpms_egui.exe"


def _run_command(command, timeout=180):
    subprocess.run(
        [str(part) for part in command],
        cwd=str(ROOT),
        check=True,
        timeout=timeout,
    )


def _build_rust_release():
    _run_command(
        [
            "cargo",
            "build",
            "--release",
            "--offline",
            "--manifest-path",
            ROOT / "rust_kanban_pms_egui" / "Cargo.toml",
        ],
        timeout=900,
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


def _run_rust_benchmark(layout, output_path, target):
    binary = _rust_binary_path()
    if not binary.is_file():
        raise FileNotFoundError(binary)
    _run_command(
        [
            binary,
            "--app-dir",
            layout["app_dir"],
            "--workspace",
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
    results = {"python": [], "rust": []}
    for label, runner in (("python", _run_python_benchmark), ("rust", _run_rust_benchmark)):
        with tempfile.TemporaryDirectory(prefix=f"kanbanpms_{label}_warmup_") as warmup_dir:
            warmup_root = Path(warmup_dir)
            runner(
                _prepare_run_workspace(fixture_file, warmup_root, label),
                warmup_root / f"{label}_warmup.json",
                target,
            )
        for run_index in range(iterations):
            with tempfile.TemporaryDirectory(prefix=f"kanbanpms_{label}_{run_index}_") as temp_dir:
                run_root = Path(temp_dir)
                metrics = runner(
                    _prepare_run_workspace(fixture_file, run_root, label),
                    run_root / f"{label}_{run_index}.json",
                    target,
                )
                metrics["run_index"] = run_index
                results[label].append(metrics)
    return results


def _run_rust_stability(fixture_file, target, runs):
    if runs <= 0:
        return {"runs": 0, "successes": 0, "failures": []}
    results = {"runs": runs, "successes": 0, "failures": []}
    for run_index in range(runs):
        with tempfile.TemporaryDirectory(prefix=f"kanbanpms_rust_stability_{run_index}_") as temp_dir:
            run_root = Path(temp_dir)
            output_path = run_root / f"rust_stability_{run_index}.json"
            try:
                metrics = _run_rust_benchmark(
                    _prepare_run_workspace(fixture_file, run_root, "rust_stability"),
                    output_path,
                    target,
                )
                results["successes"] += 1
                results.setdefault("window_shown_ms", []).append(metrics["window_shown_ms"])
                results.setdefault("board_ready_ms", []).append(metrics["board_ready_ms"])
                results.setdefault("workspace_load_ms", []).append(
                    metrics.get("workspace_load_ms")
                    or metrics.get("profile", {}).get("workspace_load_ms")
                    or 0
                )
            except Exception as exc:
                results["failures"].append({"run_index": run_index, "error": str(exc)})
    if results.get("window_shown_ms"):
        results["window_shown_median_ms"] = statistics.median(results["window_shown_ms"])
        results["board_ready_median_ms"] = statistics.median(results["board_ready_ms"])
        results["workspace_load_median_ms"] = statistics.median(results["workspace_load_ms"])
    return results


def _median_metric(records, key):
    return statistics.median(item[key] for item in records)


def _median_optional_metric(records, key):
    values = [item[key] for item in records if item.get(key) is not None]
    if not values:
        return None
    return statistics.median(values)


def _improvement(py_value, rust_value):
    if py_value is None or rust_value is None or py_value <= 0:
        return 0.0
    return round(((py_value - rust_value) / py_value) * 100.0, 2)


def _scenario_stability_runs(scenario):
    if scenario == "many_files_2000":
        return 25
    if scenario == "many_files_5000":
        return 10
    return 0


def _write_reports(results_dir, summary):
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "latest.json"
    md_path = results_dir / "latest.md"
    stability_path = results_dir / "stability.json"
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    with stability_path.open("w", encoding="utf-8") as handle:
        json.dump(summary.get("stability", {}), handle, ensure_ascii=False, indent=2)
    markdown = "\n".join(
        [
            "# KanbanPMS Benchmark",
            "",
            f"- Scenario: `{summary['scenario']}`",
            f"- Iterations: `{summary['iterations']}` measured + 1 warm-up",
            f"- Target category: `{summary['target']['category']}`",
            f"- Target board: `{summary['target']['board_name']}`",
            "",
            "| Metric | Python Median (ms) | Rust Median (ms) | Improvement |",
            "| --- | ---: | ---: | ---: |",
            (
                f"| workspace_load_ms | {summary['medians']['python']['workspace_load_ms']} | "
                f"{summary['medians']['rust']['workspace_load_ms']} | "
                f"{summary['improvement_pct']['workspace_load_ms']}% |"
            ),
            (
                f"| window_shown_ms | {summary['medians']['python']['window_shown_ms']} | "
                f"{summary['medians']['rust']['window_shown_ms']} | "
                f"{summary['improvement_pct']['window_shown_ms']}% |"
            ),
            (
                f"| board_ready_ms | {summary['medians']['python']['board_ready_ms']} | "
                f"{summary['medians']['rust']['board_ready_ms']} | "
                f"{summary['improvement_pct']['board_ready_ms']}% |"
            ),
            "",
            f"- Loaded categories: Python `{summary['medians']['python']['loaded_category_count']}`, Rust `{summary['medians']['rust']['loaded_category_count']}`",
            f"- Loaded boards: Python `{summary['medians']['python']['loaded_board_count']}`, Rust `{summary['medians']['rust']['loaded_board_count']}`",
            "",
            f"- Rust stability runs: `{summary['stability']['runs']}`",
            f"- Rust stability successes: `{summary['stability']['successes']}`",
            f"- Rust stability failures: `{len(summary['stability'].get('failures', []))}`",
        ]
    )
    with md_path.open("w", encoding="utf-8") as handle:
        handle.write(markdown)
    return json_path, md_path, stability_path


def run(iterations=5, scenario="large_board", results_dir=DEFAULT_RESULTS_DIR, stability_runs=None):
    _build_rust_release()
    fixture_dir = ROOT / "benchmarks" / "fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    fixture_file = fixture_dir / f"{scenario}.json"
    write_fixture(fixture_file, scenario=scenario)
    target = fixture_target(build_fixture(scenario=scenario))
    results = _collect_runs(iterations=iterations, fixture_file=fixture_file, target=target)
    stability = _run_rust_stability(
        fixture_file=fixture_file,
        target=target,
        runs=_scenario_stability_runs(scenario) if stability_runs is None else max(0, int(stability_runs)),
    )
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
            "rust": {
                "workspace_load_ms": _median_optional_metric(results["rust"], "workspace_load_ms"),
                "window_shown_ms": _median_metric(results["rust"], "window_shown_ms"),
                "board_ready_ms": _median_metric(results["rust"], "board_ready_ms"),
                "loaded_category_count": _median_metric(results["rust"], "loaded_category_count"),
                "loaded_board_count": _median_metric(results["rust"], "loaded_board_count"),
            },
        },
        "stability": stability,
    }
    summary["improvement_pct"] = {
        "workspace_load_ms": _improvement(
            summary["medians"]["python"]["workspace_load_ms"],
            summary["medians"]["rust"]["workspace_load_ms"],
        ),
        "window_shown_ms": _improvement(
            summary["medians"]["python"]["window_shown_ms"],
            summary["medians"]["rust"]["window_shown_ms"],
        ),
        "board_ready_ms": _improvement(
            summary["medians"]["python"]["board_ready_ms"],
            summary["medians"]["rust"]["board_ready_ms"],
        ),
    }
    json_path, md_path, stability_path = _write_reports(Path(results_dir), summary)
    return summary, json_path, md_path, stability_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run Python vs Rust benchmark comparison")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--scenario", choices=SCENARIOS, default="large_board")
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS_DIR))
    parser.add_argument("--stability-runs", type=int)
    args = parser.parse_args(argv)
    summary, json_path, md_path, stability_path = run(
        iterations=max(1, int(args.iterations)),
        scenario=args.scenario,
        results_dir=Path(args.results_dir),
        stability_runs=args.stability_runs,
    )
    print(
        json.dumps(
            {
                "json": str(json_path),
                "markdown": str(md_path),
                "stability": str(stability_path),
                "summary": summary["improvement_pct"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
