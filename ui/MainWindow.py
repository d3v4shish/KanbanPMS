import os
import shutil

from PyQt5.QtCore import Qt, QDate, QRect, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices
from PyQt5.QtWidgets import (
    QApplication,
    QAction,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QProgressDialog,
    QStackedWidget,
    QSystemTrayIcon,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QInputDialog,
)

from .utils import *
from .CustomWidget import *
from .KanbanApp import *
from .OnboardingTour import OnboardingTour
from common import (
    APP_NAME,
    ARCHIVED_CATEGORY_NAME,
    BackupService,
    createDirectoryIfNotExists,
    validate_portable_path_segment,
)
from common.board_transfer import planBoardMove, planBoardRestore
from common.locking import acquire_category_lock, release_category_lock


class BackupWorker(QThread):
    completed = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)
    skipped = pyqtSignal(str)

    def __init__(self, backup_service, reason, parent=None):
        super().__init__(parent)
        self.backup_service = backup_service
        self.reason = str(reason or "scheduled")

    def run(self):
        try:
            target = self.backup_service.createBackup(reason=self.reason, flush=False)
        except Exception as exc:
            self.failed.emit(self.reason, str(exc))
            return
        if target:
            self.completed.emit(self.reason, target)
        else:
            self.skipped.emit(self.reason)


class CategoryButtons(QWidget):
    clickedFolder = pyqtSignal(str)
    addCategoryRequested = pyqtSignal()

    def __init__(self, parent, app, folders):
        super().__init__()
        setWidgetName(self, NAME_CATEGORYBUTTONS)
        self.app = app
        self.folders = list(folders)
        self.buttons = []
        self.selected_folder = None
        self.initUi()
        self.addHandler()
        self.applyMenuScale(self.app.getMenuScale())
        self.app.registerMenuScaleListener(self.applyMenuScale)
        self.app.registerThemeListener(self.applyTheme)
        self.app.registerStylePresetListener(self.applyStylePreset)
        self.app.registerUiFontScaleListener(self.applyUiFontScale)
        self.app.registerUiTextColorListener(self.applyUiTextColor)

    def initUi(self):
        self.vbox = QVBoxLayout()
        self.vbox.setContentsMargins(10, 12, 10, 10)
        self.vbox.setSpacing(10)

        self.lbl_categories = QLabel("Categories")
        self.category_scroll = QScrollArea(self)
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.category_scroll.setFrameShape(QScrollArea.NoFrame)
        self.category_host = QWidget()
        self.buttons_layout = QVBoxLayout(self.category_host)
        self.buttons_layout.setAlignment(Qt.AlignTop)
        self.category_scroll.setWidget(self.category_host)
        self.buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.buttons_layout.setSpacing(6)

        self.btn_add_category = QPushButton("New Category")
        self.btn_add_category.setToolTip("Create a new category for grouping boards.")
        self.btn_add_category.setCursor(Qt.PointingHandCursor)
        self.buttons_layout.addWidget(self.btn_add_category)
        self.vbox.addWidget(self.lbl_categories)
        self.vbox.addWidget(self.category_scroll, 1)
        self.setLayout(self.vbox)

        for folder in self.folders:
            self._createCategoryButton(folder)

    def addHandler(self):
        self.btn_add_category.clicked.connect(lambda _: self.addCategoryRequested.emit())

    def _createCategoryButton(self, folder):
        button = SelectableButton(folder)
        button.setToolTip(f'Open "{folder}" category.')
        button.clickedButton.connect(self.selectAndEmit)
        self.buttons.append(button)
        add_index = self.buttons_layout.indexOf(self.btn_add_category)
        if add_index >= 0:
            self.buttons_layout.insertWidget(add_index, button)
        else:
            self.buttons_layout.addWidget(button)
        return button

    def _getButton(self, folder):
        for btn in self.buttons:
            if btn.text() == folder:
                return btn
        return None

    def selectAndEmit(self, folder):
        self.selected_folder = folder
        for btn in self.buttons:
            if btn.text() != folder:
                btn.deselectButton()
        self.clickedFolder.emit(folder)

    def clickDefault(self):
        if self.buttons:
            self.buttons[0].click()

    def selectFolder(self, folder):
        button = self._getButton(folder)
        if button is None:
            return False
        button.click()
        return True

    def addCategory(self, folder, select=False):
        self.folders.append(folder)
        button = self._createCategoryButton(folder)
        button.applyMenuScale(self.app.getMenuScale())
        if select:
            button.click()
        elif self.selected_folder is None:
            self.selected_folder = folder

    def removeCategory(self, folder):
        button = self._getButton(folder)
        if button is None:
            return False
        self.folders = [item for item in self.folders if item != folder]
        self.buttons_layout.removeWidget(button)
        self.buttons.remove(button)
        if self.selected_folder == folder:
            self.selected_folder = None
        button.deleteLater()
        return True

    def applyMenuScale(self, scale):
        for btn in self.buttons:
            btn.applyMenuScale(scale)
        self.lbl_categories.setStyleSheet(getSidebarSectionLabelStyle(scale))
        self.vbox.setSpacing(6)
        self.btn_add_category.setStyleSheet(getClassicCategoryRowStyle(clampMenuScale(scale), action=True))
        icon_size = max(14, round(16 * clampMenuScale(scale)))
        applyIcon(self.btn_add_category, "add", icon_size, color=getIconTint(role="primary"))
        self.buttons_layout.setSpacing(max(4, round(4 * clampMenuScale(scale))))

    def applyTheme(self, _theme):
        self.applyMenuScale(self.app.getMenuScale())

    def applyStylePreset(self, _style_preset):
        self.applyMenuScale(self.app.getMenuScale())

    def applyUiFontScale(self, _scale):
        self.applyMenuScale(self.app.getMenuScale())

    def applyUiTextColor(self, _color):
        self.applyMenuScale(self.app.getMenuScale())


class MainWindow(QWidget):
    BACKUP_INTERVAL_MS = 15 * 60 * 1000

    def __init__(self, parent, app):
        super().__init__()

        initial_geometry = self.getInitialWindowGeometry()

        initWindow(
            self,
            name=NAME_MAINWINDOW,
            title="stacked-kanban",
            window_title=APP_NAME,
            x=initial_geometry.x(),
            y=initial_geometry.y(),
            w=initial_geometry.width(),
            h=initial_geometry.height(),
        )
        self.log = app.getLogger()
        self.app = app
        self.categories = app.getConfig().getCategories()
        self.right_panels = {}
        self._chrome_panel = None
        self.backup_timer = None
        self.backup_service = None
        self._backup_worker = None
        self._backup_followup_pending = False
        self._force_quit = False
        self._shutdown_started = False
        self.tray_icon = None
        self.tray_menu = None
        self.onboarding_tour = None
        self._onboarding_auto_started = False
        self._suppress_onboarding_tour = False
        self._compact_layout = False
        self._sidebar_visible_before_compact = True
        self.reconcileCategoriesFromDisk()
        self.ensureCategoryExists(ARCHIVED_CATEGORY_NAME)

        self.initUi()
        self.initTrayIntegration()
        self.initCategoryBtnsUi()
        self.initBackupService()
        self.app.registerThemeListener(self.applyTheme)
        self.app.registerStylePresetListener(self.applyStylePreset)
        self.app.registerUiFontScaleListener(self.applyUiFontScale)
        self.app.registerUiTextColorListener(self.applyUiTextColor)
        self.app.registerBackupDirectoryListener(self.applyBackupDirectory)
        if hasattr(self.app, "registerDesktopIntegrationListener"):
            self.app.registerDesktopIntegrationListener(self.applyDesktopIntegration)
        self.applyWindowChrome()
        self.applyResponsiveLayout(self.width())
        self._last_due_date = QDate.currentDate()
        self._due_date_timer = QTimer(self)
        self._due_date_timer.timeout.connect(self._checkDueDateRollover)
        self._due_date_timer.start(60_000)

    def _checkDueDateRollover(self):
        """Update loaded panels once when the local calendar day changes."""
        today = QDate.currentDate()
        if today == self._last_due_date:
            return
        self._last_due_date = today
        for panel in self.right_panels.values():
            panel.refreshDueDates()

    @staticmethod
    def getInitialWindowGeometry():
        """Return a centered, screen-safe first-launch window geometry."""
        screen = QApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1300, 700)
        available = screen.availableGeometry()
        width = max(1, available.width() - 32)
        height = min(960, max(1, available.height() - 80))
        return QRect(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height) // 2),
            width,
            height,
        )

    def initSplitter(self):
        self.splitter = MinimizableSplitter(parent=self, orientation=Qt.Horizontal)
        self.splitter.addWidget(self.wgt_left)
        self.splitter.addWidget(self.right_stack)
        self.splitter.initializeSizes()
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.splitterMoved.connect(self._sidebarMoved)
        self._sidebar_init_timer = QTimer(self)
        self._sidebar_init_timer.setSingleShot(True)
        self._sidebar_init_timer.timeout.connect(self._initializeSidebarWidth)
        self._sidebar_init_timer.start(0)

    def _initializeSidebarWidth(self):
        """Apply the initial width after layout, with window-owned timer lifetime."""
        width = SIDEBAR_OPEN_WIDTH if self.splitter.left_visible else 0
        self.splitter.setSizes([width, max(1, self.width() - width)])
        self._syncCategoryPicker()

    def isCompactLayout(self):
        return self._compact_layout

    def applyResponsiveLayout(self, width=None):
        available_width = int(self.width() if width is None else width)
        compact = available_width <= COMPACT_LAYOUT_MAX_WIDTH
        if compact == self._compact_layout:
            return
        self._compact_layout = compact
        if compact:
            self._sidebar_visible_before_compact = self.splitter.left_visible
            if self.splitter.left_visible:
                self.splitter.toggleLeftPanel()
        elif self._sidebar_visible_before_compact and not self.splitter.left_visible:
            self.splitter.toggleLeftPanel()
        for panel in self.right_panels.values():
            if hasattr(panel, "setCompactLayout"):
                panel.setCompactLayout(compact)
        self._syncCategoryPicker()

    def _sidebarMoved(self, *_):
        self.splitter.left_visible = self.splitter.sizes()[0] > 0
        self._syncCategoryPicker()

    def _syncCategoryPicker(self):
        panel = self.currentKanbanPanel()
        if panel is not None:
            panel.setCategoryPickerVisible(not self.splitter.left_visible or self.splitter.sizes()[0] == 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.applyResponsiveLayout(event.size().width())

    def initLeft(self):
        self.left_panel = QVBoxLayout()
        self.left_panel.setContentsMargins(0, 0, 0, 0)
        self.left_panel.setSpacing(8)
        self.wgt_left = QWidget()
        self.wgt_left.setLayout(self.left_panel)
        self.wgt_left.setMinimumWidth(SIDEBAR_OPEN_WIDTH)
        self.wgt_left.setMaximumWidth(320)
        self.wgt_left.setStyleSheet(getSidebarContainerStyle())

    def initRight(self):
        self.right_stack = QStackedWidget(self)
        self.right_panel = None
        self.right_stack.setStyleSheet(getPanelContainerStyle())

    def initUi(self):
        self.outer_layout = QVBoxLayout()
        self.outer_layout.setContentsMargins(0, 0, 0, 0)
        self.outer_layout.setSpacing(0)
        self.main_layout = QHBoxLayout()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        self.initLeft()
        self.initRight()
        self.initSplitter()
        self.workspace_header = QVBoxLayout()
        self.workspace_header.setSpacing(0)
        self.outer_layout.addLayout(self.workspace_header)
        self.outer_layout.addLayout(self.main_layout, 1)
        self.workspace_footer = QVBoxLayout()
        self.outer_layout.addLayout(self.workspace_footer)
        self.setLayout(self.outer_layout)
        self.main_layout.addWidget(self.splitter)

    def isTrayAvailable(self):
        return QSystemTrayIcon.isSystemTrayAvailable()

    def canHideToTray(self):
        return self.tray_icon is not None and self.isTrayAvailable()

    def initTrayIntegration(self):
        if self.tray_icon is not None or not self.isTrayAvailable():
            return bool(self.tray_icon)
        self.tray_icon = QSystemTrayIcon(getApplicationIcon(), self)
        self.tray_icon.setToolTip(APP_NAME)
        self.tray_menu = QMenu(self)
        self.action_tray_show = QAction("Show", self.tray_menu)
        self.action_tray_hide = QAction("Hide", self.tray_menu)
        self.action_tray_quit = QAction("Quit", self.tray_menu)
        self.tray_menu.addAction(self.action_tray_show)
        self.tray_menu.addAction(self.action_tray_hide)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.action_tray_quit)
        self.tray_icon.setContextMenu(self.tray_menu)
        self.action_tray_show.triggered.connect(self.showFromTray)
        self.action_tray_hide.triggered.connect(self.hideToTray)
        self.action_tray_quit.triggered.connect(self.requestQuit)
        self.tray_icon.activated.connect(self._onTrayActivated)
        self.tray_icon.show()
        self.syncTrayActions()
        return True

    def syncTrayActions(self):
        if self.tray_icon is None:
            return
        visible = self.isVisible()
        self.action_tray_show.setEnabled(not visible)
        self.action_tray_hide.setEnabled(visible)

    def _onTrayActivated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.isVisible():
                self.hideToTray()
            else:
                self.showFromTray()

    def showFromTray(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.syncTrayActions()

    def hideToTray(self):
        if not self.canHideToTray():
            return False
        self.hide()
        self.syncTrayActions()
        return True

    def requestQuit(self):
        self._force_quit = True
        accepted = self.close()
        self._force_quit = False
        if accepted and QApplication.instance() is not None:
            QApplication.instance().quit()

    def initCategoryBtnsUi(self):
        self.btns_category = CategoryButtons(folders=self.categories, parent=self, app=self.app)
        self.left_panel.addWidget(self.btns_category, 1)
        self.btns_category.clickedFolder.connect(lambda folder: self.handlerButtonClick(folder))
        self.btns_category.addCategoryRequested.connect(self.addCategory)
        self.btns_category.clickDefault()
        self.applyMenuScale(self.app.getMenuScale())
        self.app.registerMenuScaleListener(self.applyMenuScale)

    def initBackupService(self):
        self.rebuildBackupService()
        if self.backup_timer is None:
            self.backup_timer = QTimer(self)
            self.backup_timer.timeout.connect(self.runScheduledBackup)
        self.backup_timer.start(self.BACKUP_INTERVAL_MS)

    def _backupConfigFiles(self):
        config = self.app.getConfig()
        return [
            {"path": config.config_path.filename(), "archive_name": "config.json"},
            {"path": config.getStylesFilePath(), "archive_name": "styles.qss"},
            {"path": config.getMdCssFilePath(), "archive_name": "markdown.css"},
        ]

    def rebuildBackupService(self):
        self.backup_service = BackupService(
            data_root=self.app.getDataDirectory(),
            backup_dir=self.app.getBackupDirectory(),
            config_files=self._backupConfigFiles(),
            logger=self.log,
            flush_callback=self.flushAllPanelsForBackup,
        )
        self.syncBackupStatusFromDisk()

    def syncBackupStatusFromDisk(self):
        if self.backup_service is None:
            self.app.clearBackupStatus()
            return
        latest_backup = self.backup_service.latestBackupPath()
        if latest_backup:
            self.app.setBackupStatusFromArchive(latest_backup, reason="existing")
            return
        self.app.clearBackupStatus()

    def getOrCreatePanel(self, directory):
        panel = self.right_panels.get(directory)
        if panel:
            return panel
        data_dir = self.app.getDataDirectory()
        final_dir = os.path.join(data_dir, directory)
        panel = KanbanApp(parent=self, app=self.app, directory=final_dir)
        panel.setCompactLayout(self.isCompactLayout())
        panel.boardLoadCompleted.connect(lambda _panel=panel: self.maybeStartOnboardingTour(_panel))
        self.right_panels[directory] = panel
        self.right_stack.addWidget(panel)
        return panel

    def syncWorkspaceChrome(self):
        """Move the active category's existing controls into the shared window."""
        target = self.right_panel
        if target is self._chrome_panel:
            return
        if self._chrome_panel is not None:
            self._chrome_panel.unmountWorkspaceChrome()
        self._chrome_panel = target
        if target is not None:
            target.mountWorkspaceChrome(self, self.workspace_header, self.workspace_footer)
        self._syncCategoryPicker()

    def handlerButtonClick(self, directory):
        target = self.getOrCreatePanel(directory)
        if self.right_panel is not None and self.right_panel is not target:
            self.right_panel._pending_add_board_id = None
        self.right_panel = target
        self.right_stack.setCurrentWidget(self.right_panel)
        self.syncWorkspaceChrome()
        self._scheduleOwnedCallback(0, lambda panel=self.right_panel: self.maybeStartOnboardingTour(panel))

    def currentKanbanPanel(self):
        panel = self.right_panel
        if panel is None and hasattr(self, "right_stack"):
            panel = self.right_stack.currentWidget()
        return panel if isinstance(panel, KanbanApp) else None

    def _categoryListTarget(self):
        buttons = getattr(getattr(self, "btns_category", None), "buttons", [])
        selected = getattr(getattr(self, "btns_category", None), "selected_folder", "")
        if selected and hasattr(self.btns_category, "_getButton"):
            selected_button = self.btns_category._getButton(selected)
            if selected_button is not None:
                return selected_button
        return buttons[0] if buttons else getattr(getattr(self, "btns_category", None), "lbl_categories", None)

    def _panelWidget(self, name):
        panel = self.currentKanbanPanel()
        return getattr(panel, name, None) if panel is not None else None

    def _menuTourTarget(self, name):
        """Return the active category's menu heading in tour-overlay coordinates."""
        bar = self._panelWidget("menu_bar")
        menu = self._panelWidget(name)
        if bar is None or menu is None or not bar.isVisible():
            return None
        rect = bar.actionGeometry(menu.menuAction())
        return QRect(bar.mapTo(self, rect.topLeft()), rect.size())

    def _addCardTourTarget(self):
        panel = self.currentKanbanPanel()
        if panel is None:
            return None
        target = panel.firstAddCardTarget() if hasattr(panel, "firstAddCardTarget") else None
        return target or getattr(panel, "btn_add_board_toolbar", None)

    def _statusTourTarget(self):
        panel = self.currentKanbanPanel()
        if panel is None:
            return None
        return getattr(panel, "lbl_save_status", None) or getattr(panel, "lbl_backup_status", None)

    def _onboardingSteps(self):
        return [
            {
                "title": "Categories",
                "body": "Categories group related boards. Select one in the left sidebar to switch workspaces.",
                "target": self._categoryListTarget,
            },
            {
                "title": "Add A Category",
                "body": "Use this button to create another category for a new project, area, or priority group.",
                "target": lambda: getattr(getattr(self, "btns_category", None), "btn_add_category", None),
            },
            {
                "title": "Add A Board",
                "body": "Create a board in the current category from the toolbar or File menu.",
                "target": lambda: self._panelWidget("btn_add_board_toolbar"),
            },
            {
                "title": "Add Cards",
                "body": "Use Add Card in the first column or select Add card here from any column menu. Ctrl+Shift+N uses the focused column or board.",
                "target": self._addCardTourTarget,
            },
            {
                "title": "Search And Filters",
                "body": "Search across boards, columns, and cards, then narrow the view by priority or due date.",
                "target": lambda: self._panelWidget("input_search"),
            },
            {
                "title": "Settings",
                "body": "Open Style, then Settings, to change appearance, workspace, backup, and advanced options.",
                "target": lambda: self._menuTourTarget("style_menu"),
            },
            {
                "title": "Save And Backup Status",
                "body": "Check save, lock, and backup status for the current category here.",
                "target": self._statusTourTarget,
            },
            {
                "title": "Help",
                "body": "Use Help > Start Tour whenever you want to replay this walkthrough.",
                "target": lambda: self._menuTourTarget("help_menu"),
            },
        ]

    def _scheduleOwnedCallback(self, delay_ms, callback):
        """Cancel a delayed UI callback when this window is destroyed.

        The child timer deletes itself after firing. Unlike a static singleShot
        with a lambda, its lifetime cannot outlast the wrapped Qt window.
        """
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(callback)
        timer.timeout.connect(timer.deleteLater)
        timer.start(delay_ms)

    def maybeStartOnboardingTour(self, panel=None):
        if self._onboarding_auto_started or getattr(self, "_suppress_onboarding_tour", False):
            return False
        if not getattr(self.app, "shouldShowOnboardingTour", lambda: False)():
            return False
        panel = panel or self.currentKanbanPanel()
        if panel is None or getattr(panel, "_is_loading", False):
            return False
        if not self.isVisible():
            self._scheduleOwnedCallback(150, lambda: self.maybeStartOnboardingTour(panel))
            return False
        self._onboarding_auto_started = True
        self._scheduleOwnedCallback(250, lambda: self.startOnboardingTour(manual=False))
        return True

    def startOnboardingTour(self, manual=False):
        if self.onboarding_tour is not None:
            if self.onboarding_tour.isActive():
                self.onboarding_tour.raise_()
                return True
            self.onboarding_tour.deleteLater()
            self.onboarding_tour = None
        tour = OnboardingTour(
            self,
            self._onboardingSteps(),
            scale_provider=lambda: self.app.getMenuScale(),
        )
        self.onboarding_tour = tour
        tour.closed.connect(lambda _manual=manual, _tour=tour: self._onOnboardingTourClosed(_tour))
        if not tour.start():
            if self.onboarding_tour is tour:
                self.onboarding_tour = None
            tour.deleteLater()
            return False
        return True

    def _onOnboardingTourClosed(self, tour):
        if hasattr(self.app, "markOnboardingTourCompleted"):
            self.app.markOnboardingTourCompleted()
        if self.onboarding_tour is tour:
            self.onboarding_tour = None
        tour.deleteLater()

    def categoryExists(self, name):
        needle = str(name).strip().lower()
        return any(category.lower() == needle for category in self.categories)

    def discoverCategoryFolders(self):
        data_dir = self.app.getDataDirectory()
        createDirectoryIfNotExists(data_dir)
        discovered = []
        seen = set()
        for entry in os.scandir(data_dir):
            if not entry.is_dir():
                continue
            name = str(entry.name or "").strip()
            key = name.lower()
            if not name or name.startswith("_") or key in seen:
                continue
            seen.add(key)
            discovered.append(name)
        return discovered

    def reconcileCategoriesFromDisk(self):
        merged = []
        seen = set()
        for category in list(self.categories) + self.discoverCategoryFolders():
            name = str(category or "").strip()
            key = name.lower()
            if not name or key in seen:
                continue
            seen.add(key)
            merged.append(name)
        if merged != self.categories:
            self.categories = merged
            self.saveCategories()

    def ensureCategoryExists(self, name, select=False):
        category = str(name or "").strip()
        if not category:
            return ""
        createDirectoryIfNotExists(self.getCategoryPath(category))
        if not self.categoryExists(category):
            self.categories.append(category)
            self.saveCategories()
            if hasattr(self, "btns_category"):
                self.btns_category.addCategory(category, select=select)
        elif select and hasattr(self, "btns_category"):
            self.btns_category.selectFolder(category)
        return category

    def validateCategoryName(self, name):
        category = validate_portable_path_segment(name, label="Category name")
        if self.categoryExists(category):
            raise ValueError(f'Category "{category}" already exists.')
        return category

    def saveCategories(self):
        self.app.getConfig().setCategories(self.categories)

    def getCategoryPath(self, category):
        return os.path.abspath(os.path.join(self.app.getDataDirectory(), category))

    def addCategory(self):
        category, accepted = QInputDialog.getText(self, "Add Category", "Category name:")
        if not accepted:
            return
        try:
            normalized = self.validateCategoryName(category)
        except ValueError as exc:
            errorBox("Invalid Category", str(exc))
            return
        self.ensureCategoryExists(normalized, select=True)

    def deleteCategory(self, category):
        category = str(category).strip()
        if not category:
            return
        if category.lower() == ARCHIVED_CATEGORY_NAME.lower():
            errorBox("Delete Category", "The Archived category is reserved and cannot be deleted.")
            return
        if len(self.categories) <= 1:
            errorBox("Delete Category", "At least one category must remain.")
            return
        if not confirmBox(
            f"Delete Category: {category}",
            "This will permanently delete the category and all boards in it.",
        ):
            return
        target_path = self.getCategoryPath(category)
        data_root = os.path.abspath(self.app.getDataDirectory())
        panel = self.right_panels.get(category)
        if panel is not None and hasattr(panel, "flushPendingSaves"):
            if not panel.flushPendingSaves(timeout_ms=5000):
                errorBox(
                    "Delete Category Failed",
                    "The category was not deleted because its pending changes could not be saved. "
                    "Resolve the save error and try again.",
                )
                return
        if panel is not None and hasattr(panel, "shutdownForClose"):
            if not panel.shutdownForClose(timeout_ms=5000):
                errorBox(
                    "Delete Category Failed",
                    "The category was not deleted because its pending changes could not be saved. "
                    "Resolve the save error and try again.",
                )
                return
        try:
            if os.path.commonpath([data_root, target_path]) != data_root:
                raise ValueError("Resolved category path is outside the data directory.")
            if os.path.isdir(target_path):
                shutil.rmtree(target_path)
        except Exception as exc:
            errorBox("Delete Category Failed", str(exc))
            return
        next_category = None
        if category in self.categories:
            index = self.categories.index(category)
            remaining = [item for item in self.categories if item != category]
            if remaining:
                next_category = remaining[min(index, len(remaining) - 1)]
        if panel is not None:
            self.right_panels.pop(category, None)
            if self.right_panel == panel:
                self.right_panel = None
                self.syncWorkspaceChrome()
            self.right_stack.removeWidget(panel)
            panel.deleteLater()
        self.categories = [item for item in self.categories if item != category]
        self.saveCategories()
        self.btns_category.removeCategory(category)
        if next_category:
            self.btns_category.selectFolder(next_category)

    def _panelForCategory(self, category):
        return self.right_panels.get(str(category or "").strip())

    def _flushPanelOrRaise(self, panel, context, timeout_ms=5000):
        if panel is None or getattr(panel, "read_only_mode", False):
            return True
        if hasattr(panel, "flushPendingSaves"):
            flushed = panel.flushPendingSaves(timeout_ms=timeout_ms)
        elif hasattr(panel, "saveAllUnthreaded"):
            flushed = panel.saveAllUnthreaded()
        else:
            flushed = True
        if flushed is False:
            raise RuntimeError(f"Pending saves could not be flushed before {context}.")
        return True

    def _getBoardPayloadsForCategory(self, category):
        panel = self._panelForCategory(category)
        if panel is not None and not getattr(panel, "_is_loading", False):
            self._flushPanelOrRaise(panel, "reading category boards")
            return panel.getBoardPayloadsSnapshot() if hasattr(panel, "getBoardPayloadsSnapshot") else []
        saver = self.app.getNewSaver(self.getCategoryPath(category))
        return saver.load()

    def _getBoardTitlesForCategory(self, category):
        return [str(payload.get("board_name") or "").strip() for payload in self._getBoardPayloadsForCategory(category)]

    def _promptForCategory(self, title, label, categories):
        options = [str(category).strip() for category in categories if str(category).strip()]
        if not options:
            return ""
        selected, accepted = QInputDialog.getItem(self, title, label, options, 0, False)
        if not accepted:
            return ""
        return str(selected or "").strip()

    def _probeCategoryWritable(self, category):
        panel = self._panelForCategory(category)
        if panel is not None:
            return not getattr(panel, "read_only_mode", False)
        lock_handle = acquire_category_lock(self.getCategoryPath(category), logger=self.log)
        if lock_handle is None:
            return False
        release_category_lock(lock_handle, logger=self.log)
        return True

    def _reserveWritableTarget(self, category):
        panel = self._panelForCategory(category)
        if panel is not None:
            if getattr(panel, "read_only_mode", False):
                return None
            self._flushPanelOrRaise(panel, "target category write")
            return False
        return acquire_category_lock(self.getCategoryPath(category), logger=self.log)

    def _saveBoardPayloadToCategory(self, payload, target_category):
        saver = self.app.getNewSaver(self.getCategoryPath(target_category))
        saver.setBoardName(
            payload.get("board_name"),
            payload.get("index"),
            board_id=payload.get("board_id"),
        )
        saver.save(payload)
        return saver

    def _syncLoadedTargetPanel(self, target_category, payload):
        panel = self._panelForCategory(target_category)
        if panel is None or getattr(panel, "_is_loading", False):
            return
        if hasattr(panel, "getBoardById") and panel.getBoardById(payload.get("board_id")) is not None:
            return
        panel.addBoard(
            title=payload.get("board_name"),
            board_id=payload.get("board_id"),
            mark_dirty=False,
            board_payload=payload,
        )

    def _removeBoardFromSource(self, source_panel, board):
        if hasattr(board, "saver") and board.saver:
            board.saver.delete()
        source_panel.removeBoardFromUi(board, delete_data=False)
        self._flushPanelOrRaise(source_panel, "source board removal")

    def _showBoardTransferFeedback(self, source_panel, board, message):
        if hasattr(source_panel, "setSaveStatus"):
            source_panel.setSaveStatus(message)
        if board is not None:
            try:
                board.setEnabled(False)
            except Exception:
                pass
        progress = QProgressDialog(message, "", 0, 0, self)
        progress.setWindowTitle("Working")
        progress.setCancelButton(None)
        progress.setMinimumDuration(0)
        progress.setWindowModality(Qt.WindowModal)
        applyMessageBoxTheme(progress, scale=self.app.getMenuScale())
        progress.show()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        return progress

    def _clearBoardTransferFeedback(self, progress_dialog=None, board=None, reenable=False):
        if progress_dialog is not None:
            progress_dialog.close()
            progress_dialog.deleteLater()
        if reenable and board is not None:
            try:
                board.setEnabled(True)
            except Exception:
                pass
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        QApplication.processEvents()

    def _executeBoardTransfer(self, source_panel, board, move_plan, success_message, progress_message):
        if not move_plan.ok or not move_plan.payload:
            error_text = move_plan.error or "Board move could not be completed."
            errorBox("Board Move", error_text)
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus(error_text, failed=True, show_retry=False)
            return False
        progress = self._showBoardTransferFeedback(source_panel, board, progress_message)

        target_category = move_plan.target_category
        self.ensureCategoryExists(target_category)
        try:
            reservation = self._reserveWritableTarget(target_category)
        except Exception as exc:
            errorBox("Board Move Failed", str(exc))
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus("Board move failed", failed=True, show_retry=False)
            self._clearBoardTransferFeedback(progress_dialog=progress, board=board, reenable=True)
            return False
        reserved_lock = reservation if reservation not in (None, False) else None
        if reservation is None:
            error_text = move_plan.error or f'Target category "{target_category}" is read-only'
            errorBox("Board Move", error_text)
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus(error_text, failed=True, show_retry=False, interactive=False)
            self._clearBoardTransferFeedback(progress_dialog=progress, board=board, reenable=True)
            return False

        try:
            self._flushPanelOrRaise(source_panel, "source board move")
            QApplication.processEvents()
            self._saveBoardPayloadToCategory(move_plan.payload, target_category)
            QApplication.processEvents()
            self._syncLoadedTargetPanel(target_category, move_plan.payload)
            QApplication.processEvents()
            self._removeBoardFromSource(source_panel, board)
        except Exception as exc:
            errorBox("Board Move Failed", str(exc))
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus("Board move failed", failed=True, show_retry=False)
            self._clearBoardTransferFeedback(progress_dialog=progress, board=board, reenable=True)
            return False
        finally:
            if reserved_lock is not None:
                release_category_lock(reserved_lock, logger=self.log)
        self._clearBoardTransferFeedback(progress_dialog=progress, board=None, reenable=False)

        if hasattr(source_panel, "setSaveStatus"):
            source_panel.setSaveStatus(success_message)
        target_panel = self._panelForCategory(target_category)
        if target_panel is not None and hasattr(target_panel, "setSaveStatus"):
            target_panel.setSaveStatus(success_message)
        return True

    def moveBoardToCategory(self, source_panel, board):
        source_category = getattr(source_panel, "category_name", "")
        options = [category for category in self.categories if category != source_category]
        target_category = self._promptForCategory("Move Board", "Move to category:", options)
        if not target_category:
            return
        try:
            existing_titles = self._getBoardTitlesForCategory(target_category)
        except Exception as exc:
            errorBox("Board Move Failed", str(exc))
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus("Board move failed", failed=True, show_retry=False)
            return
        target_writable = self._probeCategoryWritable(target_category)
        move_plan = planBoardMove(
            board.getData(),
            source_category=source_category,
            target_category=target_category,
            existing_titles=existing_titles,
            target_index=len(existing_titles),
            target_writable=target_writable,
        )
        self._executeBoardTransfer(
            source_panel,
            board,
            move_plan,
            f'Board moved to "{target_category}"',
            f'Moving "{board.title}" to "{target_category}"...',
        )

    def archiveBoard(self, source_panel, board):
        source_category = getattr(source_panel, "category_name", "")
        self.ensureCategoryExists(ARCHIVED_CATEGORY_NAME)
        try:
            existing_titles = self._getBoardTitlesForCategory(ARCHIVED_CATEGORY_NAME)
        except Exception as exc:
            errorBox("Board Archive Failed", str(exc))
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus("Board archive failed", failed=True, show_retry=False)
            return
        move_plan = planBoardMove(
            board.getData(),
            source_category=source_category,
            target_category=ARCHIVED_CATEGORY_NAME,
            existing_titles=existing_titles,
            target_index=len(existing_titles),
            target_writable=self._probeCategoryWritable(ARCHIVED_CATEGORY_NAME),
        )
        self._executeBoardTransfer(
            source_panel,
            board,
            move_plan,
            "Board archived",
            f'Archiving "{board.title}"...',
        )

    def restoreBoard(self, source_panel, board):
        board_payload = board.getData()
        available_categories = [category for category in self.categories if category != ARCHIVED_CATEGORY_NAME]
        initial_plan = planBoardRestore(
            board_payload,
            available_categories=available_categories,
            existing_titles_by_category={},
            target_writable_by_category={},
        )
        fallback_category = ""
        if initial_plan.requires_category_prompt:
            fallback_category = self._promptForCategory(
                "Restore Board",
                "Restore to category:",
                available_categories,
            )
            if not fallback_category:
                return
        target_category = str(board_payload.get("archived_from_category") or "").strip()
        if not target_category or target_category not in available_categories:
            target_category = fallback_category
        if not target_category:
            errorBox("Restore Board", "Original restore category is unavailable.")
            return
        try:
            target_titles = self._getBoardTitlesForCategory(target_category)
        except Exception as exc:
            errorBox("Restore Board Failed", str(exc))
            if hasattr(source_panel, "setSaveStatus"):
                source_panel.setSaveStatus("Board restore failed", failed=True, show_retry=False)
            return
        restore_plan = planBoardRestore(
            board_payload,
            available_categories=available_categories,
            existing_titles_by_category={
                target_category: target_titles,
            },
            target_writable_by_category={
                target_category: self._probeCategoryWritable(target_category),
            },
            fallback_category=fallback_category,
        )
        self._executeBoardTransfer(
            source_panel,
            board,
            restore_plan,
            f'Board restored to "{restore_plan.target_category or target_category}"',
            f'Restoring "{board.title}"...',
        )

    def flushAllPanelsForBackup(self, timeout_ms=5000):
        all_flushed = True
        for panel in list(self.right_panels.values()):
            try:
                if hasattr(panel, "flushPendingSaves"):
                    flushed = panel.flushPendingSaves(timeout_ms=timeout_ms)
                elif hasattr(panel, "saveAllUnthreaded"):
                    flushed = panel.saveAllUnthreaded()
                else:
                    flushed = True
            except Exception as exc:
                all_flushed = False
                self.log.error(f"Backup flush failed for panel: {exc}")
                if hasattr(panel, "setSaveStatus"):
                    panel.setSaveStatus("Backup flush failed", failed=True, show_retry=True)
                continue
            if flushed is False:
                all_flushed = False
                self.log.error("Backup flush timed out for panel")
                if hasattr(panel, "setSaveStatus"):
                    panel.setSaveStatus("Backup flush timeout", failed=True, show_retry=True)
        return all_flushed

    def _backupWorkerRunning(self):
        worker = self._backup_worker
        return worker is not None and worker.isRunning()

    def openBackupFolder(self):
        """Open the configured workspace backup directory in the file manager."""
        directory = self.app.getBackupDirectory()
        try:
            os.makedirs(directory, exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(directory)):
                raise OSError("The desktop did not open the folder.")
        except OSError as exc:
            errorBox("Backup folder unavailable", str(exc), parent=self)

    def runScheduledBackup(self):
        self.startBackgroundBackup(reason="scheduled")

    def startBackgroundBackup(self, reason="scheduled"):
        if self.backup_service is None:
            return False
        if self._backupWorkerRunning():
            self._backup_followup_pending = True
            return False
        try:
            if not self.flushAllPanelsForBackup(timeout_ms=5000):
                raise RuntimeError("Pending saves could not be flushed before backup.")
        except Exception as exc:
            self.log.error(f"Scheduled backup failed: {exc}")
            self.app.setBackupStatusFailed(exc, reason=reason)
            return False
        worker = BackupWorker(self.backup_service, reason, parent=self)
        worker.completed.connect(self._onBackgroundBackupCompleted)
        worker.failed.connect(self._onBackgroundBackupFailed)
        worker.skipped.connect(self._onBackgroundBackupSkipped)
        self._backup_worker = worker
        worker.start()
        return True

    def _clearBackgroundBackupWorker(self):
        worker = self._backup_worker
        self._backup_worker = None
        if worker is not None:
            worker.deleteLater()

    def _runQueuedBackupIfNeeded(self):
        if not self._backup_followup_pending:
            return
        self._backup_followup_pending = False
        QTimer.singleShot(0, self.runScheduledBackup)

    def _onBackgroundBackupCompleted(self, reason, target):
        self._clearBackgroundBackupWorker()
        self.app.setBackupStatusFromArchive(target, reason=reason)
        self._runQueuedBackupIfNeeded()

    def _onBackgroundBackupFailed(self, reason, error):
        self._clearBackgroundBackupWorker()
        self.log.error(f"Scheduled backup failed: {error}")
        self.app.setBackupStatusFailed(error, reason=reason)
        self._runQueuedBackupIfNeeded()

    def _onBackgroundBackupSkipped(self, reason):
        self._clearBackgroundBackupWorker()
        self._runQueuedBackupIfNeeded()

    def _waitForActiveBackup(self, timeout_ms=5000):
        worker = self._backup_worker
        if worker is None:
            return True
        if not worker.isRunning():
            self._clearBackgroundBackupWorker()
            return True
        finished = worker.wait(max(0, int(timeout_ms)))
        if finished:
            self._clearBackgroundBackupWorker()
        return finished

    def applyWindowChrome(self):
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(getApplicationIcon())
        applyNativeWindowTheme(self)

    def toggleSidebar(self):
        self.splitter.toggleLeftPanel()
        self._syncCategoryPicker()

    def applyMenuScale(self, scale):
        metrics = getMenuMetrics(scale)
        width = metrics["sidebar_width"]
        self.wgt_left.setMinimumWidth(width)
        self.wgt_left.setMaximumWidth(max(320, width))
        self.splitter.setOpenWidth(width)
        splitter_style = ""
        if isClassicGtk():
            splitter_style = f"""
QSplitter::handle:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {UI_COLORS['sidebar_bg']}, stop:0.28 {QColor(UI_COLORS['app_bg']).darker(111).name()}, stop:1 {UI_COLORS['app_bg']});
}}
QSplitter::handle:horizontal:hover {{ background: {UI_COLORS['border_strong']}; }}
"""
        else:
            splitter_style = f"""
QSplitter::handle:horizontal {{ background: {UI_COLORS['app_bg']}; }}
QSplitter::handle:horizontal:hover {{ background: {UI_COLORS['accent_soft']}; }}
"""
        self.splitter.setStyleSheet(splitter_style)
        self.wgt_left.setStyleSheet(getSidebarContainerStyle())
        self.right_stack.setStyleSheet(getPanelContainerStyle())
        self.applyWindowChrome()

    def applyTheme(self, _theme):
        self.applyMenuScale(self.app.getMenuScale())

    def applyStylePreset(self, _style_preset):
        self.applyMenuScale(self.app.getMenuScale())
        self.syncWorkspaceChrome()

    def applyUiFontScale(self, _scale):
        self.applyMenuScale(self.app.getMenuScale())

    def applyUiTextColor(self, _color):
        self.applyMenuScale(self.app.getMenuScale())

    def applyBackupDirectory(self, _directory):
        self.rebuildBackupService()

    def applyDesktopIntegration(self, _settings=None):
        if self.tray_icon is None:
            self.initTrayIntegration()
        self.syncTrayActions()

    def showEvent(self, event):
        super().showEvent(event)
        self.applyWindowChrome()
        self.syncTrayActions()
        QTimer.singleShot(0, self.maybeStartOnboardingTour)

    def _canQuitWithPendingSaves(self):
        """Let the user retry a failed save while the workspace is still writable."""
        pending = [
            panel for panel in self.right_panels.values()
            if isinstance(panel, KanbanApp)
            and (panel.bui_man.hasDirtyBoards() or panel.save_coordinator.is_busy())
        ]
        while pending:
            pending = [panel for panel in pending if not panel.flushPendingSaves()]
            if not pending:
                break
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Changes could not be saved")
            dialog.setText("Some boards still have unsaved changes.")
            dialog.setInformativeText(", ".join(panel.category_name for panel in pending))
            retry = dialog.addButton("Retry save", QMessageBox.AcceptRole)
            quit_anyway = dialog.addButton("Quit without saving", QMessageBox.DestructiveRole)
            keep = dialog.addButton("Keep working", QMessageBox.RejectRole)
            dialog.setDefaultButton(keep)
            dialog.setEscapeButton(keep)
            applyMessageBoxTheme(dialog, scale=self.app.getMenuScale())
            dialog.exec_()
            if dialog.clickedButton() is quit_anyway:
                return True
            if dialog.clickedButton() is not retry:
                return False
        return True

    def closeEvent(self, a0):
        if (
            not self._force_quit
            and getattr(self.app, "isCloseToTrayEnabled", lambda: False)()
            and self.canHideToTray()
        ):
            a0.ignore()
            self.hideToTray()
            return
        if self._shutdown_started:
            return super().closeEvent(a0)
        if not self._canQuitWithPendingSaves():
            a0.ignore()
            return
        self._shutdown_started = True
        self._due_date_timer.stop()
        self.log.info("ClosingApp: -- init saving all boards.")
        if self.backup_timer is not None and self.backup_timer.isActive():
            self.backup_timer.stop()
        if not self._waitForActiveBackup(timeout_ms=5000):
            self.app.setBackupStatusFailed("Timed out waiting for active backup.", reason="shutdown")
        all_panels_flushed = True
        for right_panel in self.right_panels.values():
            if hasattr(right_panel, "shutdownForClose"):
                all_panels_flushed = right_panel.shutdownForClose(timeout_ms=5000) and all_panels_flushed
            else:
                all_panels_flushed = bool(right_panel.saveAllUnthreaded()) and all_panels_flushed
        if self.backup_service is not None:
            try:
                if not all_panels_flushed:
                    raise RuntimeError("Pending saves could not be flushed before shutdown backup.")
                target = self.backup_service.createBackup(reason="shutdown", flush=False)
                if target:
                    self.app.setBackupStatusFromArchive(target, reason="shutdown")
            except Exception as exc:
                self.log.error(f"Shutdown backup failed: {exc}")
                self.app.setBackupStatusFailed(exc, reason="shutdown")
        return super().closeEvent(a0)
