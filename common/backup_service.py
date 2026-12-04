import os
import re
import threading
import uuid
import zipfile
from datetime import datetime, timezone

from .common import createDirectoryIfNotExists


# Match the timestamp and nonce written by createBackup.
_BACKUP_NAME = re.compile(r"kanbanpms-backup-[0-9]{8}T[0-9]{12}Z-[0-9a-f]{8}\.zip")


class BackupService:
    MAX_BACKUPS = 20

    def __init__(self, data_root, backup_dir, config_files=None, logger=None, flush_callback=None):
        self.data_root = os.path.abspath(str(data_root or ""))
        self.backup_dir = os.path.abspath(str(backup_dir or ""))
        self.config_files = self._normalizeConfigFiles(config_files)
        self.log = logger
        self.flush_callback = flush_callback
        self._lock = threading.Lock()
        createDirectoryIfNotExists(self.backup_dir)

    def _normalizeConfigFiles(self, config_files):
        normalized = []
        seen = set()
        for entry in config_files or []:
            if isinstance(entry, dict):
                source_path = entry.get("path")
                archive_name = entry.get("archive_name")
            elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                source_path, archive_name = entry[0], entry[1]
            else:
                source_path = entry
                archive_name = os.path.basename(str(entry or "").strip())
            source_path = os.path.abspath(str(source_path or "").strip()) if source_path else ""
            archive_name = str(archive_name or "").strip() or os.path.basename(source_path)
            if not source_path or not archive_name:
                continue
            archive_name = archive_name.replace("\\", "/").lstrip("/")
            key = (source_path, archive_name)
            if key in seen:
                continue
            seen.add(key)
            normalized.append((source_path, archive_name))
        return normalized

    def _shouldSkip(self, name):
        filename = str(name or "")
        lower = filename.lower()
        if lower == ".kanban.lock" or lower.startswith(".kanban.lock.stale."):
            return True
        if lower.endswith(".tmp"):
            return True
        if ".bak" in lower:
            return True
        return False

    def _isUnderBackupDirectory(self, path):
        candidate = os.path.abspath(str(path or ""))
        if not candidate or not self.backup_dir:
            return False
        try:
            return os.path.commonpath([candidate, self.backup_dir]) == self.backup_dir
        except ValueError:
            return False

    def _iterBackupFiles(self):
        if not os.path.isdir(self.backup_dir):
            return []
        backups = []
        with os.scandir(self.backup_dir) as entries:
            for entry in entries:
                if not _BACKUP_NAME.fullmatch(entry.name) or not entry.is_file(follow_symlinks=False):
                    continue
                try:
                    backups.append((entry.stat(follow_symlinks=False).st_mtime_ns, entry.path))
                except FileNotFoundError:
                    continue
        return [path for _, path in sorted(backups, reverse=True)]

    def latestBackupPath(self):
        backups = self._iterBackupFiles()
        return backups[0] if backups else ""

    def pruneBackups(self):
        for stale_path in self._iterBackupFiles()[self.MAX_BACKUPS:]:
            try:
                os.remove(stale_path)
            except OSError:
                continue

    def createBackup(self, reason="scheduled", flush=True):
        has_data_root = bool(self.data_root and os.path.isdir(self.data_root))
        has_config_files = any(os.path.isfile(source_path) for source_path, _archive_name in self.config_files)
        if not has_data_root and not has_config_files:
            return ""

        if not self._lock.acquire(blocking=False):
            return ""
        temp_target = ""
        try:
            if flush and callable(self.flush_callback):
                flushed = self.flush_callback()
                if flushed is False:
                    raise RuntimeError("Backup aborted because pending saves could not be flushed.")
            createDirectoryIfNotExists(self.backup_dir)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            suffix = uuid.uuid4().hex[:8]
            target = os.path.join(self.backup_dir, f"kanbanpms-backup-{stamp}-{suffix}.zip")
            temp_target = f"{target}.tmp"
            with zipfile.ZipFile(temp_target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                if has_data_root:
                    for root, dirs, files in os.walk(self.data_root):
                        filtered_dirs = []
                        for directory in dirs:
                            source_dir = os.path.join(root, directory)
                            if self._shouldSkip(directory) or self._isUnderBackupDirectory(source_dir):
                                continue
                            filtered_dirs.append(directory)
                        dirs[:] = filtered_dirs
                        for filename in files:
                            if self._shouldSkip(filename):
                                continue
                            source_path = os.path.join(root, filename)
                            if self._isUnderBackupDirectory(source_path):
                                continue
                            rel_path = os.path.relpath(source_path, self.data_root).replace("\\", "/")
                            archive.write(source_path, f"data/{rel_path}")
                for source_path, archive_name in self.config_files:
                    if not os.path.isfile(source_path):
                        continue
                    if self._shouldSkip(os.path.basename(source_path)) or self._isUnderBackupDirectory(source_path):
                        continue
                    normalized_archive_name = archive_name.replace("\\", "/")
                    archive.write(source_path, f"config/{normalized_archive_name}")
            os.replace(temp_target, target)
            temp_target = ""
            self.pruneBackups()
            if self.log:
                self.log.info(
                    "Backup created",
                    extra={
                        "event": "backup.success",
                        "path": target,
                        "reason": reason,
                        "result": "ok",
                    },
                )
            return target
        except Exception as exc:
            if temp_target:
                try:
                    os.remove(temp_target)
                except OSError:
                    pass
            if self.log:
                self.log.error(
                    "Backup failed",
                    extra={
                        "event": "backup.fail",
                        "reason": reason,
                        "result": "failed",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    },
                )
            raise
        finally:
            self._lock.release()
