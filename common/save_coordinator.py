import threading
import time
from collections import OrderedDict

from .logging_setup import new_operation_id


class SaveCoordinator:
    def __init__(self, logger):
        self.log = logger
        self._pending = OrderedDict()
        self._completed = []
        self._failed = []
        self._active = None
        self._accepting = True
        self._running = True
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._thread = threading.Thread(target=self._run, name="kanban-save-coordinator", daemon=True)
        self._thread.start()

    def enqueue(self, board_id, payload, saver=None, category=None, path=None, revision=None):
        if saver is None:
            raise ValueError("SaveCoordinator.enqueue requires a saver instance")
        with self._cv:
            if not self._accepting:
                return False
            op_id = new_operation_id()
            key = str(board_id).strip()
            if key in self._pending:
                del self._pending[key]
            self._pending[key] = {
                "saver": saver,
                "payload": payload,
                "category": category,
                "path": path,
                "revision": revision,
                "op_id": op_id,
                "queued_at": time.time(),
            }
            self._cv.notify()
        self.log.info(
            "save enqueued",
            extra={
                "event": "save.enqueue",
                "op_id": op_id,
                "category": category,
                "board_id": key,
                "path": path,
                "revision": revision,
                "result": "queued",
            },
        )
        return True

    def pending_count(self):
        with self._lock:
            return len(self._pending)

    def is_busy(self):
        with self._lock:
            return bool(self._active) or bool(self._pending)

    def consume_results(self):
        with self._lock:
            completed = list(self._completed)
            failed = list(self._failed)
            self._completed.clear()
            self._failed.clear()
        return completed, failed

    def flush(self, timeout_ms):
        timeout_sec = max(0.0, float(timeout_ms) / 1000.0)
        end_time = time.time() + timeout_sec
        self.log.info("flush start", extra={"event": "save.flush.start"})
        with self._cv:
            while self._active is not None or self._pending:
                remaining = end_time - time.time()
                if remaining <= 0:
                    self.log.error(
                        "flush timeout",
                        extra={"event": "save.flush.timeout", "result": "timeout"},
                    )
                    return False
                self._cv.wait(timeout=remaining)
        self.log.info("flush success", extra={"event": "save.flush.success", "result": "ok"})
        return True

    def shutdown(self, timeout_ms):
        with self._cv:
            self._accepting = False
        flush_ok = self.flush(timeout_ms=timeout_ms)
        with self._cv:
            self._running = False
            self._cv.notify_all()
        join_timeout = max(1.0, float(timeout_ms) / 1000.0)
        self._thread.join(timeout=join_timeout)
        return flush_ok and not self._thread.is_alive()

    def _run(self):
        while True:
            with self._cv:
                while self._running and not self._pending:
                    self._cv.wait()
                if not self._running and not self._pending:
                    self._cv.notify_all()
                    return
                board_id, entry = self._pending.popitem(last=False)
                self._active = (board_id, entry)
            started = time.perf_counter()
            self.log.info(
                "save start",
                extra={
                    "event": "save.start",
                    "op_id": entry["op_id"],
                    "category": entry["category"],
                    "board_id": board_id,
                    "path": entry["path"],
                    "result": "start",
                },
            )
            try:
                entry["saver"].save(entry["payload"])
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                with self._cv:
                    self._completed.append(
                        {
                            "board_id": board_id,
                            "op_id": entry["op_id"],
                            "category": entry["category"],
                            "path": entry["path"],
                            "revision": entry.get("revision"),
                            "elapsed_ms": elapsed_ms,
                        }
                    )
            except Exception as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                with self._cv:
                    self._failed.append(
                        {
                            "board_id": board_id,
                            "op_id": entry["op_id"],
                            "category": entry["category"],
                            "path": entry["path"],
                            "revision": entry.get("revision"),
                            "elapsed_ms": elapsed_ms,
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                        }
                    )
                self.log.error(
                    "save failed",
                    extra={
                        "event": "save.fail",
                        "op_id": entry["op_id"],
                        "category": entry["category"],
                        "board_id": board_id,
                        "path": entry["path"],
                        "revision": entry.get("revision"),
                        "result": "failed",
                        "elapsed_ms": elapsed_ms,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    },
                )
            else:
                self.log.info(
                    "save success",
                    extra={
                        "event": "save.success",
                        "op_id": entry["op_id"],
                        "category": entry["category"],
                        "board_id": board_id,
                        "path": entry["path"],
                        "revision": entry.get("revision"),
                        "result": "ok",
                        "elapsed_ms": elapsed_ms,
                    },
                )
            finally:
                with self._cv:
                    self._active = None
                    self._cv.notify_all()
