"""Markdown section membership and the inline checklist controls."""
import re

from PyQt5.QtCore import QEvent, Qt, QSignalBlocker
from PyQt5.QtGui import QColor, QKeySequence, QPainter, QTextBlockFormat, QTextCursor, QTextFormat
from PyQt5.QtWidgets import QCheckBox


_TASK_LINE = re.compile(r"^(?:[-+*]|\d+\.)[ \t]+\[([ xX])\](?=[ \t]|$)")
_BARE_TASK = re.compile(r"^\[([ xX])\](?=[ \t]|$)")
_LIST_LINE = re.compile(r"^(?:([-+*])|\d+\.)[ \t]+")
_FENCE_LINE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def prepareMarkdownSource(source, *, marker_prefix=None, display=False, checklist_labels=None):
    """Normalize checklist shorthand in a copy and optionally tag original offsets."""
    lines = []
    offset = 0
    fence = None
    list_indent = None
    unordered_indents = set()
    for line_number, raw in enumerate(source.splitlines(keepends=True)):
        line = raw.rstrip("\r\n")
        ending = raw[len(line):]
        delimiter = _FENCE_LINE.match(line)
        if delimiter:
            if fence is None:
                fence = delimiter[1]
                list_indent = None
                unordered_indents.clear()
            elif delimiter[1].startswith(fence) and not delimiter[2].strip():
                fence = None
        elif fence is None:
            stripped = line.lstrip(" \t")
            leading = len(line) - len(stripped)
            indent = len(line[:leading].expandtabs(4))
            nested = list_indent is not None and indent - list_indent >= 4
            bare = _BARE_TASK.match(stripped) if indent < 4 or nested else None
            marker = bare or (_TASK_LINE.match(stripped) if indent < 4 or nested else None)
            list_item = _LIST_LINE.match(stripped)
            placeholder = stripped.rstrip() == "-" and indent in unordered_indents
            if bare or list_item or placeholder:
                if bare and list_indent is None and lines and lines[-1].strip():
                    # A standalone shorthand line starts a list even after a paragraph.
                    lines.append(ending or "\n")
                if indent < 4:
                    list_indent = indent
                unordered_indents = {depth for depth in unordered_indents if depth <= indent}
                if bare or placeholder or list_item[1]:
                    unordered_indents.add(indent)
                else:
                    unordered_indents.discard(indent)
                if marker:
                    end = leading + marker.end()
                    # Ensure an empty checklist label still renders a box.
                    token = f" {marker_prefix}{offset + leading + marker.start(1)}END" if marker_prefix else ""
                    remainder = line[end:]
                    if checklist_labels is not None and remainder.strip():
                        padding = len(remainder) - len(remainder.lstrip(" \t"))
                        checklist_labels[line_number] = end + padding
                    if display and not remainder.strip():
                        remainder = " &nbsp;"
                    line = line[:end] + token + remainder
                if bare:
                    line = line[:leading] + "- " + line[leading:]
                elif placeholder and display:
                    line = line[:leading] + "- &nbsp;"
            elif stripped.strip() and (list_indent is None or indent <= list_indent):
                list_indent = None
                unordered_indents.clear()
        lines.append(line + ending)
        offset += len(raw)
    return "".join(lines)


def tagChecklistSource(source):
    """Attach temporary tokens carrying each candidate marker's original offset."""
    prefix = "KANBANPMSCHECKBOX"
    while prefix in source:
        prefix += "Z"
    return prepareMarkdownSource(source, marker_prefix=prefix, display=True), prefix


def outlineControls(doc, *, rich=False):
    """Return controls by block position and role, with each task owned by its nearest heading."""
    controls = {}
    heading_items = None
    block = doc.firstBlock()
    while block.isValid():
        fmt = block.blockFormat()
        position = block.position()
        level = fmt.headingLevel()
        marker = int(fmt.marker()) if rich else 0
        offset = getattr(doc, "checklist_offsets", {}).get(position)
        quoted = fmt.intProperty(QTextFormat.BlockQuoteLevel)
        if level and not quoted:
            heading_items = []
            controls[(position, "section")] = (block.text(), heading_items)
        elif not quoted and (marker in (1, 2) or offset is not None):
            item = (position if rich else offset, marker == 2 if rich else block.text().startswith("☑"))
            label = block.text() if rich else block.text()[2:]
            controls[(position, "item")] = (label, [item])
            if heading_items is not None:
                heading_items.append(item)
        block = block.next()
    return {key: value for key, value in controls.items() if value[1]}


def nextChecklistState(items):
    return not all(checked for _, checked in items)


def updatedChecklistSource(source, items):
    """Toggle the addressed source markers and reject mismatched snapshots."""
    if not items or any(
        not 1 <= offset < len(source) - 1
        or source[offset - 1:offset + 2] not in ("[ ]", "[x]", "[X]")
        or (source[offset].lower() == "x") != state
        for offset, state in items
    ):
        return source
    checked = nextChecklistState(items)
    replacement = "x" if checked else " "
    output = list(source)
    for offset, state in items:
        if state != checked:
            output[offset] = replacement
    return "".join(output)


def toggleRichChecklist(editor, items):
    """Update native markers as a single rich editor undo command."""
    if editor.isReadOnly():
        return
    doc = editor.document()
    blocks = [doc.findBlock(position) for position, _ in items]
    if any(not block.isValid() or int(block.blockFormat().marker()) != (2 if state else 1)
           for block, (_, state) in zip(blocks, items)):
        return
    cursor = QTextCursor(doc)
    marker = QTextBlockFormat.MarkerType(2 if nextChecklistState(items) else 1)
    cursor.beginEditBlock()
    for block in blocks:
        fmt = block.blockFormat()
        fmt.setMarker(marker)
        cursor.setPosition(block.position())
        cursor.setBlockFormat(fmt)
    cursor.endEditBlock()


class ChecklistCheckBox(QCheckBox):
    """A tri-state control that completes a partial section on its next click."""

    def event(self, event):
        editor = getattr(self, "rich_editor", None)
        if editor is not None and event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        editor = getattr(self, "rich_editor", None)
        if editor is not None and event.matches(QKeySequence.Undo):
            editor.undo()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        state = self.checkState()
        if state != Qt.Unchecked:
            painter = QPainter(self)
            painter.setPen(QColor(self.property("checkMarkInk") or "#ffffff"))
            painter.drawText(self.rect(), Qt.AlignCenter, "✓" if state == Qt.Checked else "−")
            painter.end()

    def nextCheckState(self):
        self.setCheckState(Qt.Unchecked if self.checkState() == Qt.Checked else Qt.Checked)


class MarkdownChecklistControls:
    """Anchor focusable Qt checkboxes to the corresponding document blocks."""

    def __init__(self, widget, toggle, *, rich=False):
        self.widget = widget
        self.toggle = toggle
        self.rich = rich
        self.controls = {}
        self.buttons = {}
        self.enabled = False

    def refresh(self):
        self.controls = outlineControls(self.widget.document(), rich=self.rich)
        for key in self.buttons.keys() - self.controls.keys():
            button = self.buttons.pop(key)
            button.hide()
            button.deleteLater()
        for key, (label, items) in self.controls.items():
            if key not in self.buttons:
                button = self.buttons[key] = ChecklistCheckBox(self.widget.viewport())
                if self.rich:
                    button.rich_editor = self.widget
                button.setTristate(key[1] == "section")
                button.setFocusPolicy(Qt.StrongFocus)
                button.setCursor(Qt.PointingHandCursor)
                button.clicked.connect(lambda _checked, key=key: self.activate(key))
            button = self.buttons[key]
            count = sum(checked for _, checked in items)
            state = Qt.Checked if count == len(items) else Qt.PartiallyChecked if count else Qt.Unchecked
            with QSignalBlocker(button):
                button.setCheckState(state)
            name = (f"Toggle checklist items directly under {label or 'this heading'}" if key[1] == "section"
                    else f"Toggle {label or 'checklist item'}")
            button.setAccessibleName(name)
            button.setToolTip(name)
        self.place()

    def activate(self, key):
        if self.enabled and key in self.controls:
            self.toggle(self.controls[key][1])
        self.refresh()

    def place(self):
        from .const import UI_COLORS, _mix_hex_colors, isDarkColor

        widget = self.widget
        viewport = widget.viewport()
        doc = widget.document()
        size = max(13, min(20, round(widget.fontMetrics().height() * 0.78)))
        card = UI_COLORS["card_bg"]
        edge = UI_COLORS["text_secondary"]
        accent = "#a9c8ff" if isDarkColor(card) else "#285e83"
        ink = card
        outline = UI_COLORS["input_focus"]
        for (position, role), button in self.buttons.items():
            block = doc.findBlock(position)
            if not block.isValid():
                button.hide()
                continue
            caret = widget.cursorRect(QTextCursor(block))
            tint = getattr(widget, "outline_tints", {}).get(position, card)
            if self.rich:
                surface = _mix_hex_colors(card, UI_COLORS["accent_soft"], 0.18)
                tint = getattr(widget, "outline_tints", {}).get(position, surface)
            # A viewer item already displays a glyph at its starting position.
            # Cover it with the control. Native rich markers are left of the caret.
            if role == "section":
                prefix_width = getattr(doc, "card_heading_prefix_widths", {}).get(position, 0)
                x = caret.left() - prefix_width - size - 14
            elif self.rich:
                x = caret.left() - size - 2
            else:
                x = caret.left() - 3
            y = caret.top() + max(0, (caret.height() - size) // 2)
            button.setGeometry(max(0, x), y, size + 2, size + 2)
            style = f"""QCheckBox {{ background: {tint}; }}
                QCheckBox::indicator {{ width: {size - 2}px; height: {size - 2}px; border: 1px solid {edge};
                    border-radius: 2px; background: {tint}; }}
                QCheckBox::indicator:checked, QCheckBox::indicator:indeterminate {{
                    background: {accent}; border-color: {accent}; }}
                QCheckBox::indicator:focus {{ border-color: {outline}; }}"""
            if button.styleSheet() != style:
                button.setStyleSheet(style)
            button.setEnabled(self.enabled)
            button.setVisible(role == "section" or self.enabled)
            if not viewport.rect().intersects(button.geometry()):
                button.hide()
            if button.checkState() != Qt.Unchecked:
                button.setProperty("checkMarkInk", ink)
            button.raise_()
