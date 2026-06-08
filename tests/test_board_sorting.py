import tempfile
import unittest

from PyQt5.QtWidgets import QApplication, QVBoxLayout, QWidget

from common.common import (
    BOARD_SORT_MODE_MANUAL,
    BOARD_SORT_MODE_SELECTED_COLUMN,
    BOARD_SORT_MODE_TODO,
    Saver,
    defaultColumnTypeCatalog,
)
from ui.KanbanApp import BoardsUiManager
from ui.KanbanBoard import CollapsibleKanbanBoard


class _DummyLogger:
    def info(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None


class _DummyApp:
    def getLogger(self):
        return _DummyLogger()


class _BoardDummyApp:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.listeners = []
        self.global_column_type_catalog = defaultColumnTypeCatalog()

    def getLogger(self):
        return _DummyLogger()

    def getMenuScale(self):
        return 1.0

    def getCardFontScale(self):
        return 1.0

    def getMarkdownCss(self):
        return ""

    def getDataDirectory(self):
        return self.data_dir

    def getGlobalColumnTypeCatalog(self):
        return dict(self.global_column_type_catalog)

    def registerThemeListener(self, listener):
        self.listeners.append(listener)

    def registerStylePresetListener(self, listener):
        self.listeners.append(listener)

    def registerUiFontScaleListener(self, listener):
        self.listeners.append(listener)

    def registerUiTextColorListener(self, listener):
        self.listeners.append(listener)

    def registerGlobalColumnTypeCatalogListener(self, listener):
        self.listeners.append(listener)


class _DummyBoard(QWidget):
    def __init__(self, board_id, index, pinned=False, todo=0, in_progress=0, selected=0):
        super().__init__()
        self.board_id = board_id
        self.index_in_parent_layout = index
        self.display_index = index
        self.pinned = pinned
        self._todo = todo
        self._in_progress = in_progress
        self._selected = selected

    def initSaver(self):
        return None

    def setDirtyCallback(self, _callback):
        return None

    def setForceSave(self):
        return None

    def needsToSaveThisBoard(self):
        return False

    def resetNeedsSavingFlagForThisBoard(self):
        return None

    def countTodoTasks(self):
        return self._todo

    def countInProgressTasks(self):
        return self._in_progress

    def countSelectedColumnTasks(self, _selected_column_name):
        return self._selected


class BoardSortingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QApplication.instance() or QApplication([])

    def _build_manager(self, boards):
        host = QWidget()
        layout = QVBoxLayout(host)
        manager = BoardsUiManager(parent=host, app=_DummyApp(), layout=layout)
        for board in boards:
            manager.addBoard(board)
        return manager

    def test_manual_order_keeps_pinned_group_first(self):
        manager = self._build_manager(
            [
                _DummyBoard("a", 0, pinned=False),
                _DummyBoard("b", 1, pinned=True),
                _DummyBoard("c", 2, pinned=False),
                _DummyBoard("d", 3, pinned=True),
            ]
        )

        ordered = manager.getDisplayOrderedBoards(sort_mode=BOARD_SORT_MODE_MANUAL)

        self.assertEqual([board.board_id for board in ordered], ["b", "d", "a", "c"])

    def test_metric_sort_uses_manual_order_as_tiebreaker(self):
        manager = self._build_manager(
            [
                _DummyBoard("a", 0, pinned=False, todo=1),
                _DummyBoard("b", 1, pinned=True, todo=2),
                _DummyBoard("c", 2, pinned=False, todo=1),
                _DummyBoard("d", 3, pinned=True, todo=5),
            ]
        )

        ordered = manager.getDisplayOrderedBoards(sort_mode=BOARD_SORT_MODE_TODO)

        self.assertEqual([board.board_id for board in ordered], ["d", "b", "a", "c"])

    def test_selected_column_sort_and_pin_group_navigation(self):
        manager = self._build_manager(
            [
                _DummyBoard("a", 0, pinned=False, selected=2),
                _DummyBoard("b", 1, pinned=True, selected=1),
                _DummyBoard("c", 2, pinned=False, selected=5),
                _DummyBoard("d", 3, pinned=True, selected=4),
            ]
        )

        ordered = manager.getDisplayOrderedBoards(
            sort_mode=BOARD_SORT_MODE_SELECTED_COLUMN,
            selected_column_name="in-progress",
        )

        self.assertEqual([board.board_id for board in ordered], ["d", "b", "c", "a"])
        self.assertEqual(manager.previousBoardInPinGroup(manager.boards[2]).board_id, "a")
        self.assertEqual(manager.nextBoardInPinGroup(manager.boards[1]).board_id, "d")

    def test_real_board_type_counts_use_resolved_types_but_selected_column_sort_is_exact_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _BoardDummyApp(temp_dir)
            board = CollapsibleKanbanBoard(
                title="Release Board",
                parent=host,
                app=app,
                saver=Saver(temp_dir),
                column_data=[
                    {
                        "column_name": "Completed",
                        "column_type": "",
                        "tasks": [{"text": "Ship v1"}],
                    },
                    {
                        "column_name": "Focus",
                        "column_type": "todo",
                        "tasks": [{"text": "Next item"}],
                    },
                ],
            )
            try:
                self.assertEqual(board.countTasksForType("done"), 1)
                self.assertEqual(board.countTodoTasks(), 1)
                self.assertEqual(board.countSelectedColumnTasks("Completed"), 1)
                self.assertEqual(board.countSelectedColumnTasks("done"), 0)
            finally:
                board.deleteLater()
                host.deleteLater()

    def test_board_local_overrides_beat_global_and_reverting_restores_global(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _BoardDummyApp(temp_dir)
            app.global_column_type_catalog = {
                **defaultColumnTypeCatalog(),
                "ship": {
                    "label": "Shipped",
                    "aliases": ["released"],
                    "accent_color": "#112233",
                    "builtin": False,
                },
            }
            board = CollapsibleKanbanBoard(
                title="Release Board",
                parent=host,
                app=app,
                saver=Saver(temp_dir),
                column_data=[
                    {
                        "column_name": "Released",
                        "column_type": "ship",
                        "tasks": [{"text": "Ship v1"}],
                    }
                ],
                column_type_catalog_overrides={
                    "ship": {
                        "label": "Board Ship",
                        "aliases": ["released"],
                        "accent_color": "#445566",
                        "builtin": False,
                    }
                },
            )
            try:
                column = board.getColumnsWidgets()[0]
                self.assertEqual(board.getColumnTypeCatalog()["ship"]["accent_color"], "#445566")
                self.assertEqual(column.getAccentColor(), "#445566")

                board.applyColumnTypeConfiguration({}, {column.column_id: "ship"})

                self.assertEqual(board.getColumnTypeCatalog()["ship"]["accent_color"], "#112233")
                self.assertEqual(column.getAccentColor(), "#112233")
            finally:
                board.deleteLater()
                host.deleteLater()

    def test_global_column_type_update_refreshes_board_without_marking_dirty(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _BoardDummyApp(temp_dir)
            board = CollapsibleKanbanBoard(
                title="Doing Board",
                parent=host,
                app=app,
                saver=Saver(temp_dir),
                column_data=[{"column_name": "Doing", "tasks": [{"text": "Task"}]}],
            )
            try:
                self.assertFalse(board.needsToSaveThisBoard())
                column = board.getColumnsWidgets()[0]
                board.setGlobalColumnTypeCatalog(
                    {
                        **defaultColumnTypeCatalog(),
                        "in_progress": {
                            "label": "In Progress",
                            "aliases": ["doing"],
                            "accent_color": "#778899",
                            "builtin": True,
                        },
                    },
                    emit_signal=False,
                )

                self.assertEqual(column.getAccentColor(), "#778899")
                self.assertFalse(board.needsToSaveThisBoard())
            finally:
                board.deleteLater()
                host.deleteLater()

    def test_lazy_board_uses_payload_for_counts_search_and_snapshots_without_hydration(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _BoardDummyApp(temp_dir)
            payload = {
                "board_name": "Lazy Release",
                "board_id": "lazy-release",
                "columns": [
                    {
                        "column_name": "Todo",
                        "column_type": "",
                        "tasks": [{"text": "Needle task", "priority": "high"}],
                    },
                    {
                        "column_name": "Doing",
                        "column_type": "",
                        "tasks": [{"text": "Active work"}],
                    },
                ],
            }
            board = CollapsibleKanbanBoard(
                title="Lazy Release",
                parent=host,
                app=app,
                saver=Saver(temp_dir),
                board_payload=payload,
                lazy_hydration=True,
                start_collapsed=True,
            )
            try:
                self.assertFalse(board.isHydrated())
                self.assertEqual(board.countTodoTasks(), 1)
                self.assertEqual(board.countInProgressTasks(), 1)
                self.assertEqual(board.countSelectedColumnTasks("Todo"), 1)

                board.setSearchFilters("needle", priority_filter="high")
                self.assertFalse(board.isHydrated())
                self.assertFalse(board._search_forced_header_only)

                snapshot = board.getData()
                self.assertEqual(snapshot["board_name"], "Lazy Release")
                self.assertEqual(len(snapshot["columns"]), 2)
                self.assertFalse(board.isHydrated())
            finally:
                board.deleteLater()
                host.deleteLater()

    def test_lazy_board_metadata_edits_update_payload_without_hydration(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            host = QWidget()
            app = _BoardDummyApp(temp_dir)
            board = CollapsibleKanbanBoard(
                title="Metadata",
                parent=host,
                app=app,
                saver=Saver(temp_dir),
                board_payload={
                    "board_name": "Metadata",
                    "board_id": "metadata-board",
                    "columns": [{"column_name": "Todo", "tasks": []}],
                },
                lazy_hydration=True,
                start_collapsed=True,
            )
            try:
                board.clearDirty()
                board.setPinnedState(True)
                self.assertTrue(board.needsToSaveThisBoard())
                self.assertFalse(board.isHydrated())
                self.assertTrue(board.getData()["pinned"])

                board.clearDirty()
                board.setTitle("Metadata Updated")
                self.assertFalse(board.isHydrated())
                self.assertEqual(board.getData()["board_name"], "Metadata Updated")
                self.assertTrue(board.needsToSaveThisBoard())
            finally:
                board.deleteLater()
                host.deleteLater()


if __name__ == "__main__":
    unittest.main()
