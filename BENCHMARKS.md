# UI startup measurements — 2026-11-29

Baseline ffdaf87 versus the UI redesign working tree; Ubuntu 26.04, CPython
3.11.14, PyQt5 5.15.11 / Qt 5.15.19. Shared 16-CPU host, approximately 21 GiB
available memory at setup. Three serial samples plus one warm-up per source.
No measured runs overlap task-owned captures or builds. The initial overlapping
exploratory run was discarded. No performance improvement is claimed.

Command, from each source root, using the same project interpreter:

```bash
QT_QPA_PLATFORM=offscreen /home/d3v/Workspace/30-Devel/KanbanPMS/.venv/bin/python benchmarks/run_benchmarks.py --scenario large_board --iterations 3 --results-dir /tmp/kanban-results
```

| Metric (ms) | Baseline median (range) | Redesign median (range) |
| --- | --- | --- |
| window_shown_ms | 50 (50–52) | 56 (55–57) |
| workspace_load_ms | 112 (112–113) | 118 (118–119) |
| board_ready_ms | 3707 (3704–3712) | 3723 (3686–3729) |

Raw runs: [baseline](docs/ui-review/baseline-benchmark.json),
[redesign](docs/ui-review/revamp-benchmark.json). Results cover synthetic startup
and hydration, including scheduling delays, not scrolling/frame-time performance.
The small sample and shared machine do not establish statistical equivalence.

## Detail + Compact Stack — 2026-11-29

Compared `adc1554` and the integrated stack with the same offscreen interpreter,
`large_board` fixture, and command above. Each source used one warm-up and
three serial measured runs. The integrated run used Classic GTK on a fresh
profile. These samples cover startup with existing board hydration scheduling.

| Metric (ms) | Baseline median (range) | Stack median (range) |
| --- | --- | --- |
| window_shown_ms | 55 (54–57) | 51 (51–52) |
| workspace_load_ms | 116 (111–117) | 118 (105–121) |
| board_ready_ms | 3803 (3763–3863) | 3860 (3837–3962) |

Raw runs: [baseline](docs/ui-review/detail-compact/baseline-benchmark.json),
[stack](docs/ui-review/detail-compact/stack-benchmark.json).
