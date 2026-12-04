import copy
import json
import os

from PyQt5.QtCore import Qt, QSignalBlocker, QTimer
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QScrollArea,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QShortcut,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QSystemTrayIcon,
)

from .const import (
    CARD_FONT_SCALE_STEP,
    DEFAULT_BOARD_HEADING_FONT_FAMILY,
    getResolvedBoardHeadingFontFamily,
    STYLE_PRESET_LABELS,
    DEFAULT_UI_TEXT_COLOR,
    MAX_CARD_FONT_SCALE,
    MAX_MENU_SCALE,
    MAX_UI_FONT_SCALE,
    MIN_CARD_FONT_SCALE,
    MIN_MENU_SCALE,
    MENU_SCALE_STEP,
    MIN_UI_FONT_SCALE,
    UI_COLORS,
    UI_FONT_SCALE_STEP,
    clampCardFontScale,
    clampMenuScale,
    clampUiFontScale,
    getAccentColorOptions,
    getColorDialogStyle,
    getSettingsDialogStyle,
    getPopupMenuStyle,
    getStylePresetOptions,
    getTaskEditorInputStyle,
    getThemeOptions,
    getTopToolbarButtonStyle,
    getUiRadii,
)
from .utils import applyMessageBoxTheme, errorBox
from common import APP_NAME
from common.common import (
    defaultColumnTypeCatalog,
    getResolvedColumnTypeEntry,
    mergeColumnTypeCatalogs,
    normalizeColumnTypeCatalog,
    normalizeColumnTypeCatalogOverrides,
    slugifyColumnTypeLabel,
)

_CONFIG_MISSING = object()


class AccentColorCombo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(False)
        for label, color in getAccentColorOptions():
            swatch = color or "Inherit"
            self.addItem(f"{label} ({swatch})", color)

    def setColor(self, color):
        normalized = str(color or "").strip()
        index = self.findData(normalized)
        if index < 0:
            index = 0
        self.setCurrentIndex(index)

    def color(self):
        return str(self.currentData() or "").strip()


class ScreenSafeDialog(QDialog):
    """Constrain dialog geometry to the current desktop in logical pixels."""
    def buildScrollableContent(self):
        """Return the body layout and a separate footer layout."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)
        body = QWidget()
        body.setObjectName("dialog-content")
        body.setAttribute(Qt.WA_StyledBackground, True)
        content = QVBoxLayout(body)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(10)
        scroll = QScrollArea(self)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self._screen_safe_wrapped = True
        return content, outer

    def showEvent(self, event):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.setMaximumSize(max(1, area.width() - 32), max(1, area.height() - 80))
        if not getattr(self, "_screen_safe_wrapped", False):
            outer = self.layout()
            if isinstance(outer, QVBoxLayout) and outer.count() > 1:
                host = QWidget(self)
                content = QVBoxLayout(host)
                while outer.count() > 1:
                    item = outer.takeAt(0)
                    if item.widget() is not None:
                        content.addWidget(item.widget(), alignment=item.alignment())
                    elif item.layout() is not None:
                        content.addLayout(item.layout())
                    else:
                        content.addItem(item)
                scroll = QScrollArea(self)
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QScrollArea.NoFrame)
                scroll.setWidget(host)
                outer.insertWidget(0, scroll, 1)
            self._screen_safe_wrapped = True
        super().showEvent(event)


class BoardPicker(ScreenSafeDialog):
    """Search the active stack by name and return a stable board ID."""

    def __init__(self, entries, scale, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Jump to board")
        self.resize(430, 380)
        self.setStyleSheet(getSettingsDialogStyle(scale))
        self.entries = entries
        self.board_id = None
        body, outer = self.buildScrollableContent()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Find a board")
        self.search.setAccessibleName("Find a board")
        self.search.setStyleSheet(getTaskEditorInputStyle(scale))
        self.results = QListWidget(self)
        self.results.setAccessibleName("Matching boards")
        self.results.setStyleSheet(
            f"QListWidget {{ background: {UI_COLORS['surface_bg']}; color: {UI_COLORS['text_primary']};"
            f"border: 1px solid {UI_COLORS['border']};"
            f"selection-background-color: {UI_COLORS['accent_soft']};"
            f"selection-color: {UI_COLORS['text_primary']}; }}"
            f"QListWidget::item {{ height: {round(28 * scale)}px; }}"
        )
        self.empty = QLabel("No matching boards")
        body.addWidget(self.search)
        body.addWidget(self.results, 1)
        body.addWidget(self.empty)
        buttons = QDialogButtonBox(QDialogButtonBox.Open | QDialogButtonBox.Cancel, self)
        outer.addWidget(buttons)
        self.open_button = buttons.button(QDialogButtonBox.Open)
        self.open_button.setStyleSheet(getTopToolbarButtonStyle(scale))
        buttons.button(QDialogButtonBox.Cancel).setStyleSheet(getTopToolbarButtonStyle(scale))
        self.search.textChanged.connect(self._filterEntries)
        self.search.returnPressed.connect(self._chooseCurrent)
        self.results.itemActivated.connect(self._chooseCurrent)
        self.results.currentItemChanged.connect(
            lambda current, _previous: self.open_button.setEnabled(current is not None)
        )
        buttons.accepted.connect(self._chooseCurrent)
        buttons.rejected.connect(self.reject)
        for key, step in (("Down", 1), ("Up", -1)):
            shortcut = QShortcut(key, self.search)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(lambda offset=step: self._moveSelection(offset))
        self._filterEntries("")
        self.search.setFocus()

    def _filterEntries(self, text):
        query = text.strip().casefold()
        self.results.clear()
        for board_id, title in self.entries:
            if query not in title.casefold():
                continue
            item = QListWidgetItem(title)
            item.setToolTip(title)
            item.setData(Qt.UserRole, board_id)
            self.results.addItem(item)
        self.results.setCurrentRow(0)
        has_results = self.results.count() > 0
        self.open_button.setEnabled(has_results)
        self.empty.setVisible(not has_results)

    def _moveSelection(self, step):
        if self.results.count():
            row = max(0, min(self.results.currentRow() + step, self.results.count() - 1))
            self.results.setCurrentRow(row)

    def _chooseCurrent(self):
        item = self.results.currentItem()
        if item is not None:
            self.board_id = item.data(Qt.UserRole)
            self.accept()


class SettingsDialog(ScreenSafeDialog):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("Settings")
        self.resize(860, 620)
        self._building = False
        self._advanced_base_snapshot = None
        self._appearance_status_message = ""
        self._appearance_status_tone = "info"
        self._appearance_status_timer = QTimer(self)
        self._appearance_status_timer.setSingleShot(True)
        self._appearance_status_timer.timeout.connect(self._clearAppearanceStatus)
        self._initUi()
        self.refreshFromApp(reload_advanced=True)

    def _initUi(self):
        layout, footer = self.buildScrollableContent()

        self.tabs = QTabWidget(self)
        layout.addWidget(self.tabs, 1)

        self.appearance_tab = QWidget(self)
        self.appearance_tab.setAttribute(Qt.WA_StyledBackground, True)
        self.workspace_tab = QWidget(self)
        self.workspace_tab.setAttribute(Qt.WA_StyledBackground, True)
        self.advanced_tab = QWidget(self)
        self.advanced_tab.setAttribute(Qt.WA_StyledBackground, True)
        self.tabs.addTab(self.appearance_tab, "Appearance")
        self.tabs.addTab(self.workspace_tab, "Workspace")
        self.tabs.addTab(self.advanced_tab, "Advanced")
        self.tabs.currentChanged.connect(self._settingsTabChanged)

        self._buildAppearanceTab()
        self._buildWorkspaceTab()
        self._buildAdvancedTab()

        buttons = QDialogButtonBox(QDialogButtonBox.Close, Qt.Horizontal, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        footer.addWidget(buttons)

    def reject(self):
        """Confirm what to do with a changed Advanced settings draft."""
        if self._advancedDraftIsDirty():
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Unsaved settings draft")
            dialog.setText("Apply your Advanced settings changes before closing?")
            apply = dialog.addButton("Apply", QMessageBox.AcceptRole)
            discard = dialog.addButton("Discard", QMessageBox.DestructiveRole)
            keep = dialog.addButton("Keep editing", QMessageBox.RejectRole)
            dialog.setDefaultButton(keep)
            dialog.setEscapeButton(keep)
            applyMessageBoxTheme(dialog, scale=self.app.getMenuScale())
            dialog.exec_()
            if dialog.clickedButton() is apply:
                self.applyRawConfig()
                if self._advancedDraftIsDirty():
                    return
            elif dialog.clickedButton() is not discard:
                return
        super().reject()

    def _buildAppearanceTab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.appearance_tab.setLayout(layout)

        form_group = QGroupBox("Global Appearance", self.appearance_tab)
        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form_layout.setFormAlignment(Qt.AlignTop)
        form_layout.setHorizontalSpacing(14)
        form_layout.setVerticalSpacing(10)
        form_group.setLayout(form_layout)

        self.cmb_theme = QComboBox(form_group)
        for theme_name in getThemeOptions():
            self.cmb_theme.addItem(theme_name.title(), theme_name)

        self.cmb_style_preset = QComboBox(form_group)
        for preset_name in getStylePresetOptions():
            label = STYLE_PRESET_LABELS[preset_name]
            self.cmb_style_preset.addItem(label, preset_name)

        self.spin_menu_scale = QDoubleSpinBox(form_group)
        self.spin_menu_scale.setRange(MIN_MENU_SCALE * 100, MAX_MENU_SCALE * 100)
        self.spin_menu_scale.setSingleStep(MENU_SCALE_STEP * 100)
        self.spin_menu_scale.setDecimals(0)
        self.spin_menu_scale.setSuffix("%")

        self.spin_card_scale = QDoubleSpinBox(form_group)
        self.spin_card_scale.setRange(MIN_CARD_FONT_SCALE * 100, MAX_CARD_FONT_SCALE * 100)
        self.spin_card_scale.setSingleStep(CARD_FONT_SCALE_STEP * 100)
        self.spin_card_scale.setDecimals(0)
        self.spin_card_scale.setSuffix("%")

        self.spin_ui_font_scale = QDoubleSpinBox(form_group)
        self.spin_ui_font_scale.setRange(MIN_UI_FONT_SCALE * 100, MAX_UI_FONT_SCALE * 100)
        self.spin_ui_font_scale.setSingleStep(UI_FONT_SCALE_STEP * 100)
        self.spin_ui_font_scale.setDecimals(0)
        self.spin_ui_font_scale.setSuffix("%")
        for control in (self.spin_menu_scale, self.spin_card_scale, self.spin_ui_font_scale):
            control.setKeyboardTracking(False)

        self.font_heading = QFontComboBox(form_group)
        self.btn_heading_reset = QPushButton("Use Default", form_group)
        self.lbl_heading_status = QLabel(form_group)
        heading_row = QWidget(form_group)
        heading_layout = QHBoxLayout()
        heading_layout.setContentsMargins(0, 0, 0, 0)
        heading_layout.setSpacing(8)
        heading_row.setLayout(heading_layout)
        heading_layout.addWidget(self.font_heading, 1)
        heading_layout.addWidget(self.btn_heading_reset)

        self.btn_text_color = QPushButton(form_group)
        self.btn_text_color_clear = QPushButton("Clear", form_group)
        color_row = QWidget(form_group)
        color_layout = QHBoxLayout()
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(8)
        color_row.setLayout(color_layout)
        color_layout.addWidget(self.btn_text_color, 1)
        color_layout.addWidget(self.btn_text_color_clear)

        form_layout.addRow("Theme", self.cmb_theme)
        form_layout.addRow("Layout Preset", self.cmb_style_preset)
        form_layout.addRow("Menu Scale", self.spin_menu_scale)
        form_layout.addRow("Card Text Scale", self.spin_card_scale)
        form_layout.addRow("UI Font Scale", self.spin_ui_font_scale)
        form_layout.addRow("Base Text Color", color_row)
        form_layout.addRow("Board Heading Font", heading_row)
        form_layout.addRow("", self.lbl_heading_status)
        self.lbl_appearance_status = QLabel(self.appearance_tab)

        layout.addWidget(form_group)
        layout.addWidget(self.lbl_appearance_status)
        layout.addStretch(1)

        self.cmb_theme.currentIndexChanged.connect(self._themeChanged)
        self.cmb_style_preset.currentIndexChanged.connect(self._stylePresetChanged)
        self.spin_menu_scale.valueChanged.connect(self._menuScaleChanged)
        self.spin_card_scale.valueChanged.connect(self._cardScaleChanged)
        self.spin_ui_font_scale.valueChanged.connect(self._uiFontScaleChanged)
        self.font_heading.currentFontChanged.connect(self._headingFontChanged)
        self.btn_heading_reset.clicked.connect(self._resetHeadingFont)
        self.btn_text_color.clicked.connect(self._chooseTextColor)
        self.btn_text_color_clear.clicked.connect(self._clearTextColor)

    def _buildWorkspaceTab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.workspace_tab.setLayout(layout)

        backup_group = QGroupBox("Backup Directory", self.workspace_tab)
        backup_layout = QGridLayout()
        backup_layout.setContentsMargins(8, 8, 8, 8)
        backup_layout.setHorizontalSpacing(10)
        backup_layout.setVerticalSpacing(6)
        backup_group.setLayout(backup_layout)
        self.lbl_backup_configured = QLabel(backup_group)
        self.lbl_backup_configured.setWordWrap(True)
        self.lbl_backup_effective = QLabel(backup_group)
        self.lbl_backup_effective.setWordWrap(True)
        self.lbl_backup_status = QLabel(backup_group)
        self.lbl_backup_status.setWordWrap(True)
        backup_layout.addWidget(QLabel("Configured Path", backup_group), 0, 0)
        backup_layout.addWidget(self.lbl_backup_configured, 0, 1)
        backup_layout.addWidget(QLabel("Effective Path", backup_group), 1, 0)
        backup_layout.addWidget(self.lbl_backup_effective, 1, 1)
        backup_layout.addWidget(QLabel("Status", backup_group), 2, 0)
        backup_layout.addWidget(self.lbl_backup_status, 2, 1)

        backup_buttons = QWidget(backup_group)
        backup_buttons_layout = QHBoxLayout()
        backup_buttons_layout.setContentsMargins(0, 0, 0, 0)
        backup_buttons_layout.setSpacing(8)
        backup_buttons.setLayout(backup_buttons_layout)
        self.btn_backup_browse = QPushButton("Browse...", backup_group)
        self.btn_backup_default = QPushButton("Use Default", backup_group)
        backup_buttons_layout.addWidget(self.btn_backup_browse)
        backup_buttons_layout.addWidget(self.btn_backup_default)
        backup_buttons_layout.addStretch(1)
        backup_layout.addWidget(backup_buttons, 3, 0, 1, 2)

        desktop_group = QGroupBox("Desktop Integration", self.workspace_tab)
        desktop_layout = QVBoxLayout()
        desktop_layout.setContentsMargins(8, 8, 8, 8)
        desktop_layout.setSpacing(8)
        desktop_group.setLayout(desktop_layout)
        self.chk_close_to_tray = QCheckBox("Close window to tray", desktop_group)
        self.chk_start_on_startup = QCheckBox(f"Start {APP_NAME} when I sign in", desktop_group)
        self.lbl_desktop_status = QLabel(desktop_group)
        self.lbl_desktop_status.setWordWrap(True)
        desktop_layout.addWidget(self.chk_close_to_tray)
        desktop_layout.addWidget(self.chk_start_on_startup)
        desktop_layout.addWidget(self.lbl_desktop_status)

        types_group = QGroupBox("Global Column Types", self.workspace_tab)
        types_layout = QVBoxLayout()
        types_layout.setContentsMargins(8, 8, 8, 8)
        types_layout.setSpacing(8)
        types_group.setLayout(types_layout)
        info = QLabel(
            "Define shared column-name aliases and accent colors here. Boards inherit these defaults and can layer local overrides on top."
        )
        info.setWordWrap(True)
        self.btn_global_column_types = QPushButton("Global Column Types...", types_group)
        types_layout.addWidget(info)
        types_layout.addWidget(self.btn_global_column_types, alignment=Qt.AlignLeft)

        self.lbl_workspace_status = QLabel(self.workspace_tab)

        layout.addWidget(backup_group)
        layout.addWidget(desktop_group)
        layout.addWidget(types_group)
        layout.addWidget(self.lbl_workspace_status)
        layout.addStretch(1)

        self.btn_backup_browse.clicked.connect(self._chooseBackupDirectory)
        self.btn_backup_default.clicked.connect(self._resetBackupDirectory)
        self.chk_close_to_tray.stateChanged.connect(self._closeToTrayChanged)
        self.chk_start_on_startup.stateChanged.connect(self._startOnStartupChanged)
        self.btn_global_column_types.clicked.connect(self._openGlobalColumnTypesDialog)

    def _buildAdvancedTab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.advanced_tab.setLayout(layout)

        info_group = QGroupBox("Config Paths", self.advanced_tab)
        info_layout = QGridLayout()
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setHorizontalSpacing(10)
        info_layout.setVerticalSpacing(6)
        info_group.setLayout(info_layout)
        self.lbl_config_path = QLabel(info_group)
        self.lbl_data_path = QLabel(info_group)
        self.lbl_qss_path = QLabel(info_group)
        self.lbl_mdcss_path = QLabel(info_group)
        info_layout.addWidget(QLabel("Config JSON", info_group), 0, 0)
        info_layout.addWidget(self.lbl_config_path, 0, 1)
        info_layout.addWidget(QLabel("Data Directory", info_group), 1, 0)
        info_layout.addWidget(self.lbl_data_path, 1, 1)
        info_layout.addWidget(QLabel("QSS File", info_group), 2, 0)
        info_layout.addWidget(self.lbl_qss_path, 2, 1)
        info_layout.addWidget(QLabel("Markdown CSS", info_group), 3, 0)
        info_layout.addWidget(self.lbl_mdcss_path, 3, 1)

        self.editor_raw_config = QTextEdit(self.advanced_tab)
        self.editor_raw_config.setAcceptRichText(False)

        self.lbl_advanced_status = QLabel(self.advanced_tab)
        self.btn_reload_editor = QPushButton("Reload Editor", self.advanced_tab)
        self.btn_validate_config = QPushButton("Validate", self.advanced_tab)
        self.btn_apply_config = QPushButton("Apply", self.advanced_tab)
        self.btn_reset_to_disk = QPushButton("Reset To Disk", self.advanced_tab)

        actions_row = QWidget(self.advanced_tab)
        actions_layout = QHBoxLayout()
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)
        actions_row.setLayout(actions_layout)
        actions_layout.addWidget(self.btn_reload_editor)
        actions_layout.addWidget(self.btn_validate_config)
        actions_layout.addWidget(self.btn_apply_config)
        actions_layout.addStretch(1)
        actions_layout.addWidget(self.btn_reset_to_disk)

        layout.addWidget(info_group)
        layout.addWidget(self.editor_raw_config, 1)
        layout.addWidget(self.lbl_advanced_status)
        layout.addWidget(actions_row)

        self.btn_reload_editor.clicked.connect(lambda: self.refreshFromApp(reload_advanced=True))
        self.btn_validate_config.clicked.connect(self.validateRawConfig)
        self.btn_apply_config.clicked.connect(self.applyRawConfig)
        self.btn_reset_to_disk.clicked.connect(self.resetToDisk)
        self.editor_raw_config.textChanged.connect(self._updateAdvancedApplyEnabled)
        self.btn_apply_config.setEnabled(False)

    def applyStyles(self):
        scale = self.app.getMenuScale()
        self.setStyleSheet(getSettingsDialogStyle(scale))
        button_style = getTopToolbarButtonStyle(scale)
        input_style = getTaskEditorInputStyle(scale)
        popup_style = getPopupMenuStyle(scale)
        for button in (
            self.btn_heading_reset,
            self.btn_text_color,
            self.btn_text_color_clear,
            self.btn_backup_browse,
            self.btn_backup_default,
            self.btn_global_column_types,
            self.btn_reload_editor,
            self.btn_validate_config,
            self.btn_apply_config,
            self.btn_reset_to_disk,
        ):
            button.setStyleSheet(button_style)
        for combo in (self.cmb_theme, self.cmb_style_preset):
            combo.setStyleSheet(input_style)
            combo.view().setStyleSheet(popup_style)
        self.font_heading.setStyleSheet(input_style)
        self.spin_menu_scale.setStyleSheet(input_style)
        self.spin_card_scale.setStyleSheet(input_style)
        self.spin_ui_font_scale.setStyleSheet(input_style)
        self.editor_raw_config.setStyleSheet(input_style)
        self._refreshTextColorButton()
        self.lbl_heading_status.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        self.lbl_backup_status.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        self.lbl_desktop_status.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        self.lbl_workspace_status.setStyleSheet(f"color: {UI_COLORS['text_secondary']};")
        self._renderAppearanceStatus()

    def refreshFromApp(self, reload_advanced=False):
        self._building = True
        try:
            self._setComboData(self.cmb_theme, self.app.getTheme())
            self._setComboData(self.cmb_style_preset, self.app.getStylePreset())
            self.spin_menu_scale.setValue(clampMenuScale(self.app.getMenuScale()) * 100)
            self.spin_card_scale.setValue(clampCardFontScale(self.app.getCardFontScale()) * 100)
            self.spin_ui_font_scale.setValue(clampUiFontScale(self.app.getUiFontScale()) * 100)
            heading_font = self.app.getBoardHeadingFontFamily()
            self.font_heading.setCurrentFont(QFont(getResolvedBoardHeadingFontFamily(heading_font)))
            self._refreshHeadingStatus()
            self._refreshTextColorButton()
            self._refreshWorkspaceTab()
            self._refreshDesktopIntegrationControls()
            if reload_advanced:
                snapshot = copy.deepcopy(self.app.getConfig().getConfigSnapshot())
                self._advanced_base_snapshot = snapshot
                self.editor_raw_config.setPlainText(json.dumps(snapshot, ensure_ascii=False, indent=2))
                self._updateAdvancedApplyEnabled()
                self._setAdvancedStatus("Loaded current in-memory config snapshot.")
            self.lbl_config_path.setText(self.app.getConfig().config_path.filename())
            self.lbl_data_path.setText(self.app.getDataDirectory())
            self.lbl_qss_path.setText(self.app.getConfig().getStylesFilePath())
            self.lbl_mdcss_path.setText(self.app.getConfig().getMdCssFilePath())
        finally:
            self._building = False
        self.applyStyles()

    def _setComboData(self, combo, value):
        index = combo.findData(value)
        combo.setCurrentIndex(max(0, index))

    def _refreshHeadingStatus(self):
        current = self.app.getBoardHeadingFontFamily()
        resolved = getResolvedBoardHeadingFontFamily(current)
        if current:
            if current.casefold() == resolved.casefold():
                self.lbl_heading_status.setText(f"Using {resolved}")
            else:
                self.lbl_heading_status.setText(f"Using {resolved} (fallback for unavailable {current})")
        else:
            self.lbl_heading_status.setText(f"Using default: {resolved}")

    def _refreshTextColorButton(self):
        color = self.app.getUiTextColor() or DEFAULT_UI_TEXT_COLOR
        display = color or "Theme Default"
        self.btn_text_color.setText(display)
        preview = color or UI_COLORS["surface_alt_bg"]
        text_color = "#111111" if color and QColor(preview).lightness() > 140 else UI_COLORS["text_primary"]
        radius = getUiRadii(self.app.getMenuScale())["small"]
        self.btn_text_color.setStyleSheet(
            f"background-color: {preview}; color: {text_color}; border: 1px solid {UI_COLORS['border_strong'] if not color else preview}; border-radius: {radius}px; padding: 6px 10px;"
        )

    def _refreshWorkspaceTab(self):
        configured = (
            self.app.getConfiguredBackupDirectory()
            if hasattr(self.app, "getConfiguredBackupDirectory")
            else ""
        )
        resolution = (
            self.app.getBackupDirectoryResolution()
            if hasattr(self.app, "getBackupDirectoryResolution")
            else {
                "configured": configured,
                "default": configured,
                "effective": getattr(self.app, "getBackupDirectory", lambda: configured)(),
                "fallback_used": False,
            }
        )
        effective = str(resolution.get("effective") or configured or "")
        configured_path = str(configured or resolution.get("default") or effective or "")
        self.lbl_backup_configured.setText(configured_path or "Not set")
        self.lbl_backup_effective.setText(effective or "Unavailable")
        configured_abs = os.path.abspath(configured_path) if configured_path else ""
        default_abs = os.path.abspath(str(resolution.get("default") or "")) if resolution.get("default") else ""
        effective_abs = os.path.abspath(effective) if effective else ""
        if resolution.get("fallback_used"):
            status = "Configured backup directory is unavailable. Automatic backups are using the effective fallback path shown above."
        elif configured_abs and configured_abs == default_abs:
            status = "Using the default backup directory."
        elif effective_abs:
            status = "Using a custom backup directory."
        else:
            status = "Backup directory unavailable."
        self.lbl_backup_status.setText(status)

    def _refreshDesktopIntegrationControls(self):
        close_to_tray = bool(getattr(self.app, "isCloseToTrayEnabled", lambda: False)())
        start_on_startup = bool(getattr(self.app, "isStartOnStartupEnabled", lambda: False)())
        self.chk_close_to_tray.setChecked(close_to_tray)
        self.chk_start_on_startup.setChecked(start_on_startup)
        tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        startup_status = (
            self.app.getStartOnLoginStatus()
            if hasattr(self.app, "getStartOnLoginStatus")
            else {"supported": False, "enabled": False, "path": "", "message": "Start on login support is unavailable."}
        )
        lines = []
        if tray_available:
            lines.append("Tray/menu bar integration is available.")
        else:
            lines.append("Tray/menu bar integration is unavailable; the app will stay visible instead of hiding.")
        if startup_status.get("supported", False):
            path = str(startup_status.get("path") or "").strip()
            state = "enabled" if startup_status.get("enabled") else "disabled"
            detail = f" Startup is {state}."
            if path:
                detail += f" Location: {path}"
            lines.append(detail.strip())
        else:
            lines.append(str(startup_status.get("message") or "Start on login is not supported on this platform."))
        self.lbl_desktop_status.setText(" ".join(lines))

    def _renderAppearanceStatus(self):
        if not hasattr(self, "lbl_appearance_status"):
            return
        message = str(self._appearance_status_message or "")
        tone = str(self._appearance_status_tone or "info").strip().lower()
        color = UI_COLORS["accent"]
        if tone == "success":
            color = UI_COLORS["success"]
        elif tone == "error":
            color = UI_COLORS["danger"]
        elif tone == "muted":
            color = UI_COLORS["text_secondary"]
        self.lbl_appearance_status.setText(message)
        self.lbl_appearance_status.setVisible(bool(message))
        self.lbl_appearance_status.setStyleSheet(f"color: {color};")

    def _setAppearanceStatus(self, message, tone="info"):
        self._appearance_status_timer.stop()
        self._appearance_status_message = str(message or "")
        self._appearance_status_tone = str(tone or "info")
        self._renderAppearanceStatus()

    def _clearAppearanceStatus(self):
        self._appearance_status_timer.stop()
        self._appearance_status_message = ""
        self._appearance_status_tone = "muted"
        self._renderAppearanceStatus()

    def _setAdvancedStatus(self, message, failed=False):
        color = UI_COLORS["danger"] if failed else UI_COLORS["success"]
        self.lbl_advanced_status.setText(str(message or ""))
        self.lbl_advanced_status.setStyleSheet(f"color: {color};")

    def _settingsTabChanged(self, index):
        if self.tabs.widget(index) is self.advanced_tab and not self._advancedDraftIsDirty():
            self.refreshFromApp(reload_advanced=True)

    def _advancedDraftIsDirty(self):
        if self._advanced_base_snapshot is None:
            return False
        try:
            draft = json.loads(self.editor_raw_config.toPlainText())
        except ValueError:
            # A partially typed JSON document must survive a tab switch.
            return True
        return draft != self._advanced_base_snapshot

    def _updateAdvancedApplyEnabled(self):
        if hasattr(self, "btn_apply_config"):
            self.btn_apply_config.setEnabled(self._advancedDraftIsDirty())

    @staticmethod
    def _mergeConfigSnapshots(base, live, draft, path=(), conflict_choice=None):
        """Three-way merge config values, preserving deletions and key boundaries."""
        if base is _CONFIG_MISSING and isinstance(draft, dict) and isinstance(live, dict):
            base = {}
        if all(isinstance(value, dict) for value in (base, live, draft)):
            result, conflicts = {}, []
            for key in dict.fromkeys((*base.keys(), *live.keys(), *draft.keys())):
                child_path = (*path, key)
                merged, child_conflicts = SettingsDialog._mergeConfigSnapshots(
                    base.get(key, _CONFIG_MISSING),
                    live.get(key, _CONFIG_MISSING),
                    draft.get(key, _CONFIG_MISSING),
                    child_path,
                    conflict_choice,
                )
                if merged is not _CONFIG_MISSING:
                    result[key] = merged
                conflicts.extend(child_conflicts)
            return result, conflicts
        if draft == base:
            return live, []
        if live == base or live == draft:
            return draft, []
        selected = live if conflict_choice == "current" else draft
        return selected, [path]

    def _chooseConfigConflictResolution(self, conflicts):
        box = QMessageBox(self)
        box.setWindowTitle("Config Changed Elsewhere")
        box.setText("Some settings changed both in the draft and in the current app config.")
        box.setInformativeText("\n".join(" › ".join(path) for path in conflicts))
        current_button = box.addButton("Use Current", QMessageBox.YesRole)
        draft_button = box.addButton("Use Draft", QMessageBox.NoRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(current_button)
        box.exec_()
        clicked = box.clickedButton()
        if clicked is current_button:
            return "current"
        if clicked is draft_button:
            return "draft"
        return "cancel"

    def _applyAppearanceChange(self, action_message, callback, success_message):
        self._setAppearanceStatus(action_message, tone="info")
        QApplication.processEvents()
        callback()
        self.applyStyles()
        self._setAppearanceStatus(success_message, tone="success")
        self._appearance_status_timer.start(1500)

    def _themeChanged(self, _index):
        if self._building:
            return
        theme_label = self.cmb_theme.currentText()
        self._applyAppearanceChange(
            f"Applying {theme_label} theme...",
            lambda: self.app.setTheme(self.cmb_theme.currentData()),
            f"{theme_label} theme applied.",
        )

    def _stylePresetChanged(self, _index):
        if self._building:
            return
        preset_label = self.cmb_style_preset.currentText()
        self._applyAppearanceChange(
            f"Applying {preset_label} layout preset...",
            lambda: self.app.setStylePreset(self.cmb_style_preset.currentData()),
            f"{preset_label} layout preset applied.",
        )

    def _menuScaleChanged(self, value):
        if self._building:
            return
        self.app.setMenuScale(value / 100.0)
        self.applyStyles()

    def _cardScaleChanged(self, value):
        if self._building:
            return
        self.app.setCardFontScale(value / 100.0)

    def _uiFontScaleChanged(self, value):
        if self._building:
            return
        self.app.setUiFontScale(value / 100.0)
        with QSignalBlocker(self.spin_ui_font_scale):
            self.spin_ui_font_scale.setValue(clampUiFontScale(self.app.getUiFontScale()) * 100)
        self.applyStyles()

    def _headingFontChanged(self, font):
        if self._building:
            return
        self.app.setBoardHeadingFontFamily(font.family())
        self._refreshHeadingStatus()

    def _resetHeadingFont(self):
        self.app.setBoardHeadingFontFamily(DEFAULT_BOARD_HEADING_FONT_FAMILY)
        self.refreshFromApp(reload_advanced=False)

    def _chooseTextColor(self):
        current = QColor(self.app.getUiTextColor() or "#808080")
        dialog = self._buildTextColorDialog(current)
        if dialog.exec_() != QDialog.Accepted:
            return
        color = dialog.currentColor()
        if not color.isValid():
            return
        self.app.setUiTextColor(color.name())
        self._refreshTextColorButton()

    def _buildTextColorDialog(self, current=None):
        dialog = QColorDialog(current or QColor("#808080"), self)
        dialog.setWindowTitle("Choose Base Text Color")
        dialog.setOption(QColorDialog.DontUseNativeDialog, True)
        dialog.setStyleSheet(getColorDialogStyle(self.app.getMenuScale()))
        return dialog

    def _clearTextColor(self):
        self.app.clearUiTextColor()
        self._refreshTextColorButton()

    def _setWorkspaceStatus(self, message, failed=False):
        color = UI_COLORS["danger"] if failed else UI_COLORS["success"]
        self.lbl_workspace_status.setText(str(message or ""))
        self.lbl_workspace_status.setStyleSheet(f"color: {color};")

    def _chooseBackupDirectory(self):
        current = self.app.getConfiguredBackupDirectory() if hasattr(self.app, "getConfiguredBackupDirectory") else ""
        directory = QFileDialog.getExistingDirectory(self, "Select Backup Directory", current or "")
        if not directory:
            return
        try:
            self.app.setBackupDirectory(directory)
        except Exception as exc:
            self._setWorkspaceStatus(str(exc), failed=True)
            errorBox("Backup Directory", str(exc), parent=self)
            return
        self.refreshFromApp(reload_advanced=False)
        self._setWorkspaceStatus("Backup directory updated.")

    def _resetBackupDirectory(self):
        try:
            self.app.resetBackupDirectory()
        except Exception as exc:
            self._setWorkspaceStatus(str(exc), failed=True)
            errorBox("Backup Directory", str(exc), parent=self)
            return
        self.refreshFromApp(reload_advanced=False)
        self._setWorkspaceStatus("Backup directory reset to default.")

    def _closeToTrayChanged(self, state):
        if self._building:
            return
        enabled = state == Qt.Checked
        try:
            self.app.setCloseToTray(enabled)
        except Exception as exc:
            self._setWorkspaceStatus(str(exc), failed=True)
            errorBox("Close To Tray", str(exc), parent=self)
            self.refreshFromApp(reload_advanced=False)
            return
        self.refreshFromApp(reload_advanced=False)
        self._setWorkspaceStatus("Close-to-tray setting updated.")

    def _startOnStartupChanged(self, state):
        if self._building:
            return
        enabled = state == Qt.Checked
        try:
            self.app.setStartOnStartup(enabled)
        except Exception as exc:
            self._setWorkspaceStatus(str(exc), failed=True)
            errorBox("Start On Startup", str(exc), parent=self)
            self.refreshFromApp(reload_advanced=False)
            return
        self.refreshFromApp(reload_advanced=False)
        self._setWorkspaceStatus("Startup setting updated.")

    def _openGlobalColumnTypesDialog(self):
        dialog = GlobalColumnTypesDialog(self.app, parent=self)
        if dialog.exec_() != QDialog.Accepted:
            return
        self.refreshFromApp(reload_advanced=False)
        self._setWorkspaceStatus("Global column types updated.")

    def _parseRawConfig(self):
        try:
            parsed = json.loads(self.editor_raw_config.toPlainText())
        except Exception as exc:
            raise ValueError(f"Invalid JSON: {exc}")
        return self.app.getConfig().validateConfigSnapshot(parsed)

    def validateRawConfig(self):
        try:
            normalized = self._parseRawConfig()
        except Exception as exc:
            self._setAdvancedStatus(str(exc), failed=True)
            errorBox("Config Validation", str(exc), parent=self)
            return
        self.editor_raw_config.setPlainText(json.dumps(normalized, ensure_ascii=False, indent=2))
        self._setAdvancedStatus("Config validated and normalized.")

    def applyRawConfig(self):
        try:
            draft = json.loads(self.editor_raw_config.toPlainText())
            if not isinstance(draft, dict):
                raise ValueError("Config must be a JSON object.")
            live = copy.deepcopy(self.app.getConfig().getConfigSnapshot())
            base = self._advanced_base_snapshot
            merged, conflicts = self._mergeConfigSnapshots(base, live, draft)
            if conflicts:
                resolution = self._chooseConfigConflictResolution(conflicts)
                if resolution == "cancel":
                    return
                merged, _ = self._mergeConfigSnapshots(
                    base, live, draft, conflict_choice=resolution
                )
            normalized = self.app.getConfig().validateConfigSnapshot(merged)
            self.app.replaceConfig(normalized)
        except Exception as exc:
            self._setAdvancedStatus(str(exc), failed=True)
            errorBox("Config Apply Failed", str(exc), parent=self)
            return
        self.refreshFromApp(reload_advanced=True)
        self._setAdvancedStatus("Config applied.")

    def resetToDisk(self):
        try:
            self.app.reloadConfigFromDisk()
        except Exception as exc:
            self._setAdvancedStatus(str(exc), failed=True)
            errorBox("Reload Config Failed", str(exc), parent=self)
            return
        self.refreshFromApp(reload_advanced=True)
        self._setAdvancedStatus("Reloaded config from disk.")


class GlobalColumnTypesDialog(ScreenSafeDialog):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("Global Column Types")
        self.resize(860, 540)
        self._loading = False
        self._initUi()
        self._loadFromApp()

    def _initUi(self):
        layout, footer = self.buildScrollableContent()

        info = QLabel(
            "Global column types are shared defaults for alias matching and accent colors across boards."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table_types = QTableWidget(0, 5, self)
        self.table_types.setHorizontalHeaderLabels(["Type ID", "Label", "Aliases", "Accent", "Built-In"])
        self.table_types.verticalHeader().setVisible(False)
        self.table_types.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_types.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_types.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_types.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_types.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table_types.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table_types.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table_types.itemChanged.connect(self._typeItemChanged)
        layout.addWidget(self.table_types, 1)

        buttons_row = QWidget(self)
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_row.setLayout(buttons_layout)
        self.btn_add_type = QPushButton("Add Custom Type", self)
        self.btn_remove_type = QPushButton("Remove Selected Type", self)
        buttons_layout.addWidget(self.btn_add_type)
        buttons_layout.addWidget(self.btn_remove_type)
        buttons_layout.addStretch(1)
        layout.addWidget(buttons_row)

        dialog_buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, Qt.Horizontal, self)
        dialog_buttons.accepted.connect(self.applyAndAccept)
        dialog_buttons.rejected.connect(self.reject)
        footer.addWidget(dialog_buttons)

        self.btn_add_type.clicked.connect(self.addCustomType)
        self.btn_remove_type.clicked.connect(self.removeSelectedType)
        self.setStyleSheet(getSettingsDialogStyle(self.app.getMenuScale()))
        self.applyStyles()

    def applyStyles(self):
        scale = self.app.getMenuScale()
        input_style = getTaskEditorInputStyle(scale)
        button_style = getTopToolbarButtonStyle(scale)
        self.table_types.setStyleSheet(input_style)
        for button in (self.btn_add_type, self.btn_remove_type):
            button.setStyleSheet(button_style)

    def _loadFromApp(self):
        self._loading = True
        self.table_types.blockSignals(True)
        self.table_types.setRowCount(0)
        catalog = self.app.getGlobalColumnTypeCatalog() if hasattr(self.app, "getGlobalColumnTypeCatalog") else defaultColumnTypeCatalog()
        for type_id, entry in catalog.items():
            self._appendTypeRow(type_id, entry)
        self.table_types.blockSignals(False)
        self._loading = False

    def _appendTypeRow(self, type_id, entry):
        row = self.table_types.rowCount()
        self.table_types.insertRow(row)
        type_item = QTableWidgetItem(str(type_id))
        type_item.setFlags(type_item.flags() & ~Qt.ItemIsEditable)
        type_item.setData(Qt.UserRole, bool(entry.get("builtin", False)))
        label_item = QTableWidgetItem(str(entry.get("label", "")))
        aliases_item = QTableWidgetItem(", ".join(entry.get("aliases", [])))
        accent_combo = AccentColorCombo(self.table_types)
        accent_combo.setColor(entry.get("accent_color", ""))
        accent_combo.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        builtin_item = QTableWidgetItem("Yes" if entry.get("builtin", False) else "No")
        builtin_item.setFlags(builtin_item.flags() & ~Qt.ItemIsEditable)
        builtin_item.setTextAlignment(Qt.AlignCenter)
        self.table_types.setItem(row, 0, type_item)
        self.table_types.setItem(row, 1, label_item)
        self.table_types.setItem(row, 2, aliases_item)
        self.table_types.setCellWidget(row, 3, accent_combo)
        self.table_types.setItem(row, 4, builtin_item)

    def _typeItemChanged(self, item):
        if self._loading or item is None or item.column() != 1:
            return
        type_item = self.table_types.item(item.row(), 0)
        if type_item is None or bool(type_item.data(Qt.UserRole)):
            return
        new_type_id = slugifyColumnTypeLabel(item.text())
        self.table_types.blockSignals(True)
        type_item.setText(new_type_id)
        self.table_types.blockSignals(False)

    def _currentCatalog(self, strict=True):
        catalog = {}
        for row in range(self.table_types.rowCount()):
            type_item = self.table_types.item(row, 0)
            label_item = self.table_types.item(row, 1)
            aliases_item = self.table_types.item(row, 2)
            accent_combo = self.table_types.cellWidget(row, 3)
            builtin = bool(type_item.data(Qt.UserRole)) if type_item else False
            type_id = str(type_item.text() if type_item else "").strip()
            label = str(label_item.text() if label_item else "").strip()
            if not builtin:
                type_id = slugifyColumnTypeLabel(label)
            if not type_id:
                if strict:
                    raise ValueError("Each type requires a label.")
                return self.app.getGlobalColumnTypeCatalog()
            if type_id in catalog:
                if strict:
                    raise ValueError(f"Duplicate type id '{type_id}'")
                return self.app.getGlobalColumnTypeCatalog()
            aliases = []
            if aliases_item is not None:
                aliases = [alias.strip() for alias in aliases_item.text().split(",") if alias.strip()]
            catalog[type_id] = {
                "label": label,
                "aliases": aliases,
                "accent_color": accent_combo.color() if accent_combo else "",
                "builtin": builtin,
            }
        try:
            return normalizeColumnTypeCatalog(catalog, require_defaults=True)
        except Exception:
            if strict:
                raise
            return self.app.getGlobalColumnTypeCatalog()

    def addCustomType(self):
        existing_ids = {
            str(self.table_types.item(row, 0).text())
            for row in range(self.table_types.rowCount())
            if self.table_types.item(row, 0)
        }
        base = "custom_type"
        candidate = base
        suffix = 2
        while candidate in existing_ids:
            candidate = f"{base}_{suffix}"
            suffix += 1
        self._appendTypeRow(
            candidate,
            {"label": "Custom Type", "aliases": [], "accent_color": "", "builtin": False},
        )

    def removeSelectedType(self):
        row = self.table_types.currentRow()
        if row < 0:
            return
        type_item = self.table_types.item(row, 0)
        if type_item is None:
            return
        if bool(type_item.data(Qt.UserRole)):
            errorBox("Global Column Types", "Built-in column types cannot be removed.", parent=self)
            return
        self.table_types.removeRow(row)

    def applyAndAccept(self):
        try:
            catalog = self._currentCatalog()
            self.app.setGlobalColumnTypeCatalog(catalog)
        except Exception as exc:
            errorBox("Global Column Types", str(exc), parent=self)
            return
        self.accept()


class BoardColumnTypesDialog(ScreenSafeDialog):
    ROW_SOURCE_ROLE = Qt.UserRole
    ROW_INHERITED_ROLE = Qt.UserRole + 1
    ROW_BUILTIN_ROLE = Qt.UserRole + 2

    def __init__(self, board, app, parent=None):
        super().__init__(parent)
        self.board = board
        self.app = app
        self.setWindowTitle(f"Column Types: {board.title}")
        self.resize(980, 620)
        self._loading = False
        self.global_catalog = (
            self.app.getGlobalColumnTypeCatalog()
            if hasattr(self.app, "getGlobalColumnTypeCatalog")
            else defaultColumnTypeCatalog()
        )
        self.local_overrides = (
            self.board.getColumnTypeCatalogOverrides()
            if hasattr(self.board, "getColumnTypeCatalogOverrides")
            else normalizeColumnTypeCatalogOverrides(
                self.board.getColumnTypeCatalog() if hasattr(self.board, "getColumnTypeCatalog") else {}
            )
        )
        self._initUi()
        self._loadFromBoard()

    def _initUi(self):
        layout, footer = self.buildScrollableContent()

        self.tabs = QTabWidget(self)
        layout.addWidget(self.tabs, 1)

        self.types_tab = QWidget(self)
        self.types_tab.setAttribute(Qt.WA_StyledBackground, True)
        self.columns_tab = QWidget(self)
        self.columns_tab.setAttribute(Qt.WA_StyledBackground, True)
        self.tabs.addTab(self.types_tab, "Types")
        self.tabs.addTab(self.columns_tab, "Columns")

        self._buildTypesTab()
        self._buildColumnsTab()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, Qt.Horizontal, self)
        buttons.accepted.connect(self.applyAndAccept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        self.setStyleSheet(getSettingsDialogStyle(self.app.getMenuScale()))

    def _buildTypesTab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.types_tab.setLayout(layout)

        info = QLabel(
            "Global types come from Settings. Editing a global row here creates a board-local override."
        )
        info.setWordWrap(True)

        self.table_types = QTableWidget(0, 5, self.types_tab)
        self.table_types.setHorizontalHeaderLabels(["Type ID", "Label", "Aliases", "Accent", "Source"])
        self.table_types.verticalHeader().setVisible(False)
        self.table_types.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_types.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_types.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_types.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_types.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table_types.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table_types.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table_types.itemChanged.connect(self._typeItemChanged)

        self.btn_add_type = QPushButton("Add Custom Type", self.types_tab)
        self.btn_remove_type = QPushButton("Remove Selected Override", self.types_tab)
        buttons_row = QWidget(self.types_tab)
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_row.setLayout(buttons_layout)
        buttons_layout.addWidget(self.btn_add_type)
        buttons_layout.addWidget(self.btn_remove_type)
        buttons_layout.addStretch(1)

        layout.addWidget(info)
        layout.addWidget(self.table_types, 1)
        layout.addWidget(buttons_row)

        self.btn_add_type.clicked.connect(self.addCustomType)
        self.btn_remove_type.clicked.connect(self.removeSelectedType)

    def _buildColumnsTab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.columns_tab.setLayout(layout)

        self.table_columns = QTableWidget(0, 4, self.columns_tab)
        self.table_columns.setHorizontalHeaderLabels(["Column", "Type Override", "Resolved Type", "Accent"])
        self.table_columns.verticalHeader().setVisible(False)
        self.table_columns.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_columns.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_columns.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table_columns.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_columns.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table_columns.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)

        info = QLabel("Leave a column on Auto to resolve its type from the merged global and board-local alias map.")
        layout.addWidget(info)
        layout.addWidget(self.table_columns, 1)

    def _loadFromBoard(self):
        self._loading = True
        self.table_types.blockSignals(True)
        self.table_types.setRowCount(0)
        effective_catalog = mergeColumnTypeCatalogs(self.global_catalog, self.local_overrides)
        for type_id, entry in effective_catalog.items():
            self._appendTypeRow(
                type_id,
                entry,
                source_kind="local" if type_id in self.local_overrides else "global",
                inherits_global=type_id in self.global_catalog,
            )
        self.table_types.blockSignals(False)
        self._loading = False
        self.syncColumnOverrideOptions()
        self.applyStyles()

    def applyStyles(self):
        scale = self.app.getMenuScale()
        input_style = getTaskEditorInputStyle(scale)
        button_style = getTopToolbarButtonStyle(scale)
        for table in (self.table_types, self.table_columns):
            table.setStyleSheet(input_style)
        for button in (self.btn_add_type, self.btn_remove_type):
            button.setStyleSheet(button_style)

    def _sourceLabel(self, source_kind, inherits_global):
        if source_kind == "local" and inherits_global:
            return "Local Override"
        if source_kind == "local":
            return "Board Local"
        return "Global"

    def _setRowSource(self, row, source_kind, inherits_global):
        source_item = self.table_types.item(row, 4)
        if source_item is None:
            source_item = QTableWidgetItem("")
            source_item.setFlags(source_item.flags() & ~Qt.ItemIsEditable)
            source_item.setTextAlignment(Qt.AlignCenter)
            self.table_types.setItem(row, 4, source_item)
        source_item.setText(self._sourceLabel(source_kind, inherits_global))
        source_item.setData(self.ROW_SOURCE_ROLE, str(source_kind))
        source_item.setData(self.ROW_INHERITED_ROLE, bool(inherits_global))
        type_item = self.table_types.item(row, 0)
        if type_item is not None:
            type_item.setData(self.ROW_SOURCE_ROLE, str(source_kind))
            type_item.setData(self.ROW_INHERITED_ROLE, bool(inherits_global))

    def _rowSource(self, row):
        source_item = self.table_types.item(row, 4)
        return str(source_item.data(self.ROW_SOURCE_ROLE) or "global") if source_item else "global"

    def _rowInheritsGlobal(self, row):
        source_item = self.table_types.item(row, 4)
        return bool(source_item.data(self.ROW_INHERITED_ROLE)) if source_item else False

    def _rowForAccentCombo(self, combo):
        for row in range(self.table_types.rowCount()):
            if self.table_types.cellWidget(row, 3) is combo:
                return row
        return -1

    def _appendTypeRow(self, type_id, entry, source_kind="global", inherits_global=False):
        row = self.table_types.rowCount()
        self.table_types.insertRow(row)
        type_item = QTableWidgetItem(str(type_id))
        type_item.setFlags(type_item.flags() & ~Qt.ItemIsEditable)
        type_item.setData(self.ROW_BUILTIN_ROLE, bool(entry.get("builtin", False)))
        label_item = QTableWidgetItem(str(entry.get("label", "")))
        aliases_item = QTableWidgetItem(", ".join(entry.get("aliases", [])))
        accent_combo = AccentColorCombo(self.table_types)
        accent_combo.setColor(entry.get("accent_color", ""))
        accent_combo.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        accent_combo.currentIndexChanged.connect(self._typeAccentChanged)

        self.table_types.setItem(row, 0, type_item)
        self.table_types.setItem(row, 1, label_item)
        self.table_types.setItem(row, 2, aliases_item)
        self.table_types.setCellWidget(row, 3, accent_combo)
        self._setRowSource(row, source_kind, inherits_global)

    def _typeAccentChanged(self, _index):
        if self._loading:
            return
        combo = self.sender()
        row = self._rowForAccentCombo(combo)
        if row < 0:
            return
        self._ensureRowIsLocalOverride(row)
        self.syncColumnOverrideOptions()

    def _ensureRowIsLocalOverride(self, row):
        if row < 0 or self._rowSource(row) == "local":
            return
        self._setRowSource(row, "local", self._rowInheritsGlobal(row))

    def _typeItemChanged(self, item):
        if self._loading:
            return
        if item is None:
            return
        row = item.row()
        if item.column() in (1, 2):
            self._ensureRowIsLocalOverride(row)
        type_item = self.table_types.item(row, 0)
        if item.column() == 1 and type_item is not None and not self._rowInheritsGlobal(row):
            new_type_id = slugifyColumnTypeLabel(item.text())
            self.table_types.blockSignals(True)
            type_item.setText(new_type_id)
            self.table_types.blockSignals(False)
            self._setRowSource(row, "local", new_type_id in self.global_catalog)
        self.syncColumnOverrideOptions()

    def _currentLocalOverrides(self, strict=True):
        catalog = {}
        for row in range(self.table_types.rowCount()):
            if self._rowSource(row) != "local":
                continue
            type_item = self.table_types.item(row, 0)
            label_item = self.table_types.item(row, 1)
            aliases_item = self.table_types.item(row, 2)
            accent_combo = self.table_types.cellWidget(row, 3)
            type_id = str(type_item.text() if type_item else "").strip()
            label = str(label_item.text() if label_item else "").strip()
            if not self._rowInheritsGlobal(row):
                type_id = slugifyColumnTypeLabel(label)
            if not type_id:
                if strict:
                    raise ValueError("Each type requires a label.")
                return self.local_overrides
            if type_id in catalog:
                if strict:
                    raise ValueError(f"Duplicate type id '{type_id}'")
                return self.local_overrides
            aliases = []
            if aliases_item is not None:
                aliases = [alias.strip() for alias in aliases_item.text().split(",") if alias.strip()]
            catalog[type_id] = {
                "label": label,
                "aliases": aliases,
                "accent_color": accent_combo.color() if accent_combo else "",
                "builtin": bool(type_item.data(self.ROW_BUILTIN_ROLE)) if type_item else False,
            }
        try:
            normalized = normalizeColumnTypeCatalogOverrides(catalog)
            mergeColumnTypeCatalogs(self.global_catalog, normalized)
            return normalized
        except Exception:
            if strict:
                raise
            return self.local_overrides

    def syncColumnOverrideOptions(self):
        if self._loading:
            return
        existing = {}
        for row in range(self.table_columns.rowCount()):
            name_item = self.table_columns.item(row, 0)
            combo = self.table_columns.cellWidget(row, 1)
            if name_item is None or combo is None:
                continue
            existing[str(name_item.data(Qt.UserRole) or "")] = str(combo.currentData() or "")

        preview_catalog = mergeColumnTypeCatalogs(self.global_catalog, self._currentLocalOverrides(strict=False))
        choices = [(type_id, entry["label"]) for type_id, entry in preview_catalog.items()]
        columns = self.board.getColumnsWidgets() if hasattr(self.board, "getColumnsWidgets") else []
        self.table_columns.setRowCount(0)
        for column in columns:
            row = self.table_columns.rowCount()
            self.table_columns.insertRow(row)
            name_item = QTableWidgetItem(column.title)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            name_item.setData(Qt.UserRole, getattr(column, "column_id", ""))
            combo = QComboBox(self.table_columns)
            combo.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
            resolved_type_id, resolved_entry = getResolvedColumnTypeEntry(
                column.title,
                column.getColumnType() if hasattr(column, "getColumnType") else "",
                preview_catalog,
            )
            combo.addItem(f"Auto ({resolved_entry.get('label', resolved_type_id.title())})", "")
            for type_id, label in choices:
                combo.addItem(label, type_id)
            selected = existing.get(getattr(column, "column_id", ""), column.getColumnType() if hasattr(column, "getColumnType") else "")
            index = combo.findData(selected)
            combo.setCurrentIndex(max(0, index))
            combo.currentIndexChanged.connect(lambda _=0, current_row=row: self._refreshColumnOverrideRow(current_row))

            resolved_item = QTableWidgetItem("")
            resolved_item.setFlags(resolved_item.flags() & ~Qt.ItemIsEditable)
            accent_item = QTableWidgetItem("")
            accent_item.setFlags(accent_item.flags() & ~Qt.ItemIsEditable)

            self.table_columns.setItem(row, 0, name_item)
            self.table_columns.setCellWidget(row, 1, combo)
            self.table_columns.setItem(row, 2, resolved_item)
            self.table_columns.setItem(row, 3, accent_item)
            self._refreshColumnOverrideRow(row)

    def _refreshColumnOverrideRow(self, row):
        name_item = self.table_columns.item(row, 0)
        combo = self.table_columns.cellWidget(row, 1)
        resolved_item = self.table_columns.item(row, 2)
        accent_item = self.table_columns.item(row, 3)
        if name_item is None or combo is None or resolved_item is None or accent_item is None:
            return
        catalog = mergeColumnTypeCatalogs(self.global_catalog, self._currentLocalOverrides(strict=False))
        override = str(combo.currentData() or "").strip()
        resolved_type_id, entry = getResolvedColumnTypeEntry(name_item.text(), override, catalog)
        resolved_item.setText(f"{entry.get('label', resolved_type_id.title())} ({resolved_type_id})")
        accent_item.setText(str(entry.get("accent_color", "") or ""))

    def addCustomType(self):
        existing_ids = {
            str(self.table_types.item(row, 0).text())
            for row in range(self.table_types.rowCount())
            if self.table_types.item(row, 0)
        }
        base = "custom_type"
        candidate = base
        suffix = 2
        while candidate in existing_ids:
            candidate = f"{base}_{suffix}"
            suffix += 1
        self._appendTypeRow(
            candidate,
            {"label": "Custom Type", "aliases": [], "accent_color": "", "builtin": False},
            source_kind="local",
            inherits_global=False,
        )
        self.syncColumnOverrideOptions()

    def _typeUsedByColumnOverride(self, type_id):
        for index in range(self.table_columns.rowCount()):
            combo = self.table_columns.cellWidget(index, 1)
            if combo is not None and str(combo.currentData() or "").strip() == type_id:
                return True
        return False

    def removeSelectedType(self):
        row = self.table_types.currentRow()
        if row < 0:
            return
        type_item = self.table_types.item(row, 0)
        if type_item is None:
            return
        type_id = str(type_item.text() or "").strip()
        source_kind = self._rowSource(row)
        inherits_global = self._rowInheritsGlobal(row)
        if source_kind != "local":
            errorBox(
                "Column Types",
                "This type is inherited from global settings. Edit it to create a board-local override, or change it globally from Settings.",
                parent=self,
            )
            return
        if not inherits_global and self._typeUsedByColumnOverride(type_id):
            errorBox(
                "Column Types",
                "Reassign columns that use this local type before removing it.",
                parent=self,
            )
            return
        if inherits_global:
            global_entry = self.global_catalog.get(type_id)
            if global_entry is None:
                self.table_types.removeRow(row)
                self.syncColumnOverrideOptions()
                return
            self._loading = True
            self.table_types.blockSignals(True)
            label_item = self.table_types.item(row, 1)
            aliases_item = self.table_types.item(row, 2)
            accent_combo = self.table_types.cellWidget(row, 3)
            if label_item is not None:
                label_item.setText(str(global_entry.get("label", "")))
            if aliases_item is not None:
                aliases_item.setText(", ".join(global_entry.get("aliases", [])))
            if accent_combo is not None:
                accent_combo.setColor(global_entry.get("accent_color", ""))
            self._setRowSource(row, "global", True)
            self.table_types.blockSignals(False)
            self._loading = False
        else:
            self.table_types.removeRow(row)
        self.syncColumnOverrideOptions()

    def _columnOverrides(self):
        overrides = {}
        for row in range(self.table_columns.rowCount()):
            name_item = self.table_columns.item(row, 0)
            combo = self.table_columns.cellWidget(row, 1)
            if name_item is None or combo is None:
                continue
            overrides[str(name_item.data(Qt.UserRole) or "")] = str(combo.currentData() or "").strip()
        return overrides

    def applyAndAccept(self):
        try:
            local_overrides = self._currentLocalOverrides()
            overrides = self._columnOverrides()
            self.board.applyColumnTypeConfiguration(local_overrides, overrides)
        except Exception as exc:
            errorBox("Column Types", str(exc), parent=self)
            return
        self.accept()
