import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PyQt5.QtCore import QDate, QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QKeyEvent, QKeySequence, QMouseEvent, QPalette
from PyQt5.QtWidgets import QApplication, QDialogButtonBox, QMessageBox, QPushButton, QScrollArea, QWidget
from PyQt5.QtTest import QTest

from common import APP_NAME
from common.common import defaultColumnTypeCatalog, getResolvedColumnTypeEntry
from ui.KanbanApp import KanbanApp
from ui.KanbanBoard import CollapsibleKanbanBoard
from ui.KanbanTask import DraggableTask, TaskPreviewWidget, prepareBoardTaskViews
from ui.VimiumHints import VimHintOverlay, generateHintCodes
from ui.CustomWidget import Title
from ui.const import getColumnFrameStyle, getColumnMenuBarStyle, getResolvedBoardHeadingFontFamily, getSettingsDialogStyle, getTaskCardStyle, getTaskMetadataChipStyle
from ui.dialogs import BoardColumnTypesDialog, GlobalColumnTypesDialog, SettingsDialog
from ui.const import UI_COLORS, getActiveStylePreset, getActiveTheme, setActiveStylePreset, setActiveTheme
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
            "StylePreset": "classic gtk",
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
        self.style_preset = "classic gtk"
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

    def test_classic_workspace_filter_states_and_status_actions(self):
        saved_preset = getActiveStylePreset()
        setActiveStylePreset("classic gtk")
        self.addCleanup(setActiveStylePreset, saved_preset)
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1000, 690)
                    panel.show()
                    self.assertTrue(panel.workspace_state_action.isVisible())
                    panel.workspace_state_action.click()
                    board = panel.bui_man.boards[0]
                    board.showColumns()
                    panel.input_search.setText("unmatchable fixture phrase")
                    panel.applyPendingSearchFilter()
                    self.assertTrue(board.isHidden())
                    self.assertFalse(panel.workspace_state_action.isVisible())
                    self.assertEqual(panel.workspace_state_title.text(), f"No matches in {panel.category_name}")
                    self.assertEqual(panel.clear_filters_button.text(), "Clear search")
                    panel.clear_filters_button.click()
                    QApplication.processEvents()
                    self.assertTrue(panel.input_search.hasFocus())
                    self.assertFalse(board.isHidden())
                    self.assertTrue(board.isExpanded())
                    panel.setCompactLayout(True)
                    self.assertTrue(panel.filters_button.isVisible())
                    self.assertFalse(panel.cmb_priority_filter.isVisible())
                    panel._filter_menu_sections[0][2][1].trigger()
                    self.assertEqual(panel.cmb_priority_filter.currentData(), "low")
                    self.assertEqual(panel.clear_filters_button.text(), "Clear filters")
                    panel.input_search.setText("still no results")
                    panel.applyPendingSearchFilter()
                    self.assertEqual(panel.clear_filters_button.accessibleName(), "Clear all")
                    self.assertFalse(panel.workspace_state_action.isVisible())
                    panel.clear_filters_button.click()
                    self.assertFalse(panel.clear_filters_button.isVisible())
                    panel.setSaveStatus("Save failed", failed=True, show_retry=True)
                    self.assertTrue(panel.btn_retry_save.isVisible())
                    self.assertTrue(panel.status_host.isAncestorOf(panel.btn_retry_save))
                    with patch.object(panel, "startSave") as save:
                        panel.btn_retry_save.click()
                        save.assert_called_once()
                    task = board.columns[0].add_task("Undo me")
                    task.deleteTaskClickHandler()
                    self.assertTrue(panel.status_host.isAncestorOf(panel.undo_banner_button))
                    self.assertTrue(panel.undo_banner_button.isVisible())
                    panel.undo_banner_button.click()
                    self.assertEqual(board.columns[0].getTasksWidgets()[0].getText(), "Undo me")
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_import_and_template_copies_keep_independent_files(self):
        import json
        from pathlib import Path
        from PyQt5.QtWidgets import QFileDialog, QInputDialog
        from common.common import Saver

        with tempfile.TemporaryDirectory() as directory:
            app = _DummyApp(directory)
            app.getNewSaver = Saver
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, app=app, directory=directory)
                try:
                    original = panel.addBoard("Release", board_payload={
                        "board_id": "release-original", "board_name": "Release",
                        "columns": [{"column_name": "Todo", "tasks": [{"text": "Initial"}]}],
                    }, mark_dirty=True)
                    template = Path(directory, "external-export.json")
                    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(template), "")):
                        panel.exportBoardData(original)
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(template), "")):
                        panel.importCategoryData()
                    imported = panel.bui_man.boards[-1]
                    panel.saveBoardTemplate(original)
                    with patch.object(QInputDialog, "getItem", return_value=("Release.json", True)):
                        panel.createBoardFromTemplate()
                    from_template = panel.bui_man.boards[-1]
                    boards = (original, imported, from_template)
                    self.assertEqual(len({board.board_id for board in boards}), 3)
                    for board, text in zip(boards, ("Original only", "Imported only", "Template only")):
                        board.columns[0].add_task(text)
                    self.assertTrue(panel.flushPendingSaves())
                    for board, text in zip(boards, ("Original only", "Imported only", "Template only")):
                        payload = json.loads(Path(board.saver.path()).read_text())
                        self.assertEqual(payload["board_name"], board.title)
                        self.assertEqual([card["text"] for card in payload["columns"][0]["tasks"]],
                                         ["Initial", text])
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_filtered_drop_anchors_to_visible_cards_and_undo_restores_full_order(self):
        from PyQt5.QtCore import QPoint
        from ui.utils import mimeDataFromDraggableTask

        with tempfile.TemporaryDirectory() as directory:
            app = _DummyApp(directory)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, app=app, directory=directory)
                panel.resize(1280, 720)
                panel.show()
                try:
                    board = panel.addBoard("Filter reorder", column_data=[{"column_name": "Todo", "tasks": []}])
                    column = board.columns[0]
                    original = ["Hidden 1", "Keep A", "Hidden 2", "Keep B", "Keep C"]
                    for text in original:
                        column.add_task(text)
                    panel.input_search.setText("keep")
                    panel.applyPendingSearchFilter()
                    from PyQt5.QtTest import QTest
                    QTest.qWait(80)
                    _, first, _, _, moved = column.getTasksWidgets()
                    event = MagicMock()
                    event.source.return_value = moved
                    event.mimeData.return_value = mimeDataFromDraggableTask(moved)
                    event.pos.return_value = QPoint(15, first.geometry().bottom() - 1)
                    column.dragMoveEvent(event)
                    self.assertTrue(column._drop_indicator.isVisible())
                    column.dropEvent(event)
                    self.assertFalse(column._drop_indicator.isVisible())
                    self.assertEqual([card.getText() for card in column.getTasksWidgets()],
                                     ["Hidden 1", "Keep A", "Hidden 2", "Keep C", "Keep B"])
                    panel.undo_banner_button.click()
                    self.assertEqual([card.getText() for card in column.getTasksWidgets()], original)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_new_board_with_existing_generated_names_accepts_first_click(self):
        with tempfile.TemporaryDirectory() as directory:
            app = _DummyApp(directory)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, app=app, directory=directory)
                try:
                    for name in ("New Board 1", "New Board 2"):
                        panel.addBoard(name, column_data=[{"column_name": "Todo", "tasks": []}])
                    panel.show()
                    panel.btn_add_board_toolbar.click()
                    board = panel.bui_man.boards[-1]
                    self.assertEqual(board.title, "New Board 3")
                    self.assertEqual(board.title_bar.title_edit.currentWidget(),
                                     board.title_bar.title_edit.getEditor())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_card_undo_restores_original_column_after_rename_and_lock(self):
        from common.common import Saver

        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            app.getNewSaver = Saver
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
            try:
                panel.show()
                panel.addBoard("Undo test", board_payload={
                    "board_id": "undo-test",
                    "board_name": "Undo test",
                    "columns": [
                        {"column_name": "Backlog", "tasks": [
                            {"task_id": "first", "text": "First"},
                            {"task_id": "restore", "text": "# Restore me", "priority": "high", "due": "2027-02-01"},
                            {"task_id": "last", "text": "Last"},
                        ]},
                        {"column_name": "Other", "tasks": []},
                    ],
                })
                board = panel.bui_man.boards[0]
                original, other = board.getColumnsWidgets()
                card = original.getTasksWidgets()[1]
                expected = card.getData()
                card.deleteTaskClickHandler()
                self.assertTrue(original.setTitle("Incoming"))
                self.assertTrue(other.setTitle("Backlog"))

                with patch.object(panel, "getBoardById", return_value=None):
                    panel.undo_banner_button.click()
                    self.assertIn("unavailable", panel.undo_banner_label.text())
                panel.read_only_mode = True
                try:
                    panel.undo_banner_button.click()
                    self.assertIn("read-only", panel.undo_banner_label.text())
                    self.assertEqual(len(original.getTasksWidgets()), 2)
                    self.assertFalse(other.getTasksWidgets())
                finally:
                    panel.read_only_mode = False
                panel.undo_banner_button.click()
                panel.undoLastDeletedTask()
                self.assertTrue(panel.flushPendingSaves(timeout_ms=3000))

                saved = Saver(temp_dir).load()[0]
                tasks = saved["columns"][0]["tasks"]
                self.assertEqual(saved["columns"][0]["column_name"], "Incoming")
                self.assertEqual([card["task_id"] for card in tasks], ["first", "restore", "last"])
                self.assertEqual(tasks[1], expected)
                self.assertFalse(saved["columns"][1]["tasks"])
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_classic_filtered_cards_can_be_created_and_edited_in_both_densities(self):
        preset = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, preset)
        setActiveStylePreset("classic gtk")
        for density in ("detailed", "compact"):
            with self.subTest(density=density), tempfile.TemporaryDirectory() as temp_dir:
                with patch.object(KanbanApp, "loadBoards", lambda self: None):
                    panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
                try:
                    panel.resize(1120, 720)
                    panel.show()
                    panel.setCompactLayout(True)
                    panel.addBoard("Release")
                    board = panel.bui_man.boards[0]
                    board.setCardDensity(density)
                    board.showColumns()
                    column = board.columns[0]
                    matching_card = column.add_task("Sort release notes")
                    panel.input_search.setText("Sort release notes")
                    panel.applyPendingSearchFilter()
                    self.assertEqual(board.title_bar.plain_summary.text(), "1 matching card · 1 total")

                    matching_card.enterEditorMode()
                    QTest.keyClick(matching_card.getEditor(), Qt.Key_A, Qt.ControlModifier)
                    QTest.keyClicks(matching_card.getEditor(), "Review notes")
                    QTest.qWait(110)
                    self.assertTrue(matching_card.isVisible())
                    self.assertTrue(matching_card.wgtMarkdownStackedWidget().isEditor())
                    matching_card.editTaskClickHandler()
                    self.assertTrue(board.isHidden())
                    self.assertTrue(panel.input_search.hasFocus())
                    self.assertIn("Card hidden by filters", panel.status_category.text())
                    self.assertTrue(panel.clear_filters_button.isVisible())

                    panel.addCardToPrimaryColumn()
                    QTest.qWait(50)
                    card = column.getTasksWidgets()[-1]
                    self.assertTrue(card.isVisible())
                    self.assertTrue(card.getEditor().hasFocus())
                    self.assertEqual(card.getEditor().textCursor().selectedText(), "New Task")
                    QTest.keyClicks(card.getEditor(), "Sort release notes")
                    card.editTaskClickHandler()
                    self.assertTrue(card.isVisible())

                    panel.read_only_mode = True
                    panel.applyReadOnlyState()
                    panel.addCardToPrimaryColumn()
                    self.assertEqual(len(column.getTasksWidgets()), 2)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.close()
                    panel.deleteLater()

    def test_classic_column_picker_and_scoped_filters_on_collapsed_board(self):
        from common.globals import DEF_QSS

        preset = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, preset)
        setActiveStylePreset("classic gtk")
        self.addCleanup(self.qapp.setStyleSheet, self.qapp.styleSheet())
        self.qapp.setStyleSheet(DEF_QSS)
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
            try:
                panel.resize(1000, 700)
                panel.show()
                panel.setCompactLayout(True)
                panel.addBoard("Release", lazy_hydration=True, board_payload={
                    "board_id": "release",
                    "board_name": "Release",
                    "columns": [
                        {"column_name": name, "tasks": [{
                            "text": "Sample card",
                            "priority": "high" if name == "Done" else "low",
                        }]}
                        for name in ("Backlog", "To Do", "In Progress", "Review", "Done")
                    ],
                })
                board = panel.bui_man.boards[0]
                panel.cmb_priority_filter.setCurrentIndex(panel.cmb_priority_filter.findData("high"))
                panel.input_search.setText("Release")
                panel.applyPendingSearchFilter()
                self.assertFalse(board.isHydrated())
                self.assertFalse(board.isExpanded())
                self.assertEqual(board.title_bar.plain_summary.text(), "1 matching card · 5 total")
                self.assertEqual(panel.filters_button.text(), "Filters · High")
                board.showColumns()
                for _ in board._storedColumnsData():
                    panel.processNextHydrationBoard()
                self.assertTrue(board.isHydrated())
                board.refreshDerivedState()
                QTest.qWait(30)
                self.assertEqual([c.title for c in board.columns if c.isVisible()],
                                 ["Backlog", "To Do", "In Progress", "Review", "Done"])
                self.assertEqual([c.getMenuBarWidget().count_label.text() for c in board.columns],
                                 ["0 / 1", "0 / 1", "0 / 1", "0 / 1", "1 / 1"])
                self.assertEqual(board.columns[0].empty_state_label.text(), "No matching cards")
                self.assertTrue(board.columns[0].empty_state_add_btn.isHidden())
                self.assertTrue(board.title_bar.columns_button.isVisible())
                panel.clearWorkspaceFilters()
                QTest.qWait(100)
                scrollbar = board.body_container.horizontalScrollBar()
                self.assertGreater(scrollbar.maximum(), 0)
                self.assertTrue(scrollbar.isVisible())
                self.assertGreaterEqual(scrollbar.height(), 12)
                self.assertTrue(board.title_bar.columns_button.isVisible())
                board._populateColumnPicker()
                board.title_bar.columns_menu.actions()[-1].trigger()
                self.assertGreater(scrollbar.value(), 0)
                done = board.columns[-1].getMenuBarWidget().more_button
                self.assertTrue(done.hasFocus())
                panel.input_search.setFocus()
                scrollbar.setValue(0)
                done.setFocus(Qt.TabFocusReason)
                self.assertGreater(scrollbar.value(), 0)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.close()
                panel.deleteLater()

    def test_add_card_shortcut_completes_once_after_loading(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
            try:
                panel.show()
                panel.addBoard("Release", lazy_hydration=True, board_payload={
                    "board_id": "release",
                    "board_name": "Release",
                    "columns": [{"column_name": "Backlog", "tasks": []}],
                })
                board = panel.bui_man.boards[0]
                self.assertFalse(board.isHydrated())
                panel.addCardToPrimaryColumn()
                panel.addCardToPrimaryColumn()
                self.assertEqual(panel._pending_add_board_id, board.board_id)
                self.assertTrue(panel._pending_add_column_id)
                panel.processNextHydrationBoard()
                self.assertTrue(board.isHydrated())
                self.assertTrue(board.isExpanded())
                cards = board.columns[0].getTasksWidgets()
                self.assertEqual(len(cards), 1)
                self.assertTrue(cards[0].wgtMarkdownStackedWidget().isEditor())
                self.assertIsNone(panel._pending_add_board_id)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.close()
                panel.deleteLater()

    def test_card_creation_targets_focused_column_and_promotes_primary_after_removal(self):
        preset = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, preset)
        for layout_preset in ("classic gtk", "bento"):
            with self.subTest(layout=layout_preset), tempfile.TemporaryDirectory() as temp_dir:
                setActiveStylePreset(layout_preset)
                with patch.object(KanbanApp, "loadBoards", lambda self: None):
                    panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
                try:
                    panel.show()
                    panel.addBoard("Release", board_payload={
                        "board_id": "release",
                        "board_name": "Release",
                        "columns": [
                            {"column_id": "backlog", "column_name": "Backlog", "tasks": []},
                            {"column_id": "review", "column_name": "Review", "tasks": []},
                        ],
                    })
                    board = panel.bui_man.boards[0]
                    board.showColumns()
                    first, second = board.getColumnsWidgets()
                    self.assertTrue(first.getMenuBarWidget().add_task_button.isHidden())
                    self.assertFalse(first.empty_state_add_btn.isHidden())
                    self.assertFalse(second.empty_state_add_btn.isHidden())
                    self.assertTrue(second.getMenuBarWidget().add_task_button.isHidden())
                    second.getMenuBarWidget().more_button.setFocus()
                    QApplication.processEvents()

                    panel.addCardToPrimaryColumn()
                    self.assertEqual(len(first.getTasksWidgets()), 0)
                    self.assertEqual(len(second.getTasksWidgets()), 1)
                    self.assertTrue(second.getTasksWidgets()[0].wgtMarkdownStackedWidget().isEditor())
                    second.getMenuBarWidget().action_add_card_here.trigger()
                    self.assertEqual(len(second.getTasksWidgets()), 2)

                    with patch("ui.KanbanBoard.confirmBox", return_value=True):
                        board.remove_column(first)
                    QApplication.processEvents()
                    self.assertFalse(second.getMenuBarWidget().add_task_button.isHidden())
                    self.assertEqual(second.getMenuBarWidget().action_add_card_here.text(), "Add card here")
                    self.assertTrue(second.setTitle("Ready"))
                    saved_board = board.getData()
                    with patch.object(KanbanApp, "loadBoards", lambda self: None):
                        reopened = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
                    try:
                        reopened.addBoard("Release", board_payload=saved_board)
                        reopened_column = reopened.bui_man.boards[0].getColumnsWidgets()[0]
                        self.assertEqual(reopened_column.column_id, "review")
                        self.assertEqual(reopened_column.title, "Ready")
                        self.assertFalse(reopened_column.getMenuBarWidget().add_task_button.isHidden())
                    finally:
                        reopened.shutdownForClose(timeout_ms=1000)
                        reopened.close()
                        reopened.deleteLater()
                    panel.read_only_mode = True
                    panel.applyReadOnlyState()
                    self.assertFalse(second.getMenuBarWidget().action_add_card_here.isEnabled())
                    self.assertFalse(second.getMenuBarWidget().add_task_button.isEnabled())
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.close()
                    panel.deleteLater()

    def test_card_creation_fallback_uses_board_intersecting_viewport(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
            try:
                panel.resize(520, 310)
                panel.show()
                for index in range(8):
                    panel.addBoard(f"Board {index}", board_payload={
                        "board_id": f"board-{index}",
                        "board_name": f"Board {index}",
                        "columns": [{"column_id": f"column-{index}", "column_name": "Backlog", "tasks": []}],
                    })
                    board = panel.bui_man.boards[-1]
                    board.showColumns()
                    for card_index in range(4):
                        board.getColumnsWidgets()[0].add_task(f"Card {card_index}")
                QApplication.processEvents()
                scroll = panel.scroll_area.verticalScrollBar()
                self.assertGreater(scroll.maximum(), 0)
                scroll.setValue(scroll.maximum())
                QApplication.processEvents()
                panel.input_search.setFocus()
                QApplication.processEvents()
                target, _column = panel._cardCreationTarget()
                self.assertIs(target, panel.topVisibleBoard())
                self.assertIsNot(target, panel.bui_man.boards[0])
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.close()
                panel.deleteLater()

    def test_pending_card_creation_is_cleared_if_workspace_locks_before_hydration(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
            try:
                panel.show()
                panel.addBoard("Release", lazy_hydration=True, board_payload={
                    "board_id": "release",
                    "board_name": "Release",
                    "columns": [{"column_id": "backlog", "column_name": "Backlog", "tasks": []}],
                })
                board = panel.bui_man.boards[0]
                panel.addCardToPrimaryColumn()
                self.assertEqual(panel._pending_add_board_id, board.board_id)
                self.assertEqual(panel._pending_add_column_id, "backlog")
                panel.read_only_mode = True
                panel.applyReadOnlyState()
                panel.processNextHydrationBoard()
                self.assertTrue(board.isHydrated())
                self.assertEqual(board.getColumnsWidgets()[0].getTasksWidgets(), [])
                self.assertIsNone(panel._pending_add_board_id)
                self.assertIsNone(panel._pending_add_column_id)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.close()
                panel.deleteLater()

    def test_settings_and_column_dialog_contents_belong_to_scroll_viewport(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.addBoard("Review")
                    board = panel.bui_man.boards[0]
                    settings = SettingsDialog(app)
                    global_types = GlobalColumnTypesDialog(app)
                    board_types = BoardColumnTypesDialog(board, app)
                    for dialog, content in (
                        (settings, settings.tabs),
                        (global_types, global_types.table_types),
                        (board_types, board_types.tabs),
                    ):
                        dialog.show()
                        QApplication.processEvents()
                        scroll = dialog.findChild(QScrollArea)
                        self.assertTrue(scroll.widget().isAncestorOf(content))
                        self.assertTrue(content.isVisible())
                        self.assertFalse(scroll.isAncestorOf(dialog.findChild(QDialogButtonBox)))
                        dialog.close()
                        dialog.deleteLater()
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_classic_window_chrome_tracks_active_category_and_focus(self):
        preset = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, preset)
        setActiveStylePreset("classic gtk")
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(parent=None, app=app)
                try:
                    window._suppress_onboarding_tour = True
                    window.resize(1440, 800)
                    window.show()
                    QApplication.processEvents()
                    first = window.currentKanbanPanel()
                    self.assertIs(first.toolbar_row_host.parentWidget(), window)
                    self.assertLess(first.toolbar_row_host.mapTo(window, QPoint()).y(), window.splitter.y())
                    self.assertGreaterEqual(first.status_host.y(), window.splitter.geometry().bottom())
                    first.input_search.setText("Retained search")
                    self.assertTrue(first.eventBelongsToPanel(first.input_search))
                    self.assertTrue(first.showHintOverlay())
                    self.assertIsNotNone(first.hint_overlay.targetForWidget(first.input_search))
                    first.cancelHintOverlay()

                    sidebar = window.btns_category
                    self.assertEqual(sidebar.lbl_categories.text(), "Categories")
                    with patch("ui.MainWindow.QInputDialog.getText", return_value=("Second", True)):
                        sidebar.btn_add_category.click()
                    QApplication.processEvents()
                    second = window.currentKanbanPanel()
                    self.assertIsNot(second, first)
                    self.assertFalse(first.eventBelongsToPanel(second.input_search))
                    self.assertEqual(second.input_search.text(), "")
                    self.assertIs(first.toolbar_row_host.parentWidget(), first)
                    QApplication.setActiveWindow(window)
                    second.input_search.setFocus()
                    for key, menu in ((Qt.Key_F, second.file_menu), (Qt.Key_C, second.category_menu),
                                      (Qt.Key_V, second.view_menu), (Qt.Key_S, second.style_menu),
                                      (Qt.Key_H, second.help_menu)):
                        second.input_search.setFocus()
                        QApplication.processEvents()
                        QTest.keyClick(second.input_search, key, Qt.AltModifier)
                        QApplication.processEvents()
                        self.assertTrue(menu.isVisible(), menu.title())
                        self.assertFalse(first.file_menu.isVisible())
                        QTest.keyClick(menu, Qt.Key_Escape)
                    QTest.keyClick(second.input_search, Qt.Key_F, Qt.AltModifier)
                    QTest.keyClick(second.file_menu, Qt.Key_Right)
                    self.assertTrue(second.category_menu.isVisible())
                    QTest.keyClick(second.category_menu, Qt.Key_Escape)
                    target = window._menuTourTarget("style_menu")
                    self.assertEqual(target.size(), second.menu_bar.actionGeometry(second.style_menu.menuAction()).size())
                    self.assertTrue(second.showHintOverlay())
                    hint = second.hint_overlay.targetForWidget(second.help_menu.menuAction())
                    self.assertIsNotNone(hint)
                    for char in hint["code"]:
                        second.hint_overlay.handleKeyText(char)
                    self.assertTrue(second.help_menu.isVisible())
                    QTest.keyClick(second.help_menu, Qt.Key_Escape)
                    first_category = sidebar._getButton(first.category_name)
                    first_category.setFocus(Qt.TabFocusReason)
                    self.assertTrue(first_category.hasFocus())
                    QTest.keyClick(first_category, Qt.Key_Space)
                    QApplication.processEvents()
                    self.assertIs(first.toolbar_row_host.parentWidget(), window)
                    self.assertEqual(first.input_search.text(), "Retained search")
                    self.assertEqual(window.workspace_header.count(), 2)
                    self.assertEqual(window.workspace_header.spacing(), 0)
                    self.assertEqual(first.scroll_layout.spacing(), 9)
                    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
                    self.assertTrue(first.input_search.hasFocus())
                    sidebar_width = window.splitter.sizes()[0]
                    window.splitter.setSizes([sidebar_width + 50, window.width() - sidebar_width - 50])
                    self.assertGreater(window.splitter.sizes()[0], sidebar_width)
                    self.assertGreaterEqual(first.toolbar_more.width(), first.toolbar_more.fontMetrics().horizontalAdvance("Stack options"))
                    window.resize(1120, 720)
                    QApplication.processEvents()
                    self.assertTrue(first.filters_button.isVisible())
                    self.assertFalse(first.cmb_priority_filter.isVisible())
                    self.assertFalse(first.cmb_due_filter.isVisible())
                    setActiveStylePreset("bento")
                    window.applyStylePreset("bento")
                    first.applyStylePreset("bento")
                    self.assertIs(first.toolbar_row_host.parentWidget(), window)
                    self.assertEqual(first.scroll_layout.spacing(), 9)
                    self.assertTrue(first.filters_button.isVisible())
                    setActiveStylePreset("classic gtk")
                    window.applyStylePreset("classic gtk")
                    first.applyStylePreset("classic gtk")
                    self.assertIs(first.toolbar_row_host.parentWidget(), window)
                    self.assertEqual(window.workspace_header.count(), 2)
                    self.assertEqual(first.input_search.text(), "Retained search")
                finally:
                    window.close()
                    window.deleteLater()
                    QApplication.processEvents()

    def test_theme_changes_keep_expanded_boards_full_height(self):
        self.addCleanup(setActiveTheme, getActiveTheme())
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, _DummyApp(directory), directory)
            try:
                panel.resize(1260, 720)
                panel.show()
                panel.addBoard("Theme check", column_data=[
                    {"column_name": "To Do", "tasks": [{"text": "One task"}, {"text": "Another task"}]},
                ])
                QTest.qWait(100)
                board = panel.bui_man.boards[0]
                body = board.body_container
                before = body.height()
                self.assertGreater(before, 80)
                for theme in ("terracotta", "cool gray", "black", "blueprint"):
                    setActiveTheme(theme)
                    panel.applyTheme(theme)
                    QTest.qWait(60)
                    self.assertTrue(board.isExpanded())
                    self.assertEqual(body.height(), before)
                    self.assertEqual(body.minimumHeight(), before)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_completion_dates_agree_before_and_after_board_loading(self):
        from ui.utils import mimeDataFromDraggableTask

        today = QDate(2026, 12, 2)
        with tempfile.TemporaryDirectory() as directory, patch.object(QDate, "currentDate", return_value=today):
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, _DummyApp(directory), directory)
            try:
                panel.show()
                panel.addBoard("Dates", lazy_hydration=True, board_payload={
                    "board_id": "dates", "board_name": "Dates",
                    "columns": [
                        {"column_name": "To Do", "tasks": [
                            {"text": "Late", "due": "01/12/2026"},
                            {"text": "Today", "due": "2026-12-02"},
                            {"text": "Future", "due": "2027-01-01"},
                            {"text": "Invalid", "due": "legacy text"},
                            {"text": "No date"},
                        ]},
                        {"column_name": "Finished", "tasks": [{"text": "Complete", "due": "2026-12-01"}]},
                        {"column_name": "Released", "column_type": "done", "tasks": [
                            {"text": "Complete today", "due": "2026-12-02"},
                            {"text": "Complete future", "due": "2027-01-01"},
                        ]},
                        {"column_name": "Review", "tasks": []},
                    ],
                })
                board = panel.getBoardById("dates")
                panel.cmb_due_filter.setCurrentIndex(panel.cmb_due_filter.findData("overdue"))
                self.assertEqual(board.title_bar.plain_summary.text(), "1 matching card · 8 total")
                self.assertFalse(board.isHydrated())
                board.showColumns()
                for _ in range(8):
                    if board.isHydrated():
                        break
                    panel.processNextHydrationBoard()
                self.assertTrue(board.isHydrated())

                todo, finished, released, empty = board.columns
                self.assertEqual(empty.empty_state_label.text(), "No cards")
                self.assertFalse(empty.empty_state_add_btn.isHidden())
                for widget in (finished.getTasksWidgets()[0], released.getTasksWidgets()[0]):
                    self.assertIn("Completed", widget.lbl_due.toolTip())
                released.setColumnType("todo")
                self.assertNotIn("Completed", released.getTasksWidgets()[0].lbl_due.toolTip())
                released.setColumnType("done")
                self.assertIn("Completed", released.getTasksWidgets()[0].lbl_due.toolTip())
                preview = TaskPreviewWidget(finished.getTasksWidgets()[0].getData(), finished, app=panel.app)
                try:
                    self.assertIn("Completed", preview.lbl_due.toolTip())
                    self.assertFalse(preview.applySearchFilter("", due_filter="overdue"))
                finally:
                    preview.deleteLater()
                for due_filter in ("overdue", "today", "upcoming", "none"):
                    panel.cmb_due_filter.setCurrentIndex(panel.cmb_due_filter.findData(due_filter))
                    self.assertEqual(board.title_bar.plain_summary.text(), "1 matching card · 8 total")
                panel.clearWorkspaceFilters()
                empty.applyReadOnlyState(True)
                self.assertTrue(empty.empty_state_add_btn.isHidden())
                empty.applyReadOnlyState(False)
                self.assertFalse(empty.empty_state_add_btn.isHidden())
                self.assertEqual(todo.getTasksWidgets()[3].lbl_due.text(), "legacy text")

                def drop(card, destination):
                    event = MagicMock()
                    event.source.return_value = card
                    event.mimeData.return_value = mimeDataFromDraggableTask(card)
                    event.pos.return_value = QPoint(5, 0)
                    destination.dropEvent(event)
                    event.acceptProposedAction.assert_called_once()

                board.setCardDensity("compact")
                drop(todo.getTasksWidgets()[0], finished)
                moved = finished.getTasksWidgets()[0]
                self.assertIn("Completed", moved.compact_disclosure.due.toolTip())
                drop(moved, todo)
                reopened = todo.getTasksWidgets()[0]
                self.assertEqual(reopened.getData()["due"], "01/12/2026")
                self.assertEqual(reopened.compact_disclosure.due.toolTip(), "01 Dec 2026")
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_tall_stack_jump_picker_and_deadline_rollover(self):
        today = QDate(2026, 12, 2)
        with tempfile.TemporaryDirectory() as directory, patch.object(QDate, "currentDate", return_value=today) as clock:
            with patch.object(KanbanApp, "loadBoards", lambda self: None), patch.object(
                MainWindow, "initBackupService", lambda self: None
            ):
                window = MainWindow(None, _DummyApp(directory))
            try:
                window._suppress_onboarding_tour = True
                window.resize(1120, 720)
                window.show()
                panel = window.currentKanbanPanel()
                for index in range(12):
                    title = "Release train" if index == 0 else f"Stack project {index:02d}"
                    panel.addBoard(title, board_payload={
                        "board_id": f"stack-{index}", "board_name": title, "pinned": index == 0,
                        "columns": [{"column_name": "To Do", "tasks": [
                            {"text": f"Card {task}", "due": "2026-12-02" if task == 0 else ""}
                            for task in range(14 if index == 0 else 1)
                        ]}],
                    })
                release = panel.getBoardById("stack-0")
                for board in panel.bui_man.boards[1:]:
                    board.hideColumns()
                release.showColumns()
                QTest.qWait(100)
                self.assertTrue(panel.category_picker.isVisible())
                panel.scroll_area.verticalScrollBar().setValue(230)
                self.assertEqual(panel.jump_board_button.text(), "Release train ▾")
                QApplication.setActiveWindow(window)
                panel.input_search.setFocus()

                def choose_target():
                    dialog = QApplication.activeModalWidget()
                    dialog.search.setText("project 1")
                    QTest.keyClick(dialog.search, Qt.Key_Down)
                    QTest.keyClick(dialog.search, Qt.Key_Return)

                QTimer.singleShot(10, choose_target)
                QTest.keyClick(panel.input_search, Qt.Key_J, Qt.ControlModifier | Qt.ShiftModifier)
                QApplication.processEvents()
                target = panel.getBoardById("stack-11")
                self.assertTrue(target.title_bar.btn_toggle_visibility.hasFocus())
                self.assertFalse(target.isExpanded())
                self.assertTrue(release.isExpanded())
                self.assertGreater(panel.scroll_area.verticalScrollBar().value(), 230)

                QTimer.singleShot(10, lambda: QTest.keyClick(QApplication.activeModalWidget(), Qt.Key_Escape))
                panel.jump_board_button.setFocus()
                panel.jump_board_button.click()
                self.assertTrue(panel.jump_board_button.hasFocus())

                task = release.columns[0].getTasksWidgets()[0]
                panel.cmb_due_filter.setCurrentIndex(panel.cmb_due_filter.findData("today"))
                self.assertFalse(task.isHidden())
                clock.return_value = today.addDays(1)
                window._checkDueDateRollover()
                self.assertTrue(task.isHidden())
                panel.cmb_due_filter.setCurrentIndex(panel.cmb_due_filter.findData("overdue"))
                self.assertFalse(task.isHidden())

                panel._populateCategoryPicker()
                destination = next(action for action in panel.category_picker.menu().actions()
                                   if action.text() != panel.category_name)
                destination.trigger()
                self.assertEqual(window.currentKanbanPanel().category_name, destination.text())
            finally:
                window.close()
                window.deleteLater()

    def test_kanban_app_builds_menu_row_and_search_row(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    self.assertFalse(panel.menu_bar.isNativeMenuBar())
                    self.assertEqual([action.text() for action in panel.menu_bar.actions()],
                                     ["&File", "&Category", "&View", "&Style", "&Help"])
                    self.assertTrue(panel.menu_row_host.isWidgetType())
                    self.assertTrue(panel.toolbar_row_host.isWidgetType())
                    self.assertEqual(panel.input_search.placeholderText(), "Search boards, columns, cards")
                    self.assertEqual(panel.btn_add_board_toolbar.toolTip(), "Add Board (Ctrl+N)")
                    self.assertIn(panel.action_expand_all_boards, panel.toolbar_more.menu().actions())
                    self.assertIn(panel.action_collapse_all_boards, panel.toolbar_more.menu().actions())
                    self.assertIn("priority", panel.cmb_priority_filter.toolTip().lower())
                    self.assertIn("due", panel.cmb_due_filter.toolTip().lower())
                    self.assertEqual(panel.action_start_tour.text(), "Start Tour")
                    self.assertIn("guided tour", panel.action_start_tour.toolTip())
                    self.assertEqual(panel.lbl_backup_status.text(), "No backup yet")
                    themes = ["Terracotta", "Cool Gray", "Black", "Blueprint"]
                    self.assertEqual([action.text() for action in panel.theme_menu.actions()], themes)
                    self.assertEqual(list(panel.style_preset_actions), ["classic gtk", "bento"])
                    self.assertEqual([action.text() for action in panel.style_preset_menu.actions()],
                                     ["Classic GTK", "Bento"])
                    dialog = SettingsDialog(app, parent=panel)
                    try:
                        combo = dialog.cmb_theme
                        self.assertEqual([combo.itemText(i) for i in range(combo.count())], themes)
                        choices = dialog.cmb_style_preset
                        self.assertEqual([choices.itemText(i) for i in range(choices.count())],
                                         ["Classic GTK", "Bento"])
                        self.assertEqual(choices.currentData(), "classic gtk")
                        choices.setCurrentIndex(choices.findData("bento"))
                        self.assertEqual(app.getStylePreset(), "bento")
                    finally:
                        dialog.deleteLater()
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
                    self.assertTrue(panel.filters_button.isVisible())
                    self.assertFalse(panel.cmb_priority_filter.isVisible())
                    self.assertIs(panel.lbl_backup_status.parentWidget(), panel.status_host)
                    self.assertEqual(panel.scroll_area.horizontalScrollBarPolicy(), Qt.ScrollBarAlwaysOff)
                    self.assertGreater(board.body_container.horizontalScrollBar().maximum(), 0)
                    self.assertIn(board.title_bar.action_move_up, board.title_bar.menu.actions())

                    panel.setCompactLayout(False)
                    self.assertFalse(panel.filters_button.isVisible())
                    self.assertTrue(panel.cmb_priority_filter.isVisible())
                    self.assertTrue(panel.cmb_due_filter.isVisible())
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
                    QApplication.setActiveWindow(window)
                    panel.input_search.setFocus()
                    QTest.keyClick(panel.input_search, Qt.Key_H, Qt.AltModifier)
                    self.assertTrue(panel.help_menu.isVisible())
                    QTest.keyClick(panel.help_menu, Qt.Key_Return)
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
                    self.assertFalse(hasattr(panel, "sidebar_shortcut"))
                    self.assertFalse(hasattr(panel, "save_shortcut"))
                    self.assertFalse(hasattr(panel, "add_board_shortcut"))
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_expand_and_collapse_share_menu_actions_and_shortcuts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
            try:
                panel.show()
                QApplication.setActiveWindow(panel)
                expand = panel.action_expand_all_boards
                collapse = panel.action_collapse_all_boards
                self.assertFalse(expand.isEnabled())
                self.assertFalse(collapse.isEnabled())
                panel.addBoard("Sample", start_collapsed=True)
                QApplication.processEvents()
                board = panel.bui_man.boards[0]
                self.assertTrue(expand.isEnabled())
                self.assertFalse(collapse.isEnabled())
                with patch.object(panel.bui_man, "showAllBoards", wraps=panel.bui_man.showAllBoards) as show, \
                     patch.object(panel.bui_man, "hideAllBoards", wraps=panel.bui_man.hideAllBoards) as hide:
                    self.assertIn(expand, panel.view_menu.actions())
                    expand.trigger()
                    self.assertTrue(board.isExpanded())
                    self.assertTrue(collapse.isEnabled())
                    panel.toolbar_more.menu().actions()[1].trigger()
                    self.assertFalse(board.isExpanded())
                    modifiers = Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier
                    QTest.keyClick(panel, Qt.Key_Down, modifiers)
                    self.assertTrue(board.isExpanded())
                    QTest.keyClick(panel, Qt.Key_Up, modifiers)
                    self.assertFalse(board.isExpanded())
                    self.assertEqual(show.call_count, 2)
                    self.assertEqual(hide.call_count, 2)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_column_popup_uses_active_theme_after_switching_appearance(self):
        self.addCleanup(setActiveTheme, getActiveTheme())
        self.addCleanup(setActiveStylePreset, getActiveStylePreset())
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(None, _DummyApp(directory), directory)
            try:
                panel.show()
                panel.addBoard("Sample")
                column = panel.bui_man.boards[0].getColumnsWidgets()[0]
                menu = column.getMenuBarWidget().more_button.menu()
                for preset in ("classic gtk", "bento"):
                    setActiveStylePreset(preset)
                    panel.applyStylePreset(preset)
                    for theme in ("black", "terracotta"):
                        with self.subTest(preset=preset, theme=theme):
                            setActiveTheme(theme)
                            panel.applyTheme(theme)
                            menu.popup(QPoint(10, 10))
                            QApplication.processEvents()
                            try:
                                image = menu.grab().toImage()
                                self.assertEqual(image.pixelColor(image.width() - 10, image.height() // 2),
                                                 QColor(UI_COLORS["surface_bg"]))
                                self.assertEqual(menu.palette().color(QPalette.WindowText),
                                                 QColor(UI_COLORS["text_primary"]))
                            finally:
                                menu.close()
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_board_and_column_menu_actions_confirm_and_respect_read_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=app, directory=temp_dir)
            try:
                panel.resize(960, 600)
                panel.show()
                panel.addBoard("Sample")
                QApplication.processEvents()
                board = panel.bui_man.boards[0]
                board.saver.delete = MagicMock()
                column = board.getColumnsWidgets()[0]
                header = column.getMenuBarWidget()
                for name, value in (("Red", "#cd5c5c"), ("None", "")):
                    header.color_action.trigger()
                    QApplication.processEvents()
                    self.assertTrue(header.accent_picker.isVisible())
                    swatch = next(button for button in header.accent_picker.findChildren(QPushButton)
                                  if button.toolTip() == name and button.isVisible())
                    QTest.mouseClick(swatch, Qt.LeftButton)
                    QApplication.processEvents()
                    self.assertEqual(column.getData()["accent_color"], value)

                with patch("ui.KanbanBoard.confirmBox", side_effect=[False, True]) as column_confirm, \
                     patch("ui.KanbanApp.confirmBox", side_effect=[False, True]) as board_confirm:
                    panel.read_only_mode = True
                    panel.applyReadOnlyState()
                    for action in (header.color_action, header.delete_action, board.title_bar.action_delete):
                        self.assertFalse(action.isEnabled())
                        action.trigger()
                    column_confirm.assert_not_called()
                    board_confirm.assert_not_called()
                    panel.read_only_mode = False
                    panel.applyReadOnlyState()
                    header.delete_action.trigger()
                    self.assertIn(column, board.getColumnsWidgets())
                    header.delete_action.trigger()
                    self.assertNotIn(column, board.getColumnsWidgets())
                    self.assertEqual(column_confirm.call_count, 2)
                    board.title_bar.action_delete.trigger()
                    self.assertIn(board, panel.bui_man.boards)
                    board.title_bar.action_delete.trigger()
                    self.assertNotIn(board, panel.bui_man.boards)
                    self.assertEqual(board_confirm.call_count, 2)
                    board.saver.delete.assert_called_once()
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
                    self.assertFalse(window.windowFlags() & Qt.FramelessWindowHint)
                    self.assertEqual(window.workspace_header.count(), 0)
                    self.assertEqual(window.workspace_footer.count(), 0)
                    self.assertIs(window.outer_layout.itemAt(1).layout(), window.main_layout)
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

                board.hideColumns()
                QApplication.processEvents()
                title_bar = board.title_bar
                self.assertTrue(title_bar.plain_summary.isVisible())
                title_center = title_bar.title_edit.geometry().center().y()
                for control in (title_bar.btn_toggle_visibility,
                                title_bar.density_selector, title_bar.plain_summary):
                    self.assertLessEqual(abs(title_center - control.geometry().center().y()), 1)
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

    def test_first_compact_preview_click_opens_hydrated_replacement(self):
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
                        "columns": [{"column_name": "To Do", "tasks": [
                            {"task_id": "preview-task", "text": "Summary\n\nFull Markdown."},
                        ]}],
                    },
                    lazy_hydration=True,
                    start_collapsed=True,
                )
                board = panel.bui_man.boards[0]
                board.setCardDensity("compact")
                board.setPreparedTaskViews(
                    prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                )
                panel.startIdleBoardHydration()
                panel._onIdleHydrationQuietElapsed()
                panel.processNextHydrationBoard()
                panel.hydrate_board_timer.stop()
                self.assertTrue(board.isPreviewReady())
                preview = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                self.assertIsInstance(preview, TaskPreviewWidget)
                before = board.getData()

                preview.compact_disclosure.toggle.click()
                panel.processNextHydrationBoard()
                panel.hydrate_board_timer.stop()

                card = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                self.assertIsInstance(card, DraggableTask)
                self.assertTrue(card.isCompactExpanded())
                self.assertEqual(card.getViewer().toPlainText(), "Summary\nFull Markdown.")
                self.assertEqual(board.getData(), before)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.deleteLater()

    def test_add_card_from_nonfirst_preview_column_waits_for_hydration(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(KanbanApp, "loadBoards", lambda self: None):
                panel = KanbanApp(parent=None, app=_DummyApp(temp_dir), directory=temp_dir)
            try:
                panel.show()
                panel.addBoard(
                    "Lazy Board",
                    board_payload={
                        "board_name": "Lazy Board",
                        "board_id": "lazy-board",
                        "columns": [
                            {"column_id": "backlog", "column_name": "Backlog", "tasks": [
                                {"task_id": "keep-backlog", "text": "Keep this card"},
                            ]},
                            {"column_id": "review", "column_name": "Review", "tasks": [
                                {"task_id": "keep-review", "text": "Keep this card too"},
                            ]},
                        ],
                    },
                    lazy_hydration=True,
                    start_collapsed=True,
                )
                board = panel.bui_man.boards[0]
                board.setPreparedTaskViews(
                    prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                )
                self.assertTrue(board.beginHydration(mode=board.HYDRATION_WARMING))
                while not board.hydrateStep(max_columns=2, max_tasks=25):
                    pass
                self.assertTrue(board.isPreviewReady())

                backlog, review = board.getColumnsWidgets()
                self.assertIsInstance(review.getTasksWidgets()[0], TaskPreviewWidget)
                review.getMenuBarWidget().action_add_card_here.trigger()
                self.assertEqual(panel._pending_add_board_id, board.board_id)
                self.assertEqual(panel._pending_add_column_id, "review")
                self.assertEqual(len(review.getTasksWidgets()), 1)

                for _ in range(4):
                    if board.isHydrated():
                        break
                    panel.processNextHydrationBoard()
                    panel.hydrate_board_timer.stop()

                self.assertTrue(board.isHydrated())
                cards = board.getColumnsWidgets()[1].getTasksWidgets()
                self.assertEqual([card.getData()["task_id"] for card in cards[:1]], ["keep-review"])
                self.assertEqual(len(cards), 2)
                self.assertEqual(sum(card.wgtMarkdownStackedWidget().isEditor() for card in cards), 1)
                self.assertTrue(cards[-1].wgtMarkdownStackedWidget().isEditor())
                self.assertEqual(len(backlog.getTasksWidgets()), 1)
            finally:
                panel.shutdownForClose(timeout_ms=1000)
                panel.close()
                panel.deleteLater()

    def test_preview_card_edit_opens_markdown_editor_after_hydration(self):
        original_style = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, original_style)
        for style in ("classic gtk", "bento"):
            for density in ("detailed", "compact"):
                with self.subTest(style=style, density=density), tempfile.TemporaryDirectory() as temp_dir:
                    setActiveStylePreset(style)
                    app = _DummyApp(temp_dir)
                    with patch.object(KanbanApp, "loadBoards", lambda self: None):
                        panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                    try:
                        panel.addBoard(
                            "Lazy Board",
                            board_payload={
                                "board_name": "Lazy Board",
                                "board_id": "lazy-board",
                                "columns": [{"column_name": "To Do", "tasks": [
                                    {"task_id": "preview-task", "text": "Summary\n\nFull Markdown."},
                                ]}],
                            },
                            lazy_hydration=True,
                            start_collapsed=True,
                        )
                        board = panel.bui_man.boards[0]
                        board.setCardDensity(density)
                        board.setPreparedTaskViews(
                            prepareBoardTaskViews(board._storedColumnsData(), base_path=temp_dir)
                        )
                        panel.startIdleBoardHydration()
                        panel._onIdleHydrationQuietElapsed()
                        panel.processNextHydrationBoard()
                        panel.hydrate_board_timer.stop()
                        panel.resize(960, 600)
                        panel.show()
                        board.showColumns()
                        preview = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                        self.assertIsInstance(preview, TaskPreviewWidget)
                        self.assertNotEqual(preview.viewer.viewport().cursor().shape(), Qt.OpenHandCursor)

                        if density == "compact":
                            preview.compact_disclosure.actions.menu().actions()[0].trigger()
                        else:
                            QTest.mouseDClick(preview.viewer.viewport(), Qt.LeftButton)
                        panel.processNextHydrationBoard()
                        panel.hydrate_board_timer.stop()

                        card = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                        self.assertIsInstance(card, DraggableTask)
                        self.assertTrue(card.wgtMarkdownStackedWidget().isEditor())
                        self.assertTrue(card.getEditor().acceptRichText())
                        self.assertEqual(card.getEditor().toPlainText(), "Summary\nFull Markdown.")
                        self.assertTrue(card.format_button.isVisible())
                        self.assertTrue(card.editor_menu_button.isVisible())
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

    def test_switching_to_compact_shrinks_the_board_body(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            board = CollapsibleKanbanBoard(
                "Resize", None, _DummyApp(temp_dir),
                column_data=[{"column_name": "To Do", "tasks": [
                    {"text": "Title\n\n" + "\n\n".join(["A full paragraph"] * 15)},
                ]}],
            )
            try:
                board.resize(1350, 720)
                board.show()
                QTest.qWait(100)
                detailed_height = board.body_container.height()
                board.setCardDensity("compact")
                QTest.qWait(100)
                self.assertLess(board.body_container.height(), detailed_height)
                board.setCardDensity("detailed")
                QTest.qWait(100)
                self.assertEqual(board.body_container.height(), detailed_height)
            finally:
                board.deleteLater()

    def test_viewer_cursor_and_drag_gestures(self):
        original_style = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, original_style)

        def send(widget, kind, pos, button, buttons, modifiers=Qt.NoModifier):
            event = QMouseEvent(kind, QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                                button, buttons, modifiers)
            QApplication.sendEvent(widget, event)

        for style in ("classic gtk", "bento"):
            with self.subTest(style=style), tempfile.TemporaryDirectory() as directory:
                setActiveStylePreset(style)
                with patch.object(KanbanApp, "loadBoards", lambda self: None):
                    panel = KanbanApp(None, _DummyApp(directory), directory)
                try:
                    panel.resize(1120, 700)
                    panel.show()
                    panel.addBoard("Drag gestures", board_payload={
                        "board_id": "drag-gestures", "board_name": "Drag gestures",
                        "columns": [{"column_name": "Source", "tasks": [
                            {"text": "A heading wide enough to test selecting rendered text"},
                        ]}, {"column_name": "Target", "tasks": []}],
                    })
                    QApplication.processEvents()
                    board = panel.bui_man.boards[0]
                    card = board.getColumnsWidgets()[0].getTasksWidgets()[0]
                    viewer = card.getViewer()
                    viewport = viewer.viewport()
                    self.assertFalse(viewport.acceptDrops())
                    start, end = QPoint(28, 9), QPoint(130, 9)
                    move = QEvent.MouseMove
                    press, release = QEvent.MouseButtonPress, QEvent.MouseButtonRelease
                    left, none = Qt.LeftButton, Qt.NoButton
                    with patch("ui.KanbanTask.QDrag") as drag:
                        drag.return_value.exec_.return_value = Qt.IgnoreAction
                        send(viewport, move, start, none, none)
                        self.assertEqual(viewport.cursor().shape(), Qt.OpenHandCursor)
                        send(viewport, press, start, left, left)
                        self.assertEqual(viewport.cursor().shape(), Qt.ClosedHandCursor)
                        send(viewport, move, start + QPoint(1, 0), none, left)
                        send(viewport, release, start, left, none)
                        drag.assert_not_called()
                        self.assertEqual(viewport.cursor().shape(), Qt.OpenHandCursor)

                        selection_start = viewer.cursorForPosition(start).position()
                        send(viewport, press, start, left, left, Qt.ShiftModifier)
                        send(viewport, move, end, none, left, Qt.ShiftModifier)
                        send(viewport, release, end, left, none, Qt.ShiftModifier)
                        self.assertEqual(viewer.textCursor().selectionStart(), selection_start)
                        self.assertTrue(viewer.textCursor().hasSelection())
                        drag.assert_not_called()

                        send(viewport, press, start, left, left)
                        send(viewport, move, end, none, left)
                        send(viewport, release, end, left, none)
                        drag.assert_called_once_with(card)
                        drag.return_value.exec_.assert_called_once_with(Qt.MoveAction)
                        self.assertFalse(viewer.textCursor().hasSelection())
                        self.assertFalse(any(column.dropEnabled for column in board.getColumnsWidgets()))
                        self.assertEqual(viewport.cursor().shape(), Qt.OpenHandCursor)

                        QTest.mouseDClick(viewport, left, pos=start)
                        self.assertTrue(card.getEditor().acceptRichText())
                        card.source_action.trigger()
                        card.preview_action.trigger()
                        self.assertIs(card.wgtMarkdownStackedWidget().currentWidget(), viewer)
                        send(viewport, press, start, left, left)
                        send(viewport, move, end, none, left)
                        send(viewport, release, end, left, none)
                        self.assertEqual(drag.call_count, 1)
                        card.leaveEditorMode()

                        board.setCardDensity("compact")
                        QApplication.processEvents()
                        title = card.compact_disclosure.title
                        send(title, press, QPoint(3, 8), left, left)
                        send(title, move, QPoint(65, 8), none, left)
                        send(title, release, QPoint(65, 8), left, none)
                        self.assertEqual(drag.call_count, 2)
                        panel.read_only_mode = True
                        panel.applyReadOnlyState()
                        self.assertEqual(title.cursor().shape(), Qt.ArrowCursor)
                        send(title, press, QPoint(3, 8), left, left)
                        send(title, move, QPoint(65, 8), none, left)
                        send(title, release, QPoint(65, 8), left, none)
                        self.assertEqual(drag.call_count, 2)
                finally:
                    panel.shutdownForClose(timeout_ms=1000)
                    panel.deleteLater()

    def test_density_keeps_full_card_and_order_through_drop_and_save(self):
        """Move a card through the normal drop handler and check the persisted payload."""
        import json
        from pathlib import Path

        from PyQt5.QtCore import QPoint
        from common.common import Saver
        from ui.utils import mimeDataFromDraggableTask

        for density in ("detailed", "compact"):
            with self.subTest(density=density), tempfile.TemporaryDirectory() as temp_dir:
                app = _DummyApp(temp_dir)
                app.getNewSaver = Saver
                text = "# Move me\n\nA searchable body with ![diagram](_assets/diagram.png)."
                with patch.object(KanbanApp, "loadBoards", lambda self: None):
                    panel = KanbanApp(parent=None, app=app, directory=temp_dir)
                try:
                    panel.resize(1280, 720)
                    panel.show()
                    panel.addBoard(
                        "Move test",
                        board_payload={
                            "board_id": "move-test",
                            "board_name": "Move test",
                            "columns": [
                                {"column_name": "Source", "tasks": [
                                    {"task_id": "move-1", "text": text,
                                     "priority": "high", "due": "2027-02-01"},
                                ]},
                                {"column_name": "Target", "tasks": [
                                    {"task_id": "keep-2", "text": "Existing task"},
                                ]},
                            ],
                        },
                    )
                    board = panel.bui_man.boards[0]
                    payload = board.getData()
                    board.setCardDensity(density)
                    self.assertEqual(board.getData(), payload)
                    QApplication.processEvents()
                    source, target = board.getColumnsWidgets()
                    card = source.getTasksWidgets()[0]
                    event = MagicMock()
                    event.source.return_value = card
                    event.mimeData.return_value = mimeDataFromDraggableTask(card)
                    event.pos.return_value = QPoint(8, 0)
                    target.dragEnterEvent(event)
                    target.dropEvent(event)
                    self.assertEqual(event.acceptProposedAction.call_count, 2)
                    self.assertFalse(source.getTasksWidgets())
                    self.assertEqual(len(target.getTasksWidgets()), 2)
                    self.assertTrue(panel.flushPendingSaves(timeout_ms=3000))

                    saved = json.loads(Path(temp_dir, "move-test.json").read_text(encoding="utf-8"))
                    tasks = saved["columns"][1]["tasks"]
                    self.assertEqual([t["task_id"] for t in tasks], ["move-1", "keep-2"])
                    self.assertEqual([t["position"] for t in tasks], [0, 1])
                    self.assertEqual(tasks[0]["text"], text)
                    self.assertEqual(tasks[0]["priority"], "high")
                    self.assertEqual(tasks[0]["due"], "2027-02-01")
                    self.assertEqual(saved["columns"][0]["tasks"], [])

                    moved = target.getTasksWidgets()[0]
                    event.source.return_value = moved
                    event.mimeData.return_value = mimeDataFromDraggableTask(moved)
                    event.pos.return_value = QPoint(8, target.height() + 1)
                    target.dropEvent(event)
                    self.assertEqual([task.getData()["task_id"] for task in target.getTasksWidgets()],
                                     ["keep-2", "move-1"])

                    panel.addBoard("Other board", column_data=[{"column_name": "Rejected", "tasks": []}])
                    other = panel.bui_man.boards[-1].getColumnsWidgets()[0]
                    other.dropEvent(event)
                    event.ignore.assert_called_once()
                    self.assertFalse(other.getTasksWidgets())
                    self.assertEqual(len(target.getTasksWidgets()), 2)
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
                    first, second = board.getColumnByTitle("Todo").getTasksWidgets()
                    self.assertEqual(second.y() - first.geometry().bottom() - 1, 12)
                    self.assertEqual(task.y() - target_column.getMenuBarWidget().height(), 10)
                    left = task.geometry().left() - target_column.contentsRect().left()
                    right = target_column.contentsRect().right() - task.geometry().right()
                    self.assertEqual((left, right), (10, 10))
                    self.assertEqual(first.y(), task.y())
                    expected_width = target_column.contentsRect().width() - 20
                    width_before = task.width()

                    target_column.applyMenuScale(app.getMenuScale())
                    QApplication.instance().processEvents()

                    margins = task.layout().contentsMargins()
                    self.assertLessEqual(task.wgtMarkdownStackedWidget().width()
                                         + margins.left() + margins.right(), task.width())
                    self.assertEqual(width_before, expected_width)
                    self.assertEqual(task.width(), width_before)
                    new_task = target_column.insertTaskAt("New card", emit_signal=False)
                    self.assertEqual(new_task.width(), expected_width)
                    board.setCardDensity("compact")
                    QApplication.instance().processEvents()
                    board._refreshLayout()
                    QApplication.instance().processEvents()
                    self.assertEqual(second.y() - first.geometry().bottom() - 1, 5)
                    self.assertEqual(task.y() - target_column.getMenuBarWidget().height(), 10)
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
                        column.contentsRect().width()
                        - column.tasks_layout.contentsMargins().left()
                        - column.tasks_layout.contentsMargins().right()
                    )
                    width_before = task.width()

                    QTest.mouseMove(task, task.rect().center())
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
                dialog.spin_ui_font_scale.setValue(115)
                self.assertEqual(dummy_app.getUiFontScale(), 1.15)
                dialog._headingFontChanged(QFont("Arial"))
                self.assertEqual(dummy_app.getBoardHeadingFontFamily(), "Arial")
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_settings_scales_are_percent_controls_and_store_factors(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                dialog.spin_menu_scale.setValue(120)
                dialog.spin_card_scale.setValue(125)
                dialog.spin_ui_font_scale.setValue(110)
                self.assertEqual(app.getMenuScale(), 1.2)
                self.assertEqual(app.getCardFontScale(), 1.25)
                self.assertEqual(app.getUiFontScale(), 1.1)
                for control in (dialog.spin_menu_scale, dialog.spin_card_scale, dialog.spin_ui_font_scale):
                    self.assertEqual(control.suffix(), "%")
                    self.assertEqual(control.decimals(), 0)
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_ui_scale_field_displays_clamped_applied_value(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                from ui.const import clampUiFontScale

                app.setUiFontScale = lambda value: setattr(app, "ui_font_scale", clampUiFontScale(value))
                dialog.spin_ui_font_scale.setValue(117)
                self.assertEqual(app.getUiFontScale(), 1.15)
                self.assertEqual(dialog.spin_ui_font_scale.value(), 115)
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_global_column_types_dialog_keeps_dirty_advanced_draft(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                draft = json.loads(dialog.editor_raw_config.toPlainText())
                draft["MenuScale"] = 1.2
                text = json.dumps(draft, indent=2)
                dialog.editor_raw_config.setPlainText(text)
                fake_editor = MagicMock()
                fake_editor.exec_.return_value = 1
                with patch("ui.dialogs.GlobalColumnTypesDialog", return_value=fake_editor):
                    dialog._openGlobalColumnTypesDialog()
                self.assertEqual(dialog.editor_raw_config.toPlainText(), text)
                self.assertTrue(dialog.btn_apply_config.isEnabled())
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_missing_heading_font_uses_resolved_ordered_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            app.board_heading_font_family = "KanbanPMS Missing Test Font"
            dialog = SettingsDialog(app)
            try:
                resolved = getResolvedBoardHeadingFontFamily(app.getBoardHeadingFontFamily())
                self.assertEqual(dialog.font_heading.currentFont().family(), resolved)
                self.assertIn(resolved, dialog.lbl_heading_status.text())
                self.assertIn("unavailable", dialog.lbl_heading_status.text())
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_advanced_draft_refreshes_when_opened_and_apply_tracks_semantic_edits(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                dialog.tabs.setCurrentWidget(dialog.advanced_tab)
                self.assertFalse(dialog.btn_apply_config.isEnabled())
                app.config.snapshot["MenuScale"] = 1.3
                dialog.tabs.setCurrentWidget(dialog.appearance_tab)
                dialog.tabs.setCurrentWidget(dialog.advanced_tab)
                self.assertEqual(json.loads(dialog.editor_raw_config.toPlainText())["MenuScale"], 1.3)
                self.assertFalse(dialog.btn_apply_config.isEnabled())
                draft = json.loads(dialog.editor_raw_config.toPlainText())
                draft["MenuScale"] = 1.2
                dialog.editor_raw_config.setPlainText(json.dumps(draft, indent=2))
                self.assertTrue(dialog.btn_apply_config.isEnabled())
                dialog.editor_raw_config.setPlainText(json.dumps(draft, separators=(",", ":")))
                self.assertTrue(dialog.btn_apply_config.isEnabled())
                draft["MenuScale"] = 1.3
                dialog.editor_raw_config.setPlainText(json.dumps(draft, indent=4))
                self.assertFalse(dialog.btn_apply_config.isEnabled())
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_advanced_apply_merges_disjoint_live_and_draft_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                draft = json.loads(dialog.editor_raw_config.toPlainText())
                draft["MenuScale"] = 1.2
                dialog.editor_raw_config.setPlainText(json.dumps(draft))
                app.config.snapshot["CardFontScale"] = 1.3
                dialog.applyRawConfig()
                self.assertEqual(app.config.snapshot["MenuScale"], 1.2)
                self.assertEqual(app.config.snapshot["CardFontScale"], 1.3)
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_incomplete_advanced_draft_survives_tab_switch_and_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            app = _DummyApp(directory)
            dialog = SettingsDialog(app)
            try:
                dialog.tabs.setCurrentWidget(dialog.advanced_tab)
                dialog.editor_raw_config.clear()
                dialog.tabs.setCurrentWidget(dialog.appearance_tab)
                dialog.tabs.setCurrentWidget(dialog.advanced_tab)
                self.assertEqual(dialog.editor_raw_config.toPlainText(), "")
                with patch.object(app, "replaceConfig") as replace, patch("ui.dialogs.errorBox") as error:
                    dialog.btn_apply_config.click()
                    replace.assert_not_called()
                    error.assert_called_once()
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_advanced_conflict_cancel_preserves_draft_and_live_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            app = _DummyApp(temp_dir)
            dialog = SettingsDialog(app)
            try:
                draft = json.loads(dialog.editor_raw_config.toPlainText())
                draft["MenuScale"] = 1.2
                text = json.dumps(draft, indent=2)
                dialog.editor_raw_config.setPlainText(text)
                app.config.snapshot["MenuScale"] = 1.4
                with patch.object(dialog, "_chooseConfigConflictResolution", return_value="cancel") as choose:
                    dialog.applyRawConfig()
                choose.assert_called_once_with([("MenuScale",)])
                self.assertEqual(dialog.editor_raw_config.toPlainText(), text)
                self.assertTrue(dialog.btn_apply_config.isEnabled())
                self.assertEqual(app.config.snapshot["MenuScale"], 1.4)
            finally:
                dialog.close()
                dialog.deleteLater()

    def test_advanced_conflict_dialog_applies_selected_value_and_independent_edits(self):
        for label, expected in (("Use Current", 1.4), ("Use Draft", 1.2)):
            with self.subTest(choice=label), tempfile.TemporaryDirectory() as directory:
                app = _DummyApp(directory)
                dialog = SettingsDialog(app)
                try:
                    draft = json.loads(dialog.editor_raw_config.toPlainText())
                    draft.update(MenuScale=1.2, CloseToTray=True)
                    dialog.editor_raw_config.setPlainText(json.dumps(draft))
                    app.config.snapshot.update(MenuScale=1.4, CardFontScale=1.3)

                    def choose():
                        box = dialog.findChild(QMessageBox)
                        for button in box.buttons():
                            if button.text() == label:
                                button.click()
                                return
                        box.reject()

                    QTimer.singleShot(0, choose)
                    dialog.applyRawConfig()
                    self.assertEqual(app.config.snapshot["MenuScale"], expected)
                    self.assertEqual(app.config.snapshot["CardFontScale"], 1.3)
                    self.assertTrue(app.config.snapshot["CloseToTray"])
                    self.assertFalse(dialog.btn_apply_config.isEnabled())
                finally:
                    dialog.close()
                    dialog.deleteLater()

    def test_config_merge_keeps_dotted_keys_and_nested_deletions(self):
        base = {"user.key": {"remove": 1, "conflict": 1}, "keep": 1}
        live = {"user.key": {"conflict": 2}, "keep": 1}
        draft = {"user.key": {"remove": 1, "conflict": 3}, "keep": 2}

        merged, conflicts = SettingsDialog._mergeConfigSnapshots(base, live, draft)
        self.assertEqual(conflicts, [("user.key", "conflict")])
        self.assertEqual(merged, {"user.key": {"conflict": 3}, "keep": 2})

        current, current_conflicts = SettingsDialog._mergeConfigSnapshots(
            base, live, draft, conflict_choice="current"
        )
        self.assertEqual(current_conflicts, [("user.key", "conflict")])
        self.assertEqual(current, {"user.key": {"conflict": 2}, "keep": 2})

    def test_config_merge_resolves_conflicting_deletion_by_selected_side(self):
        base = {"user.key": {"entry": {"value": 1}}}
        live = {"user.key": {}}
        draft = {"user.key": {"entry": {"value": 2}}}

        current, conflicts = SettingsDialog._mergeConfigSnapshots(
            base, live, draft, conflict_choice="current"
        )
        self.assertEqual(conflicts, [("user.key", "entry")])
        self.assertEqual(current, {"user.key": {}})
        draft_result, _ = SettingsDialog._mergeConfigSnapshots(
            base, live, draft, conflict_choice="draft"
        )
        self.assertEqual(draft_result, draft)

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
                self.assertIn("border-left: 2px solid #cd5c5c", getColumnMenuBarStyle(1.0, "#cd5c5c"))
                self.assertNotIn("Consolas", getTaskMetadataChipStyle("tag"))
                self.assertNotIn("#cd5c5c", getTaskCardStyle(1.0))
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
            archive_path = os.path.join(backup_dir, "kanbanpms-backup-20261201T120000000000Z-00000000.zip")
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
