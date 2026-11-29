from PyQt5.QtWidgets import (
    QWidget, QToolButton, QPushButton, QFrame, QSizePolicy, QLabel, QMenu, QWidgetAction, QGridLayout
)
from PyQt5.QtCore import pyqtSignal, Qt, QPoint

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


class ColumnAccentPicker(QPushButton):
    colorSelected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = ""
        self._scale = DEFAULT_MENU_SCALE
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Select column accent")
        self.menu = QMenu(self)
        self.clicked.connect(self.showPicker)
        self.applyMenuScale(self._scale)

    def applyMenuScale(self, scale):
        self._scale = clampMenuScale(scale)
        size = max(16, int(round(17 * self._scale)))
        self.setFixedSize(size, size)
        self.setStyleSheet(getAccentPickerButtonStyle(self._color))
        self._rebuildMenu()

    def setColor(self, color):
        self._color = str(color or "").strip()
        self.setStyleSheet(getAccentPickerButtonStyle(self._color))
        self._rebuildMenu()

    def showPicker(self):
        self.menu.popup(self.mapToGlobal(QPoint(0, self.height() + 2)))

    def _rebuildMenu(self):
        self.menu.clear()
        self.menu.setStyleSheet(getPopupMenuStyle(self._scale))
        host = QWidget(self.menu)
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
        action = QWidgetAction(self.menu)
        action.setDefaultWidget(host)
        self.menu.addAction(action)

    def _selectColor(self, color):
        self.menu.close()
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
    def __init__(self, parent, title = None, disable_add_task=False):
        """ 
        parent = DroppableColumn
        CRUD Actions sends a NeedsSaving signal.
        disable_add_task -> set: does not add +Task button to specific column.
        
        """
        super().__init__(parent)
        setWidgetName(self, NAME_COLUMNMENUBAR)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.disable_add_task = disable_add_task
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
        self.delete_button = QPushButton("Delete", self)
        self.delete_button.setProperty("actionRole", "danger")
        self.delete_button.setToolTip("Delete this column and its cards.")
        self.hbox.addWidget(self.title_label, 1)
        self.count_label = QLabel("0", self)
        self.count_label.setToolTip("Visible cards in this column")
        self.hbox.addWidget(self.count_label)
        self.more_button = QToolButton(self)
        self.more_button.setText("⋮")
        self.more_button.setToolTip("Column actions")
        self.more_button.setPopupMode(QToolButton.InstantPopup)
        self.more_menu = QMenu(self.more_button)
        self.color_action = self.more_menu.addAction("Column color…")
        self.color_action.triggered.connect(self.accent_picker.showPicker)
        self.delete_action = self.more_menu.addAction("Delete column…")
        self.delete_action.triggered.connect(self.delete_button.click)
        self.more_button.setMenu(self.more_menu)
        self.accent_picker.hide()
        self.delete_button.hide()
        if not self.disable_add_task:
            self.add_task_button = QPushButton("+")
            self.add_task_button.setProperty("actionRole", "primary")
            self.add_task_button.setToolTip("Add a card to this column.")
            self.hbox.addWidget(self.add_task_button)

        self.hbox.addWidget(self.more_button)

    def _effectiveAccentColor(self):
        parent = self.parent()
        if parent and hasattr(parent, "getAccentColor"):
            return str(parent.getAccentColor() or "").strip()
        return self._accent_color

    def refreshVisualStyle(self):
        self.setStyleSheet(getColumnMenuBarStyle(self._current_scale, self._effectiveAccentColor()))
        self.title_label.setStyleSheet(getColumnTitleStyle(self._current_scale))

    def applyMenuScale(self, scale):
        self._current_scale = clampMenuScale(scale)
        metrics = getMenuMetrics(self._current_scale)
        self.hbox.setSpacing(max(6, int(round(6 * self._current_scale))))
        self.hbox.setContentsMargins(
            metrics["column_padding_x"],
            metrics["column_padding_y"],
            metrics["column_padding_x"],
            metrics["column_padding_y"],
        )
        header_height = max(
            metrics["column_button_height"] + (metrics["column_padding_y"] * 2),
            metrics["column_title_font"] + 22,
        )
        self.setMinimumHeight(header_height)
        self.setMaximumHeight(header_height)
        self.title_label.setMinimumHeight(header_height)
        self.title_label.setMaximumHeight(header_height)
        self.refreshVisualStyle()
        self.accent_picker.applyMenuScale(self._current_scale)
        self.delete_button.setMinimumWidth(max(58, int(round(66 * self._current_scale))))
        if hasattr(self, "add_task_button"):
            self.add_task_button.setFixedWidth(max(26, int(round(28 * self._current_scale))))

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
        self.accent_picker.setEnabled(not read_only)
        self.delete_button.setEnabled(not read_only)
        self.delete_action.setEnabled(not read_only)
        self.color_action.setEnabled(not read_only)
        if hasattr(self, "add_task_button"):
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
            
    def addTaskHandler(self, handler):
        if hasattr(self, "add_task_button"):
            self.add_task_button.clicked.connect(lambda _: handler())

    def deleteColumnHandler(self, handler):
        self.delete_button.clicked.connect(handler)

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
        self.title                  = title
        self.column_id              = generateColumnId()
        self.index_in_parent_layout = index_in_parent_layout
        self.can_add_tasks          = index_in_parent_layout == 0
        self.column_type            = normalizeColumnTypeId(column_type) or ""
        self.accent_color          = str(accent_color or "").strip()
        self._current_column_width = None
        self._current_scale = self.app.getMenuScale()
        self._empty_state_visible = None
        self._task_batch_depth = 0
        self._task_batch_refresh_pending = False
        self.show_archived = False
        self.dropEnabled = False
        self.dropHovered = False
        #
        # if this flag is set, then whole board containing this column will be saved.
        self.needs_saving = False
        
        self.base_layout = vBoxTop(spacing=0, no_margin=True)
        self.setLayout(self.base_layout)
        self.initMenuBar(title, remove_callback)
        self.initTasksUi()
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        # 
        if tasks:
            self.setData(tasks)
        self.applyMenuScale(self.app.getMenuScale())
        self.refreshColumnFrameStyle()
        
    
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
        menu_bar = self.getMenuBarWidget()
        if menu_bar and hasattr(menu_bar, "setReadOnlyState"):
            menu_bar.setReadOnlyState(read_only)
        for task in self.getTasksWidgets():
            if hasattr(task, "applyReadOnlyState"):
                task.applyReadOnlyState(read_only)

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
        if not self.can_add_tasks:
            menu_bar = KanbanColumnMenuBar(parent=self, title=title, disable_add_task=True)
        else:
            menu_bar = KanbanColumnMenuBar(parent=self, title=title, disable_add_task=False)
            menu_bar.addTaskHandler(self.add_task)
        menu_bar.deleteColumnHandler(lambda: remove_callback(self) if remove_callback else None)
        # set needsSaving if CRUD happens on TitleBar on Column
        # will be saved under new name.
        menu_bar.needsSaving.connect(self.setNeedsSavingFlag)
        menu_bar.accentChanged.connect(self.setAccentColor)
        menu_bar.setAccentColor(self.accent_color)
        self.base_layout.addWidget(menu_bar, stretch=10)        

    def initTasksUi(self):
        self.tasks_layout = vBoxTop(spacing=8, no_margin=True, l=10, r=10, t=8, b=8)
        self.base_layout.addLayout(self.tasks_layout, stretch=90)
        self.empty_state = self.buildEmptyState()
        self.base_layout.addWidget(self.empty_state)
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
        self.empty_state_add_btn.setVisible(self.can_add_tasks)
        self.empty_state_add_btn.setStyleSheet(getTaskActionButtonStyle(self._current_scale))
        if self.can_add_tasks:
            self.empty_state_add_btn.clicked.connect(lambda _: self.add_task())
        layout.addWidget(self.empty_state_add_btn, alignment=Qt.AlignCenter)
        container.setLayout(layout)
        container.setStyleSheet(
            "background: transparent; border: none;"
        )
        return container

    def updateEmptyState(self):
        visible_tasks = [task for task in self.getTasksWidgets() if not task.isHidden()]
        header = self.getMenuBarWidget()
        if header is not None and hasattr(header, "count_label"):
            header.count_label.setText(str(len(visible_tasks)))
        should_show = len(visible_tasks) == 0
        if self._empty_state_visible == should_show:
            return
        self._empty_state_visible = should_show
        self.empty_state.setVisible(should_show)
        if should_show:
            self.empty_state.raise_()
        self.scheduleColumnRelayout()

    def scheduleColumnRelayout(self):
        board = self.getBoard()
        if board and hasattr(board, "scheduleLayoutRefresh"):
            board.scheduleLayoutRefresh()

    def applyMenuScale(self, scale):
        scale = clampMenuScale(scale)
        self._current_scale = scale
        metrics = getMenuMetrics(scale)
        inner_width = None
        if self._current_column_width:
            inner_width = max(
                1,
                self._current_column_width
                - self.tasks_layout.contentsMargins().left()
                - self.tasks_layout.contentsMargins().right(),
            ) if hasattr(self, "tasks_layout") else max(1, self._current_column_width)
        if self.base_layout:
            self.base_layout.setSpacing(0)
        if hasattr(self, "tasks_layout"):
            self.tasks_layout.setSpacing(max(7, int(round(8 * scale))))
            side = max(8, metrics["column_padding_x"] - 1)
            top = max(6, metrics["column_padding_y"] + 1)
            bottom = max(8, metrics["column_padding_y"] + 2)
            self.tasks_layout.setContentsMargins(side, top, side, bottom)
            if self._current_column_width:
                inner_width = max(
                    1,
                    self._current_column_width
                    - self.tasks_layout.contentsMargins().left()
                    - self.tasks_layout.contentsMargins().right(),
                )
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
        self.refreshColumnFrameStyle()

    def applyCardFontScale(self, scale):
        for task in self.getTasksWidgets():
            if hasattr(task, "applyCardFontScale"):
                task.applyCardFontScale(scale)

    def applyAdaptiveWidth(self, width, scale):
        width = max(1, int(width))
        self._current_column_width = width
        self._current_scale = clampMenuScale(scale)
        self.setMinimumWidth(width)
        self.setMaximumWidth(width)
        inner_width = max(1, width - self.tasks_layout.contentsMargins().left() - self.tasks_layout.contentsMargins().right())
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

    def applySearchFilter(self, query, show_archived=False, priority_filter="", due_filter=""):
        self.show_archived = bool(show_archived)
        normalized = (query or "").strip().lower()
        has_meta_filter = bool(priority_filter or due_filter)
        if not normalized and not has_meta_filter:
            self.setVisible(True)
            for task in self.getTasksWidgets():
                task.applySearchFilter("", self.show_archived, "", "")
            self.updateEmptyState()
            return True

        title_matches = bool(normalized) and (normalized in self.title.lower())
        task_matches = False
        for task in self.getTasksWidgets():
            task_visible = task.applySearchFilter(
                normalized,
                self.show_archived,
                priority_filter,
                due_filter,
            )
            task_matches = task_matches or task_visible

        column_visible = title_matches or task_matches
        self.setVisible(column_visible)
        self.updateEmptyState()
        return column_visible
    
    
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
        if self._current_column_width:
            inner_width = max(
                1,
                self._current_column_width
                - self.tasks_layout.contentsMargins().left()
                - self.tasks_layout.contentsMargins().right(),
            )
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
        active = bool(active) and self.dropEnabled
        if self.dropHovered == active:
            return
        self.dropHovered = active
        self.refreshColumnFrameStyle()

    def clearDropState(self):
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

    def _calculateInsertIndex(self, drop_pos, source_task=None):
        tasks = self.getTasksWidgets()
        candidates = [task for task in tasks if task is not source_task]
        if not candidates:
            return 0
        drop_y = drop_pos.y()
        for index, task in enumerate(candidates):
            midpoint = task.geometry().top() + (task.height() / 2.0)
            if drop_y < midpoint:
                return index
        return len(candidates)

    def _reindexTasks(self):
        for index, task in enumerate(self.getTasksWidgets()):
            # Reordering only changes storage metadata.  Re-rendering every
            # QTextDocument here made a large-board hydration quadratic.
            task.task_data["position"] = index

    def _moveTaskWithinColumn(self, task_widget, insert_index):
        if not self.ensureWritableForInteraction("card move"):
            return
        tasks = self.getTasksWidgets()
        if task_widget not in tasks:
            return
        self.tasks_layout.removeWidget(task_widget)
        self.tasks_layout.insertWidget(insert_index, task_widget)
        self._reindexTasks()
        self.setNeedsSavingFlag()
        board = self.getBoard()
        if board and hasattr(board, "scheduleDerivedStateRefresh"):
            board.scheduleDerivedStateRefresh(delay_ms=0)
        self.saveData.emit()
        self.updateEmptyState()
    
    ## -- Events --     
    def dragEnterEvent(self, event):
        if not self._canAcceptTaskDrop(event):
            event.ignore()
            return
        board = self.getBoard()
        source_column = getattr(event.source(), "parent_column", None)
        if board:
            board.activateDropCandidates(source_column=source_column)
            board.setHoveredDropColumn(self)
        event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if not self._canAcceptTaskDrop(event):
            event.ignore()
            return
        board = self.getBoard()
        source_column = getattr(event.source(), "parent_column", None)
        if board:
            board.activateDropCandidates(source_column=source_column)
            board.setHoveredDropColumn(self)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        board = self.getBoard()
        if board:
            board.setHoveredDropColumn(None)
        super().dragLeaveEvent(event)
    
    def dropEvent(self, event):
        if not self.ensureWritableForInteraction("card move"):
            event.ignore()
            return
        board = self.getBoard()
        if not self._canAcceptTaskDrop(event):
            if board:
                board.clearDropHighlights()
            event.ignore()
            return
        source_task = event.source()
        source_column = source_task.parent_column if hasattr(source_task, "parent_column") else None
        insert_index = self._calculateInsertIndex(event.pos(), source_task=source_task)
        if source_column == self:
            self._moveTaskWithinColumn(source_task, insert_index)
            if board:
                board.clearDropHighlights()
            event.acceptProposedAction()
            return

        _, task_data = getTitleNTextFromMimeDataFromDraggableTask(event)
        self.insertTaskAt(task_data, index=insert_index, emit_signal=True)
        self.setNeedsSavingFlag()
        source_task.deleteAll()
        if source_column:
            source_column._reindexTasks()
            source_column.setNeedsSavingFlag()
        if board:
            board.clearDropHighlights()
        event.acceptProposedAction()

    def setShowArchived(self, show_archived):
        self.show_archived = bool(show_archived)
        for task in self.getTasksWidgets():
            if hasattr(task, "setShowArchived"):
                task.setShowArchived(self.show_archived)
        self.updateEmptyState()
