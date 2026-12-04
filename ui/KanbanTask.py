from dataclasses import dataclass
from collections import OrderedDict
from math import ceil
import hashlib
import re
import threading

from PyQt5 import sip
from PyQt5.QtWidgets import (
    QWidget, QPushButton, QFrame, QSizePolicy, QTextEdit, QStackedWidget,
    QLineEdit, QComboBox, QCheckBox, QLabel, QApplication, QDateEdit, QFileDialog, QMenu,
    QToolButton, QInputDialog, QToolTip, QBoxLayout
)
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, pyqtSignal, QDate, QObject
from PyQt5.QtGui import (
    QDrag, QImage, QPixmap, QTextCursor, QTextFormat, QTextDocument, QFontMetrics, QTextBlockFormat,
    QDesktopServices,
)
from PyQt5.QtCore import QMimeData, QRegularExpression, QSignalBlocker, QUrl
from PyQt5.QtGui import QColor, QFont, QIcon, QKeySequence, QSyntaxHighlighter, QTextCharFormat, QTextListFormat, QTextImageFormat

from .utils import *
from .markdown_outline import (
    MarkdownChecklistControls, prepareMarkdownSource, toggleRichChecklist, updatedChecklistSource,
)
from .due_dates import dueDateKind, matchesDueFilter, parseDueDate
from .const import *
from .CustomWidget import *
from common.assets import copyFileToManagedAsset, createManagedAssetTarget, isSupportedImageFile, managedAssetMarkdownPath
from common.common import TASK_PRIORITY_VALUES, normalizeTaskData, utcNowIso

import os
import sys
import time
import weakref


def _qtObjectDeleted(obj):
    if obj is None:
        return True
    try:
        return sip.isdeleted(obj)
    except Exception:
        return False


@dataclass
class PreparedTaskView:
    task_data: dict
    search_index: str
    rendered_html: str = ""
    base_path: str = ""


_RENDERED_MARKDOWN_CACHE = OrderedDict()
_RENDERED_MARKDOWN_CACHE_LOCK = threading.Lock()
_RENDERED_MARKDOWN_CACHE_LIMIT = 2048


def _markdownCacheKey(markdown_text, base_path=""):
    source = str(markdown_text or "")
    digest = hashlib.sha256(source.encode("utf-8", errors="replace")).hexdigest()
    return (digest, str(base_path or ""))


def renderMarkdownHtmlCached(markdown_text, base_path=""):
    key = _markdownCacheKey(markdown_text, base_path=base_path)
    with _RENDERED_MARKDOWN_CACHE_LOCK:
        cached = _RENDERED_MARKDOWN_CACHE.get(key)
        if cached is not None:
            _RENDERED_MARKDOWN_CACHE.move_to_end(key)
            return cached
    rendered = renderMarkdownHtml(markdown_text, base_path=base_path)
    with _RENDERED_MARKDOWN_CACHE_LOCK:
        _RENDERED_MARKDOWN_CACHE[key] = rendered
        _RENDERED_MARKDOWN_CACHE.move_to_end(key)
        while len(_RENDERED_MARKDOWN_CACHE) > _RENDERED_MARKDOWN_CACHE_LIMIT:
            _RENDERED_MARKDOWN_CACHE.popitem(last=False)
    return rendered


def renderedHtmlForPreparedView(prepared_view, base_path=""):
    if not isinstance(prepared_view, PreparedTaskView):
        normalized = normalizeTaskData(prepared_view)
        return renderMarkdownHtmlCached(normalized.get("text", ""), base_path=base_path)
    resolved_base_path = str(prepared_view.base_path or base_path or "")
    if not prepared_view.rendered_html:
        prepared_view.rendered_html = renderMarkdownHtmlCached(
            prepared_view.task_data.get("text", ""),
            base_path=resolved_base_path,
        )
        prepared_view.base_path = resolved_base_path
    return prepared_view.rendered_html


def buildTaskSearchIndex(task_data):
    normalized = normalizeTaskData(task_data)
    parts = [
        normalized.get("text", ""),
        normalized.get("priority", ""),
        normalized.get("due", ""),
    ]
    return " ".join(str(part) for part in parts if part).lower()


def prepareTaskView(task_data, base_path="", render_html=False):
    normalized = normalizeTaskData(task_data)
    rendered_html = ""
    if render_html:
        rendered_html = renderMarkdownHtmlCached(normalized.get("text", ""), base_path=base_path)
    return PreparedTaskView(
        task_data=normalized,
        search_index=buildTaskSearchIndex(normalized),
        rendered_html=rendered_html,
        base_path=str(base_path or ""),
    )


def prepareBoardTaskViews(columns_data, base_path="", render_html=False):
    prepared_columns = []
    for column in list(columns_data or []):
        if not isinstance(column, dict):
            continue
        prepared_columns.append(
            {
                "column_name": column.get("column_name", ""),
                "column_id": column.get("column_id"),
                "position": column.get("position"),
                "accent_color": column.get("accent_color", ""),
                "column_type": column.get("column_type", ""),
                "prepared_tasks": [
                    prepareTaskView(task, base_path=base_path, render_html=render_html)
                    for task in list(column.get("tasks", []) or [])
                ],
            }
        )
    return prepared_columns


def cardDueKind(card, raw, parsed):
    column = getattr(card, "parent_column", None)
    completed = getattr(column, "isCompletionColumn", lambda: False)()
    return dueDateKind(raw, parsed, completed=completed)


def formatCardDueDate(parsed_due, raw, kind):
    """Format the existing due value for both card densities and preview paths."""
    if kind == "due_today":
        return "Today"
    if kind == "due_overdue":
        return "Overdue"
    if not parsed_due.isValid():
        return raw
    date_format = "d MMM" if parsed_due.year() == QDate.currentDate().year() else "d MMM yyyy"
    return parsed_due.toString(date_format)


class CompactCardDisclosure(QWidget):
    """Lazily shared summary row for compact hydrated and preview cards."""

    expansionRequested = pyqtSignal(bool)

    def __init__(self, parent, edit=None, delete=None, move=None):
        super().__init__(parent)
        self._appearance = None
        self.setObjectName("compact-card-summary")
        layout = hBoxLeft(spacing=6, no_margin=True, l=0, r=0, t=0, b=0)
        self.setLayout(layout)
        self.toggle = QPushButton("▸", self)
        self.toggle.setCursor(Qt.ArrowCursor)
        self.toggle.setObjectName("compact-card-disclosure")
        self.toggle.setCheckable(True)
        self.toggle.setFocusPolicy(Qt.StrongFocus)
        self.toggle.clicked.connect(self.expansionRequested.emit)
        layout.addWidget(self.toggle)
        self.title = QLabel(self)
        self.title.setObjectName("compact-card-title")
        self.title.setProperty("compactCardPart", "title")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setMinimumWidth(0)
        self._full_title = ""
        self.title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.title, 1)
        self.priority = QLabel(self)
        self.priority.setObjectName("compact-card-priority")
        self.priority.setProperty("compactCardPart", "priority")
        self.priority.setTextFormat(Qt.PlainText)
        layout.addWidget(self.priority)
        self.due = QLabel(self)
        self.due.setObjectName("compact-card-due")
        self.due.setProperty("compactCardPart", "due")
        self.due.setTextFormat(Qt.PlainText)
        layout.addWidget(self.due)
        self.actions = QToolButton(self)
        self.actions.setCursor(Qt.ArrowCursor)
        self.actions.setText("⋯")
        self.actions.setAccessibleName("Card actions")
        self.actions.setToolTip("Card actions")
        self.actions.setFocusPolicy(Qt.StrongFocus)
        self.actions.setPopupMode(QToolButton.InstantPopup)
        if edit is not None:
            self.action_menu = _buildCardActionMenu(self.actions, edit, delete, move)
        layout.addWidget(self.actions)
        self.title.installEventFilter(self)
        self.setStyleSheet("""
            QWidget#compact-card-summary, QWidget#compact-card-summary QLabel {
                background: transparent;
                border: none;
                padding: 0;
            }
            QLabel#compact-card-title { font-weight: 600; }
        """)
        self.hide()

    def applyAppearance(self, scale, font_scale):
        """Size the disclosure and preserve the same title space before hydration."""
        typography = getCardTypography(font_scale)
        title_color = UI_COLORS["card_text"]
        appearance = (getActiveStylePreset(), scale, getActiveTheme(), typography["compact_title_font"], title_color)
        if appearance == self._appearance:
            return
        self._appearance = appearance
        self.layout().setSpacing(max(4, round(6 * scale)))
        has_menu = self.actions.menu() is not None
        policy = self.actions.sizePolicy()
        policy.setRetainSizeWhenHidden(not has_menu)
        self.actions.setSizePolicy(policy)
        self.actions.setVisible(has_menu)
        size = max(22, round(24 * scale))
        self.toggle.setFixedSize(size, size)
        self.actions.setFixedSize(size, size)
        bento = getActiveStylePreset() == "bento"
        ink = title_color if bento else UI_COLORS["text_primary"]
        hover = UI_COLORS["accent_soft"]
        if bento:
            tint = QColor(UI_COLORS["accent"])
            hover = f"rgba({tint.red()}, {tint.green()}, {tint.blue()}, 45)"
        style = f"""
                QPushButton, QToolButton {{
                    background: transparent;
                    color: {ink};
                    border: 1px solid transparent;
                    padding: 0;
                }}
                QPushButton:hover, QToolButton:hover {{
                    background: {hover};
                }}
                QPushButton:focus, QToolButton:focus {{
                    border-color: {UI_COLORS['input_focus']};
                }}
                QToolButton::menu-indicator {{ image: none; width: 0; }}
            """
        self.title.setStyleSheet(
            f"font-size: {typography['compact_title_font']}px; color: {title_color}; "
            f"font-family: {CLASSIC_UI_FONTS}; font-weight: 600;"
        )
        self.toggle.setStyleSheet(style)
        self.actions.setStyleSheet(style)
        if has_menu:
            self.action_menu.setStyleSheet(getPopupMenuStyle(scale))

    def eventFilter(self, watched, event):
        if watched is self.title and event.type() in (QEvent.Resize, QEvent.FontChange):
            self._updateElidedTitle()
        return super().eventFilter(watched, event)

    def setSummary(self, markdown_text, priority, due, due_kind="neutral"):
        title = next((line.strip() for line in str(markdown_text or "").splitlines() if line.strip()), "(untitled)")
        title = re.sub(r"!?\[([^]]+)\]\([^)]*\)", r"\1", title)
        title = re.sub(r"^\s{0,3}#{1,6}\s+", "", title).strip()
        title = re.sub(r"[`*_~]", "", title) or "(untitled)"
        self._full_title = title
        self.title.setToolTip(title)
        self.title.setAccessibleName(title)
        self._updateElidedTitle()
        self.priority.setText(str(priority or "").title())
        text = str(due or "")
        self.due.setText(f"· {text}" if priority and text else text)
        self.priority.setToolTip(f"{str(priority).title()} priority" if priority else "")
        font_scale = self.parentWidget().app.getCardFontScale()
        self.priority.setStyleSheet(getTaskMetadataChipStyle(
            f"priority_{priority}", font_scale,
        ))
        self.due.setStyleSheet(getTaskMetadataChipStyle(
            due_kind, font_scale,
        ))
        self.priority.setVisible(bool(priority))
        self.due.setVisible(bool(due))

    def _updateElidedTitle(self):
        self.title.setText(QFontMetrics(self.title.font()).elidedText(
            self._full_title, Qt.ElideRight, max(1, self.title.width())
        ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._updateElidedTitle()

    def setExpanded(self, expanded):
        expanded = bool(expanded)
        self.toggle.setChecked(expanded)
        self.toggle.setText("▾" if expanded else "▸")
        label = "Collapse card details" if expanded else "Expand card details"
        self.toggle.setAccessibleName(label)
        self.toggle.setAccessibleDescription(
            "Hide the full Markdown card content" if expanded else "Show the full Markdown card content"
        )
        self.toggle.setToolTip(label)


def applyCardLayoutDensity(layout, compact_collapsed, scale, detailed=False, *, editing=False):
    """Apply the shared viewing proportions or the inline editor insets."""
    if editing:
        side, vertical, gap = 12, 10, 7
    elif detailed:
        side, vertical, gap = 16, 12, 6
    elif compact_collapsed:
        side, vertical, gap = 12, 4, 2
    else:
        side, vertical, gap = 12, 8, 6
    side = max(6, round(side * scale))
    vertical = max(1, round(vertical * scale))
    trailing = side + _detailedActionSize(scale) if detailed and not editing else side
    layout.setContentsMargins(side, vertical, trailing, vertical)
    layout.setSpacing(max(2, round(gap * scale)))


def _detailedActionSize(scale):
    return max(22, round(24 * scale))


def _buildCardActionMenu(button, edit, delete, move=None):
    menu = QMenu(button)
    menu.addAction("Edit card", edit)
    if move is not None:
        menu.addAction("Move to column…", move)
    if delete is not None:
        menu.addSeparator()
        menu.addAction("Delete card", delete)
    button.setMenu(menu)
    button.setPopupMode(QToolButton.InstantPopup)
    return menu


# Markdown Editor
#
class MarkdownSourceHighlighter(QSyntaxHighlighter):
    """Show common Markdown emphasis in the source without changing its text."""

    _heading = QRegularExpression(r"^ {0,3}#{1,6}(?:\s|$).*")
    _bold = QRegularExpression(r"(?<![\\*])\*\*(?![\s*]).+?(?<!\s)\*\*(?!\*)")
    _italic = QRegularExpression(r"(?<![\\*])\*(?![\s*]).+?(?<![\s*])\*(?!\*)")

    def __init__(self, document):
        super().__init__(document)
        self.checklist_labels = {}
        self.applyPalette()

    def applyPalette(self):
        heading_format = QTextCharFormat()
        heading_format.setFontWeight(QFont.DemiBold)
        heading_format.setProperty(QTextFormat.FontPixelSize, getattr(self.document(), "outline_heading_size", 16))
        heading_format.setForeground(QColor(UI_COLORS["icon_accent"]))
        bold_format = QTextCharFormat()
        bold_format.setFontWeight(QFont.Bold)
        italic_format = QTextCharFormat()
        italic_format.setFontItalic(True)
        self._formats = (
            (self._heading, heading_format),
            (self._bold, bold_format),
            (self._italic, italic_format),
        )
        self.rehighlight()

    def updateChecklistLabels(self):
        labels = {}
        prepareMarkdownSource(self.document().toPlainText(), checklist_labels=labels)
        if labels != self.checklist_labels:
            self.checklist_labels = labels
            self.rehighlight()

    def highlightBlock(self, text):
        label_start = self.checklist_labels.get(self.currentBlock().blockNumber())
        mono = markdownChecklistTextFormat(getattr(self.document(), "checklist_text_size", 14))
        if label_start is not None:
            self.setFormat(label_start, self.currentBlock().length() - 1 - label_start, mono)
        for pattern, formatting in self._formats:
            matches = pattern.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                style = formatting
                if label_start is not None and match.capturedStart() >= label_start:
                    style = QTextCharFormat(formatting)
                    style.merge(mono)
                self.setFormat(match.capturedStart(), match.capturedLength(), style)


class FormattedCardDocument(QTextDocument):
    """Size image resources for the editor without changing text or undo history."""

    def __init__(self, parent):
        super().__init__(parent)
        self._original_images = {}
        self._image_width = 0

    def _fitImage(self, image):
        if 0 < self._image_width < image.width():
            return image.scaledToWidth(self._image_width, Qt.SmoothTransformation)
        return image

    def loadResource(self, resource_type, name):
        resource = super().loadResource(resource_type, name)
        if resource_type == self.ImageResource and isinstance(resource, (QImage, QPixmap)):
            self._original_images[name] = resource
            return self._fitImage(resource)
        return resource

    def setImageWidth(self, width):
        if self._image_width == width:
            return
        self._image_width = width
        if self._original_images:
            for name, image in self._original_images.items():
                self.addResource(self.ImageResource, name, self._fitImage(image))
            self.markContentsDirty(0, self.characterCount())


class RichMarkdownHighlighter(QSyntaxHighlighter):
    """Style headings, code, and checklist labels without rewriting Markdown."""

    def highlightBlock(self, text):
        fmt = self.currentBlock().blockFormat()
        if fmt.headingLevel():
            heading = QTextCharFormat()
            heading.setFontWeight(QFont.DemiBold)
            heading.setProperty(QTextFormat.FontPixelSize, getattr(self.document(), "outline_heading_size", 16))
            heading.setProperty(QTextFormat.FontSizeAdjustment, 0)
            self.setFormat(0, self.currentBlock().length() - 1, heading)
        elif int(fmt.marker()) in (1, 2) and not fmt.intProperty(QTextFormat.BlockQuoteLevel):
            size = getattr(self.document(), "checklist_text_size", 14)
            self.setFormat(0, self.currentBlock().length() - 1, markdownChecklistTextFormat(size))
        elif fmt.hasProperty(QTextFormat.BlockCodeFence):
            code = QTextCharFormat()
            code.setFontFamily("DejaVu Sans Mono")
            code.setFontFixedPitch(True)
            self.setFormat(0, self.currentBlock().length() - 1, code)


class MarkdownEditor(QTextEdit):
    _rich_shortcuts = ((QKeySequence.Bold, "Bold"), (QKeySequence.Italic, "Italic"))
    _list_prefix = re.compile(r"(?:[-+*]|1[.)])")
    _task_prefix = re.compile(r"(?:[-+*] )?\[([ xX])\]")
    _inline_shortcuts = (
        ("*", re.compile(r"(?<![\\*])\*\*([^*\s](?:[^*]*?[^*\s])?)\*\*$"), "Bold"),
        ("*", re.compile(r"(?<![\\*])\*([^*\s](?:[^*]*?[^*\s])?)\*$"), "Italic"),
        ("`", re.compile(r"(?<![\\`])`([^`]+)`$"), "Inline code"),
    )

    def __init__(self, name=None, color=None, parent: QStackedWidget=None, *, rich=False):
        super().__init__(parent)
        setWidgetName(self, name)
        self._rich = rich
        self.setAcceptRichText(rich)
        self.setAccessibleName("Formatted card text" if rich else "Markdown source")
        self.setUndoRedoEnabled(True)
        if rich:
            self.setDocument(FormattedCardDocument(self))
            self.rich_markdown_highlighter = RichMarkdownHighlighter(self.document())
            self.checklist_controls = MarkdownChecklistControls(
                self, lambda items: toggleRichChecklist(self, items), rich=True,
            )
        else:
            self.markdown_highlighter = MarkdownSourceHighlighter(self.document())
        setTabWidth(self, 4)
        setColorQTextEdit(self, color)
        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._last_height = None
        self._surface_style = ""
        self.textChanged.connect(self.adjustHeight)
        self._markdown_style_timer = QTimer(self)
        self._markdown_style_timer.setSingleShot(True)
        self._markdown_style_timer.timeout.connect(self._refreshMarkdownPresentation)
        self.document().contentsChange.connect(self._scheduleMarkdownPresentation)
        self.applySurfaceStyle(DEFAULT_MENU_SCALE, editing=True)
    
    def _scheduleMarkdownPresentation(self, _position, _removed, _added):
        self._markdown_style_timer.start(0)

    def _refreshMarkdownPresentation(self):
        size = getattr(self.document(), "outline_heading_size", 16)
        applyMarkdownBands(self, editor=True, source=not self._rich, heading_size=size)
        if self._rich:
            self.checklist_controls.enabled = not self.isReadOnly()
            self.checklist_controls.refresh()
        else:
            self.markdown_highlighter.updateChecklistLabels()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        controls = getattr(self, "checklist_controls", None)
        if controls is not None:
            controls.place()

    def paintEvent(self, event):
        paintMarkdownSectionBodies(self, event.rect())
        super().paintEvent(event)
        paintMarkdownQuoteRails(self, event.rect(), getattr(self, "markdown_editor_rails", {}), None)
        paintMarkdownHeadingArrows(self, event.rect())

    def _contentHeight(self):
        document = self.document()
        viewport_width = max(1, self.viewport().width())
        if abs(document.textWidth() - viewport_width) > 1:
            document.setTextWidth(viewport_width)
        frame = self.frameWidth() * 2
        margins = self.contentsMargins().top() + self.contentsMargins().bottom()
        scrollbar = self.horizontalScrollBar()
        scrollbar_height = scrollbar.sizeHint().height() if scrollbar.maximum() else 0
        minimum = self.fontMetrics().lineSpacing() * 4 + 2 * document.documentMargin()
        return ceil(max(minimum, document.size().height())) + frame + margins + scrollbar_height + 1

    def adjustHeight(self):
        doc_height = self._contentHeight()
        if doc_height == self._last_height:
            return
        self._last_height = doc_height
        self.setMinimumHeight(doc_height)
        self.setMaximumHeight(doc_height)
        self.updateGeometry()
        if self.parent() and hasattr(self.parent(), "syncCurrentHeight"):
            self.parent().syncCurrentHeight()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._rich:
            width = self.viewport().width() - 2 * self.document().documentMargin()
            self.document().setImageWidth(max(1, int(width)))
            self.checklist_controls.place()
        self.adjustHeight()

    def event(self, event):
        if (event.type() == QEvent.ShortcutOverride and self._rich and not self.isReadOnly()
                and any(event.matches(key) for key, _command in self._rich_shortcuts)):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if self._rich and not self.isReadOnly():
            for key, command in self._rich_shortcuts:
                if event.matches(key):
                    self.applyRichFormat(command)
                    return
            if not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
                if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                    cursor = self.textCursor()
                    if not cursor.hasSelection() and cursor.atBlockEnd() and cursor.blockFormat().headingLevel():
                        body = QTextBlockFormat()
                        body.setBottomMargin(4)
                        cursor.insertBlock(body, QTextCharFormat())
                        self.setTextCursor(cursor)
                        return
                if event.text() == " " and self._applyMarkdownBlockShortcut():
                    return
                if event.text() in ("*", "`") and self._applyMarkdownInlineShortcut(event.text()):
                    return
        super().keyPressEvent(event)

    def _applyMarkdownBlockShortcut(self):
        """Convert a block prefix when the user types its terminating space."""
        cursor = self.textCursor()
        if cursor.hasSelection() or not cursor.atBlockEnd():
            return False
        prefix = cursor.block().text()
        block = cursor.blockFormat()
        task = self._task_prefix.fullmatch(prefix)
        heading = re.fullmatch(r"#{1,6}", prefix)
        if block.headingLevel() or block.hasProperty(QTextFormat.BlockCodeLanguage):
            return False
        if cursor.currentList() is not None and task is None:
            return False
        if not (task or heading or prefix == ">" or self._list_prefix.fullmatch(prefix)):
            return False
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        if heading:
            self._setHeadingLevel(cursor, len(prefix))
            cursor.setCharFormat(self._headingCharacterFormat(len(prefix)))
        elif prefix == ">":
            self._setQuoteLevel(cursor, 1)
        else:
            if cursor.currentList() is None:
                style = QTextListFormat.ListDecimal if prefix.startswith("1") else QTextListFormat.ListDisc
                cursor.createList(style)
            if task:
                block = cursor.blockFormat()
                # Qt 5's Python bindings expose MarkerType but omit the enum member names.
                marker = QTextBlockFormat.MarkerType(2 if task[1].lower() == "x" else 1)
                block.setMarker(marker)
                cursor.setBlockFormat(block)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        return True

    def _applyMarkdownInlineShortcut(self, delimiter):
        """Format a completed span in place and keep typing outside that span."""
        cursor = self.textCursor()
        if cursor.hasSelection() or cursor.blockFormat().hasProperty(QTextFormat.BlockCodeLanguage):
            return False
        before = QTextCursor(cursor)
        before.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
        text = before.selectedText() + delimiter
        if delimiter == "*" and text.count("`") % 2:
            return False
        for trigger, pattern, command in self._inline_shortcuts:
            match = pattern.search(text) if trigger == delimiter else None
            if match is None:
                continue
            original_format = cursor.charFormat()
            # Cursor offsets are UTF-16 units. The final delimiter is still a key event.
            suffix_length = len(match[0][:-1].encode("utf-16-le")) // 2
            cursor.setPosition(cursor.position() - suffix_length, QTextCursor.KeepAnchor)
            if original_format.fontFixedPitch():
                return False
            fmt = QTextCharFormat(original_format)
            if command == "Bold":
                fmt.setFontWeight(QFont.Bold)
            elif command == "Italic":
                fmt.setFontItalic(True)
            else:
                fmt.setFontFamily("monospace")
                fmt.setFontFixedPitch(True)
            cursor.insertText(match[1], fmt)
            self.setTextCursor(cursor)
            self.setCurrentCharFormat(original_format)
            return True
        return False

    def _setHeadingLevel(self, cursor, level):
        block = cursor.blockFormat()
        block.setHeadingLevel(level)
        size = getattr(self.document(), "outline_heading_size", 16)
        block.setLeftMargin(markdownHeadingIndent(level, size))
        top, bottom = markdownHeadingMargins(size, first=cursor.blockNumber() == 0) if level else (0, 4)
        block.setTopMargin(top)
        block.setBottomMargin(bottom)
        text = QTextCursor(cursor)
        text.setPosition(cursor.selectionEnd() - int(cursor.hasSelection()))
        text.movePosition(QTextCursor.EndOfBlock)
        end = text.position()
        text.setPosition(cursor.selectionStart())
        text.movePosition(QTextCursor.StartOfBlock)
        text.setPosition(end, QTextCursor.KeepAnchor)
        cursor.beginEditBlock()
        text.mergeCharFormat(self._headingCharacterFormat(level))
        cursor.mergeBlockFormat(block)
        cursor.endEditBlock()

    @staticmethod
    def _headingCharacterFormat(level):
        fmt = QTextCharFormat()
        fmt.setProperty(QTextFormat.FontSizeAdjustment, max(1, 4 - level) if level else 0)
        fmt.setFontWeight(QFont.Bold if level else QFont.Normal)
        return fmt

    @staticmethod
    def _setQuoteLevel(cursor, level):
        block = cursor.blockFormat()
        block.setProperty(QTextFormat.BlockQuoteLevel, level)
        block.setLeftMargin(18 * level)
        cursor.mergeBlockFormat(block)

    def applySurfaceStyle(self, scale, editing=True):
        card_scale = self.parent().app.getCardFontScale() if self.parent() and hasattr(self.parent(), "app") else DEFAULT_CARD_FONT_SCALE
        style = getTaskContentSurfaceStyle(scale, editing=editing, card_font_scale=card_scale)
        if style == self._surface_style:
            return
        self._surface_style = style
        self.setStyleSheet(style)
        self.document().setDocumentMargin(max(10, round(16 * scale)))
        typography = getCardTypography(card_scale)
        self.document().outline_heading_size = typography["markdown_heading_font"]
        self.document().checklist_text_size = typography["checklist_font"]
        if self._rich:
            self.rich_markdown_highlighter.rehighlight()
        else:
            self.markdown_highlighter.applyPalette()
        self._refreshMarkdownPresentation()
        self.adjustHeight()

    def canInsertFromMimeData(self, source):
        if self.isReadOnly():
            return False
        if self.parent() and hasattr(self.parent(), "canHandleEditorMimeData") and self.parent().canHandleEditorMimeData(source):
            return True
        return source.hasHtml() or super().canInsertFromMimeData(source)

    def createMimeDataFromSelection(self):
        """Copy formatted selections as rich text and source selections as plain text."""
        if self._rich:
            return super().createMimeDataFromSelection()
        mime = QMimeData()
        mime.setText(self.textCursor().selectedText().replace("\u2029", "\n"))
        return mime

    def insertFromMimeData(self, source):
        if self.isReadOnly():
            return
        if self.parent() and hasattr(self.parent(), "handleEditorMimeDataInsert") and self.parent().handleEditorMimeDataInsert(source):
            return
        if not self._rich and source.hasHtml():
            document = QTextDocument()
            document.setHtml(source.html())
            markdown = document.toMarkdown().rstrip("\n")
            if markdown:
                self.textCursor().insertText(markdown)
                return
        super().insertFromMimeData(source)

    def applyRichFormat(self, command):
        """Apply formatting in the editable document that will be saved as Markdown."""
        cursor = self.textCursor()
        if command in ("Bulleted list", "Numbered list"):
            style = QTextListFormat.ListDisc if command == "Bulleted list" else QTextListFormat.ListDecimal
            cursor.createList(style)
        elif command == "Heading":
            self._setHeadingLevel(cursor, 0 if cursor.blockFormat().headingLevel() else 2)
        elif command == "Quote":
            self._setQuoteLevel(cursor, 0 if cursor.blockFormat().intProperty(QTextFormat.BlockQuoteLevel) else 1)
        else:
            fmt = QTextCharFormat()
            if command == "Bold":
                fmt.setFontWeight(QFont.Normal if self.fontWeight() >= QFont.Bold else QFont.Bold)
            elif command == "Italic":
                fmt.setFontItalic(not self.fontItalic())
            elif command == "Inline code":
                fmt.setFontFamily("monospace")
                fmt.setFontFixedPitch(True)
            elif command == "Link":
                address, accepted = QInputDialog.getText(self, "Insert link", "Link address")
                if not accepted or not address.strip():
                    return
                address = address.strip()
                fmt.setAnchor(True)
                fmt.setAnchorHref(address)
                fmt.setForeground(QColor(UI_COLORS["accent"]))
                fmt.setFontUnderline(True)
                if not cursor.hasSelection():
                    cursor.insertText(address, fmt)
                    self.setTextCursor(cursor)
                    self.setFocus()
                    return
            self.mergeCurrentCharFormat(fmt)
        self.setFocus()

    def insertMarkdownFormat(self, opening, closing="", *, lines=False):
        """Apply a Markdown wrapper or line prefix as one undoable edit."""
        if self.isReadOnly():
            return
        cursor = self.textCursor()
        if lines:
            start, end = cursor.selectionStart(), cursor.selectionEnd()
            last_position = end - 1 if cursor.hasSelection() else end
            cursor.setPosition(start)
            cursor.movePosition(QTextCursor.StartOfBlock)
            start = cursor.position()
            cursor.setPosition(max(start, last_position))
            cursor.movePosition(QTextCursor.EndOfBlock)
            cursor.setPosition(start, QTextCursor.KeepAnchor)
            body = cursor.selectedText().replace("\u2029", "\n")
            prefixes = [opening + line if line.strip() else line for line in body.split("\n")]
            cursor.insertText("\n".join(prefixes) if body else opening)
        else:
            selected = cursor.selectedText().replace("\u2029", "\n")
            cursor.insertText(opening + selected + closing)
            if closing == "](https://)":
                cursor.movePosition(QTextCursor.Left)
                cursor.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, len("https://"))
            elif closing:
                cursor.movePosition(QTextCursor.Left, QTextCursor.MoveAnchor, len(closing))
        self.setTextCursor(cursor)
        self.setFocus()
    
    
        
# Markdown Viewer
#
class MarkdownViewer(RichTextEdit):
    checklistActivated = pyqtSignal(object)

    def __init__(self, color=None, name=None, parent: QStackedWidget= None):
        super().__init__(parent)
        setWidgetName(self,name)
        self.setReadOnly(True)
        self.setDisabled(False)
        # Column widgets handle card drops, including over rendered text.
        self.setAcceptDrops(False)
        setTabWidth(self, 4)
        setColorQTextEdit(self, color)
        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._last_height = None
        self._surface_style = ""
        self._document_ref = None
        self._adjust_height_slot = self.adjustHeight
        self.checklist_controls = MarkdownChecklistControls(self, self.checklistActivated.emit)
        self._bindDocument(self.document())
        self.applySurfaceStyle(DEFAULT_MENU_SCALE, editing=False)

    def _disconnectDocument(self, document):
        if document is None:
            return
        slot = getattr(self, "_adjust_height_slot", self.adjustHeight)
        try:
            document.contentsChanged.disconnect(slot)
        except Exception:
            pass

    def detachDocumentSignals(self):
        documents = []
        try:
            documents.append(self.document())
        except Exception:
            pass
        explicit_document = getattr(self, "_document_ref", None)
        if explicit_document is not None:
            documents.append(explicit_document)
        seen = set()
        for document in documents:
            if document is None:
                continue
            key = id(document)
            if key in seen:
                continue
            seen.add(key)
            self._disconnectDocument(document)

    def _bindDocument(self, document):
        if document is None:
            return
        self._disconnectDocument(document)
        document.contentsChanged.connect(getattr(self, "_adjust_height_slot", self.adjustHeight))

    def setDocument(self, document):
        try:
            current = self.document()
        except Exception:
            current = None
        previous = getattr(self, "_document_ref", None)
        if current is not None and current is not document:
            self._disconnectDocument(current)
        if previous is not None and previous is not document:
            self._disconnectDocument(previous)
        self._document_ref = document
        super().setDocument(document)
        self._bindDocument(document)
        applyMarkdownBands(self)
        self.adjustHeight()
        self.checklist_controls.refresh()

    def _fitInlineImages(self, document, viewport_width):
        """Fit rendered images without changing the stored Markdown or aspect ratio.

        Cache native dimensions on the document image format so widening a column
        restores the image up to its original size. Never upscale small images.
        """
        signature = (id(document), document.revision(), viewport_width)
        if signature == getattr(self, "_image_fit_signature", None):
            return
        guard = QSignalBlocker(document)
        block = document.begin()
        while block.isValid():
            item = block.begin()
            while not item.atEnd():
                fragment = item.fragment()
                if fragment.isValid() and fragment.charFormat().isImageFormat():
                    fmt = fragment.charFormat().toImageFormat()
                    key = QTextFormat.UserProperty + 1
                    original_width = fmt.property(key)
                    original_height = fmt.property(key + 1)
                    if not original_width or not original_height:
                        resource = document.resource(QTextDocument.ImageResource, QUrl(fmt.name()))
                        original_width = fmt.width() or (resource.width() if hasattr(resource, 'width') else 0)
                        original_height = fmt.height() or (resource.height() if hasattr(resource, 'height') else 0)
                    if original_width and original_height:
                        width = min(float(original_width), max(1, viewport_width - 2 * document.documentMargin()))
                        height = width * float(original_height) / float(original_width)
                        if fmt.width() != width or fmt.height() != height:
                            fmt.setProperty(key, original_width)
                            fmt.setProperty(key + 1, original_height)
                            fmt.setWidth(width)
                            fmt.setHeight(height)
                            cursor = QTextCursor(document)
                            cursor.setPosition(fragment.position())
                            cursor.setPosition(fragment.position() + fragment.length(), QTextCursor.KeepAnchor)
                            cursor.setCharFormat(fmt)
                item += 1
            block = block.next()
        del guard
        self._image_fit_signature = (id(document), document.revision(), viewport_width)

    def _contentHeight(self):
        if _qtObjectDeleted(self):
            return 30
        document = self.document()
        viewport_width = max(1, self.viewport().width())
        self._fitInlineImages(document, viewport_width)
        if abs(document.textWidth() - viewport_width) > 1:
            document.setTextWidth(viewport_width)
        frame = self.frameWidth() * 2
        margins = self.contentsMargins().top() + self.contentsMargins().bottom()
        height = int(document.size().height()) + frame + margins + 4
        if isinstance(self.parent(), MarkdownStackedWidget) and self.parent()._previewing:
            minimum = self.fontMetrics().lineSpacing() * 4 + 2 * document.documentMargin()
            return max(height, ceil(minimum))
        return max(30, height)

    def adjustHeight(self):
        if _qtObjectDeleted(self):
            return
        doc_height = self._contentHeight()
        if doc_height == self._last_height:
            return
        self._last_height = doc_height
        self.setMinimumHeight(doc_height)
        self.setMaximumHeight(doc_height)
        self.updateGeometry()
        if self.parent() and hasattr(self.parent(), "syncCurrentHeight"):
            self.parent().syncCurrentHeight()

    def paintEvent(self, event):
        paintMarkdownSectionBodies(self, event.rect())
        super().paintEvent(event)
        doc = self.document()
        rails = getattr(doc, "card_callout_colors", {})
        if rails:
            paintMarkdownQuoteRails(self, event.rect(), rails, doc.card_quote_color)
        paintMarkdownHeadingArrows(self, event.rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adjustHeight()
        self.checklist_controls.place()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        controls = getattr(self, "checklist_controls", None)
        if controls is not None:
            controls.place()

    def applySurfaceStyle(self, scale, editing=False, preview=False):
        card_scale = self.parent().app.getCardFontScale() if self.parent() and hasattr(self.parent(), "app") else DEFAULT_CARD_FONT_SCALE
        style = getTaskContentSurfaceStyle(scale, editing=editing, card_font_scale=card_scale, preview=preview)
        if preview:
            inset = max(10, round(16 * scale))
        elif getattr(self.document(), "card_heading_prefix_widths", None):
            inset = max(4, round(8 * scale))
        else:
            inset = 1
        if self.document().documentMargin() != inset:
            self.document().setDocumentMargin(inset)
        if style == self._surface_style:
            return
        self._surface_style = style
        self.setStyleSheet(style)
        self.adjustHeight()

    def deleteLater(self):
        self.detachDocumentSignals()
        super().deleteLater()
    

    #
    # Event
    #
    def mouseDoubleClickEvent(self, a0):
        if a0.button() != Qt.LeftButton or a0.modifiers() != Qt.NoModifier:
            return super().mouseDoubleClickEvent(a0)
        parent = self.parent()
        if isinstance(parent, MarkdownStackedWidget):
            if parent.isEditor():
                parent.setEditingPreview(False)
            else:
                parent.parent().enterEditorMode()
        elif parent is not None and hasattr(parent, "openEditor"):
            parent.openEditor()
        super().mouseDoubleClickEvent(a0)


class _RenderedLinkGesture(QObject):
    """Open supported rendered links after an unambiguous plain click."""

    def __init__(self, viewer, is_preview=False):
        super().__init__(viewer)
        self.viewer = viewer
        self.is_preview = is_preview
        self._pressed_url = QUrl()
        self._press_pos = None
        self._hover_url = QUrl()
        viewer.viewport().installEventFilter(self)

    def detach(self):
        try:
            self.viewer.viewport().removeEventFilter(self)
        except RuntimeError:
            pass

    @staticmethod
    def _supportedUrl(raw):
        url = QUrl(str(raw or ""), QUrl.StrictMode)
        scheme = url.scheme().lower()
        if scheme in ("http", "https") and url.isValid() and url.host():
            return url
        if scheme == "mailto" and url.isValid() and url.path():
            return url
        return QUrl()

    def _anchorAt(self, pos):
        if _qtObjectDeleted(self.viewer):
            return QUrl()
        return self._supportedUrl(self.viewer.anchorAt(pos))

    def eventFilter(self, watched, event):
        kind = event.type()
        if _qtObjectDeleted(self.viewer) or _qtObjectDeleted(watched):
            return False
        viewport = watched
        if kind in (QEvent.UngrabMouse, QEvent.Hide, QEvent.WindowDeactivate):
            self._pressed_url = QUrl()
            self._press_pos = None
            return False
        if kind == QEvent.MouseMove:
            self._hover_url = self._anchorAt(event.pos())
            pointing = self._hover_url.isValid() and event.modifiers() == Qt.NoModifier
            viewport.setCursor(Qt.PointingHandCursor if pointing else Qt.IBeamCursor)
            if self._press_pos is not None and (event.pos() - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                self._pressed_url = QUrl()
            return False
        if kind == QEvent.Leave:
            self._hover_url = QUrl()
            viewport.unsetCursor()
            return False
        if kind == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
            self._hover_url = self._anchorAt(event.pos())
            self._pressed_url = QUrl()
            self._press_pos = None
            return self._hover_url.isValid() and event.modifiers() == Qt.NoModifier
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._pressed_url = self._anchorAt(event.pos()) if event.modifiers() == Qt.NoModifier else QUrl()
            self._press_pos = event.pos()
        elif kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            self._hover_url = self._anchorAt(event.pos())
            matches = (
                self._pressed_url.isValid() and self._pressed_url == self._hover_url
                and self._press_pos is not None and event.modifiers() == Qt.NoModifier
                and (event.pos() - self._press_pos).manhattanLength() < QApplication.startDragDistance()
            )
            self._pressed_url = QUrl()
            self._press_pos = None
            if self._hover_url.isValid() and event.modifiers() == Qt.NoModifier:
                viewport.setCursor(Qt.PointingHandCursor)
            if matches:
                QDesktopServices.openUrl(self._hover_url)
                return self.is_preview
        return False


# Stacked markdown widget:
# - toggle to make it editable 
# - stacked MarkdownEditor and MarkdownViewer
#
class MarkdownStackedWidget(QStackedWidget):
    editorTextChanged = pyqtSignal()
    previewChanged = pyqtSignal(bool)
    editorModeChanged = pyqtSignal()

    def __init__(self, parent, app, name=None, color=None):
        """ parent => KanbanItem """
        super().__init__(parent)
        setWidgetName(self,name)
        self.editor = None
        self.rich_editor = None
        self._rich_mode = False
        self._rich_source = None
        self._rich_baseline = ("", "")
        self._read_only = False
        self._editing = False
        self._previewing = False
        self.editor_color = color
        self.viewer = MarkdownViewer(name="viewer-kanban-item-task", parent=self)
        self.viewer.checklistActivated.connect(parent.toggleViewerChecklist)
        self.addWidget(self.viewer)
        self.setCurrentWidget(self.viewer)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(30)
        self.setMaximumHeight(16777215)
        self.app = app
        self.raw_text = ""
        self.rendered_text = None
        self.prepared_html = None
        self.prepared_base_path = ""
        self.viewer_dirty = True
        self._is_disposed = False
        self._surface_style = ""
        self.viewer.installEventFilter(self)
        self.applySurfaceStyle(DEFAULT_MENU_SCALE)
        self.app.registerThemeListener(self.applyTheme)
        self.app.registerStylePresetListener(self.applyTheme)
        self.app.registerUiFontScaleListener(self.applyTheme)
        self.app.registerUiTextColorListener(self.applyTheme)

    def markViewerDirty(self):
        self.viewer_dirty = True
        
    def getEditor(self):
        if self._rich_mode:
            return self.rich_editor
        return self.ensureEditor()
    
    def getViewer(self):
        return self.viewer

    def isEditor(self):
        return self._editing

    def ensureEditor(self):
        if self.editor is not None:
            return self.editor
        self.editor = MarkdownEditor("editor-kanban-item-task", color=self.editor_color, parent=self)
        self.editor.setPlainText(self.raw_text)
        self._attachEditor(self.editor)
        return self.editor

    def _attachEditor(self, editor):
        editor.setReadOnly(self._read_only)
        editor.textChanged.connect(self._onEditorTextChanged)
        editor.installEventFilter(self)
        self.addWidget(editor)
        self.applySurfaceStyle(self.app.getMenuScale())
        editor.adjustHeight()

    def setReadOnly(self, read_only):
        self._read_only = read_only
        self._syncChecklistControls()
        for editor in (self.editor, self.rich_editor):
            if editor is not None:
                editor.setReadOnly(read_only)
                editor._refreshMarkdownPresentation()

    def _syncChecklistControls(self):
        controls = self.viewer.checklist_controls
        controls.enabled = not self._read_only and not self._editing
        controls.place()

    def _richMarkdown(self):
        return self.rich_editor.document().toMarkdown(QTextDocument.MarkdownDialectCommonMark).rstrip("\n")

    def _loadRichEditor(self):
        """Prepare rich editing only when Qt can preserve the card's rendered content."""
        if self.rich_editor is None:
            self.rich_editor = MarkdownEditor("editor-kanban-item-task", color=self.editor_color, parent=self, rich=True)
            self._attachEditor(self.rich_editor)
        if self.raw_text == self._rich_source:
            return True
        base_path = self.parent().getMarkdownBaseDirectory()
        self.rich_editor.document().setBaseUrl(QUrl.fromLocalFile(os.path.abspath(base_path) + os.sep))
        with QSignalBlocker(self.rich_editor):
            self.rich_editor.setMarkdown(prepareMarkdownSource(self.raw_text))
        exported = self._richMarkdown()
        def comparable_html(text):
            html = renderMarkdownHtmlCached(text)
            # Qt wraps long paragraphs at spaces when exporting Markdown.
            segments = re.split(r"(<pre\b.*?</pre>)", html, flags=re.DOTALL)
            segments[::2] = [
                re.sub(r"[ \t]+(?=</(?:p|li|h[1-6])>)", "", part.replace("\n", " "))
                for part in segments[::2]
            ]
            return "".join(segments)

        if comparable_html(self.raw_text) != comparable_html(exported):
            self._rich_source = None
            return False
        doc = self.rich_editor.document()
        cursor = QTextCursor(doc)
        block = doc.firstBlock()
        heading_size = getattr(doc, "outline_heading_size", 16)
        with QSignalBlocker(self.rich_editor):
            while block.isValid():
                fmt = block.blockFormat()
                level = fmt.headingLevel()
                if level:
                    fmt.setLeftMargin(markdownHeadingIndent(level, heading_size))
                    top, bottom = markdownHeadingMargins(heading_size, first=block.blockNumber() == 0)
                    fmt.setTopMargin(top)
                    fmt.setBottomMargin(bottom)
                elif block.textList() is not None:
                    fmt.setTopMargin(1)
                    fmt.setBottomMargin(1)
                elif not fmt.intProperty(QTextFormat.BlockQuoteLevel) and not fmt.hasProperty(QTextFormat.BlockCodeFence):
                    fmt.setTopMargin(0)
                    fmt.setBottomMargin(5)
                cursor.setPosition(block.position())
                cursor.setBlockFormat(fmt)
                block = block.next()
        doc.clearUndoRedoStacks()
        self._rich_source = self.raw_text
        self._rich_baseline = (self.raw_text, exported)
        self.rich_editor._refreshMarkdownPresentation()
        self.rich_editor.adjustHeight()
        return True

    def isRichEditing(self):
        return self._editing and self._rich_mode

    def setRichEditing(self, enabled):
        """Switch editable views, keeping the stored source on a no-op switch."""
        if enabled and not self._loadRichEditor():
            return False
        self._rich_mode = enabled
        self.setEditingPreview(False)
        self.setAsEditor()
        self.editorModeChanged.emit()
        return True

    def _onEditorTextChanged(self):
        editor = self.sender()
        if editor is not (self.rich_editor if self._rich_mode else self.editor):
            return
        if self._rich_mode:
            text = self._richMarkdown()
            if text == self._rich_baseline[1]:
                text = self._rich_baseline[0]
            self._rich_source = text
        else:
            text = editor.toPlainText()
        if text == self.raw_text:
            return
        self.raw_text = text
        self.prepared_html = None
        self.prepared_base_path = ""
        self.markViewerDirty()
        self.editorTextChanged.emit()
        self.syncCurrentHeight()

    def getText(self):
        return self.raw_text
    
    def setAsViewer(self):
        self._editing = False
        self._syncChecklistControls()
        if self._previewing:
            self._previewing = False
            self.previewChanged.emit(False)
        self.setCurrentWidget(self.viewer)
        self.applySurfaceStyle(self.app.getMenuScale())
        self.syncCurrentHeight()
    
    def setAsEditor(self):
        editor = self.getEditor()
        if not self._rich_mode and editor.toPlainText() != self.raw_text:
            with QSignalBlocker(editor):
                editor.setPlainText(self.raw_text)
            editor.adjustHeight()
        self._editing = True
        self._syncChecklistControls()
        self.setCurrentWidget(editor)
        self.applySurfaceStyle(self.app.getMenuScale())
        self.syncCurrentHeight()
        editor.setFocus()

    def setEditingPreview(self, enabled):
        """Switch between source and rendered Markdown within an edit session."""
        if not self.isEditor() or self._previewing == enabled:
            return
        self._previewing = enabled
        if enabled:
            self.renderViewer()
            self.setCurrentWidget(self.viewer)
            self.applySurfaceStyle(self.app.getMenuScale())
            self.syncCurrentHeight()
        else:
            self.setAsEditor()
        self.previewChanged.emit(enabled)

    def openEditor(self):
        if self.isEditor():
            return
        if not self.setRichEditing(True):
            self.setRichEditing(False)

    def closeEditor(self):
        self.renderViewer()
        self.setAsViewer()

    def renderViewer(self):
        text = self.getText()
        if self.viewer_dirty or text != self.rendered_text:
            base_path = self.prepared_base_path
            if not base_path and self.parent() and hasattr(self.parent(), "getMarkdownBaseDirectory"):
                base_path = self.parent().getMarkdownBaseDirectory()
            html = self.prepared_html
            if html is None:
                html = renderMarkdownHtmlCached(text, base_path=base_path)
            doc = renderMarkdownDocumentFromHtml(
                html,
                css=self.app.getMarkdownCss(),
                card_font_scale=self.app.getCardFontScale(),
                base_path=base_path,
                markdown_source=text,
            )
            viewer = self.getViewer()
            viewer.setDocument(doc)
            viewer.applySurfaceStyle(self.app.getMenuScale(), preview=self._previewing)
            viewer.adjustHeight()
            self.rendered_text = text
            self.viewer_dirty = False
        self._syncChecklistControls()
        self.syncCurrentHeight()

    def syncCurrentHeight(self):
        current = self.currentWidget()
        if current is None:
            return
        if current is self.viewer:
            target_height = max(1, current.minimumHeight())
        else:
            target_height = max(30, current.minimumHeight())
            if target_height == 30:
                target_height = max(30, current.sizeHint().height())
        self.setMinimumHeight(target_height)
        self.setMaximumHeight(target_height)
        self.updateGeometry()
        if self.parent() and hasattr(self.parent(), "syncCardHeight"):
            self.parent().syncCardHeight()

    def applySurfaceStyle(self, scale):
        self.viewer.applySurfaceStyle(scale, preview=self._previewing)
        for editor in (self.editor, self.rich_editor):
            if editor is not None:
                editor.applySurfaceStyle(scale, editing=True)
        style = "QStackedWidget { background: transparent; border: none; }"
        if style != self._surface_style:
            self._surface_style = style
            self.setStyleSheet(style)

    def applyTheme(self, _theme):
        if self._is_disposed or _qtObjectDeleted(self) or _qtObjectDeleted(getattr(self, "viewer", None)):
            return
        self.markViewerDirty()
        self.applySurfaceStyle(self.app.getMenuScale())
        self.renderViewer()

    def _unregisterAppListeners(self):
        if self._is_disposed:
            return
        self._is_disposed = True
        for widget in (self.viewer, self.editor):
            if widget is not None and not _qtObjectDeleted(widget):
                widget.removeEventFilter(self)
        for unregister_name in (
            "unregisterThemeListener",
            "unregisterStylePresetListener",
            "unregisterUiFontScaleListener",
            "unregisterUiTextColorListener",
        ):
            unregister = getattr(self.app, unregister_name, None)
            if unregister is None:
                continue
            try:
                unregister(self.applyTheme)
            except Exception:
                pass

    def canHandleEditorMimeData(self, mime_data):
        if self.parent() and hasattr(self.parent(), "canHandleImageMimeData"):
            return self.parent().canHandleImageMimeData(mime_data)
        return False

    def handleEditorMimeDataInsert(self, mime_data):
        if self.parent() and hasattr(self.parent(), "insertImageFromMimeData"):
            return self.parent().insertImageFromMimeData(mime_data)
        return False
    
    def toggle(self):
        """ toggle between editor and viewer """
        if self.isEditor():
            self.closeEditor()
        else:
            self.openEditor()
        
    def setText(self, text: str, prepared_view=None):
        self.raw_text = str(text)
        self._rich_source = None
        if isinstance(prepared_view, PreparedTaskView):
            self.prepared_html = prepared_view.rendered_html or None
            self.prepared_base_path = prepared_view.base_path
        else:
            self.prepared_html = None
            self.prepared_base_path = ""
        if self.editor is not None:
            self.editor.blockSignals(True)
            self.editor.setPlainText(self.raw_text)
            self.editor.blockSignals(False)
        self.markViewerDirty()
        self.renderViewer()
        self.setAsViewer()

    def hasEditor(self):
        return self.editor is not None or self.rich_editor is not None

    def eventFilter(self, watched, event):
        if _qtObjectDeleted(self) or self._is_disposed:
            return False
        if watched in (self.viewer, self.editor, self.rich_editor):
            if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
                if self.parent() and hasattr(self.parent(), "scheduleActionVisibilityUpdate"):
                    self.parent().scheduleActionVisibilityUpdate()
        return super().eventFilter(watched, event)

    def _detachViewerDocumentSignals(self):
        viewer = getattr(self, "viewer", None)
        if viewer is not None and not _qtObjectDeleted(viewer) and hasattr(viewer, "detachDocumentSignals"):
            viewer.detachDocumentSignals()
    
    def deleteAll(self):
        self._unregisterAppListeners()
        self._detachViewerDocumentSignals()
        for editor in (self.editor, self.rich_editor):
            if editor is not None:
                self.removeWidget(editor)
        self.removeWidget(self.viewer)
        self.deleteLater()

    def deleteLater(self):
        self._unregisterAppListeners()
        self._detachViewerDocumentSignals()
        super().deleteLater()


## 
# KanbanTasks : QListWidgetItem added to QListWidget
# 
# - markdown editor for writing tasks.
# - autosave and restore the written tasks.
# - markdown viewer for showing the tasks
# - draggable, so as to move from one column to another. 
#
##

# KanbanTaskItem
#
class KanbanTaskItem(QWidget):
    def __init__(self, parent, text, app, prepared_view=None):
        """ 
        parent -> QListWidget, of which this item is a part of. 
        """
        super().__init__(parent=parent)
        self.app = app
        self.text_changed = False
        self.task_data = normalizeTaskData(text)
        self._search_index = ""
        self.show_archived = False
        self._is_disposed = False
        self._event_sources = []
        self._action_visible = False
        self._last_card_height = None
        self._last_card_state = None
        self._last_chip_state = None
        self._card_density = "detailed"
        self._compact_expanded = False
        self.metadata_editor = None
        self._unparsed_due_raw = ""
        self.prepared_view = prepared_view if isinstance(prepared_view, PreparedTaskView) else None

        self._geometry_sync_timer = QTimer(self)
        self._geometry_sync_timer.setSingleShot(True)
        self._geometry_sync_timer.timeout.connect(self._applyCardHeightSync)

        self._action_state_timer = QTimer(self)
        self._action_state_timer.setSingleShot(True)
        self._action_state_timer.timeout.connect(self.updateActionVisibility)


        self.initUi()
        self.initHandler()
        self.setText(text, prepared_view=self.prepared_view)
        self.scheduleActionVisibilityUpdate()
    
    
    # components
    def getEditor(self):
        return self.wgtMarkdownStackedWidget().getEditor()

    def getViewer(self):
        return self.wgtMarkdownStackedWidget().getViewer()
    
    def setName(self, name):
        self.name = name
    
    def getTaskData(self):
        return dict(self.task_data)

    def setTaskData(self, task, prepared_view=None):
        previous_data = self.task_data
        previous_text = str(previous_data.get("text", ""))
        normalized = normalizeTaskData(task)
        text_changed = str(normalized.get("text", "")) != previous_text
        presentation_changed = any(
            normalized.get(key) != previous_data.get(key)
            for key in ("priority", "due", "archived")
        )
        if isinstance(prepared_view, PreparedTaskView):
            self.prepared_view = prepared_view
        elif text_changed:
            self.prepared_view = None
        self.task_data = normalized
        self.updateSearchIndex()
        if text_changed:
            self.setText(self.task_data, prepared_view=self.prepared_view)
        elif presentation_changed:
            if self.metadata_editor is not None:
                self.syncMetadataToEditor()
            self.refreshViewerState()

    def deleteSelf(self):
        self.prepareForShutdown()
        parent_layout = None
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "tasks_layout"):
            parent_layout = self.parent_column.tasks_layout
        self.wgtMarkdownStackedWidget().closeEditor()
        self.wgtMarkdownStackedWidget().deleteAll()
        if hasattr(self, "actions_container") and self.actions_container is not None:
            self.actions_container.deleteLater()
        if self.metadata_editor is not None:
            self.layout().removeWidget(self.metadata_editor)
            self.metadata_editor.deleteLater()
        if parent_layout is not None:
            parent_layout.removeWidget(self)
        self.setParent(None)
        self.deleteLater()

    def ensureWritableForInteraction(self, action_name="card change"):
        column = getattr(self, "parent_column", None)
        if column and hasattr(column, "ensureWritableForInteraction"):
            return bool(column.ensureWritableForInteraction(action_name))
        return True

    def applyReadOnlyState(self, read_only):
        read_only = bool(read_only)
        self.wgtMarkdownStackedWidget().setReadOnly(read_only)
        if self.metadata_editor is not None:
            for widget in (self.priority_input, self.due_input, self.archived_input,
                           self.due_today_button, self.clear_due_button):
                widget.setEnabled(not read_only)
        detailed_actions = getattr(self, "detailed_actions", None)
        if detailed_actions is not None:
            detailed_actions.setEnabled(not read_only)
        disclosure = getattr(self, "compact_disclosure", None)
        if disclosure is not None:
            disclosure.actions.setEnabled(not read_only)
        if hasattr(self, "wgt_edit_task"):
            self.wgtEditTaskButton().setEnabled(not read_only)
        if self.actions_container is not None:
            self.editor_menu_button.setEnabled(not read_only)
            self.format_button.setEnabled(not read_only)
        
    def deleteAll(self):
        self.deleteSelf()

    def prepareForShutdown(self):
        if self._is_disposed:
            return
        self._is_disposed = True
        for timer in (self._geometry_sync_timer, self._action_state_timer):
            timer.stop()
        for widget in self._event_sources:
            if not _qtObjectDeleted(widget):
                widget.removeEventFilter(self)
        self._event_sources.clear()
        stack = getattr(self, "wgt_markdown_stacked", None)
        if stack is not None and not _qtObjectDeleted(stack):
            if hasattr(stack, "_unregisterAppListeners"):
                stack._unregisterAppListeners()
            if hasattr(stack, "_detachViewerDocumentSignals"):
                stack._detachViewerDocumentSignals()

    def deleteLater(self):
        self.prepareForShutdown()
        super().deleteLater()
    #
    # handlers:
    #
    def deleteTaskClickHandler(self):
        if not self.ensureWritableForInteraction("card deletion"):
            return
        if hasattr(self, "parent_column") and self.parent_column:
            board = self.parent_column.getBoard() if hasattr(self.parent_column, "getBoard") else None
            app_widget = board._getOwningPanel() if board else None
            if app_widget and hasattr(app_widget, "registerDeletedTaskUndo"):
                tasks = self.parent_column.getTasksWidgets()
                try:
                    task_index = tasks.index(self)
                except ValueError:
                    task_index = len(tasks)
                app_widget.registerDeletedTaskUndo(
                    board_id=getattr(board, "board_id", ""),
                    column_id=self.parent_column.column_id,
                    task_data=self.getTaskData(),
                    task_index=task_index,
                )
        self.deleteSelf()
        if hasattr(self, "parent_column") and self.parent_column:
            self.parent_column.setNeedsSavingFlag()
            if hasattr(self.parent_column, "updateEmptyState"):
                self.parent_column.updateEmptyState()
            board = self.parent_column.getBoard() if hasattr(self.parent_column, "getBoard") else None
            if board and hasattr(board, "scheduleDerivedStateRefresh"):
                board.scheduleDerivedStateRefresh(delay_ms=0)
        
    
    def showMoveMenu(self):
        """Choose a destination on the current board without dragging."""
        source = self.parent_column
        board = source.getBoard() if source else None
        if board is None or not self.ensureWritableForInteraction("card move"):
            return
        menu = QMenu(self)
        menu.setStyleSheet(getPopupMenuStyle(self.app.getMenuScale()))
        columns = [column for column in board.getColumnsWidgets() if column is not source]
        if not columns:
            menu.addAction("This board has only one column").setEnabled(False)
        for column in columns:
            menu.addAction(column.title, lambda _checked=False, target=column:
                           target.moveCardHere(self, len(target.getTasksWidgets()), reveal=True))
        menu.exec_(self.mapToGlobal(self.rect().topRight()))
        menu.deleteLater()

    def editTaskClickHandler(self):
        if not self.ensureWritableForInteraction("card editing"):
            return
        if self.wgtMarkdownStackedWidget().isEditor():
            self.leaveEditorMode()
            if self.isVisible():
                self.setFocus(Qt.OtherFocusReason)
        else:
            self.enterEditorMode()

    def toggleViewerChecklist(self, items):
        """Persist checked markers from the live card and record workspace Undo."""
        before = self.getText()
        after = updatedChecklistSource(before, items)
        if before == after or not self.applyViewerChecklistText(before, after):
            return
        board = self.parent_column.getBoard() if self.parent_column else None
        panel = board._getOwningPanel() if board else None
        if panel is not None:
            panel.registerChecklistUndo(board, self.getTaskData()["task_id"], before, after)

    def applyViewerChecklistText(self, expected, replacement):
        """Apply a checklist update to this card only if its content still matches."""
        if (self._is_disposed or self.wgtMarkdownStackedWidget().isEditor()
                or self.getText() != expected or not self.ensureWritableForInteraction("checklist update")):
            return False
        self.setTaskData(dict(self.getTaskData(), text=replacement, updated_at=utcNowIso()))
        column = self.parent_column
        if column is not None:
            column.setNeedsSavingFlag()
            board = column.getBoard()
            if board is not None:
                board.scheduleDerivedStateRefresh()
        return True

    def editorTextChangedHandler(self):
        if not self.ensureWritableForInteraction("card editing"):
            return
        self.text_changed = True
        self.task_data["text"] = self.wgtMarkdownStackedWidget().getText()
        self.task_data["updated_at"] = utcNowIso()
        self.prepared_view = None
        self.updateSearchIndex()
        if hasattr(self, "parent_column") and self.parent_column:
            self.parent_column.setNeedsSavingFlag()
            board = self.parent_column.getBoard() if hasattr(self.parent_column, "getBoard") else None
            if board and hasattr(board, "hasActiveSearch") and board.hasActiveSearch():
                board.scheduleDerivedStateRefresh()
        self.scheduleActionVisibilityUpdate()

    def metadataChangedHandler(self):
        if not self.ensureWritableForInteraction("card metadata editing"):
            return
        self.prepared_view = None
        self.syncMetadataFromEditor()
        self.task_data["updated_at"] = utcNowIso()
        if hasattr(self, "parent_column") and self.parent_column:
            self.parent_column.setNeedsSavingFlag()
            board = self.parent_column.getBoard() if hasattr(self.parent_column, "getBoard") else None
            if board and hasattr(board, "scheduleDerivedStateRefresh"):
                board.scheduleDerivedStateRefresh()

    def clearDueDate(self):
        """Clear a stored deadline, including a malformed legacy value."""
        if not self.ensureWritableForInteraction("card metadata editing"):
            return
        with QSignalBlocker(self.due_input):
            self.due_input.setDate(self.due_input.minimumDate())
        self.due_input.setToolTip("Pick a due date")
        self.dueDateChangedHandler(self.due_input.date())

    def applyDueEditorStyle(self, scale):
        """Apply the active card palette to the date controls and popup."""
        self.due_input.setStyleSheet(getTaskEditorInputStyle(scale))
        calendar = self.due_input.calendarWidget()
        calendar.setStyleSheet(getDueCalendarStyle(scale))
        weekend = QTextCharFormat()
        weekend.setForeground(QColor(UI_COLORS["text_secondary"]))
        for day in (Qt.Saturday, Qt.Sunday):
            calendar.setWeekdayTextFormat(day, weekend)
        for button in (self.due_today_button, self.clear_due_button):
            button.setStyleSheet(getMarkdownActionStyle(scale))

    def dueDateChangedHandler(self, _date):
        self._unparsed_due_raw = ""
        self.due_input.setToolTip("Pick a due date")
        self.metadataChangedHandler()

    def enterEditorMode(self):
        if not self.ensureWritableForInteraction("card editing"):
            return False
        if self._card_density == "compact" and not self._compact_expanded:
            if not self.setCompactExpanded(True):
                return False
        self.ensureMetadataEditor()
        self.syncMetadataToEditor()
        self.wgtMarkdownStackedWidget().openEditor()
        self.buildActionBar()
        self.details_toggle.setChecked(False)
        self.applyCompactWidth(self.app.getMenuScale(), self._currentCompactWidth())
        self.metadata_viewer.hide()
        self.details_toggle.show()
        self.updateActionVisibility()
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()
        return True

    def leaveEditorMode(self):
        was_editing = self.wgtMarkdownStackedWidget().isEditor()
        if self.metadata_editor is not None:
            self.syncMetadataFromEditor()
            self.details_toggle.setChecked(False)
            self.details_toggle.hide()
            self.metadata_editor.hide()
        self.metadata_viewer.show()
        self.wgtMarkdownStackedWidget().closeEditor()
        self.updateActionVisibility()
        self.applyCompactWidth(self.app.getMenuScale(), self._currentCompactWidth())
        self.refreshViewerState()
        if self._card_density == "compact":
            self._applyCompactExpanded(self._compact_expanded)
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()
        board = self.parent_column.getBoard() if self.parent_column else None
        if was_editing and board and board.hasActiveSearch():
            board.refreshDerivedState()
            panel = board._getOwningPanel()
            if panel is not None and self.isHidden():
                panel.showCardHiddenByFilters()

    def _applyMarkdownFormat(self, command, opening, closing, lines):
        stack = self.wgtMarkdownStackedWidget()
        if not stack.isEditor() or stack._previewing or not self.ensureWritableForInteraction("card formatting"):
            return
        if stack.isRichEditing():
            self.getEditor().applyRichFormat(command)
        else:
            self.getEditor().insertMarkdownFormat(opening, closing, lines=lines)

    def _setEditorMode(self, rich):
        if not self.ensureWritableForInteraction("card editing"):
            return
        stack = self.wgtMarkdownStackedWidget()
        if stack.isRichEditing() == rich and not stack._previewing:
            self._syncMarkdownTools(False)
            return
        if not stack.setRichEditing(rich):
            button = self.editor_menu_button
            QToolTip.showText(button.mapToGlobal(button.rect().bottomLeft()),
                              "This card uses Markdown that needs Source mode.", button)
            self._syncMarkdownTools(stack._previewing)

    def _syncMarkdownTools(self, previewing):
        stack = self.wgtMarkdownStackedWidget()
        rich = stack.isRichEditing()
        writable = not self._isInReadOnlyBoard()
        self.rich_text_action.setChecked(rich)
        self.source_action.setChecked(not rich)
        self.preview_action.setVisible(not rich and not previewing)
        self.insert_image_action.setEnabled(writable and not previewing)
        self.format_button.setEnabled(writable)
        self.format_button.setVisible(not previewing)
        self.return_to_source_button.setVisible(previewing)
        self.syncCardHeight()

    def _refreshEditorMenu(self):
        stack = self.wgtMarkdownStackedWidget()
        self._syncMarkdownTools(stack._previewing)
        clipboard = QApplication.clipboard().mimeData()
        self.paste_image_action.setEnabled(
            not stack._previewing and not self._isInReadOnlyBoard() and self.canHandleImageMimeData(clipboard)
        )

    def syncMetadataToEditor(self):
        if self.metadata_editor is None:
            return
        data = self.getTaskData()
        self.due_input.blockSignals(True)
        self.priority_input.blockSignals(True)
        self.archived_input.blockSignals(True)
        parsed_due = parseDueDate(data["due"])
        if parsed_due.isValid():
            self._unparsed_due_raw = ""
            self.due_input.setDate(parsed_due)
            self.due_input.setToolTip("Pick a due date")
        else:
            self._unparsed_due_raw = str(data["due"] or "").strip()
            self.due_input.setDate(self.due_input.minimumDate())
            if self._unparsed_due_raw:
                self.due_input.setToolTip(f"Unparsed due date: {self._unparsed_due_raw}")
            else:
                self.due_input.setToolTip("Pick a due date")
        self.priority_input.setCurrentIndex(max(0, self.priority_input.findData(data["priority"])))
        self.archived_input.setChecked(data["archived"])
        self.due_input.blockSignals(False)
        self.priority_input.blockSignals(False)
        self.archived_input.blockSignals(False)

    def syncMetadataFromEditor(self):
        self.task_data["text"] = self.wgtMarkdownStackedWidget().getText()
        if self.metadata_editor is None:
            self.updateSearchIndex()
            return
        due_date = self.due_input.date()
        if due_date.isValid() and due_date != self.due_input.minimumDate():
            self.task_data["due"] = due_date.toString("yyyy-MM-dd")
            self._unparsed_due_raw = ""
        elif self._unparsed_due_raw:
            self.task_data["due"] = self._unparsed_due_raw
        else:
            self.task_data["due"] = ""
        self.task_data["priority"] = self.priority_input.currentData() or ""
        self.task_data["archived"] = self.archived_input.isChecked()
        self.updateSearchIndex()

    def setShowArchived(self, show_archived):
        show_archived = bool(show_archived)
        if self.show_archived == show_archived:
            return
        self.show_archived = show_archived
        self.refreshViewerState()

    def isArchived(self):
        return bool(self.task_data.get("archived", False))

    def getMarkdownBaseDirectory(self):
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "getBoard"):
            board = self.parent_column.getBoard()
            panel = board.parentWidget() if board else None
            if panel and getattr(panel, "directory", ""):
                return panel.directory
        return self.app.getDataDirectory()

    def updateSearchIndex(self):
        if isinstance(self.prepared_view, PreparedTaskView):
            self._search_index = str(self.prepared_view.search_index or "")
            return
        self._search_index = buildTaskSearchIndex(self.task_data)

    def updateMetadataViewer(self):
        data = self.getTaskData()
        has_priority = bool(data["priority"])
        priority = data["priority"].title() if has_priority else ""
        due_text = data["due"] or ""
        parsed_due = parseDueDate(due_text)
        due = parsed_due.toString("dd MMM yyyy") if parsed_due.isValid() else due_text
        due_kind = cardDueKind(self, due_text, parsed_due)
        has_due = bool(due_text)
        archived = "Archived" if data["archived"] else ""
        self.lbl_priority.setText(priority)
        display_due = formatCardDueDate(parsed_due, due_text, due_kind)
        self.lbl_due.setText(f"· {display_due}" if has_priority and has_due else display_due)
        self.lbl_due.setToolTip(f"{due} · Completed" if due_kind == "completed" else due)
        self.lbl_archived.setText(archived)
        self.lbl_priority.setVisible(has_priority)
        self.lbl_due.setVisible(has_due)
        self.lbl_archived.setVisible(data["archived"])
        has_any_metadata = has_priority or has_due or bool(data["archived"])
        self.metadata_viewer.setVisible(
            has_any_metadata
            and not self.wgtMarkdownStackedWidget().isEditor()
            and self._card_density != "compact"
        )
        self.metadata_viewer.adjustSize()
        scale = self.app.getMenuScale()
        card_scale = self.app.getCardFontScale()
        priority_kind = "neutral"
        if data["priority"] == "urgent":
            priority_kind = "priority_urgent"
        elif data["priority"] == "high":
            priority_kind = "priority_high"
        elif data["priority"] == "medium":
            priority_kind = "priority_medium"
        elif data["priority"] == "low":
            priority_kind = "priority_low"
        chip_state = (
            scale,
            card_scale,
            priority_kind if has_priority else "hidden",
            due_kind if has_due else "hidden",
            bool(data["archived"]),
            self.wgtMarkdownStackedWidget().isEditor(),
        )
        if chip_state != self._last_chip_state:
            self._last_chip_state = chip_state
            self.lbl_priority.setStyleSheet(getTaskMetadataChipStyle(priority_kind, card_scale))
            self.lbl_due.setStyleSheet(getTaskMetadataChipStyle(due_kind, card_scale))
            self.lbl_archived.setStyleSheet(getTaskMetadataChipStyle("archived", card_scale))

    def refreshDueDatePresentation(self):
        """Refresh both rendered deadline labels without changing the card."""
        self.updateMetadataViewer()
        self._refreshCompactDisclosure()

    def applyCardVisualState(self, force=False):
        scale = self.app.getMenuScale()
        card_scale = self.app.getCardFontScale()
        editing = self.wgtMarkdownStackedWidget().isEditor()
        active = self._action_visible or editing
        archived = self.isArchived() and not editing
        state = (scale, card_scale, active, editing, archived, self._card_density)
        if state == self._last_card_state and not force:
            return
        self._last_card_state = state
        self.setStyleSheet(getTaskCardStyle(scale, active=active, editing=editing, archived=archived, compact=self._card_density == "compact"))
        self.wgtMarkdownStackedWidget().applySurfaceStyle(scale)
        self._syncEditButtonState(editing)

    def applyCardFontScale(self, _scale=None):
        self._last_chip_state = None
        self._refreshCompactDisclosure()
        self.wgtMarkdownStackedWidget().markViewerDirty()
        self.wgtMarkdownStackedWidget().applySurfaceStyle(self.app.getMenuScale())
        if self.wgtMarkdownStackedWidget().hasEditor():
            self.getEditor().adjustHeight()
        self.wgtMarkdownStackedWidget().renderViewer()
        self.updateMetadataViewer()
        self.applyCardVisualState(force=True)
        self.syncCardHeight()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isCompactEditing():
            paintBottomShadow(self, UI_COLORS["panel_bg"], depth=3)
        elif not self.hasFocus() and not self._action_visible:
            depth = 2 if self._card_density == "compact" and not self._compact_expanded else 3
            paintBottomShadow(
                self, UI_COLORS["panel_bg"], depth=depth,
                bento_radius=getTaskCardRadius(self.app.getMenuScale(), self._card_density == "compact"),
            )

    def _syncEditButtonState(self, editing):
        if not hasattr(self, "wgt_edit_task") or self.wgt_edit_task is None:
            return
        button = self.wgtEditTaskButton()
        if editing:
            button.setToolTip("Done editing")
            button.setIconRole("success")
            button.setAppIcon("done")
            button.setIcon(QIcon())
        else:
            button.setToolTip("Edit card")
            button.setIconRole("default")
            button.setAppIcon("edit")

    def refreshViewerState(self):
        self.updateMetadataViewer()
        hidden = self.isArchived() and not self.show_archived and not self.wgtMarkdownStackedWidget().isEditor()
        if self.isHidden() != hidden:
            self.setHidden(hidden)
        if self.metadata_editor is not None:
            self.metadata_editor.setVisible(
                self.wgtMarkdownStackedWidget().isEditor() and self.details_toggle.isChecked()
            )
        self.applyCardVisualState()
        self._refreshCompactDisclosure()
        if hasattr(self, "parent_column") and hasattr(self.parent_column, "updateEmptyState"):
            self.parent_column.updateEmptyState()
        self.syncCardHeight()
        
    #
    # UI initialization
    #
    def wgtEditTaskButton(self):
        if not hasattr(self, "wgt_edit_task"):
            self.wgt_edit_task = EditTaskButton()
        return self.wgt_edit_task

    def wgtMarkdownStackedWidget(self, parent=None):
        if not hasattr(self, "wgt_markdown_stacked"):
            self.wgt_markdown_stacked = MarkdownStackedWidget(parent or self, self.app)
        return self.wgt_markdown_stacked

    def _currentCompactWidth(self):
        width = max(
            int(self.width() or 0),
            int(self.maximumWidth() or 0),
            int(self.minimumWidth() or 0),
        )
        if width > 1:
            return width
        column_width = getattr(getattr(self, "parent_column", None), "cardContentWidth", None)
        if column_width is not None:
            return column_width()
        return None
    
    def buildActionBar(self):
        """Mount one compact toolbar for both Markdown editing modes."""
        if self.actions_container is not None:
            return
        stack = self.wgtMarkdownStackedWidget()
        toolbar = self.actions_container = QWidget(self)
        toolbar.setStyleSheet("background: transparent;")
        layout = hBoxLeft(spacing=5, no_margin=True)
        toolbar.setLayout(layout)
        self.format_button = QToolButton(toolbar)
        self.format_button.setText("Format")
        self.format_button.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.format_button)
        self.format_button.setMenu(menu)
        for label, opening, closing, lines in (
            ("Bold", "**", "**", False),
            ("Italic", "*", "*", False),
            ("Heading", "## ", "", True),
            ("Bulleted list", "- ", "", True),
            ("Numbered list", "1. ", "", True),
            ("Quote", "> ", "", True),
            ("Inline code", "`", "`", False),
            ("Link", "[", "](https://)", False),
        ):
            menu.addAction(label, lambda _checked=False, command=label, left=opening, right=closing, prefix=lines:
                           self._applyMarkdownFormat(command, left, right, prefix))
        self.return_to_source_button = QPushButton("Back to source", toolbar)
        self.return_to_source_button.clicked.connect(lambda: stack.setEditingPreview(False))
        self.editor_menu_button = QToolButton(toolbar)
        self.editor_menu_button.setText("⋯")
        self.editor_menu_button.setAccessibleName("Editor options")
        self.editor_menu_button.setToolTip("Editor options")
        self.editor_menu_button.setPopupMode(QToolButton.InstantPopup)
        self.editor_menu = QMenu(self.editor_menu_button)
        self.editor_menu_button.setMenu(self.editor_menu)
        self.rich_text_action = self.editor_menu.addAction("Rich text", lambda: self._setEditorMode(True))
        self.source_action = self.editor_menu.addAction("Markdown source", lambda: self._setEditorMode(False))
        for action in (self.rich_text_action, self.source_action):
            action.setCheckable(True)
        self.preview_action = self.editor_menu.addAction("Preview", lambda: stack.setEditingPreview(True))
        self.editor_menu.addSeparator()
        self.insert_image_action = self.editor_menu.addAction("Insert image…", self.insertImageButtonHandler)
        self.paste_image_action = self.editor_menu.addAction("Paste image", self.pasteImageButtonHandler)
        self.editor_menu.aboutToShow.connect(self._refreshEditorMenu)
        done = self.wgtEditTaskButton()
        done.setText("Done")
        done.setIcon(QIcon())
        done.setToolTip("Done editing")
        done.clicked.connect(self.editTaskClickHandler)
        self._watchEditorWidget(done)
        layout.addWidget(self.format_button)
        layout.addWidget(self.return_to_source_button)
        layout.addStretch(1)
        layout.addWidget(self.editor_menu_button)
        layout.addWidget(done)
        self.main_layout.insertWidget(self.main_layout.indexOf(stack), toolbar)
        stack.previewChanged.connect(self._syncMarkdownTools)
        stack.editorModeChanged.connect(lambda: self._syncMarkdownTools(stack._previewing))
        self._syncMarkdownTools(stack._previewing)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "detailed_actions"):
            self._updateDetailedActions(self.isCompactEditing())
        self._refreshCompactDisclosure()
    
    def initUi(self):
        self.main_layout = vBoxTop(spacing=4)
        self.main_layout.setContentsMargins(14, 14, 14, 12)
        self.main_layout.addWidget(self.wgtMarkdownStackedWidget(self), 80)
        self.main_layout.addWidget(self.buildMetadataViewer())
        self.setLayout(self.main_layout)
        self.actions_container = None
        self.setObjectName("kanban-task-item")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.applyCompactWidth(self.app.getMenuScale())
        self.applyCardVisualState()
        self.syncCardHeight()

    def _ensureCompactDisclosure(self):
        if not hasattr(self, "compact_disclosure"):
            self.compact_disclosure = CompactCardDisclosure(
                self, self.editTaskClickHandler, self.deleteTaskClickHandler, self.showMoveMenu
            )
            self.compact_disclosure.actions.setEnabled(not self._isInReadOnlyBoard())
            self.compact_disclosure.expansionRequested.connect(self.setCompactExpanded)
            self.main_layout.insertWidget(0, self.compact_disclosure)
        return self.compact_disclosure

    def _refreshCompactDisclosure(self):
        disclosure = getattr(self, "compact_disclosure", None)
        if disclosure is None:
            return
        disclosure.applyAppearance(
            clampMenuScale(self.app.getMenuScale()), self.app.getCardFontScale()
        )
        data = self.task_data
        due = str(data.get("due", "") or "")
        parsed_due = parseDueDate(due)
        kind = cardDueKind(self, due, parsed_due)
        disclosure.setSummary(
            data.get("text", ""), data.get("priority", ""),
            formatCardDueDate(parsed_due, due, kind),
            due_kind=kind,
        )
        full_due = parsed_due.toString("dd MMM yyyy") if parsed_due.isValid() else due
        if kind == "completed":
            full_due += " · Completed"
        disclosure.due.setToolTip(full_due)
        disclosure.setExpanded(self._compact_expanded)

    def isCompactEditing(self):
        return self.wgtMarkdownStackedWidget().isEditor()

    def isCompactExpanded(self):
        return bool(self._compact_expanded)

    def setCompactExpanded(self, expanded):
        expanded = bool(expanded)
        if self._card_density != "compact":
            return False
        if not expanded and self.isCompactEditing():
            self._refreshCompactDisclosure()
            return False
        board = self.parent_column.getBoard() if getattr(self, "parent_column", None) else None
        request = getattr(board, "requestCompactCardExpansion", None)
        if callable(request):
            accepted = bool(request(self, expanded))
            if not accepted:
                self._refreshCompactDisclosure()
            return accepted
        self._applyCompactExpanded(expanded)
        return True

    def _applyCompactExpanded(self, expanded):
        self._compact_expanded = bool(expanded)
        collapsed = self._card_density == "compact" and not self._compact_expanded and not self.isCompactEditing()
        disclosure = self._ensureCompactDisclosure()
        disclosure.setVisible(self._card_density == "compact" and not self.isCompactEditing())
        disclosure.setProperty("compactExpanded", self._compact_expanded)
        applyCardLayoutDensity(
            self.main_layout,
            compact_collapsed=collapsed,
            scale=clampMenuScale(self.app.getMenuScale()),
            editing=self.isCompactEditing(),
        )
        self.wgtMarkdownStackedWidget().setVisible(not collapsed)
        if collapsed:
            self.metadata_viewer.hide()
        else:
            self.wgtMarkdownStackedWidget().renderViewer()
            self.updateMetadataViewer()
        self._refreshCompactDisclosure()
        self.syncCardHeight()
        return True

    def setCardDensity(self, mode):
        mode = str(mode or "detailed").strip().lower()
        if mode not in {"detailed", "compact"}:
            raise ValueError("Card density must be 'detailed' or 'compact'.")
        density_changed = self._card_density != mode
        self._card_density = mode
        self.setProperty("cardDensity", mode)
        if density_changed:
            self.wgtMarkdownStackedWidget().markViewerDirty()
        applyCardLayoutDensity(
            self.main_layout,
            compact_collapsed=False,
            scale=clampMenuScale(self.app.getMenuScale()),
            detailed=mode == "detailed",
            editing=self.isCompactEditing(),
        )
        disclosure = self._ensureCompactDisclosure() if mode == "compact" else getattr(self, "compact_disclosure", None)
        if mode == "detailed":
            self._compact_expanded = False
            if disclosure is not None:
                disclosure.hide()
            self.wgtMarkdownStackedWidget().show()
            self.wgtMarkdownStackedWidget().renderViewer()
            self.updateMetadataViewer()
        else:
            if self.isCompactEditing():
                self._compact_expanded = True
            self._applyCompactExpanded(self._compact_expanded)
        self._refreshCompactDisclosure()
        if density_changed:
            self.applyCompactWidth(self.app.getMenuScale(), self._currentCompactWidth())
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()

    def getText(self):
        return self.task_data["text"]

    def matchesSearch(self, query):
        needle = (query or "").strip().lower()
        if not needle:
            return True
        return needle in self._search_index

    def _matchesPriorityFilter(self, priority_filter):
        value = str(priority_filter or "").strip().lower()
        if not value:
            return True
        return str(self.task_data.get("priority", "")).strip().lower() == value

    def _matchesDueFilter(self, due_filter):
        value = str(due_filter or "").strip().lower()
        if not value:
            return True
        due_text = self.task_data.get("due", "") or ""
        kind = cardDueKind(self, due_text, parseDueDate(due_text))
        return matchesDueFilter(kind, value)

    def applySearchFilter(self, query, show_archived=False, priority_filter="", due_filter=""):
        self.show_archived = show_archived
        matched = self.matchesSearch(query)
        metadata_matched = self._matchesPriorityFilter(priority_filter) and self._matchesDueFilter(due_filter)
        visible = matched and metadata_matched and (show_archived or not self.isArchived())
        hidden = not (visible or self.wgtMarkdownStackedWidget().isEditor())
        if self.isHidden() != hidden:
            self.setHidden(hidden)
        return visible
        
    def setText(self, text, prepared_view=None):
        self.task_data = normalizeTaskData(text)
        if not self.task_data.get("created_at"):
            self.task_data["created_at"] = utcNowIso()
        if not self.task_data.get("updated_at"):
            self.task_data["updated_at"] = self.task_data["created_at"]
        if isinstance(prepared_view, PreparedTaskView):
            self.prepared_view = prepared_view
        elif str(self.task_data.get("text", "")) != str(getattr(self.prepared_view, "task_data", {}).get("text", "")):
            self.prepared_view = None
        self.updateSearchIndex()
        self.wgtMarkdownStackedWidget().setText(self.task_data["text"], prepared_view=self.prepared_view)
        if self.metadata_editor is not None:
            self.syncMetadataToEditor()
        self.refreshViewerState()
        self.syncCardHeight()

    def syncCardHeight(self):
        if self._is_disposed or self._geometry_sync_timer.isActive():
            return
        self._geometry_sync_timer.start(0)

    def _applyCardHeightSync(self):
        layout = self.layout()
        if layout is None:
            return
        target_height = max(1, layout.sizeHint().height())
        if target_height == self._last_card_height:
            return
        self._last_card_height = target_height
        self.setMinimumHeight(target_height)
        self.setMaximumHeight(target_height)
        self.updateGeometry()
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "scheduleColumnRelayout"):
            self.parent_column.scheduleColumnRelayout()

    def applyCompactWidth(self, scale, width=None):
        metrics = getMenuMetrics(scale)
        card_width = metrics["card_min_width"]
        if width is not None:
            card_width = max(1, int(width))
        self.setMinimumWidth(card_width)
        self.setMaximumWidth(card_width)
        applyCardLayoutDensity(
            self.layout(), self._card_density == "compact"
            and not self._compact_expanded and not self.isCompactEditing(), scale,
            detailed=self._card_density == "detailed",
            editing=self.isCompactEditing(),
        )
        self._refreshCompactDisclosure()
        margins = self.layout().contentsMargins()
        content_width = max(1, card_width - margins.left() - margins.right())
        self.wgtMarkdownStackedWidget().setMinimumWidth(content_width)
        self.wgtMarkdownStackedWidget().setMaximumWidth(content_width)
        self.metadata_viewer.setMinimumWidth(0)
        self.metadata_viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.metadata_viewer.layout().setContentsMargins(0, 0, 0, 0)
        if self.metadata_editor is not None:
            self.metadata_editor.setMinimumWidth(0)
            self.metadata_editor.setMaximumWidth(content_width)
            self.metadata_editor.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            label_style = (
                f"{classicUiFontRule()} color: {UI_COLORS['text_secondary']};"
                f"font-size: {metrics['toolbar_font']}px; font-weight: 600;"
            )
            for label in (self.priority_label, self.due_label):
                label.setStyleSheet(label_style)
        if self.wgtMarkdownStackedWidget().hasEditor():
            self.getEditor().setLineWrapMode(QTextEdit.WidgetWidth)
        self.getViewer().setLineWrapMode(QTextEdit.WidgetWidth)
        input_style = getTaskEditorInputStyle(scale)
        if self.metadata_editor is not None:
            self.applyDueEditorStyle(scale)
            self.priority_input.setStyleSheet(input_style)
            self.archived_input.setStyleSheet(input_style)
        if self.actions_container is not None:
            self.editor_menu.setStyleSheet(getPopupMenuStyle(scale))
            self.format_button.menu().setStyleSheet(getPopupMenuStyle(scale))
            self.format_button.setStyleSheet(getMarkdownActionStyle(scale, menu=True))
            self.return_to_source_button.setStyleSheet(getMarkdownActionStyle(scale))
            self.editor_menu_button.setStyleSheet(
                getMarkdownActionStyle(scale) + "QToolButton::menu-indicator { image: none; width: 0; }"
            )
            self.wgtEditTaskButton().setStyleSheet(getMarkdownActionStyle(scale, primary=True))
        if self.metadata_editor is not None:
            self.details_toggle.setStyleSheet(getMarkdownActionStyle(scale, disclosure=True))
            self._reflowDetails(content_width)
        self._last_chip_state = None
        self.updateMetadataViewer()
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()

    def buildMetadataViewer(self):
        self.metadata_viewer = QWidget(self)
        layout = hBoxLeft(spacing=5, no_margin=True, l=0, r=0, t=2, b=0)
        self.metadata_viewer.setLayout(layout)
        self.metadata_viewer.setStyleSheet("background: transparent;")
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.lbl_priority = QLabel(self.metadata_viewer)
        self.lbl_due = QLabel(self.metadata_viewer)
        self.lbl_archived = QLabel(self.metadata_viewer)
        self.lbl_archived.setObjectName("task-archived")
        for label in (self.lbl_priority, self.lbl_due, self.lbl_archived):
            layout.addWidget(label)
        self.metadata_viewer.hide()
        return self.metadata_viewer

    def ensureMetadataEditor(self):
        if self.metadata_editor is not None:
            return self.metadata_editor
        self.metadata_editor = QWidget(self)
        layout = vBoxTop(spacing=8, no_margin=True, l=0, r=0, t=2, b=0)
        self.metadata_editor.setLayout(layout)
        self.metadata_editor.setStyleSheet("background: transparent;")
        self.metadata_editor.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.priority_input = ChevronComboBox(self.metadata_editor)
        for value in TASK_PRIORITY_VALUES:
            label = value.title() if value else "No Priority"
            self.priority_input.addItem(label, value)
        self.due_input = QDateEdit(self.metadata_editor)
        self.due_input.setCalendarPopup(True)
        self.due_input.calendarWidget().installEventFilter(self)
        self.due_input.setDisplayFormat("dd MMM yyyy")
        self.due_input.setMinimumDate(QDate(1900, 1, 1))
        self.due_input.setSpecialValueText("No Due Date")
        self.due_input.setDate(self.due_input.minimumDate())
        self.due_input.setToolTip("Pick a due date")
        self.archived_input = QCheckBox("Archived", self.metadata_editor)
        self.priority_input.setAccessibleName("Priority")
        self.due_input.setAccessibleName("Due date")
        self.priority_label = QLabel("Priority", self.metadata_editor)
        self.due_label = QLabel("Due date", self.metadata_editor)
        self.priority_label.setBuddy(self.priority_input)
        self.due_label.setBuddy(self.due_input)
        priority = vBoxTop(spacing=3, no_margin=True)
        priority.addWidget(self.priority_label)
        priority.addWidget(self.priority_input, alignment=Qt.AlignLeft)
        layout.addLayout(priority)
        self.due_today_button = QPushButton("Today", self.metadata_editor)
        self.due_today_button.setAccessibleName("Set due date to today")
        self.due_today_button.clicked.connect(lambda: self.due_input.setDate(QDate.currentDate()))
        self.clear_due_button = QPushButton("Clear date", self.metadata_editor)
        self.clear_due_button.setAccessibleName("Clear due date")
        self.clear_due_button.clicked.connect(self.clearDueDate)
        self.date_actions = hBoxLeft(spacing=5, no_margin=True)
        for button in (self.due_today_button, self.clear_due_button):
            self.date_actions.addWidget(button)
        self.date_row = QBoxLayout(QBoxLayout.LeftToRight)
        self.date_row.setContentsMargins(0, 0, 0, 0)
        self.date_row.setSpacing(5)
        self.date_row.addWidget(self.due_input, alignment=Qt.AlignLeft)
        self.date_row.addLayout(self.date_actions)
        self.date_row.addStretch(1)
        date_field = vBoxTop(spacing=3, no_margin=True)
        date_field.addWidget(self.due_label)
        date_field.addLayout(self.date_row)
        layout.addLayout(date_field)
        layout.addWidget(self.archived_input, alignment=Qt.AlignLeft)
        self.applyDueEditorStyle(self.app.getMenuScale())
        self.priority_input.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        self.archived_input.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        for widget in (
            self.priority_input,
            self.due_input,
            self.archived_input,
        ):
            self._watchEditorWidget(widget)
        self.due_input.dateChanged.connect(self.dueDateChangedHandler)
        self.priority_input.currentIndexChanged.connect(self.metadataChangedHandler)
        self.archived_input.toggled.connect(self.metadataChangedHandler)
        self.details_toggle = QPushButton(self)
        self.details_toggle.setCheckable(True)
        self.details_toggle.setAccessibleName("Card details")
        self.details_toggle.toggled.connect(self._setDetailsExpanded)
        self.main_layout.addWidget(self.details_toggle, alignment=Qt.AlignLeft)
        self.main_layout.addWidget(self.metadata_editor)
        self.details_toggle.hide()
        self._setDetailsExpanded(False)
        self.syncMetadataToEditor()
        return self.metadata_editor

    def _setDetailsExpanded(self, expanded):
        self.details_toggle.setText(f"{'▾' if expanded else '▸'} Card details")
        self.metadata_editor.setVisible(expanded and self.wgtMarkdownStackedWidget().isEditor())
        self.syncCardHeight()

    def _reflowDetails(self, width):
        needed = self.due_input.sizeHint().width() + self.date_actions.sizeHint().width() + self.date_row.spacing()
        self.date_row.setDirection(QBoxLayout.LeftToRight if needed <= width else QBoxLayout.TopToBottom)

    # 
    # Connect Handler
    # 
    def initHandler(self):
        self.wgtMarkdownStackedWidget().editorTextChanged.connect(self.editorTextChangedHandler)
        self._watchEditorWidget(self.wgtMarkdownStackedWidget())
        self._watchEditorWidget(self.getViewer())

    def _watchEditorWidget(self, widget):
        widget.installEventFilter(self)
        self._event_sources.append(widget)

    def eventFilter(self, watched, event):
        if _qtObjectDeleted(self) or self._is_disposed:
            return False
        if event.type() == QEvent.Show and self.metadata_editor is not None:
            date = self.due_input
            if watched is date.calendarWidget() and date.date() == date.minimumDate():
                today = QDate.currentDate()
                watched.setCurrentPage(today.year(), today.month())
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut, QEvent.Enter, QEvent.Leave):
            self.scheduleActionVisibilityUpdate()
        return super().eventFilter(watched, event)

    def scheduleActionVisibilityUpdate(self):
        if self._is_disposed or self._action_state_timer.isActive():
            return
        self._action_state_timer.start(0)

    def _isInReadOnlyBoard(self):
        board = self.parent_column.getBoard() if getattr(self, "parent_column", None) else None
        panel = board._getOwningPanel() if board and hasattr(board, "_getOwningPanel") else None
        return bool(getattr(panel, "read_only_mode", False))

    def _updateDetailedActions(self, editing):
        visible = self._card_density == "detailed" and not editing
        button = getattr(self, "detailed_actions", None)
        if button is None and not visible:
            return
        if button is None:
            button = self.detailed_actions = QToolButton(self)
            button.setCursor(Qt.ArrowCursor)
            button.setText("⋯")
            button.setAccessibleName("Card actions")
            button.setToolTip("Card actions")
            button.setFocusPolicy(Qt.StrongFocus)
            _buildCardActionMenu(button, self.editTaskClickHandler, self.deleteTaskClickHandler, self.showMoveMenu)
        if visible:
            scale = clampMenuScale(self.app.getMenuScale())
            size = _detailedActionSize(scale)
            button.setGeometry(self.width() - size - 3, 2, size, size)
            button.raise_()
            button.setEnabled(not self._isInReadOnlyBoard())
            appearance = (scale, getActiveTheme())
            if appearance != getattr(self, "_detailed_action_appearance", None):
                self._detailed_action_appearance = appearance
                button.setStyleSheet(f"""
                    QToolButton {{
                        color: {UI_COLORS['card_text']};
                        background: transparent;
                        border: 1px solid transparent;
                    }}
                    QToolButton:hover, QToolButton:focus {{
                        border-color: {UI_COLORS['input_focus']};
                    }}
                    QToolButton::menu-indicator {{ image: none; width: 0; }}
                """)
                button.menu().setStyleSheet(getPopupMenuStyle(scale))
        button.setVisible(visible)

    def updateActionVisibility(self):
        editing = self.wgtMarkdownStackedWidget().isEditor()
        self._updateDetailedActions(editing)
        if self._card_density == "compact":
            self.compact_disclosure.setVisible(not editing)
            self.compact_disclosure.actions.setEnabled(not editing and not self._isInReadOnlyBoard())
        if self.actions_container is not None:
            self.actions_container.setVisible(editing)
        self._action_visible = editing
        self.syncCardHeight()
        self.applyCardVisualState()

    def canHandleImageMimeData(self, mime_data):
        if mime_data is None:
            return False
        if mime_data.hasImage():
            return True
        if mime_data.hasUrls():
            for url in mime_data.urls():
                if url.isLocalFile() and isSupportedImageFile(url.toLocalFile()):
                    return True
        return False

    def _imagePathsFromMimeData(self, mime_data):
        if mime_data is None or not mime_data.hasUrls():
            return []
        paths = []
        for url in mime_data.urls():
            if url.isLocalFile() and isSupportedImageFile(url.toLocalFile()):
                paths.append(url.toLocalFile())
        return paths

    def _insertImageMarkdown(self, markdown_path, alt_text="Image"):
        stack = self.wgtMarkdownStackedWidget()
        stack.setEditingPreview(False)
        editor = self.getEditor()
        if stack.isRichEditing():
            image = QTextImageFormat()
            image.setName(markdown_path)
            image.setProperty(QTextFormat.ImageAltText, alt_text)
            cursor = editor.textCursor()
            cursor.insertImage(image)
            editor.setTextCursor(cursor)
            editor.setFocus()
            return
        text = editor.toPlainText()
        cursor = editor.textCursor()
        position = cursor.position()
        before = text[:position]
        after = text[position:]
        snippet = f"![{alt_text}]({markdown_path})"
        if before and not before.endswith(("\n", " ")):
            snippet = "\n" + snippet
        if after and not after.startswith("\n"):
            snippet = snippet + "\n"
        cursor.insertText(snippet)
        editor.setTextCursor(cursor)
        editor.setFocus()

    def _insertManagedImageFromFile(self, source_path):
        _, markdown_path = copyFileToManagedAsset(source_path, self.app.getDataDirectory())
        alt_text = os.path.splitext(os.path.basename(source_path))[0] or "Image"
        self._insertImageMarkdown(markdown_path, alt_text=alt_text)
        return True

    def _insertManagedImageFromClipboard(self, image_data):
        if isinstance(image_data, QPixmap):
            image = image_data.toImage()
        elif isinstance(image_data, QImage):
            image = image_data
        elif hasattr(image_data, "toImage"):
            image = image_data.toImage()
        else:
            return False
        if image.isNull():
            return False
        target_path, asset_name = createManagedAssetTarget(self.app.getDataDirectory(), ".png")
        if not image.save(target_path, "PNG"):
            return False
        self._insertImageMarkdown(managedAssetMarkdownPath(asset_name), alt_text="Image")
        return True

    def insertImageFromMimeData(self, mime_data):
        if not self.ensureWritableForInteraction("card image insertion"):
            return False
        if not self.wgtMarkdownStackedWidget().isEditor():
            return False
        image_paths = self._imagePathsFromMimeData(mime_data)
        if image_paths:
            return self._insertManagedImageFromFile(image_paths[0])
        if mime_data is not None and mime_data.hasImage():
            return self._insertManagedImageFromClipboard(mime_data.imageData())
        return False

    def insertImageButtonHandler(self):
        if not self.ensureWritableForInteraction("card image insertion"):
            return
        if not self.wgtMarkdownStackedWidget().isEditor():
            self.enterEditorMode()
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Insert Image",
            "",
            "Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp)",
        )
        if not file_path:
            return
        try:
            self._insertManagedImageFromFile(file_path)
        except Exception as exc:
            errorBox("Insert Image Failed", str(exc))

    def pasteImageButtonHandler(self):
        if not self.ensureWritableForInteraction("card image insertion"):
            return
        if not self.wgtMarkdownStackedWidget().isEditor():
            self.enterEditorMode()
        if not self.insertImageFromMimeData(QApplication.clipboard().mimeData()):
            errorBox("Paste Image", "Clipboard does not contain a supported image.")



# Buttons Helper
#
class TaskPreviewWidget(QWidget):
    def __init__(self, prepared_view, parent_column, parent: QFrame = None, app=None):
        super().__init__(parent=parent)
        self.app = app
        self.parent_column = parent_column
        if isinstance(prepared_view, PreparedTaskView):
            self.prepared_view = prepared_view
        else:
            self.prepared_view = prepareTaskView(prepared_view, base_path=self.getMarkdownBaseDirectory())
        self.task_data = normalizeTaskData(self.prepared_view.task_data)
        self._search_index = str(self.prepared_view.search_index or "")
        self.show_archived = False
        self._last_card_state = None
        self._last_chip_state = None
        self._last_height = None
        self._upgrade_scheduled = False
        self._card_density = "detailed"
        self._compact_expanded = False
        self.initUi()
        self.refreshViewerState()

    def initUi(self):
        self.main_layout = vBoxTop(spacing=4)
        self.main_layout.setContentsMargins(14, 14, 14, 12)
        self.viewer = MarkdownViewer(name="viewer-kanban-item-task", parent=self)
        self._rendered_link_gesture = _RenderedLinkGesture(self.viewer, is_preview=True)
        self.main_layout.addWidget(self.viewer, 80)
        self.main_layout.addWidget(self.buildMetadataViewer())
        self.setLayout(self.main_layout)
        self.setObjectName("kanban-task-item")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._applyPreparedDocument()
        self.applyCompactWidth(self.app.getMenuScale())
        self.applyCardVisualState(force=True)
        self.syncCurrentHeight()

    def buildMetadataViewer(self):
        self.metadata_viewer = QWidget(self)
        layout = hBoxLeft(spacing=5, no_margin=True, l=0, r=0, t=2, b=0)
        self.metadata_viewer.setLayout(layout)
        self.metadata_viewer.setStyleSheet("background: transparent;")
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.lbl_priority = QLabel(self.metadata_viewer)
        self.lbl_due = QLabel(self.metadata_viewer)
        self.lbl_archived = QLabel(self.metadata_viewer)
        self.lbl_archived.setObjectName("task-archived")
        for label in (self.lbl_priority, self.lbl_due, self.lbl_archived):
            layout.addWidget(label)
        self.metadata_viewer.hide()
        return self.metadata_viewer

    def getMarkdownBaseDirectory(self):
        prepared_view = getattr(self, "prepared_view", None)
        base_path = str(getattr(prepared_view, "base_path", "") or "")
        if base_path:
            return base_path
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "getBoard"):
            board = self.parent_column.getBoard()
            panel = board.parentWidget() if board else None
            if panel and getattr(panel, "directory", ""):
                return panel.directory
        return self.app.getDataDirectory()

    def _applyPreparedDocument(self):
        rendered_html = renderedHtmlForPreparedView(
            self.prepared_view,
            base_path=self.getMarkdownBaseDirectory(),
        )
        document = renderMarkdownDocumentFromHtml(
            rendered_html,
            css=self.app.getMarkdownCss(),
            card_font_scale=self.app.getCardFontScale(),
            base_path=self.getMarkdownBaseDirectory(),
            markdown_source=self.task_data["text"],
        )
        self.viewer.setDocument(document)
        self.viewer.adjustHeight()

    def paintEvent(self, event):
        super().paintEvent(event)
        depth = 2 if self._card_density == "compact" and not self._compact_expanded else 3
        paintBottomShadow(
            self, UI_COLORS["panel_bg"], depth=depth,
            bento_radius=getTaskCardRadius(self.app.getMenuScale(), self._card_density == "compact"),
        )

    def syncCurrentHeight(self):
        layout = self.layout()
        if layout is None:
            return
        target_height = max(1, layout.sizeHint().height())
        if target_height == self._last_height:
            return
        self._last_height = target_height
        self.setMinimumHeight(target_height)
        self.setMaximumHeight(target_height)
        self.updateGeometry()
        if self.parent_column and hasattr(self.parent_column, "scheduleColumnRelayout"):
            self.parent_column.scheduleColumnRelayout()

    def getData(self):
        return dict(self.task_data)

    def setTaskData(self, task):
        normalized = normalizeTaskData(task)
        text_changed = str(normalized.get("text", "")) != str(self.task_data.get("text", ""))
        self.task_data = normalized
        if text_changed:
            self.prepared_view = prepareTaskView(
                normalized,
                base_path=self.getMarkdownBaseDirectory(),
                render_html=False,
            )
            self._applyPreparedDocument()
        self._search_index = buildTaskSearchIndex(self.task_data)
        self.refreshViewerState()
        self._refreshCompactDisclosure()

    def _ensureCompactDisclosure(self):
        if not hasattr(self, "compact_disclosure"):
            self.compact_disclosure = CompactCardDisclosure(self, self.openEditor)
            self.compact_disclosure.expansionRequested.connect(self.setCompactExpanded)
            self.main_layout.insertWidget(0, self.compact_disclosure)
        return self.compact_disclosure

    def _refreshCompactDisclosure(self):
        disclosure = getattr(self, "compact_disclosure", None)
        if disclosure is None:
            return
        disclosure.applyAppearance(
            clampMenuScale(self.app.getMenuScale()), self.app.getCardFontScale()
        )
        data = self.task_data
        due = str(data.get("due", "") or "")
        parsed_due = parseDueDate(due)
        kind = cardDueKind(self, due, parsed_due)
        disclosure.setSummary(
            data.get("text", ""), data.get("priority", ""),
            formatCardDueDate(parsed_due, due, kind),
            due_kind=kind,
        )
        full_due = parsed_due.toString("dd MMM yyyy") if parsed_due.isValid() else due
        if kind == "completed":
            full_due += " · Completed"
        disclosure.due.setToolTip(full_due)
        disclosure.setExpanded(self._compact_expanded)

    def isCompactEditing(self):
        return False

    def isCompactExpanded(self):
        return bool(self._compact_expanded)

    def setCompactExpanded(self, expanded):
        if self._card_density != "compact":
            return False
        board = self.parent_column.getBoard() if self.parent_column and hasattr(self.parent_column, "getBoard") else None
        request = getattr(board, "requestCompactCardExpansion", None)
        if callable(request):
            accepted = bool(request(self, bool(expanded)))
            if not accepted:
                self._refreshCompactDisclosure()
            return accepted
        if expanded:
            self.requestUpgrade(reason="preview expand")
            self._refreshCompactDisclosure()
            return False
        self._applyCompactExpanded(expanded)
        return True

    def _applyCompactExpanded(self, expanded):
        self._compact_expanded = bool(expanded)
        disclosure = self._ensureCompactDisclosure()
        disclosure.setVisible(self._card_density == "compact")
        collapsed = self._card_density == "compact" and not self._compact_expanded
        applyCardLayoutDensity(
            self.main_layout,
            compact_collapsed=collapsed,
            scale=clampMenuScale(self.app.getMenuScale()),
        )
        self.viewer.setVisible(self._card_density != "compact" or self._compact_expanded)
        if self._card_density == "compact" and not self._compact_expanded:
            self.metadata_viewer.hide()
        else:
            self.updateMetadataViewer()
        disclosure.setProperty("compactExpanded", self._compact_expanded)
        self._refreshCompactDisclosure()
        self.syncCurrentHeight()
        return True

    def setCardDensity(self, mode):
        mode = str(mode or "detailed").strip().lower()
        if mode not in {"detailed", "compact"}:
            raise ValueError("Card density must be 'detailed' or 'compact'.")
        density_changed = self._card_density != mode
        self._card_density = mode
        self.setProperty("cardDensity", mode)
        applyCardLayoutDensity(
            self.main_layout,
            compact_collapsed=False,
            scale=clampMenuScale(self.app.getMenuScale()),
            detailed=mode == "detailed",
        )
        disclosure = self._ensureCompactDisclosure() if mode == "compact" else getattr(self, "compact_disclosure", None)
        if mode == "detailed":
            self._compact_expanded = False
            if disclosure is not None:
                disclosure.hide()
            self.viewer.show()
            self.updateMetadataViewer()
        else:
            self._applyCompactExpanded(self._compact_expanded)
        self._refreshCompactDisclosure()
        if density_changed:
            self.applyCompactWidth(self.app.getMenuScale(), self.maximumWidth())
        self.applyCardVisualState()
        self.syncCurrentHeight()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refreshCompactDisclosure()

    def getText(self):
        return self.task_data.get("text", "")

    def matchesSearch(self, query):
        needle = (query or "").strip().lower()
        if not needle:
            return True
        return needle in self._search_index

    def isArchived(self):
        return bool(self.task_data.get("archived", False))

    def setShowArchived(self, show_archived):
        show_archived = bool(show_archived)
        if self.show_archived == show_archived:
            return
        self.show_archived = show_archived
        self.refreshViewerState()

    def refreshDueDatePresentation(self):
        """Refresh both rendered deadline labels without changing the card."""
        self.updateMetadataViewer()
        self._refreshCompactDisclosure()

    def updateMetadataViewer(self):
        data = self.getData()
        has_priority = bool(data.get("priority"))
        priority = data.get("priority", "").title() if has_priority else ""
        due_text = data.get("due", "") or ""
        parsed_due = parseDueDate(due_text)
        due = parsed_due.toString("dd MMM yyyy") if parsed_due.isValid() else due_text
        due_kind = cardDueKind(self, due_text, parsed_due)
        has_due = bool(due_text)
        archived = "Archived" if data.get("archived") else ""
        self.lbl_priority.setText(priority)
        display_due = formatCardDueDate(parsed_due, due_text, due_kind)
        self.lbl_due.setText(f"· {display_due}" if has_priority and has_due else display_due)
        self.lbl_due.setToolTip(f"{due} · Completed" if due_kind == "completed" else due)
        self.lbl_archived.setText(archived)
        self.lbl_priority.setVisible(has_priority)
        self.lbl_due.setVisible(has_due)
        self.lbl_archived.setVisible(bool(data.get("archived")))
        has_any_metadata = has_priority or has_due or bool(data.get("archived"))
        self.metadata_viewer.setVisible(
            has_any_metadata and not self.isHidden() and self._card_density != "compact"
        )
        self.metadata_viewer.adjustSize()
        scale = self.app.getMenuScale()
        card_scale = self.app.getCardFontScale()
        priority_kind = "neutral"
        if data.get("priority") == "urgent":
            priority_kind = "priority_urgent"
        elif data.get("priority") == "high":
            priority_kind = "priority_high"
        elif data.get("priority") == "medium":
            priority_kind = "priority_medium"
        elif data.get("priority") == "low":
            priority_kind = "priority_low"
        chip_state = (
            scale,
            card_scale,
            priority_kind if has_priority else "hidden",
            due_kind if has_due else "hidden",
            bool(data.get("archived")),
        )
        if chip_state != self._last_chip_state:
            self._last_chip_state = chip_state
            self.lbl_priority.setStyleSheet(
                getTaskMetadataChipStyle(priority_kind, card_scale)
            )
            self.lbl_due.setStyleSheet(
                getTaskMetadataChipStyle(due_kind, card_scale)
            )
            self.lbl_archived.setStyleSheet(
                getTaskMetadataChipStyle("archived", card_scale)
            )

    def refreshViewerState(self):
        hidden = self.isArchived() and not self.show_archived
        if self.isHidden() != hidden:
            self.setHidden(hidden)
        self.updateMetadataViewer()
        self._refreshCompactDisclosure()
        self.applyCardVisualState(force=True)
        self.syncCurrentHeight()

    def _matchesPriorityFilter(self, priority_filter):
        value = str(priority_filter or "").strip().lower()
        if not value:
            return True
        return str(self.task_data.get("priority", "")).strip().lower() == value

    def _matchesDueFilter(self, due_filter):
        value = str(due_filter or "").strip().lower()
        if not value:
            return True
        due_text = self.task_data.get("due", "") or ""
        kind = cardDueKind(self, due_text, parseDueDate(due_text))
        return matchesDueFilter(kind, value)

    def applySearchFilter(self, query, show_archived=False, priority_filter="", due_filter=""):
        self.show_archived = bool(show_archived)
        matched = self.matchesSearch(query)
        metadata_matched = self._matchesPriorityFilter(priority_filter) and self._matchesDueFilter(due_filter)
        visible = matched and metadata_matched and (self.show_archived or not self.isArchived())
        hidden = not visible
        if self.isHidden() != hidden:
            self.setHidden(hidden)
            self.updateMetadataViewer()
        return visible

    def applyCardVisualState(self, force=False):
        scale = self.app.getMenuScale()
        card_scale = self.app.getCardFontScale()
        archived = self.isArchived()
        state = (scale, card_scale, archived, self._card_density)
        if state == self._last_card_state and not force:
            return
        self._last_card_state = state
        self.setStyleSheet(
            getTaskCardStyle(
                scale,
                active=False,
                editing=False,
                archived=archived,
                compact=self._card_density == "compact",
            )
        )
        self.viewer.applySurfaceStyle(scale, editing=False)

    def applyCompactWidth(self, scale, width=None):
        metrics = getMenuMetrics(scale)
        card_width = metrics["card_min_width"]
        if width is not None:
            card_width = max(1, int(width))
        self.setMinimumWidth(card_width)
        self.setMaximumWidth(card_width)
        applyCardLayoutDensity(
            self.layout(), self._card_density == "compact"
            and not self._compact_expanded, scale,
            detailed=self._card_density == "detailed",
        )
        self._refreshCompactDisclosure()
        margins = self.layout().contentsMargins()
        content_width = max(1, card_width - margins.left() - margins.right())
        self.viewer.setMinimumWidth(content_width)
        self.viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setMinimumWidth(0)
        self.metadata_viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.metadata_viewer.layout().setContentsMargins(0, 0, 0, 0)
        self.viewer.setLineWrapMode(QTextEdit.WidgetWidth)
        self._applyPreparedDocument()
        self._last_chip_state = None
        self.updateMetadataViewer()
        self.applyCardVisualState(force=True)
        self.syncCurrentHeight()

    def applyCardFontScale(self, _scale=None):
        self._applyPreparedDocument()
        self._last_chip_state = None
        self.updateMetadataViewer()
        self.applyCardVisualState(force=True)
        self.syncCurrentHeight()

    def requestUpgrade(self, reason="preview interaction"):
        if self._upgrade_scheduled or _qtObjectDeleted(self):
            return
        self._upgrade_scheduled = True
        preview_ref = weakref.ref(self)
        request_reason = str(reason or "preview interaction")

        def deliverRequest():
            preview = preview_ref()
            if preview is None or _qtObjectDeleted(preview):
                return
            preview._upgrade_scheduled = False
            board = preview.parent_column.getBoard() if preview.parent_column and hasattr(preview.parent_column, "getBoard") else None
            if board and not _qtObjectDeleted(board) and hasattr(board, "requestHydration"):
                board.requestHydration(reason=request_reason, explicit=True)

        QTimer.singleShot(75, deliverRequest)

    def requestUpgradeNow(self, reason="preview interaction"):
        board = self.parent_column.getBoard() if self.parent_column and hasattr(self.parent_column, "getBoard") else None
        if board and not _qtObjectDeleted(board) and hasattr(board, "requestHydration"):
            board.requestHydration(reason=reason, explicit=True)

    def openEditor(self):
        board = self.parent_column.getBoard() if self.parent_column else None
        if board is not None and not _qtObjectDeleted(board):
            board.requestPreviewCardEdit(self.task_data.get("task_id"))

    def mousePressEvent(self, event):
        return super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.requestUpgrade(reason="preview click")
        return super().mouseReleaseEvent(event)

    def prepareForShutdown(self):
        self._upgrade_scheduled = False
        gesture = getattr(self, "_rendered_link_gesture", None)
        if gesture is not None:
            gesture.detach()
        if hasattr(self, "viewer") and self.viewer and not _qtObjectDeleted(self.viewer):
            self.viewer.detachDocumentSignals()

    def deleteAll(self):
        self.prepareForShutdown()
        self.setParent(None)
        self.deleteLater()

    def deleteLater(self):
        self.prepareForShutdown()
        super().deleteLater()


class TaskButtons(QPushButton):
    def __init__(self, name=None, icon_name="edit", icon_role="default", tooltip="tool-tip", text="button"):
        super().__init__()
        setWidgetName(self, name)
        self.setText(text)
        self.icon_name = icon_name
        self.icon_role = icon_role
        self.setToolTip(tooltip)
        self.menu_scale = DEFAULT_MENU_SCALE
        self.refreshAppIcon(self.menu_scale)

    def setAppIcon(self, icon_name):
        self.icon_name = icon_name
        self.refreshAppIcon(self.menu_scale)

    def setIconRole(self, icon_role):
        self.icon_role = icon_role
        self.refreshAppIcon(self.menu_scale)

    def refreshAppIcon(self, scale):
        self.menu_scale = clampMenuScale(scale)
        applyIcon(
            self,
            self.icon_name,
            max(14, int(round(16 * self.menu_scale))),
            color=getIconTint(role=self.icon_role),
        )

# DeleteButton
# - delete the task
# 
class EditTaskButton(TaskButtons):
    def __init__(self):
        super().__init__(
            name=NAME_EDITTASKBTN,
            icon_name="edit",
            icon_role="default",
            tooltip="Edit this task",
            text="Edit",
        )


#
# Kanban Task Item, that can be dragged.
#
class DraggableTask(KanbanTaskItem):
    def __init__(self, text, parent_column, parent: QFrame =None, app=None, prepared_view=None):
        self.parent_column = parent_column
        super().__init__(parent, text=text, app=app, prepared_view=prepared_view)
        self.log = self.app.getLogger()
        self._drag_origin = None
        self._selecting_viewer_text = False
        viewer = self.getViewer()
        self._drag_viewport = viewer.viewport()
        viewer.horizontalScrollBar().setCursor(Qt.ArrowCursor)
        self._watchEditorWidget(self._drag_viewport)
        self._watchEditorWidget(self)
        self._rendered_link_gesture = _RenderedLinkGesture(viewer)
        self.setMouseTracking(True)
        self._refreshDragCursor()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.applyCardVisualState()

    def getData(self):
        return self.getTaskData()

    def _dragBoard(self):
        """Return the board only while the live card can be moved."""
        column = self.parent_column
        if (self._is_disposed or _qtObjectDeleted(column)
                or self.wgtMarkdownStackedWidget().isEditor() or self._isInReadOnlyBoard()):
            return None
        board = column.getBoard()
        return board if not _qtObjectDeleted(board) and getattr(board, "isHydrated", lambda: False)() else None

    def _refreshDragCursor(self, modifiers=Qt.NoModifier):
        if not hasattr(self, "_drag_viewport") or self._is_disposed:
            return
        movable = self._dragBoard() is not None
        hand = Qt.ClosedHandCursor if self._drag_origin is not None else Qt.OpenHandCursor
        self.setCursor(hand if movable else Qt.ArrowCursor)
        select = self._selecting_viewer_text or bool(modifiers & Qt.ShiftModifier)
        self._drag_viewport.setCursor(hand if movable and not select else Qt.IBeamCursor)
        gesture = getattr(self, "_rendered_link_gesture", None)
        if gesture is not None and gesture._hover_url.isValid() and not select:
            self._drag_viewport.setCursor(Qt.PointingHandCursor)

    def _resetDragGesture(self):
        self._drag_origin = None
        self._selecting_viewer_text = False
        self._refreshDragCursor(QApplication.keyboardModifiers())

    def applyReadOnlyState(self, read_only):
        super().applyReadOnlyState(read_only)
        self._resetDragGesture()

    def enterEditorMode(self):
        entered = super().enterEditorMode()
        self._resetDragGesture()
        return entered

    def leaveEditorMode(self):
        super().leaveEditorMode()
        self._resetDragGesture()

    def prepareForShutdown(self):
        self._drag_origin = None
        self._selecting_viewer_text = False
        gesture = getattr(self, "_rendered_link_gesture", None)
        if gesture is not None:
            gesture.detach()
        super().prepareForShutdown()

    def eventFilter(self, watched, event):
        viewport = getattr(self, "_drag_viewport", None)
        if viewport is not None and not self._is_disposed and watched in (viewport, self):
            if self._handleDragGesture(watched is viewport, event):
                return True
        return super().eventFilter(watched, event)

    def _handleDragGesture(self, over_viewer, event):
        """Reserve plain left drags and let Qt handle text selection gestures."""
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.UngrabMouse, QEvent.MouseButtonDblClick):
            self._resetDragGesture()
            return False
        if kind == QEvent.Enter:
            self._refreshDragCursor(QApplication.keyboardModifiers())
            return False
        if kind not in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove):
            return False
        if kind != QEvent.MouseMove and event.button() != Qt.LeftButton:
            return False

        modifiers = event.modifiers()
        board = self._dragBoard()
        if kind == QEvent.MouseButtonPress:
            self._resetDragGesture()
            if board is not None and over_viewer:
                viewer = self.getViewer()
                viewer.setFocus(Qt.MouseFocusReason)
                viewer.setTextCursor(viewer.cursorForPosition(event.pos()))
                self._selecting_viewer_text = bool(modifiers & Qt.ShiftModifier)
            if board is not None and modifiers == Qt.NoModifier:
                self._drag_origin = event.globalPos()
                self._refreshDragCursor()
                return True
        elif kind == QEvent.MouseButtonRelease:
            armed = self._drag_origin is not None
            self._resetDragGesture()
            return armed
        elif self._drag_origin is not None:
            if board is None or not event.buttons() & Qt.LeftButton:
                self._resetDragGesture()
                return False
            if (event.globalPos() - self._drag_origin).manhattanLength() >= QApplication.startDragDistance():
                self._drag_origin = None
                self._startCardDrag(board)
            return True

        self._refreshDragCursor(modifiers)
        gesture = getattr(self, "_rendered_link_gesture", None)
        if (kind == QEvent.MouseMove and over_viewer and modifiers == Qt.NoModifier
                and gesture is not None and gesture._hover_url.isValid()):
            return True
        # Keep the hand over plain viewer text even when Qt would set an I-beam.
        return kind == QEvent.MouseMove and over_viewer and board is not None and (
            not self._selecting_viewer_text and modifiers == Qt.NoModifier and event.buttons() == Qt.NoButton
        )

    def _startCardDrag(self, board):
        """Dispatch a move using the card as source, including for viewport drags."""
        try:
            if self.ensureWritableForInteraction("card move"):
                drag = QDrag(self)
                drag.setMimeData(mimeDataFromDraggableTask(self))
                board.activateDropCandidates(source_column=self.parent_column)
                drag.exec_(Qt.MoveAction)
        except Exception as exc:
            self.log.error(f"Task drag failed: {exc}")
        finally:
            if not _qtObjectDeleted(board) and not board._is_disposed:
                board.clearDropHighlights()
            if not _qtObjectDeleted(self) and not self._is_disposed:
                self._resetDragGesture()
