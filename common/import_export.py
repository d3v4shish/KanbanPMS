import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .assets import (
    collectManagedAssetNames,
    copyFileToManagedAsset,
    ensureAssetDirectory,
    exportedAssetDirectoryForFile,
    exportedAssetMarkdownPath,
    getManagedAssetName,
    isManagedAssetPath,
    resolveExportedAssetFile,
    rewriteBoardAssetPaths,
)
from .common import SCHEMA_VERSION, createDirectoryIfNotExists, migrate_board_payload, validate_board_payload


@dataclass
class ImportResult:
    success: bool
    message: str
    boards: list[dict] = field(default_factory=list)


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalize_boards(board_payloads):
    return [validate_board_payload(migrate_board_payload(payload)) for payload in board_payloads]


def _prepareBoardsForExport(boards, file_path, data_root=None, rewrite_assets=True):
    if not rewrite_assets or not data_root:
        return boards

    managed_asset_names = collectManagedAssetNames(boards)
    if not managed_asset_names:
        return boards

    asset_root = ensureAssetDirectory(data_root)
    export_asset_dir = exportedAssetDirectoryForFile(file_path)
    if os.path.isdir(export_asset_dir):
        shutil.rmtree(export_asset_dir)
    createDirectoryIfNotExists(export_asset_dir)

    copied_assets = set()

    def _rewriter(reference):
        if not isManagedAssetPath(reference):
            return reference
        asset_name = getManagedAssetName(reference)
        if not asset_name:
            return reference
        source_path = os.path.join(asset_root, asset_name)
        if os.path.isfile(source_path) and asset_name not in copied_assets:
            shutil.copy2(source_path, os.path.join(export_asset_dir, asset_name))
            copied_assets.add(asset_name)
        return exportedAssetMarkdownPath(file_path, asset_name)

    return [rewriteBoardAssetPaths(board, _rewriter) for board in boards]


def _restoreManagedAssets(boards, file_path, data_root=None):
    if not data_root:
        return boards

    ensureAssetDirectory(data_root)
    imported_assets = {}

    def _rewriter(reference):
        source_file = resolveExportedAssetFile(reference, file_path)
        if not source_file:
            return reference
        cached = imported_assets.get(source_file)
        if cached:
            return cached
        _, managed_path = copyFileToManagedAsset(source_file, data_root)
        imported_assets[source_file] = managed_path
        return managed_path

    return [rewriteBoardAssetPaths(board, _rewriter) for board in boards]


def export_board(board_id, file_path, payload=None, data_root=None, rewrite_assets=True):
    board_payload = payload
    if board_payload is None:
        if isinstance(board_id, dict):
            board_payload = board_id
        else:
            raise ValueError("export_board requires payload when board_id is not a board object")
    board = validate_board_payload(migrate_board_payload(board_payload))
    boards = _prepareBoardsForExport([board], file_path, data_root=data_root, rewrite_assets=rewrite_assets)
    data = {
        "schema_version": SCHEMA_VERSION,
        "exported_at": _now_iso(),
        "boards": boards,
    }
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def export_category(board_payloads, file_path, category="", data_root=None, rewrite_assets=True):
    boards = _normalize_boards(board_payloads)
    boards = _prepareBoardsForExport(boards, file_path, data_root=data_root, rewrite_assets=rewrite_assets)
    data = {
        "schema_version": SCHEMA_VERSION,
        "category": category,
        "exported_at": _now_iso(),
        "boards": boards,
    }
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def _extract_boards(raw):
    if isinstance(raw, dict) and isinstance(raw.get("boards"), list):
        return raw["boards"]
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return raw
    raise ValueError("Import file must contain a board object or a boards list")


def import_board(file_path, category, mode="merge", data_root=None):
    if not os.path.exists(file_path):
        return ImportResult(False, f"File not found: {file_path}")
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        boards = _extract_boards(raw)
        normalized = _normalize_boards(boards)
        normalized = _restoreManagedAssets(normalized, file_path=file_path, data_root=data_root)
        if not normalized:
            return ImportResult(False, "No boards found in import file")
        return ImportResult(True, f"Imported {len(normalized)} board(s) into {category} ({mode})", normalized)
    except Exception as exc:
        return ImportResult(False, f"Import failed: {exc}")


def import_category(file_path, category, mode="merge", data_root=None):
    return import_board(file_path=file_path, category=category, mode=mode, data_root=data_root)
