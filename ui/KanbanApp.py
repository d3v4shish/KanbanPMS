import os
import re
import time
from datetime import datetime

from PyQt5 import sip
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QProgressBar, QAbstractButton,
    QHBoxLayout, QScrollArea, QSplitter, QLabel, QLineEdit, QSizePolicy,
    QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QShortcut, QFileDialog, QInputDialog, QMessageBox,
    QAction, QActionGroup, QDialog, QMenu, QMenuBar, QToolButton, QStyle,
)
from PyQt5.QtCore import Qt, QEvent, QPoint, QRect, QSignalBlocker, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QKeySequence

from .KanbanBoard import *
from .KanbanTask import DraggableTask, TaskPreviewWidget, prepareBoardTaskViews
from .VimiumHints import VimHintOverlay
from .const import *
from .CustomWidget import *
from .utils import *
from common.common import (
    ARCHIVED_CATEGORY_NAME,
    BOARD_SORT_MODE_IN_PROGRESS,
    BOARD_SORT_MODE_MANUAL,
    BOARD_SORT_MODE_SELECTED_COLUMN,
    BOARD_SORT_MODE_TODO,
    createDirectoryIfNotExists,
    generateBoardStorageId,
    migrate_board_payload,
    normalizeTaskData,
)
from common.import_export import export_board, export_category, import_category
from common.locking import (
    acquire_category_lock,
    force_remove_category_lock,
    inspect_category_lock,
    release_category_lock,
)
from common.save_coordinator import SaveCoordinator


##
# BoardsManager: KanbanApp adds a list of boards in its scroll_area.
# Basically a cache of Boards thats added to scroll_layout.
# Also, adds to scroll_layout, so UI manager.
##
class BoardsUiManager:
    def __init__(self, parent, app, layout: QVBoxLayout):
        """ 
        layout: Layout inside ScrollArea in MainWindow
        """
        self.app = app
        self.log = app.getLogger()
        
        self.layout: QVBoxLayout                  = layout
        self.boards: list[CollapsibleKanbanBoard] = []
        self.dirty_boards = set()
        self._last_display_signature = ()
        self._title_counts = {}
        
        # 
        self.layout.setContentsMargins(2,2,2,2)
        self.layout.setSpacing(5)
        self.layout.setAlignment(Qt.AlignTop)
    
    def isTitleAvailable(self, title, exclude_board=None):
        title = str(title or "").strip()
        count = self._title_counts.get(title, 0)
        if exclude_board is not None and getattr(exclude_board, "title", "") == title:
            return count <= 1
        return count <= 0

    def _recordBoardTitle(self, title):
        title = str(title or "").strip()
        if not title:
            return
        self._title_counts[title] = self._title_counts.get(title, 0) + 1

    def _discardBoardTitle(self, title):
        title = str(title or "").strip()
        if not title:
            return
        count = self._title_counts.get(title, 0)
        if count <= 1:
            self._title_counts.pop(title, None)
        else:
            self._title_counts[title] = count - 1

    def noteBoardTitleChanged(self, old_title, new_title):
        old_title = str(old_title or "").strip()
        new_title = str(new_title or "").strip()
        if old_title == new_title:
            return
        self._discardBoardTitle(old_title)
        self._recordBoardTitle(new_title)
        self._last_display_signature = ()
    
    def getIndexOfBoard(self, board):
        try:
            return self.boards.index(board)
        except ValueError:
            # board is not present kind of, not propagate failure
            return 0
    
    def getNumOfBoards(self):
        return len(self.boards)
    
    
    def addBoard(self, board: CollapsibleKanbanBoard):
        if hasattr(board, "setDirtyCallback"):
            board.setDirtyCallback(self.markBoardDirty)
        board.index_in_parent_layout = len(self.boards)
        if hasattr(board, "initSaver"):
            board.initSaver()
        self.layout.addWidget(board)
        self.boards.append(board)
        self._recordBoardTitle(getattr(board, "title", ""))
        self._last_display_signature = ()
    
    def removeBoard(self, board:CollapsibleKanbanBoard, delete_data=True):
        self.dirty_boards.discard(board)
        self.boards.remove(board)
        self._discardBoardTitle(getattr(board, "title", ""))
        self.layout.removeWidget(board)
        self._last_display_signature = ()
        self.reindexBoards()
        for remaining_board in self.boards:
            remaining_board.setForceSave()
        if delete_data:
            board.deleteData()
        board.deleteLater()
        
    
    def hideAllBoards(self):
        for board in self.boards:
            board.hideColumns()
    
    def showAllBoards(self):
        for board in self.boards:
            board.showColumns()
    
    def swapBoards(self, board1, board2): 
        if board1 == board2:
            return 
        idx_board1 = self.getIndexOfBoard(board1)
        idx_board2 = self.getIndexOfBoard(board2)
        self.boards[idx_board1], self.boards[idx_board2] = self.boards[idx_board2], self.boards[idx_board1]
        self._last_display_signature = ()
        self.reindexBoards()

    def swapAndSetForceSaveBoards(self, board1, board2):
        self.swapBoards(board1, board2)
        board1.setForceSave()
        board2.setForceSave()

    def markBoardDirty(self, board: CollapsibleKanbanBoard):
        if board in self.boards:
            self.dirty_boards.add(board)

    def getDirtyBoardsSnapshot(self):
        self.reindexBoards()
        snapshots = []
        for board in self.boards:
            if board in self.dirty_boards or board.needsToSaveThisBoard():
                payload = board.getData()
                snapshots.append(
                    {
                        "board": board,
                        "saver": board.saver,
                        "payload": payload,
                        "revision": board.dirtyRevision() if hasattr(board, "dirtyRevision") else None,
                    }
                )
        return snapshots

    def hasDirtyBoards(self):
        return any(board in self.dirty_boards or board.needsToSaveThisBoard() for board in self.boards)

    def clearSavedBoardRevision(self, board, revision):
        if board not in self.boards:
            self.dirty_boards.discard(board)
            return True
        if hasattr(board, "clearSavedRevision"):
            cleared = board.clearSavedRevision(revision)
        else:
            cleared = True
            board.resetNeedsSavingFlagForThisBoard()
        if cleared:
            self.dirty_boards.discard(board)
        else:
            self.dirty_boards.add(board)
        return cleared

    def clearDirtyBoards(self, boards):
        for board in boards:
            self.dirty_boards.discard(board)
            board.resetNeedsSavingFlagForThisBoard()

    def reindexBoards(self):
        for idx, board in enumerate(self.boards):
            if getattr(board, "index_in_parent_layout", None) != idx:
                board.index_in_parent_layout = idx
                board.initSaver()

    def getManualGroupBoards(self, pinned):
        return [board for board in self.boards if bool(getattr(board, "pinned", False)) == bool(pinned)]

    def previousBoardInPinGroup(self, board):
        group = self.getManualGroupBoards(getattr(board, "pinned", False))
        try:
            index = group.index(board)
        except ValueError:
            return board
        if index <= 0:
            return board
        return group[index - 1]

    def nextBoardInPinGroup(self, board):
        group = self.getManualGroupBoards(getattr(board, "pinned", False))
        try:
            index = group.index(board)
        except ValueError:
            return board
        if index >= len(group) - 1:
            return board
        return group[index + 1]

    def getDisplayOrderedBoards(self, sort_mode=BOARD_SORT_MODE_MANUAL, selected_column_name=""):
        if sort_mode == BOARD_SORT_MODE_MANUAL:
            return sorted(
                self.boards,
                key=lambda board: (
                    0 if getattr(board, "pinned", False) else 1,
                    int(getattr(board, "index_in_parent_layout", 0)),
                ),
            )

        def metric(board):
            if sort_mode == BOARD_SORT_MODE_TODO:
                return board.countTodoTasks() if hasattr(board, "countTodoTasks") else 0
            if sort_mode == BOARD_SORT_MODE_IN_PROGRESS:
                return board.countInProgressTasks() if hasattr(board, "countInProgressTasks") else 0
            if sort_mode == BOARD_SORT_MODE_SELECTED_COLUMN:
                return board.countSelectedColumnTasks(selected_column_name) if hasattr(board, "countSelectedColumnTasks") else 0
            return 0

        return sorted(
            self.boards,
            key=lambda board: (
                0 if getattr(board, "pinned", False) else 1,
                -metric(board),
                int(getattr(board, "index_in_parent_layout", 0)),
            ),
        )

    def applyBoardDisplayOrder(self, sort_mode=BOARD_SORT_MODE_MANUAL, selected_column_name=""):
        ordered = self.getDisplayOrderedBoards(sort_mode=sort_mode, selected_column_name=selected_column_name)
        signature = tuple(getattr(board, "board_id", id(board)) for board in ordered)
        if signature == self._last_display_signature:
            return ordered
        for board in self.boards:
            self.layout.removeWidget(board)
        for index, board in enumerate(ordered):
            self.layout.insertWidget(index, board)
        self._last_display_signature = signature
        return ordered

class LoadWorker(QThread):
    """ 
    async loads the data: 
        Emits         : progress -> int     : value for progress bar
        Emits         : boards_loaded -> str, list, int: name of board, list of dicts (column data), index of board
        Emits         : finished ->         : when it is finished
    """
    progress     = pyqtSignal(int)
    boards_loaded = pyqtSignal(int, list)
    finished     = pyqtSignal(int)

    def __init__(self, saver, generation=0):
        super().__init__()
        self.saver = saver
        self.generation = int(generation)

    def run(self):
        loaded_dicts = self.saver.load()
        self.boards_loaded.emit(self.generation, loaded_dicts)
        self.progress.emit(100 if loaded_dicts else 0)
        self.finished.emit(self.generation)


class PrepareBoardTaskViewsWorker(QThread):
    prepared = pyqtSignal(int, str, object)
    finished = pyqtSignal(int, str)

    def __init__(self, generation, board_id, columns_data, base_path):
        super().__init__()
        self.generation = int(generation)
        self.board_id = str(board_id or "")
        self.columns_data = list(columns_data or [])
        self.base_path = str(base_path or "")

    def run(self):
        prepared_columns = []
        for column in self.columns_data:
            if self.isInterruptionRequested():
                break
            prepared_columns.extend(
                prepareBoardTaskViews([column], base_path=self.base_path, render_html=False)
            )
        if not self.isInterruptionRequested():
            self.prepared.emit(self.generation, self.board_id, prepared_columns)
        self.finished.emit(self.generation, self.board_id)


##
# KanbanApp
# - Actual vertical list of Kanban Boards.
# 
##
class ToolbarSurface(QWidget):
    def paintEvent(self, event):
        super().paintEvent(event)
        bento_radius = 0 if self.objectName() == "kanban-toolbar-row" else None
        paintBottomShadow(self, UI_COLORS["app_bg"], depth=2, bento_radius=bento_radius)


class KanbanApp(QWidget):
    boardLoadCompleted = pyqtSignal()

    IDLE_HYDRATION_QUIET_MS = 1200
    IDLE_HYDRATION_MAX_COLUMNS = 1
    IDLE_HYDRATION_MAX_TASKS = 10
    IDLE_HYDRATION_SLICE_DELAY_MS = 32
    IDLE_HYDRATION_SLICE_TIME_BUDGET_MS = 0
    EXPLICIT_HYDRATION_MAX_COLUMNS = 1
    EXPLICIT_HYDRATION_MAX_TASKS = 25
    EXPLICIT_HYDRATION_SLICE_DELAY_MS = 8
    EXPLICIT_HYDRATION_SLICE_TIME_BUDGET_MS = 0

    def __init__(self, parent, app, directory=None):
        super().__init__(parent=parent)
        
        self.app = app
        self.log = self.app.getLogger()
        
        self.setWindowTitle("Kanban Board")
        self.setGeometry(DEF_X, DEF_Y, DEF_W, DEF_H)

        # Base Init
        self.saver = self.app.getNewSaver(directory)
        self.directory = directory
        self._pending_search_query = ""
        self._pending_add_board_id = None
        self._pending_add_column_id = None
        self._applied_search_query = ""
        self._last_save_status = ""
        self._save_status_failed = False
        self._save_status_interactive = False
        self._save_status_show_retry = False
        self._save_status_tooltip = ""
        self._save_status_text = ""
        self._backup_status_text = ""
        self._compact_layout = False
        self._backup_status_snapshot = self.app.getBackupStatus()
        self._is_shutting_down = False
        self._is_loading = False
        self.boards: list[CollapsibleKanbanBoard] = [] ## keeps a list of all the attached boards.
        self.save_coordinator = SaveCoordinator(self.log)
        self.undo_stack = []
        self.undo_stack_limit = 20
        self.undo_banner_duration_ms = 5000
        self.read_only_mode = False
        self._loaded_board_payloads = []
        self._loaded_board_total = 0
        self._loaded_board_index = 0
        self._loaded_board_ui_finished = False
        self._load_thread_finished = False
        self._hydration_explicit_queue = []
        self._idle_hydration_started = False
        self._idle_hydration_ready = False
        self._hydrating_board_id = ""
        self._preview_prepare_worker = None
        self._preview_prepare_board_id = ""
        self._load_generation = 0
        self._preview_generation = 0
        self.vim_navigation_enabled = False
        self._vim_pending_prefix = ""
        self.keyboard_selected_board = None
        self.hint_overlay = None
        self._chrome_host = None
        self._keyboard_event_filter_installed = False
        self.category_name = os.path.basename(self.directory or "") or "default"
        stored_sort = self.app.getConfig().getCategoryBoardSort(self.category_name)
        self.board_sort_mode = stored_sort.get("mode", BOARD_SORT_MODE_MANUAL)
        self.board_sort_selected_column = stored_sort.get("selected_column_name", "")
        self.lock_handle = acquire_category_lock(self.directory, logger=self.log) if self.directory else None
        if self.directory and self.lock_handle is None:
            self.read_only_mode = True
            self.log.warning(
                "Category opened in read-only mode due to active lock",
                extra={
                    "event": "lock.acquire",
                    "category": self.category_name,
                    "path": self.directory,
                    "result": "blocked",
                },
            )
        
        self.log.info(f"KanbanApp: Directory - {self.directory}")    
        
        # UI Init:
        self.initUi()
        self.initKeyboardNavigationUi()
        # Handler:
        self.initHandlers()
        # Timer
        self.initTimer()
        # Boards Manager: needs UI to be init to have layout info
        self.bui_man = BoardsUiManager( parent=self, app=self.app, layout=self.scroll_layout)
        self.board_order_timer = QTimer(self)
        self.board_order_timer.setSingleShot(True)
        self.board_order_timer.timeout.connect(self.applyBoardOrdering)
        self.load_board_timer = QTimer(self)
        self.load_board_timer.setSingleShot(True)
        self.load_board_timer.timeout.connect(self.processNextLoadedBoard)
        self.hydrate_board_timer = QTimer(self)
        self.hydrate_board_timer.setSingleShot(True)
        self.hydrate_board_timer.timeout.connect(self.processNextHydrationBoard)
        self.idle_hydration_quiet_timer = QTimer(self)
        self.idle_hydration_quiet_timer.setSingleShot(True)
        self.idle_hydration_quiet_timer.timeout.connect(self._onIdleHydrationQuietElapsed)
        self.scroll_area.viewport().installEventFilter(self)
        self.scroll_area.verticalScrollBar().installEventFilter(self)
        self.scroll_area.horizontalScrollBar().installEventFilter(self)
        self.scroll_area.verticalScrollBar().sliderMoved.connect(lambda _value: self.noteUserInteraction("scroll"))
        self.scroll_area.horizontalScrollBar().sliderMoved.connect(lambda _value: self.noteUserInteraction("scroll"))
        self.scroll_area.verticalScrollBar().actionTriggered.connect(lambda _action: self.noteUserInteraction("scroll"))
        self.scroll_area.horizontalScrollBar().actionTriggered.connect(lambda _action: self.noteUserInteraction("scroll"))
        self.installKeyboardNavigationEventFilter()
        self.app.registerMenuScaleListener(self.applyMenuScale)
        self.app.registerCardFontScaleListener(self.applyCardFontScale)
        self.app.registerThemeListener(self.applyTheme)
        self.app.registerStylePresetListener(self.applyStylePreset)
        self.app.registerUiFontScaleListener(self.applyUiFontScale)
        self.app.registerUiTextColorListener(self.applyUiTextColor)
        self.app.registerBoardHeadingFontFamilyListener(self.applyBoardHeadingFontFamily)
        self.app.registerBackupStatusListener(self.applyBackupStatus)
        self.app.registerGlobalColumnTypeCatalogListener(self.applyGlobalColumnTypeCatalog)
        self.applyMenuScale(self.app.getMenuScale())
        self.applyCardFontScale(self.app.getCardFontScale())
        self.applyBackupStatus(self._backup_status_snapshot)
        self.applyReadOnlyState()
        # Load Boards
        self.loadBoards()
    
    #
    # Timer
    #
    def initTimer(self):
        self.auto_save_timer = QTimer(self)
        self.auto_save_timer.timeout.connect(self.saveAllTimer)
        self.auto_save_timer.start(10000)  # 10000 ms = 10 seconds
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.applyPendingSearchFilter)
        self.save_result_timer = QTimer(self)
        self.save_result_timer.timeout.connect(self.processSaveResults)
        self.save_result_timer.start(250)
        self.undo_banner_timer = QTimer(self)
        self.undo_banner_timer.setSingleShot(True)
        self.undo_banner_timer.timeout.connect(self.hideUndoBanner)
        
    #
    # UI
    #
    def _formatShortcutText(self, shortcut):
        if isinstance(shortcut, QAction):
            sequence = shortcut.shortcut()
        elif isinstance(shortcut, QShortcut):
            sequence = shortcut.key()
        elif isinstance(shortcut, QKeySequence):
            sequence = shortcut
        else:
            sequence = QKeySequence(str(shortcut or "").strip())
        if sequence.isEmpty():
            return ""
        return sequence.toString(QKeySequence.NativeText)

    def _tooltipWithShortcut(self, base_text, shortcut):
        hint = self._formatShortcutText(shortcut)
        return f"{base_text} ({hint})" if hint else base_text

    def _registerActionShortcut(self, action, sequence):
        key_sequence = QKeySequence(str(sequence or "").strip())
        action.setShortcut(key_sequence)
        action.setShortcutContext(Qt.WindowShortcut)
        self.addAction(action)

    def _applyShortcutTooltips(self):
        self.btn_add_board_toolbar.setToolTip(self._tooltipWithShortcut("Add Board", self.action_add_board))
        self.input_search.setToolTip(self._tooltipWithShortcut("Search boards, columns, cards", self.search_shortcut))

    def configureKeyboardShortcuts(self):
        self._registerActionShortcut(self.action_add_board, "Ctrl+N")
        self._registerActionShortcut(self.action_save_all, "Ctrl+S")
        self._registerActionShortcut(self.action_import_data, "Ctrl+Shift+I")
        self._registerActionShortcut(self.action_export_data, "Ctrl+Shift+E")
        self._registerActionShortcut(self.action_toggle_sidebar, "Ctrl+B")
        self._registerActionShortcut(self.action_jump_to_board, "Ctrl+Shift+J")
        self._registerActionShortcut(self.action_settings, "Ctrl+,")
        self._registerActionShortcut(self.action_quit, "Ctrl+Q")
        self._registerActionShortcut(self.action_vim_navigation_mode, "Ctrl+Alt+V")
        self._registerActionShortcut(self.action_expand_selected_board, "Ctrl+Alt+Down")
        self._registerActionShortcut(self.action_collapse_selected_board, "Ctrl+Alt+Up")
        self._registerActionShortcut(self.action_expand_all_boards, "Ctrl+Shift+Alt+Down")
        self._registerActionShortcut(self.action_collapse_all_boards, "Ctrl+Shift+Alt+Up")
        self._registerActionShortcut(self.action_minimize_window, "Ctrl+Alt+M")
        self._registerActionShortcut(self.action_toggle_maximize_window, "Ctrl+Alt+Return")
        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.activated.connect(self.undoDeletedTaskShortcut)
        self.search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self.search_shortcut.activated.connect(self.focusSearchInput)
        self.add_card_shortcut = QShortcut(QKeySequence("Ctrl+Shift+N"), self)
        self.add_card_shortcut.activated.connect(self.addCardToPrimaryColumn)
        self._applyShortcutTooltips()

    def initMenuActions(self):
        self.file_menu = QMenu(self)
        self.category_menu = QMenu(self)
        self.view_menu = QMenu(self)
        self.style_menu = QMenu(self)
        self.help_menu = QMenu(self)

        self.action_add_board = QAction("Add Board", self)
        self.action_save_all = QAction("Save All", self)
        self.action_import_data = QAction("Import JSON...", self)
        self.action_export_data = QAction("Export Category JSON...", self)
        self.action_from_template = QAction("Create Board From Template", self)
        self.action_quit = QAction("Quit", self)
        self.action_add_board.setToolTip("Create a new board in the current category.")
        self.action_save_all.setToolTip("Save all changed boards now.")
        self.action_import_data.setToolTip("Import boards from a JSON export.")
        self.action_export_data.setToolTip("Export this category as JSON.")
        self.action_from_template.setToolTip("Create a board from a saved template.")
        self.action_quit.setToolTip("Quit KanbanPMS.")
        self.file_menu.addAction(self.action_add_board)
        self.file_menu.addAction(self.action_save_all)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.action_import_data)
        self.file_menu.addAction(self.action_export_data)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.action_from_template)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.action_quit)

        self.action_add_category = QAction("Add Category", self)
        self.action_delete_category = QAction("Delete Current Category", self)
        self.action_add_category.setToolTip("Create a category for grouping boards.")
        self.action_delete_category.setToolTip("Delete the current category and its boards.")
        self.sort_menu = QMenu("Sort Boards", self.category_menu)
        self.sort_action_group = QActionGroup(self)
        self.sort_action_group.setExclusive(True)
        self.action_sort_manual = QAction("Manual", self, checkable=True)
        self.action_sort_todo = QAction("Pending Todo", self, checkable=True)
        self.action_sort_in_progress = QAction("In Progress", self, checkable=True)
        self.action_sort_selected_column = QAction("Selected Column", self, checkable=True)
        self.sort_actions = {
            BOARD_SORT_MODE_MANUAL: self.action_sort_manual,
            BOARD_SORT_MODE_TODO: self.action_sort_todo,
            BOARD_SORT_MODE_IN_PROGRESS: self.action_sort_in_progress,
            BOARD_SORT_MODE_SELECTED_COLUMN: self.action_sort_selected_column,
        }
        for action in self.sort_actions.values():
            self.sort_action_group.addAction(action)
            self.sort_menu.addAction(action)
        self.action_choose_selected_column = QAction("Choose Selected Column...", self)
        self.category_menu.addAction(self.action_add_category)
        self.category_menu.addAction(self.action_delete_category)
        self.category_menu.addSeparator()
        self.category_menu.addMenu(self.sort_menu)
        self.category_menu.addAction(self.action_choose_selected_column)

        self.action_toggle_sidebar = QAction("Toggle Sidebar", self)
        self.action_jump_to_board = QAction("Jump to board…", self)
        self.action_show_archived = QAction("Show Archived Cards", self, checkable=True)
        self.action_vim_navigation_mode = QAction("Vim Navigation Mode", self, checkable=True)
        self.action_expand_selected_board = QAction("Expand Selected Board", self)
        self.action_collapse_selected_board = QAction("Collapse Selected Board", self)
        self.action_expand_all_boards = QAction("Expand All Boards", self)
        self.action_collapse_all_boards = QAction("Collapse All Boards", self)
        self.action_minimize_window = QAction("Minimize Window", self)
        self.action_toggle_maximize_window = QAction("Maximize/Restore Window", self)
        self.action_toggle_sidebar.setToolTip("Show or hide the category sidebar.")
        self.action_show_archived.setToolTip("Show archived cards in boards.")
        self.action_vim_navigation_mode.setToolTip("Use keyboard navigation hints for visible controls.")
        self.action_expand_selected_board.setToolTip("Expand the selected board.")
        self.action_collapse_selected_board.setToolTip("Collapse the selected board.")
        self.action_expand_all_boards.setToolTip("Expand every board in this category.")
        self.action_collapse_all_boards.setToolTip("Collapse every board in this category.")
        self.action_minimize_window.setToolTip("Minimize the app window.")
        self.action_toggle_maximize_window.setToolTip("Maximize or restore the app window.")
        self.menu_scale_menu = QMenu("Menu Scale", self.view_menu)
        self.action_menu_scale_smaller = QAction("Smaller", self)
        self.action_menu_scale_reset = QAction("Reset", self)
        self.action_menu_scale_larger = QAction("Larger", self)
        self.menu_scale_menu.addAction(self.action_menu_scale_smaller)
        self.menu_scale_menu.addAction(self.action_menu_scale_reset)
        self.menu_scale_menu.addAction(self.action_menu_scale_larger)
        self.card_scale_menu = QMenu("Card Text Scale", self.view_menu)
        self.action_card_scale_smaller = QAction("Smaller", self)
        self.action_card_scale_reset = QAction("Reset", self)
        self.action_card_scale_larger = QAction("Larger", self)
        self.card_scale_menu.addAction(self.action_card_scale_smaller)
        self.card_scale_menu.addAction(self.action_card_scale_reset)
        self.card_scale_menu.addAction(self.action_card_scale_larger)
        self.view_menu.addAction(self.action_toggle_sidebar)
        self.view_menu.addAction(self.action_jump_to_board)
        self.view_menu.addAction(self.action_show_archived)
        self.view_menu.addAction(self.action_vim_navigation_mode)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.action_expand_selected_board)
        self.view_menu.addAction(self.action_collapse_selected_board)
        self.view_menu.addAction(self.action_expand_all_boards)
        self.view_menu.addAction(self.action_collapse_all_boards)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.action_minimize_window)
        self.view_menu.addAction(self.action_toggle_maximize_window)
        self.view_menu.addSeparator()
        self.view_menu.addMenu(self.menu_scale_menu)
        self.view_menu.addMenu(self.card_scale_menu)

        self.theme_menu = QMenu("Theme", self.style_menu)
        self.theme_action_group = QActionGroup(self)
        self.theme_action_group.setExclusive(True)
        self.theme_actions = {}
        for theme_name in getThemeOptions():
            action = QAction(theme_name.title(), self, checkable=True)
            self.theme_action_group.addAction(action)
            self.theme_menu.addAction(action)
            self.theme_actions[theme_name] = action

        self.style_preset_menu = QMenu("Layout Preset", self.style_menu)
        self.style_preset_action_group = QActionGroup(self)
        self.style_preset_action_group.setExclusive(True)
        self.style_preset_actions = {}
        for preset_name in getStylePresetOptions():
            label = STYLE_PRESET_LABELS[preset_name]
            action = QAction(label, self, checkable=True)
            self.style_preset_action_group.addAction(action)
            self.style_preset_menu.addAction(action)
            self.style_preset_actions[preset_name] = action
        self.style_menu.addMenu(self.theme_menu)
        self.style_menu.addMenu(self.style_preset_menu)
        self.style_menu.addSeparator()
        self.action_settings = QAction("Settings...", self)
        self.action_settings.setToolTip("Open appearance, workspace, and advanced settings.")
        self.style_menu.addAction(self.action_settings)

        self.action_start_tour = QAction("Start Tour", self)
        self.action_start_tour.setToolTip("Show the guided tour again.")
        self.help_menu.addAction(self.action_start_tour)

    def initButtonsUi(self):
        self.initMenuActions()
        self.menu_row_host = QWidget(self)
        self.menu_row_host.setObjectName("kanban-menu-row")
        self.menu_row_host.setAttribute(Qt.WA_StyledBackground, True)
        self.menu_row_layout = QHBoxLayout()
        self.menu_row_layout.setContentsMargins(10, 10, 10, 0)
        self.menu_row_layout.setSpacing(8)
        self.menu_row_host.setLayout(self.menu_row_layout)

        self.menu_bar = QMenuBar(self.menu_row_host)
        self.menu_bar.setNativeMenuBar(False)
        for title, menu in (
            ("&File", self.file_menu), ("&Category", self.category_menu),
            ("&View", self.view_menu), ("&Style", self.style_menu), ("&Help", self.help_menu),
        ):
            menu.setTitle(title)
            self.menu_bar.addMenu(menu)
        self.menu_row_layout.addWidget(self.menu_bar)

        self.toolbar_row_host = ToolbarSurface(self)
        self.toolbar_row_host.setObjectName("kanban-toolbar-row")
        self.toolbar_row_host.setAttribute(Qt.WA_StyledBackground, True)
        self.jump_board_button = QPushButton("Jump to board", self.toolbar_row_host)
        self.jump_board_button.setAccessibleName("Jump to board")
        self.jump_board_button.clicked.connect(self.openBoardPicker)
        self.category_picker = QToolButton(self.toolbar_row_host)
        self.category_picker.setAccessibleName("Switch category")
        self.category_picker.setPopupMode(QToolButton.InstantPopup)
        category_choices = QMenu(self.category_picker)
        category_choices.aboutToShow.connect(self._populateCategoryPicker)
        self.category_picker.setMenu(category_choices)
        self.category_picker.hide()
        self.toolbar_rows_layout = QVBoxLayout()
        self.toolbar_rows_layout.setContentsMargins(10, 8, 10, 8)
        self.toolbar_rows_layout.setSpacing(6)
        self.layout_top_btns = QHBoxLayout()
        self.layout_top_btns.setContentsMargins(0, 0, 0, 0)
        self.layout_top_btns.setSpacing(8)
        self.toolbar_rows_layout.addLayout(self.layout_top_btns)
        self.toolbar_row_host.setLayout(self.toolbar_rows_layout)

        self.input_search = QLineEdit()
        self.input_search.setMinimumWidth(150)
        self.btn_add_board_toolbar = QPushButton("New Board", self)
        self.btn_add_board_toolbar.setCursor(Qt.PointingHandCursor)
        self.btn_add_board_toolbar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.toolbar_more = QToolButton(self)
        self.toolbar_more.setText("Stack options")
        self.toolbar_more.setToolTip("Display and sort boards in this category")
        self.toolbar_more.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.toolbar_more.setPopupMode(QToolButton.InstantPopup)
        toolbar_menu = QMenu(self.toolbar_more)
        toolbar_menu.addActions((self.action_expand_all_boards, self.action_collapse_all_boards))
        self.toolbar_more.setMenu(toolbar_menu)
        sort_actions = toolbar_menu.addMenu("Sort boards")
        sort_actions.addActions(list(self.sort_actions.values()))
        toolbar_menu.addAction(self.action_show_archived)
        self.filters_button = QToolButton(self)
        self.filters_button.setText("Filters")
        self.filters_button.setPopupMode(QToolButton.InstantPopup)
        self.filters_menu = QMenu(self.filters_button)
        self.filters_button.setMenu(self.filters_menu)
        self.clear_filters_button = QPushButton("Clear filters", self)
        self.clear_filters_button.setAccessibleName("Clear filters")
        self.clear_filters_button.clicked.connect(self.clearWorkspaceFilters)
        self.cmb_priority_filter = ChevronComboBox()
        self.cmb_due_filter = ChevronComboBox()
        self.cmb_priority_filter.setToolTip("Filter visible cards by priority.")
        self.cmb_due_filter.setToolTip("Filter visible cards by due date.")
        self.lbl_save_status = ClickableStatusLabel("Idle", self)
        self.lbl_backup_status = ClickableStatusLabel("Backup pending", self)
        self.lbl_backup_status.setInteractive(True)
        self.lbl_backup_status.clicked.connect(self.showBackupActions)
        self.lbl_backup_status.setToolTip("Shows when the last workspace backup completed or failed.")
        self.btn_retry_save = QPushButton("")
        self.undo_banner = QWidget()
        self.undo_banner.setObjectName("toolbar-undo-banner")
        self.undo_banner.setAttribute(Qt.WA_StyledBackground, True)
        self.undo_banner_layout = QHBoxLayout()
        self.undo_banner_layout.setContentsMargins(8, 0, 8, 0)
        self.undo_banner_layout.setSpacing(8)
        self.undo_banner.setLayout(self.undo_banner_layout)
        self.undo_banner_label = QLabel("Card deleted")
        self.undo_banner_button = QPushButton("Undo")
        self.undo_banner_layout.addWidget(self.undo_banner_label)
        self.undo_banner_layout.addWidget(self.undo_banner_button)
        self.undo_banner.hide()
        self.input_search.setPlaceholderText("Search boards, columns, cards")
        self.input_search.setAccessibleName("Search boards, columns, cards")
        self.cmb_priority_filter.addItem("Priority: All", "")
        self.cmb_priority_filter.addItem("Priority: Low", "low")
        self.cmb_priority_filter.addItem("Priority: Medium", "medium")
        self.cmb_priority_filter.addItem("Priority: High", "high")
        self.cmb_priority_filter.addItem("Priority: Urgent", "urgent")
        self.cmb_due_filter.addItem("Due: All", "")
        self.cmb_due_filter.addItem("Due: Overdue", "overdue")
        self.cmb_due_filter.addItem("Due: Today", "today")
        self.cmb_due_filter.addItem("Due: Upcoming", "upcoming")
        self.cmb_due_filter.addItem("Due: None", "none")
        self._initFilterMenu()
        self._initWorkspaceStatus()
        self._populateToolbarRows(compact=False)
        self.btn_retry_save.setVisible(False)
        self.btn_retry_save.setText("")
        self.btn_retry_save.setToolTip("Retry failed save")
        self.btn_retry_save.setCursor(Qt.PointingHandCursor)
        self.main_layout.addWidget(self.menu_row_host)
        self.main_layout.addWidget(self.toolbar_row_host)

    def _initFilterMenu(self):
        self._filter_menu_sections = []
        for label, combo in (("Priority", self.cmb_priority_filter), ("Due date", self.cmb_due_filter)):
            menu = self.filters_menu.addMenu(label)
            group = QActionGroup(menu)
            group.setExclusive(True)
            options = []
            for index in range(combo.count()):
                action = menu.addAction(combo.itemText(index))
                action.setCheckable(True)
                group.addAction(action)
                action.triggered.connect(lambda _checked, combo=combo, index=index: combo.setCurrentIndex(index))
                options.append(action)
            self._filter_menu_sections.append((menu, combo, options))
        self.filters_menu.aboutToShow.connect(self._syncFilterMenu)

    def _syncFilterMenu(self):
        for menu, combo, options in self._filter_menu_sections:
            options[combo.currentIndex()].setChecked(True)
            prefix = "Priority" if combo is self.cmb_priority_filter else "Due date"
            choice = combo.currentText()
            menu.setTitle(choice if ":" in choice else f"{prefix}: {choice}")

    def _initWorkspaceStatus(self):
        self.status_host = ToolbarSurface(self)
        self.status_host.setObjectName("kanban-status-row")
        self.status_host.setAttribute(Qt.WA_StyledBackground, True)
        self.status_layout = QHBoxLayout(self.status_host)
        self.status_layout.setContentsMargins(10, 1, 10, 1)
        self.status_layout.setSpacing(7)
        self.status_category = QLabel(self.category_name, self.status_host)
        self.status_category.setToolTip(self.category_name)
        self.status_category.setMinimumWidth(0)
        self.status_category.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    @staticmethod
    def _clearToolbarLayout(layout):
        while layout.count():
            layout.takeAt(0)

    def _populateToolbarRows(self, compact):
        self._clearToolbarLayout(self.layout_top_btns)
        self._clearToolbarLayout(self.status_layout)
        self.layout_top_btns.addWidget(self.category_picker)
        self.layout_top_btns.addWidget(self.btn_add_board_toolbar)
        self.layout_top_btns.addWidget(self.jump_board_button)
        self.layout_top_btns.addWidget(self.input_search, 1)
        for combo in (self.cmb_priority_filter, self.cmb_due_filter):
            self.layout_top_btns.addWidget(combo)
            combo.setVisible(not compact)
        self.layout_top_btns.addWidget(self.filters_button)
        self.filters_button.setVisible(compact)
        self.layout_top_btns.addWidget(self.clear_filters_button)
        self.layout_top_btns.addWidget(self.toolbar_more)

        self.status_layout.addWidget(self.status_category, 1)
        for widget in (self.undo_banner, self.lbl_save_status, self.btn_retry_save, self.lbl_backup_status):
            self.status_layout.addWidget(widget)
        self.status_host.show()

    def isCompactLayout(self):
        return self._compact_layout

    def setCompactLayout(self, compact):
        compact = bool(compact)
        if compact == self._compact_layout:
            return
        self._compact_layout = compact
        self._populateToolbarRows(compact)
        self._applyResponsiveStatusText()
        self.refreshWorkspaceState()
        self.updateGeometry()

    def initButtonsHandlers(self):
        self.action_jump_to_board.triggered.connect(self.openBoardPicker)
        self.action_add_board.triggered.connect(self.addBoard)
        self.action_save_all.triggered.connect(self.saveAll)
        self.action_import_data.triggered.connect(self.importCategoryData)
        self.action_export_data.triggered.connect(self.exportCategoryData)
        self.action_from_template.triggered.connect(self.createBoardFromTemplate)
        self.action_quit.triggered.connect(self.quitApplication)
        self.action_add_category.triggered.connect(self.addCategoryFromMenu)
        self.action_delete_category.triggered.connect(self.deleteCurrentCategory)
        self.action_sort_manual.triggered.connect(lambda _=False: self.requestBoardSortMode(BOARD_SORT_MODE_MANUAL))
        self.action_sort_todo.triggered.connect(lambda _=False: self.requestBoardSortMode(BOARD_SORT_MODE_TODO))
        self.action_sort_in_progress.triggered.connect(lambda _=False: self.requestBoardSortMode(BOARD_SORT_MODE_IN_PROGRESS))
        self.action_sort_selected_column.triggered.connect(
            lambda _=False: self.requestBoardSortMode(BOARD_SORT_MODE_SELECTED_COLUMN)
        )
        self.action_choose_selected_column.triggered.connect(self.chooseSelectedSortColumn)
        self.action_toggle_sidebar.triggered.connect(self.toggleSidebar)
        self.action_show_archived.toggled.connect(self.toggleArchivedTasks)
        self.action_vim_navigation_mode.toggled.connect(self.setVimNavigationMode)
        self.action_expand_selected_board.triggered.connect(self.expandSelectedBoard)
        self.action_collapse_selected_board.triggered.connect(self.collapseSelectedBoard)
        self.action_expand_all_boards.triggered.connect(self.expandAllBoards)
        self.action_collapse_all_boards.triggered.connect(self.collapseAllBoards)
        self.action_minimize_window.triggered.connect(self.minimizeWindow)
        self.action_toggle_maximize_window.triggered.connect(self.toggleMaximizeWindow)
        self.action_menu_scale_smaller.triggered.connect(self.decreaseMenuScale)
        self.action_menu_scale_reset.triggered.connect(self.resetMenuScale)
        self.action_menu_scale_larger.triggered.connect(self.increaseMenuScale)
        self.action_card_scale_smaller.triggered.connect(self.decreaseCardFontScale)
        self.action_card_scale_reset.triggered.connect(self.resetCardFontScale)
        self.action_card_scale_larger.triggered.connect(self.increaseCardFontScale)
        self.action_settings.triggered.connect(self.openSettingsDialog)
        self.action_start_tour.triggered.connect(self.startOnboardingTourFromHelp)
        for theme_name, action in self.theme_actions.items():
            action.triggered.connect(lambda _checked=False, name=theme_name: self.app.setTheme(name))
        for preset_name, action in self.style_preset_actions.items():
            action.triggered.connect(lambda _checked=False, name=preset_name: self.app.setStylePreset(name))
        self.btn_add_board_toolbar.clicked.connect(self.addBoard)
        self.btn_retry_save.clicked.connect(self.retrySave)
        self.input_search.textChanged.connect(self.scheduleSearchFilter)
        self.cmb_priority_filter.currentIndexChanged.connect(lambda _=0: self.applyPendingSearchFilter())
        self.cmb_due_filter.currentIndexChanged.connect(lambda _=0: self.applyPendingSearchFilter())
        self.undo_banner_button.clicked.connect(self.undoLastDeletedTask)
        self.configureKeyboardShortcuts()
        self.lbl_save_status.clicked.connect(self.openLockStatusDialog)
        self.syncThemeActionChecks()
        self.syncStylePresetActionChecks()

    def initProgressBar(self):
        """ shows up when loading files. """
        self.progress_bar = QProgressBar()
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.progress_bar.setFixedHeight(20)
        self.progress_bar.setVisible(False)    
        self.main_layout.addWidget(self.progress_bar)
    
    def initScrollSpace(self):
        """ space where all the kanban-apps are stacked one on one """
        self.scroll_area    = QScrollArea()
        self.scroll_content = QWidget()
        self.scroll_layout  = QVBoxLayout(self.scroll_content)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_layout.setSpacing(5)
        self.scroll_layout.setAlignment(Qt.AlignTop)
        self.scroll_area.setWidget(self.scroll_content)
        self.main_layout.addWidget(self.scroll_area)
        bar = self.scroll_area.verticalScrollBar()
        bar.valueChanged.connect(self.refreshBoardContext)
        bar.rangeChanged.connect(self.refreshBoardContext)

    def initUi(self):
        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(1,1,1,1)
        self.main_layout.setSpacing(8)
        self.initButtonsUi()
        self.initProgressBar()
        self.initScrollSpace()
        self.workspace_state = QWidget(self)
        state_layout = QVBoxLayout(self.workspace_state)
        state_layout.setContentsMargins(24, 18, 24, 18)
        self.workspace_state_title = QLabel(self.workspace_state)
        self.workspace_state_title.setWordWrap(True)
        state_layout.addWidget(self.workspace_state_title)
        self.workspace_state_action = QPushButton(self.workspace_state)
        self.workspace_state_action.clicked.connect(lambda: self.addBoard())
        state_layout.addWidget(self.workspace_state_action, alignment=Qt.AlignLeft)
        state_layout.addStretch()
        self.main_layout.addWidget(self.workspace_state, 1)
        self.workspace_state.hide()
        self.main_layout.addWidget(self.status_host)
        self.setLayout(self.main_layout)
        self.setStyleSheet(getPanelContainerStyle())

    def clearWorkspaceFilters(self):
        for widget in (self.input_search, self.cmb_priority_filter, self.cmb_due_filter):
            blocker = QSignalBlocker(widget)
            if widget is self.input_search:
                widget.clear()
            else:
                widget.setCurrentIndex(0)
            del blocker
        self.applySearchFilter("")
        self.input_search.setFocus()

    def refreshWorkspaceState(self):
        """Render workspace feedback from the existing filter and load states."""
        if self._is_shutting_down or not hasattr(self, "bui_man"):
            return
        search = bool(self._applied_search_query)
        filters = bool(self.cmb_priority_filter.currentData() or self.cmb_due_filter.currentData())
        active = search or filters
        if search and filters:
            reset_label = "Clear all"
        else:
            reset_label = "Clear search" if search else "Clear filters"
        self.clear_filters_button.setText(reset_label)
        self.clear_filters_button.setAccessibleName(reset_label)
        self.clear_filters_button.setVisible(active)
        selections = [
            combo.currentText().split(": ", 1)[-1]
            for combo in (self.cmb_priority_filter, self.cmb_due_filter)
            if combo.currentData()
        ]
        self.filters_button.setText(" · ".join(["Filters", *selections]))
        visible_count = 0
        for board in self.bui_man.boards:
            visible = not active or board.matchesWorkspaceFilters()
            board.setVisible(visible)
            visible_count += int(visible)
        if self.keyboard_selected_board is not None and self.keyboard_selected_board.isHidden():
            self.setKeyboardSelectedBoard(None)
        show_state = visible_count == 0
        self.workspace_state.setVisible(show_state)
        self.scroll_area.setVisible(not show_state)
        self.refreshBoardContext()
        if not show_state:
            return
        if self._is_loading:
            title, action = "Loading boards…", ""
        elif not self.bui_man.boards and self.read_only_mode:
            title, action = "This category is read-only", ""
        elif not self.bui_man.boards:
            title = "No boards in this category"
            action = "" if self.read_only_mode else "New Board"
        else:
            title = (f"No matches for these filters in {self.category_name}"
                     if filters else f"No matches in {self.category_name}")
            action = ""
        self.workspace_state_title.setText(title)
        self.workspace_state_action.setText(action)
        self.workspace_state_action.setVisible(bool(action))

    def workspaceChromeWidgets(self):
        return (self.menu_row_host, self.toolbar_row_host, self.status_host)

    def mountWorkspaceChrome(self, window, header, footer):
        """Transfer only widget placement. Actions and state stay in this panel."""
        self.cancelHintOverlay()
        self._chrome_host = window
        for widget, slot in zip(self.workspaceChromeWidgets(), (header, header, footer)):
            slot.addWidget(widget)
            widget.show()
        self.hint_overlay.setParent(window)
        self.refreshBoardContext()

    def unmountWorkspaceChrome(self):
        self.cancelHintOverlay()
        self._chrome_host = None
        self.category_picker.hide()
        self.hint_overlay.setParent(self)
        menu, toolbar, footer = self.workspaceChromeWidgets()
        self.main_layout.insertWidget(0, menu)
        self.main_layout.insertWidget(1, toolbar)
        self.main_layout.addWidget(footer)
        menu.show()
        toolbar.show()
        footer.show()

    def initKeyboardNavigationUi(self):
        self.hint_overlay = VimHintOverlay(self, scale_provider=lambda: self.app.getMenuScale())
        self.hint_overlay.activated.connect(self.activateHintTarget)
        self.hint_overlay.cancelled.connect(self.clearVimPrefix)

    def installKeyboardNavigationEventFilter(self):
        if self._keyboard_event_filter_installed:
            return
        qapp = QApplication.instance()
        if qapp is None:
            return
        qapp.installEventFilter(self)
        self._keyboard_event_filter_installed = True

    def removeKeyboardNavigationEventFilter(self):
        if not self._keyboard_event_filter_installed:
            return
        qapp = QApplication.instance()
        if qapp is not None:
            qapp.removeEventFilter(self)
        self._keyboard_event_filter_installed = False
        
    #
    # Handlers
    #
    def initHandlers(self):
        self.initButtonsHandlers()

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.FocusIn and isinstance(watched, QWidget)
                and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
                and self.scroll_area.isAncestorOf(watched)):
            column = watched.parentWidget()
            while column is not None and not isinstance(column, DroppableColumn):
                column = column.parentWidget()
            if column is not None:
                self.revealColumnControl(column, watched)
        if self.handleKeyboardNavigationEvent(watched, event):
            return True
        if (
            self.hint_overlay is not None
            and self.hint_overlay.isActive()
            and self.eventBelongsToPanel(watched)
            and event.type() in (QEvent.MouseButtonPress, QEvent.Wheel)
        ):
            self.cancelHintOverlay()
        if watched in (
            getattr(self.scroll_area, "viewport", lambda: None)(),
            self.scroll_area.verticalScrollBar() if hasattr(self, "scroll_area") else None,
            self.scroll_area.horizontalScrollBar() if hasattr(self, "scroll_area") else None,
        ):
            if event.type() in (QEvent.MouseButtonPress, QEvent.Wheel):
                self.cancelHintOverlay()
                self.noteUserInteraction("scroll")
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        self.cancelHintOverlay()
        if self.hint_overlay is not None:
            self.hint_overlay.setGeometry(self.hint_overlay.parentWidget().rect())
        self.refreshBoardContext()
        return super().resizeEvent(event)

    def eventBelongsToPanel(self, watched):
        widget = watched if isinstance(watched, QWidget) else QApplication.focusWidget()
        if widget is None:
            return False
        if widget is self:
            return True
        if self.hint_overlay is not None and (
            widget is self.hint_overlay or self.hint_overlay.isAncestorOf(widget)
        ):
            return True
        if self.isAncestorOf(widget):
            return True
        return self._chrome_host is not None and any(
            widget is chrome or chrome.isAncestorOf(widget)
            for chrome in self.workspaceChromeWidgets()
        )

    def handleKeyboardNavigationEvent(self, watched, event):
        if event.type() != QEvent.KeyPress:
            return False
        if (
            self.hint_overlay is not None
            and self.hint_overlay.isActive()
            and self.eventBelongsToPanel(watched)
        ):
            return self.hint_overlay.handleKeyEvent(event)
        if not self.vim_navigation_enabled or not self.eventBelongsToPanel(watched):
            return False
        if isinstance(watched, (QMenu, QMenuBar)) or QApplication.activePopupWidget() is not None:
            return False
        if self.handleVimCardEditorEscape(event):
            return True
        return self.handleVimNavigationKeyEvent(event)

    def focusConsumesVimNavigation(self):
        focus_widget = QApplication.focusWidget()
        if focus_widget is None:
            return False
        if not self.eventBelongsToPanel(focus_widget):
            return False
        return isinstance(focus_widget, (QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit))

    def handleVimNavigationKeyEvent(self, event):
        if self.focusConsumesVimNavigation():
            return False
        blocked_modifiers = Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier
        if event.modifiers() & blocked_modifiers:
            return False
        return self.handleVimNavigationKey(event.text(), key=event.key())

    def clearVimPrefix(self):
        self._vim_pending_prefix = ""

    def handleVimNavigationKey(self, text, key=None):
        if key == Qt.Key_Escape:
            had_prefix = bool(self._vim_pending_prefix)
            self.clearVimPrefix()
            return had_prefix
        char = str(text or "")
        if len(char) != 1:
            return False
        lower = char.lower()
        prefix = self._vim_pending_prefix
        if not prefix:
            if lower == "j":
                return self.selectRelativeBoard(1)
            if lower == "k":
                return self.selectRelativeBoard(-1)
            if char == "G":
                return self.selectLastBoard()
            if lower == "f":
                self.showHintOverlay()
                return True
            if lower in {"g", "z", "w"}:
                self._vim_pending_prefix = lower
                return True
            return False
        self.clearVimPrefix()
        if prefix == "g":
            if lower == "g":
                return self.selectFirstBoard()
            return True
        if prefix == "z":
            if lower == "o":
                return self.expandSelectedBoard()
            if lower == "c":
                return self.collapseSelectedBoard()
            if lower == "a":
                return self.toggleSelectedBoard()
            if char == "R":
                self.expandAllBoards()
                return True
            if char == "M":
                self.collapseAllBoards()
                return True
            return True
        if prefix == "w":
            if lower == "m":
                self.minimizeWindow()
                return True
            if char == "M":
                self.toggleMaximizeWindow()
                return True
            return True
        return False

    def _scheduleIdleHydrationQuietPeriod(self):
        if self._is_shutting_down or not self._idle_hydration_started:
            return
        self._idle_hydration_ready = False
        if hasattr(self, "idle_hydration_quiet_timer"):
            self.idle_hydration_quiet_timer.start(self.IDLE_HYDRATION_QUIET_MS)

    def _onIdleHydrationQuietElapsed(self):
        if self._is_shutting_down or not self._idle_hydration_started:
            return
        self._idle_hydration_ready = True
        self.scheduleNextHydrationBoard(delay_ms=0)

    def noteUserInteraction(self, reason="interaction"):
        if self._is_shutting_down or not self._idle_hydration_started:
            return
        self._scheduleIdleHydrationQuietPeriod()

    def _cancelPreviewPreparation(self, timeout_ms=1000):
        self._preview_generation += 1
        worker = self._preview_prepare_worker
        self._preview_prepare_worker = None
        self._preview_prepare_board_id = ""
        if worker is None:
            return
        worker.requestInterruption()
        try:
            worker.prepared.disconnect(self._onBoardTaskViewsPrepared)
        except Exception:
            pass
        try:
            worker.finished.disconnect(self._onBoardTaskViewsPreparationFinished)
        except Exception:
            pass
        worker.finished.connect(lambda *_args, _worker=worker: _worker.deleteLater())
        if timeout_ms and timeout_ms > 0:
            if worker.wait(timeout_ms):
                worker.deleteLater()

    def _startPreviewPreparationForBoard(self, board):
        if self._is_shutting_down or board is None:
            return False
        if self._preview_prepare_worker is not None:
            return self._preview_prepare_board_id == getattr(board, "board_id", "")
        if getattr(board, "isHydrated", lambda: False)():
            return False
        if getattr(board, "hasPreparedTaskViews", lambda: False)():
            return True
        columns_data = board._storedColumnsData() if hasattr(board, "_storedColumnsData") else []
        self._preview_generation += 1
        generation = self._preview_generation
        worker = PrepareBoardTaskViewsWorker(
            generation,
            getattr(board, "board_id", ""),
            columns_data,
            self.directory or self.app.getDataDirectory(),
        )
        worker.prepared.connect(self._onBoardTaskViewsPrepared)
        worker.finished.connect(self._onBoardTaskViewsPreparationFinished)
        self._preview_prepare_worker = worker
        self._preview_prepare_board_id = getattr(board, "board_id", "")
        worker.start()
        return True

    def _onBoardTaskViewsPrepared(self, generation, board_id, prepared_columns):
        if self._is_shutting_down or int(generation) != self._preview_generation:
            return
        board = self.getBoardById(board_id)
        if board is None or getattr(board, "isHydrated", lambda: False)():
            return
        if hasattr(board, "setPreparedTaskViews"):
            board.setPreparedTaskViews(prepared_columns)
        self.scheduleNextHydrationBoard(delay_ms=0)

    def _onBoardTaskViewsPreparationFinished(self, generation, board_id):
        worker = self._preview_prepare_worker
        if (
            worker is not None
            and int(generation) == self._preview_generation
            and self._preview_prepare_board_id == str(board_id or "")
        ):
            self._preview_prepare_worker = None
            self._preview_prepare_board_id = ""
            worker.deleteLater()
        if not self._is_shutting_down and int(generation) == self._preview_generation:
            self.scheduleNextHydrationBoard(delay_ms=0)

    def syncThemeActionChecks(self):
        current = self.app.getTheme()
        for theme_name, action in getattr(self, "theme_actions", {}).items():
            action.setChecked(theme_name == current)

    def syncStylePresetActionChecks(self):
        current = self.app.getStylePreset()
        for preset_name, action in getattr(self, "style_preset_actions", {}).items():
            action.setChecked(preset_name == current)

    def syncBoardSortActionChecks(self):
        for mode, action in getattr(self, "sort_actions", {}).items():
            action.setChecked(mode == self.board_sort_mode)
        self.updateSelectedColumnActionLabel()

    def updateSelectedColumnActionLabel(self):
        selected = str(self.board_sort_selected_column or "").strip()
        label = "Choose Selected Column..."
        if selected:
            label = f'Selected Column: "{selected}"'
        if hasattr(self, "action_choose_selected_column"):
            self.action_choose_selected_column.setText(label)

    def addCategoryFromMenu(self):
        window = self.window()
        if window and hasattr(window, "addCategory"):
            window.addCategory()

    def deleteCurrentCategory(self):
        window = self.window()
        if window and hasattr(window, "deleteCategory"):
            window.deleteCategory(self.category_name)

    def quitApplication(self):
        window = self.window()
        if window and hasattr(window, "requestQuit"):
            window.requestQuit()
            return
        QApplication.quit()

    def openSettingsDialog(self):
        from .dialogs import SettingsDialog

        dialog = SettingsDialog(self.app, parent=self.window() or self)
        dialog.exec_()

    def startOnboardingTourFromHelp(self):
        window = self.window()
        if window and hasattr(window, "startOnboardingTour"):
            window.startOnboardingTour(manual=True)

    def firstAddCardTarget(self):
        for board in getattr(self.bui_man, "boards", []):
            if board is None or not board.isVisible():
                continue
            if hasattr(board, "isHydrated") and not board.isHydrated():
                continue
            for column in board.getColumnsWidgets():
                menu_bar = column.getMenuBarWidget() if hasattr(column, "getMenuBarWidget") else None
                add_button = getattr(menu_bar, "add_task_button", None)
                if add_button is not None and add_button.isVisible() and add_button.isEnabled():
                    return add_button
                empty_button = getattr(column, "empty_state_add_btn", None)
                if empty_button is not None and empty_button.isVisible() and empty_button.isEnabled():
                    return empty_button
        return None

    def getAvailableSortColumns(self):
        columns = []
        seen = set()
        for board in self.bui_man.boards:
            for column in board.getColumnsData():
                title = str(column.get("column_name", "")).strip()
                key = title.lower()
                if not title or key in seen:
                    continue
                columns.append(title)
                seen.add(key)
        selected = str(self.board_sort_selected_column or "").strip()
        if selected and selected.lower() not in seen:
            columns.append(selected)
        return columns

    def promptForSelectedSortColumn(self, initial=None):
        options = self.getAvailableSortColumns()
        if not options:
            errorBox("Board Sort", "No columns are available to use for selected-column sorting.")
            return ""
        initial_value = str(initial or self.board_sort_selected_column or "").strip()
        initial_index = 0
        for index, value in enumerate(options):
            if value.lower() == initial_value.lower():
                initial_index = index
                break
        selected, accepted = QInputDialog.getItem(
            self,
            "Selected Column Sort",
            "Sort boards by card count in column:",
            options,
            initial_index,
            False,
        )
        if not accepted:
            return ""
        return str(selected or "").strip()

    def setBoardSortPreference(self, mode, selected_column_name=None):
        normalized_mode = str(mode or BOARD_SORT_MODE_MANUAL).strip().lower()
        if normalized_mode not in {
            BOARD_SORT_MODE_MANUAL,
            BOARD_SORT_MODE_TODO,
            BOARD_SORT_MODE_IN_PROGRESS,
            BOARD_SORT_MODE_SELECTED_COLUMN,
        }:
            normalized_mode = BOARD_SORT_MODE_MANUAL
        if selected_column_name is not None:
            self.board_sort_selected_column = str(selected_column_name or "").strip()
        self.board_sort_mode = normalized_mode
        self.app.getConfig().setCategoryBoardSort(
            self.category_name,
            {
                "mode": self.board_sort_mode,
                "selected_column_name": self.board_sort_selected_column,
            },
        )
        self.syncBoardSortActionChecks()
        self.scheduleBoardOrderingRefresh(delay_ms=0)

    def requestBoardSortMode(self, mode):
        self.noteUserInteraction("sort change")
        target_mode = str(mode or "").strip().lower()
        if target_mode == BOARD_SORT_MODE_SELECTED_COLUMN and not self.board_sort_selected_column:
            selected_column = self.promptForSelectedSortColumn()
            if not selected_column:
                self.syncBoardSortActionChecks()
                return
            self.board_sort_selected_column = selected_column
        self.setBoardSortPreference(target_mode)

    def chooseSelectedSortColumn(self):
        self.noteUserInteraction("sort change")
        selected_column = self.promptForSelectedSortColumn()
        if not selected_column:
            self.syncBoardSortActionChecks()
            return
        mode = self.board_sort_mode
        if mode not in {
            BOARD_SORT_MODE_SELECTED_COLUMN,
            BOARD_SORT_MODE_MANUAL,
            BOARD_SORT_MODE_TODO,
            BOARD_SORT_MODE_IN_PROGRESS,
        }:
            mode = BOARD_SORT_MODE_SELECTED_COLUMN
        self.setBoardSortPreference(mode, selected_column_name=selected_column)
        if self.board_sort_mode == BOARD_SORT_MODE_SELECTED_COLUMN:
            self.scheduleBoardOrderingRefresh(delay_ms=0)

    def scheduleBoardOrderingRefresh(self, delay_ms=40):
        if not hasattr(self, "board_order_timer"):
            return
        self.board_order_timer.start(max(0, int(delay_ms)))

    def applyBoardOrdering(self):
        ordered = self.bui_man.applyBoardDisplayOrder(
            sort_mode=self.board_sort_mode,
            selected_column_name=self.board_sort_selected_column,
        )
        for board in ordered:
            if hasattr(board, "title_bar") and board.title_bar:
                board.title_bar.setPinnedState(getattr(board, "pinned", False))
        self.refreshBoardVisibilityToggle()
        self.refreshBoardContext()
    
    def collapseAllBoards(self):
        self.noteUserInteraction("board visibility")
        self.bui_man.hideAllBoards()
        self.refreshBoardVisibilityToggle()
        
    def expandAllBoards(self):
        self.noteUserInteraction("board visibility")
        self.bui_man.showAllBoards()
        self.refreshBoardVisibilityToggle()

    def allBoardsExpanded(self):
        boards = getattr(self.bui_man, "boards", [])
        return bool(boards) and all(
            board.isExpanded() if hasattr(board, "isExpanded") else bool(getattr(board, "is_visible", False))
            for board in boards
        )

    def keyboardNavigableBoards(self):
        if not hasattr(self, "bui_man"):
            return []
        return [
            board
            for board in self.bui_man.getDisplayOrderedBoards(
                sort_mode=self.board_sort_mode,
                selected_column_name=self.board_sort_selected_column,
            )
            if board is not None and board.isVisible()
        ]

    def setKeyboardSelectedBoard(self, board, scroll=False):
        boards = self.keyboardNavigableBoards()
        if board not in boards:
            board = None
        if self.keyboard_selected_board is board:
            if board is not None and scroll:
                self.scroll_area.ensureWidgetVisible(board, 0, 24)
            return bool(board)
        previous = self.keyboard_selected_board
        if previous is not None and hasattr(previous, "setKeyboardSelected"):
            previous.setKeyboardSelected(False)
        self.keyboard_selected_board = board
        if board is not None and hasattr(board, "setKeyboardSelected"):
            board.setKeyboardSelected(self.vim_navigation_enabled)
        if board is not None and scroll:
            self.scroll_area.ensureWidgetVisible(board, 0, 24)
        return bool(board)

    def focusedBoard(self):
        focus_widget = QApplication.focusWidget()
        boards = set(self.keyboardNavigableBoards())
        current = focus_widget
        while current is not None:
            if current in boards:
                return current
            current = current.parentWidget()
        return None

    def topVisibleBoard(self):
        boards = self.keyboardNavigableBoards()
        if not boards:
            return None
        viewport = self.scroll_area.viewport()
        viewport_rect = viewport.rect()
        for board in boards:
            rect = QRect(board.mapTo(viewport, QPoint(0, 0)), board.size())
            if rect.intersects(viewport_rect):
                return board
        return boards[0]

    def refreshBoardContext(self, *_):
        """Present the current board when its header has scrolled out of view."""
        if not hasattr(self, "bui_man") or self._is_shutting_down:
            return
        board = self.topVisibleBoard()
        label = "Jump to board"
        if board is not None:
            top = board.title_bar.mapTo(self.scroll_content, QPoint()).y()
            if top + board.title_bar.height() <= self.scroll_area.verticalScrollBar().value():
                label = board.title
        button = self.jump_board_button
        text = button.fontMetrics().elidedText(label, Qt.ElideRight, max(1, button.width() - 36))
        button.setText(text.replace("&", "&&") + " ▾")
        button.setToolTip(self._tooltipWithShortcut(label, self.action_jump_to_board))
        available = board is not None and self.scroll_area.isVisible()
        button.setEnabled(available)
        self.action_jump_to_board.setEnabled(available)

    def openBoardPicker(self):
        from .dialogs import BoardPicker

        entries = [(board.board_id, board.title) for board in self.keyboardNavigableBoards()]
        if not entries:
            return
        self.cancelHintOverlay()
        self.noteUserInteraction("jump to board")
        opener = QApplication.focusWidget()
        dialog = BoardPicker(entries, self.app.getMenuScale(), self.window())
        accepted = dialog.exec_() == QDialog.Accepted
        board_id = dialog.board_id
        dialog.deleteLater()
        QApplication.setActiveWindow(self.window())
        if accepted and self.jumpToBoard(board_id):
            return
        if opener and not sip.isdeleted(opener) and opener.isVisible():
            opener.setFocus(Qt.ShortcutFocusReason)
        else:
            self.jump_board_button.setFocus(Qt.ShortcutFocusReason)

    def jumpToBoard(self, board_id):
        """Focus the selected board's header and only scroll the vertical stack."""
        board = self.getBoardById(board_id)
        if board is None or not board.isVisible():
            return False
        self.setKeyboardSelectedBoard(board)
        button = board.title_bar.btn_toggle_visibility
        button.setFocus(Qt.ShortcutFocusReason)
        top = board.title_bar.mapTo(self.scroll_content, QPoint()).y()
        self.scroll_area.verticalScrollBar().setValue(top - self.scroll_layout.contentsMargins().top())
        self.refreshBoardContext()
        return True

    def setCategoryPickerVisible(self, visible):
        button = self.category_picker
        text = button.fontMetrics().elidedText(self.category_name, Qt.ElideRight, max(1, button.width() - 28))
        button.setText(text.replace("&", "&&"))
        button.setToolTip(self.category_name)
        button.setVisible(visible)

    def _populateCategoryPicker(self):
        menu = self.category_picker.menu()
        menu.clear()
        window = self._chrome_host
        if window is None:
            return
        for category in window.btns_category.folders:
            action = menu.addAction(category)
            action.setCheckable(True)
            action.setChecked(category == self.category_name)
            action.triggered.connect(lambda _, name=category: window.btns_category.selectFolder(name))

    def currentKeyboardBoard(self):
        boards = self.keyboardNavigableBoards()
        if not boards:
            self.setKeyboardSelectedBoard(None)
            return None
        if self.keyboard_selected_board in boards:
            return self.keyboard_selected_board
        board = self.focusedBoard() or self.topVisibleBoard()
        self.setKeyboardSelectedBoard(board)
        return board

    def selectRelativeBoard(self, offset):
        boards = self.keyboardNavigableBoards()
        if not boards:
            return False
        current = self.currentKeyboardBoard()
        try:
            index = boards.index(current)
        except ValueError:
            index = 0
        target_index = max(0, min(len(boards) - 1, index + int(offset)))
        return self.setKeyboardSelectedBoard(boards[target_index], scroll=True)

    def selectFirstBoard(self):
        boards = self.keyboardNavigableBoards()
        return self.setKeyboardSelectedBoard(boards[0], scroll=True) if boards else False

    def selectLastBoard(self):
        boards = self.keyboardNavigableBoards()
        return self.setKeyboardSelectedBoard(boards[-1], scroll=True) if boards else False

    def expandSelectedBoard(self):
        board = self.currentKeyboardBoard()
        if board is None:
            return False
        self.setKeyboardSelectedBoard(board)
        board.showColumns()
        self.refreshBoardVisibilityToggle()
        return True

    def collapseSelectedBoard(self):
        board = self.currentKeyboardBoard()
        if board is None:
            return False
        self.setKeyboardSelectedBoard(board)
        board.hideColumns()
        self.refreshBoardVisibilityToggle()
        return True

    def toggleSelectedBoard(self):
        board = self.currentKeyboardBoard()
        if board is None:
            return False
        self.setKeyboardSelectedBoard(board)
        board.toggle_visibility()
        self.refreshBoardVisibilityToggle()
        return True

    def minimizeWindow(self):
        window = self.window()
        if window is not None:
            window.showMinimized()
        return True

    def toggleMaximizeWindow(self):
        window = self.window()
        if window is None:
            return False
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()
        return True

    def refreshBoardVisibilityToggle(self):
        self.refreshWorkspaceState()
        expanded = self.allBoardsExpanded()
        has_boards = bool(getattr(self.bui_man, "boards", []))
        if hasattr(self, "action_expand_all_boards"):
            self.action_expand_all_boards.setEnabled(has_boards and not expanded)
        if hasattr(self, "action_collapse_all_boards"):
            self.action_collapse_all_boards.setEnabled(has_boards and expanded)
        if hasattr(self, "action_expand_selected_board"):
            self.action_expand_selected_board.setEnabled(has_boards)
        if hasattr(self, "action_collapse_selected_board"):
            self.action_collapse_selected_board.setEnabled(has_boards)
            
    def addBoard(
        self,
        title=None,
        column_data=None,
        index_in_parent_layout=None,
        board_id=None,
        mark_dirty=False,
        board_payload=None,
        lazy_hydration=False,
        start_collapsed=False,
    ):
        payload = None
        if board_payload is not None:
            payload = migrate_board_payload(board_payload, fallback_board_id=board_id)
            title = title or payload.get("board_name")
            if column_data is None and not lazy_hydration:
                column_data = payload.get("columns", [])
            board_id = board_id or payload.get("board_id")
            payload["board_id"] = board_id
        if board_id and self.getBoardById(board_id) is not None:
            self.log.error(f"Board ID is already in use: {board_id}")
            return None
        creating_new_board = board_payload is None and column_data is None
        if creating_new_board and not self.ensureWritable("board creation"):
            return
        if not self._is_loading:
            self.noteUserInteraction("board add")
        if not title:
            number = 1
            while not self.bui_man.isTitleAvailable(f"New Board {number}"):
                number += 1
            title = f"New Board {number}"
        
        if not self.bui_man.isTitleAvailable(title):
            self.log.error(f"{title} Boards Names are Conflicting.")
            return 
        
        if index_in_parent_layout is None:
            index_in_parent_layout = self.bui_man.getNumOfBoards()
                    
        board = self.getCollapsibleKanbanBoard(
            title,
            index_in_parent_layout,
            column_data,
            board_id=board_id,
            archived=bool(payload.get("archived", False)) if payload else False,
            archived_at=payload.get("archived_at", "") if payload else "",
            archived_from_category=payload.get("archived_from_category", "") if payload else "",
            pinned=bool(payload.get("pinned", False)) if payload else False,
            column_type_catalog_overrides=payload.get("column_type_catalog_overrides") if payload else None,
            board_payload=payload,
            lazy_hydration=lazy_hydration,
            start_collapsed=start_collapsed,
        )
        self.bui_man.addBoard(board)
        if hasattr(board, "applyReadOnlyState"):
            board.applyReadOnlyState(self.read_only_mode)
        board.setShowArchived(self.action_show_archived.isChecked())
        if hasattr(board, "setSearchFilters"):
            board.setSearchFilters(
                self.input_search.text(),
                priority_filter=self.cmb_priority_filter.currentData(),
                due_filter=self.cmb_due_filter.currentData(),
            )
        else:
            board.setSearchQuery(self.input_search.text())
        if creating_new_board:
            # An empty board cannot match active card filters.
            if self.input_search.text() or self.cmb_priority_filter.currentData() or self.cmb_due_filter.currentData():
                self.clearWorkspaceFilters()
                self.applyPendingSearchFilter()
        if (creating_new_board or mark_dirty) and not self.read_only_mode:
            board.markDirty()
        if not self._is_loading:
            self.scheduleBoardOrderingRefresh(delay_ms=0)
            self.refreshBoardVisibilityToggle()

        if creating_new_board:
            self._focusNewBoardTitle(board)
        return board

    def _focusNewBoardTitle(self, board):
        """Reveal the new board and select its generated title for renaming."""
        if sip.isdeleted(self) or sip.isdeleted(board) or not board.isVisible():
            return
        self.jumpToBoard(board.board_id)
        title = board.title_bar.title_edit
        editor = title.getEditor()
        title.setCurrentWidget(editor)
        editor.setFocus(Qt.OtherFocusReason)
        editor.selectAll()

    def addLoadedBoards(self, generation, loaded_dicts=None):
        if loaded_dicts is None:
            loaded_dicts = generation
            generation = self._load_generation
        if self._is_shutting_down or int(generation) != self._load_generation:
            return
        self._loaded_board_payloads = list(loaded_dicts or [])
        self._loaded_board_total = len(self._loaded_board_payloads)
        self._loaded_board_index = 0
        self._loaded_board_ui_finished = False
        self.updateLoadProgress()
        if not self._hasPendingLoadedBoards():
            self.finishQueuedBoardLoad()
            return
        self.scheduleNextLoadedBoard()

    def _hasPendingLoadedBoards(self):
        return self._loaded_board_index < self._loaded_board_total

    def updateLoadProgress(self):
        if self._loaded_board_total <= 0:
            self.progress_bar.setValue(0)
            return
        progress = int((self._loaded_board_index / self._loaded_board_total) * 100)
        self.progress_bar.setValue(max(0, min(100, progress)))

    def scheduleNextLoadedBoard(self):
        if self._is_shutting_down or not self._hasPendingLoadedBoards():
            self.finishQueuedBoardLoad()
            return
        if not self.load_board_timer.isActive():
            self.load_board_timer.start(0)

    def processNextLoadedBoard(self):
        if self._is_shutting_down:
            return
        if not self._hasPendingLoadedBoards():
            self.finishQueuedBoardLoad()
            return
        dict_ = self._loaded_board_payloads[self._loaded_board_index]
        self._loaded_board_index += 1
        migrated = bool(dict_.get("_needs_migration_writeback", False))
        payload = migrate_board_payload(dict_, fallback_board_id=dict_.get("board_id"))
        board_name = payload.get("board_name")
        if not board_name:
            self.log.error(f"Skipping board without name: {dict_}")
        else:
            self.addBoard(
                board_name,
                None,
                None,
                board_id=payload.get("board_id"),
                mark_dirty=migrated,
                board_payload=payload,
                lazy_hydration=True,
                start_collapsed=True,
            )
        self.updateLoadProgress()
        if self._hasPendingLoadedBoards():
            self.scheduleNextLoadedBoard()
            return
        self.finishQueuedBoardLoad()

    def _popNextExplicitHydrationBoard(self):
        while self._hydration_explicit_queue:
            board = self._hydration_explicit_queue.pop(0)
            if board not in self.bui_man.boards:
                continue
            if board.isHydrated() or board.isHydrationLoading():
                continue
            return board
        return None

    def _nextIdleHydrationBoard(self):
        if not self._idle_hydration_started or not self._idle_hydration_ready:
            return None
        ordered = self.bui_man.getDisplayOrderedBoards(
            sort_mode=self.board_sort_mode,
            selected_column_name=self.board_sort_selected_column,
        )
        for board in ordered:
            if hasattr(board, "isHydrationWarming") and board.isHydrationWarming():
                return board
        for board in ordered:
            if board.isHydrated() or board.isHydrationLoading() or board.isPreviewReady():
                continue
            return board
        return None

    def _nextLoadingHydrationBoard(self):
        ordered = self.bui_man.getDisplayOrderedBoards(
            sort_mode=self.board_sort_mode,
            selected_column_name=self.board_sort_selected_column,
        )
        for board in ordered:
            if board.isHydrationLoading():
                return board
        return None

    def requestBoardHydration(self, board, explicit=False, reason=""):
        if self._is_shutting_down or board is None:
            return False
        if board not in self.bui_man.boards:
            return False
        if board.isHydrated() or board.isHydrationLoading():
            return False
        if explicit:
            for other in self.bui_man.boards:
                if other == board or other.isHydrated():
                    continue
                if hasattr(other, "isHydrationLoading") and other.isHydrationLoading():
                    other._setHydrationState(other.HYDRATION_WARMING)
            self._hydration_explicit_queue = [queued for queued in self._hydration_explicit_queue if queued != board]
            self._hydration_explicit_queue.insert(0, board)
        self.log.info(
            "Board hydration requested",
            extra={
                "event": "board.hydrate.request",
                "board_id": getattr(board, "board_id", ""),
                "board": getattr(board, "title", ""),
                "category": self.category_name,
                "explicit": bool(explicit),
                "reason": str(reason or "").strip(),
            },
        )
        self.scheduleNextHydrationBoard(delay_ms=0 if explicit else 20)
        return True

    def scheduleNextHydrationBoard(self, delay_ms=0):
        if self._is_shutting_down or self._hydrating_board_id:
            return
        if not hasattr(self, "hydrate_board_timer") or self.hydrate_board_timer.isActive():
            return
        if self._hydration_explicit_queue or self._nextLoadingHydrationBoard() is not None or (
            self._idle_hydration_started and self._idle_hydration_ready
        ):
            self.hydrate_board_timer.start(max(0, int(delay_ms)))

    def processNextHydrationBoard(self):
        if self._is_shutting_down or self._hydrating_board_id:
            return
        board = self._popNextExplicitHydrationBoard()
        hydration_mode = "loading"
        if board is None:
            board = self._nextLoadingHydrationBoard()
        if board is None:
            board = self._nextIdleHydrationBoard()
            hydration_mode = "warming"
        if board is None:
            return
        if (
            hydration_mode == "warming"
            and not getattr(board, "hasPreparedTaskViews", lambda: False)()
            and not getattr(board, "hasPreviewContent", lambda: False)()
        ):
            self._startPreviewPreparationForBoard(board)
            return
        if board is not None and getattr(board, "isHydrationLoading", lambda: False)():
            hydration_mode = "loading"
        if not board.beginHydration(mode=hydration_mode):
            self.scheduleNextHydrationBoard(delay_ms=0)
            return
        self._hydrating_board_id = getattr(board, "board_id", "")
        slice_delay_ms = (
            self.EXPLICIT_HYDRATION_SLICE_DELAY_MS
            if hydration_mode == "loading"
            else self.IDLE_HYDRATION_SLICE_DELAY_MS
        )
        slice_time_budget_ms = (
            self.EXPLICIT_HYDRATION_SLICE_TIME_BUDGET_MS
            if hydration_mode == "loading"
            else self.IDLE_HYDRATION_SLICE_TIME_BUDGET_MS
        )
        completed = False
        try:
            task_budget = (
                self.EXPLICIT_HYDRATION_MAX_TASKS
                if hydration_mode == "loading"
                else self.IDLE_HYDRATION_MAX_TASKS
            )
            column_budget = (
                self.EXPLICIT_HYDRATION_MAX_COLUMNS
                if hydration_mode == "loading"
                else self.IDLE_HYDRATION_MAX_COLUMNS
            )
            completed = board.hydrateStep(
                max_columns=column_budget,
                max_tasks=task_budget,
                max_duration_ms=slice_time_budget_ms,
            )
        finally:
            self._hydrating_board_id = ""
        if completed:
            self.refreshBoardVisibilityToggle()
            if board.isHydrated() and self._pending_add_board_id == board.board_id:
                column_id = self._pending_add_column_id
                self._pending_add_board_id = None
                self._pending_add_column_id = None
                columns = board.getColumnsWidgets()
                column = next((item for item in columns if item.column_id == column_id), None)
                empty_board = not column_id and not columns
                if self.isVisible() and (column is not None or empty_board):
                    self._openNewCard(board, column)
        next_delay_ms = slice_delay_ms
        if completed and (self._hydration_explicit_queue or self._nextLoadingHydrationBoard() is not None):
            next_delay_ms = 0
        self.scheduleNextHydrationBoard(delay_ms=next_delay_ms)

    def startIdleBoardHydration(self):
        if self._is_shutting_down or self._idle_hydration_started:
            return
        self._idle_hydration_started = True
        self._scheduleIdleHydrationQuietPeriod()

    def finishQueuedBoardLoad(self):
        if self._loaded_board_ui_finished:
            self.completeBoardLoadIfReady()
            return
        self._loaded_board_ui_finished = True
        self.bui_man.reindexBoards()
        self.scroll_content.update()
        self.applySearchFilter(self.input_search.text())
        self.syncBoardSortActionChecks()
        self.scheduleBoardOrderingRefresh(delay_ms=0)
        self.refreshBoardVisibilityToggle()
        self.completeBoardLoadIfReady()

    def completeBoardLoadIfReady(self):
        if self._is_shutting_down or not self._load_thread_finished or not self._loaded_board_ui_finished:
            return
        if not self._is_loading:
            return
        self._is_loading = False
        self.setProgressComplete()
        self.refreshWorkspaceState()
        self.startIdleBoardHydration()
        self.log.info("LoadedAllBoardsData.")
        self.boardLoadCompleted.emit()

    def saveAll(self):
        self.startSave()

    def applyMenuScale(self, scale):
        scale = clampMenuScale(scale)
        self.setStyleSheet(getPanelContainerStyle())
        self._populateToolbarRows(self._compact_layout)
        metrics = getMenuMetrics(scale)
        inset = max(8, round(10 * scale))
        self.menu_row_layout.setContentsMargins(inset, 2, inset, 0)
        self.scroll_layout.setContentsMargins(10, 4, 10, 8)
        # Board layouts already contribute five pixels below each board.
        self.scroll_layout.setSpacing(round(14 * scale) - 5)
        self.main_layout.setSpacing(4)
        self.menu_row_layout.setSpacing(round(4 * scale))
        self.layout_top_btns.setSpacing(max(6, int(round(8 * scale))))
        self.toolbar_rows_layout.setContentsMargins(inset, 2, inset, 2)
        self.toolbar_rows_layout.setSpacing(max(4, int(round(6 * scale))))
        self.menu_row_host.setStyleSheet(getMenuStripContainerStyle(scale))
        self.toolbar_row_host.setStyleSheet(getMenuStripContainerStyle(scale))
        self.menu_bar.setStyleSheet(getMenuBarStyle(scale))
        self.menu_bar.setMinimumHeight(max(28, metrics["toolbar_height"]))
        for menu in (
            self.file_menu,
            self.category_menu,
            self.view_menu,
            self.style_menu,
            self.help_menu,
            self.sort_menu,
            self.menu_scale_menu,
            self.card_scale_menu,
            self.theme_menu,
            self.style_preset_menu,
        ):
            menu.setStyleSheet(getPopupMenuStyle(scale))
        icon_size = max(12, int(round(14 * scale)))
        icon_button_size = max(26, metrics["toolbar_height"])
        self.btn_retry_save.setStyleSheet(getIconToolbarButtonStyle(scale))
        self.btn_retry_save.setFixedSize(icon_button_size, icon_button_size)
        applyIcon(self.btn_retry_save, "refresh", icon_size, color=getIconTint())
        self.btn_add_board_toolbar.setFixedHeight(icon_button_size)
        applyIcon(self.btn_add_board_toolbar, "add", icon_size,
                  color=getIconTint(role="primary", emphasized=True))
        self.toolbar_more.setFixedHeight(icon_button_size)
        self.layout_top_btns.setSpacing(max(6, int(round(8 * scale))))
        self.status_host.setStyleSheet(getMenuStripContainerStyle(scale))
        self.status_host.setMinimumHeight(24)
        action_style = getTopToolbarButtonStyle(scale)
        tool_style = action_style.replace("QPushButton", "QToolButton")
        self.workspace_state_title.setStyleSheet(
            f"color: {UI_COLORS['text_primary']}; font-size: {metrics['board_title_font']}px;"
        )
        for button in (self.clear_filters_button, self.workspace_state_action):
            button.setStyleSheet(action_style)
        self.filters_button.setStyleSheet(tool_style)
        self.filters_menu.setStyleSheet(getPopupMenuStyle(scale))
        self.toolbar_more.menu().setStyleSheet(getPopupMenuStyle(scale))
        self.btn_add_board_toolbar.setStyleSheet(action_style)
        self.jump_board_button.setStyleSheet(action_style)
        self.jump_board_button.setFixedHeight(icon_button_size)
        self.jump_board_button.setFixedWidth(round(150 * scale))
        self.category_picker.setStyleSheet(tool_style)
        self.category_picker.setFixedHeight(icon_button_size)
        self.category_picker.setFixedWidth(round(118 * scale))
        self.category_picker.menu().setStyleSheet(getPopupMenuStyle(scale))
        self.setCategoryPickerVisible(not self.category_picker.isHidden())
        self.refreshBoardContext()
        self.toolbar_more.setStyleSheet(tool_style)
        self.input_search.setStyleSheet(getToolbarInputStyle(scale))
        self.cmb_priority_filter.setStyleSheet(getTaskEditorInputStyle(scale))
        self.cmb_due_filter.setStyleSheet(getTaskEditorInputStyle(scale))
        self.cmb_priority_filter.setMinimumHeight(max(26, metrics["toolbar_height"]))
        self.cmb_due_filter.setMinimumHeight(max(26, metrics["toolbar_height"]))
        self.undo_banner.setStyleSheet(
            f"background-color: {UI_COLORS['surface_bg']}; border: 1px solid {UI_COLORS['border_strong']}; border-radius: {getUiRadii(scale)['pill']}px;"
        )
        self.undo_banner_label.setStyleSheet(
            f"color: {UI_COLORS['text_secondary']}; font-size: {max(10, metrics['toolbar_font'] - 1)}px; font-weight: 600;"
        )
        self.undo_banner_button.setStyleSheet(getTopToolbarButtonStyle(scale))
        self.undo_banner.setMinimumHeight(max(28, metrics["toolbar_height"]))
        self.syncThemeActionChecks()
        self.syncStylePresetActionChecks()
        self.syncBoardSortActionChecks()
        self.refreshBoardVisibilityToggle()
        self.setSaveStatus(
            self._last_save_status or ("Read-only lock active" if self.read_only_mode else "Idle"),
            failed=self._save_status_failed,
            show_retry=self._save_status_show_retry,
            interactive=self._save_status_interactive,
            tooltip=self._save_status_tooltip,
        )
        self.applyBackupStatus(self._backup_status_snapshot)
        self._applyResponsiveStatusText()
        for board in self.bui_man.boards:
            board.applyMenuScale(scale)
            board.setShowArchived(self.action_show_archived.isChecked())

    def applyCardFontScale(self, scale):
        card_scale = clampCardFontScale(scale)
        for board in getattr(self.bui_man, "boards", []):
            if hasattr(board, "applyCardFontScale"):
                board.applyCardFontScale(card_scale)

    def applyTheme(self, _theme):
        self.applyMenuScale(self.app.getMenuScale())
        self.applyCardFontScale(self.app.getCardFontScale())

    def applyStylePreset(self, _style_preset):
        self.applyMenuScale(self.app.getMenuScale())
        self.applyCardFontScale(self.app.getCardFontScale())
        self.scheduleBoardOrderingRefresh(delay_ms=0)

    def applyUiFontScale(self, _scale):
        self.applyMenuScale(self.app.getMenuScale())
        self.applyCardFontScale(self.app.getCardFontScale())
        self.scheduleBoardOrderingRefresh(delay_ms=0)

    def applyUiTextColor(self, _color):
        self.applyMenuScale(self.app.getMenuScale())
        self.applyCardFontScale(self.app.getCardFontScale())

    def applyBoardHeadingFontFamily(self, _font_family):
        self.applyMenuScale(self.app.getMenuScale())
        self.scheduleBoardOrderingRefresh(delay_ms=0)

    def applyGlobalColumnTypeCatalog(self, catalog):
        for board in getattr(self.bui_man, "boards", []):
            if hasattr(board, "setGlobalColumnTypeCatalog"):
                board.setGlobalColumnTypeCatalog(catalog, emit_signal=False)
        self.scheduleBoardOrderingRefresh(delay_ms=0)

    def applyReadOnlyState(self):
        blocked_actions = [
            self.action_add_board,
            self.action_save_all,
            self.action_import_data,
            self.action_from_template,
        ]
        for action in blocked_actions:
            action.setEnabled(not self.read_only_mode)
        if hasattr(self, "btn_add_board_toolbar"):
            self.btn_add_board_toolbar.setEnabled(not self.read_only_mode)
        for board in getattr(getattr(self, "bui_man", None), "boards", []):
            if hasattr(board, "applyReadOnlyState"):
                board.applyReadOnlyState(self.read_only_mode)
        if self.read_only_mode:
            self.setSaveStatus(
                "Read-only lock active",
                failed=True,
                show_retry=False,
                interactive=True,
                tooltip="Click for lock details and force-unlock options.",
            )
        self.refreshWorkspaceState()

    def ensureWritable(self, action_name="write"):
        if self.read_only_mode:
            self.setSaveStatus(
                f"Read-only lock blocks {action_name}",
                failed=True,
                show_retry=False,
                interactive=True,
                tooltip="Click for lock details and force-unlock options.",
            )
            return False
        return True

    def focusedEditableTask(self):
        focus_widget = QApplication.focusWidget()
        current = focus_widget
        while current is not None:
            if isinstance(current, DraggableTask):
                if current.wgtMarkdownStackedWidget().isEditor():
                    return current
                return None
            current = current.parentWidget()
        return None

    def handleVimCardEditorEscape(self, event):
        if event.key() != Qt.Key_Escape:
            return False
        task = self.focusedEditableTask()
        if task is None:
            return False
        task.leaveEditorMode()
        board = None
        if hasattr(task, "parent_column") and task.parent_column and hasattr(task.parent_column, "getBoard"):
            board = task.parent_column.getBoard()
        if board is not None:
            self.setKeyboardSelectedBoard(board)
        self.clearVimPrefix()
        self.cancelHintOverlay()
        self.setFocus(Qt.ShortcutFocusReason)
        return True

    def setVimNavigationMode(self, enabled):
        self.vim_navigation_enabled = bool(enabled)
        if hasattr(self, "action_vim_navigation_mode"):
            blocker = QSignalBlocker(self.action_vim_navigation_mode)
            self.action_vim_navigation_mode.setChecked(self.vim_navigation_enabled)
            del blocker
        self.clearVimPrefix()
        self.cancelHintOverlay()
        if self.vim_navigation_enabled:
            self.setKeyboardSelectedBoard(self.currentKeyboardBoard())
        else:
            self.setKeyboardSelectedBoard(None)

    def cancelHintOverlay(self):
        if self.hint_overlay is not None and self.hint_overlay.isActive():
            self.hint_overlay.cancel()

    def showHintOverlay(self):
        if self.hint_overlay is None:
            return False
        self.clearVimPrefix()
        targets = self.collectHintTargets()
        return self.hint_overlay.start(targets)

    def collectHintTargets(self):
        self.prepareHintTargetGeometry()
        targets = []
        panel_rect = self.hint_overlay.parentWidget().rect()
        seen = set()
        candidates = self.findChildren(QWidget)
        if self._chrome_host is not None:
            for chrome in self.workspaceChromeWidgets():
                candidates.extend(chrome.findChildren(QWidget))
        for widget in candidates:
            target_widget = self.resolveHintTargetWidget(widget)
            if target_widget is None or id(target_widget) in seen:
                continue
            seen.add(id(target_widget))
            if not self.isHintableWidget(target_widget):
                continue
            rect = self.hintTargetRect(target_widget)
            if rect.isNull() or not rect.intersects(panel_rect):
                continue
            targets.append({"widget": target_widget, "rect": rect.intersected(panel_rect)})
        if self.menu_bar.isVisible():
            for action in self.menu_bar.actions():
                rect = self.hintTargetRect(self.menu_bar, self.menu_bar.actionGeometry(action))
                if action.isEnabled() and not rect.isEmpty():
                    targets.append({"widget": action, "rect": rect})
        targets.sort(key=lambda item: (item["rect"].top(), item["rect"].left()))
        return targets

    def prepareHintTargetGeometry(self):
        for board in self.keyboardNavigableBoards():
            if hasattr(board, "_refreshLayout"):
                board._refreshLayout()
            board_layout = board.layout()
            if board_layout is not None:
                board_layout.activate()
        for layout in (getattr(self, "scroll_layout", None), self.layout()):
            if layout is not None:
                layout.activate()

    def resolveHintTargetWidget(self, widget):
        if widget is None:
            return None
        if isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QDateEdit)):
            return widget
        if isinstance(widget, (QTextEdit, QPlainTextEdit)) and not getattr(widget, "isReadOnly", lambda: False)():
            return widget
        current = widget
        editable_task = None
        editable_title = None
        while current is not None and current is not self:
            if current is not widget and isinstance(current, (QAbstractButton, QComboBox, QLineEdit, QDateEdit)):
                return widget
            if isinstance(current, DraggableTask):
                editable_task = current
                break
            if isinstance(current, TitleLabel):
                editable_title = current
                break
            current = current.parentWidget()
        if editable_task is not None:
            return editable_task
        if editable_title is not None:
            return editable_title
        return widget

    def isHintableWidget(self, widget):
        if widget is None or widget is self:
            return False
        if self.hint_overlay is not None and (
            widget is self.hint_overlay or self.hint_overlay.isAncestorOf(widget)
        ):
            return False
        if not widget.isVisible() or not widget.isEnabled():
            return False
        if widget.rect().isEmpty():
            return False
        if isinstance(widget, (QMenu, QMenuBar, QProgressBar, QScrollArea, QSplitter)):
            return False
        if isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QDateEdit)):
            return True
        if isinstance(widget, ClickableStatusLabel) and widget.isInteractive():
            return True
        if isinstance(widget, TitleLabel):
            return True
        if isinstance(widget, (DraggableTask, TaskPreviewWidget)):
            return True
        focus_policy = widget.focusPolicy()
        if focus_policy == Qt.NoFocus:
            return False
        return widget.testAttribute(Qt.WA_InputMethodEnabled) or focus_policy in {
            Qt.TabFocus,
            Qt.ClickFocus,
            Qt.StrongFocus,
            Qt.WheelFocus,
        }

    def hintTargetRect(self, widget, local_rect=None):
        local_rect = widget.rect() if local_rect is None else local_rect.intersected(widget.rect())
        if local_rect.isEmpty():
            return QRect()
        root = self.hint_overlay.parentWidget()
        rect = QRect(widget.mapTo(root, local_rect.topLeft()), local_rect.size())
        rect = rect.intersected(root.rect())
        ancestor = widget.parentWidget()
        while ancestor is not None and ancestor is not root:
            if not ancestor.isVisible() or ancestor.rect().isEmpty():
                return QRect()
            ancestor_rect = QRect(ancestor.mapTo(root, QPoint(0, 0)), ancestor.size())
            rect = rect.intersected(ancestor_rect)
            if rect.isEmpty():
                return QRect()
            ancestor = ancestor.parentWidget()
        return rect

    def focusHintTarget(self, widget, open_popup=False):
        if widget is None:
            return

        def applyFocus(show_popup=False):
            try:
                if widget is None or not widget.isVisible() or not widget.isEnabled():
                    return
                window = widget.window()
                if window is not None and window.isVisible():
                    QApplication.setActiveWindow(window)
                    window.activateWindow()
                widget.setFocus(Qt.ShortcutFocusReason)
                focus_proxy = widget.focusProxy()
                if focus_proxy is not None:
                    focus_proxy.setFocus(Qt.ShortcutFocusReason)
                if show_popup and hasattr(widget, "showPopup"):
                    widget.showPopup()
            except RuntimeError:
                return

        applyFocus()
        QTimer.singleShot(0, lambda: applyFocus(open_popup))
        QTimer.singleShot(0, lambda: QTimer.singleShot(0, applyFocus))

    def activateHintTarget(self, widget):
        if isinstance(widget, QAction):
            if widget not in self.menu_bar.actions() or not self.menu_bar.isVisible():
                return False
            self.noteUserInteraction("vim hint")
            self.menu_bar.setActiveAction(widget)
            return True
        widget = self.resolveHintTargetWidget(widget)
        if widget is None:
            return False
        self.noteUserInteraction("vim hint")
        if isinstance(widget, QAbstractButton):
            widget.click()
            return True
        if isinstance(widget, QComboBox):
            self.focusHintTarget(widget, open_popup=True)
            return True
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit, QDateEdit)):
            self.focusHintTarget(widget)
            return True
        if isinstance(widget, ClickableStatusLabel) and widget.isInteractive():
            widget.clicked.emit()
            return True
        if isinstance(widget, TitleLabel):
            parent = widget.parentWidget()
            if parent is not None and hasattr(parent, "setCurrentWidget") and hasattr(parent, "getEditor"):
                parent.setCurrentWidget(parent.getEditor())
                self.focusHintTarget(parent.getEditor())
                return True
            widget.clicked.emit()
            return True
        if isinstance(widget, DraggableTask):
            board = None
            if hasattr(widget, "parent_column") and widget.parent_column and hasattr(widget.parent_column, "getBoard"):
                board = widget.parent_column.getBoard()
            if board is not None:
                self.setKeyboardSelectedBoard(board)
            widget.enterEditorMode()
            self.focusHintTarget(widget.getEditor())
            return True
        if isinstance(widget, TaskPreviewWidget):
            widget.requestUpgradeNow(reason="vim hint")
            return True
        if hasattr(widget, "setFocus"):
            widget.setFocus(Qt.ShortcutFocusReason)
            return True
        return False

    def toggleSidebar(self):
        window = self.window()
        if hasattr(window, "toggleSidebar"):
            window.toggleSidebar()

    def increaseMenuScale(self):
        self.app.increaseMenuScale()

    def decreaseMenuScale(self):
        self.app.decreaseMenuScale()

    def resetMenuScale(self):
        self.app.resetMenuScale()

    def increaseCardFontScale(self):
        self.app.increaseCardFontScale()

    def decreaseCardFontScale(self):
        self.app.decreaseCardFontScale()

    def resetCardFontScale(self):
        self.app.resetCardFontScale()

    def saveAllTimer(self):
        self.startSave()

    def scheduleSearchFilter(self, query):
        self.noteUserInteraction("search")
        self._pending_search_query = query
        self.search_timer.start(180)

    def applyPendingSearchFilter(self):
        self.noteUserInteraction("filter")
        self.applySearchFilter(self._pending_search_query)

    def refreshDueDates(self):
        for board in self.bui_man.boards:
            for column in board.getColumnsWidgets():
                column.refreshDueDates()
        self.applySearchFilter(self.input_search.text())

    def applySearchFilter(self, query):
        self.status_category.setText(self.category_name)
        self._pending_search_query = query
        self._applied_search_query = (query or "").strip()
        if hasattr(self, "search_timer") and self.search_timer.isActive():
            self.search_timer.stop()
        priority_filter = self.cmb_priority_filter.currentData() if hasattr(self, "cmb_priority_filter") else ""
        due_filter = self.cmb_due_filter.currentData() if hasattr(self, "cmb_due_filter") else ""
        for board in self.bui_man.boards:
            if hasattr(board, "setSearchFilters"):
                board.setSearchFilters(query, priority_filter=priority_filter, due_filter=due_filter)
            else:
                board.setSearchQuery(query)
        self.refreshWorkspaceState()

    def toggleArchivedTasks(self, checked):
        self.noteUserInteraction("filter")
        self.action_show_archived.setChecked(bool(checked))
        for board in self.bui_man.boards:
            board.setShowArchived(checked)
        self.applySearchFilter(self.input_search.text())
        self.applyMenuScale(self.app.getMenuScale())

    def getBoardById(self, board_id):
        normalized = str(board_id).strip()
        for board in self.bui_man.boards:
            if getattr(board, "board_id", "") == normalized:
                return board
        return None

    def _pruneUndoStack(self):
        if len(self.undo_stack) > self.undo_stack_limit:
            self.undo_stack = self.undo_stack[-self.undo_stack_limit:]

    def registerDeletedTaskUndo(self, board_id, column_id, task_data, task_index):
        """Keep the task and its original location for this session's Undo."""
        self.undo_stack.append({
            "board_id": str(board_id).strip(),
            "column_id": str(column_id).strip(),
            "task_data": normalizeTaskData(task_data),
            "task_index": max(0, int(task_index)),
            "timestamp": time.time(),
        })
        self._pruneUndoStack()
        self.showUndoBanner("Card deleted")

    def registerCardMoveUndo(self, board, source, target, task_id, original_index):
        """Record a move by stable IDs so column renames keep Undo usable."""
        self.undo_stack.append({
            "board_id": board.board_id,
            "column_id": source.column_id,
            "target_id": target.column_id,
            "task_id": task_id,
            "task_index": original_index,
        })
        self._pruneUndoStack()
        self.showUndoBanner("Card moved")

    def registerChecklistUndo(self, board, task_id, before, after):
        self.undo_stack.append({"board_id": board.board_id, "task_id": task_id,
                                "checklist_before": before, "checklist_after": after})
        self._pruneUndoStack()
        self.showUndoBanner("Checklist updated")

    def showUndoBanner(self, text):
        self.undo_banner_label.setText(text)
        self.undo_banner.show()
        self.undo_banner_timer.start(self.undo_banner_duration_ms)

    def hideUndoBanner(self):
        self.undo_banner.hide()

    def _focusConsumesUndo(self):
        focus_widget = QApplication.focusWidget()
        return isinstance(focus_widget, (QLineEdit, QTextEdit, QComboBox, QDateEdit))

    def undoDeletedTaskShortcut(self):
        if self._focusConsumesUndo():
            return
        self.undoLastDeletedTask()

    def undoLastDeletedTask(self):
        """Restore the latest deleted card and keep its entry if blocked."""
        if not self.undo_stack:
            self.hideUndoBanner()
            return
        if not self.ensureWritable("card restoration"):
            self.showUndoBanner("Workspace is read-only. Unlock it and retry Undo.")
            return
        undo_entry = self.undo_stack[-1]
        board = self.getBoardById(undo_entry["board_id"])
        if board is None:
            self.showUndoBanner("Original board is unavailable. Undo is still pending.")
            return
        if "checklist_before" in undo_entry:
            card = next((item for column in board.getColumnsWidgets()
                         for item in column.getTasksWidgets()
                         if item.getData()["task_id"] == undo_entry["task_id"]), None)
            restore = getattr(card, "applyViewerChecklistText", None)
            if restore is None or not restore(undo_entry["checklist_after"], undo_entry["checklist_before"]):
                self.showUndoBanner("Could not undo because the card changed or is being edited.")
                return
            self.undo_stack.pop()
            self.hideUndoBanner()
            return
        column = next(
            (column for column in board.getColumnsWidgets() if column.column_id == undo_entry["column_id"]),
            None,
        )
        if column is None:
            self.showUndoBanner("Original column is unavailable. Undo is still pending.")
            return
        if "target_id" in undo_entry:
            target = next((item for item in board.getColumnsWidgets()
                           if item.column_id == undo_entry["target_id"]), None)
            card = next((item for item in target.getTasksWidgets()
                         if item.getData()["task_id"] == undo_entry["task_id"]), None) if target else None
            if card is None or not column.moveCardHere(card, undo_entry["task_index"], record_undo=False):
                self.showUndoBanner("Could not undo the move. The card or column may have changed.")
                return
            self.undo_stack.pop()
            self.hideUndoBanner()
            return
        restored = column.insertTaskAt(
            undo_entry["task_data"],
            index=undo_entry["task_index"],
            emit_signal=True,
        )
        if restored is None:
            self.showUndoBanner("Could not restore the card. Retry Undo.")
            return
        self.undo_stack.pop()
        board._scheduleLayoutRefresh()
        self.applySearchFilter(self.input_search.text())
        self.hideUndoBanner()
    #
    # Helpers
    #
    def _formatLockTimestamp(self, timestamp):
        if not timestamp:
            return "Unknown"
        try:
            return datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return "Unknown"

    def _describeLockAssessment(self, lock_info):
        if not lock_info.exists:
            return "No lock file present"
        if lock_info.is_active:
            return "Active lock owner is still running"
        if lock_info.is_stale:
            return "Lock is stale"
        if lock_info.pid:
            return "Recorded lock owner is not running"
        return "Lock metadata is incomplete"

    def _lockDetailsText(self, lock_info):
        details = [
            f"Category: {self.category_name}",
            f"Category path: {self.directory}",
            f"Lock path: {lock_info.lock_path}",
            f"Owner PID: {lock_info.pid or 'Unknown'}",
            f"Owner host: {lock_info.host or 'Unknown'}",
            f"Acquired at: {self._formatLockTimestamp(lock_info.acquired_at)}",
            f"Assessment: {self._describeLockAssessment(lock_info)}",
        ]
        return "\n".join(details)

    def _showLockDialog(self, lock_info):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Read-Only Lock")
        dialog.setIcon(QMessageBox.Warning)
        if lock_info.exists:
            dialog.setText("This category is read-only because a lock file is blocking writes.")
            dialog.setInformativeText(
                "Force removing the lock can corrupt data if another Kanban window is still writing to this category."
            )
        else:
            dialog.setText("The blocking lock file is already gone.")
            dialog.setInformativeText("You can try to acquire the lock for this category now.")
        dialog.setDetailedText(self._lockDetailsText(lock_info))

        force_button = None
        retry_button = None
        if lock_info.exists:
            force_button = dialog.addButton("Force Remove Lock", QMessageBox.DestructiveRole)
        else:
            retry_button = dialog.addButton("Try Acquire Lock", QMessageBox.AcceptRole)
        close_button = dialog.addButton(QMessageBox.Close)
        dialog.setDefaultButton(close_button)
        applyMessageBoxTheme(dialog, scale=self.app.getMenuScale())
        dialog.exec_()
        clicked = dialog.clickedButton()
        if clicked is force_button:
            self.confirmForceUnlock()
        elif clicked is retry_button:
            self.tryAcquireLockFromStatus(status_text="Lock acquired; writable")

    def openLockStatusDialog(self):
        if not self.read_only_mode or not self.lbl_save_status.isInteractive():
            return
        self._showLockDialog(inspect_category_lock(self.directory))

    def tryAcquireLockFromStatus(self, status_text="Lock acquired; writable"):
        if not self.directory:
            return False
        lock_handle = acquire_category_lock(self.directory, logger=self.log)
        if lock_handle is None:
            self.lock_handle = None
            self.read_only_mode = True
            self.applyReadOnlyState()
            return False
        self.lock_handle = lock_handle
        self.read_only_mode = False
        self.applyReadOnlyState()
        self.setSaveStatus(status_text)
        return True

    def confirmForceUnlock(self):
        lock_info = inspect_category_lock(self.directory)
        if not lock_info.exists:
            self._showLockDialog(lock_info)
            return

        dialog = QMessageBox(self)
        dialog.setWindowTitle("Force Remove Lock")
        dialog.setIcon(QMessageBox.Warning)
        dialog.setText("Force remove the current category lock?")
        dialog.setInformativeText(
            "This will ignore the recorded lock owner. If another Kanban window is still active, both sessions may write conflicting changes."
        )
        dialog.setDetailedText(self._lockDetailsText(lock_info))
        force_button = dialog.addButton("Force Remove", QMessageBox.DestructiveRole)
        cancel_button = dialog.addButton(QMessageBox.Cancel)
        dialog.setDefaultButton(cancel_button)
        applyMessageBoxTheme(dialog, scale=self.app.getMenuScale())
        dialog.exec_()
        if dialog.clickedButton() is not force_button:
            return
        self.forceUnlockAndAcquire()

    def forceUnlockAndAcquire(self):
        lock_info = inspect_category_lock(self.directory)
        if not lock_info.exists:
            if self.tryAcquireLockFromStatus(status_text="Lock cleared; writable"):
                return
            self.setSaveStatus(
                "Lock cleared but reacquire failed",
                failed=True,
                show_retry=False,
                interactive=True,
                tooltip="Click for lock details and force-unlock options.",
            )
            return

        try:
            force_remove_category_lock(self.directory, logger=self.log)
        except OSError as exc:
            errorBox("Force Remove Lock Failed", str(exc))
            self.setSaveStatus(
                "Force unlock failed",
                failed=True,
                show_retry=False,
                interactive=True,
                tooltip="Click for lock details and force-unlock options.",
            )
            return

        if self.tryAcquireLockFromStatus(status_text="Lock removed; writable"):
            return
        self.setSaveStatus(
            "Lock removed but reacquire failed",
            failed=True,
            show_retry=False,
            interactive=True,
            tooltip="Click for lock details and force-unlock options.",
        )

    def _applyResponsiveStatusText(self):
        if not hasattr(self, "lbl_save_status"):
            return
        save_text = str(self._save_status_text or self._last_save_status or "")
        backup_text = str(self._backup_status_text or "")
        if self._compact_layout:
            save_width = max(86, int(round(112 * self.app.getMenuScale())))
            backup_width = max(100, int(round(132 * self.app.getMenuScale())))
            self.lbl_save_status.setMaximumWidth(save_width)
            self.lbl_backup_status.setMaximumWidth(backup_width)
            self.lbl_save_status.setText(
                self.lbl_save_status.fontMetrics().elidedText(save_text, Qt.ElideRight, save_width)
            )
            self.lbl_backup_status.setText(
                self.lbl_backup_status.fontMetrics().elidedText(backup_text, Qt.ElideRight, backup_width)
            )
            self.lbl_save_status.setToolTip(self._save_status_tooltip or save_text)
        else:
            self.lbl_save_status.setMaximumWidth(16777215)
            self.lbl_backup_status.setMaximumWidth(16777215)
            self.lbl_save_status.setText(save_text)
            self.lbl_backup_status.setText(backup_text)
            self.lbl_save_status.setToolTip(self._save_status_tooltip)

    def setSaveStatus(self, text, failed=False, show_retry=None, interactive=False, tooltip=""):
        self._last_save_status = text
        self._save_status_text = str(text or "")
        self._save_status_failed = bool(failed)
        self._save_status_interactive = bool(interactive)
        self._save_status_show_retry = bool(show_retry) if show_retry is not None else bool(failed and not interactive)
        self._save_status_tooltip = str(tooltip or "")
        color = UI_COLORS["danger"] if failed else UI_COLORS["text_secondary"]
        decoration = "underline" if interactive else "none"
        self.lbl_save_status.setInteractive(interactive)
        font_size = getMenuMetrics(self.app.getMenuScale())["toolbar_font"]
        self.lbl_save_status.setStyleSheet(f"""
            QLabel {{
                color: {color}; font-size: {font_size}px; font-weight: 600;
                padding: 0px 6px; text-decoration: {decoration};
                {classicUiFontRule()}
                border: 1px solid transparent;
            }}
            QLabel:focus {{ border-color: {UI_COLORS['input_focus']}; }}
        """)
        self.btn_retry_save.setVisible(self._save_status_show_retry)
        self._applyResponsiveStatusText()

    def _formatBackupTime(self, timestamp, include_date=False):
        if timestamp in (None, ""):
            return ""
        try:
            dt = datetime.fromtimestamp(float(timestamp))
        except (TypeError, ValueError, OSError):
            return ""
        fmt = "%b %d, %Y %I:%M %p" if include_date else "%I:%M %p"
        text = dt.strftime(fmt)
        if text.startswith("0"):
            text = text[1:]
        return text

    def _buildBackupTooltip(self, snapshot):
        state = str(snapshot.get("state", "never") or "never")
        timestamp = snapshot.get("last_backup_timestamp")
        last_path = str(snapshot.get("last_backup_path", "") or "").strip()
        backup_directory = str(snapshot.get("backup_directory", "") or "").strip()
        last_error = str(snapshot.get("last_error", "") or "").strip()
        lines = []
        if state == "ok" and timestamp not in (None, ""):
            lines.append(f"Last backup: {self._formatBackupTime(timestamp, include_date=True)}")
        elif state == "failed":
            lines.append(f"Backup failed: {last_error or 'Unknown error'}")
            if timestamp not in (None, ""):
                lines.append(f"Last successful backup: {self._formatBackupTime(timestamp, include_date=True)}")
        else:
            lines.append("No backup archive found yet.")
        if last_path:
            lines.append(f"Last archive: {last_path}")
        if backup_directory:
            lines.append(f"Backup directory: {backup_directory}")
        return "\n".join(lines)

    def applyBackupStatus(self, snapshot):
        self._backup_status_snapshot = dict(snapshot or {})
        state = str(self._backup_status_snapshot.get("state", "never") or "never")
        timestamp = self._backup_status_snapshot.get("last_backup_timestamp")
        if state == "ok" and timestamp not in (None, ""):
            text = f"Backed up {self._formatBackupTime(timestamp)}"
            color = UI_COLORS["text_secondary"]
        elif state == "failed":
            text = "Backup failed"
            color = UI_COLORS["danger"]
        else:
            text = "No backup yet"
            color = UI_COLORS["text_secondary"]
        self._backup_status_text = text
        self.lbl_backup_status.setToolTip(self._buildBackupTooltip(self._backup_status_snapshot))
        self.lbl_backup_status.setAccessibleName(f"Backup actions. {text}")
        self.lbl_backup_status.setStyleSheet(
            f"QLabel {{ color: {color}; font-size: {getMenuMetrics(self.app.getMenuScale())['toolbar_font']}px;"
            f"font-weight: 600; padding: 0px 6px; {classicUiFontRule()}"
            f"border: 1px solid transparent; text-decoration: underline; }}"
            f"QLabel:focus {{ border-color: {UI_COLORS['input_focus']}; }}"
        )
        self._applyResponsiveStatusText()

    def showBackupActions(self):
        """Offer workspace backup actions beside the latest backup status."""
        window = self.window()
        if not hasattr(window, "startBackgroundBackup"):
            return
        menu = QMenu(self.lbl_backup_status)
        menu.setStyleSheet(getPopupMenuStyle(self.app.getMenuScale()))
        menu.addAction("Back up now", lambda: window.startBackgroundBackup(reason="manual")).setEnabled(
            not window._backupWorkerRunning()
        )
        menu.addAction("Open backup folder", window.openBackupFolder)
        label = self.lbl_backup_status
        menu.exec_(label.mapToGlobal(label.rect().bottomLeft()))
        menu.deleteLater()

    def retrySave(self):
        self.setSaveStatus("Retrying save...")
        self.startSave()

    def startSave(self, force=False):
        if self._is_shutting_down and not force:
            return
        if self.read_only_mode:
            self.setSaveStatus(
                "Read-only lock active",
                failed=True,
                show_retry=False,
                interactive=True,
                tooltip="Click for lock details and force-unlock options.",
            )
            return
        snapshots = self.bui_man.getDirtyBoardsSnapshot()
        if not snapshots:
            if not self.save_coordinator.is_busy():
                self.setSaveStatus("Saved")
            return
        for snapshot in snapshots:
            board = snapshot["board"]
            saver = snapshot["saver"]
            data = snapshot["payload"]
            revision = snapshot.get("revision")
            board_id = str(data.get("board_id", getattr(board, "board_id", ""))).strip()
            queued = self.save_coordinator.enqueue(
                board_id=board_id,
                saver=saver,
                payload=data,
                revision=revision,
                category=self.category_name,
                path=saver.path(),
            )
            if not queued:
                self.setSaveStatus("Save queue is closed", failed=True, show_retry=True)
                return
        self.setSaveStatus("Saving...")

    def processSaveResults(self):
        completed, failed = self.save_coordinator.consume_results()
        result = {"completed": len(completed), "failed": len(failed), "stale": 0}
        if completed:
            for item in completed:
                board = self.getBoardById(item.get("board_id", ""))
                if board is None:
                    continue
                cleared = self.bui_man.clearSavedBoardRevision(board, item.get("revision"))
                if not cleared:
                    result["stale"] += 1
        if failed:
            errors = "; ".join(
                f"{item.get('board_id')}: {item.get('error')}" for item in failed[:2]
            )
            self.setSaveStatus(f"Save failed ({errors})", failed=True, show_retry=True)
        elif result["stale"]:
            if not self._is_shutting_down:
                QTimer.singleShot(0, lambda: self.startSave(force=True))
            self.setSaveStatus("Saving newer changes...")
        elif completed and not self.save_coordinator.is_busy() and not self.bui_man.hasDirtyBoards():
            self.setSaveStatus("Saved")
        return result
    
    ## factory to get CollapsibleBoard
    def getCollapsibleKanbanBoard(self, title, 
                                    index_in_parent_layout=None,
                                    column_data = None,
                                    board_id = None,
                                    archived=False,
                                    archived_at="",
                                    archived_from_category="",
                                    pinned=False,
                                    column_type_catalog=None,
                                    column_type_catalog_overrides=None,
                                    board_payload=None,
                                    lazy_hydration=False,
                                    start_collapsed=False):
        return CollapsibleKanbanBoard(
            title                  = title,
            parent                 = self,
            app                    = self.app,
            remove_callback        = self.removeBoard,
            index_in_parent_layout = index_in_parent_layout,
            saver                  = self.app.getNewSaver(self.directory),
            column_data            = column_data,
            board_id               = board_id,
            move_down_callback     = self.moveBoardDown,
            move_up_callback       = self.moveBoardUp,
            duplicate_callback     = self.duplicateBoard,
            pin_callback           = self.toggleBoardPinned,
            move_category_callback = self.moveBoardToCategory,
            archive_callback       = self.archiveBoard,
            restore_callback       = self.restoreBoard,
            export_callback        = self.exportBoardData,
            save_template_callback = self.saveBoardTemplate,
            archived               = archived,
            archived_at            = archived_at,
            archived_from_category = archived_from_category,
            pinned                 = pinned,
            column_type_catalog    = column_type_catalog,
            column_type_catalog_overrides = column_type_catalog_overrides,
            board_payload          = board_payload,
            lazy_hydration         = lazy_hydration,
            start_collapsed        = start_collapsed,
        )

    def _safeTemplateName(self, title):
        value = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(title).strip())
        return value.strip("_") or f"template_{int(time.time())}"

    def _templateDirectory(self):
        base_dir = self.app.getDataDirectory()
        template_dir = os.path.join(base_dir, "_templates")
        createDirectoryIfNotExists(template_dir)
        return template_dir

    def _resolveImportedTitle(self, title):
        candidate = str(title or "Imported Board").strip() or "Imported Board"
        if self.bui_man.isTitleAvailable(candidate):
            return candidate
        idx = 2
        while True:
            candidate_with_suffix = f"{candidate} ({idx})"
            if self.bui_man.isTitleAvailable(candidate_with_suffix):
                return candidate_with_suffix
            idx += 1

    def duplicateBoard(self, board):
        if not self.ensureWritable("board duplication"):
            return
        self.noteUserInteraction("board duplicate")
        payload = migrate_board_payload(board.getData(), fallback_board_id=board.board_id)
        payload["board_id"] = generateBoardStorageId()
        payload["board_name"] = self._resolveImportedTitle(f"{payload.get('board_name', board.title)} Copy")
        payload["index"] = self.bui_man.getNumOfBoards()
        self.addBoard(
            payload["board_name"],
            None,
            None,
            board_id=payload["board_id"],
            mark_dirty=True,
            board_payload=payload,
        )
        self.setSaveStatus("Board duplicated")

    def exportBoardData(self, board):
        default_name = f"{self._safeTemplateName(board.title)}.json"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Board", default_name, "JSON Files (*.json)")
        if not file_path:
            return
        if not file_path.lower().endswith(".json"):
            file_path += ".json"
        try:
            export_board(
                board.getData(),
                file_path,
                data_root=self.app.getDataDirectory(),
                rewrite_assets=True,
            )
            self.setSaveStatus("Board exported")
            self.log.info(
                "Board exported",
                extra={"event": "export.success", "path": file_path, "board_id": board.board_id, "result": "ok"},
            )
        except Exception as exc:
            errorBox("Export Failed", str(exc))
            self.setSaveStatus("Export failed", failed=True, show_retry=False)

    def saveBoardTemplate(self, board):
        if not self.ensureWritable("template creation"):
            return
        template_dir = self._templateDirectory()
        template_name = self._safeTemplateName(board.title)
        target = os.path.join(template_dir, f"{template_name}.json")
        if os.path.exists(target):
            dialog = QMessageBox(self.window())
            dialog.setWindowTitle("Template already exists")
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(f'A template named "{template_name}" already exists.')
            replace = dialog.addButton("Replace", QMessageBox.DestructiveRole)
            save_new = dialog.addButton("Save as new", QMessageBox.AcceptRole)
            dialog.addButton(QMessageBox.Cancel)
            dialog.setDefaultButton(save_new)
            applyMessageBoxTheme(dialog, scale=self.app.getMenuScale())
            dialog.exec_()
            if dialog.clickedButton() is save_new:
                suffix = 2
                while os.path.exists(target):
                    target = os.path.join(template_dir, f"{template_name}_{suffix}.json")
                    suffix += 1
            elif dialog.clickedButton() is not replace:
                return
        try:
            export_board(
                board.getData(),
                target,
                data_root=self.app.getDataDirectory(),
                rewrite_assets=False,
            )
            self.setSaveStatus("Template saved")
        except Exception as exc:
            errorBox("Template Save Failed", str(exc))
            self.setSaveStatus("Template save failed", failed=True, show_retry=False)

    def createBoardFromTemplate(self):
        if not self.ensureWritable("board creation"):
            return
        template_dir = self._templateDirectory()
        templates = sorted(
            [name for name in os.listdir(template_dir) if name.lower().endswith(".json")]
        )
        if not templates:
            errorBox("Templates", "No templates available. Save a board as template first.")
            return
        selected, accepted = QInputDialog.getItem(
            self,
            "Create Board From Template",
            "Template:",
            templates,
            0,
            False,
        )
        if not accepted or not selected:
            return
        result = import_category(
            os.path.join(template_dir, selected),
            category=self.category_name,
            mode="merge",
            data_root=self.app.getDataDirectory(),
        )
        if not result.success:
            errorBox("Template Import Failed", result.message)
            self.setSaveStatus("Template import failed", failed=True, show_retry=False)
            return
        for payload in result.boards:
            imported_title = self._resolveImportedTitle(payload.get("board_name"))
            self.addBoard(
                imported_title,
                None,
                None,
                board_id=generateBoardStorageId(),
                mark_dirty=True,
                board_payload=payload,
            )
        if not self.flushPendingSaves():
            self.setSaveStatus("Template board added, but saving failed", failed=True, show_retry=True)
            return
        self.setSaveStatus("Board created from template")

    def exportCategoryData(self):
        default_name = f"{self._safeTemplateName(self.category_name)}_boards.json"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Category", default_name, "JSON Files (*.json)")
        if not file_path:
            return
        if not file_path.lower().endswith(".json"):
            file_path += ".json"
        try:
            payloads = [board.getData() for board in self.bui_man.boards]
            export_category(
                payloads,
                file_path,
                category=self.category_name,
                data_root=self.app.getDataDirectory(),
                rewrite_assets=True,
            )
            self.setSaveStatus("Category exported")
            self.log.info(
                "Category exported",
                extra={"event": "export.success", "path": file_path, "category": self.category_name, "result": "ok"},
            )
        except Exception as exc:
            errorBox("Export Failed", str(exc))
            self.setSaveStatus("Export failed", failed=True, show_retry=False)

    def importCategoryData(self):
        if not self.ensureWritable("import"):
            return
        file_path, _ = QFileDialog.getOpenFileName(self, "Import Board/Category", "", "JSON Files (*.json)")
        if not file_path:
            return
        self.log.info(
            "Import started",
            extra={"event": "import.start", "path": file_path, "category": self.category_name, "result": "start"},
        )
        result = import_category(
            file_path=file_path,
            category=self.category_name,
            mode="merge",
            data_root=self.app.getDataDirectory(),
        )
        if not result.success:
            errorBox("Import Failed", result.message)
            self.setSaveStatus("Import failed", failed=True, show_retry=False)
            self.log.error(
                "Import failed",
                extra={
                    "event": "import.fail",
                    "path": file_path,
                    "category": self.category_name,
                    "result": "failed",
                    "error": result.message,
                },
            )
            return
        for payload in result.boards:
            imported_title = self._resolveImportedTitle(payload.get("board_name"))
            self.addBoard(
                imported_title,
                None,
                None,
                board_id=generateBoardStorageId(),
                mark_dirty=True,
                board_payload=payload,
            )
        if not self.flushPendingSaves():
            self.setSaveStatus("Import added boards, but saving failed", failed=True, show_retry=True)
            return
        self.setSaveStatus(f"Imported {len(result.boards)} board(s)")
        self.log.info(
            "Import success",
            extra={
                "event": "import.start",
                "path": file_path,
                "category": self.category_name,
                "result": f"imported_{len(result.boards)}",
            },
        )

    def focusSearchInput(self):
        self.input_search.setFocus()
        self.input_search.selectAll()

    def showCardHiddenByFilters(self):
        """Keep filter feedback separate from the category's save status."""
        self.status_category.setText(f"{self.category_name} · Card hidden by filters")
        if self.isVisible():
            self.input_search.setFocus()

    def revealColumnControl(self, column, control):
        """Reveal a column control in the board and in the outer stack."""
        board = column.getBoard()
        if board is not None:
            board.body_container.ensureWidgetVisible(control, 8, 0)
            self.scroll_area.ensureWidgetVisible(control, 0, 12)

    def revealCardEditor(self, card):
        """Scroll to the editor after the card and board have laid out."""
        def reveal():
            if not sip.isdeleted(self) and self.isVisible() and not sip.isdeleted(card) and card.isVisible():
                editor = card.getEditor()
                if card.wgtMarkdownStackedWidget().isEditor():
                    self.revealColumnControl(card.parent_column, editor)
                    editor.setFocus()
        QTimer.singleShot(0, reveal)

    def addCardToPrimaryColumn(self):
        board, column = self._cardCreationTarget()
        if board is None:
            if not self.ensureWritable("card creation"):
                return False
            self.addBoard()
            return False
        return self._requestCardCreation(board, column)

    def addCardToColumn(self, column):
        """Create a card in a selected column, waiting for board hydration if needed."""
        board = column.getBoard() if column is not None else None
        return self._requestCardCreation(board, column)

    def _requestCardCreation(self, board, column):
        if board is None or board not in self.bui_man.boards:
            return False
        self.noteUserInteraction("card add")
        if board.isHydrated():
            return self._openNewCard(board, column)
        if not self.ensureWritable("card creation"):
            return False

        if column is not None:
            column_id = column.column_id
        else:
            stored = board._storedColumnsData()
            column_id = stored[0].get("column_id") if stored else None
        if board.isHydrationLoading() or board.requestHydration(reason="card creation", explicit=True):
            self._pending_add_board_id = board.board_id
            self._pending_add_column_id = column_id
            return True
        return False

    def _cardCreationTarget(self):
        """Choose the focused column, focused board, Vim selection, or viewport."""
        board = self.focusedBoard()
        if board is not None:
            widget = QApplication.focusWidget()
            while widget is not board:
                if isinstance(widget, DroppableColumn):
                    return board, widget
                widget = widget.parentWidget()
            return board, None
        if self.vim_navigation_enabled and self.keyboard_selected_board in self.keyboardNavigableBoards():
            return self.keyboard_selected_board, None
        board = self.topVisibleBoard()
        if board is None:
            # Preserve creation from an empty search result. The new editor
            # stays visible under the filter until the user finishes editing.
            boards = self.bui_man.getDisplayOrderedBoards(
                sort_mode=self.board_sort_mode, selected_column_name=self.board_sort_selected_column,
            )
            board = boards[0] if boards else None
        return board, None

    def _openNewCard(self, board, column=None):
        if board not in self.bui_man.boards:
            return False
        columns = board.getColumnsWidgets()
        if column is None:
            if not columns:
                column = board.add_column(title="todo")
                columns = board.getColumnsWidgets()
            else:
                column = columns[0]
        if column not in columns:
            return False
        return bool(column.createCardForEditing())
    
    ## progress bars 
    def setProgressComplete(self):
        self.progress_bar.setValue(100)
        self.progress_bar.setVisible(False)

    def resetProgressComplete(self):
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)

    def loadBoards(self):
        """ 
        loads the boards asynchronously. 
        - updates progress bar.
        """
        self.resetProgressComplete()
        self._is_loading = True
        self.refreshWorkspaceState()
        self._load_generation += 1
        generation = self._load_generation
        self._cancelPreviewPreparation(timeout_ms=0)
        self._loaded_board_payloads = []
        self._loaded_board_total = 0
        self._loaded_board_index = 0
        self._loaded_board_ui_finished = False
        self._load_thread_finished = False
        self._hydration_explicit_queue = []
        self._idle_hydration_started = False
        self._idle_hydration_ready = False
        self._hydrating_board_id = ""
        if hasattr(self, "hydrate_board_timer") and self.hydrate_board_timer.isActive():
            self.hydrate_board_timer.stop()
        if hasattr(self, "idle_hydration_quiet_timer") and self.idle_hydration_quiet_timer.isActive():
            self.idle_hydration_quiet_timer.stop()
        self.load_thread = LoadWorker(self.saver, generation=generation)
        self.load_thread.boards_loaded.connect(self.addLoadedBoards)
        self.load_thread.finished.connect(self.onLoadComplete)
        self.load_thread.start()
    
    #
    # Callbacks sent to KanbanBoard
    #
    def moveBoardDown(self, current_board: CollapsibleKanbanBoard):
        if not self.ensureWritable("board reordering"):
            return
        self.noteUserInteraction("board reorder")
        if self.board_sort_mode != BOARD_SORT_MODE_MANUAL:
            self.setSaveStatus("Switch to Manual sort to reorder boards", failed=True, show_retry=False)
            return
        """ 
        moves the board down.
        - Sent as a callback to KanbanBoard.
        """
        try:
            next_board = self.bui_man.nextBoardInPinGroup(current_board)
            self.bui_man.swapAndSetForceSaveBoards(current_board, next_board)
            self.scheduleBoardOrderingRefresh(delay_ms=0)
            self.saveAll()
        except Exception as e:
            self.log.error(f"Board can not be moved down: {e}")

    def moveBoardUp(self, current_board: CollapsibleKanbanBoard):
        if not self.ensureWritable("board reordering"):
            return
        self.noteUserInteraction("board reorder")
        if self.board_sort_mode != BOARD_SORT_MODE_MANUAL:
            self.setSaveStatus("Switch to Manual sort to reorder boards", failed=True, show_retry=False)
            return
        """ 
        moves the board up.
        - Sent as a callback to KanbanBoard.
        """
        try:
            prev_board = self.bui_man.previousBoardInPinGroup(current_board)
            self.bui_man.swapAndSetForceSaveBoards(current_board, prev_board)
            self.scheduleBoardOrderingRefresh(delay_ms=0)
            self.saveAll()
        except Exception as e:
            self.log.error(f"Board can not be moved up: {e}")

    def toggleBoardPinned(self, board):
        if not self.ensureWritable("board pinning"):
            return
        self.noteUserInteraction("board pin")
        if board is None:
            return
        board.setPinnedState(not getattr(board, "pinned", False))
        self.scheduleBoardOrderingRefresh(delay_ms=0)
        self.setSaveStatus("Board pinned" if getattr(board, "pinned", False) else "Board unpinned")
        self.startSave()

    def moveBoardToCategory(self, board):
        if not self.ensureWritable("board move"):
            return
        window = self.window()
        if window and hasattr(window, "moveBoardToCategory"):
            window.moveBoardToCategory(self, board)

    def archiveBoard(self, board):
        if not self.ensureWritable("board archive"):
            return
        window = self.window()
        if window and hasattr(window, "archiveBoard"):
            window.archiveBoard(self, board)

    def restoreBoard(self, board):
        if not self.ensureWritable("board restore"):
            return
        window = self.window()
        if window and hasattr(window, "restoreBoard"):
            window.restoreBoard(self, board)

        
    def removeBoard(self, board:CollapsibleKanbanBoard):
        if not self.ensureWritable("board deletion"):
            return
        if not confirmBox(
            f"Delete Board: {board.title}",
            "This will permanently delete the board and its saved data.",
        ):
            return 
        if board is self.keyboard_selected_board:
            self.setKeyboardSelectedBoard(None)
        self.bui_man.removeBoard(board)
        self.refreshBoardVisibilityToggle()
        self.saveAll()
        self.log.info(f"RemovedBoard: {board.title}")

    def removeBoardFromUi(self, board, delete_data=False):
        if board is self.keyboard_selected_board:
            self.setKeyboardSelectedBoard(None)
        self.bui_man.removeBoard(board, delete_data=delete_data)
        self.applySearchFilter(self.input_search.text())
        self.scheduleBoardOrderingRefresh(delay_ms=0)
        self.refreshBoardVisibilityToggle()

    def onLoadComplete(self, generation=None):
        """ called once Load Thread completes """
        if generation is None:
            generation = self._load_generation
        if self._is_shutting_down or int(generation) != self._load_generation:
            return
        self._load_thread_finished = True
        self.completeBoardLoadIfReady()
    
    def saveAllUnthreaded(self):
        self.startSave()
        self.processSaveResults()
        return not self.bui_man.hasDirtyBoards() and not self.save_coordinator.is_busy()

    def getBoardPayloadsSnapshot(self):
        self.bui_man.reindexBoards()
        return [board.getData() for board in self.bui_man.boards]

    def getBoardTitlesSnapshot(self):
        return [payload.get("board_name", "") for payload in self.getBoardPayloadsSnapshot()]

    def flushPendingSaves(self, timeout_ms=5000):
        deadline = time.time() + max(0.0, float(timeout_ms or 0) / 1000.0)
        while True:
            result = self.processSaveResults() or {}
            if result.get("failed"):
                return False
            self.startSave(force=True)
            remaining_ms = int(max(0.0, deadline - time.time()) * 1000)
            if remaining_ms <= 0:
                return False
            if not self.save_coordinator.flush(timeout_ms=remaining_ms):
                return False
            result = self.processSaveResults() or {}
            if result.get("failed"):
                return False
            if not self.bui_man.hasDirtyBoards() and not self.save_coordinator.is_busy():
                return True
            if time.time() >= deadline:
                return False

    def stopTimers(self):
        for timer_name in (
            "auto_save_timer",
            "search_timer",
            "save_result_timer",
            "undo_banner_timer",
            "board_order_timer",
            "load_board_timer",
            "hydrate_board_timer",
            "idle_hydration_quiet_timer",
        ):
            timer = getattr(self, timer_name, None)
            if timer and timer.isActive():
                timer.stop()

    def shutdownForClose(self, timeout_ms=5000):
        self.log.info(
            "Panel shutdown start",
            extra={
                "event": "app.shutdown",
                "category": self.category_name,
                "path": self.directory,
                "result": "start",
            },
        )
        self._is_shutting_down = True
        self.removeKeyboardNavigationEventFilter()
        self.cancelHintOverlay()
        self.stopTimers()
        for board in list(getattr(self.bui_man, "boards", [])):
            if hasattr(board, "prepareForShutdown"):
                board.prepareForShutdown()
        self._cancelPreviewPreparation(timeout_ms=timeout_ms)
        flushed = self.flushPendingSaves(timeout_ms=timeout_ms)
        if not flushed:
            self.setSaveStatus("Save flush timeout", failed=True, show_retry=True)
            self.log.error(
                "Save flush timeout during shutdown",
                extra={
                    "event": "save.flush.timeout",
                    "category": self.category_name,
                    "path": self.directory,
                    "result": "timeout",
                },
            )
        self.save_coordinator.shutdown(timeout_ms=timeout_ms)
        if self.lock_handle is not None:
            release_category_lock(self.lock_handle, logger=self.log)
            self.lock_handle = None
        self.log.info(
            "Panel shutdown complete",
            extra={
                "event": "app.shutdown",
                "category": self.category_name,
                "path": self.directory,
                "result": "ok" if flushed else "partial",
            },
        )
        return flushed

    def closeEvent(self, event):
        if not self._is_shutting_down:
            self.shutdownForClose(timeout_ms=5000)
        return super().closeEvent(event)

    def _detachBoardsForDeletion(self):
        if getattr(self, "_boards_detached_for_delete", False):
            return
        self._boards_detached_for_delete = True
        boards = list(getattr(self.bui_man, "boards", []) or [])
        for board in boards:
            if board is None:
                continue
            if hasattr(board, "prepareForShutdown"):
                board.prepareForShutdown()
            try:
                self.layout.removeWidget(board)
            except Exception:
                pass
            try:
                board.setParent(None)
            except Exception:
                pass
            try:
                board.deleteLater()
            except Exception:
                pass
        if hasattr(self.bui_man, "boards"):
            self.bui_man.boards = []

    def deleteLater(self):
        if not self._is_shutting_down:
            self.shutdownForClose(timeout_ms=5000)
        self._detachBoardsForDeletion()
        super().deleteLater()
