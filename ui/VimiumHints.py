from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QLabel, QWidget

from .const import UI_COLORS, clampMenuScale, getActiveTheme


VIM_HINT_ALPHABET = "asdfghjklqwertyuiopzxcvbnm"


def generateHintCodes(count, alphabet=VIM_HINT_ALPHABET):
    count = max(0, int(count or 0))
    if count <= 0:
        return []
    alphabet = str(alphabet or VIM_HINT_ALPHABET)
    base = len(alphabet)
    width = 1
    capacity = base
    while count > capacity:
        width += 1
        capacity *= base

    codes = []
    for index in range(count):
        value = index
        chars = []
        for _ in range(width):
            chars.append(alphabet[value % base])
            value //= base
        codes.append("".join(reversed(chars)))
    return codes


def _hexToRgb(color, fallback=(0, 0, 0)):
    value = str(color or "").strip().lstrip("#")
    if len(value) != 6:
        return fallback
    try:
        return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))
    except ValueError:
        return fallback


def _relativeLuminance(color):
    red, green, blue = _hexToRgb(color)
    channels = []
    for channel in (red, green, blue):
        normalized = channel / 255.0
        if normalized <= 0.03928:
            channels.append(normalized / 12.92)
        else:
            channels.append(((normalized + 0.055) / 1.055) ** 2.4)
    return (0.2126 * channels[0]) + (0.7152 * channels[1]) + (0.0722 * channels[2])


def getHintPalette():
    theme_name = getActiveTheme()
    light_app = _relativeLuminance(UI_COLORS.get("app_bg", "#000000")) >= 0.45
    if light_app:
        return {
            "background": "#101820",
            "foreground": "#fff8dc",
            "border": "#ffb000",
            "muted": UI_COLORS.get("accent", "#ffb000"),
            "theme": theme_name,
        }
    return {
        "background": "#ffd84d",
        "foreground": "#111111",
        "border": "#fff3a3",
        "muted": UI_COLORS.get("accent", "#111111"),
        "theme": theme_name,
    }


def getHintLabelStyle(scale=1.0):
    scale = clampMenuScale(scale)
    palette = getHintPalette()
    radius = max(2, int(round(3 * scale)))
    font_size = max(12, int(round(13 * scale)))
    padding_x = max(6, int(round(7 * scale)))
    padding_y = max(3, int(round(3 * scale)))
    return f"""
QLabel#vim-hint-label {{
    background-color: {palette['background']};
    color: {palette['foreground']};
    border: 2px solid {palette['border']};
    border-radius: {radius}px;
    padding: {padding_y}px {padding_x}px;
    font-size: {font_size}px;
    font-family: "Iosevka", "Consolas", monospace;
    font-weight: 900;
}}
"""


class VimHintOverlay(QWidget):
    activated = pyqtSignal(object)
    cancelled = pyqtSignal()

    def __init__(self, parent=None, scale_provider=None):
        super().__init__(parent)
        self._scale_provider = scale_provider
        self._targets = []
        self._labels = []
        self._pending = ""
        self._active = False
        self.setObjectName("vim-hint-overlay")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.hide()

    def isActive(self):
        return self._active

    def targets(self):
        return list(self._targets)

    def pendingText(self):
        return self._pending

    def labelGeometries(self):
        return [label.geometry() for label in self._labels]

    def targetForWidget(self, widget):
        for target in self._targets:
            if target.get("widget") is widget:
                return dict(target)
        return None

    def start(self, targets):
        self.cancel(emit_signal=False)
        parent = self.parentWidget()
        if parent is None:
            return False
        visible_targets = list(targets or [])
        if not visible_targets:
            return False
        codes = generateHintCodes(len(visible_targets))
        self.setGeometry(parent.rect())
        self._targets = []
        for index, target in enumerate(visible_targets):
            item = dict(target)
            item["code"] = codes[index]
            self._targets.append(item)
        self._pending = ""
        self._active = True
        self._rebuildLabels(self._targets)
        self.show()
        self.raise_()
        self.setFocus(Qt.OtherFocusReason)
        return True

    def cancel(self, emit_signal=True):
        was_active = self._active
        self._active = False
        self._pending = ""
        self._targets = []
        self._clearLabels()
        self.hide()
        if was_active and emit_signal:
            self.cancelled.emit()

    def handleKeyText(self, text, key=None):
        if not self._active:
            return False
        if key == Qt.Key_Escape:
            self.cancel()
            return True
        char = str(text or "").lower()
        if len(char) != 1 or char not in VIM_HINT_ALPHABET:
            self.cancel()
            return True
        self._pending += char
        matches = [target for target in self._targets if target["code"].startswith(self._pending)]
        if not matches:
            self.cancel()
            return True
        exact = [target for target in matches if target["code"] == self._pending]
        if exact:
            widget = exact[0].get("widget")
            self.cancel(emit_signal=False)
            self.activated.emit(widget)
            return True
        self._rebuildLabels(matches)
        return True

    def handleKeyEvent(self, event):
        return self.handleKeyText(event.text(), key=event.key())

    def keyPressEvent(self, event):
        if self.handleKeyEvent(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        self.cancel()
        event.accept()

    def wheelEvent(self, event):
        self.cancel()
        event.accept()

    def _clearLabels(self):
        for label in self._labels:
            label.hide()
            label.deleteLater()
        self._labels = []

    def _rebuildLabels(self, targets):
        self._clearLabels()
        scale = 1.0
        if self._scale_provider:
            try:
                scale = self._scale_provider()
            except Exception:
                scale = 1.0
        style = getHintLabelStyle(scale)
        for target in targets:
            rect = target.get("rect")
            code = str(target.get("code", ""))
            if not code or rect is None:
                continue
            remaining = code[len(self._pending):] if self._pending else code
            label = QLabel(remaining or code, self)
            label.setObjectName("vim-hint-label")
            label.setStyleSheet(style)
            label.adjustSize()
            x, y = self._labelPosition(rect, label)
            label.move(x, y)
            label.show()
            label.raise_()
            self._labels.append(label)

    def _labelPosition(self, rect, label):
        inset = 4
        if rect.width() <= label.width() + (inset * 2):
            x = rect.center().x() - (label.width() // 2)
        else:
            x = rect.left() + inset
        if rect.height() <= label.height() + (inset * 2):
            y = rect.center().y() - (label.height() // 2)
        else:
            y = rect.top() + inset
        x = max(2, min(int(x), max(2, self.width() - label.width() - 2)))
        y = max(2, min(int(y), max(2, self.height() - label.height() - 2)))
        return x, y
