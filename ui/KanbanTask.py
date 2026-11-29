from dataclasses import dataclass
from collections import OrderedDict
import hashlib
import threading

from PyQt5 import sip
from PyQt5.QtWidgets import (
    QWidget, QPushButton, QFrame, QSizePolicy, QTextEdit, QStackedWidget,
    QLineEdit, QComboBox, QCheckBox, QLabel, QApplication, QDateEdit, QFileDialog
)
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, pyqtSignal, QDate
from PyQt5.QtGui import QDrag, QImage, QPixmap, QTextCursor, QTextFormat, QTextDocument
from PyQt5.QtCore import QSignalBlocker, QUrl

from .utils import *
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


# Markdown Editor
#
class MarkdownEditor(QTextEdit):
    def __init__(self, name=None, color=None, parent: QStackedWidget=None):
        super().__init__(parent)
        setWidgetName(self, name)
        self.setAutoFormatting(QTextEdit.AutoAll)
        self.setUndoRedoEnabled(True)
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
        self.applySurfaceStyle(DEFAULT_MENU_SCALE, editing=True)
    
    def _contentHeight(self):
        document = self.document()
        viewport_width = max(1, self.viewport().width())
        if abs(document.textWidth() - viewport_width) > 1:
            document.setTextWidth(viewport_width)
        frame = self.frameWidth() * 2
        margins = self.contentsMargins().top() + self.contentsMargins().bottom()
        return max(30, int(document.size().height()) + frame + margins + 4)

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
        self.adjustHeight()

    def applySurfaceStyle(self, scale, editing=True):
        card_scale = self.parent().app.getCardFontScale() if self.parent() and hasattr(self.parent(), "app") else DEFAULT_CARD_FONT_SCALE
        style = getTaskContentSurfaceStyle(scale, editing=editing, card_font_scale=card_scale)
        if style == self._surface_style:
            return
        self._surface_style = style
        self.setStyleSheet(style)

    def canInsertFromMimeData(self, source):
        if self.parent() and hasattr(self.parent(), "canHandleEditorMimeData") and self.parent().canHandleEditorMimeData(source):
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if self.parent() and hasattr(self.parent(), "handleEditorMimeDataInsert") and self.parent().handleEditorMimeDataInsert(source):
            return
        super().insertFromMimeData(source)
    
    
    #
    # Evemt
    #
    def focusOutEvent(self, e):
        if self.parent():
            self.parent().scheduleCloseEditorCheck()
        super().focusOutEvent(e)
        
# Markdown Viewer
#
class MarkdownViewer(RichTextEdit):
    def __init__(self, color=None, name=None, parent: QStackedWidget= None):
        super().__init__(parent)
        setWidgetName(self,name)
        self.setReadOnly(True)
        self.setDisabled(False)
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
        self.adjustHeight()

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
        return max(30, int(document.size().height()) + frame + margins + 4)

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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adjustHeight()

    def applySurfaceStyle(self, scale, editing=False):
        card_scale = self.parent().app.getCardFontScale() if self.parent() and hasattr(self.parent(), "app") else DEFAULT_CARD_FONT_SCALE
        style = getTaskContentSurfaceStyle(scale, editing=editing, card_font_scale=card_scale)
        if style == self._surface_style:
            return
        self._surface_style = style
        self.setStyleSheet(style)

    def deleteLater(self):
        self.detachDocumentSignals()
        super().deleteLater()
    

    #
    # Event
    #
    def mouseDoubleClickEvent(self, a0):
        if self.parent():
            self.parent().openEditor()
        super().mouseDoubleClickEvent(a0)

# Stacked markdown widget:
# - toggle to make it editable 
# - stacked MarkdownEditor and MarkdownViewer
#
class MarkdownStackedWidget(QStackedWidget):
    editorTextChanged = pyqtSignal()

    def __init__(self, parent, app, name=None, color=None):
        """ parent => KanbanItem """
        super().__init__(parent)
        setWidgetName(self,name)
        self.editor = None
        self.editor_color = color
        self.viewer = MarkdownViewer(name="viewer-kanban-item-task", parent=self)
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
        return self.ensureEditor()
    
    def getViewer(self):
        return self.viewer

    def isEditor(self):
        return self.editor is not None and self.currentWidget() == self.editor

    def ensureEditor(self):
        if self.editor is not None:
            return self.editor
        self.editor = MarkdownEditor("editor-kanban-item-task", color=self.editor_color, parent=self)
        self.editor.setPlainText(self.raw_text)
        self.editor.textChanged.connect(self._onEditorTextChanged)
        self.editor.installEventFilter(self)
        self.addWidget(self.editor)
        self.applySurfaceStyle(self.app.getMenuScale())
        self.editor.adjustHeight()
        return self.editor

    def _onEditorTextChanged(self):
        if self.editor is None:
            return
        self.raw_text = self.editor.toPlainText()
        self.prepared_html = None
        self.prepared_base_path = ""
        self.markViewerDirty()
        self.editorTextChanged.emit()
        self.syncCurrentHeight()

    def getText(self):
        if self.editor is not None:
            return self.editor.toPlainText()
        return self.raw_text
    
    def setAsViewer(self):
        self.setCurrentWidget(self.viewer)
        self.applySurfaceStyle(self.app.getMenuScale())
        self.syncCurrentHeight()
    
    def setAsEditor(self):
        editor = self.ensureEditor()
        self.setCurrentWidget(editor)
        self.applySurfaceStyle(self.app.getMenuScale())
        self.syncCurrentHeight()
        editor.setFocus()

    def openEditor(self):
        if self.isEditor():
            return
        self.setAsEditor()

    def closeEditor(self):
        self.renderViewer()
        self.setAsViewer()

    def scheduleCloseEditorCheck(self):
        if self.parent() and hasattr(self.parent(), "scheduleCloseEditorCheck"):
            self.parent().scheduleCloseEditorCheck()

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
            )
            viewer = self.getViewer()
            viewer.setDocument(doc)
            viewer.adjustHeight()
            self.rendered_text = text
            self.viewer_dirty = False
        self.syncCurrentHeight()

    def syncCurrentHeight(self):
        current = self.currentWidget()
        if current is None:
            return
        target_height = max(30, current.minimumHeight())
        if target_height <= 30:
            target_height = max(30, current.sizeHint().height())
        self.setMinimumHeight(target_height)
        self.setMaximumHeight(target_height)
        self.updateGeometry()
        if self.parent() and hasattr(self.parent(), "syncCardHeight"):
            self.parent().syncCardHeight()

    def applySurfaceStyle(self, scale):
        self.viewer.applySurfaceStyle(scale, editing=False)
        if self.editor is not None:
            self.editor.applySurfaceStyle(scale, editing=True)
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
        return self.editor is not None

    def eventFilter(self, watched, event):
        if watched in (self.viewer, self.editor):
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
        if self.editor is not None:
            self.removeWidget(self.editor)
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
        self.parent_widget = self.parent()
        self.task_data = normalizeTaskData(text)
        self._search_index = ""
        self.show_archived = False
        self._close_editor_scheduled = False
        self._action_visible = False
        self._hovering = False
        self._current_action_inset = -1
        self._last_card_height = None
        self._last_card_state = None
        self._last_chip_state = None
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
    
    def getCurrentWidget(self):# -> Any:
        return self.wgtMarkdownStackedWidget().currentWidget()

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
        if (
            hasattr(self, "action_layout")
            and self.action_layout is not None
            and hasattr(self, "wgt_insert_image")
            and self.wgt_insert_image is not None
        ):
            self.action_layout.removeWidget(self.wgt_insert_image)
            self.wgt_insert_image.deleteLater()
        if (
            hasattr(self, "action_layout")
            and self.action_layout is not None
            and hasattr(self, "wgt_paste_image")
            and self.wgt_paste_image is not None
        ):
            self.action_layout.removeWidget(self.wgt_paste_image)
            self.wgt_paste_image.deleteLater()
        if (
            hasattr(self, "action_layout")
            and self.action_layout is not None
            and hasattr(self, "wgt_edit_task")
            and self.wgt_edit_task is not None
        ):
            self.action_layout.removeWidget(self.wgt_edit_task)
            self.wgt_edit_task.deleteLater()
        if (
            hasattr(self, "action_layout")
            and self.action_layout is not None
            and hasattr(self, "wgt_delete_task")
            and self.wgt_delete_task is not None
        ):
            self.action_layout.removeWidget(self.wgt_delete_task)
            self.wgt_delete_task.deleteLater()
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
        editor = getattr(self.wgtMarkdownStackedWidget(), "editor", None)
        if editor is not None:
            editor.setReadOnly(read_only)
        if self.metadata_editor is not None:
            for widget in (self.priority_input, self.due_input, self.archived_input):
                widget.setEnabled(not read_only)
        if hasattr(self, "wgt_edit_task"):
            self.wgtEditTaskButton().setEnabled(not read_only)
        if hasattr(self, "wgt_delete_task"):
            self.wgtDeleteTaskButton().setEnabled(not read_only)
        if hasattr(self, "wgt_insert_image"):
            self.wgtInsertImageButton().setEnabled(not read_only)
        if hasattr(self, "wgt_paste_image"):
            self.wgtPasteImageButton().setEnabled(not read_only)
        
    def deleteAll(self):
        self.deleteSelf()

    def prepareForShutdown(self):
        for timer_name in ("_geometry_sync_timer", "_action_state_timer"):
            timer = getattr(self, timer_name, None)
            if timer is not None and timer.isActive():
                timer.stop()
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
            app_widget = board.parentWidget() if board else None
            if app_widget and hasattr(app_widget, "registerDeletedTaskUndo"):
                tasks = self.parent_column.getTasksWidgets()
                try:
                    task_index = tasks.index(self)
                except ValueError:
                    task_index = len(tasks)
                app_widget.registerDeletedTaskUndo(
                    board_id=getattr(board, "board_id", ""),
                    column_title=self.parent_column.title,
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
        
    
    def editTaskClickHandler(self):
        if not self.ensureWritableForInteraction("card editing"):
            return
        if self.wgtMarkdownStackedWidget().isEditor():
            self.leaveEditorMode()
        else:
            self.enterEditorMode()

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

    def dueDateChangedHandler(self, _date):
        self._unparsed_due_raw = ""
        self.metadataChangedHandler()

    def scheduleCloseEditorCheck(self):
        if self._close_editor_scheduled:
            return
        self._close_editor_scheduled = True
        QTimer.singleShot(0, self.maybeCloseEditor)

    def maybeCloseEditor(self):
        self._close_editor_scheduled = False
        focus_widget = QApplication.focusWidget()
        current = focus_widget
        while current:
            if current == self:
                return
            current = current.parentWidget()
        self.leaveEditorMode()

    def enterEditorMode(self):
        if not self.ensureWritableForInteraction("card editing"):
            return False
        self.ensureMetadataEditor()
        self.syncMetadataToEditor()
        self.wgtMarkdownStackedWidget().openEditor()
        self.metadata_viewer.hide()
        if self.metadata_editor is not None:
            self.metadata_editor.show()
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()
        return True

    def leaveEditorMode(self):
        if self.metadata_editor is not None:
            self.syncMetadataFromEditor()
            self.metadata_editor.hide()
        self.metadata_viewer.show()
        self.wgtMarkdownStackedWidget().closeEditor()
        self.refreshViewerState()
        self.applyCardVisualState()
        self.scheduleActionVisibilityUpdate()
        self.syncCardHeight()

    def syncMetadataToEditor(self):
        if self.metadata_editor is None:
            return
        data = self.getTaskData()
        self.due_input.blockSignals(True)
        self.priority_input.blockSignals(True)
        self.archived_input.blockSignals(True)
        parsed_due = self.parseDueDate(data["due"])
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
        parsed_due = self.parseDueDate(due_text)
        if parsed_due.isValid():
            due = parsed_due.toString("dd MMM yyyy")
            due_kind = self.getDueKind(parsed_due)
            has_due = True
        else:
            due = due_text or ""
            due_kind = "due" if due_text else "neutral"
            has_due = bool(due_text)
        archived = "Archived" if data["archived"] else ""
        self.lbl_priority.setText(priority)
        self.lbl_due.setText(due)
        self.lbl_archived.setText(archived)
        self.lbl_priority.setVisible(has_priority)
        self.lbl_due.setVisible(has_due)
        self.lbl_archived.setVisible(data["archived"])
        has_any_metadata = has_priority or has_due or bool(data["archived"])
        self.metadata_viewer.setVisible(has_any_metadata and not self.wgtMarkdownStackedWidget().isEditor())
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
            self.lbl_priority.setStyleSheet(getTaskMetadataChipStyle(scale, kind=priority_kind, archived=data["archived"], card_font_scale=card_scale))
            self.lbl_due.setStyleSheet(getTaskMetadataChipStyle(scale, kind=due_kind, archived=data["archived"], card_font_scale=card_scale))
            self.lbl_archived.setStyleSheet(getTaskMetadataChipStyle(scale, kind="archived", archived=True, card_font_scale=card_scale))

    def parseDueDate(self, due_text):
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

    def getDueKind(self, due_date):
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

    def applyCardVisualState(self, force=False):
        scale = self.app.getMenuScale()
        card_scale = self.app.getCardFontScale()
        editing = self.wgtMarkdownStackedWidget().isEditor()
        active = self._action_visible or editing
        archived = self.isArchived() and not editing
        accent_color = ""
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "getAccentColor"):
            accent_color = self.parent_column.getAccentColor()
        state = (scale, card_scale, active, editing, archived, accent_color)
        if state == self._last_card_state and not force:
            return
        self._last_card_state = state
        self.setStyleSheet(getTaskCardStyle(scale, active=active, editing=editing, archived=archived, accent_color=accent_color))
        self.wgtMarkdownStackedWidget().applySurfaceStyle(scale)
        self._applyShadowStyle(active=active, editing=editing)
        self._syncEditButtonState(editing)

    def applyCardFontScale(self, _scale=None):
        self._last_chip_state = None
        self.wgtMarkdownStackedWidget().markViewerDirty()
        self.wgtMarkdownStackedWidget().applySurfaceStyle(self.app.getMenuScale())
        if self.wgtMarkdownStackedWidget().hasEditor():
            self.getEditor().adjustHeight()
        self.wgtMarkdownStackedWidget().renderViewer()
        self.updateMetadataViewer()
        self.applyCardVisualState(force=True)
        self.syncCardHeight()

    def _applyShadowStyle(self, active=False, editing=False):
        return

    def _syncEditButtonState(self, editing):
        if not hasattr(self, "wgt_edit_task") or self.wgt_edit_task is None:
            return
        button = self.wgtEditTaskButton()
        if editing:
            button.setToolTip("Done editing")
            button.setIconRole("success")
            button.setAppIcon("done")
        else:
            button.setToolTip("Edit task")
            button.setIconRole("default")
            button.setAppIcon("edit")

    def refreshViewerState(self):
        self.updateMetadataViewer()
        hidden = self.isArchived() and not self.show_archived and not self.wgtMarkdownStackedWidget().isEditor()
        if self.isHidden() != hidden:
            self.setHidden(hidden)
        if self.metadata_editor is not None:
            self.metadata_editor.setVisible(self.wgtMarkdownStackedWidget().isEditor())
        self.applyCardVisualState()
        if hasattr(self, "parent_column") and hasattr(self.parent_column, "updateEmptyState"):
            self.parent_column.updateEmptyState()
        self.syncCardHeight()
        
    #
    # UI initialization
    #
    def wgtDeleteTaskButton(self):
        if not hasattr(self, "wgt_delete_task"):
            self.wgt_delete_task = DeleteTaskButton()
        return self.wgt_delete_task
    
    def wgtEditTaskButton(self):
        if not hasattr(self, "wgt_edit_task"):
            self.wgt_edit_task = EditTaskButton()
        return self.wgt_edit_task

    def wgtMarkdownStackedWidget(self, parent=None):
        if not hasattr(self, "wgt_markdown_stacked"):
            self.wgt_markdown_stacked = MarkdownStackedWidget(parent or self, self.app)
        return self.wgt_markdown_stacked

    def wgtInsertImageButton(self):
        if not hasattr(self, "wgt_insert_image"):
            self.wgt_insert_image = QPushButton("Image")
            self.wgt_insert_image.setToolTip("Insert image from file")
            self.wgt_insert_image.setCursor(Qt.PointingHandCursor)
        return self.wgt_insert_image

    def wgtPasteImageButton(self):
        if not hasattr(self, "wgt_paste_image"):
            self.wgt_paste_image = QPushButton("Paste")
            self.wgt_paste_image.setToolTip("Paste image from clipboard")
            self.wgt_paste_image.setCursor(Qt.PointingHandCursor)
        return self.wgt_paste_image

    def _currentCompactWidth(self):
        width = max(
            int(self.width() or 0),
            int(self.maximumWidth() or 0),
            int(self.minimumWidth() or 0),
        )
        if width > 1:
            return width
        if hasattr(self, "parent_column") and self.parent_column and hasattr(self.parent_column, "_current_column_width"):
            column_width = int(getattr(self.parent_column, "_current_column_width", 0) or 0)
            if column_width > 0 and hasattr(self.parent_column, "tasks_layout"):
                margins = self.parent_column.tasks_layout.contentsMargins()
                return max(1, column_width - margins.left() - margins.right())
        return None
    
    def buildActionBar(self):
        if hasattr(self, "actions_container") and self.actions_container is not None:
            return self.actions_container
        self.actions_container = QWidget(self)
        self.actions_container.setObjectName("task-actions")
        self.actions_container.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.actions_container.setFixedHeight(28)
        self.action_layout = hBoxLeft(spacing=4, no_margin=True, l=1, r=1, t=0, b=0)
        self.action_layout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.actions_container.setLayout(self.action_layout)
        self.action_layout.addWidget(self.wgtInsertImageButton())
        self.action_layout.addWidget(self.wgtPasteImageButton())
        self.action_layout.addWidget(self.wgtEditTaskButton())
        self.action_layout.addWidget(self.wgtDeleteTaskButton())
        self.actions_container.setStyleSheet("QWidget#task-actions { background: transparent; border: none; }")
        self.wgtInsertImageButton().hide()
        self.wgtPasteImageButton().hide()
        self.wgtEditTaskButton().setText("")
        self.wgtDeleteTaskButton().setText("")
        self.wgtEditTaskButton().setToolTip("Edit task")
        self.wgtDeleteTaskButton().setToolTip("Delete task")
        self.actions_container.hide()
        self.actions_container.raise_()
        self.wgtInsertImageButton().clicked.connect(self.insertImageButtonHandler)
        self.wgtPasteImageButton().clicked.connect(self.pasteImageButtonHandler)
        self.wgtDeleteTaskButton().clicked.connect(self.deleteTaskClickHandler)
        self.wgtEditTaskButton().clicked.connect(self.editTaskClickHandler)
        for widget in (
            self.wgtInsertImageButton(),
            self.wgtPasteImageButton(),
            self.wgtEditTaskButton(),
            self.wgtDeleteTaskButton(),
        ):
            widget.installEventFilter(self)
        self.applyCompactWidth(self.app.getMenuScale(), self._currentCompactWidth())
        board = self.parent_column.getBoard() if getattr(self, "parent_column", None) else None
        self.applyReadOnlyState(
            bool(getattr(board._getOwningPanel(), "read_only_mode", False))
            if board and hasattr(board, "_getOwningPanel")
            else False
        )
        self._positionActionBar()
        return self.actions_container

    def _getReservedActionInset(self):
        if not hasattr(self, "actions_container") or self.actions_container is None:
            return 0
        if not hasattr(self, "main_layout") or self.main_layout is None:
            return 0
        scale = clampMenuScale(self.app.getMenuScale())
        top_margin = self.main_layout.contentsMargins().top()
        clearance = max(4, int(round(4 * scale)))
        action_bottom = self.actions_container.y() + self.actions_container.height()
        return max(0, action_bottom - top_margin + clearance)

    def _updateActionInset(self, force=False):
        active = self._action_visible or self.wgtMarkdownStackedWidget().isEditor()
        inset_height = self._getReservedActionInset() if active else 0
        if not force and inset_height == self._current_action_inset:
            return
        self._current_action_inset = inset_height
        self.action_spacer.setFixedHeight(inset_height)
        self.syncCardHeight()

    def _positionActionBar(self):
        if not hasattr(self, "actions_container") or self.actions_container is None:
            return
        scale = clampMenuScale(self.app.getMenuScale())
        margin = max(5, int(round(6 * scale)))
        self.actions_container.adjustSize()
        width = max(1, self.actions_container.sizeHint().width())
        height = max(1, self.actions_container.height())
        x = max(margin, self.width() - width - margin)
        y = margin
        self.actions_container.setGeometry(x, y, width, height)
        self.actions_container.raise_()
        self._updateActionInset()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._positionActionBar()
    
    def initUi(self):
        self.main_layout = vBoxTop(spacing=4)
        self.main_layout.setContentsMargins(14, 14, 14, 12)
        self.action_spacer = QWidget(self)
        self.action_spacer.setObjectName("task-action-spacer")
        self.action_spacer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.action_spacer.setFixedHeight(0)
        self.main_layout.addWidget(self.action_spacer)
        self.main_layout.addWidget(self.wgtMarkdownStackedWidget(self), 80)
        self.main_layout.addWidget(self.buildMetadataViewer())
        self.setLayout(self.main_layout)
        self.actions_container = None
        self.action_layout = None
        self.setObjectName("kanban-task-item")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.applyCompactWidth(self.app.getMenuScale())
        self.applyCardVisualState()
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
        due_text = str(self.task_data.get("due", "")).strip()
        parsed_due = self.parseDueDate(due_text)
        kind = self.getDueKind(parsed_due) if parsed_due.isValid() else ("none" if not due_text else "due")
        if value == "none":
            return kind == "none"
        if value == "overdue":
            return kind == "due_overdue"
        if value == "today":
            return kind == "due_today"
        if value == "upcoming":
            return kind in {"due", "due_upcoming", "due_soon"}
        return True

    def applySearchFilter(self, query, show_archived=False, priority_filter="", due_filter=""):
        self.show_archived = show_archived
        matched = self.matchesSearch(query)
        metadata_matched = self._matchesPriorityFilter(priority_filter) and self._matchesDueFilter(due_filter)
        visible = matched and metadata_matched and (show_archived or not self.isArchived())
        hidden = not visible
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
        if self._geometry_sync_timer.isActive():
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
        margins = self.layout().contentsMargins()
        content_width = max(1, card_width - margins.left() - margins.right())
        self.wgtMarkdownStackedWidget().setMinimumWidth(content_width)
        self.wgtMarkdownStackedWidget().setMaximumWidth(content_width)
        self.metadata_viewer.setMinimumWidth(0)
        self.metadata_viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        if self.metadata_editor is not None:
            self.metadata_editor.setMinimumWidth(0)
            self.metadata_editor.setMaximumWidth(content_width)
            self.metadata_editor.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        if self.wgtMarkdownStackedWidget().hasEditor():
            self.getEditor().setLineWrapMode(QTextEdit.WidgetWidth)
        self.getViewer().setLineWrapMode(QTextEdit.WidgetWidth)
        input_style = getTaskEditorInputStyle(scale)
        if self.metadata_editor is not None:
            self.due_input.setStyleSheet(input_style)
            self.priority_input.setStyleSheet(input_style)
            self.archived_input.setStyleSheet(input_style)
        if hasattr(self, "actions_container") and self.actions_container is not None:
            self.wgtInsertImageButton().setStyleSheet(getTaskActionButtonStyle(scale))
            self.wgtPasteImageButton().setStyleSheet(getTaskActionButtonStyle(scale))
            self.wgtDeleteTaskButton().setStyleSheet(getTaskActionButtonStyle(scale, role="danger"))
            self.wgtEditTaskButton().setStyleSheet(getTaskActionButtonStyle(scale))
            compact_btn_width = max(30, int(round(30 * clampMenuScale(scale))))
            text_btn_width = max(52, int(round(56 * clampMenuScale(scale))))
            action_height = max(26, metrics["column_button_height"] + 6)
            self.actions_container.setFixedHeight(action_height)
            self.wgtInsertImageButton().setMinimumWidth(text_btn_width)
            self.wgtPasteImageButton().setMinimumWidth(text_btn_width)
            self.wgtInsertImageButton().setFixedHeight(max(24, metrics["column_button_height"] + 1))
            self.wgtPasteImageButton().setFixedHeight(max(24, metrics["column_button_height"] + 1))
            self.wgtDeleteTaskButton().setFixedWidth(compact_btn_width)
            self.wgtEditTaskButton().setFixedWidth(compact_btn_width)
            self.wgtDeleteTaskButton().setFixedHeight(max(24, metrics["column_button_height"] + 1))
            self.wgtEditTaskButton().setFixedHeight(max(24, metrics["column_button_height"] + 1))
            self.wgtDeleteTaskButton().refreshAppIcon(scale)
            self.wgtEditTaskButton().refreshAppIcon(scale)
            self.actions_container.adjustSize()
            self._positionActionBar()
        self._last_chip_state = None
        self.updateMetadataViewer()
        self.applyCardVisualState()
        self._updateActionInset(force=True)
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
        layout = vBoxTop(spacing=5, no_margin=True, l=0, r=0, t=2, b=0)
        self.metadata_editor.setLayout(layout)
        self.metadata_editor.setStyleSheet("background: transparent;")
        self.metadata_editor.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        first_row = hBoxLeft(spacing=5, no_margin=True)
        second_row = hBoxLeft(spacing=5, no_margin=True)
        self.priority_input = QComboBox(self.metadata_editor)
        for value in TASK_PRIORITY_VALUES:
            label = value.title() if value else "No Priority"
            self.priority_input.addItem(label, value)
        self.due_input = QDateEdit(self.metadata_editor)
        self.due_input.setCalendarPopup(True)
        self.due_input.setDisplayFormat("dd MMM yyyy")
        self.due_input.setMinimumDate(QDate(1900, 1, 1))
        self.due_input.setSpecialValueText("No Due Date")
        self.due_input.setDate(self.due_input.minimumDate())
        self.due_input.setToolTip("Pick a due date")
        self.archived_input = QCheckBox("Archived", self.metadata_editor)
        first_row.addWidget(self.priority_input)
        first_row.addWidget(self.due_input)
        second_row.addStretch(1)
        second_row.addWidget(self.archived_input)
        layout.addLayout(first_row)
        layout.addLayout(second_row)
        self.due_input.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        self.priority_input.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        self.archived_input.setStyleSheet(getTaskEditorInputStyle(self.app.getMenuScale()))
        for widget in (
            self.priority_input,
            self.due_input,
            self.archived_input,
        ):
            widget.installEventFilter(self)
        self.due_input.dateChanged.connect(self.dueDateChangedHandler)
        self.priority_input.currentIndexChanged.connect(self.metadataChangedHandler)
        self.archived_input.toggled.connect(self.metadataChangedHandler)
        self.main_layout.addWidget(self.metadata_editor)
        self.metadata_editor.hide()
        self.syncMetadataToEditor()
        return self.metadata_editor

    # 
    # Connect Handler
    # 
    def initHandler(self):
        self.wgtMarkdownStackedWidget().editorTextChanged.connect(self.editorTextChangedHandler)
        self.wgtMarkdownStackedWidget().installEventFilter(self)
        self.getViewer().installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut, QEvent.Enter, QEvent.Leave):
            self.scheduleActionVisibilityUpdate()
        if watched in (getattr(self, "priority_input", None), getattr(self, "due_input", None), getattr(self, "archived_input", None)):
            if event.type() == QEvent.FocusOut:
                self.scheduleCloseEditorCheck()
        return super().eventFilter(watched, event)

    def enterEvent(self, event):
        self._hovering = True
        self.scheduleActionVisibilityUpdate()
        return super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovering = False
        self.scheduleActionVisibilityUpdate()
        return super().leaveEvent(event)

    def scheduleActionVisibilityUpdate(self):
        if self._action_state_timer.isActive():
            return
        self._action_state_timer.start(0)

    def _hasFocusWithin(self):
        focus_widget = QApplication.focusWidget()
        current = focus_widget
        while current:
            if current == self:
                return True
            current = current.parentWidget()
        return False

    def updateActionVisibility(self):
        editing = self.wgtMarkdownStackedWidget().isEditor()
        active = self._hovering or editing or self._hasFocusWithin()
        if active and (not hasattr(self, "actions_container") or self.actions_container is None):
            self.buildActionBar()
        if hasattr(self, "actions_container") and self.actions_container is not None:
            self.wgtInsertImageButton().setVisible(editing)
            self.wgtInsertImageButton().setEnabled(editing)
            clipboard_has_image = self.canHandleImageMimeData(QApplication.clipboard().mimeData())
            self.wgtPasteImageButton().setVisible(editing)
            self.wgtPasteImageButton().setEnabled(editing and clipboard_has_image)
        if self._action_visible != active:
            self._action_visible = active
            if hasattr(self, "actions_container") and self.actions_container is not None:
                self.actions_container.setVisible(active)
        if active:
            self._positionActionBar()
        else:
            self._updateActionInset()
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
        editor = self.getEditor()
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
        self.initUi()
        self.refreshViewerState()

    def initUi(self):
        self.main_layout = vBoxTop(spacing=4)
        self.main_layout.setContentsMargins(14, 14, 14, 12)
        self.viewer = MarkdownViewer(name="viewer-kanban-item-task", parent=self)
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
        )
        self.viewer.setDocument(document)
        self.viewer.adjustHeight()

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

    def parseDueDate(self, due_text):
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

    def getDueKind(self, due_date):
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

    def updateMetadataViewer(self):
        data = self.getData()
        has_priority = bool(data.get("priority"))
        priority = data.get("priority", "").title() if has_priority else ""
        due_text = data.get("due", "") or ""
        parsed_due = self.parseDueDate(due_text)
        if parsed_due.isValid():
            due = parsed_due.toString("dd MMM yyyy")
            due_kind = self.getDueKind(parsed_due)
            has_due = True
        else:
            due = due_text or ""
            due_kind = "due" if due_text else "neutral"
            has_due = bool(due_text)
        archived = "Archived" if data.get("archived") else ""
        self.lbl_priority.setText(priority)
        self.lbl_due.setText(due)
        self.lbl_archived.setText(archived)
        self.lbl_priority.setVisible(has_priority)
        self.lbl_due.setVisible(has_due)
        self.lbl_archived.setVisible(bool(data.get("archived")))
        has_any_metadata = has_priority or has_due or bool(data.get("archived"))
        self.metadata_viewer.setVisible(has_any_metadata and not self.isHidden())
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
                getTaskMetadataChipStyle(
                    scale,
                    kind=priority_kind,
                    archived=bool(data.get("archived")),
                    card_font_scale=card_scale,
                )
            )
            self.lbl_due.setStyleSheet(
                getTaskMetadataChipStyle(
                    scale,
                    kind=due_kind,
                    archived=bool(data.get("archived")),
                    card_font_scale=card_scale,
                )
            )
            self.lbl_archived.setStyleSheet(
                getTaskMetadataChipStyle(
                    scale,
                    kind="archived",
                    archived=True,
                    card_font_scale=card_scale,
                )
            )

    def refreshViewerState(self):
        hidden = self.isArchived() and not self.show_archived
        if self.isHidden() != hidden:
            self.setHidden(hidden)
        self.updateMetadataViewer()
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
        due_text = str(self.task_data.get("due", "")).strip()
        parsed_due = self.parseDueDate(due_text)
        kind = self.getDueKind(parsed_due) if parsed_due.isValid() else ("none" if not due_text else "due")
        if value == "none":
            return kind == "none"
        if value == "overdue":
            return kind == "due_overdue"
        if value == "today":
            return kind == "due_today"
        if value == "upcoming":
            return kind in {"due", "due_upcoming", "due_soon"}
        return True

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
        accent_color = ""
        if self.parent_column and hasattr(self.parent_column, "getAccentColor"):
            accent_color = self.parent_column.getAccentColor()
        state = (scale, card_scale, archived, accent_color)
        if state == self._last_card_state and not force:
            return
        self._last_card_state = state
        self.setStyleSheet(
            getTaskCardStyle(
                scale,
                active=False,
                editing=False,
                archived=archived,
                accent_color=accent_color,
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
        margins = self.layout().contentsMargins()
        content_width = max(1, card_width - margins.left() - margins.right())
        self.viewer.setMinimumWidth(content_width)
        self.viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setMinimumWidth(0)
        self.metadata_viewer.setMaximumWidth(content_width)
        self.metadata_viewer.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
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
        self.requestUpgrade(reason="preview edit")

    def mousePressEvent(self, event):
        return super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.requestUpgrade(reason="preview click")
        return super().mouseReleaseEvent(event)

    def prepareForShutdown(self):
        self._upgrade_scheduled = False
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
class DeleteTaskButton(TaskButtons):
    def __init__(self):
        super().__init__(
            name=NAME_DELTASKBTN,
            icon_name="delete",
            icon_role="danger",
            tooltip="Delete this task",
            text="Delete",
        )
    
# Edit Task Button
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
        super().__init__(parent, text=text, app=app, prepared_view=prepared_view)
        self.parent_column = parent_column
        
        # 
        # log and app
        self.app = app
        self.log = self.app.getLogger()
        
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.applyCardVisualState()


    def getData(self):
        return self.getTaskData()

    ## -- Events 
    def mousePressEvent(self, event):
        if not self.ensureWritableForInteraction("card move"):
            return super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            board = self.parent_column.getBoard() if hasattr(self.parent_column, "getBoard") else None
            try:
                drag = QDrag(self)
                drag.setMimeData(mimeDataFromDraggableTask(self))
                if board:
                    board.activateDropCandidates(source_column=self.parent_column)
                drag.exec_(Qt.MoveAction)
            except Exception as exc:
                self.log.error(f"Task drag failed: {exc}")
            finally:
                if board:
                    board.clearDropHighlights()
