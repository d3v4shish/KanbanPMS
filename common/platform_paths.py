import os
import sys


_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}

_LEGACY_STATE_MARKERS = (
    "config.json",
    "styles.qss",
    "md.css",
    "data",
    "backups",
    "logs",
)


def _normalized_path(value):
    text = str(value or "").strip()
    if not text:
        return ""
    return os.path.abspath(os.path.expanduser(text))


def _first_env_path(*names):
    for name in names:
        candidate = _normalized_path(os.environ.get(name, ""))
        if candidate:
            return candidate
    return ""


def user_home_directory():
    home = _normalized_path(os.path.expanduser("~"))
    return home or os.path.abspath(os.getcwd())


def user_config_root():
    if sys.platform.startswith("win"):
        return _first_env_path("APPDATA") or os.path.join(
            user_home_directory(), "AppData", "Roaming"
        )
    if sys.platform == "darwin":
        return os.path.join(user_home_directory(), "Library", "Application Support")
    return _first_env_path("XDG_CONFIG_HOME") or os.path.join(
        user_home_directory(), ".config"
    )


def user_data_root():
    if sys.platform.startswith("win"):
        return _first_env_path("LOCALAPPDATA", "APPDATA") or os.path.join(
            user_home_directory(), "AppData", "Local"
        )
    if sys.platform == "darwin":
        return os.path.join(user_home_directory(), "Library", "Application Support")
    return _first_env_path("XDG_DATA_HOME") or os.path.join(
        user_home_directory(), ".local", "share"
    )


def user_documents_root():
    if sys.platform.startswith("win"):
        return os.path.join(
            _first_env_path("USERPROFILE") or user_home_directory(), "Documents"
        )
    if sys.platform != "darwin":
        documents_override = _normalized_path(os.environ.get("XDG_DOCUMENTS_DIR", ""))
        if documents_override:
            return documents_override
    return os.path.join(user_home_directory(), "Documents")


def legacy_documents_app_directory(app_name):
    return os.path.join(user_home_directory(), "Documents", str(app_name or "").strip())


def platform_app_config_directory(app_name):
    return os.path.join(user_config_root(), str(app_name or "").strip())


def platform_app_data_directory(app_name):
    return os.path.join(user_data_root(), str(app_name or "").strip(), "data")


def platform_app_backup_directory(app_name):
    return os.path.join(user_documents_root(), str(app_name or "").strip(), "backups")


def directory_has_existing_state(path, markers=None):
    candidate = _normalized_path(path)
    if not candidate or not os.path.isdir(candidate):
        return False
    for marker in markers or _LEGACY_STATE_MARKERS:
        if os.path.exists(os.path.join(candidate, marker)):
            return True
    return False


def resolve_default_app_directory(app_name):
    modern_path = platform_app_config_directory(app_name)
    legacy_path = legacy_documents_app_directory(app_name)
    if directory_has_existing_state(modern_path):
        return modern_path
    if directory_has_existing_state(legacy_path):
        return legacy_path
    return modern_path


def uses_legacy_app_directory(app_name, directory):
    return os.path.normcase(_normalized_path(directory)) == os.path.normcase(
        _normalized_path(legacy_documents_app_directory(app_name))
    )


def portable_path_segment_invalid_reason(value):
    name = str(value or "").strip()
    if not name:
        return "cannot be empty."
    if name in (".", ".."):
        return "is invalid."
    if "\0" in name:
        return "contains invalid path characters."
    separators = {os.sep}
    if os.altsep:
        separators.add(os.altsep)
    if any(separator and separator in name for separator in separators):
        return "contains invalid path characters."
    if any(ch in '<>:"/\\|?*' for ch in name):
        return "contains invalid path characters."
    if name.rstrip(" .") != name:
        return "cannot end with a period or space."
    stem = name.split(".", 1)[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        return "uses a reserved system name."
    return ""


def validate_portable_path_segment(value, label="Name"):
    name = str(value or "").strip()
    reason = portable_path_segment_invalid_reason(name)
    if reason:
        raise ValueError(f"{label} {reason}")
    return name
