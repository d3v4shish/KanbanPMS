import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PyQt5.QtCore import QEvent, QRect, QSize, Qt
from PyQt5.QtGui import QFont, QKeyEvent, QKeySequence
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtTest import QTest

from common import APP_NAME
from common.common import defaultColumnTypeCatalog, getResolvedColumnTypeEntry
from ui.KanbanApp import KanbanApp
from ui.KanbanBoard import CollapsibleKanbanBoard
from ui.KanbanTask import DraggableTask, TaskPreviewWidget, prepareBoardTaskViews
from ui.VimiumHints import VimHintOverlay, generateHintCodes
from ui.CustomWidget import Title
from ui.const import getColumnFrameStyle, getColumnMenuBarStyle, getSettingsDialogStyle, getTaskCardStyle, getTaskMetadataChipStyle
from ui.dialogs import GlobalColumnTypesDialog, SettingsDialog
from ui.MainWindow import MainWindow


class _DummyLogger:
    def info(self, *_args, **_kwargs):
        return None

    def warning(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None


class _DummyConfig:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.config_path = self
        self.snapshot = {
            "Theme": "matte",
            "StylePreset": "default",
            "MenuScale": 1.0,
            "CardFontScale": 1.0,
            "UiFontScale": 1.0,
            "UiTextColor": "",
            "BoardHeadingFontFamily": "",
            "BackupDirectory": os.path.join(self.data_dir, "backups"),
            "CloseToTray": False,
            "StartOnStartup": False,
            "OnboardingTourCompleted": False,
            "GlobalColumnTypeCatalog": defaultColumnTypeCatalog(),
            "Categories": ["Urgent"],
        }

    def getCategoryBoardSort(self, _category):
        return {"mode": "manual", "selected_column_name": ""}

    def getCategories(self):
        return list(self.snapshot.get("Categories", []))

    def setCategories(self, categories):
        self.snapshot["Categories"] = list(categories)

    def filename(self):
        return os.path.join(self.data_dir, "config.json")

    def getConfigSnapshot(self):
        return dict(self.snapshot)

    def validateConfigSnapshot(self, snapshot):
        normalized = dict(self.snapshot)
        normalized.update(snapshot or {})
        return normalized

    def getStylesFilePath(self):
        return os.path.join(self.data_dir, "styles.qss")

    def getMdCssFilePath(self):
        return os.path.join(self.data_dir, "markdown.css")

    def getConfiguredBackupDirectory(self):
        return self.snapshot.get(
            "BackupDirectory", os.path.join(self.data_dir, "backups")
        )

    def getBackupDirectoryResolution(self):
        configured = self.getConfiguredBackupDirectory()
        return {
            "configured": configured,
            "default": os.path.join(self.data_dir, "backups"),
            "effective": configured,
            "fallback_used": False,
        }

    def getGlobalColumnTypeCatalog(self):
        return dict(self.snapshot.get("GlobalColumnTypeCatalog", defaultColumnTypeCatalog()))

    def getOnboardingTourCompleted(self):
        return bool(self.snapshot.get("OnboardingTourCompleted", False))

    def setOnboardingTourCompleted(self, enabled):
        self.snapshot["OnboardingTourCompleted"] = bool(enabled)


class _DummySaver:
    def __init__(self, directory):
        self.directory = directory

    def load(self):
        return []

    def setBoardName(self, *_args, **_kwargs):
        return None

    def save(self, *_args, **_kwargs):
        return None

    def path(self):
        return self.directory


class _DummyApp:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.config = _DummyConfig(data_dir)
        self.theme = "matte"
        self.style_preset = "default"
        self.menu_scale = 1.0
        self.card_font_scale = 1.0
        self.ui_font_scale = 1.0
        self.ui_text_color = ""
        self.board_heading_font_family = ""
        self.backup_directory = self.config.getConfiguredBackupDirectory()
        self.close_to_tray = bool(self.config.snapshot.get("CloseToTray", False))
        self.start_on_startup = bool(self.config.snapshot.get("StartOnStartup", False))
        self.backup_status = {
            "state": "never",
            "last_backup_path": "",
            "last_backup_timestamp": None,
            "backup_directory": self.backup_directory,
            "last_reason": "",
            "last_error": "",
        }
        self.backup_status_listeners = []
        self.global_column_type_catalog = self.config.getGlobalColumnTypeCatalog()

    def getLogger(self):
        return _DummyLogger()

    def getNewSaver(self, directory):
        return _DummySaver(directory)

    def registerMenuScaleListener(self, _listener):
        return None

    def registerCardFontScaleListener(self, _listener):
        return None

    def registerThemeListener(self, _listener):
        return None

    def registerStylePresetListener(self, _listener):
        return None

    def registerUiFontScaleListener(self, _listener):
        return None

    def registerUiTextColorListener(self, _listener):
        return None

    def registerBoardHeadingFontFamilyListener(self, _listener):
        return None

    def registerBackupDirectoryListener(self, _listener):
        return None

    def registerBackupStatusListener(self, listener):
        if listener not in self.backup_status_listeners:
            self.backup_status_listeners.append(listener)

    def unregisterBackupStatusListener(self, listener):
        while listener in self.backup_status_listeners:
            self.backup_status_listeners.remove(listener)

    def registerGlobalColumnTypeCatalogListener(self, _listener):
        return None

    def getMenuScale(self):
        return self.menu_scale

    def getCardFontScale(self):
        return self.card_font_scale

    def getTheme(self):
        return self.theme

    def getStylePreset(self):
        return self.style_preset

    def getUiFontScale(self):
        return self.ui_font_scale

    def getUiTextColor(self):
        return self.ui_text_color

    def getBoardHeadingFontFamily(self):
        return self.board_heading_font_family

    def getConfig(self):
        return self.config

    def getDataDirectory(self):
        return self.data_dir

    def getConfiguredBackupDirectory(self):
        return self.backup_directory

    def getBackupDirectoryResolution(self):
        return self.config.getBackupDirectoryResolution()

    def getBackupDirectory(self):
        return self.backup_directory

    def getBackupStatus(self):
        return dict(self.backup_status)

    def getGlobalColumnTypeCatalog(self):
        return dict(self.global_column_type_catalog)

    def isCloseToTrayEnabled(self):
        return self.close_to_tray

    def isStartOnStartupEnabled(self):
        return self.start_on_startup

    def getStartOnLoginStatus(self):
        return {
            "supported": True,
            "enabled": self.start_on_startup,
            "path": os.path.join(self.data_dir, "autostart"),
            "message": "test autostart status",
        }

    def getMarkdownCss(self):
        return ""

    def setTheme(self, theme):
        self.theme = theme

    def setStylePreset(self, preset):
        self.style_preset = preset

    def setMenuScale(self, scale):
        self.menu_scale = scale

    def setCardFontScale(self, scale):
        self.card_font_scale = scale

    def setUiFontScale(self, scale):
        self.ui_font_scale = scale

    def setUiTextColor(self, color):
        self.ui_text_color = color

    def clearUiTextColor(self):
        self.ui_text_color = ""

    def setBoardHeadingFontFamily(self, font_family):
        self.board_heading_font_family = font_family

    def setBackupDirectory(self, directory):
        self.backup_directory = directory
        self.config.snapshot["BackupDirectory"] = directory
        self.backup_status["backup_directory"] = directory
        return directory

    def setCloseToTray(self, enabled):
        self.close_to_tray = bool(enabled)
        self.config.snapshot["CloseToTray"] = self.close_to_tray
        return self.close_to_tray

    def setStartOnStartup(self, enabled):
        self.start_on_startup = bool(enabled)
        self.config.snapshot["StartOnStartup"] = self.start_on_startup
        return {
            "supported": True,
            "enabled": self.start_on_startup,
            "path": os.path.join(self.data_dir, "autostart"),
            "message": "test autostart updated",
        }

    def shouldShowOnboardingTour(self):
        return not self.config.getOnboardingTourCompleted()

    def markOnboardingTourCompleted(self):
        self.config.setOnboardingTourCompleted(True)
        return True

    def resetBackupDirectory(self):
        return self.setBackupDirectory(os.path.join(self.data_dir, "backups"))

    def _notifyBackupStatusListeners(self):
        snapshot = self.getBackupStatus()
        for listener in list(self.backup_status_listeners):
            listener(snapshot)

    def clearBackupStatus(self):
        self.backup_status = {
            "state": "never",
            "last_backup_path": "",
            "last_backup_timestamp": None,
            "backup_directory": self.backup_directory,
            "last_reason": "",
            "last_error": "",
        }
        self._notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setBackupStatusFromArchive(self, archive_path, reason=""):
        self.backup_status = {
            "state": "ok",
            "last_backup_path": archive_path,
            "last_backup_timestamp": os.path.getmtime(archive_path),
            "backup_directory": self.backup_directory,
            "last_reason": reason,
            "last_error": "",
        }
        self._notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setBackupStatusFailed(self, error, reason=""):
        self.backup_status["state"] = "failed"
        self.backup_status["backup_directory"] = self.backup_directory
        self.backup_status["last_reason"] = reason
        self.backup_status["last_error"] = str(error)
        self._notifyBackupStatusListeners()
        return self.getBackupStatus()

    def setGlobalColumnTypeCatalog(self, catalog):
        self.global_column_type_catalog = dict(catalog)
        self.config.snapshot["GlobalColumnTypeCatalog"] = dict(catalog)
        return dict(self.global_column_type_catalog)

    def replaceConfig(self, snapshot):
        normalized = self.config.validateConfigSnapshot(snapshot)
        self.config.snapshot = dict(normalized)
        self.theme = normalized.get("Theme", self.theme)
        self.style_preset = normalized.get("StylePreset", self.style_preset)
        self.menu_scale = normalized.get("MenuScale", self.menu_scale)
        self.card_font_scale = normalized.get("CardFontScale", self.card_font_scale)
        self.ui_font_scale = normalized.get("UiFontScale", self.ui_font_scale)
        self.ui_text_color = normalized.get("UiTextColor", self.ui_text_color)
        self.board_heading_font_family = normalized.get(
            "BoardHeadingFontFamily",
            self.board_heading_font_family,
        )
        self.backup_directory = normalized.get("BackupDirectory", self.backup_directory)
        self.close_to_tray = bool(normalized.get("CloseToTray", self.close_to_tray))
        self.start_on_startup = bool(normalized.get("StartOnStartup", self.start_on_startup))
        self.global_column_type_catalog = dict(
            normalized.get("GlobalColumnTypeCatalog", self.global_column_type_catalog)
        )
        return dict(self.config.snapshot)

    def reloadConfigFromDisk(self):
        return dict(self.config.snapshot)


class _TrackingDummyApp(_DummyApp):
    def __init__(self, data_dir):
        super().__init__(data_dir)
        self.theme_listeners = []
        self.style_preset_listeners = []
        self.ui_font_scale_listeners = []
        self.ui_text_color_listeners = []

    def _register(self, listeners, listener):
        if listener not in listeners:
            listeners.append(listener)

    def _unregister(self, listeners, listener):
        while listener in listeners:
            listeners.remove(listener)

    def registerThemeListener(self, listener):
        self._register(self.theme_listeners, listener)

    def unregisterThemeListener(self, listener):
        self._unregister(self.theme_listeners, listener)

    def registerStylePresetListener(self, listener):
        self._register(self.style_preset_listeners, listener)

    def unregisterStylePresetListener(self, listener):
        self._unregister(self.style_preset_listeners, listener)

    def registerUiFontScaleListener(self, listener):
        self._register(self.ui_font_scale_listeners, listener)

    def unregisterUiFontScaleListener(self, listener):
        self._unregister(self.ui_font_scale_listeners, listener)

    def registerUiTextColorListener(self, listener):
        self._register(self.ui_text_color_listeners, listener)

    def unregisterUiTextColorListener(self, listener):
        self._unregister(self.ui_text_color_listeners, listener)


class UiLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        app = QApplication.instance()
        if app is not None:
            app.closeAllWindows()
            app.processEvents()

    def test_kanban_app_builds_menu_row_and_search_row(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    self.assertEqual(panel.btn_file_menu.text(), "File")
                    self.assertEqual(panel.btn_category_menu.text(), "Category")
                    self.assertEqual(panel.btn_view_menu.text(), "View")
                    self.assertEqual(panel.btn_style_menu.text(), "Style")
                    self.assertEqual(panel.btn_help_menu.text(), "Help")
                    self.assertTrue(panel.menu_row_host.isWidgetType())
                    self.assertTrue(panel.toolbar_row_host.isWidgetType())
                    self.assertEqual(panel.input_search.placeholderText(), "Search boards, columns, cards")
                    self.assertEqual(panel.btn_add_board_toolbar.toolTip(), "Add Board (Ctrl+N)")
                    self.assertIn("Expand All Boards (", panel.btn_expand_all_toolbar.toolTip())
                    self.assertIn("Collapse All Boards (", panel.btn_collapse_all_toolbar.toolTip())
                    self.assertIn("priority", panel.cmb_priority_filter.toolTip().lower())
                    self.assertIn("due", panel.cmb_due_filter.toolTip().lower())
                    self.assertEqual(panel.action_start_tour.text(), "Start Tour")
                    self.assertIn("guided tour", panel.action_start_tour.toolTip())
                    self.assertEqual(panel.lbl_backup_status.text(), "Backup pending")
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_portrait_toolbar_reflows_without_outer_horizontal_scroll(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1080, 900)
                    panel.show()
                    panel.setCompactLayout(True)
                    panel.addBoard(
                        "Portrait",
                        board_payload={
                            "board_name": "Portrait",
                            "board_id": "portrait",
                            "columns": [
                                {"column_name": name, "tasks": []}
                                for name in ("Todo", "In Progress", "Review", "Done")
                            ],
                        },
                    )
                    QApplication.processEvents()
                    board = panel.bui_man.boards[0]
                    board._refreshLayout()
                    QApplication.processEvents()

                    self.assertTrue(panel.isCompactLayout())
                    self.assertTrue(panel.toolbar_secondary_host.isVisible())
                    self.assertGreaterEqual(panel.layout_top_secondary.count(), 6)
                    self.assertEqual(panel.scroll_area.horizontalScrollBarPolicy(), Qt.ScrollBarAlwaysOff)
                    self.assertGreater(board.body_container.horizontalScrollBar().maximum(), 0)
                    self.assertTrue(board.title_bar.btn_move_up.isHidden())
                    self.assertTrue(board.title_bar.btn_move_down.isHidden())
                    self.assertIn(board.title_bar.action_move_up, board.title_bar.menu.actions())

                    panel.setCompactLayout(False)
                    self.assertFalse(panel.toolbar_secondary_host.isVisible())
                    self.assertFalse(board.title_bar.btn_move_up.isHidden())
                    self.assertFalse(board.title_bar.btn_move_down.isHidden())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_initial_window_geometry_and_sidebar_are_portrait_safe(self):
        class _PortraitScreen:
            def availableGeometry(self):
                return QRect(0, 0, 1080, 1920)

            def size(self):
                return QSize(1080, 1920)

        with patch.object(QApplication, "primaryScreen", return_value=_PortraitScreen()):
            geometry = MainWindow.getInitialWindowGeometry()
        self.assertEqual(geometry.width(), 1048)
        self.assertEqual(geometry.height(), 960)
        self.assertEqual(geometry.x(), 16)
        self.assertEqual(geometry.y(), 480)

        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    window.resize(1080, 900)
                    QApplication.processEvents()
                    self.assertTrue(window.isCompactLayout())
                    self.assertFalse(window.splitter.left_visible)
                    self.assertEqual(window.splitter.sizes()[0], 0)
                    window.toggleSidebar()
                    self.assertTrue(window.splitter.left_visible)
                    window.applyResponsiveLayout(1300)
                    QApplication.processEvents()
                    self.assertFalse(window.isCompactLayout())
                finally:
                    window.close()
                    window.deleteLater()

    def test_pending_onboarding_retry_is_cancelled_with_window(self):
        from PyQt5.QtCore import QCoreApplication
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                panel = MagicMock()
                panel._is_loading = False
                window.maybeStartOnboardingTour(panel)
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                QTest.qWait(300)

    def test_main_window_starts_onboarding_after_loaded_panel_once(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    with patch("ui.MainWindow.QTimer.singleShot", side_effect=lambda _ms, callback: callback()), patch.object(window, "_scheduleOwnedCallback", side_effect=lambda _ms, callback: callback()):
                        window.show()
                        QApplication.processEvents()
                    panel = window.currentKanbanPanel()
                    QApplication.processEvents()
                    self.assertIsNotNone(window.onboarding_tour)
                    self.assertTrue(window.onboarding_tour.isActive())
                    window.onboarding_tour.closeTour()
                    QApplication.processEvents()
                    self.assertTrue(app.getConfig().getOnboardingTourCompleted())
                    self.assertFalse(window.maybeStartOnboardingTour(panel))
                finally:
                    window.close()
                    window.deleteLater()

    def test_help_menu_replays_completed_onboarding_tour(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            app.markOnboardingTourCompleted()
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    window.show()
                    QApplication.processEvents()
                    panel = window.currentKanbanPanel()
                    self.assertFalse(window.maybeStartOnboardingTour(panel))
                    panel.action_start_tour.trigger()
                    QApplication.processEvents()
                    self.assertIsNotNone(window.onboarding_tour)
                    self.assertTrue(window.onboarding_tour.isActive())
                    window.onboarding_tour.closeTour()
                finally:
                    window.close()
                    window.deleteLater()

    def test_onboarding_add_card_step_falls_back_to_add_board_without_cards(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    window.show()
                    QApplication.processEvents()
                    panel = window.currentKanbanPanel()
                    self.assertIsNone(panel.firstAddCardTarget())
                    self.assertIs(window._addCardTourTarget(), panel.btn_add_board_toolbar)
                finally:
                    window.close()
                    window.deleteLater()

    def test_kanban_app_shows_existing_backup_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            archive_path = os.path.join(temp_dir, "backup.zip")
            with open(archive_path, "wb") as handle:
                handle.write(b"zip")
            app.setBackupStatusFromArchive(archive_path, reason="scheduled")
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    self.assertIn("Backed up", panel.lbl_backup_status.text())
                    self.assertIn(archive_path, panel.lbl_backup_status.toolTip())
                    self.assertIn(app.getBackupDirectory(), panel.lbl_backup_status.toolTip())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_kanban_app_exposes_core_shortcuts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    self.assertEqual(panel.action_add_board.shortcut().toString(), "Ctrl+N")
                    self.assertEqual(panel.action_save_all.shortcut().toString(), "Ctrl+S")
                    self.assertEqual(panel.action_import_data.shortcut().toString(), "Ctrl+Shift+I")
                    self.assertEqual(panel.action_export_data.shortcut().toString(), "Ctrl+Shift+E")
                    self.assertEqual(panel.action_toggle_sidebar.shortcut().toString(), "Ctrl+B")
                    self.assertEqual(panel.action_settings.shortcut().toString(), "Ctrl+,")
                    self.assertEqual(panel.search_shortcut.key().toString(), "Ctrl+F")
                    self.assertEqual(panel.add_card_shortcut.key().toString(), "Ctrl+Shift+N")
                    self.assertEqual(panel.action_vim_navigation_mode.shortcut(), QKeySequence("Ctrl+Alt+V"))
                    self.assertEqual(panel.action_expand_selected_board.shortcut(), QKeySequence("Ctrl+Alt+Down"))
                    self.assertEqual(panel.action_collapse_selected_board.shortcut(), QKeySequence("Ctrl+Alt+Up"))
                    self.assertEqual(
                        panel.action_expand_all_boards.shortcut(),
                        QKeySequence("Ctrl+Shift+Alt+Down"),
                    )
                    self.assertEqual(
                        panel.action_collapse_all_boards.shortcut(),
                        QKeySequence("Ctrl+Shift+Alt+Up"),
                    )
                    self.assertEqual(panel.action_minimize_window.shortcut(), QKeySequence("Ctrl+Alt+M"))
                    self.assertEqual(
                        panel.action_toggle_maximize_window.shortcut(),
                        QKeySequence("Ctrl+Alt+Return"),
                    )
                    self.assertIn("Ctrl+N", panel.btn_add_board_toolbar.toolTip())
                    self.assertIn("Ctrl+F", panel.input_search.toolTip())
                    self.assertIn("Ctrl+", panel.btn_expand_all_toolbar.toolTip())
                    self.assertIn("Ctrl+", panel.btn_collapse_all_toolbar.toolTip())
                    self.assertFalse(hasattr(panel, "sidebar_shortcut"))
                    self.assertFalse(hasattr(panel, "save_shortcut"))
                    self.assertFalse(hasattr(panel, "add_board_shortcut"))
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_codes_are_deterministic_and_prefix_safe(self):
        self.assertEqual(generateHintCodes(3), ["a", "s", "d"])
        codes = generateHintCodes(30)
        self.assertEqual(len(codes), 30)
        self.assertEqual(len(set(codes)), 30)
        self.assertTrue(all(len(code) == 2 for code in codes))
        for code in codes:
            self.assertFalse(any(other != code and other.startswith(code) for other in codes))

    def test_vim_hint_overlay_places_label_inside_target_rect(self):
        host = QWidget()
        target = QWidget(host)
        try:
            host.resize(320, 220)
            target.setGeometry(80, 60, 120, 48)
            host.show()
            QApplication.processEvents()

            overlay = VimHintOverlay(host)
            self.assertTrue(overlay.start([{"widget": target, "rect": QRect(80, 60, 120, 48)}]))

            label_geometry = overlay.labelGeometries()[0]
            self.assertTrue(label_geometry.intersects(QRect(80, 60, 120, 48)))
            self.assertGreaterEqual(label_geometry.left(), 80)
            self.assertGreaterEqual(label_geometry.top(), 60)
        finally:
            host.close()
            host.deleteLater()
            QApplication.processEvents()

    def test_vim_navigation_selects_and_expands_boards(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Alpha", column_data=[])
                    panel.addBoard("Bravo", column_data=[])
                    panel.resize(900, 500)
                    panel.show()
                    QApplication.processEvents()

                    first, second = panel.bui_man.boards
                    panel.setVimNavigationMode(True)

                    self.assertIs(panel.keyboard_selected_board, first)
                    self.assertTrue(bool(first.property("keyboardSelected")))

                    self.assertTrue(panel.handleVimNavigationKey("j"))
                    self.assertIs(panel.keyboard_selected_board, second)
                    self.assertFalse(bool(first.property("keyboardSelected")))
                    self.assertTrue(bool(second.property("keyboardSelected")))

                    self.assertTrue(panel.handleVimNavigationKey("z"))
                    self.assertTrue(panel.handleVimNavigationKey("c"))
                    self.assertFalse(second.isExpanded())

                    self.assertTrue(panel.handleVimNavigationKey("z"))
                    self.assertTrue(panel.handleVimNavigationKey("o"))
                    self.assertTrue(second.isExpanded())

                    self.assertTrue(panel.handleVimNavigationKey("g"))
                    self.assertTrue(panel.handleVimNavigationKey("g"))
                    self.assertIs(panel.keyboard_selected_board, first)

                    self.assertTrue(panel.handleVimNavigationKey("G"))
                    self.assertIs(panel.keyboard_selected_board, second)

                    panel.setVimNavigationMode(False)
                    self.assertIsNone(panel.keyboard_selected_board)
                    self.assertFalse(bool(second.property("keyboardSelected")))
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_navigation_does_not_intercept_editor_focus(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Alpha", column_data=[])
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)
                    panel.input_search.setFocus()
                    QApplication.processEvents()

                    event = QKeyEvent(QEvent.KeyPress, Qt.Key_J, Qt.NoModifier, "j")
                    self.assertFalse(panel.handleVimNavigationKeyEvent(event))
                    self.assertIs(QApplication.focusWidget(), panel.input_search)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_overlay_collects_focusable_targets_and_activates(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Alpha", column_data=[])
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)

                    self.assertTrue(panel.showHintOverlay())
                    widgets = [target["widget"] for target in panel.hint_overlay.targets()]
                    self.assertIn(panel.input_search, widgets)
                    self.assertIn(panel.cmb_priority_filter, widgets)
                    self.assertIn(panel.btn_add_board_toolbar, widgets)

                    activated_widgets = []
                    panel.hint_overlay.activated.connect(lambda widget: activated_widgets.append(widget))
                    search_target = panel.hint_overlay.targetForWidget(panel.input_search)
                    self.assertIsNotNone(search_target)
                    for char in search_target["code"]:
                        self.assertTrue(panel.hint_overlay.handleKeyText(char))
                    QApplication.processEvents()

                    self.assertFalse(panel.hint_overlay.isActive())
                    self.assertEqual(activated_widgets, [panel.input_search])
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_overlay_excludes_hidden_disabled_and_cancels_on_invalid_input(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Alpha", column_data=[])
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.btn_add_board_toolbar.setEnabled(False)
                    panel.cmb_due_filter.hide()
                    QApplication.processEvents()

                    widgets = [target["widget"] for target in panel.collectHintTargets()]
                    self.assertNotIn(panel.btn_add_board_toolbar, widgets)
                    self.assertNotIn(panel.cmb_due_filter, widgets)

                    self.assertTrue(panel.showHintOverlay())
                    self.assertTrue(panel.hint_overlay.isActive())
                    self.assertTrue(panel.hint_overlay.handleKeyText("!"))
                    self.assertFalse(panel.hint_overlay.isActive())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_card_activation_opens_editor_and_escape_returns_to_vim_mode(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Alpha",
                        column_data=[
                            {"column_name": "Todo", "tasks": [{"text": "Edit by hint"}]},
                        ],
                    )
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)

                    board = panel.bui_man.boards[0]
                    task = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                    self.assertIsInstance(task, DraggableTask)
                    self.assertFalse(task.wgtMarkdownStackedWidget().isEditor())

                    self.assertTrue(panel.activateHintTarget(task))

                    self.assertTrue(task.wgtMarkdownStackedWidget().isEditor())
                    self.assertIs(panel.keyboard_selected_board, board)
                    self.assertTrue(panel.vim_navigation_enabled)
                    self.assertIs(QApplication.focusWidget(), task.getEditor())

                    event = QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, "")
                    self.assertTrue(panel.handleKeyboardNavigationEvent(task.getEditor(), event))

                    self.assertFalse(task.wgtMarkdownStackedWidget().isEditor())
                    self.assertTrue(panel.vim_navigation_enabled)
                    self.assertIs(panel.keyboard_selected_board, board)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_board_title_opens_rename_editor_without_toggling_board(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Alpha", column_data=[])
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)

                    board = panel.bui_man.boards[0]
                    title = board.title_bar.title_edit
                    self.assertIs(title.currentWidget(), title.getViewer())
                    self.assertTrue(board.isExpanded())

                    self.assertTrue(panel.activateHintTarget(title.getViewer()))
                    QApplication.processEvents()

                    self.assertIs(title.currentWidget(), title.getEditor())
                    self.assertIs(QApplication.focusWidget(), title.getEditor())
                    self.assertTrue(board.isExpanded())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_column_title_opens_rename_editor(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Alpha",
                        column_data=[{"column_name": "Todo", "tasks": []}],
                    )
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)

                    column = panel.bui_man.boards[0].getColumnsWidgets()[0]
                    title = column.getMenuBarWidget().title_label
                    self.assertIs(title.currentWidget(), title.getViewer())

                    self.assertTrue(panel.activateHintTarget(title.getViewer()))
                    QApplication.processEvents()

                    self.assertIs(title.currentWidget(), title.getEditor())
                    self.assertIs(QApplication.focusWidget(), title.getEditor())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_vim_hint_card_viewer_resolves_to_single_editable_card_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Alpha",
                        column_data=[
                            {"column_name": "Todo", "tasks": [{"text": "Viewer hint edit"}]},
                        ],
                    )
                    panel.resize(1000, 600)
                    panel.show()
                    QApplication.processEvents()
                    panel.setVimNavigationMode(True)

                    task = panel.bui_man.boards[0].getColumnsWidgets()[0].getTasksWidgets()[0]
                    viewer = task.getViewer()
                    self.assertIs(panel.resolveHintTargetWidget(viewer), task)

                    widgets = [target["widget"] for target in panel.collectHintTargets()]
                    self.assertIn(task, widgets)
                    self.assertNotIn(viewer, widgets)

                    self.assertTrue(panel.activateHintTarget(viewer))
                    QApplication.processEvents()

                    self.assertTrue(task.wgtMarkdownStackedWidget().isEditor())
                    self.assertIs(QApplication.focusWidget(), task.getEditor())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_main_window_omits_custom_title_bar(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    window.resize(1300, 700)
                    window.show()
                    QApplication.processEvents()

                    self.assertFalse(hasattr(window, "title_bar"))
                    self.assertEqual(window.outer_layout.count(), 1)
                    self.assertIs(window.outer_layout.itemAt(0).layout(), window.main_layout)
                    self.assertEqual(window.splitter.geometry().top(), 0)
                finally:
                    window.close()
                    window.deleteLater()

    def test_board_title_bar_controls_are_vertically_centered(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            board = CollapsibleKanbanBoard("Trading", None, _DummyApp(temp_dir), column_data=[])
            try:
                board.resize(1600, 80)
                board.show()
                QApplication.processEvents()

                title_bar = board.title_bar
                title_center = title_bar.title_edit.geometry().center().y()
                button_center = title_bar.btn_toggle_visibility.geometry().center().y()
                summary_center = title_bar.summary_total.geometry().center().y()

                self.assertLessEqual(abs(title_center - button_center), 1)
                self.assertLessEqual(abs(title_center - summary_center), 1)
                self.assertGreater(title_bar.title_edit.height(), title_bar.btn_toggle_visibility.height())
                self.assertLessEqual(title_bar.height(), 54)
                self.assertLessEqual(
                    title_bar.title_edit.height(),
                    title_bar.btn_toggle_visibility.height() + 14,
                )
                self.assertEqual(title_bar.title_edit.getViewer().geometry().left(), 0)
                self.assertLessEqual(
                    title_bar.title_edit.geometry().left()
                    + title_bar.title_edit.getViewer().geometry().left()
                    + title_bar.title_edit.getViewer().contentsMargins().left(),
                    72,
                )
                self.assertGreaterEqual(title_bar.title_edit.getViewer().contentsMargins().left(), 8)
                self.assertLessEqual(title_bar.title_edit.getViewer().contentsMargins().left(), 18)
                self.assertGreater(title_bar.title_edit.getViewer().font().letterSpacing(), 0)
            finally:
                board.close()
                board.deleteLater()

    def test_main_window_sets_app_window_title(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    self.assertEqual(window.windowTitle(), APP_NAME)
                finally:
                    window.close()
                    window.deleteLater()

    def test_main_window_close_hides_to_tray_when_enabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dummy_app.setCloseToTray(True)
            with patch("ui.MainWindow.QSystemTrayIcon.isSystemTrayAvailable", return_value=True), patch.object(
                MainWindow, "initCategoryBtnsUi", lambda self: None
            ), patch.object(MainWindow, "initBackupService", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    window.show()
                    QApplication.processEvents()

                    window.close()
                    QApplication.processEvents()

                    self.assertFalse(window.isVisible())
                    self.assertFalse(window._shutdown_started)
                finally:
                    window._force_quit = True
                    window.close()
                    window.deleteLater()

    def test_main_window_close_quits_when_close_to_tray_disabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dummy_app.setCloseToTray(False)
            with patch("ui.MainWindow.QSystemTrayIcon.isSystemTrayAvailable", return_value=True), patch.object(
                MainWindow, "initCategoryBtnsUi", lambda self: None
            ), patch.object(MainWindow, "initBackupService", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    window.show()
                    QApplication.processEvents()

                    window.close()
                    QApplication.processEvents()

                    self.assertTrue(window._shutdown_started)
                    self.assertFalse(window.isVisible())
                finally:
                    window.deleteLater()

    def test_main_window_close_to_tray_falls_back_to_quit_when_tray_unavailable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dummy_app.setCloseToTray(True)
            with patch("ui.MainWindow.QSystemTrayIcon.isSystemTrayAvailable", return_value=False), patch.object(
                MainWindow, "initCategoryBtnsUi", lambda self: None
            ), patch.object(MainWindow, "initBackupService", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    window.show()
                    QApplication.processEvents()

                    window.close()
                    QApplication.processEvents()

                    self.assertTrue(window._shutdown_started)
                    self.assertFalse(window.isVisible())
                finally:
                    window.deleteLater()

    def test_read_only_state_disables_add_board_toolbar_button(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.read_only_mode = True
                    panel.applyReadOnlyState()
                    self.assertFalse(panel.btn_add_board_toolbar.isEnabled())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_read_only_mode_blocks_board_column_and_card_mutations(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Locked Board",
                        board_payload={
                            "board_name": "Locked Board",
                            "board_id": "locked-board",
                            "columns": [{"column_name": "Todo", "tasks": [{"text": "Original"}]}],
                        },
                    )
                    board = panel.bui_man.boards[0]
                    column = board.getColumnsWidgets()[0]
                    task = column.getTasksWidgets()[0]

                    panel.read_only_mode = True
                    panel.applyReadOnlyState()

                    self.assertFalse(board.setTitle("Changed Board"))
                    self.assertFalse(column.setTitle("Changed Column"))
                    self.assertIsNone(board.add_column("Blocked"))
                    self.assertIsNone(column.add_task("Blocked"))
                    self.assertFalse(task.enterEditorMode())
                    self.assertEqual(board.title, "Locked Board")
                    self.assertEqual(column.title, "Todo")
                    self.assertEqual(task.getTaskData()["text"], "Original")
                    self.assertTrue(task.getViewer().isEnabled())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_markdown_viewer_remains_interactive_and_double_click_edits(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Board",
                        board_payload={
                            "board_name": "Board",
                            "board_id": "board",
                            "columns": [{"column_name": "Todo", "tasks": [{"text": "Double click me"}]}],
                        },
                    )
                    task = panel.bui_man.boards[0].getColumnsWidgets()[0].getTasksWidgets()[0]
                    panel.show()
                    QApplication.processEvents()
                    viewer = task.getViewer()
                    QTest.mouseMove(viewer.viewport())
                    self.assertTrue(viewer.isEnabled())
                    QTest.mouseDClick(viewer.viewport(), Qt.LeftButton)
                    QApplication.processEvents()
                    self.assertTrue(task.wgtMarkdownStackedWidget().isEditor())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_category_delete_does_not_remove_data_when_flush_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    window.categories = ["Alpha", "Beta"]
                    target_path = window.getCategoryPath("Alpha")
                    os.makedirs(target_path)
                    panel = MagicMock()
                    panel.flushPendingSaves.return_value = False
                    window.right_panels = {"Alpha": panel}
                    with patch("ui.MainWindow.confirmBox", return_value=True), patch("ui.MainWindow.errorBox"):
                        window.deleteCategory("Alpha")
                    self.assertTrue(os.path.isdir(target_path))
                    self.assertIn("Alpha", window.right_panels)
                    panel.shutdownForClose.assert_not_called()
                finally:
                    window.close()
                    window.deleteLater()

    def test_loaded_boards_are_processed_one_at_a_time_as_collapsed_shells(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    payloads = [
                        {"board_name": "One", "board_id": "one", "columns": [{"column_name": "Todo", "tasks": []}]},
                        {"board_name": "Two", "board_id": "two", "columns": [{"column_name": "Doing", "tasks": []}]},
                        {"board_name": "Three", "board_id": "three", "columns": [{"column_name": "Done", "tasks": []}]},
                    ]

                    panel._is_loading = True
                    panel.addLoadedBoards(payloads)
                    panel.load_board_timer.stop()

                    self.assertEqual(panel._loaded_board_index, 0)
                    self.assertEqual(panel.bui_man.getNumOfBoards(), 0)

                    panel.processNextLoadedBoard()
                    panel.load_board_timer.stop()
                    self.assertEqual(panel._loaded_board_index, 1)
                    self.assertEqual(panel.bui_man.getNumOfBoards(), 1)
                    self.assertFalse(panel.bui_man.boards[0].isHydrated())
                    self.assertFalse(panel.bui_man.boards[0].isExpanded())

                    panel.processNextLoadedBoard()
                    panel.load_board_timer.stop()
                    self.assertEqual(panel._loaded_board_index, 2)
                    self.assertEqual(panel.bui_man.getNumOfBoards(), 2)
                    self.assertFalse(panel.bui_man.boards[1].isHydrated())
                    self.assertFalse(panel.bui_man.boards[1].isExpanded())

                    panel.processNextLoadedBoard()
                    panel.load_board_timer.stop()
                    self.assertEqual(panel._loaded_board_index, 3)
                    self.assertEqual(panel.bui_man.getNumOfBoards(), 3)
                    self.assertFalse(panel._hasPendingLoadedBoards())
                    self.assertTrue(panel._loaded_board_ui_finished)

                    panel._load_thread_finished = True
                    panel.completeBoardLoadIfReady()

                    self.assertFalse(panel._is_loading)
                    self.assertTrue(panel._idle_hydration_started)
                    self.assertTrue(panel.idle_hydration_quiet_timer.isActive())
                    self.assertTrue(all(not board.isHydrated() for board in panel.bui_man.boards))
                    self.assertTrue(all(not board.isExpanded() for board in panel.bui_man.boards))
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_idle_hydration_waits_for_quiet_period_after_startup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Alpha",
                        board_payload={
                            "board_name": "Alpha",
                            "board_id": "alpha",
                            "columns": [{"column_name": "Todo", "tasks": [{"text": "A"}]}],
                        },
                        lazy_hydration=True,
                        start_collapsed=True,
                    )
                    board = panel.bui_man.boards[0]
                    board.setPreparedTaskViews(
                        prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                    )

                    panel.startIdleBoardHydration()
                    self.assertTrue(panel._idle_hydration_started)
                    self.assertFalse(panel._idle_hydration_ready)
                    self.assertTrue(panel.idle_hydration_quiet_timer.isActive())

                    panel.processNextHydrationBoard()
                    self.assertFalse(board.isHydrated())
                    self.assertFalse(board.isPreviewReady())

                    panel._onIdleHydrationQuietElapsed()
                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()

                    self.assertTrue(board.isPreviewReady())
                    self.assertFalse(board.isHydrated())
                    self.assertEqual(len(board.getColumnsWidgets()), 1)
                    self.assertIsInstance(board.getColumnsWidgets()[0].getTasksWidgets()[0], TaskPreviewWidget)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_unloaded_board_expand_requests_hydration_and_requires_second_click(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard(
                        "Lazy Board",
                        board_payload={
                            "board_name": "Lazy Board",
                            "board_id": "lazy-board",
                            "columns": [{"column_name": "Todo", "tasks": [{"text": "Ship it"}]}],
                        },
                        lazy_hydration=True,
                        start_collapsed=True,
                    )
                    board = panel.bui_man.boards[0]

                    self.assertFalse(board.isHydrated())
                    self.assertFalse(board.isExpanded())

                    board.toggle_visibility()

                    self.assertFalse(board.isHydrated())
                    self.assertFalse(board.isExpanded())
                    self.assertTrue(board.isHydrationPending() or board.isHydrationLoading())

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()

                    self.assertTrue(board.isHydrated())
                    self.assertFalse(board.isExpanded())
                    self.assertEqual(len(board.getColumnsWidgets()), 1)

                    board.toggle_visibility()

                    self.assertTrue(getattr(board, "is_visible", False))
                    self.assertFalse(bool(board.title_bar.property("collapsed")))
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_explicit_hydration_request_beats_idle_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    for title in ("Alpha", "Bravo", "Charlie"):
                        panel.addBoard(
                            title,
                            board_payload={
                                "board_name": title,
                                "board_id": title.lower(),
                                "columns": [{"column_name": "Todo", "tasks": []}],
                            },
                            lazy_hydration=True,
                            start_collapsed=True,
                        )

                    first, _second, third = panel.bui_man.boards
                    panel._idle_hydration_started = True
                    panel._idle_hydration_ready = True
                    panel.requestBoardHydration(third, explicit=True, reason="test")
                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()

                    self.assertFalse(first.isHydrated())
                    self.assertTrue(third.isHydrated())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_idle_hydration_is_incremental_and_silent_for_large_board(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    tasks = [{"text": f"Task {index}"} for index in range(30)]
                    panel.addBoard(
                        "Alpha",
                        board_payload={
                            "board_name": "Alpha",
                            "board_id": "alpha",
                            "columns": [{"column_name": "Todo", "tasks": tasks}],
                        },
                        lazy_hydration=True,
                        start_collapsed=True,
                    )
                    board = panel.bui_man.boards[0]
                    panel._idle_hydration_started = True
                    panel._idle_hydration_ready = True
                    board.setPreparedTaskViews(
                        prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                    )

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()
                    self.assertFalse(board.isHydrated())
                    self.assertTrue(board.isHydrationWarming())
                    self.assertEqual(len(board.getColumnsWidgets()), 1)
                    self.assertEqual(len(board.getColumnsWidgets()[0].getTasksWidgets()), 10)
                    self.assertTrue(
                        all(
                            isinstance(task, TaskPreviewWidget)
                            for task in board.getColumnsWidgets()[0].getTasksWidgets()
                        )
                    )
                    self.assertTrue(board.title_bar.lbl_loading.isHidden())

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()
                    self.assertFalse(board.isHydrated())
                    self.assertEqual(len(board.getColumnsWidgets()[0].getTasksWidgets()), 20)

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()
                    self.assertTrue(board.isPreviewReady())
                    self.assertFalse(board.isHydrated())
                    self.assertEqual(len(board.getColumnsWidgets()[0].getTasksWidgets()), 30)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_large_board_hydration_caches_column_type_resolution(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            board = CollapsibleKanbanBoard(
                "Board",
                None,
                app,
                column_data=[{"column_name": "Todo", "tasks": []}],
            )
            try:
                column = board.getColumnsWidgets()[0]
                board._resolved_column_type_cache.clear()
                with patch(
                    "ui.KanbanBoard.getResolvedColumnTypeEntry",
                    wraps=getResolvedColumnTypeEntry,
                ) as resolve:
                    column.getAccentColor()
                    column.getAccentColor()
                self.assertEqual(resolve.call_count, 1)
            finally:
                board.deleteLater()

    def test_task_reindex_updates_positions_without_rerendering_cards(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            board = CollapsibleKanbanBoard(
                "Board",
                None,
                app,
                column_data=[
                    {
                        "column_name": "Todo",
                        "tasks": [{"text": "One"}, {"text": "Two"}],
                    }
                ],
            )
            try:
                column = board.getColumnsWidgets()[0]
                tasks = column.getTasksWidgets()
                for task in tasks:
                    task.setTaskData = MagicMock(wraps=task.setTaskData)

                column._reindexTasks()

                self.assertEqual([task.getData()["position"] for task in tasks], [0, 1])
                self.assertTrue(all(task.setTaskData.call_count == 0 for task in tasks))
            finally:
                board.deleteLater()

    def test_card_surface_style_is_not_reapplied_when_unchanged(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            task = DraggableTask({"text": "Card"}, None, app=app)
            try:
                viewer = task.getViewer()
                with patch.object(viewer, "setStyleSheet") as set_style:
                    task.wgtMarkdownStackedWidget().applySurfaceStyle(app.getMenuScale())
                set_style.assert_not_called()
            finally:
                task.deleteLater()

    def test_user_interaction_resets_idle_hydration_quiet_timer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.startIdleBoardHydration()
                    panel._onIdleHydrationQuietElapsed()
                    self.assertTrue(panel._idle_hydration_ready)

                    panel.scheduleSearchFilter("abc")

                    self.assertFalse(panel._idle_hydration_ready)
                    self.assertTrue(panel.idle_hydration_quiet_timer.isActive())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_column_header_stays_flush_with_frame_after_layout_refresh(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1280, 800)
                    panel.show()
                    panel.addBoard(
                        "Layout",
                        board_payload={
                            "board_name": "Layout",
                            "board_id": "layout",
                            "columns": [
                                {"column_name": "Todo", "tasks": [{"text": "One"}], "accent_color": ""},
                                {"column_name": "In-Progress", "tasks": [{"text": "Two"}], "accent_color": "#6a737d"},
                                {"column_name": "Paused", "tasks": [], "accent_color": "#d16a72"},
                            ],
                        },
                    )
                    board = panel.bui_man.boards[0]
                    QApplication.instance().processEvents()
                    board._refreshLayout()
                    QApplication.instance().processEvents()

                    for column in board.getColumnsWidgets():
                        menu_bar = column.getMenuBarWidget()
                        self.assertIsNotNone(menu_bar)
                        self.assertEqual(column.layout().spacing(), 0)
                        self.assertEqual(menu_bar.geometry().top(), 0)
                        self.assertGreater(column.tasks_layout.contentsMargins().top(), 0)
                        self.assertIn("border-top: none;", column.styleSheet())
                        self.assertIn("border-top: 1px solid", menu_bar.styleSheet())

                    accented = board.getColumnByTitle("Paused")
                    self.assertIn("#d16a72", accented.getMenuBarWidget().styleSheet())

                    panel.resize(980, 800)
                    QApplication.instance().processEvents()
                    board._refreshLayout()
                    QApplication.instance().processEvents()

                    for column in board.getColumnsWidgets():
                        self.assertEqual(column.getMenuBarWidget().geometry().top(), 0)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_column_apply_menu_scale_preserves_existing_task_width(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1280, 800)
                    panel.show()
                    panel.addBoard(
                        "Cards",
                        board_payload={
                            "board_name": "Cards",
                            "board_id": "cards",
                            "columns": [
                                {
                                    "column_name": "Todo",
                                    "tasks": [
                                        {"text": "Short"},
                                        {"text": "A longer task body that should still fill the column width"},
                                    ],
                                },
                                {
                                    "column_name": "In-Progress",
                                    "tasks": [{"text": "Wrapped\nmultiline\ncard"}],
                                },
                            ],
                        },
                    )
                    board = panel.bui_man.boards[0]
                    QApplication.instance().processEvents()
                    board._refreshLayout()
                    QApplication.instance().processEvents()

                    target_column = board.getColumnByTitle("In-Progress")
                    task = target_column.getTasksWidgets()[0]
                    expected_width = (
                        target_column._current_column_width
                        - target_column.tasks_layout.contentsMargins().left()
                        - target_column.tasks_layout.contentsMargins().right()
                    )
                    width_before = task.width()

                    target_column.applyMenuScale(app.getMenuScale())
                    QApplication.instance().processEvents()

                    margins = task.layout().contentsMargins()
                    self.assertLessEqual(task.wgtMarkdownStackedWidget().width()
                                         + margins.left() + margins.right(), task.width())
                    self.assertEqual(width_before, expected_width)
                    self.assertEqual(task.width(), width_before)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_hover_action_bar_does_not_shrink_task_width(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1280, 800)
                    panel.show()
                    panel.addBoard(
                        "Cards",
                        board_payload={
                            "board_name": "Cards",
                            "board_id": "cards-hover",
                            "columns": [
                                {
                                    "column_name": "In-Progress",
                                    "tasks": [{"text": "Hover should not shrink this card width"}],
                                },
                            ],
                        },
                    )
                    board = panel.bui_man.boards[0]
                    QApplication.instance().processEvents()
                    board._refreshLayout()
                    QApplication.instance().processEvents()

                    column = board.getColumnByTitle("In-Progress")
                    task = column.getTasksWidgets()[0]
                    expected_width = (
                        column._current_column_width
                        - column.tasks_layout.contentsMargins().left()
                        - column.tasks_layout.contentsMargins().right()
                    )
                    width_before = task.width()

                    task._hovering = True
                    task.updateActionVisibility()
                    QApplication.instance().processEvents()

                    margins = task.layout().contentsMargins()
                    self.assertLessEqual(task.wgtMarkdownStackedWidget().width()
                                         + margins.left() + margins.right(), task.width())
                    self.assertEqual(width_before, expected_width)
                    self.assertEqual(task.width(), width_before)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_explicit_request_upgrades_warming_board_without_restarting(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    tasks = [{"text": f"Task {index}"} for index in range(30)]
                    panel.addBoard(
                        "Alpha",
                        board_payload={
                            "board_name": "Alpha",
                            "board_id": "alpha",
                            "columns": [{"column_name": "Todo", "tasks": tasks}],
                        },
                        lazy_hydration=True,
                        start_collapsed=True,
                    )
                    board = panel.bui_man.boards[0]
                    panel._idle_hydration_started = True
                    panel._idle_hydration_ready = True
                    board.setPreparedTaskViews(
                        prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                    )

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()
                    self.assertTrue(board.isHydrationWarming())
                    self.assertEqual(len(board.getColumnsWidgets()[0].getTasksWidgets()), 10)
                    self.assertTrue(
                        all(
                            isinstance(task, TaskPreviewWidget)
                            for task in board.getColumnsWidgets()[0].getTasksWidgets()
                        )
                    )

                    panel.requestBoardHydration(board, explicit=True, reason="open")
                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()
                    self.assertFalse(board.isHydrated())
                    task_widgets = board.getColumnsWidgets()[0].getTasksWidgets()
                    self.assertEqual(len(task_widgets), 25)
                    self.assertEqual(sum(isinstance(task, DraggableTask) for task in task_widgets), 25)
                    self.assertEqual(sum(isinstance(task, TaskPreviewWidget) for task in task_widgets), 0)

                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()

                    self.assertTrue(board.isHydrated())
                    self.assertEqual(len(board.getColumnsWidgets()[0].getTasksWidgets()), 30)
                    self.assertTrue(
                        all(
                            isinstance(task, DraggableTask)
                            for task in board.getColumnsWidgets()[0].getTasksWidgets()
                        )
                    )
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_markdown_viewer_keeps_document_reference_after_render(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _DummyApp(temp_dir)
            task = DraggableTask(
                {"text": "**Bold**\n\n- item"},
                parent_column=None,
                parent=host,
                app=app,
            )
            try:
                viewer = task.getViewer()
                self.assertIs(viewer._document_ref, viewer.document())
                task.applyCardFontScale()
                self.assertIs(viewer._document_ref, viewer.document())
            finally:
                task.deleteAll()
                host.deleteLater()
                QApplication.instance().processEvents()

    def test_markdown_widget_unregisters_app_listeners_on_delete(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _TrackingDummyApp(temp_dir)
            task = DraggableTask(
                {"text": "Listener cleanup"},
                parent_column=None,
                parent=host,
                app=app,
            )
            stack = task.wgtMarkdownStackedWidget()
            listener = stack.applyTheme
            try:
                self.assertIn(listener, app.theme_listeners)
                self.assertIn(listener, app.style_preset_listeners)
                self.assertIn(listener, app.ui_font_scale_listeners)
                self.assertIn(listener, app.ui_text_color_listeners)
            finally:
                task.deleteAll()
                host.deleteLater()
                QApplication.instance().processEvents()

            self.assertNotIn(listener, app.theme_listeners)
            self.assertNotIn(listener, app.style_preset_listeners)
            self.assertNotIn(listener, app.ui_font_scale_listeners)
            self.assertNotIn(listener, app.ui_text_color_listeners)

    def test_settings_dialog_applies_ui_font_scale_and_heading_font(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dialog = SettingsDialog(dummy_app)
            try:
                dialog.spin_ui_font_scale.setValue(1.15)
                self.assertEqual(dummy_app.getUiFontScale(), 1.15)
                dialog._headingFontChanged(QFont("Arial"))
                self.assertEqual(dummy_app.getBoardHeadingFontFamily(), "Arial")
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_settings_dialog_shows_appearance_feedback_and_themed_color_picker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dialog = SettingsDialog(dummy_app)
            try:
                dialog._applyAppearanceChange(
                    "Applying Paper theme...",
                    lambda: dummy_app.setTheme("paper"),
                    "Paper theme applied.",
                )
                self.assertEqual(dummy_app.getTheme(), "paper")
                self.assertIn("applied", dialog.lbl_appearance_status.text().lower())

                color_dialog = dialog._buildTextColorDialog()
                self.assertTrue(color_dialog.testOption(color_dialog.DontUseNativeDialog))
                self.assertIn("QColorDialog", color_dialog.styleSheet())
                color_dialog.close()
                color_dialog.deleteLater()
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_visual_system_uses_one_column_accent_and_themed_settings_shell(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dialog = SettingsDialog(dummy_app)
            try:
                self.assertIn("QTabWidget::pane", dialog.styleSheet())
                self.assertIn("QDialog", getSettingsDialogStyle(1.0))
                self.assertNotIn("border-left: 4px", getColumnFrameStyle("Todo", 1.0, accent_color="#cd5c5c"))
                self.assertIn('actionRole="danger"', getColumnMenuBarStyle(1.0, "#cd5c5c"))
                self.assertNotIn("Consolas", getTaskMetadataChipStyle(1.0, "tag"))
                self.assertNotIn("#cd5c5c", getTaskCardStyle(1.0, accent_color="#cd5c5c"))
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_column_title_preserves_its_entered_case(self):
        host = QWidget()
        title = Title(host, "In Progress", name="column")
        try:
            self.assertEqual(title.getViewer().text(), "In Progress")
            title.setText("Needs Review")
            self.assertEqual(title.getViewer().text(), "Needs Review")
        finally:
            title.deleteLater()
            host.deleteLater()

    def test_settings_dialog_workspace_tab_reflects_backup_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dummy_app.setBackupDirectory(os.path.join(temp_dir, "custom-backups"))
            dialog = SettingsDialog(dummy_app)
            try:
                self.assertIn("custom-backups", dialog.lbl_backup_configured.text())
                dialog._resetBackupDirectory()
                self.assertIn("backups", dummy_app.getBackupDirectory().lower())
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_settings_dialog_updates_desktop_integration_options(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            with patch("ui.dialogs.QSystemTrayIcon.isSystemTrayAvailable", return_value=True):
                dialog = SettingsDialog(dummy_app)
                try:
                    self.assertFalse(dialog.chk_close_to_tray.isChecked())
                    self.assertFalse(dialog.chk_start_on_startup.isChecked())

                    dialog.chk_close_to_tray.setChecked(True)
                    dialog.chk_start_on_startup.setChecked(True)

                    self.assertTrue(dummy_app.isCloseToTrayEnabled())
                    self.assertTrue(dummy_app.isStartOnStartupEnabled())
                    self.assertIn("Tray/menu bar integration is available", dialog.lbl_desktop_status.text())
                    self.assertIn("Startup setting updated", dialog.lbl_workspace_status.text())
                finally:
                    dialog.close()
                    dialog.deleteLater()

    def test_global_column_types_dialog_updates_app_catalog(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dialog = GlobalColumnTypesDialog(dummy_app)
            try:
                dialog.addCustomType()
                row = dialog.table_types.rowCount() - 1
                dialog.table_types.item(row, 1).setText("Shipping")
                dialog.table_types.item(row, 2).setText("released")
                accent_combo = dialog.table_types.cellWidget(row, 3)
                accent_combo.setColor("#5b8fd6")
                dialog.applyAndAccept()
                self.assertEqual(dummy_app.getGlobalColumnTypeCatalog()["shipping"]["accent_color"], "#5b8fd6")
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_settings_dialog_rejects_invalid_raw_json(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            dialog = SettingsDialog(dummy_app)
            try:
                dialog.editor_raw_config.setPlainText("{invalid")
                with patch("ui.dialogs.errorBox") as error_box:
                    dialog.validateRawConfig()
                self.assertIn("Invalid JSON", dialog.lbl_advanced_status.text())
                error_box.assert_called_once()
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_main_window_restores_categories_from_existing_data_folders(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            os.makedirs(os.path.join(temp_dir, "Essential"), exist_ok=True)
            os.makedirs(os.path.join(temp_dir, "BonusTask"), exist_ok=True)
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    self.assertIn("Essential", window.categories)
                    self.assertIn("BonusTask", window.categories)
                    self.assertIn("Archived", window.categories)
                    self.assertIn("Essential", dummy_app.getConfig().getCategories())
                finally:
                    window.close()
                    window.deleteLater()

    def test_main_window_rebuilds_backup_service_when_directory_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    new_backup_dir = os.path.join(temp_dir, "alt-backups")
                    dummy_app.setBackupDirectory(new_backup_dir)
                    window.applyBackupDirectory(new_backup_dir)
                    self.assertEqual(
                        os.path.abspath(window.backup_service.backup_dir),
                        os.path.abspath(new_backup_dir),
                    )
                finally:
                    window.close()
                    window.deleteLater()

    def test_main_window_syncs_existing_backup_status_from_disk(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            backup_dir = os.path.join(temp_dir, "backups")
            os.makedirs(backup_dir, exist_ok=True)
            archive_path = os.path.join(backup_dir, "kanbanpms-backup-test.zip")
            with open(archive_path, "wb") as handle:
                handle.write(b"zip")
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    snapshot = dummy_app.getBackupStatus()
                    self.assertEqual(snapshot["state"], "ok")
                    self.assertEqual(os.path.abspath(snapshot["last_backup_path"]), os.path.abspath(archive_path))
                finally:
                    window.close()
                    window.deleteLater()

    def test_main_window_backup_failure_updates_backup_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dummy_app = _DummyApp(temp_dir)
            with patch.object(MainWindow, "initCategoryBtnsUi", lambda self: None):
                window = MainWindow(parent=None, app=dummy_app)
                try:
                    with patch.object(window.backup_service, "createBackup", side_effect=RuntimeError("boom")):
                        window.runScheduledBackup()
                        worker = getattr(window, "_backup_worker", None)
                        if worker is not None:
                            worker.wait(2000)
                        QApplication.processEvents()
                    snapshot = dummy_app.getBackupStatus()
                    self.assertEqual(snapshot["state"], "failed")
                    self.assertIn("boom", snapshot["last_error"])
                finally:
                    window.close()
                    window.deleteLater()


if __name__ == "__main__":
    unittest.main()
