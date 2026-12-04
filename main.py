import argparse
import json
import os
import sys
import time
from PyQt5.QtCore import QEvent, QObject, Qt, QTimer
from PyQt5.QtWidgets import QApplication

from common import APP_NAME, APP_VERSION, Config, Log, Saver
from common.autostart import (
    build_startup_command,
    get_start_on_login_status,
    set_start_on_login,
)
from common.logging_setup import setup_logging
from common.platform_paths import resolve_default_app_directory
from ui import MainWindow
from ui.const import (
    DEFAULT_BOARD_HEADING_FONT_FAMILY,
    DEFAULT_CARD_FONT_SCALE,
    DEFAULT_MENU_SCALE,
    DEFAULT_UI_FONT_SCALE,
    clampCardFontScale,
    clampMenuScale,
    clampUiFontScale,
    setActiveBoardHeadingFontFamily,
    setActiveStylePreset,
    setActiveTheme,
    setActiveUiFontScale,
    setActiveUiTextColor,
)
from ui.utils import getApplicationIcon


APP_START_PERF = time.perf_counter()


def _cliValue(flag):
    args = sys.argv[1:]
    for idx, current in enumerate(args):
        if current == flag and idx + 1 < len(args):
            return str(args[idx + 1] or "").strip()
    return ""


def _applyRuntimeOverrideEnvFromArgv():
    mappings = {
        "--app-dir": "KANBANPMS_APP_DIR_OVERRIDE",
        "--data-dir": "KANBANPMS_DATA_DIR_OVERRIDE",
        "--backup-dir": "KANBANPMS_BACKUP_DIR_OVERRIDE",
    }
    for flag, env_name in mappings.items():
        value = _cliValue(flag)
        if value:
            os.environ[env_name] = os.path.abspath(value)


def _resolveAppDirectory():
    override = str(os.environ.get("KANBANPMS_APP_DIR_OVERRIDE", "") or "").strip()
    if override:
        return os.path.abspath(override)
    return resolve_default_app_directory(APP_NAME)


def _parseCliArgs(argv):
    parser = argparse.ArgumentParser(description="KanbanPMS")
    parser.add_argument("--app-dir")
    parser.add_argument("--data-dir")
    parser.add_argument("--backup-dir")
    parser.add_argument("--benchmark-category")
    parser.add_argument("--benchmark-board")
    parser.add_argument("--benchmark-out")
    parser.add_argument("--start-hidden", action="store_true")
    return parser.parse_args(argv)


_applyRuntimeOverrideEnvFromArgv()
APP_DIRECTORY = _resolveAppDirectory()
IS_DEVELOPMENT = os.environ.get("KANBANPMS_ENV", "prod").strip().lower() in {
    "dev",
    "development",
    "debug",
}
setup_logging(APP_DIRECTORY, development=IS_DEVELOPMENT)


##
# Configs & AppWide Settings
##
class App:
    def __init__(self):
        self.config = Config()
        self.log = Log
        self.css = None
        self.qss = None
        self.menu_scale_listeners = []
        self.card_font_scale_listeners = []
        self.theme_listeners = []
        self.style_preset_listeners = []
        self.ui_font_scale_listeners = []
        self.ui_text_color_listeners = []
        self.board_heading_font_family_listeners = []
        self.backup_directory_listeners = []
        self.backup_status_listeners = []
        self.global_column_type_catalog_listeners = []
        self.desktop_integration_listeners = []
        self._loadRuntimeStateFromConfig()
        self.log.info(
            "App initialized",
            extra={
                "event": "app.start",
                "result": "initialized",
                "path": self.config.config_path.filename(),
                "category": "global",
                "details": (
                    f"version={APP_VERSION};theme={self.theme};style_preset={self.style_preset};"
                    f"menu_scale={self.menu_scale};card_font_scale={self.card_font_scale};"
                    f"ui_font_scale={self.ui_font_scale};ui_text_color={self.ui_text_color or 'default'};"
                    f"board_heading_font={self.board_heading_font_family or 'default'};"
                    f"data_dir={self.getDataDirectory()};backup_dir={self.getBackupDirectory()};"
                    f"close_to_tray={self.close_to_tray};start_on_startup={self.start_on_startup}"
                ),
            },
        )

    def _runAppearanceChange(self, callback):
        qapp = QApplication.instance()
        if qapp is None:
            return callback()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        qapp.processEvents()
        try:
            return callback()
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def _loadRuntimeStateFromConfig(self):
        self.theme = setActiveTheme(self.config.getTheme())
        self.style_preset = setActiveStylePreset(self.config.getStylePreset())
        self.ui_font_scale = setActiveUiFontScale(self.config.getUiFontScale())
        self.ui_text_color = setActiveUiTextColor(self.config.getUiTextColor())
        self.board_heading_font_family = setActiveBoardHeadingFontFamily(
            self.config.getBoardHeadingFontFamily()
        )
        self.menu_scale = clampMenuScale(self.config.getMenuScale())
        self.card_font_scale = clampCardFontScale(self.config.getCardFontScale())
        self.backup_directory = self.config.getBackupDirectory()
        self.close_to_tray = self.config.getCloseToTray()
        self.start_on_startup = self.config.getStartOnStartup()
        if not hasattr(self, "backup_status"):
            self.backup_status = self._defaultBackupStatus()
        else:
            self.backup_status["backup_directory"] = self.backup_directory
        self.global_column_type_catalog = self.config.getGlobalColumnTypeCatalog()

    def _defaultBackupStatus(self):
        return {
            "state": "never",
            "last_backup_path": "",
            "last_backup_timestamp": None,
            "backup_directory": self.backup_directory,
            "last_reason": "",
            "last_error": "",
        }

    def refreshStylesheets(self):
        self.qss = None
        self.css = None
        qapp = QApplication.instance()
        if qapp is not None:
            qapp.setStyleSheet(self.getAppQss())

    def _notifyConfigReload(self):
        self.refreshStylesheets()
        self.notifyThemeListeners()
        self.notifyStylePresetListeners()
        self.notifyUiFontScaleListeners()
        self.notifyUiTextColorListeners()
        self.notifyBoardHeadingFontFamilyListeners()
        self.notifyMenuScaleListeners()
        self.notifyCardFontScaleListeners()
        self.notifyBackupDirectoryListeners()
        self.notifyBackupStatusListeners()
        self.notifyGlobalColumnTypeCatalogListeners()
        self.notifyDesktopIntegrationListeners()

    def getConfig(self):
        return self.config
    
    def getLogger(self):
        return self.log
    
    def getAppQss(self):
        if not self.qss:
            self.qss = self.config.getStyles()
        return self.qss

    def getMarkdownCss(self):
        if not self.css:
            self.css = self.config.getMdCss()
        return self.css

    def getNewSaver(self, directory):
        return Saver(directory=directory)
    
    def getDataDirectory(self):
        return self.config.getDataDirectory()

    def getConfiguredBackupDirectory(self):
        return self.config.getConfiguredBackupDirectory()

    def getBackupDirectoryResolution(self):
        return self.config.getBackupDirectoryResolution()

    def getBackupDirectory(self):
        return self.backup_directory

    def getBackupStatus(self):
        return dict(self.backup_status)

    def getGlobalColumnTypeCatalog(self):
        return dict(self.global_column_type_catalog)

    def isCloseToTrayEnabled(self):
        return bool(self.close_to_tray)

    def isStartOnStartupEnabled(self):
        return bool(self.start_on_startup)

    def getStartOnLoginStatus(self):
        try:
            return get_start_on_login_status(APP_NAME)
        except Exception as exc:
            return {
                "supported": False,
                "enabled": False,
                "path": "",
                "message": str(exc),
            }

    def getMenuScale(self):
        return self.menu_scale

    def getTheme(self):
        return self.theme

    def getCardFontScale(self):
        return self.card_font_scale

    def getStylePreset(self):
        return self.style_preset

    def getUiFontScale(self):
        return self.ui_font_scale

    def getUiTextColor(self):
        return self.ui_text_color

    def getBoardHeadingFontFamily(self):
        return self.board_heading_font_family

    def registerMenuScaleListener(self, listener):
        if listener not in self.menu_scale_listeners:
            self.menu_scale_listeners.append(listener)

    def registerCardFontScaleListener(self, listener):
        if listener not in self.card_font_scale_listeners:
            self.card_font_scale_listeners.append(listener)

    def registerThemeListener(self, listener):
        if listener not in self.theme_listeners:
            self.theme_listeners.append(listener)

    def registerStylePresetListener(self, listener):
        if listener not in self.style_preset_listeners:
            self.style_preset_listeners.append(listener)

    def registerUiFontScaleListener(self, listener):
        if listener not in self.ui_font_scale_listeners:
            self.ui_font_scale_listeners.append(listener)

    def registerUiTextColorListener(self, listener):
        if listener not in self.ui_text_color_listeners:
            self.ui_text_color_listeners.append(listener)

    def registerBoardHeadingFontFamilyListener(self, listener):
        if listener not in self.board_heading_font_family_listeners:
            self.board_heading_font_family_listeners.append(listener)

    def registerBackupDirectoryListener(self, listener):
        if listener not in self.backup_directory_listeners:
            self.backup_directory_listeners.append(listener)

    def registerBackupStatusListener(self, listener):
        if listener not in self.backup_status_listeners:
            self.backup_status_listeners.append(listener)

    def registerGlobalColumnTypeCatalogListener(self, listener):
        if listener not in self.global_column_type_catalog_listeners:
            self.global_column_type_catalog_listeners.append(listener)

    def registerDesktopIntegrationListener(self, listener):
        if listener not in self.desktop_integration_listeners:
            self.desktop_integration_listeners.append(listener)

    def _unregisterListener(self, listeners, listener):
        while listener in listeners:
            listeners.remove(listener)

    def unregisterMenuScaleListener(self, listener):
        self._unregisterListener(self.menu_scale_listeners, listener)

    def unregisterCardFontScaleListener(self, listener):
        self._unregisterListener(self.card_font_scale_listeners, listener)

    def unregisterThemeListener(self, listener):
        self._unregisterListener(self.theme_listeners, listener)

    def unregisterStylePresetListener(self, listener):
        self._unregisterListener(self.style_preset_listeners, listener)

    def unregisterUiFontScaleListener(self, listener):
        self._unregisterListener(self.ui_font_scale_listeners, listener)

    def unregisterUiTextColorListener(self, listener):
        self._unregisterListener(self.ui_text_color_listeners, listener)

    def unregisterBoardHeadingFontFamilyListener(self, listener):
        self._unregisterListener(self.board_heading_font_family_listeners, listener)

    def unregisterBackupDirectoryListener(self, listener):
        self._unregisterListener(self.backup_directory_listeners, listener)

    def unregisterBackupStatusListener(self, listener):
        self._unregisterListener(self.backup_status_listeners, listener)

    def unregisterGlobalColumnTypeCatalogListener(self, listener):
        self._unregisterListener(self.global_column_type_catalog_listeners, listener)

    def unregisterDesktopIntegrationListener(self, listener):
        self._unregisterListener(self.desktop_integration_listeners, listener)

    def notifyMenuScaleListeners(self):
        for listener in list(self.menu_scale_listeners):
            try:
                listener(self.menu_scale)
            except Exception as e:
                if self.log:
                    self.log.error(f"MenuScaleListener failed: {e}")

    def notifyThemeListeners(self):
        for listener in list(self.theme_listeners):
            try:
                listener(self.theme)
            except Exception as e:
                if self.log:
                    self.log.error(f"ThemeListener failed: {e}")

    def notifyCardFontScaleListeners(self):
        for listener in list(self.card_font_scale_listeners):
            try:
                listener(self.card_font_scale)
            except Exception as e:
                if self.log:
                    self.log.error(f"CardFontScaleListener failed: {e}")

    def notifyStylePresetListeners(self):
        for listener in list(self.style_preset_listeners):
            try:
                listener(self.style_preset)
            except Exception as e:
                if self.log:
                    self.log.error(f"StylePresetListener failed: {e}")

    def notifyUiFontScaleListeners(self):
        for listener in list(self.ui_font_scale_listeners):
            try:
                listener(self.ui_font_scale)
            except Exception as e:
                if self.log:
                    self.log.error(f"UiFontScaleListener failed: {e}")

    def notifyUiTextColorListeners(self):
        for listener in list(self.ui_text_color_listeners):
            try:
                listener(self.ui_text_color)
            except Exception as e:
                if self.log:
                    self.log.error(f"UiTextColorListener failed: {e}")

    def notifyBoardHeadingFontFamilyListeners(self):
        for listener in list(self.board_heading_font_family_listeners):
            try:
                listener(self.board_heading_font_family)
            except Exception as e:
                if self.log:
                    self.log.error(f"BoardHeadingFontFamilyListener failed: {e}")

    def notifyBackupDirectoryListeners(self):
        for listener in list(self.backup_directory_listeners):
            try:
                listener(self.backup_directory)
            except Exception as e:
                if self.log:
                    self.log.error(f"BackupDirectoryListener failed: {e}")

    def notifyBackupStatusListeners(self):
        snapshot = self.getBackupStatus()
        for listener in list(self.backup_status_listeners):
            try:
                listener(snapshot)
            except Exception as e:
                if self.log:
                    self.log.error(f"BackupStatusListener failed: {e}")

    def notifyGlobalColumnTypeCatalogListeners(self):
        for listener in list(self.global_column_type_catalog_listeners):
            try:
                listener(self.global_column_type_catalog)
            except Exception as e:
                if self.log:
                    self.log.error(f"GlobalColumnTypeCatalogListener failed: {e}")

    def notifyDesktopIntegrationListeners(self):
        snapshot = {
            "close_to_tray": bool(self.close_to_tray),
            "start_on_startup": bool(self.start_on_startup),
        }
        for listener in list(self.desktop_integration_listeners):
            try:
                listener(snapshot)
            except Exception as e:
                if self.log:
                    self.log.error(f"DesktopIntegrationListener failed: {e}")

    def setMenuScale(self, scale):
        new_scale = clampMenuScale(scale)
        if abs(new_scale - self.menu_scale) < 0.001:
            return self.menu_scale
        self.menu_scale = new_scale
        self.config.setMenuScale(new_scale)
        self.notifyMenuScaleListeners()
        return self.menu_scale

    def increaseMenuScale(self):
        return self.setMenuScale(self.menu_scale + 0.1)

    def decreaseMenuScale(self):
        return self.setMenuScale(self.menu_scale - 0.1)

    def resetMenuScale(self):
        return self.setMenuScale(DEFAULT_MENU_SCALE)

    def setCardFontScale(self, scale):
        new_scale = clampCardFontScale(scale)
        if abs(new_scale - self.card_font_scale) < 0.001:
            return self.card_font_scale
        self.card_font_scale = new_scale
        self.config.setCardFontScale(new_scale)
        self.notifyCardFontScaleListeners()
        return self.card_font_scale

    def increaseCardFontScale(self):
        return self.setCardFontScale(self.card_font_scale + 0.1)

    def decreaseCardFontScale(self):
        return self.setCardFontScale(self.card_font_scale - 0.1)

    def resetCardFontScale(self):
        return self.setCardFontScale(DEFAULT_CARD_FONT_SCALE)

    def setUiFontScale(self, scale):
        new_scale = setActiveUiFontScale(scale)
        if abs(new_scale - self.ui_font_scale) < 0.001:
            return self.ui_font_scale
        self.ui_font_scale = new_scale
        self.config.setUiFontScale(new_scale)
        self.notifyUiFontScaleListeners()
        return self.ui_font_scale

    def resetUiFontScale(self):
        return self.setUiFontScale(DEFAULT_UI_FONT_SCALE)

    def setUiTextColor(self, color):
        new_color = setActiveUiTextColor(color)
        if new_color == self.ui_text_color:
            return self.ui_text_color
        self.ui_text_color = new_color
        self.config.setUiTextColor(new_color)
        self.notifyUiTextColorListeners()
        return self.ui_text_color

    def clearUiTextColor(self):
        return self.setUiTextColor("")

    def setBoardHeadingFontFamily(self, font_family):
        new_font = setActiveBoardHeadingFontFamily(font_family)
        if new_font == self.board_heading_font_family:
            return self.board_heading_font_family
        self.board_heading_font_family = new_font
        self.config.setBoardHeadingFontFamily(new_font)
        self.notifyBoardHeadingFontFamilyListeners()
        return self.board_heading_font_family

    def resetBoardHeadingFontFamily(self):
        return self.setBoardHeadingFontFamily(DEFAULT_BOARD_HEADING_FONT_FAMILY)

    def setBackupDirectory(self, directory):
        self.config.setBackupDirectory(directory)
        self.backup_directory = self.config.getBackupDirectory()
        self.backup_status["backup_directory"] = self.backup_directory
        self.notifyBackupDirectoryListeners()
        self.notifyBackupStatusListeners()
        return self.backup_directory

    def resetBackupDirectory(self):
        return self.setBackupDirectory(self.config.getDefaultBackupDirectory())

    def setCloseToTray(self, enabled):
        new_value = bool(enabled)
        if new_value == self.close_to_tray:
            return self.close_to_tray
        self.close_to_tray = new_value
        self.config.setCloseToTray(new_value)
        self.notifyDesktopIntegrationListeners()
        return self.close_to_tray

    def _startupCommand(self):
        return build_startup_command(start_hidden=True, script_path=os.path.abspath(__file__))

    def setStartOnStartup(self, enabled):
        new_value = bool(enabled)
        result = set_start_on_login(
            APP_NAME,
            new_value,
            command=self._startupCommand(),
        )
        if not result.get("supported", False):
            raise RuntimeError(result.get("message") or "Start on startup is not supported on this platform.")
        self.start_on_startup = new_value
        self.config.setStartOnStartup(new_value)
        self.notifyDesktopIntegrationListeners()
        return result

    def shouldShowOnboardingTour(self):
        return not self.config.getOnboardingTourCompleted()

    def markOnboardingTourCompleted(self):
        self.config.setOnboardingTourCompleted(True)
        return True

    def clearBackupStatus(self):
        self.backup_status = self._defaultBackupStatus()
        self.notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setBackupStatusFromArchive(self, archive_path, reason=""):
        path = os.path.abspath(str(archive_path or "").strip()) if archive_path else ""
        if not path or not os.path.isfile(path):
            return self.clearBackupStatus()
        self.backup_status = {
            "state": "ok",
            "last_backup_path": path,
            "last_backup_timestamp": os.path.getmtime(path),
            "backup_directory": self.backup_directory,
            "last_reason": str(reason or ""),
            "last_error": "",
        }
        self.notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setBackupStatusFailed(self, error, reason=""):
        self.backup_status["state"] = "failed"
        self.backup_status["backup_directory"] = self.backup_directory
        self.backup_status["last_reason"] = str(reason or "")
        self.backup_status["last_error"] = str(error or "").strip()
        self.notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setGlobalColumnTypeCatalog(self, catalog):
        self.config.setGlobalColumnTypeCatalog(catalog)
        self.global_column_type_catalog = self.config.getGlobalColumnTypeCatalog()
        self.notifyGlobalColumnTypeCatalogListeners()
        return dict(self.global_column_type_catalog)

    def setTheme(self, theme_name):
        def _apply():
            new_theme = setActiveTheme(theme_name)
            if new_theme == self.theme:
                return self.theme
            self.theme = new_theme
            self.config.setTheme(new_theme)
            self.notifyThemeListeners()
            return self.theme

        return self._runAppearanceChange(_apply)

    def setStylePreset(self, style_preset):
        def _apply():
            new_style_preset = setActiveStylePreset(style_preset)
            if new_style_preset == self.style_preset:
                return self.style_preset
            self.style_preset = new_style_preset
            self.config.setStylePreset(new_style_preset)
            self.notifyStylePresetListeners()
            return self.style_preset

        return self._runAppearanceChange(_apply)

    def replaceConfig(self, snapshot):
        self.config.replaceConfig(snapshot)
        self._loadRuntimeStateFromConfig()
        self._notifyConfigReload()
        return self.config.getConfigSnapshot()

    def reloadConfigFromDisk(self):
        self.config.reloadConfigFromDisk()
        self._loadRuntimeStateFromConfig()
        self._notifyConfigReload()
        return self.config.getConfigSnapshot()
##
# Init the SingleTons
##
GApp = App()  # global App wide settings and stuff



#
# Event: Press Esc key removes all the focus from widgets.
#
class EscapeClearFocusFilter(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            if QApplication.activeModalWidget() or QApplication.activePopupWidget():
                return False
            widget = QApplication.focusWidget()
            if widget:
                widget.clearFocus()
                return True  # prevent further processing of Esc key
        return False  # continue normal processing

##
# Init Application
##
def initApplication():
    app = QApplication(sys.argv)
    app.instance().installEventFilter(EscapeClearFocusFilter())
    app.setWindowIcon(getApplicationIcon())
    app.setStyleSheet(GApp.getAppQss())
    return app


class BenchmarkSession(QObject):
    POLL_INTERVAL_MS = 25
    TIMEOUT_MS = 60000

    def __init__(self, qapp, window, args):
        super().__init__(window)
        self.qapp = qapp
        self.window = window
        self.args = args
        self.category = str(args.benchmark_category or "").strip()
        self.board_name = str(args.benchmark_board or "").strip()
        self.output_path = os.path.abspath(str(args.benchmark_out or "").strip())
        self.workspace_load_ms = None
        self.window_shown_ms = None
        self.completed = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timeout_timer = QTimer(self)
        self.timeout_timer.setSingleShot(True)
        self.timeout_timer.timeout.connect(lambda: self._fail("Timed out waiting for board readiness"))

    def start(self):
        if not self.category or not self.board_name or not self.output_path:
            self._fail("Benchmark mode requires category, board, and output path")
            return
        self.window_shown_ms = int((time.perf_counter() - APP_START_PERF) * 1000)
        self._selectCategory()
        self.timer.start(self.POLL_INTERVAL_MS)
        self.timeout_timer.start(self.TIMEOUT_MS)

    def _selectCategory(self):
        if hasattr(self.window, "btns_category"):
            self.window.btns_category.selectFolder(self.category)
        else:
            self.window.handlerButtonClick(self.category)

    def _getTargetBoard(self):
        panel = self.window.getOrCreatePanel(self.category)
        self.window.right_panel = panel
        self.window.right_stack.setCurrentWidget(panel)
        for board in getattr(getattr(panel, "bui_man", None), "boards", []):
            if getattr(board, "title", "") == self.board_name:
                return panel, board
        return panel, None

    def _write(self, payload):
        directory = os.path.dirname(self.output_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def _loadedCounts(self):
        workspace_root = os.path.abspath(str(self.window.app.getDataDirectory() or "").strip())
        category_count = 0
        board_count = 0
        if os.path.isdir(workspace_root):
            for entry in os.scandir(workspace_root):
                if not entry.is_dir():
                    continue
                category_name = str(entry.name or "").strip()
                if not category_name or category_name.startswith("_"):
                    continue
                category_board_count = len(
                    [
                        name
                        for name in os.listdir(entry.path)
                        if name.lower().endswith(".json")
                    ]
                )
                if category_board_count <= 0:
                    continue
                category_count += 1
                board_count += category_board_count
        return category_count, board_count

    def _finish(self, board_ready_ms):
        if self.completed:
            return
        self.completed = True
        self.timer.stop()
        self.timeout_timer.stop()
        loaded_category_count, loaded_board_count = self._loadedCounts()
        self._write(
            {
                "workspace_load_ms": int(self.workspace_load_ms or 0),
                "window_shown_ms": int(self.window_shown_ms or 0),
                "board_ready_ms": int(board_ready_ms),
                "workspace": self.window.app.getDataDirectory(),
                "category": self.category,
                "board_name": self.board_name,
                "loaded_category_count": int(loaded_category_count),
                "loaded_board_count": int(loaded_board_count),
            }
        )
        self.qapp.quit()

    def _fail(self, message):
        if self.completed:
            return
        self.completed = True
        self.timer.stop()
        self.timeout_timer.stop()
        loaded_category_count, loaded_board_count = self._loadedCounts()
        self._write(
            {
                "workspace_load_ms": int(self.workspace_load_ms or 0),
                "window_shown_ms": int(self.window_shown_ms or 0),
                "board_ready_ms": None,
                "workspace": self.window.app.getDataDirectory(),
                "category": self.category,
                "board_name": self.board_name,
                "loaded_category_count": int(loaded_category_count),
                "loaded_board_count": int(loaded_board_count),
                "error": str(message or "benchmark failed"),
            }
        )
        self.qapp.quit()

    def _poll(self):
        self._selectCategory()
        panel, board = self._getTargetBoard()
        panel_loaded = bool(
            getattr(panel, "_load_thread_finished", False)
            and getattr(panel, "_loaded_board_ui_finished", False)
        )
        if self.workspace_load_ms is None and (panel_loaded or board is not None):
            self.workspace_load_ms = int((time.perf_counter() - APP_START_PERF) * 1000)
        if board is None:
            if getattr(panel, "_is_loading", False):
                return
            self._fail(f'Board "{self.board_name}" was not found in category "{self.category}"')
            return
        if hasattr(board, "requestHydration"):
            board.requestHydration(reason="benchmark", explicit=True)
        if hasattr(board, "isHydrated") and board.isHydrated():
            self._finish(int((time.perf_counter() - APP_START_PERF) * 1000))

# #
# EntryPoint:
##
if __name__ == "__main__":
    args = _parseCliArgs(sys.argv[1:])
    app = initApplication()
    GApp.getLogger().info(
        "Application startup",
        extra={
            "event": "app.start",
            "path": APP_DIRECTORY,
            "result": "ok",
            "category": "global",
            "details": f"version={APP_VERSION}",
        },
    )
    app.aboutToQuit.connect(
        lambda: GApp.getLogger().info("Application shutdown", extra={"event": "app.shutdown"})
    )
    window = MainWindow(parent=None, app=GApp)
    window._suppress_onboarding_tour = bool(args.benchmark_category or args.benchmark_board or args.benchmark_out)
    if args.start_hidden and window.canHideToTray():
        window.hideToTray()
    else:
        window.show()
    app.processEvents()
    if args.benchmark_category or args.benchmark_board or args.benchmark_out:
        window._benchmark_session = BenchmarkSession(app, window, args)
        QTimer.singleShot(0, window._benchmark_session.start)
    sys.exit(app.exec_())


