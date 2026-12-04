from PyQt5 import sip
from PyQt5.QtWidgets import (
    QWidget, QToolButton, QPushButton, QFrame, QSizePolicy, QLabel, QMenu, QWidgetAction, QGridLayout
)
from PyQt5.QtCore import pyqtSignal, Qt

from .KanbanTask import DraggableTask, TaskPreviewWidget
from .const import *
from .utils import *
from .CustomWidget import *
from common.common import (
    generateColumnId,
    getResolvedColumnTypeEntry,
    normalizeColumnTypeId,
    normalizeTaskData,
)


class ColumnAccentPicker(QMenu):
    colorSelected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = ""
        self._scale = DEFAULT_MENU_SCALE
        self.applyMenuScale(self._scale)

    def applyMenuScale(self, scale):
        self._scale = clampMenuScale(scale)
        self._rebuildMenu()

    def setColor(self, color):
        self._color = str(color or "").strip()
        self._rebuildMenu()

    def _rebuildMenu(self):
        self.clear()
        self.setStyleSheet(getPopupMenuStyle(self._scale))
        host = QWidget(self)
        layout = QGridLayout()
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setHorizontalSpacing(6)
        layout.setVerticalSpacing(6)
        host.setLayout(layout)
        max_columns = 8
        for index, (label, color) in enumerate(getAccentColorOptions()):
            swatch = QPushButton("", host)
            swatch.setToolTip(label)
            swatch.setCursor(Qt.PointingHandCursor)
            size = max(18, int(round(18 * self._scale)))
            swatch.setFixedSize(size, size)
            swatch.setStyleSheet(getAccentSwatchStyle(color, selected=str(color or "").strip() == self._color))
            swatch.clicked.connect(lambda _=False, value=color: self._selectColor(value))
            layout.addWidget(swatch, index // max_columns, index % max_columns)
        action = QWidgetAction(self)
        action.setDefaultWidget(host)
        self.addAction(action)

    def _selectColor(self, color):
        self.close()
        self.colorSelected.emit(str(color or "").strip())


# Class - KanbanColumnTitleBar
#
class KanbanColumnMenuBar(QWidget):
    """
    - name : NAME_COLUMNMENUBAR
    """
    # raise signal on CRUD
    needsSaving = pyqtSignal()
    accentChanged = pyqtSignal(str)
    def __init__(self, parent, title = None):
        """ 
        parent = DroppableColumn
        CRUD Actions sends a NeedsSaving signal.
        """
        super().__init__(parent)
        setWidgetName(self, NAME_COLUMNMENUBAR)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title            = title
        self._current_scale   = DEFAULT_MENU_SCALE
        self._accent_color    = ""
        self.hbox             = hBoxLeft(spacing=4, no_margin=True, l=2, r=2, t=2, b=2)
        self.hbox.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setLayout(self.hbox)
        self.initUi(title)
        self.initHandlers()
        self.applyMenuScale(DEFAULT_MENU_SCALE)
        
    
    def initUi(self, title):
        self.title_label   = Title(parent=self, text=title, name="column")
        self.title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title_label.getViewer().setToolTip("Double-click to rename this column.")
        self.title_label.getEditor().setToolTip("Rename column. Press Enter or click away to save.")
        self.accent_picker = ColumnAccentPicker(self)
        self.hbox.addWidget(self.title_label, 1)
        self.count_label = QLabel("0", self)
        self.count_label.setObjectName("column-card-count")
        self.count_label.setToolTip("Visible cards in this column")
        self.hbox.addWidget(self.count_label)
        self.more_button = QToolButton(self)
        self.more_button.setText("⋮")
        self.more_button.setToolTip("Column actions")
        self.more_button.setPopupMode(QToolButton.InstantPopup)
        self.more_menu = QMenu(self.more_button)
        self.action_add_card_here = self.more_menu.addAction("Add card here")
        self.action_add_card_here.triggered.connect(lambda _=False: self.parent().addCardForEditing())
        self.more_menu.addSeparator()
        self.color_action = self.more_menu.addAction("Column color…")
        self.color_action.triggered.connect(self._showAccentPicker)
        self.delete_action = self.more_menu.addAction("Delete column…")
        self.delete_action.setToolTip("Delete this column and its cards.")
        self.more_button.setMenu(self.more_menu)
        self.add_task_button = QPushButton("Add Card")
        self.add_task_button.setProperty("actionRole", "primary")
        self.add_task_button.setToolTip("Add a card to this column.")
        self.add_task_button.clicked.connect(lambda _=False: self.parent().addCardForEditing())
        self.add_task_button.setVisible(False)
        self.hbox.addWidget(self.add_task_button)

        self.hbox.addWidget(self.more_button)

    def _showAccentPicker(self):
        anchor = self.more_button
        self.accent_picker.popup(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def _effectiveAccentColor(self):
        parent = self.parent()
        if parent and hasattr(parent, "getAccentColor"):
            return str(parent.getAccentColor() or "").strip()
        return self._accent_color

    def paintEvent(self, event):
        super().paintEvent(event)
        parent = self.parent()
        if not getattr(parent, "dropEnabled", False):
            paintBottomShadow(self, UI_COLORS["panel_bg"], depth=2)

    def refreshVisualStyle(self):
        self.setStyleSheet(getColumnMenuBarStyle(self._current_scale, self._effectiveAccentColor()))
        self.title_label.setStyleSheet(getColumnTitleStyle(self._current_scale))

    def applyMenuScale(self, scale):
        self._current_scale = clampMenuScale(scale)
        metrics = getMenuMetrics(self._current_scale)
        self.hbox.setSpacing(max(6, int(round(6 * self._current_scale))))
        self.hbox.setContentsMargins(
            metrics["column_padding_x"],
            2,
            metrics["column_padding_x"],
            2,
        )
        header_height = max(metrics["column_button_height"] + 4, metrics["column_title_font"] + 12)
        self.setMinimumHeight(header_height)
        self.setMaximumHeight(header_height)
        self.title_label.setMinimumHeight(header_height)
        self.title_label.setMaximumHeight(header_height)
        self.refreshVisualStyle()
        self.more_menu.setStyleSheet(getPopupMenuStyle(self._current_scale))
        self.accent_picker.applyMenuScale(self._current_scale)
        if hasattr(self, "add_task_button"):
            self.add_task_button.setText("Add Card")
            self.add_task_button.setFixedWidth(max(70, round(76 * self._current_scale)))

    def initHandlers(self):
        self.title_label.titleChanged.connect(self.titleChangedHandler)
        self.accent_picker.colorSelected.connect(self.accentChanged.emit)

    def setAccentColor(self, color):
        self._accent_color = str(color or "").strip()
        self.accent_picker.setColor(self._accent_color)
        self.refreshVisualStyle()

    def setReadOnlyState(self, read_only):
        read_only = bool(read_only)
        self.title_label.setEditingEnabled(not read_only)
        if read_only:
            self.accent_picker.close()
        self.delete_action.setEnabled(not read_only)
        self.color_action.setEnabled(not read_only)
        self.action_add_card_here.setEnabled(not read_only)
        self.add_task_button.setEnabled(not read_only)
    
    
    ## -- handlers -- ##
    def titleChangedHandler(self, string):
        if self.parent():
            try:
                if self.parent().setTitle(string):
                    self.needsSaving.emit()
            except Exception as exc:
                self.title_label.setText(self.parent().title)
                errorBox("Invalid Column Title", str(exc))
            
    def deleteColumnHandler(self, handler):
        self.delete_action.triggered.connect(handler)

#
# KanbanColumn
#
class DroppableColumn(QFrame):
    """ 
    - name             : done per column e.g: column-todo, column-xyz
    - parent           : KanbanBoard
    - needs_saving flag: Something changed in KanbanTask
    """
    saveData = pyqtSignal()
    def __init__(self, title, parent, app, remove_callback=None, index_in_parent_layout=0, tasks=None, accent_color="", column_type=""):
        """
        Args ->
        title (str)                 : Title of this column
        parent (KanbanBoard)        : Columns are part of Board.
        remove_callback (func)      : to remove itself from parent
        index_in_parent_layout (int): Board has multiple columns, where it is exactly in those
        tasks (List[KanbanTasks])   : Each columns has multiple tasks
        """
        super().__init__(parent)
        # logs:
        self.app = app
        self.log = self.app.getLogger()
        
        # QSS issue : title-> column-todo.
        initName(self, f"column-{title}")
        self.setProperty("kanbanColumn", True)
        self.title                  = title
        self.column_id              = generateColumnId()
        self.index_in_parent_layout = index_in_parent_layout
        self.can_add_tasks          = index_in_parent_layout == 0
        self.column_type            = normalizeColumnTypeId(column_type) or ""
        self.accent_color          = str(accent_color or "").strip()
        self._current_column_width = None
        self._current_scale = self.app.getMenuScale()
        self._filtering_cards = False
        self.matching_card_count = 0
        self._read_only = False
        self._task_batch_depth = 0
        self._task_batch_refresh_pending = False
        self.show_archived = False
        self._card_density = "detailed"
        self.dropEnabled = False
        self.dropHovered = False
        #
        # if this flag is set, then whole board containing this column will be saved.
        self.needs_saving = False
        
        self.base_layout = vBoxTop(no_margin=True)
        self.base_layout.setSpacing(0)
        self.setLayout(self.base_layout)
        self.initMenuBar(title, remove_callback)
        self.initTasksUi()
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        # 
        if tasks:
            self.setData(tasks)
        self.applyMenuScale(self.app.getMenuScale())
        
    
    # Saving Helpers
    #
    def setNeedsSavingFlag(self):
        """ 
        This flag is set, whenever there is something changed in any task in this column
        This saves the whole column whenever timeout starts to save.
        """
        self.needs_saving = True
        parent_board = self.parentWidget()
        while parent_board and not hasattr(parent_board, "markDirty"):
            parent_board = parent_board.parentWidget()
        if parent_board and hasattr(parent_board, "markDirty"):
            parent_board.markDirty()

    def ensureWritableForInteraction(self, action_name="column change"):
        board = self.getBoard()
        if board and hasattr(board, "ensureWritableForInteraction"):
            return bool(board.ensureWritableForInteraction(action_name))
        return True

    def applyReadOnlyState(self, read_only):
        self._read_only = bool(read_only)
        menu_bar = self.getMenuBarWidget()
        if menu_bar and hasattr(menu_bar, "setReadOnlyState"):
            menu_bar.setReadOnlyState(read_only)
        if hasattr(self, "empty_state_add_btn"):
            self.updateEmptyState()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyReadOnlyState"):
                task.applyReadOnlyState(read_only)

    def setPrimaryColumn(self, is_primary):
        """Show the prominent Add Card control only while this is first."""
        self.can_add_tasks = bool(is_primary)
        self.updateEmptyState()

    def resetNeedsSavingFlag(self):
        self.needs_saving = False
        
    def needsSaving(self):
        return self.needs_saving    
    
    # UI set up
    #   ----
    #   MenuBar
    #   -------
    #   TasksVBox
    #   -------
    def initMenuBar(self, title, remove_callback):
        menu_bar = KanbanColumnMenuBar(parent=self, title=title)
        menu_bar.deleteColumnHandler(lambda: remove_callback(self) if remove_callback else None)
        # set needsSaving if CRUD happens on TitleBar on Column
        # will be saved under new name.
        menu_bar.needsSaving.connect(self.setNeedsSavingFlag)
        menu_bar.accentChanged.connect(self.setAccentColor)
        menu_bar.setAccentColor(self.accent_color)
        self.base_layout.addWidget(menu_bar, stretch=10)        

    def initTasksUi(self):
        self.tasks_layout = vBoxTop(no_margin=True)
        self._applyCardStackSpacing()
        self.empty_state = self.buildEmptyState()
        self.base_layout.addWidget(self.empty_state)
        self.base_layout.addLayout(self.tasks_layout, stretch=90)
        self.updateEmptyState()

    def getMenuBarWidget(self):
        if self.base_layout is None or self.base_layout.count() <= 0:
            return None
        item = self.base_layout.itemAt(0)
        return item.widget() if item is not None else None

    def buildEmptyState(self):
        container = QWidget(self)
        container.setObjectName("column-empty-state")
        layout = vBoxTop(no_margin=True, spacing=6)
        layout.setContentsMargins(0, 8, 0, 10)
        self.empty_state_label = QLabel("No cards")
        self.empty_state_label.setAlignment(Qt.AlignCenter)
        self.empty_state_label.setStyleSheet(
            f"color: {UI_COLORS['text_muted']}; background-color: {UI_COLORS['chip_bg_muted']}; border: 1px solid {UI_COLORS['border']}; border-radius: 10px; padding: 4px 12px; font-size: {max(9, int(round(10 * self._current_scale)))}px; font-family: \"Iosevka\", \"JetBrains Mono\", Consolas, monospace;"
        )
        layout.addWidget(self.empty_state_label, alignment=Qt.AlignCenter)
        self.empty_state_add_btn = QPushButton("+ Add Card", container)
        self.empty_state_add_btn.setToolTip("Add the first card to this column.")
        self.empty_state_add_btn.setStyleSheet(getTaskActionButtonStyle(self._current_scale))
        self.empty_state_add_btn.clicked.connect(lambda _: self.addCardForEditing())
        layout.addWidget(self.empty_state_add_btn, alignment=Qt.AlignCenter)
        container.setLayout(layout)
        container.setStyleSheet(
            "background: transparent; border: none;"
        )
        return container

    def updateEmptyState(self):
        tasks = self.getTasksWidgets()
        visible_count = sum(not task.isHidden() for task in tasks)
        total_count = sum(self.show_archived or not task.isArchived() for task in tasks)
        header = self.getMenuBarWidget()
        count = f"{self.matching_card_count} / {total_count}" if self._filtering_cards else str(visible_count)
        if header.count_label.text() != count:
            header.count_label.setText(count)
        self.empty_state_label.setText("No matching cards" if total_count else "No cards")
        self.empty_state_add_btn.setVisible(not total_count and not self._read_only)
        header.add_task_button.setVisible(self.can_add_tasks and bool(total_count))
        empty = visible_count == 0
        if self.empty_state.isHidden() == empty:
            self.empty_state.setVisible(empty)
            self.scheduleColumnRelayout()

    def scheduleColumnRelayout(self):
        board = self.getBoard()
        if board and hasattr(board, "scheduleLayoutRefresh"):
            board.scheduleLayoutRefresh()

    def applyMenuScale(self, scale):
        scale = clampMenuScale(scale)
        self._current_scale = scale
        self.refreshColumnFrameStyle()
        self._applyCardStackSpacing()
        inner_width = self.cardContentWidth()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCompactWidth"):
                task.applyCompactWidth(scale, inner_width)
            if hasattr(task, "setShowArchived"):
                task.setShowArchived(self.show_archived)
        menu_bar = self.getMenuBarWidget()
        if menu_bar:
            menu_bar.applyMenuScale(scale)
        if hasattr(self, "empty_state_label"):
            self.empty_state_label.setStyleSheet(
                f"color: {UI_COLORS['text_muted']}; font-size: {max(10, int(round(11 * scale)))}px;"
            )
        if hasattr(self, "empty_state_add_btn"):
            self.empty_state_add_btn.setStyleSheet(getTaskActionButtonStyle(scale))

    def applyCardFontScale(self, scale):
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCardFontScale"):
                task.applyCardFontScale(scale)

    def _applyCardStackSpacing(self):
        inset = round(10 * self._current_scale)
        self.tasks_layout.setContentsMargins(inset, inset, inset, inset)
        gap = 12 if self._card_density == "detailed" else 5
        self.tasks_layout.setSpacing(max(4, round(gap * self._current_scale)))

    def setCardDensity(self, mode):
        """Apply a presentation-only density mode to current and future cards."""
        mode = str(mode or "detailed").strip().lower()
        if mode not in {"detailed", "compact"}:
            raise ValueError("Card density must be 'detailed' or 'compact'.")
        self._card_density = mode
        self._applyCardStackSpacing()
        for task in self.getTasksWidgets():
            if hasattr(task, "setCardDensity"):
                task.setCardDensity(mode)

    def cardContentWidth(self):
        """Return the card width inside the frame and stack insets once fitted."""
        if self._current_column_width is None:
            return None
        margins = self.tasks_layout.contentsMargins()
        return max(1, self.contentsRect().width() - margins.left() - margins.right())

    def applyAdaptiveWidth(self, width, scale):
        self._current_column_width = max(1, int(width))
        self._current_scale = clampMenuScale(scale)
        self.setFixedWidth(self._current_column_width)
        inner_width = self.cardContentWidth()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCompactWidth"):
                task.applyCompactWidth(self._current_scale, inner_width)

    def matchesSearch(self, query):
        normalized = (query or "").strip().lower()
        if not normalized:
            return True
        if normalized in self.title.lower():
            return True
        return any(task.matchesSearch(normalized) for task in self.getTasksWidgets())

    def applySearchFilter(self, query, show_archived=False, priority_filter="", due_filter="", *, filtering=False):
        self.show_archived = bool(show_archived)
        normalized = (query or "").strip().lower()
        has_meta_filter = bool(priority_filter or due_filter)
        self._filtering_cards = bool(filtering or normalized or has_meta_filter)
        title_matches = bool(normalized) and (normalized in self.title.lower())
        task_query = "" if title_matches else normalized
        self.matching_card_count = 0
        has_visible_card = False
        for task in self.getTasksWidgets():
            matched = task.applySearchFilter(
                task_query,
                self.show_archived,
                priority_filter,
                due_filter,
            )
            self.matching_card_count += int(matched)
            has_visible_card |= not task.isHidden()

        self.updateEmptyState()
        return has_visible_card or (title_matches and not has_meta_filter)
    
    
    # Tasks Helpers
    #
    def _insertTaskWidget(self, task_widget, index=None):
        task_widgets = self.getTasksWidgets()
        if index is None:
            insert_index = len(task_widgets)
        else:
            insert_index = max(0, min(int(index), len(task_widgets)))
        self.tasks_layout.insertWidget(insert_index, task_widget)
        task_widget.setShowArchived(self.show_archived)
        if hasattr(task_widget, "setCardDensity"):
            task_widget.setCardDensity(self._card_density)
        inner_width = self.cardContentWidth()
        if inner_width is not None:
            task_widget.applyCompactWidth(self._current_scale, inner_width)
        if self._task_batch_depth > 0:
            self._task_batch_refresh_pending = True
        else:
            self._reindexTasks()
            self.updateEmptyState()
        return task_widget

    def addTasksToUi(self, task):
        """ adds tasks to the column """
        return self._insertTaskWidget(task)

    def beginTaskBatchUpdate(self):
        self._task_batch_depth += 1

    def endTaskBatchUpdate(self):
        if self._task_batch_depth <= 0:
            self._task_batch_depth = 0
            return
        self._task_batch_depth -= 1
        if self._task_batch_depth > 0 or not self._task_batch_refresh_pending:
            return
        self._task_batch_refresh_pending = False
        self._reindexTasks()
        self.updateEmptyState()

    def insertTaskAt(self, task_data, index=None, emit_signal=True, prepared_view=None):
        if emit_signal and not self.ensureWritableForInteraction("card creation"):
            return None
        task = DraggableTask(
            normalizeTaskData(task_data),
            self,
            self,
            app=self.app,
            prepared_view=prepared_view,
        )
        self._insertTaskWidget(task, index=index)
        board = self.getBoard()
        task.applyReadOnlyState(
            bool(getattr(board._getOwningPanel(), "read_only_mode", False))
            if board and hasattr(board, "_getOwningPanel")
            else False
        )
        if emit_signal:
            self.setNeedsSavingFlag()
            board = self.getBoard()
            if board and hasattr(board, "scheduleDerivedStateRefresh"):
                board.scheduleDerivedStateRefresh(delay_ms=0)
            self.saveData.emit()
        return task

    def insertPreviewTaskAt(self, prepared_view, index=None):
        preview = TaskPreviewWidget(prepared_view, self, self, app=self.app)
        return self._insertTaskWidget(preview, index=index)

    def replacePreviewTaskAt(self, index, prepared_view):
        tasks = self.getTasksWidgets()
        replace_index = max(0, min(int(index), len(tasks)))
        if replace_index < len(tasks):
            existing = tasks[replace_index]
            if isinstance(existing, TaskPreviewWidget):
                self.tasks_layout.removeWidget(existing)
                existing.deleteAll()
        return self.insertTaskAt(
            prepared_view.task_data if hasattr(prepared_view, "task_data") else prepared_view,
            index=replace_index,
            emit_signal=False,
            prepared_view=prepared_view,
        )

    def hasPreviewTasks(self):
        return any(isinstance(task, TaskPreviewWidget) for task in self.getTasksWidgets())
        
    def setTitle(self, text):
        if not self.ensureWritableForInteraction("column rename"):
            menu_bar = self.getMenuBarWidget()
            if menu_bar:
                menu_bar.title_label.setText(self.title)
            return False
        text = str(text).strip()
        if not text:
            raise ValueError("Column title cannot be empty.")
        self.title = text
        initName(self, f"column-{text}")
        self.refreshColumnFrameStyle()
        self.refreshDueDates()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCardVisualState"):
                task.applyCardVisualState(force=True)
        board = self.getBoard()
        if board and hasattr(board, "refreshDerivedState"):
            board.refreshDerivedState()
        return True

    def getAccentColor(self):
        if self.accent_color:
            return self.accent_color
        board = self.getBoard()
        if board and hasattr(board, "getResolvedColumnTypeEntry"):
            _type_id, entry = board.getResolvedColumnTypeEntry(self)
            return str(entry.get("accent_color", "") or "").strip()
        return ""

    def isCompletionColumn(self):
        """Resolve completion through the board's effective stage aliases and overrides."""
        board = self.getBoard()
        resolve = getattr(board, "getResolvedColumnTypeEntry", None)
        return resolve is not None and resolve(self)[0] == "done"

    def refreshDueDates(self):
        for task in self.getTasksWidgets():
            task.refreshDueDatePresentation()

    def getColumnType(self):
        return self.column_type

    def setColumnType(self, column_type, emit_signal=True):
        if emit_signal and not self.ensureWritableForInteraction("column type editing"):
            return False
        normalized = normalizeColumnTypeId(column_type) or ""
        if normalized == self.column_type:
            return
        self.column_type = normalized
        self.refreshColumnFrameStyle()
        menu_bar = self.getMenuBarWidget()
        if menu_bar and hasattr(menu_bar, "refreshVisualStyle"):
            menu_bar.refreshVisualStyle()
        self.refreshDueDates()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCardVisualState"):
                task.applyCardVisualState(force=True)
        board = self.getBoard()
        if board and hasattr(board, "refreshDerivedState"):
            board.refreshDerivedState()
        if emit_signal:
            self.setNeedsSavingFlag()
            self.saveData.emit()
        return True

    def setAccentColor(self, color, emit_signal=True):
        if emit_signal and not self.ensureWritableForInteraction("column accent editing"):
            return False
        normalized = str(color or "").strip()
        if normalized == self.accent_color:
            return
        self.accent_color = normalized
        menu_bar = self.getMenuBarWidget()
        if menu_bar and hasattr(menu_bar, "setAccentColor"):
            menu_bar.setAccentColor(normalized)
        self.refreshColumnFrameStyle()
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCardVisualState"):
                task.applyCardVisualState(force=True)
        if emit_signal:
            self.setNeedsSavingFlag()
            self.saveData.emit()
        return True
    
    def getTasksWidgets(self):
        """ gets all task card widgets from this column's vbox"""
        return [
            wgt
            for wgt in getWidgetFromLayout(self.tasks_layout)
            if isinstance(wgt, (DraggableTask, TaskPreviewWidget))
        ]
    
    def getTasksData(self):
        """ gets content from collected DraggableTask Widgets """
        return [i.getData() for i in self.getTasksWidgets()]
        
    def getData(self):
        """ 
        converts content to a standard format:
        dict: column_name 
        dict: tasks
        
        Better to make it a class, I reckon. 
        """
        dict_ = {}
        dict_["column_id"] = self.column_id
        dict_["position"] = self.index_in_parent_layout
        dict_["column_name"] = self.title
        dict_["column_type"] = self.column_type
        dict_["accent_color"] = self.accent_color
        dict_["tasks"] = self.getTasksData()
        return dict_

    def setData(self, tasks: list, emit_signal=False):
        """ given a list of tasks, add it to this Column"""
        self.beginTaskBatchUpdate()
        try:
            for task in tasks:
                self.add_task(text=task, emit_signal=emit_signal)
        finally:
            self.endTaskBatchUpdate()
    
    # delete column
    #
    def deleteLater(self):
        # deleting each task before deleting self.
        for wgt in getWidgetFromLayout(self.layout()):
            if wgt:
                wgt.deleteLater()
        super().deleteLater()
    
    
    # --  Handlers --
    #
    def add_task(self, text="New Task", emit_signal=True):
        """ a task is added and SaveData signal is emitted. """
        return self.insertTaskAt(text, index=None, emit_signal=emit_signal)

    def addCardForEditing(self):
        """Request card creation, deferring until this board finishes hydration."""
        board = self.getBoard()
        panel = board._getOwningPanel() if board is not None else None
        if panel is not None:
            return panel.addCardToColumn(self)
        return self.createCardForEditing()

    def createCardForEditing(self):
        """Create a card immediately after the owning board is ready."""
        board = self.getBoard()
        if not self.ensureWritableForInteraction("card creation"):
            return False
        if board is not None:
            current = board._compact_expanded_card
            if current is not None and not sip.isdeleted(current) and current.isCompactEditing():
                current.leaveEditorMode()
            board.showColumns()
        card = self.add_task()
        if card is None or not card.enterEditorMode():
            return False
        card.getEditor().selectAll()
        if board is not None:
            board.refreshDerivedState()
            panel = board._getOwningPanel()
            if panel is not None:
                panel.revealCardEditor(card)
        return True

    def getBoard(self):
        parent_board = self.parentWidget()
        while parent_board and not hasattr(parent_board, "clearDropHighlights"):
            parent_board = parent_board.parentWidget()
        return parent_board

    def refreshColumnFrameStyle(self):
        self.setStyleSheet(
            getColumnFrameStyle(
                self.title,
                self._current_scale,
                drop_candidate=self.dropEnabled,
                drop_hovered=self.dropHovered,
                accent_color=self.getAccentColor(),
            )
        )

    def setDropCandidate(self, active: bool):
        active = bool(active)
        if self.dropEnabled == active and not active:
            self.dropHovered = False
        if self.dropEnabled == active:
            if not active and self.dropHovered:
                self.dropHovered = False
                self.refreshColumnFrameStyle()
            elif active:
                return
        self.dropEnabled = active
        if not active:
            self.dropHovered = False
        self.refreshColumnFrameStyle()

    def setDropHovered(self, active: bool):
        if not active and hasattr(self, "_drop_indicator"):
            self._drop_indicator.hide()
        active = bool(active) and self.dropEnabled
        if self.dropHovered == active:
            return
        self.dropHovered = active
        self.refreshColumnFrameStyle()

    def clearDropState(self):
        if hasattr(self, "_drop_indicator"):
            self._drop_indicator.hide()
        if not self.dropEnabled and not self.dropHovered:
            return
        self.dropEnabled = False
        self.dropHovered = False
        self.refreshColumnFrameStyle()

    def _canAcceptTaskDrop(self, event):
        if not event.mimeData().hasText():
            return False
        source = event.source()
        source_column = getattr(source, "parent_column", None)
        if source_column is None:
            return False
        source_board = source_column.getBoard() if hasattr(source_column, "getBoard") else None
        target_board = self.getBoard()
        if source_board is None or target_board is None or source_board != target_board:
            return False
        return True

    def _dropPlacement(self, drop_pos, source_task):
        """Map a drop beside a visible card to its position in the full stack."""
        candidates = [task for task in self.getTasksWidgets() if task is not source_task]
        visible = [(index, task) for index, task in enumerate(candidates) if not task.isHidden()]
        for index, card in visible:
            rect = card.geometry()
            if drop_pos.y() < rect.center().y():
                return index, rect.top() - 2
        if visible:
            index, card = visible[-1]
            return index + 1, card.geometry().bottom() + 2
        return len(candidates), self.getMenuBarWidget().geometry().bottom() + 3

    def _showDropIndicator(self, y):
        if not hasattr(self, "_drop_indicator"):
            self._drop_indicator = QWidget(self)
            self._drop_indicator.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._drop_indicator.setStyleSheet(f"background: {UI_COLORS['drag_hovered']};")
        self._drop_indicator.setGeometry(10, y, max(1, self.width() - 20), 2)
        self._drop_indicator.raise_()
        self._drop_indicator.show()

    def _reindexTasks(self):
        for index, task in enumerate(self.getTasksWidgets()):
            # Reordering only changes storage metadata.  Re-rendering every
            # QTextDocument here made a large-board hydration quadratic.
            task.task_data["position"] = index

    def moveCardHere(self, card, insert_index, *, record_undo=True, reveal=False):
        """Move a loaded card within its board and optionally record its original position."""
        source = card.parent_column
        board = self.getBoard()
        if (not isinstance(card, DraggableTask) or source.getBoard() is not board
                or not self.ensureWritableForInteraction("card move")):
            return False
        original_index = source.getTasksWidgets().index(card)
        task_id = card.getData()["task_id"]
        if source is self:
            if insert_index == original_index:
                return True
            self.tasks_layout.removeWidget(card)
            self.tasks_layout.insertWidget(insert_index, card)
        else:
            moved = self.insertTaskAt(card.getData(), index=insert_index, emit_signal=False)
            if moved is None:
                return False
            card.deleteAll()
            source._reindexTasks()
            source.setNeedsSavingFlag()
            source.updateEmptyState()
        self._reindexTasks()
        self.setNeedsSavingFlag()
        self.saveData.emit()
        self.updateEmptyState()
        board.refreshDerivedState()
        panel = board._getOwningPanel()
        if record_undo and panel is not None:
            panel.registerCardMoveUndo(board, source, self, task_id, original_index)
        if reveal and panel is not None and source is not self:
            if moved.isVisible():
                panel.revealColumnControl(self, moved)
                moved.setFocus(Qt.OtherFocusReason)
            else:
                panel.showCardHiddenByFilters()
        return True

    def dragEnterEvent(self, event):
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):
        if not self._canAcceptTaskDrop(event):
            event.ignore()
            return
        board = self.getBoard()
        source = event.source()
        board.activateDropCandidates(source_column=source.parent_column)
        board.setHoveredDropColumn(self)
        _, y = self._dropPlacement(event.pos(), source)
        self._showDropIndicator(y)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        board = self.getBoard()
        if board:
            board.setHoveredDropColumn(None)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        board = self.getBoard()
        if self._canAcceptTaskDrop(event):
            card = event.source()
            index, _ = self._dropPlacement(event.pos(), card)
            if self.moveCardHere(card, index):
                event.acceptProposedAction()
            else:
                event.ignore()
        else:
            event.ignore()
        if board:
            board.clearDropHighlights()

    def setShowArchived(self, show_archived):
        self.show_archived = bool(show_archived)
        for task in self.getTasksWidgets():
            if hasattr(task, "setShowArchived"):
                task.setShowArchived(self.show_archived)
        self.updateEmptyState()
