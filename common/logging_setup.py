import json
import logging
import os
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler


LOG_FIELDS = (
    "event",
    "op_id",
    "category",
    "board_id",
    "column_id",
    "task_id",
    "path",
    "result",
    "elapsed_ms",
    "details",
    "error_type",
    "error",
)


class JsonLineFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in LOG_FIELDS:
            value = getattr(record, field, None)
            if value is not None and value != "":
                payload[field] = value
        if record.exc_info and record.levelno >= logging.ERROR:
            payload["error_type"] = payload.get("error_type") or record.exc_info[0].__name__
            payload["error"] = payload.get("error") or str(record.exc_info[1])
            payload["traceback"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def new_operation_id():
    return uuid.uuid4().hex


def log_event(logger, level, event, **fields):
    extra = {"event": event}
    for key, value in fields.items():
        if key in LOG_FIELDS and value is not None:
            extra[key] = value
    logger.log(level, event, extra=extra)


def setup_logging(app_directory, development=False):
    logs_dir = os.path.join(app_directory, "logs")
    try:
        os.makedirs(logs_dir, exist_ok=True)
    except OSError:
        logs_dir = os.path.join(os.getcwd(), ".kanbanpms_logs")
        os.makedirs(logs_dir, exist_ok=True)
    preferred_log_path = os.path.join(logs_dir, "kanbanpms.log")

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG if development else logging.INFO)

    file_handler = None
    log_path = preferred_log_path
    candidates = [preferred_log_path, os.path.join(logs_dir, f"kanbanpms-{os.getpid()}.log")]
    for candidate in candidates:
        try:
            file_handler = RotatingFileHandler(
                candidate,
                maxBytes=5 * 1024 * 1024,
                backupCount=7,
                encoding="utf-8",
            )
            log_path = candidate
            break
        except OSError:
            continue
    if file_handler is None:
        fallback_dir = os.path.join(os.getcwd(), ".kanbanpms_logs")
        os.makedirs(fallback_dir, exist_ok=True)
        log_path = os.path.join(fallback_dir, f"kanbanpms-{os.getpid()}.log")
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=7,
            encoding="utf-8",
        )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(JsonLineFormatter())

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO if development else logging.WARNING)
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    return log_path
