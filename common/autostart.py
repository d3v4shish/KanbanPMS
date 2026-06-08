import os
import plistlib
import shlex
import subprocess
import sys


def _normalized_app_id(app_name):
    value = "".join(ch.lower() for ch in str(app_name or "").strip() if ch.isalnum())
    return value or "app"


def _ensure_parent(path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def _user_home():
    return os.path.abspath(os.path.expanduser(str(os.environ.get("HOME", "") or "~")))


def build_startup_command(start_hidden=True, script_path=None):
    if getattr(sys, "frozen", False):
        command = [os.path.abspath(sys.executable)]
    else:
        entrypoint = script_path or (sys.argv[0] if sys.argv else "")
        command = [os.path.abspath(sys.executable), os.path.abspath(entrypoint)]
    if start_hidden:
        command.append("--start-hidden")
    return command


def _windows_run_key():
    return r"Software\Microsoft\Windows\CurrentVersion\Run"


def _winreg_module():
    import winreg

    return winreg


def _set_windows_start_on_login(app_name, enabled, command):
    winreg = _winreg_module()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _windows_run_key(), 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
        else:
            try:
                winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                pass
    return {
        "supported": True,
        "enabled": bool(enabled),
        "path": _windows_run_key(),
        "message": "Windows startup registry updated.",
    }


def _windows_start_on_login_status(app_name):
    winreg = _winreg_module()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _windows_run_key(), 0, winreg.KEY_READ) as key:
            value, _value_type = winreg.QueryValueEx(key, app_name)
    except FileNotFoundError:
        return {
            "supported": True,
            "enabled": False,
            "path": _windows_run_key(),
            "message": "Windows startup registry entry is not present.",
        }
    return {
        "supported": True,
        "enabled": bool(str(value or "").strip()),
        "path": _windows_run_key(),
        "message": "Windows startup registry entry is present.",
    }


def _mac_launch_agent_path(app_name):
    label = f"com.{_normalized_app_id(app_name)}.app"
    return os.path.join(_user_home(), "Library", "LaunchAgents", f"{label}.plist")


def _set_macos_start_on_login(app_name, enabled, command):
    path = _mac_launch_agent_path(app_name)
    if enabled:
        _ensure_parent(path)
        payload = {
            "Label": f"com.{_normalized_app_id(app_name)}.app",
            "ProgramArguments": list(command),
            "RunAtLoad": True,
        }
        with open(path, "wb") as handle:
            plistlib.dump(payload, handle)
    else:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    return {
        "supported": True,
        "enabled": bool(enabled),
        "path": path,
        "message": "macOS LaunchAgent updated.",
    }


def _macos_start_on_login_status(app_name):
    path = _mac_launch_agent_path(app_name)
    return {
        "supported": True,
        "enabled": os.path.isfile(path),
        "path": path,
        "message": "macOS LaunchAgent is present." if os.path.isfile(path) else "macOS LaunchAgent is not present.",
    }


def _linux_autostart_path(app_name):
    config_home = str(os.environ.get("XDG_CONFIG_HOME", "") or "").strip()
    if not config_home:
        config_home = os.path.join(_user_home(), ".config")
    return os.path.join(config_home, "autostart", f"{app_name}.desktop")


def _desktop_exec(command):
    return " ".join(shlex.quote(str(part)) for part in command)


def _set_linux_start_on_login(app_name, enabled, command):
    path = _linux_autostart_path(app_name)
    if enabled:
        _ensure_parent(path)
        content = "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                f"Name={app_name}",
                f"Exec={_desktop_exec(command)}",
                "Terminal=false",
                "X-GNOME-Autostart-enabled=true",
                "",
            ]
        )
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    else:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    return {
        "supported": True,
        "enabled": bool(enabled),
        "path": path,
        "message": "Linux XDG autostart entry updated.",
    }


def _linux_start_on_login_status(app_name):
    path = _linux_autostart_path(app_name)
    return {
        "supported": True,
        "enabled": os.path.isfile(path),
        "path": path,
        "message": "Linux XDG autostart entry is present." if os.path.isfile(path) else "Linux XDG autostart entry is not present.",
    }


def set_start_on_login(app_name, enabled, command=None, platform=None):
    selected_platform = platform or sys.platform
    startup_command = list(command or build_startup_command(start_hidden=True))
    if selected_platform.startswith("win"):
        return _set_windows_start_on_login(app_name, enabled, startup_command)
    if selected_platform == "darwin":
        return _set_macos_start_on_login(app_name, enabled, startup_command)
    if selected_platform.startswith("linux") or selected_platform.startswith("freebsd"):
        return _set_linux_start_on_login(app_name, enabled, startup_command)
    return {
        "supported": False,
        "enabled": False,
        "path": "",
        "message": f"Start on login is not supported on {selected_platform}.",
    }


def get_start_on_login_status(app_name, platform=None):
    selected_platform = platform or sys.platform
    if selected_platform.startswith("win"):
        return _windows_start_on_login_status(app_name)
    if selected_platform == "darwin":
        return _macos_start_on_login_status(app_name)
    if selected_platform.startswith("linux") or selected_platform.startswith("freebsd"):
        return _linux_start_on_login_status(app_name)
    return {
        "supported": False,
        "enabled": False,
        "path": "",
        "message": f"Start on login is not supported on {selected_platform}.",
    }
