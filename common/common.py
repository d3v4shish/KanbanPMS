import json
import os
import re
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .globals import *

TASK_PRIORITY_VALUES = ("", "low", "medium", "high", "urgent")
SCHEMA_VERSION = 6
ARCHIVED_CATEGORY_NAME = "Archived"
BOARD_SORT_MODE_MANUAL = "manual"
BOARD_SORT_MODE_TODO = "todo"
BOARD_SORT_MODE_IN_PROGRESS = "in_progress"
BOARD_SORT_MODE_SELECTED_COLUMN = "selected_column"
BOARD_SORT_MODES = (
    BOARD_SORT_MODE_MANUAL,
    BOARD_SORT_MODE_TODO,
    BOARD_SORT_MODE_IN_PROGRESS,
    BOARD_SORT_MODE_SELECTED_COLUMN,
)
DEFAULT_CATEGORY_BOARD_SORT = {
    "mode": BOARD_SORT_MODE_MANUAL,
    "selected_column_name": "",
}

COLUMN_TYPE_DEFAULTS = (
    ("backlog", "Backlog", ("backlog", "inbox", "queued"), "#7a8aa0"),
    ("todo", "Todo", ("todo", "to-do", "pending", "open"), "#5b8fd6"),
    ("in_progress", "In Progress", ("in-progress", "progress", "doing", "active"), "#d7864e"),
    ("review", "Review", ("review", "qa", "testing", "verify"), "#8a78c9"),
    ("blocked", "Blocked", ("blocked", "pause", "paused", "hold", "waiting"), "#c56f6f"),
    ("done", "Done", ("done", "complete", "completed", "finish", "finished", "closed"), "#63a06d"),
    ("other", "Other", (), "#7f8891"),
)
DEFAULT_COLUMN_TYPE_IDS = tuple(type_id for type_id, _label, _aliases, _accent in COLUMN_TYPE_DEFAULTS)


def singleton(cls):
    instances = {}

    def getinstance(*args, **kwargs):
        if cls not in instances:
            instances[cls] = cls(*args, **kwargs)
        return instances[cls]

    return getinstance


def getRandomNumberAsString():
    getRandomNumberAsString.counter += 1
    return getRandomNumberAsString.counter


getRandomNumberAsString.counter = 0


def readJson(filename) -> dict:
    with open(filename, encoding="utf-8") as f:
        return json.load(f)


def writeJson(filename: str, dict_):
    if not filename.endswith(".json"):
        filename = filename + ".json"
    with open(filename, "w", encoding="utf-8") as fp:
        json.dump(dict_, fp, ensure_ascii=False, indent=2)


def read(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return f.read()


def joinPath(base_dir, *suffix):
    return os.path.join(base_dir, *suffix)


def homeDirectory():
    return os.path.expanduser("~")


def createDirectoryIfNotExists(path):
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def utcNowIso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalizeColumnAlias(value):
    normalized = re.sub(r"[^a-z0-9]+", " ", str(value or "").strip().lower())
    return re.sub(r"\s+", " ", normalized).strip()


def normalizeColumnTypeId(value):
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")
    if normalized and normalized[0].isdigit():
        normalized = f"type_{normalized}"
    return normalized


def slugifyColumnTypeLabel(label):
    return normalizeColumnTypeId(label) or "type"


def defaultColumnTypeCatalog():
    return {
        type_id: {
            "label": label,
            "aliases": [normalizeColumnAlias(alias) for alias in aliases if normalizeColumnAlias(alias)],
            "accent_color": str(accent_color or "").strip(),
            "builtin": True,
        }
        for type_id, label, aliases, accent_color in COLUMN_TYPE_DEFAULTS
    }


def normalizeColumnTypeCatalog(catalog, require_defaults=True):
    default_catalog = defaultColumnTypeCatalog()
    base_catalog = default_catalog if require_defaults else {}
    return _normalizeColumnTypeCatalogEntries(
        catalog,
        base_catalog=base_catalog,
        ensure_other=require_defaults,
        error_key="column_type_catalog",
    )


def normalizeColumnTypeCatalogOverrides(catalog):
    return _normalizeColumnTypeCatalogEntries(
        catalog,
        base_catalog={},
        ensure_other=False,
        error_key="column_type_catalog_overrides",
    )


def mergeColumnTypeCatalogs(global_catalog=None, local_catalog=None):
    normalized_global = normalizeColumnTypeCatalog(global_catalog, require_defaults=True)
    normalized_local = normalizeColumnTypeCatalogOverrides(local_catalog)
    merged = dict(normalized_global)
    merged.update(normalized_local)
    return normalizeColumnTypeCatalog(merged, require_defaults=True)


def _normalizeColumnTypeCatalogEntries(catalog, base_catalog=None, ensure_other=True, error_key="column_type_catalog"):
    default_catalog = defaultColumnTypeCatalog()
    normalized = {}
    if isinstance(base_catalog, dict):
        for raw_type_id, raw_entry in base_catalog.items():
            type_id = normalizeColumnTypeId(raw_type_id)
            entry = raw_entry if isinstance(raw_entry, dict) else {}
            if not type_id:
                continue
            aliases = []
            seen_aliases = set()
            for alias in entry.get("aliases", []):
                normalized_alias = normalizeColumnAlias(alias)
                if not normalized_alias or normalized_alias in seen_aliases:
                    continue
                seen_aliases.add(normalized_alias)
                aliases.append(normalized_alias)
            normalized[type_id] = {
                "label": str(entry.get("label") or "").strip(),
                "aliases": aliases,
                "accent_color": str(entry.get("accent_color", "") or "").strip(),
                "builtin": bool(entry.get("builtin", False) or type_id in default_catalog),
            }

    if catalog is None:
        raw_catalog = {}
    elif isinstance(catalog, dict):
        raw_catalog = catalog
    else:
        raise ValueError(f"{error_key} must be a JSON object")

    for raw_type_id, raw_entry in raw_catalog.items():
        entry = raw_entry if isinstance(raw_entry, dict) else {}
        candidate_type_id = (
            raw_type_id
            if str(raw_type_id or "").strip()
            else entry.get("type_id") or entry.get("label") or ""
        )
        type_id = normalizeColumnTypeId(candidate_type_id)
        if not type_id:
            raise ValueError("column type entries require a non-empty type id or label")
        base_entry = normalized.get(type_id, {})
        label = str(entry.get("label") or base_entry.get("label") or "").strip()
        if not label:
            raise ValueError(f"column type '{type_id}' requires a label")
        aliases_source = entry.get("aliases", base_entry.get("aliases", []))
        if isinstance(aliases_source, str):
            raw_aliases = [alias.strip() for alias in aliases_source.split(",")]
        elif isinstance(aliases_source, list):
            raw_aliases = [str(alias or "").strip() for alias in aliases_source]
        else:
            raise ValueError(f"column type '{type_id}' aliases must be a list or comma-separated string")
        aliases = []
        seen_aliases = set()
        for alias in raw_aliases:
            normalized_alias = normalizeColumnAlias(alias)
            if not normalized_alias or normalized_alias in seen_aliases:
                continue
            seen_aliases.add(normalized_alias)
            aliases.append(normalized_alias)
        normalized[type_id] = {
            "label": label,
            "aliases": aliases,
            "accent_color": str(entry.get("accent_color", base_entry.get("accent_color", "")) or "").strip(),
            "builtin": bool(
                type_id in default_catalog
                or entry.get("builtin", base_entry.get("builtin", False))
            ),
        }

    seen = {}
    for type_id, entry in normalized.items():
        for alias in entry.get("aliases", []):
            owner = seen.get(alias)
            if owner and owner != type_id:
                raise ValueError(f"Alias '{alias}' is assigned to both '{owner}' and '{type_id}'")
            seen[alias] = type_id

    if ensure_other and "other" not in normalized:
        normalized["other"] = {
            "label": "Other",
            "aliases": [],
            "accent_color": "#7f8891",
            "builtin": True,
        }
    return normalized


def resolveColumnType(column_name, column_type, column_type_catalog=None):
    catalog = normalizeColumnTypeCatalog(column_type_catalog, require_defaults=True)
    explicit = normalizeColumnTypeId(column_type)
    if explicit and explicit in catalog:
        return explicit
    normalized_name = normalizeColumnAlias(column_name)
    if normalized_name:
        for type_id, entry in catalog.items():
            if normalized_name in entry.get("aliases", []):
                return type_id
    return "other"


def getResolvedColumnTypeEntry(column_name, column_type, column_type_catalog=None):
    catalog = normalizeColumnTypeCatalog(column_type_catalog, require_defaults=True)
    type_id = resolveColumnType(column_name, column_type, catalog)
    return type_id, catalog.get(type_id, catalog["other"])


def _to_int(value, default_value=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default_value)


def generateBoardStorageId():
    return f"board-{uuid.uuid4().hex}"


def generateColumnId():
    return f"column-{uuid.uuid4().hex}"


def generateTaskId():
    return f"task-{uuid.uuid4().hex}"


def quarantineCorruptFile(path, reason=""):
    if not os.path.exists(path):
        return None
    base, ext = os.path.splitext(path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = f"{base}.corrupt.{stamp}{ext or '.json'}"
    os.replace(path, target)
    Log.error(
        "Corrupt file quarantined",
        extra={
            "event": "config.corrupt_quarantined",
            "path": path,
            "result": "quarantined",
            "error": reason,
        },
    )
    return target


def defaultTaskData(text="", position=0):
    now = utcNowIso()
    return {
        "task_id": generateTaskId(),
        "text": str(text),
        "tags": [],
        "priority": "",
        "due": "",
        "archived": False,
        "created_at": now,
        "updated_at": now,
        "position": _to_int(position, 0),
    }


def normalizeTaskData(task, position=0):
    if isinstance(task, str):
        payload = defaultTaskData(task, position=position)
        payload["position"] = _to_int(position, 0)
        return payload
    if not isinstance(task, dict):
        raise ValueError("task payload must be a string or JSON object")

    text = str(task.get("text", ""))
    tags = task.get("tags", [])
    if isinstance(tags, str):
        tags = [tag.strip() for tag in tags.split(",") if tag.strip()]
    elif isinstance(tags, list):
        tags = [str(tag).strip() for tag in tags if str(tag).strip()]
    else:
        tags = []

    priority = str(task.get("priority", "")).strip().lower()
    if priority not in TASK_PRIORITY_VALUES:
        priority = ""

    due = str(task.get("due", "")).strip()
    archived = bool(task.get("archived", False))
    created_at = str(task.get("created_at") or "").strip() or utcNowIso()
    updated_at = str(task.get("updated_at") or "").strip() or created_at
    task_id = str(task.get("task_id") or "").strip() or generateTaskId()
    resolved_position = _to_int(task.get("position", position), position)

    return {
        "task_id": task_id,
        "text": text,
        "tags": tags,
        "priority": priority,
        "due": due,
        "archived": archived,
        "created_at": created_at,
        "updated_at": updated_at,
        "position": resolved_position,
    }


def normalizeColumnData(column, position=0, column_type_catalog=None):
    if not isinstance(column, dict):
        raise ValueError("column payload must be a JSON object")
    column_name = str(column.get("column_name", "")).strip()
    if not column_name:
        raise ValueError("column payload requires a non-empty column_name")
    tasks = column.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("column tasks must be a list")
    normalized_tasks = [normalizeTaskData(task, index) for index, task in enumerate(tasks)]
    accent_color = str(column.get("accent_color", "") or "").strip()
    column_type = normalizeColumnTypeId(column.get("column_type", "")) or ""
    return {
        "column_id": str(column.get("column_id") or "").strip() or generateColumnId(),
        "column_name": column_name,
        "position": _to_int(column.get("position", position), position),
        "column_type": column_type,
        "accent_color": accent_color,
        "tasks": normalized_tasks,
    }


def migrate_board_payload(payload: dict, fallback_board_id=None) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("board payload must be a JSON object")
    board_name = str(payload.get("board_name", "")).strip()
    if not board_name:
        raise ValueError("board payload requires a non-empty board_name")
    board_id = str(payload.get("board_id", fallback_board_id or "")).strip() or generateBoardStorageId()
    columns = payload.get("columns", [])
    if not isinstance(columns, list):
        raise ValueError("board payload columns must be a list")
    column_type_catalog_overrides = payload.get("column_type_catalog_overrides")
    if column_type_catalog_overrides is None and "column_type_catalog" in payload:
        column_type_catalog_overrides = payload.get("column_type_catalog")
    column_type_catalog_overrides = normalizeColumnTypeCatalogOverrides(column_type_catalog_overrides)
    effective_catalog = mergeColumnTypeCatalogs(None, column_type_catalog_overrides)
    normalized_columns = [
        normalizeColumnData(column, index, column_type_catalog=effective_catalog)
        for index, column in enumerate(columns)
    ]
    archived = bool(payload.get("archived", False))
    archived_at = str(payload.get("archived_at") or "").strip() if archived else ""
    archived_from_category = str(payload.get("archived_from_category") or "").strip() if archived else ""
    pinned = bool(payload.get("pinned", False))
    return {
        "schema_version": SCHEMA_VERSION,
        "index": _to_int(payload.get("index", 0), 0),
        "board_id": board_id,
        "board_name": board_name,
        "archived": archived,
        "archived_at": archived_at,
        "archived_from_category": archived_from_category,
        "pinned": pinned,
        "column_type_catalog_overrides": column_type_catalog_overrides,
        "columns": normalized_columns,
    }


def validate_board_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("board payload must be a JSON object")
    if _to_int(payload.get("schema_version"), 0) != SCHEMA_VERSION:
        raise ValueError(f"board payload schema_version must be {SCHEMA_VERSION}")
    board_name = str(payload.get("board_name", "")).strip()
    if not board_name:
        raise ValueError("board payload requires a non-empty board_name")
    board_id = str(payload.get("board_id", "")).strip()
    if not board_id:
        raise ValueError("board payload requires board_id")
    columns = payload.get("columns", [])
    if not isinstance(columns, list):
        raise ValueError("board payload columns must be a list")
    column_type_catalog_overrides = payload.get("column_type_catalog_overrides")
    if column_type_catalog_overrides is None and "column_type_catalog" in payload:
        column_type_catalog_overrides = payload.get("column_type_catalog")
    column_type_catalog_overrides = normalizeColumnTypeCatalogOverrides(column_type_catalog_overrides)
    effective_catalog = mergeColumnTypeCatalogs(None, column_type_catalog_overrides)
    normalized_columns = [
        normalizeColumnData(column, index, column_type_catalog=effective_catalog)
        for index, column in enumerate(columns)
    ]
    archived = bool(payload.get("archived", False))
    archived_at = str(payload.get("archived_at") or "").strip() if archived else ""
    archived_from_category = str(payload.get("archived_from_category") or "").strip() if archived else ""
    pinned = bool(payload.get("pinned", False))
    return {
        "schema_version": SCHEMA_VERSION,
        "index": _to_int(payload.get("index", 0), 0),
        "board_id": board_id,
        "board_name": board_name,
        "archived": archived,
        "archived_at": archived_at,
        "archived_from_category": archived_from_category,
        "pinned": pinned,
        "column_type_catalog_overrides": column_type_catalog_overrides,
        "columns": normalized_columns,
    }


def taskMatchesQuery(task, query):
    normalized = normalizeTaskData(task)
    needle = (query or "").strip().lower()
    if not needle:
        return True
    haystack = [
        normalized["text"],
        " ".join(normalized["tags"]),
        normalized["priority"],
        normalized["due"],
    ]
    return needle in " ".join(haystack).lower()


def taskIsArchived(task):
    return normalizeTaskData(task)["archived"]


class Saver:
    BACKUP_COUNT = 3
    MAX_PARALLEL_LOAD_WORKERS = 8

    def __init__(self, directory):
        self.directory = directory
        self.board_name = None
        self.board_id = None
        self.in_progress = False
        createDirectoryIfNotExists(self.directory)

    def setBoardName(self, board_name, index_in_parent=None, board_id=None):
        self.board_name = board_name
        if board_id is not None:
            self.board_id = str(board_id).strip() or generateBoardStorageId()
        elif self.board_id is None:
            self.board_id = generateBoardStorageId()
        self.path_name = joinPath(self.directory, self.board_id)

    def ensureBoard(self):
        if self.board_name is None or self.board_id is None:
            raise NotImplementedError

    def path(self):
        self.ensureBoard()
        return joinPath(self.directory, f"{self.board_id}.json")

    def tempPath(self):
        return f"{self.path()}.tmp"

    def backupPaths(self):
        return [f"{self.path()}.bak{i}" for i in range(1, self.BACKUP_COUNT + 1)]

    def exists(self):
        self.ensureBoard()
        return os.path.exists(self.path())

    def remove(self):
        self.ensureBoard()
        return os.remove(self.path())

    def create(self, dict_: dict):
        self.save(dict_)

    def _validateBoardPayload(self, dict_: dict, fallback_board_id=None) -> dict:
        migrated = migrate_board_payload(dict_, fallback_board_id=fallback_board_id)
        return validate_board_payload(migrated)

    def _readBoardFile(self, filename, fallback_board_id=None):
        data = readJson(filename)
        validated = self._validateBoardPayload(data, fallback_board_id=fallback_board_id)
        migrated = validated != data
        return validated, migrated

    def _writeAtomicJson(self, filename: str, payload: dict):
        temp_path = f"{filename}.tmp"
        createDirectoryIfNotExists(os.path.dirname(filename))
        with open(temp_path, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.fsync(fp.fileno())
        return temp_path

    def _rotateBackups(self):
        if not os.path.exists(self.path()):
            return
        backups = self.backupPaths()
        for idx in range(len(backups) - 1, 0, -1):
            older = backups[idx - 1]
            newer = backups[idx]
            if os.path.exists(older):
                shutil.copy2(older, newer)
        shutil.copy2(self.path(), backups[0])

    def _existingPayloadEquals(self, payload: dict) -> bool:
        if not os.path.exists(self.path()):
            return False
        try:
            current, _ = self._readBoardFile(self.path(), fallback_board_id=self.board_id)
            return current == payload
        except Exception:
            return False

    def _candidatePathsForBoardFile(self, file_path):
        candidates = [file_path, f"{file_path}.tmp"]
        candidates.extend(f"{file_path}.bak{i}" for i in range(1, self.BACKUP_COUNT + 1))
        existing = [path for path in candidates if os.path.exists(path)]
        existing.sort(key=lambda path: os.path.getmtime(path), reverse=True)
        return existing

    def _quarantineInvalidBoardFile(self, file_path, reason):
        suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        affected = []
        for candidate in self._candidatePathsForBoardFile(file_path):
            try:
                target = f"{candidate}.corrupt.{suffix}"
                os.replace(candidate, target)
                affected.append(target)
            except OSError:
                continue
        Log.error(
            "Invalid board file quarantined",
            extra={
                "event": "board.load",
                "path": file_path,
                "result": "quarantined",
                "error": str(reason),
            },
        )
        return affected

    def _loadRecoverableBoardFile(self, file_path):
        selected_path = None
        selected_data = None
        selected_migrated = False
        last_error = None
        fallback_board_id = os.path.splitext(os.path.basename(file_path))[0]
        for candidate in self._candidatePathsForBoardFile(file_path):
            try:
                candidate_data, migrated = self._readBoardFile(candidate, fallback_board_id=fallback_board_id)
                selected_path = candidate
                selected_data = candidate_data
                selected_migrated = migrated
                break
            except Exception as exc:
                last_error = exc
        if selected_data is None:
            self._quarantineInvalidBoardFile(file_path, last_error or "no valid board data")
            raise ValueError(last_error or "no valid board data found")
        if selected_path != file_path:
            Log.warning(
                "Recovered board data from backup",
                extra={
                    "event": "board.recover.backup",
                    "path": file_path,
                    "result": "recovered",
                },
            )
        return selected_data, selected_migrated

    def _discoverBoardFileBases(self):
        file_bases = set()
        try:
            entries = list(os.scandir(self.directory))
        except FileNotFoundError:
            return []
        for entry in entries:
            if not entry.is_file():
                continue
            name = entry.name
            if name.endswith(".json"):
                file_bases.add(entry.path)
            elif name.endswith(".json.tmp"):
                file_bases.add(entry.path[:-4])
            elif ".json.bak" in name:
                file_bases.add(joinPath(self.directory, name.rsplit(".bak", 1)[0]))
        return sorted(file_bases)

    def _boardLoadWorkerCount(self, file_count):
        if file_count <= 1:
            return 1
        cpu_count = os.cpu_count() or 4
        return max(1, min(file_count, cpu_count, self.MAX_PARALLEL_LOAD_WORKERS))

    def _loadBoardFileResult(self, file_path):
        try:
            data, migrated = self._loadRecoverableBoardFile(file_path)
            return {
                "path": file_path,
                "data": data,
                "migrated": bool(migrated),
                "error": None,
            }
        except Exception as exc:
            return {
                "path": file_path,
                "data": None,
                "migrated": False,
                "error": exc,
            }

    def _loadBoardFileResults(self, file_bases):
        if not file_bases:
            return []
        worker_count = self._boardLoadWorkerCount(len(file_bases))
        if worker_count <= 1:
            return [self._loadBoardFileResult(file_path) for file_path in file_bases]
        with ThreadPoolExecutor(
            max_workers=worker_count,
            thread_name_prefix="board-load",
        ) as executor:
            return list(executor.map(self._loadBoardFileResult, file_bases))

    def readAllFiles(self) -> list[dict]:
        file_bases = self._discoverBoardFileBases()
        list_ = []
        for result in self._loadBoardFileResults(file_bases):
            file_path = result["path"]
            error = result.get("error")
            if error is not None:
                Log.error(
                    "Skipping invalid board file",
                    extra={
                        "event": "board.load",
                        "path": file_path,
                        "result": "failed",
                        "error_type": type(error).__name__,
                        "error": str(error),
                    },
                )
                continue
            data = result["data"]
            data.setdefault("index", len(list_))
            data["_needs_migration_writeback"] = bool(result.get("migrated", False))
            list_.append(data)
            Log.info(
                "Board file loaded",
                extra={
                    "event": "board.load",
                    "path": file_path,
                    "board_id": data.get("board_id"),
                    "result": "ok",
                },
            )
            if result.get("migrated", False):
                Log.info(
                    "Board migrated in memory",
                    extra={
                        "event": "board.migrate",
                        "path": file_path,
                        "board_id": data.get("board_id"),
                        "result": "migrated",
                    },
                )
        return list_

    def save(self, dict_: dict):
        if self.in_progress:
            Log.info("SaveAlreadyInProgress....")
            return
        self.in_progress = True
        started = time.perf_counter()
        try:
            payload = self._validateBoardPayload(dict_, fallback_board_id=self.board_id)
            if not self._existingPayloadEquals(payload):
                self._rotateBackups()
            temp_path = self._writeAtomicJson(self.path(), payload)
            os.replace(temp_path, self.path())
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            Log.info(
                "Board saved",
                extra={
                    "event": "save.success",
                    "path": self.path(),
                    "board_id": payload.get("board_id"),
                    "elapsed_ms": elapsed_ms,
                    "result": "ok",
                },
            )
        finally:
            self.in_progress = False

    def delete(self):
        removed_any = False
        for candidate in [self.path(), self.tempPath(), *self.backupPaths()]:
            if not os.path.exists(candidate):
                continue
            try:
                os.remove(candidate)
                removed_any = True
            except OSError:
                continue
        if removed_any:
            Log.info(f"Saver: Removed file set for board: {self.path()}")

    def load(self) -> list[dict]:
        jsons: list[dict] = self.readAllFiles()
        jsons.sort(key=lambda x: int(x.get("index", 0)))
        Log.info(f"Loaded: {len(jsons)} json files.")
        return jsons
