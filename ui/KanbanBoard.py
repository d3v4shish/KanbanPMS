import os
import time

from PyQt5 import sip

# import ctypes
# ctypes.windll.shcore.SetProcessDpiAwareness(2)

# from PyQt5.QtCore import Qt, QCoreApplication
# QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
# QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)


from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QHBoxLayout,
    QSizePolicy, QToolButton, QMenu, QAction, QScrollArea, QLabel
)
from PyQt5.QtCore import Qt, QDate, QEvent, QTimer, QSize
from PyQt5.QtGui import QFont

from .KanbanTask import *
from .KanbanColumn import *
from .const import *
from .CustomWidget import *
from .utils import *
from common.common import (
    ARCHIVED_CATEGORY_NAME,
    SCHEMA_VERSION,
    defaultColumnTypeCatalog,
    generateBoardStorageId,
    getResolvedColumnTypeEntry,
    mergeColumnTypeCatalogs,
    migrate_board_payload,
    normalizeColumnTypeCatalog,
    normalizeColumnTypeCatalogOverrides,
    normalizeColumnTypeId,
    normalizeTaskData,
    taskMatchesQuery,
    taskIsArchived,
)


def _qtObjectDeleted(obj):
    if obj is None:
        return True
    try:
        return sip.isdeleted(obj)
    except Exception:
        return False


class KanbanBoardButton(QPushButton):
    def __init__(self, text="", tooltip="", parent=None, role="default", icon_name=None):
        super().__init__(parent=parent, text=text)
        self.setText(text)
        self.setToolTip(tooltip)
        self.setContentsMargins(0, 0, 0, 0)
        initName(self, "kanban-board-button")
        self.setProperty("toolbarRole", role)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.icon_name = icon_name
        self.menu_scale = DEFAULT_MENU_SCALE
        self.applyMenuScale(DEFAULT_MENU_SCALE)

    def setAppIcon(self, icon_name):
        self.icon_name = icon_name
        self.applyMenuScale(self.menu_scale)

    def applyMenuScale(self, scale):
        self.menu_scale = clampMenuScale(scale)
        metrics = getMenuMetrics(scale)
        width = metrics["board_button_size"]
        height = max(22, width - 2)
        self.setFixedSize(width, height)
        icon_size = max(12, int(round(width * 0.55)))
        if self.icon_name:
            applyIcon(
                self,
                self.icon_name,
                icon_size,
                color=getIconTint(role=self.property("toolbarRole") or "default"),
            )
        self.setStyleSheet(getBoardButtonStyle(scale, self.property("toolbarRole") or "default"))


class KanbanBoardMenuButton(QToolButton):
    def __init__(self, parent=None):
        super().__init__(parent=parent)
        initName(self, "kanban-board-menu-button")
        self.setText("")
        self.setToolTip("More Actions")
        self.setCursor(Qt.PointingHandCursor)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.icon_name = "more_horiz"
        self.applyMenuScale(DEFAULT_MENU_SCALE)

    def applyMenuScale(self, scale):
        metrics = getMenuMetrics(scale)
        width = metrics["board_button_size"]
        height = max(22, width - 2)
        self.setFixedSize(width, height)
        applyIcon(self, self.icon_name, max(12, int(round(width * 0.5))), color=getIconTint())
        self.setStyleSheet(getBoardMenuButtonStyle(scale))


class KanbanBoardTitleBar(QWidget):
    def __init__(self, parent, title):
        super().__init__(parent)
        setWidgetName(self, NAME_BOARDTITLEBAR)
        self.title = title
        self._compact_layout = False
        self.initUi()
        self.initHandler()

    def initUi(self):
        self.layout = QHBoxLayout()
        self.layout.setAlignment(Qt.AlignVCenter)
        self.setLayout(self.layout)
        self.setProperty("keyboardSelected", False)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.btn_toggle_visibility = KanbanBoardButton(
            text="",
            tooltip="Collapse/Expand This Board",
            role="accent",
            icon_name="expand_more",
        )
        self.title_edit = Title(self, text=self.title, name="board")
        self.title_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title_edit.setMinimumWidth(0)
        self.title_edit.getViewer().setToolTip("Click to collapse or expand. Double-click to rename this board.")
        self.title_edit.getEditor().setToolTip("Rename board. Press Enter or click away to save.")

        self.btn_move_up = KanbanBoardButton(text="", tooltip="Move Board Up", icon_name="move_up")
        self.btn_move_down = KanbanBoardButton(text="", tooltip="Move Board Down", icon_name="move_down")
        self.btn_add_column = KanbanBoardButton(
            text="",
            tooltip="Add New Column",
            role="accent",
            icon_name="add",
        )
        self.btn_delete = KanbanBoardButton(
            text="",
            tooltip="Delete This Board",
            role="danger",
            icon_name="delete",
        )
        self.summary_total = QLabel("Total 0")
        self.summary_done = QLabel("Done 0")
        self.summary_blocked = QLabel("Blocked 0")
        self.summary_widgets = [
            self.summary_total,
            self.summary_done,
            self.summary_blocked,
        ]
        self.summary_layout = QHBoxLayout()
        self.summary_layout.setAlignment(Qt.AlignVCenter)
        self.summary_layout.setContentsMargins(0, 0, 0, 0)
        self.summary_layout.setSpacing(3)
        for label in self.summary_widgets:
            label.setAlignment(Qt.AlignCenter)
            label.setProperty("summaryType", "board")
            self.summary_layout.addWidget(label)
        self.lbl_loading = QLabel("Loading...")
        self.lbl_loading.setVisible(False)
        self.lbl_loading.setAlignment(Qt.AlignCenter)

        self.menu_button = KanbanBoardMenuButton(self)
        self.menu = QMenu(self)
        self.action_pin = QAction("Pin Board", self)
        self.action_move_up = QAction("Move Board Up", self)
        self.action_move_down = QAction("Move Board Down", self)
        self.action_duplicate = QAction("Duplicate Board", self)
        self.action_column_types = QAction("Column Types...", self)
        self.action_move_category = QAction("Move To Category...", self)
        self.action_archive = QAction("Archive Board", self)
        self.action_restore = QAction("Restore Board", self)
        self.action_export = QAction("Export Board...", self)
        self.action_save_template = QAction("Save As Template", self)
        self.action_delete = QAction("Delete Board", self)
        self.menu.addAction(self.action_pin)
        self.menu.addAction(self.action_move_up)
        self.menu.addAction(self.action_move_down)
        self.menu.addSeparator()
        self.menu.addAction(self.action_duplicate)
        self.menu.addAction(self.action_column_types)
        self.menu.addAction(self.action_move_category)
        self.menu.addAction(self.action_archive)
        self.menu.addAction(self.action_restore)
        self.menu.addSeparator()
        self.menu.addAction(self.action_export)
        self.menu.addAction(self.action_save_template)
        self.menu.addSeparator()
        self.menu.addAction(self.action_delete)
        self.menu_button.setMenu(self.menu)

        self.button_layout = QHBoxLayout()
        self.button_layout.setAlignment(Qt.AlignVCenter)
        self.button_layout.setContentsMargins(0, 0, 0, 0)
        self.button_layout.setSpacing(4)
        self.button_layout.addWidget(self.btn_move_up, alignment=Qt.AlignVCenter)
        self.button_layout.addWidget(self.btn_move_down, alignment=Qt.AlignVCenter)
        self.button_layout.addWidget(self.btn_add_column, alignment=Qt.AlignVCenter)
        self.button_layout.addWidget(self.menu_button, alignment=Qt.AlignVCenter)

        self.layout.addWidget(self.btn_toggle_visibility, alignment=Qt.AlignVCenter)
        self.layout.addWidget(self.title_edit, 1, Qt.AlignVCenter)
        self.layout.addSpacing(4)
        self.layout.addLayout(self.summary_layout)
        self.layout.addWidget(self.lbl_loading, alignment=Qt.AlignVCenter)
        self.layout.addSpacing(4)
        self.layout.addLayout(self.button_layout)
        self.setCollapsed(False)
        self.setHydrationState("loaded")
        self.applyMenuScale(DEFAULT_MENU_SCALE)

    def initHandler(self):
        self.title_edit.titleChanged.connect(self.titleChangedHandler)

    def wgtMoveBoardUpButton(self):
        return self.btn_move_up

    def wgtMoveBoardDownButton(self):
        return self.btn_move_down

    def wgtAddColumnButton(self):
        return self.btn_add_column

    def wgtDeleteColumnButton(self):
        return self.btn_delete

    def wgtToggleCollapseButton(self):
        return self.btn_toggle_visibility

    def visibilityHandler(self, handler):
        self.btn_toggle_visibility.clicked.connect(handler)
        self.title_edit.getViewer().clicked.connect(handler)

    def setCollapsed(self, collapsed):
        self.setProperty("collapsed", collapsed)
        self.btn_toggle_visibility.setAppIcon("chevron_right" if collapsed else "expand_more")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def applyMenuScale(self, scale):
        metrics = getMenuMetrics(scale)
        self.layout.setContentsMargins(
            metrics["board_header_padding_x"],
            metrics["board_header_padding_y"],
            metrics["board_header_padding_x"],
            metrics["board_header_padding_y"],
        )
        self.layout.setSpacing(metrics["board_header_spacing"])
        self.setStyleSheet(getBoardHeaderStyle())
        title_height = max(metrics["board_button_size"], metrics["board_title_font"] + 8)
        for widget in (self.title_edit, self.title_edit.getViewer(), self.title_edit.getEditor()):
            widget.setMinimumHeight(title_height)
            widget.setMaximumHeight(title_height)
        self.title_edit.setStyleSheet(getBoardTitleStyle(scale))
        self.applyBoardTitleTypography(scale)
        self.summary_layout.setSpacing(max(4, int(round(5 * clampMenuScale(scale)))))
        self.summary_total.setStyleSheet(getSummaryChipStyle(scale, "total"))
        self.summary_done.setStyleSheet(getSummaryChipStyle(scale, "done"))
        self.summary_blocked.setStyleSheet(getSummaryChipStyle(scale, "blocked"))
        self.lbl_loading.setStyleSheet(
            f"color: {UI_COLORS['text_secondary']}; font-size: {max(10, metrics['toolbar_font'] - 1)}px; font-weight: 600;"
        )
        self.btn_toggle_visibility.applyMenuScale(scale)
        self.btn_move_up.applyMenuScale(scale)
        self.btn_move_down.applyMenuScale(scale)
        self.btn_add_column.applyMenuScale(scale)
        self.btn_delete.applyMenuScale(scale)
        self.menu_button.applyMenuScale(scale)
        self.button_layout.setSpacing(max(4, int(round(4 * clampMenuScale(scale)))))
        self.menu.setStyleSheet(getPopupMenuStyle(scale))

    def setCompactLayout(self, compact):
        self._compact_layout = bool(compact)
        self.btn_move_up.setVisible(not self._compact_layout)
        self.btn_move_down.setVisible(not self._compact_layout)
        self.title_edit.setMinimumWidth(0)
        self.layout.activate()
        self.updateGeometry()

    def applyBoardTitleTypography(self, scale):
        metrics = getMenuMetrics(scale)
        scale = clampMenuScale(scale)
        title_height = max(
            metrics["board_title_min_height"],
            metrics["board_button_size"] + 6,
            metrics["board_title_font"] + 8,
        )
        horizontal_padding = max(8, int(round(9 * scale)))
        self.title_edit.setContentsMargins(0, 0, 0, 0)
        self.title_edit.setMinimumHeight(title_height)
        self.title_edit.setMaximumHeight(title_height)
        for widget in (self.title_edit.getViewer(), self.title_edit.getEditor()):
            widget.setMinimumHeight(title_height)
            widget.setMaximumHeight(title_height)
            font = widget.font()
            font.setLetterSpacing(QFont.AbsoluteSpacing, max(0.1, min(0.25, 0.25 * scale)))
            widget.setFont(font)
            widget.setContentsMargins(horizontal_padding, 0, horizontal_padding, 0)
        editor = self.title_edit.getEditor()
        if hasattr(editor, "setTextMargins"):
            editor.setTextMargins(horizontal_padding, 0, horizontal_padding, 0)

    def setSummary(self, total, done, blocked):
        self.summary_total.setText(f"Total {total}")
        self.summary_done.setText(f"Done {done}")
        self.summary_blocked.setText(f"Blocked {blocked}")

    def setHydrationState(self, state):
        normalized = str(state or "loaded").strip().lower()
        show_summary = normalized in {"loaded", "preview"}
        show_loading = normalized == "loading"
        for label in self.summary_widgets:
            label.setVisible(show_summary)
        self.lbl_loading.setVisible(show_loading)

    def addColumnHandler(self, handler):
        self.btn_add_column.clicked.connect(handler)

    def deleteBoardHandler(self, handler):
        self.btn_delete.clicked.connect(handler)
        self.action_delete.triggered.connect(handler)

    def duplicateBoardHandler(self, handler):
        self.action_duplicate.triggered.connect(handler)

    def columnTypesHandler(self, handler):
        self.action_column_types.triggered.connect(handler)

    def pinBoardHandler(self, handler):
        self.action_pin.triggered.connect(handler)

    def moveCategoryHandler(self, handler):
        self.action_move_category.triggered.connect(handler)

    def archiveBoardHandler(self, handler):
        self.action_archive.triggered.connect(handler)

    def restoreBoardHandler(self, handler):
        self.action_restore.triggered.connect(handler)

    def exportBoardHandler(self, handler):
        self.action_export.triggered.connect(handler)

    def saveTemplateHandler(self, handler):
        self.action_save_template.triggered.connect(handler)

    def titleChangedHandler(self, string):
        if self.parent():
            try:
                self.parent().setTitle(string)
            except Exception as exc:
                self.title_edit.setText(self.parent().title)
                errorBox("Invalid Board Title", str(exc))

    def moveUpHandler(self, handler):
        self.btn_move_up.clicked.connect(handler)
        self.action_move_up.triggered.connect(handler)

    def moveDownHandler(self, handler):
        self.btn_move_down.clicked.connect(handler)
        self.action_move_down.triggered.connect(handler)

    def setArchiveState(self, archived):
        is_archived = bool(archived)
        self.action_archive.setEnabled(not is_archived)
        self.action_restore.setEnabled(is_archived)

    def setPinnedState(self, pinned):
        is_pinned = bool(pinned)
        self.setProperty("pinned", is_pinned)
        self.action_pin.setText("Unpin Board" if is_pinned else "Pin Board")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def setManualOrderingState(self, enabled, can_move_up=True, can_move_down=True, reason=""):
        manual_enabled = bool(enabled)
        move_up_enabled = manual_enabled and bool(can_move_up)
        move_down_enabled = manual_enabled and bool(can_move_down)
        self.btn_move_up.setEnabled(move_up_enabled)
        self.btn_move_down.setEnabled(move_down_enabled)
        if not manual_enabled:
            tooltip = reason or "Board order is controlled by the active sort mode."
            self.btn_move_up.setToolTip(tooltip)
            self.btn_move_down.setToolTip(tooltip)
            return
        self.btn_move_up.setToolTip("Move Board Up" if move_up_enabled else "Already at top of this pin group")
        self.btn_move_down.setToolTip("Move Board Down" if move_down_enabled else "Already at bottom of this pin group")

    def setReadOnlyState(self, read_only):
        read_only = bool(read_only)
        self.title_edit.setEditingEnabled(not read_only)
        self.btn_add_column.setEnabled(not read_only)
        self.btn_delete.setEnabled(not read_only)
        self.btn_move_up.setEnabled(not read_only)
        self.btn_move_down.setEnabled(not read_only)
        for action in (
            self.action_pin,
            self.action_move_up,
            self.action_move_down,
            self.action_duplicate,
            self.action_column_types,
            self.action_move_category,
            self.action_archive,
            self.action_restore,
            self.action_save_template,
            self.action_delete,
        ):
            action.setEnabled(not read_only)


class CollapsibleKanbanBoard(QWidget):
    HYDRATION_UNLOADED = "unloaded"
    HYDRATION_WARMING = "warming"
    HYDRATION_PREVIEW = "preview"
    HYDRATION_LOADING = "loading"
    HYDRATION_LOADED = "loaded"

    def __init__(
        self,
        title,
        parent,
        app,
        remove_callback=None,
        index_in_parent_layout=0,
        saver=None,
        column_data=None,
        board_id=None,
        move_down_callback=None,
        move_up_callback=None,
        duplicate_callback=None,
        pin_callback=None,
        move_category_callback=None,
        archive_callback=None,
        restore_callback=None,
        export_callback=None,
        save_template_callback=None,
        archived=False,
        archived_at="",
        archived_from_category="",
        pinned=False,
        column_type_catalog=None,
        column_type_catalog_overrides=None,
        board_payload=None,
        lazy_hydration=False,
        start_collapsed=False,
    ):
        super().__init__(parent)
        root_layout = QVBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 8)
        root_layout.setSpacing(6)
        self.setLayout(root_layout)
        self.setProperty("boardShell", True)
        self.setProperty("keyboardSelected", False)
        initial_payload = None
        if board_payload is not None:
            initial_payload = migrate_board_payload(board_payload, fallback_board_id=board_id)
            title = str(title or initial_payload.get("board_name") or "").strip() or title
        self.setObjectName(f"board-{title}")
        self.title = title
        self.board_id = str(
            (initial_payload or {}).get("board_id")
            or board_id
            or generateBoardStorageId()
        ).strip()
        self.archived = bool(archived)
        self.archived_at = str(archived_at or "").strip() if self.archived else ""
        self.archived_from_category = str(archived_from_category or "").strip() if self.archived else ""
        self.pinned = bool(pinned)
        self.app = app
        self.log = app.getLogger()
        self._hydration_state = self.HYDRATION_LOADED
        self._lazy_hydration_enabled = bool(lazy_hydration and initial_payload is not None)
        self._start_collapsed = bool(start_collapsed or self._lazy_hydration_enabled)
        self._board_payload = dict(initial_payload) if isinstance(initial_payload, dict) else None
        self._prepared_task_views = None
        self._hydration_column_cursor = 0
        self._hydration_task_cursor = 0
        self._hydration_active_column_payload = None
        self._hydration_active_column_widget = None
        self._hydration_session_active = False
        self._hydration_session_mode = ""
        legacy_catalog = column_type_catalog if column_type_catalog is not None else None
        overrides_source = (
            column_type_catalog_overrides
            if column_type_catalog_overrides is not None
            else legacy_catalog
        )
        self.global_column_type_catalog = self._normalizeGlobalColumnTypeCatalog(
            self.app.getGlobalColumnTypeCatalog() if hasattr(self.app, "getGlobalColumnTypeCatalog") else None
        )
        self.column_type_catalog_overrides = normalizeColumnTypeCatalogOverrides(overrides_source)
        self.column_type_catalog = mergeColumnTypeCatalogs(
            self.global_column_type_catalog,
            self.column_type_catalog_overrides,
        )
        self.index_in_parent_layout = index_in_parent_layout
        self.display_index = index_in_parent_layout
        self.saver = saver
        self.force_save = False
        self.is_dirty = False
        self._dirty_revision = 0
        self._last_saved_revision = 0
        self._bulk_update_depth = 0
        self._layout_refresh_scheduled = False
        self._layout_refresh_pending = False
        self._is_disposed = False
        self._last_width_state = None
        self._last_height_state = None
        self._dirty_callback = None
        self._search_query = ""
        self._priority_filter = ""
        self._due_filter = ""
        self._last_filter_signature = None
        self._last_summary_signature = None
        self._summary_cache = {}
        self._task_metadata_cache = {}
        self._resolved_column_type_cache = {}
        self._search_forced_header_only = False
        self._user_collapsed = False
        self.show_archived = False
        self._compact_layout = False
        self._derived_state_refresh_pending = False
        self._derived_state_timer = QTimer(self)
        self._derived_state_timer.setSingleShot(True)
        self._derived_state_timer.timeout.connect(self.refreshDerivedState)

        self.initSaver()
        self.initTitleBar(
            f"{title}",
            remove_callback,
            move_down_callback,
            move_up_callback,
            duplicate_callback,
            pin_callback,
            move_category_callback,
            archive_callback,
            restore_callback,
            export_callback,
            save_template_callback,
        )
        self.initColumnsUi()
        if self._lazy_hydration_enabled:
            self._setHydrationState(self.HYDRATION_UNLOADED)
        else:
            if column_data is None and self._board_payload is not None:
                column_data = self._board_payload.get("columns", [])
            if column_data is None:
                self.loadDefaultCol()
                self.saveData()
            else:
                self.loadFromColumnData(column_data)
            self._setHydrationState(self.HYDRATION_LOADED)
        self.applyMenuScale(self.app.getMenuScale())
        if self._start_collapsed:
            self.hideColumns()
        self.refreshDerivedState()
        self.setStyleSheet(getBoardContainerStyle(self.app.getMenuScale()))

    def setKeyboardSelected(self, selected):
        selected = bool(selected)
        if bool(self.property("keyboardSelected")) == selected:
            return
        self.setProperty("keyboardSelected", selected)
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.setProperty("keyboardSelected", selected)
            self.title_bar.style().unpolish(self.title_bar)
            self.title_bar.style().polish(self.title_bar)
            self.title_bar.update()

    def setTitle(self, title):
        if not self.ensureWritableForInteraction("board rename"):
            if hasattr(self, "title_bar"):
                self.title_bar.title_edit.setText(self.title)
            return False
        title = str(title).strip()
        if not title:
            raise ValueError("Board title cannot be empty.")
        parent_app = self._getOwningPanel()
        if (
            parent_app
            and hasattr(parent_app, "bui_man")
            and not parent_app.bui_man.isTitleAvailable(title, exclude_board=self)
        ):
            raise ValueError(f'Board "{title}" already exists.')
        if title == self.title:
            return
        old_title = self.title
        self.title = title
        self.initSaver()
        self.setObjectName(f"board-{self.title}")
        self._updateStoredPayloadMetadata()
        if parent_app and hasattr(parent_app, "bui_man"):
            parent_app.bui_man.noteBoardTitleChanged(old_title, self.title)
        self.markDirty()
        self.refreshDerivedState()
        return True

    def initSaver(self):
        if self.saver:
            self.saver.setBoardName(self.title, self.index_in_parent_layout, board_id=self.board_id)
        self._updateStoredPayloadMetadata()

    def setForceSave(self):
        self.force_save = True
        self.markDirty()

    def resetForceSave(self):
        self.force_save = False

    def setDirtyCallback(self, callback):
        self._dirty_callback = callback

    def markDirty(self):
        self.is_dirty = True
        self._dirty_revision += 1
        self._invalidateDerivedCaches()
        if self._dirty_callback:
            self._dirty_callback(self)

    def clearDirty(self):
        self.is_dirty = False

    def dirtyRevision(self):
        return int(self._dirty_revision)

    def clearSavedRevision(self, revision):
        try:
            saved_revision = int(revision)
        except (TypeError, ValueError):
            saved_revision = self._dirty_revision
        if self._dirty_revision > saved_revision:
            return False
        self._last_saved_revision = max(self._last_saved_revision, saved_revision)
        self.resetNeedsSavingFlagForThisBoard()
        return True

    def _invalidateDerivedCaches(self):
        self._summary_cache = {}
        self._task_metadata_cache = {}
        self._resolved_column_type_cache = {}
        self._last_filter_signature = None

    def _getOwningPanel(self):
        parent = self.parentWidget()
        while parent is not None:
            if hasattr(parent, "bui_man") and hasattr(parent, "scheduleBoardOrderingRefresh"):
                return parent
            parent = parent.parentWidget()
        return None

    def ensureWritableForInteraction(self, action_name="board change"):
        panel = self._getOwningPanel()
        if panel and hasattr(panel, "ensureWritable"):
            return bool(panel.ensureWritable(action_name))
        return True

    def applyReadOnlyState(self, read_only=None):
        if read_only is None:
            panel = self._getOwningPanel()
            read_only = bool(getattr(panel, "read_only_mode", False))
        if hasattr(self, "title_bar"):
            self.title_bar.setReadOnlyState(read_only)
        for column in self.getColumnsWidgets():
            if hasattr(column, "applyReadOnlyState"):
                column.applyReadOnlyState(read_only)

    def _setHydrationState(self, state):
        normalized = str(state or self.HYDRATION_LOADED).strip().lower()
        if normalized not in {
            self.HYDRATION_UNLOADED,
            self.HYDRATION_WARMING,
            self.HYDRATION_PREVIEW,
            self.HYDRATION_LOADING,
            self.HYDRATION_LOADED,
        }:
            normalized = self.HYDRATION_LOADED
        self._hydration_state = normalized
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.setHydrationState(normalized)

    def isHydrated(self):
        return self._hydration_state == self.HYDRATION_LOADED

    def isHydrationLoading(self):
        return self._hydration_state == self.HYDRATION_LOADING

    def isHydrationWarming(self):
        return self._hydration_state == self.HYDRATION_WARMING

    def isPreviewReady(self):
        return self._hydration_state == self.HYDRATION_PREVIEW

    def isHydrationPending(self):
        return self._hydration_state == self.HYDRATION_UNLOADED

    def _resetHydrationCursor(self):
        self._hydration_column_cursor = 0
        self._hydration_task_cursor = 0
        self._hydration_active_column_payload = None
        self._hydration_active_column_widget = None

    def _storedColumnsData(self):
        payload = self._board_payload if isinstance(self._board_payload, dict) else {}
        columns = payload.get("columns", [])
        return list(columns) if isinstance(columns, list) else []

    def _preparedColumnsData(self):
        return list(self._prepared_task_views or [])

    def hasPreparedTaskViews(self):
        return bool(self._prepared_task_views)

    def setPreparedTaskViews(self, prepared_columns):
        self._prepared_task_views = list(prepared_columns or [])
        self._last_filter_signature = None
        if self._hydration_state == self.HYDRATION_UNLOADED and self._prepared_task_views:
            self._setHydrationState(self.HYDRATION_WARMING)

    def clearPreparedTaskViews(self):
        self._prepared_task_views = None
        self._last_filter_signature = None

    def hasPreviewContent(self):
        for column in self.getColumnsWidgets():
            if hasattr(column, "hasPreviewTasks") and column.hasPreviewTasks():
                return True
        return False

    def _closeActiveHydrationColumn(self):
        if self._hydration_active_column_widget and hasattr(self._hydration_active_column_widget, "endTaskBatchUpdate"):
            self._hydration_active_column_widget.endTaskBatchUpdate()
        self._hydration_active_column_payload = None
        self._hydration_active_column_widget = None

    def _finishHydrationSession(self):
        self._closeActiveHydrationColumn()
        self._resetHydrationCursor()
        if self._hydration_session_active:
            self._hydration_session_active = False
            self._hydration_session_mode = ""
            self.endBulkUpdate()

    def _resolveHydrationSessionMode(self, mode):
        normalized_mode = str(mode or self.HYDRATION_LOADING).strip().lower()
        if normalized_mode == self.HYDRATION_LOADING:
            return "full"
        if self._hydration_session_active and self._hydration_session_mode in {"preview", "full"}:
            return self._hydration_session_mode
        if self.hasPreparedTaskViews():
            return "preview"
        return ""

    def _hydrationColumns(self):
        if self._hydration_session_mode == "preview":
            return self._preparedColumnsData()
        return self._storedColumnsData()

    def _updateStoredPayloadMetadata(self):
        if not isinstance(self._board_payload, dict):
            return
        self._board_payload["schema_version"] = SCHEMA_VERSION
        self._board_payload["index"] = self.index_in_parent_layout
        self._board_payload["board_id"] = self.board_id
        self._board_payload["board_name"] = self.title
        self._board_payload["archived"] = self.archived
        self._board_payload["archived_at"] = self.archived_at if self.archived else ""
        self._board_payload["archived_from_category"] = self.archived_from_category if self.archived else ""
        self._board_payload["pinned"] = self.pinned
        self._board_payload["column_type_catalog_overrides"] = self.getColumnTypeCatalogOverrides()

    def _buildBoardPayload(self, columns):
        return {
            "schema_version": SCHEMA_VERSION,
            "index": self.index_in_parent_layout,
            "board_id": self.board_id,
            "board_name": self.title,
            "archived": self.archived,
            "archived_at": self.archived_at if self.archived else "",
            "archived_from_category": self.archived_from_category if self.archived else "",
            "pinned": self.pinned,
            "column_type_catalog_overrides": self.getColumnTypeCatalogOverrides(),
            "columns": list(columns or []),
        }

    def requestHydration(self, reason="board load", explicit=True):
        panel = self._getOwningPanel()
        if panel and hasattr(panel, "requestBoardHydration"):
            return bool(panel.requestBoardHydration(self, explicit=explicit, reason=reason))
        return False

    def ensureHydratedForInteraction(self, action_name="board interaction"):
        if self.isHydrated():
            return True
        if self.isHydrationLoading():
            return False
        self.requestHydration(reason=action_name, explicit=True)
        return False

    def beginHydration(self, mode="loading"):
        if self.isHydrated():
            return False
        normalized_mode = str(mode or self.HYDRATION_LOADING).strip().lower()
        if normalized_mode not in {self.HYDRATION_WARMING, self.HYDRATION_LOADING}:
            normalized_mode = self.HYDRATION_LOADING
        if self._board_payload is None and not self.hasPreparedTaskViews():
            self.finishHydration()
            return False
        session_mode = self._resolveHydrationSessionMode(normalized_mode)
        if not session_mode:
            return False
        if self._hydration_session_mode != session_mode:
            if self._hydration_session_active:
                self._finishHydrationSession()
            self._resetHydrationCursor()
            self._hydration_session_active = True
            self._hydration_session_mode = session_mode
            self.beginBulkUpdate()
        elif not self._hydration_session_active:
            self._resetHydrationCursor()
            self._hydration_session_active = True
            self._hydration_session_mode = session_mode
            self.beginBulkUpdate()
        if normalized_mode == self.HYDRATION_LOADING or self.isHydrationLoading():
            self._setHydrationState(self.HYDRATION_LOADING)
        else:
            self._setHydrationState(self.HYDRATION_WARMING)
        return True

    def hydrateFromPayload(self):
        if not self.beginHydration(self.HYDRATION_LOADING):
            return self.isHydrated()
        while not self.hydrateStep(max_columns=1, max_tasks=25):
            pass
        return True

    def hydrateStep(self, max_columns=1, max_tasks=10, max_duration_ms=None):
        if self.isHydrated():
            return True
        if self._board_payload is None and not self.hasPreparedTaskViews():
            self.finishHydration()
            return True
        if not self._hydration_session_active:
            self.beginHydration(
                self.HYDRATION_LOADING if self.isHydrationLoading() else self.HYDRATION_WARMING
            )
        columns_data = self._hydrationColumns()
        if not columns_data:
            if self._hydration_session_mode == "preview":
                self.finishPreviewHydration()
            else:
                self.finishHydration()
            return True
        remaining_column_budget = max(1, int(max_columns or 1))
        remaining_task_budget = max(1, int(max_tasks or 1))
        deadline = None
        try:
            duration_limit_ms = float(max_duration_ms or 0)
        except (TypeError, ValueError):
            duration_limit_ms = 0.0
        if duration_limit_ms > 0:
            deadline = time.perf_counter() + (duration_limit_ms / 1000.0)
        while self._hydration_column_cursor < len(columns_data):
            if self._hydration_active_column_widget is None:
                if remaining_column_budget <= 0:
                    break
                if deadline is not None and time.perf_counter() >= deadline:
                    break
                column_data = columns_data[self._hydration_column_cursor]
                self._hydration_active_column_payload = column_data if isinstance(column_data, dict) else {}
                if self._hydration_column_cursor < len(self.columns):
                    self._hydration_active_column_widget = self.columns[self._hydration_column_cursor]
                else:
                    self._hydration_active_column_widget = self._createColumnWidget(
                        title=self._hydration_active_column_payload.get("column_name", ""),
                        tasks=None,
                        column_id=self._hydration_active_column_payload.get("column_id"),
                        column_position=self._hydration_active_column_payload.get("position"),
                        accent_color=self._hydration_active_column_payload.get("accent_color", ""),
                        column_type=self._hydration_active_column_payload.get("column_type", ""),
                    )
                if hasattr(self._hydration_active_column_widget, "beginTaskBatchUpdate"):
                    self._hydration_active_column_widget.beginTaskBatchUpdate()
                self._hydration_task_cursor = 0
                remaining_column_budget -= 1
            if self._hydration_session_mode == "preview":
                tasks = self._hydration_active_column_payload.get("prepared_tasks", [])
            else:
                prepared_column = None
                if self.hasPreparedTaskViews() and self._hydration_column_cursor < len(self._preparedColumnsData()):
                    prepared_column = self._preparedColumnsData()[self._hydration_column_cursor]
                tasks = (
                    prepared_column.get("prepared_tasks", [])
                    if isinstance(prepared_column, dict)
                    else self._hydration_active_column_payload.get("tasks", [])
                )
            if not isinstance(tasks, list):
                tasks = []
            while self._hydration_task_cursor < len(tasks) and remaining_task_budget > 0:
                if deadline is not None and time.perf_counter() >= deadline:
                    break
                current_task = tasks[self._hydration_task_cursor]
                if self._hydration_session_mode == "preview":
                    self._hydration_active_column_widget.insertPreviewTaskAt(
                        current_task,
                        index=self._hydration_task_cursor,
                    )
                else:
                    task_widgets = self._hydration_active_column_widget.getTasksWidgets()
                    if self._hydration_task_cursor < len(task_widgets) and isinstance(
                        task_widgets[self._hydration_task_cursor],
                        TaskPreviewWidget,
                    ):
                        self._hydration_active_column_widget.replacePreviewTaskAt(
                            self._hydration_task_cursor,
                            current_task,
                        )
                    else:
                        task_payload = (
                            current_task.task_data
                            if hasattr(current_task, "task_data")
                            else current_task
                        )
                        self._hydration_active_column_widget.insertTaskAt(
                            task_payload,
                            index=self._hydration_task_cursor,
                            emit_signal=False,
                            prepared_view=current_task if isinstance(current_task, PreparedTaskView) else None,
                        )
                self._hydration_task_cursor += 1
                remaining_task_budget -= 1
                if deadline is not None and time.perf_counter() >= deadline:
                    break
            if self._hydration_task_cursor < len(tasks):
                break
            self._closeActiveHydrationColumn()
            self._hydration_column_cursor += 1
            self._hydration_task_cursor = 0
            if remaining_column_budget <= 0:
                break
            if deadline is not None and time.perf_counter() >= deadline:
                break
        completed = self._hydration_column_cursor >= len(columns_data) and self._hydration_active_column_widget is None
        if completed:
            if self._hydration_session_mode == "preview":
                self.finishPreviewHydration()
            else:
                self.finishHydration()
        return completed

    def finishPreviewHydration(self):
        self._setHydrationState(self.HYDRATION_PREVIEW)
        self._finishHydrationSession()
        self._last_filter_signature = None
        self.scheduleDerivedStateRefresh(delay_ms=0)
        return True

    def finishHydration(self):
        if self.isHydrated():
            return True
        self._setHydrationState(self.HYDRATION_LOADED)
        self.clearPreparedTaskViews()
        self._finishHydrationSession()
        self._last_filter_signature = None
        self.scheduleDerivedStateRefresh(delay_ms=0)
        return True

    def _normalizeGlobalColumnTypeCatalog(self, catalog):
        if catalog is None:
            catalog = defaultColumnTypeCatalog()
        return normalizeColumnTypeCatalog(catalog, require_defaults=True)

    def _applyResolvedColumnTypeCatalogs(self, global_catalog, local_overrides, emit_signal=True):
        normalized_global = self._normalizeGlobalColumnTypeCatalog(global_catalog)
        normalized_overrides = normalizeColumnTypeCatalogOverrides(local_overrides)
        resolved_catalog = mergeColumnTypeCatalogs(normalized_global, normalized_overrides)
        if (
            normalized_global == self.global_column_type_catalog
            and normalized_overrides == self.column_type_catalog_overrides
            and resolved_catalog == self.column_type_catalog
        ):
            return
        self.global_column_type_catalog = normalized_global
        self.column_type_catalog_overrides = normalized_overrides
        self.column_type_catalog = resolved_catalog
        self._invalidateDerivedCaches()
        self.refreshColumnTypePresentation()
        self.refreshDerivedState()
        if emit_signal:
            self.markDirty()

    def getGlobalColumnTypeCatalog(self):
        return normalizeColumnTypeCatalog(self.global_column_type_catalog, require_defaults=True)

    def getColumnTypeCatalog(self):
        return normalizeColumnTypeCatalog(self.column_type_catalog, require_defaults=True)

    def getColumnTypeCatalogOverrides(self):
        return normalizeColumnTypeCatalogOverrides(self.column_type_catalog_overrides)

    def setColumnTypeCatalogOverrides(self, column_type_catalog_overrides, emit_signal=True):
        self._applyResolvedColumnTypeCatalogs(
            self.global_column_type_catalog,
            column_type_catalog_overrides,
            emit_signal=emit_signal,
        )

    def setGlobalColumnTypeCatalog(self, column_type_catalog, emit_signal=False):
        self._applyResolvedColumnTypeCatalogs(
            column_type_catalog,
            self.column_type_catalog_overrides,
            emit_signal=emit_signal,
        )

    def getResolvedColumnTypeEntry(self, column):
        if hasattr(column, "title"):
            title = column.title
            explicit_type = column.getColumnType() if hasattr(column, "getColumnType") else ""
        else:
            title = str(column or "")
            explicit_type = ""
        key = (str(title), str(explicit_type))
        cached = self._resolved_column_type_cache.get(key)
        if cached is not None:
            return cached
        resolved = getResolvedColumnTypeEntry(title, explicit_type, self.column_type_catalog)
        self._resolved_column_type_cache[key] = resolved
        return resolved

    def refreshColumnTypePresentation(self):
        for column in getattr(self, "columns", []):
            column.refreshColumnFrameStyle()
            for task in column.getTasksWidgets():
                if hasattr(task, "applyCardVisualState"):
                    task.applyCardVisualState(force=True)

    def _summaryCacheKey(self):
        return (
            bool(self.isHydrated()),
            int(self._dirty_revision),
            bool(self.show_archived),
            str(self._hydration_state),
        )

    def _iterColumnPayloadsForSummary(self):
        if not self.isHydrated():
            for column in self._storedColumnsData():
                if isinstance(column, dict):
                    yield column
            return
        for column in self.getColumnsWidgets():
            yield {
                "column_name": getattr(column, "title", ""),
                "column_type": column.getColumnType() if hasattr(column, "getColumnType") else "",
                "tasks": [task.getData() for task in column.getTasksWidgets()],
            }

    def _getSummaryCounts(self):
        key = self._summaryCacheKey()
        cached = self._summary_cache.get(key)
        if cached is not None:
            return cached
        counts = {
            "total": 0,
            "by_type": {},
            "by_title": {},
        }
        for column in self._iterColumnPayloadsForSummary():
            column_title = str(column.get("column_name", "")).strip()
            resolved_type, _entry = getResolvedColumnTypeEntry(
                column_title,
                column.get("column_type", ""),
                self.getColumnTypeCatalog(),
            )
            task_count = 0
            for task in column.get("tasks", []):
                if self.show_archived or not taskIsArchived(task):
                    task_count += 1
            counts["total"] += task_count
            counts["by_type"][resolved_type] = counts["by_type"].get(resolved_type, 0) + task_count
            title_key = column_title.lower()
            counts["by_title"][title_key] = counts["by_title"].get(title_key, 0) + task_count
        self._summary_cache = {key: counts}
        return counts

    def _taskMetadataSignature(self, task_data):
        normalized = normalizeTaskData(task_data)
        return (
            str(normalized.get("text", "")),
            str(normalized.get("priority", "")),
            str(normalized.get("due", "")),
            bool(normalized.get("archived", False)),
            str(normalized.get("updated_at", "")),
            str(normalized.get("created_at", "")),
        )

    def _taskSearchMetadata(self, task_data):
        signature = self._taskMetadataSignature(task_data)
        cached = self._task_metadata_cache.get(signature)
        if cached is not None:
            return cached
        normalized = normalizeTaskData(task_data)
        due_text = str(normalized.get("due", "")).strip()
        parsed_due = self._parseDueDate(due_text)
        due_kind = self._getDueKind(parsed_due) if parsed_due.isValid() else ("none" if not due_text else "due")
        metadata = {
            "data": normalized,
            "search_index": buildTaskSearchIndex(normalized),
            "priority": str(normalized.get("priority", "")).strip().lower(),
            "due_kind": due_kind,
            "archived": bool(normalized.get("archived", False)),
        }
        self._task_metadata_cache[signature] = metadata
        return metadata

    def _taskMetadataMatchesFilters(self, metadata, query, priority_filter, due_filter):
        needle = str(query or "").strip().lower()
        if needle and needle not in metadata["search_index"]:
            return False
        priority = str(priority_filter or "").strip().lower()
        if priority and metadata["priority"] != priority:
            return False
        due = str(due_filter or "").strip().lower()
        if due:
            kind = metadata["due_kind"]
            if due == "none" and kind != "none":
                return False
            if due == "overdue" and kind != "due_overdue":
                return False
            if due == "today" and kind != "due_today":
                return False
            if due == "upcoming" and kind not in {"due", "due_upcoming", "due_soon"}:
                return False
        return self.show_archived or not metadata["archived"]

    def countTasksForType(self, type_id):
        target = str(type_id or "").strip().lower()
        if not target:
            return 0
        return self._getSummaryCounts()["by_type"].get(target, 0)

    def initTitleBar(
        self,
        title,
        remove_callback,
        move_down_callback,
        move_up_callback,
        duplicate_callback,
        pin_callback,
        move_category_callback,
        archive_callback,
        restore_callback,
        export_callback,
        save_template_callback,
    ):
        title_bar = KanbanBoardTitleBar(parent=self, title=title)
        title_bar.visibilityHandler(self.toggle_visibility)
        title_bar.addColumnHandler(self.add_column)
        title_bar.deleteBoardHandler(lambda: remove_callback(self) if remove_callback else None)
        title_bar.moveDownHandler(lambda: move_down_callback(self) if move_down_callback else None)
        title_bar.moveUpHandler(lambda: move_up_callback(self) if move_up_callback else None)
        title_bar.duplicateBoardHandler(lambda: duplicate_callback(self) if duplicate_callback else None)
        title_bar.columnTypesHandler(self.openColumnTypesDialog)
        title_bar.pinBoardHandler(lambda: pin_callback(self) if pin_callback else None)
        title_bar.moveCategoryHandler(lambda: move_category_callback(self) if move_category_callback else None)
        title_bar.archiveBoardHandler(lambda: archive_callback(self) if archive_callback else None)
        title_bar.restoreBoardHandler(lambda: restore_callback(self) if restore_callback else None)
        title_bar.exportBoardHandler(lambda: export_callback(self) if export_callback else None)
        title_bar.saveTemplateHandler(lambda: save_template_callback(self) if save_template_callback else None)
        title_bar.setArchiveState(self.archived)
        title_bar.setPinnedState(self.pinned)
        self.title_bar = title_bar
        self.layout().addWidget(title_bar)

    def initColumnsUi(self):
        self.body_container = QScrollArea(self)
        self.body_container.setObjectName("board-body")
        self.body_container.setWidgetResizable(False)
        self.body_container.setSizeAdjustPolicy(QScrollArea.AdjustToContents)
        self.body_container.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.body_container.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.body_container.setStyleSheet("""
            QScrollArea#board-body {
                background: transparent;
                border: none;
            }
            QScrollArea#board-body > QWidget > QWidget {
                background: transparent;
            }
        """)
        self.columns_host = QWidget(self.body_container)
        self.columns_host.setObjectName("board-body-content")
        self.columns_host.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.columns_layout = QHBoxLayout()
        self.columns_layout.setContentsMargins(0, 0, 0, 0)
        self.columns_layout.setAlignment(Qt.AlignLeft)
        self.columns = []
        self.columns_host.setLayout(self.columns_layout)
        self.columns_host.installEventFilter(self)
        self.body_container.viewport().installEventFilter(self)
        self.body_container.horizontalScrollBar().installEventFilter(self)
        self.body_container.setWidget(self.columns_host)
        self.layout().addWidget(self.body_container)
        self.is_visible = True
        self._scheduleLayoutRefresh()

    def isExpanded(self):
        if not hasattr(self, "body_container"):
            return False
        visible_flag = bool(getattr(self, "is_visible", False))
        body_visible = bool(self.body_container.isVisible())
        if visible_flag != body_visible:
            return False
        return visible_flag and body_visible

    def addColumnToUi(self, column):
        self.columns_layout.addWidget(column)
        self.columns.append(column)
        column.applyMenuScale(self.app.getMenuScale())
        self._scheduleLayoutRefresh()

    def getVisibleDropColumns(self, source_column=None):
        visible_columns = []
        for column in self.columns:
            if column == source_column:
                continue
            if not column.isVisible():
                continue
            visible_columns.append(column)
        return visible_columns

    def activateDropCandidates(self, source_column=None):
        visible_columns = set(self.getVisibleDropColumns(source_column))
        for column in self.columns:
            column.setDropCandidate(column in visible_columns)
            if column not in visible_columns:
                column.setDropHovered(False)

    def setHoveredDropColumn(self, hovered_column=None):
        for column in self.columns:
            column.setDropHovered(column == hovered_column and column.dropEnabled and column.isVisible())

    def clearDropHighlights(self):
        for column in self.columns:
            column.clearDropState()

    def visibility(self, val=True):
        self.is_visible = bool(val)
        self.body_container.setVisible(val)
        if val:
            self.body_container.setMaximumHeight(16777215)
            self._refreshLayout()
        else:
            self.body_container.setFixedHeight(0)
            self.body_container.setMaximumHeight(0)
            self._last_height_state = None
        self.title_bar.setCollapsed(not val)
        self.layout().activate()
        self.adjustSize()
        self.updateGeometry()
        parent_app = self._getOwningPanel()
        if parent_app and hasattr(parent_app, "refreshBoardVisibilityToggle"):
            parent_app.refreshBoardVisibilityToggle()

    def applyMenuScale(self, scale):
        self.setStyleSheet(getBoardContainerStyle(scale))
        self.layout().setSpacing(max(3, int(round(4 * clampMenuScale(scale)))))
        self.columns_layout.setSpacing(max(5, int(round(6 * clampMenuScale(scale)))))
        metrics = getMenuMetrics(scale)
        min_height = max(BOARD_BODY_MIN_HEIGHT, metrics["board_title_min_height"] + 36)
        self.body_container.setMinimumHeight(min_height if self.is_visible else 0)
        self.title_bar.applyMenuScale(scale)
        for column in self.columns:
            column.applyMenuScale(scale)
            if hasattr(column, "setShowArchived"):
                column.setShowArchived(self.show_archived)
        self._scheduleLayoutRefresh()

    def setCompactLayout(self, compact):
        self._compact_layout = bool(compact)
        if hasattr(self, "title_bar"):
            self.title_bar.setCompactLayout(self._compact_layout)
        self._scheduleLayoutRefresh()

    def applyCardFontScale(self, scale):
        for column in self.columns:
            if hasattr(column, "applyCardFontScale"):
                column.applyCardFontScale(scale)

    def showColumns(self):
        if not self.isHydrated():
            if self.hasPreviewContent():
                self.requestHydration(reason="board open", explicit=True)
            elif not self.ensureHydratedForInteraction("board open"):
                return
        self._user_collapsed = False
        if not self.isExpanded():
            self.visibility(True)
        self.is_visible = True

    def hideColumns(self):
        self._user_collapsed = True
        if self.isExpanded():
            self.visibility(False)
        self.is_visible = False

    def toggle_visibility(self):
        if self._search_forced_header_only:
            return
        panel = self._getOwningPanel()
        if panel and hasattr(panel, "noteUserInteraction"):
            panel.noteUserInteraction("board visibility")
        if self.isExpanded():
            self.hideColumns()
        else:
            self.showColumns()

    def _createColumnWidget(self, title="New Column", tasks=None, column_id=None, column_position=None, accent_color="", column_type=""):
        if not isinstance(title, str):
            title = f"NewColumn: {getRandomNumberAsString()}"
        column = DroppableColumn(
            title,
            self,
            self.app,
            remove_callback=self.remove_column,
            index_in_parent_layout=len(self.columns),
            tasks=tasks,
            accent_color=accent_color,
            column_type=column_type,
        )
        if column_id:
            column.column_id = str(column_id)
        if column_position is not None:
            column.index_in_parent_layout = int(column_position)
        column.saveData.connect(self.markDirty)
        self.addColumnToUi(column)
        column.applyReadOnlyState(
            bool(getattr(self._getOwningPanel(), "read_only_mode", False))
        )
        if hasattr(column, "applyCardFontScale"):
            column.applyCardFontScale(self.app.getCardFontScale())
        if self._bulk_update_depth == 0:
            self.markDirty()
            self.refreshDerivedState()
        return column

    def add_column(self, title="New Column", tasks=None, column_id=None, column_position=None, accent_color="", column_type=""):
        if not self.ensureWritableForInteraction("column creation"):
            return None
        if not self.ensureHydratedForInteraction("column creation"):
            return None
        return self._createColumnWidget(
            title=title,
            tasks=tasks,
            column_id=column_id,
            column_position=column_position,
            accent_color=accent_color,
            column_type=column_type,
        )

    def remove_column(self, column):
        if not self.ensureWritableForInteraction("column deletion"):
            return
        if not confirmBox(
            f"Delete Column: {column.title}",
            "This will permanently delete the column and all cards in it.",
        ):
            return
        self.columns.remove(column)
        self.columns_layout.removeWidget(column)
        self.log.info(f"DeletedColumn :: {column.title}")
        self.markDirty()
        column.deleteLater()
        self.refreshDerivedState()
        self._scheduleLayoutRefresh()

    def loadDefaultCol(self):
        self.beginBulkUpdate()
        try:
            for col in DEF_COLUMNS:
                self._createColumnWidget(title=col)
        finally:
            self.endBulkUpdate()

    def loadFromColumnData(self, column_data):
        self.beginBulkUpdate()
        try:
            for col_data in column_data:
                col_name = col_data["column_name"]
                tasks = col_data["tasks"]
                self._createColumnWidget(
                    title=col_name,
                    tasks=tasks,
                    column_id=col_data.get("column_id"),
                    column_position=col_data.get("position"),
                    accent_color=col_data.get("accent_color", ""),
                    column_type=col_data.get("column_type", ""),
                )
        finally:
            self.endBulkUpdate()

    def getColumnsWidgets(self):
        return getWidgetFromLayout(self.columns_layout)

    def getColumnByTitle(self, title):
        normalized = str(title).strip()
        for column in self.columns:
            if column.title == normalized:
                return column
        return None

    def needsToSaveThisBoard(self, force_save=None):
        return self.force_save or self.is_dirty

    def resetNeedsSavingFlagForThisBoard(self):
        if self.force_save:
            self.resetForceSave()
        self.clearDirty()
        for col in self.getColumnsWidgets():
            col.resetNeedsSavingFlag()

    def getColumnsData(self):
        if not self.isHydrated():
            return self._storedColumnsData()
        return [i.getData() for i in self.getColumnsWidgets()]

    def getData(self):
        columns = self.getColumnsData()
        payload = self._buildBoardPayload(columns)
        if not self.isHydrated():
            self._board_payload = dict(payload)
        return payload

    def setArchivedState(self, archived, archived_at="", archived_from_category=""):
        self.archived = bool(archived)
        self.archived_at = str(archived_at or "").strip() if self.archived else ""
        self.archived_from_category = str(archived_from_category or "").strip() if self.archived else ""
        self._updateStoredPayloadMetadata()
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.setArchiveState(self.archived)

    def setPinnedState(self, pinned):
        if not self.ensureWritableForInteraction("board pinning"):
            return False
        normalized = bool(pinned)
        if self.pinned == normalized:
            return
        self.pinned = normalized
        self._updateStoredPayloadMetadata()
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.setPinnedState(self.pinned)
        self.markDirty()
        return True

    def applyColumnTypeConfiguration(self, column_type_catalog_overrides, column_type_overrides):
        if not self.ensureWritableForInteraction("column type editing"):
            return False
        normalized_catalog_overrides = normalizeColumnTypeCatalogOverrides(column_type_catalog_overrides)
        resolved_catalog = mergeColumnTypeCatalogs(
            self.global_column_type_catalog,
            normalized_catalog_overrides,
        )
        overrides = column_type_overrides if isinstance(column_type_overrides, dict) else {}
        normalized_overrides = {}
        for column in self.getColumnsWidgets():
            column_id = getattr(column, "column_id", "")
            override = normalizeColumnTypeId(
                overrides.get(column_id, column.getColumnType() if hasattr(column, "getColumnType") else "")
            ) or ""
            if override and override not in resolved_catalog:
                raise ValueError(f"Unknown column type override '{override}' for column '{column.title}'")
            normalized_overrides[column_id] = override
        self.beginBulkUpdate()
        try:
            self.global_column_type_catalog = self._normalizeGlobalColumnTypeCatalog(self.global_column_type_catalog)
            self.column_type_catalog_overrides = normalized_catalog_overrides
            self.column_type_catalog = resolved_catalog
            for column in self.getColumnsWidgets():
                column_type = normalized_overrides.get(
                    getattr(column, "column_id", ""),
                    column.getColumnType() if hasattr(column, "getColumnType") else "",
                )
                if hasattr(column, "setColumnType"):
                    column.setColumnType(column_type, emit_signal=False)
            self.refreshColumnTypePresentation()
            self.refreshDerivedState()
        finally:
            self.endBulkUpdate()
        self.markDirty()
        return True

    def openColumnTypesDialog(self):
        if not self.ensureWritableForInteraction("column type editing"):
            return
        if not self.ensureHydratedForInteraction("column type editing"):
            return
        from .dialogs import BoardColumnTypesDialog

        dialog = BoardColumnTypesDialog(self, self.app, parent=self.window() or self)
        dialog.exec_()

    def countOpenTasksMatching(self, matcher):
        if not self.isHydrated():
            count = 0
            predicate = matcher if callable(matcher) else (lambda _title: True)
            for column in self._storedColumnsData():
                if not predicate(str(column.get("column_name", ""))):
                    continue
                for task in column.get("tasks", []):
                    if self.show_archived or not taskIsArchived(task):
                        count += 1
            return count
        count = 0
        predicate = matcher if callable(matcher) else (lambda _title: True)
        for column in self.getColumnsWidgets():
            if not predicate(getattr(column, "title", "")):
                continue
            for task in column.getTasksWidgets():
                if not taskIsArchived(task.getData()):
                    count += 1
        return count

    def countTodoTasks(self):
        return self.countTasksForType("todo")

    def countInProgressTasks(self):
        return self.countTasksForType("in_progress")

    def countSelectedColumnTasks(self, selected_column_name):
        target = str(selected_column_name or "").strip().lower()
        if not target:
            return 0
        return self._getSummaryCounts()["by_title"].get(target, 0)

    def saveData(self, index=None):
        self.log.info(f"Saving: {self.title} @ index: {self.index_in_parent_layout}")
        self.saver.save(self.getData())
        self.resetNeedsSavingFlagForThisBoard()
        self.log.info(f"SavedData: {self.title}")

    def setSearchQuery(self, query):
        self.setSearchFilters(query)

    def setSearchFilters(self, query, priority_filter="", due_filter=""):
        signature = (
            (query or "").strip().lower(),
            str(priority_filter or "").strip().lower(),
            str(due_filter or "").strip().lower(),
            bool(self.show_archived),
            int(self._dirty_revision),
            str(self._hydration_state),
        )
        if signature == self._last_filter_signature:
            return
        self._search_query, self._priority_filter, self._due_filter, _show_archived, _revision, _state = signature
        self._last_filter_signature = signature
        self._applySearchFilter()

    def hasActiveSearch(self):
        return bool(self._search_query or self._priority_filter or self._due_filter)

    def scheduleDerivedStateRefresh(self, delay_ms=80):
        if getattr(self, "_is_disposed", False) or _qtObjectDeleted(self):
            return
        if self._bulk_update_depth > 0:
            self._derived_state_refresh_pending = True
            return
        self._derived_state_refresh_pending = False
        self._derived_state_timer.start(max(0, int(delay_ms)))

    def refreshDerivedState(self):
        if getattr(self, "_is_disposed", False) or _qtObjectDeleted(self):
            return
        self._derived_state_refresh_pending = False
        if self._derived_state_timer.isActive():
            self._derived_state_timer.stop()
        summary_changed = self.updateSummary()
        if self._search_query or self._priority_filter or self._due_filter:
            self._applySearchFilter()
        else:
            for column in self.columns:
                if hasattr(column, "setShowArchived"):
                    column.setShowArchived(self.show_archived)
        panel = self._getOwningPanel()
        if summary_changed and panel and hasattr(panel, "scheduleBoardOrderingRefresh"):
            panel.scheduleBoardOrderingRefresh(delay_ms=0)

    def updateSummary(self):
        counts = self._getSummaryCounts()
        summary_signature = (
            counts["total"],
            tuple(sorted(counts["by_type"].items())),
            tuple(sorted(counts["by_title"].items())),
        )
        summary_changed = summary_signature != getattr(self, "_last_summary_signature", None)
        self._last_summary_signature = summary_signature
        if not self.isHydrated():
            if self.isPreviewReady() or self.hasPreviewContent():
                self.title_bar.setSummary(
                    counts["total"],
                    counts["by_type"].get("done", 0),
                    counts["by_type"].get("blocked", 0),
                )
            self.title_bar.setHydrationState(self._hydration_state)
            return summary_changed
        self.title_bar.setSummary(
            counts["total"],
            counts["by_type"].get("done", 0),
            counts["by_type"].get("blocked", 0),
        )
        return summary_changed

    def _applySearchFilter(self):
        normalized = self._search_query
        has_meta_filter = bool(self._priority_filter or self._due_filter)
        if not normalized and not has_meta_filter:
            self._search_forced_header_only = False
            if self.isHydrated() or self.hasPreviewContent():
                for column in self.columns:
                    column.applySearchFilter("", self.show_archived, "", "")
            self.visibility(not self._user_collapsed)
            self._scheduleLayoutRefresh()
            return

        if not self.isHydrated() and not self.hasPreviewContent():
            board_title_matches = bool(normalized) and normalized in self.title.lower()
            any_column_matches = False
            if board_title_matches and not has_meta_filter:
                any_column_matches = True
            else:
                for column in self._storedColumnsData():
                    column_name = str(column.get("column_name", "")).strip()
                    title_matches = bool(normalized) and normalized in column_name.lower()
                    task_matches = False
                    for task in column.get("tasks", []):
                        task_visible = self._taskMetadataMatchesFilters(
                            self._taskSearchMetadata(task),
                            normalized,
                            self._priority_filter,
                            self._due_filter,
                        )
                        task_matches = task_matches or task_visible
                    any_column_matches = any_column_matches or title_matches or task_matches
            board_matches = board_title_matches or any_column_matches
            self._search_forced_header_only = not board_matches
            if self._search_forced_header_only:
                self.visibility(False)
            else:
                self.visibility(not self._user_collapsed)
            self._scheduleLayoutRefresh()
            return

        board_title_matches = bool(normalized) and normalized in self.title.lower()
        any_column_matches = False
        if board_title_matches and not has_meta_filter:
            for column in self.columns:
                column.applySearchFilter("", self.show_archived, "", "")
            any_column_matches = True
        else:
            for column in self.columns:
                any_column_matches = (
                    column.applySearchFilter(
                        normalized,
                        self.show_archived,
                        self._priority_filter,
                        self._due_filter,
                    )
                    or any_column_matches
                )

        board_matches = board_title_matches or any_column_matches
        self._search_forced_header_only = not board_matches
        if self._search_forced_header_only:
            self.visibility(False)
        else:
            self.visibility(not self._user_collapsed)
        self._scheduleLayoutRefresh()

    def setShowArchived(self, show_archived):
        normalized = bool(show_archived)
        if self.show_archived == normalized:
            return
        self.show_archived = normalized
        self._last_filter_signature = None
        self.refreshDerivedState()

    def _countTasks(self, column):
        if isinstance(column, dict):
            count = 0
            for task in column.get("tasks", []):
                if self.show_archived or not taskIsArchived(task):
                    count += 1
            return count
        count = 0
        for task in column.getTasksWidgets():
            if self.show_archived or not taskIsArchived(task.getData()):
                count += 1
        return count

    def _matchesPriorityFilter(self, task_data, priority_filter):
        value = str(priority_filter or "").strip().lower()
        if not value:
            return True
        return str(task_data.get("priority", "")).strip().lower() == value

    def _parseDueDate(self, due_text):
        text = str(due_text or "").strip()
        if not text:
            return QDate()
        direct = QDate.fromString(text, Qt.ISODate)
        if direct.isValid():
            return direct
        formats = (
            "yyyy-MM-dd",
            "dd/MM/yyyy",
            "MM/dd/yyyy",
            "dd-MM-yyyy",
            "dd MMM yyyy",
            "d MMM yyyy",
            "dd MMMM yyyy",
            "d MMMM yyyy",
        )
        for fmt in formats:
            parsed = QDate.fromString(text, fmt)
            if parsed.isValid():
                return parsed
        return QDate()

    def _getDueKind(self, due_date):
        if not due_date or not due_date.isValid():
            return "neutral"
        days_remaining = QDate.currentDate().daysTo(due_date)
        if days_remaining < 0:
            return "due_overdue"
        if days_remaining == 0:
            return "due_today"
        if days_remaining <= 2:
            return "due_soon"
        if days_remaining <= 7:
            return "due_upcoming"
        return "due"

    def _matchesDueFilter(self, task_data, due_filter):
        value = str(due_filter or "").strip().lower()
        if not value:
            return True
        due_text = str(task_data.get("due", "")).strip()
        parsed_due = self._parseDueDate(due_text)
        kind = self._getDueKind(parsed_due) if parsed_due.isValid() else ("none" if not due_text else "due")
        if value == "none":
            return kind == "none"
        if value == "overdue":
            return kind == "due_overdue"
        if value == "today":
            return kind == "due_today"
        if value == "upcoming":
            return kind in {"due", "due_upcoming", "due_soon"}
        return True

    def deleteData(self):
        self.saver.delete()

    def eventFilter(self, watched, event):
        if watched in (
            self.columns_host,
            self.body_container.viewport(),
            self.body_container.horizontalScrollBar(),
        ):
            if event.type() in (QEvent.LayoutRequest, QEvent.Resize, QEvent.Show, QEvent.Hide):
                self._scheduleLayoutRefresh()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scheduleLayoutRefresh()

    def _layoutObjectsDisposed(self):
        if getattr(self, "_is_disposed", False) or _qtObjectDeleted(self):
            return True
        for attr_name in ("body_container", "columns_host", "columns_layout"):
            if not hasattr(self, attr_name):
                continue
            if _qtObjectDeleted(getattr(self, attr_name, None)):
                return True
        return False

    def _scheduleLayoutRefresh(self):
        if self._layoutObjectsDisposed():
            return
        if self._bulk_update_depth > 0:
            self._layout_refresh_pending = True
            return
        if self._layout_refresh_scheduled:
            return
        self._layout_refresh_scheduled = True
        QTimer.singleShot(0, self._refreshLayout)

    def scheduleLayoutRefresh(self):
        self._scheduleLayoutRefresh()

    def _refreshLayout(self):
        self._layout_refresh_scheduled = False
        if self._layoutObjectsDisposed():
            return
        if self._bulk_update_depth > 0:
            self._layout_refresh_pending = True
            return
        self._updateAdaptiveColumnWidths()
        self._updateBodyHeight()

    def _updateAdaptiveColumnWidths(self):
        if self._layoutObjectsDisposed():
            return
        if not hasattr(self, "body_container"):
            return
        active_columns = [column for column in self.columns if not _qtObjectDeleted(column)]
        if len(active_columns) != len(self.columns):
            self.columns = active_columns
        column_count = len(active_columns)
        if column_count == 0:
            self.columns_host.setFixedSize(0, 0)
            return

        viewport_width = self.body_container.viewport().width()
        if viewport_width <= 0:
            viewport_width = self.body_container.width()
        spacing = self.columns_layout.spacing()
        scale = self.app.getMenuScale()
        width_state = (viewport_width, column_count, spacing, scale)
        column_width = getAdaptiveColumnWidth(viewport_width, column_count, scale, spacing)
        total_width = column_count * column_width + max(0, column_count - 1) * spacing
        if width_state == self._last_width_state and self.columns_host.width() == total_width:
            return
        self._last_width_state = width_state

        for column in active_columns:
            column.applyAdaptiveWidth(column_width, scale)

        if self._layoutObjectsDisposed():
            return
        content_height = self._columnsContentHeight(active_columns)
        self.columns_host.setFixedSize(total_width, max(1, content_height))
        self.columns_host.updateGeometry()

    def _columnsContentHeight(self, columns=None):
        if self._layoutObjectsDisposed():
            return 1
        active_columns = [
            column
            for column in (self.columns if columns is None else columns)
            if not _qtObjectDeleted(column)
        ]
        margins = self.columns_layout.contentsMargins()
        if not active_columns:
            return max(1, margins.top() + margins.bottom())
        heights = []
        for column in active_columns:
            if _qtObjectDeleted(column):
                continue
            heights.append(max(1, column.sizeHint().height()))
        if not heights:
            return max(1, margins.top() + margins.bottom())
        return max(1, max(heights) + margins.top() + margins.bottom())

    def _updateBodyHeight(self):
        if self._layoutObjectsDisposed():
            return
        if not hasattr(self, "body_container") or not hasattr(self, "columns_host"):
            return
        if not self.isExpanded():
            self.body_container.setFixedHeight(0)
            return

        content_height = max(self._columnsContentHeight(), self.columns_host.height())
        self.columns_host.setFixedHeight(max(1, content_height))
        min_height = self.body_container.minimumHeight()
        scrollbar = self.body_container.horizontalScrollBar()
        scrollbar_height = scrollbar.sizeHint().height() if scrollbar.isVisible() else 0
        frame = self.body_container.frameWidth() * 2
        height_state = (content_height, min_height, scrollbar_height, self.is_visible)
        if height_state == self._last_height_state:
            return
        self._last_height_state = height_state
        target_height = max(min_height, content_height + scrollbar_height + frame)
        self.body_container.setMaximumHeight(16777215)
        self.body_container.setFixedHeight(target_height)
        self.updateGeometry()

    def beginBulkUpdate(self):
        self._bulk_update_depth += 1

    def endBulkUpdate(self):
        if self._bulk_update_depth == 0:
            return
        self._bulk_update_depth -= 1
        if self._bulk_update_depth == 0 and self._layout_refresh_pending:
            self._layout_refresh_pending = False
            self._scheduleLayoutRefresh()
        if self._bulk_update_depth == 0 and self._derived_state_refresh_pending:
            self.scheduleDerivedStateRefresh(delay_ms=0)

    def _prepareChildWidgetsForShutdown(self):
        for column in list(getattr(self, "columns", []) or []):
            if column is None or _qtObjectDeleted(column):
                continue
            get_tasks = getattr(column, "getTasksWidgets", None)
            if get_tasks is None:
                continue
            try:
                tasks = list(get_tasks() or [])
            except Exception:
                tasks = []
            for task in tasks:
                if task is None or _qtObjectDeleted(task):
                    continue
                prepare = getattr(task, "prepareForShutdown", None)
                if prepare is not None:
                    try:
                        prepare()
                    except Exception:
                        pass

    def prepareForShutdown(self):
        self._is_disposed = True
        self._layout_refresh_scheduled = False
        self._layout_refresh_pending = False
        self._derived_state_refresh_pending = False
        self._finishHydrationSession()
        self._prepareChildWidgetsForShutdown()
        if hasattr(self, "_derived_state_timer") and self._derived_state_timer.isActive():
            self._derived_state_timer.stop()

    def _detachColumnsForDeletion(self):
        if getattr(self, "_columns_detached_for_delete", False):
            return
        self._columns_detached_for_delete = True
        layout = getattr(self, "columns_layout", None)
        for column in list(getattr(self, "columns", []) or []):
            if column is None or _qtObjectDeleted(column):
                continue
            try:
                if layout is not None:
                    layout.removeWidget(column)
            except Exception:
                pass
            try:
                column.setParent(None)
            except Exception:
                pass
            try:
                column.deleteLater()
            except Exception:
                pass
        self.columns = []

    def deleteLater(self):
        self.prepareForShutdown()
        self._detachColumnsForDeletion()
        super().deleteLater()
