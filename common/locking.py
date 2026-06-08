import ctypes
import json
import os
import socket
import time
import uuid
from dataclasses import dataclass

from .globals import Log


@dataclass
class LockHandle:
    lock_path: str
    token: str
    pid: int
    acquired_at: float


@dataclass
class LockInfo:
    lock_path: str
    exists: bool
    pid: int
    host: str
    acquired_at: float | None
    is_active: bool
    is_stale: bool


def _is_process_running(pid):
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    process_query_limited_information = 0x1000
    handle = ctypes.windll.kernel32.OpenProcess(process_query_limited_information, False, pid)
    if handle:
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    return False


def _build_lock_payload(token):
    return {
        "token": token,
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "acquired_at": time.time(),
    }


def _read_lock(lock_path):
    try:
        with open(lock_path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def _category_lock_path(category_path):
    return os.path.join(category_path, ".kanban.lock")


def inspect_category_lock(category_path, stale_after_seconds=24 * 60 * 60):
    lock_path = _category_lock_path(category_path)
    if not os.path.exists(lock_path):
        return LockInfo(
            lock_path=lock_path,
            exists=False,
            pid=0,
            host="",
            acquired_at=None,
            is_active=False,
            is_stale=False,
        )

    payload = _read_lock(lock_path) or {}
    try:
        pid = int(payload.get("pid") or 0)
    except Exception:
        pid = 0
    host = str(payload.get("host") or "")
    try:
        acquired_at_value = float(payload.get("acquired_at") or 0.0)
    except Exception:
        acquired_at_value = 0.0
    acquired_at = acquired_at_value if acquired_at_value > 0 else None
    now = time.time()
    is_stale = (now - acquired_at) > stale_after_seconds if acquired_at else False
    is_active = bool(pid and _is_process_running(pid) and not is_stale)
    return LockInfo(
        lock_path=lock_path,
        exists=True,
        pid=pid,
        host=host,
        acquired_at=acquired_at,
        is_active=is_active,
        is_stale=is_stale,
    )


def acquire_category_lock(category_path, logger=Log, stale_after_seconds=24 * 60 * 60):
    os.makedirs(category_path, exist_ok=True)
    lock_path = _category_lock_path(category_path)
    token = uuid.uuid4().hex
    now = time.time()

    if os.path.exists(lock_path):
        payload = _read_lock(lock_path) or {}
        try:
            pid = int(payload.get("pid") or 0)
        except Exception:
            pid = 0
        try:
            acquired_at = float(payload.get("acquired_at") or 0.0)
        except Exception:
            acquired_at = 0.0
        stale = (now - acquired_at) > stale_after_seconds if acquired_at else True
        if pid and _is_process_running(pid) and not stale:
            logger.warning(
                "lock.acquire blocked",
                extra={
                    "event": "lock.acquire",
                    "path": lock_path,
                    "result": "blocked",
                    "error": f"active lock by pid {pid}",
                },
            )
            return None
        stale_path = f"{lock_path}.stale.{int(now)}"
        try:
            os.replace(lock_path, stale_path)
            logger.warning(
                "lock stale file moved",
                extra={
                    "event": "lock.acquire",
                    "path": lock_path,
                    "result": "stale_replaced",
                },
            )
        except OSError:
            return None

    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(lock_path, flags)
    except FileExistsError:
        return None
    except PermissionError as exc:
        logger.warning(
            "lock.acquire permission denied",
            extra={
                "event": "lock.acquire",
                "path": lock_path,
                "result": "permission_denied",
                "error_type": type(exc).__name__,
                "error": str(exc),
            },
        )
        return None

    try:
        payload = _build_lock_payload(token)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except Exception:
        try:
            os.remove(lock_path)
        except OSError:
            pass
        return None

    logger.info(
        "lock acquired",
        extra={"event": "lock.acquire", "path": lock_path, "result": "ok"},
    )
    return LockHandle(lock_path=lock_path, token=token, pid=os.getpid(), acquired_at=now)


def force_remove_category_lock(category_path, logger=Log):
    lock_path = _category_lock_path(category_path)
    if not os.path.exists(lock_path):
        return False

    try:
        os.remove(lock_path)
    except FileNotFoundError:
        return False
    logger.warning(
        "lock force removed",
        extra={"event": "lock.force_remove", "path": lock_path, "result": "ok"},
    )
    return True


def release_category_lock(handle, logger=Log):
    if handle is None:
        return
    if not os.path.exists(handle.lock_path):
        return

    payload = _read_lock(handle.lock_path) or {}
    file_token = str(payload.get("token") or "")
    if file_token and file_token != handle.token:
        logger.warning(
            "lock release skipped",
            extra={
                "event": "lock.release",
                "path": handle.lock_path,
                "result": "token_mismatch",
            },
        )
        return

    try:
        os.remove(handle.lock_path)
        logger.info(
            "lock released",
            extra={"event": "lock.release", "path": handle.lock_path, "result": "ok"},
        )
    except OSError as exc:
        logger.error(
            "lock release failed",
            extra={
                "event": "lock.release",
                "path": handle.lock_path,
                "result": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
            },
        )
