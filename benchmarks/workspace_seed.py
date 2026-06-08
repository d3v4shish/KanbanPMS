import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import Saver, createDirectoryIfNotExists, import_category


def _read_fixture(export_file):
    with open(export_file, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _category_from_export(raw):
    category = str(raw.get("category", "") or "").strip()
    return category or "Benchmark"


def _write_boards_to_category(workspace_path, category, boards):
    category_dir = os.path.join(workspace_path, category)
    createDirectoryIfNotExists(category_dir)
    board_names = []
    for index, payload in enumerate(boards):
        payload = dict(payload)
        payload["index"] = index
        board_names.append(str(payload.get("board_name", "") or "").strip())
        saver = Saver(directory=category_dir)
        saver.setBoardName(
            payload.get("board_name"),
            index,
            board_id=payload.get("board_id"),
        )
        saver.save(payload)
    return board_names


def seed_export_into_workspace(export_file, workspace_root, category_override=None):
    export_path = os.path.abspath(str(export_file))
    workspace_path = os.path.abspath(str(workspace_root))
    raw = _read_fixture(export_path)
    createDirectoryIfNotExists(workspace_path)

    if str(raw.get("fixture_kind") or "").strip().lower() == "workspace":
        categories = raw.get("categories") or []
        seeded_categories = []
        total_boards = 0
        for category_payload in categories:
            category_name = (
                str(category_payload.get("name") or "").strip() or "Benchmark"
            )
            board_names = _write_boards_to_category(
                workspace_path,
                category_name,
                category_payload.get("boards") or [],
            )
            total_boards += len(board_names)
            seeded_categories.append(
                {
                    "category": category_name,
                    "count": len(board_names),
                    "board_names": board_names,
                }
            )
        return {
            "workspace_root": workspace_path,
            "category": seeded_categories[0]["category"] if seeded_categories else "Benchmark",
            "count": total_boards,
            "categories": seeded_categories,
        }

    category = str(category_override or _category_from_export(raw)).strip() or "Benchmark"
    result = import_category(
        file_path=export_path,
        category=category,
        mode="merge",
        data_root=workspace_path,
    )
    if not result.success:
        raise ValueError(result.message)
    board_names = _write_boards_to_category(workspace_path, category, result.boards)
    return {
        "workspace_root": workspace_path,
        "category": category,
        "count": len(board_names),
        "board_names": board_names,
    }
