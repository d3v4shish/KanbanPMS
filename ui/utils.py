import ctypes
import json
import logging
import os
import re

import markdown
from PyQt5 import sip
from PyQt5.QtCore import QByteArray, QMimeData, QSize, Qt, QUrl
from PyQt5.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QTextDocument
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QMessageBox, QVBoxLayout

from common.common import normalizeTaskData
from .const import (
    DEFAULT_CARD_FONT_SCALE,
    DEFAULT_MENU_SCALE,
    UI_COLORS,
    clampCardFontScale,
    getCardTypography,
    getTitleBarPalette,
    getMessageBoxStyle,
    isDarkColor,
)


def initName(widget, name, title=None):
    if not isinstance(name, str):
        name = str(name)
    widget.setObjectName(name)
    widget.name = name
    if title:
        widget.title = title


def initWindow(widget, name, title=None, window_title="", x=0, y=0, w=800, h=800):
    initName(widget, name, title)
    widget.setWindowTitle(window_title)
    widget.setGeometry(x, y, w, h)


def setWidgetName(obj, name=None):
    if not isinstance(name, str):
        name = str(name)
    obj.setObjectName(name)
    obj.name = name


def setWidgetTitle(obj, title):
    setWidgetName(obj, title)
    obj.title = title


def setTabWidth(obj, tab_width=4):
    font = obj.currentFont()
    fontmetric = QFontMetrics(font)
    obj.setTabStopWidth(tab_width * fontmetric.width(" "))


def setColorQTextEdit(obj, color=None):
    if color:
        obj.setStyleSheet("QTextEdit {" + " color: " + color + "; }")
    obj.color = color


def getIcon(icon):
    return QApplication.style().standardIcon(icon)


ASSET_DIR = os.path.join(os.path.dirname(__file__), "assets")
ICON_ASSET_DIR = os.path.join(ASSET_DIR, "icons", "material_outlined")
APPLICATION_ICON_DIR = os.path.join(ASSET_DIR, "app_icon")
APPLICATION_ICON_PNG = os.path.join(APPLICATION_ICON_DIR, "kanbanpms.png")
APPLICATION_ICON_ICO = os.path.join(APPLICATION_ICON_DIR, "kanbanpms.ico")
ICON_TEMPLATE_COLOR_TOKEN = "__COLOR__"
APP_ICON_FILES = {
    "add": "add.svg",
    "archive": "archive.svg",
    "chevron_right": "chevron_right.svg",
    "delete": "delete.svg",
    "done": "done.svg",
    "edit": "edit.svg",
    "expand_less": "expand_less.svg",
    "expand_more": "expand_more.svg",
    "menu": "menu.svg",
    "more_horiz": "more_horiz.svg",
    "move_down": "move_down.svg",
    "move_up": "move_up.svg",
    "refresh": "refresh.svg",
    "remove": "remove.svg",
    "save": "save.svg",
}
_APP_ICON_CACHE = {}
_APP_ICON_WARNED = set()
_ICON_LOG = logging.getLogger(__name__)


def _bucketIconSize(size):
    return max(12, int(round(float(size) / 2.0) * 2))


def _normalizeIconColor(color):
    qcolor = QColor(color or UI_COLORS.get("icon_primary", UI_COLORS["text_primary"]))
    if not qcolor.isValid():
        qcolor = QColor(UI_COLORS.get("icon_primary", UI_COLORS["text_primary"]))
    return qcolor.name(QColor.HexRgb)


def _getAppIconPath(name):
    filename = APP_ICON_FILES.get(str(name).strip())
    if not filename:
        return ""
    return os.path.join(ICON_ASSET_DIR, filename)


def _warnMissingIcon(name, reason):
    key = (name, reason)
    if key in _APP_ICON_WARNED:
        return
    _APP_ICON_WARNED.add(key)
    _ICON_LOG.warning("Icon '%s' fallback: %s", name, reason)


def _buildFallbackIcon(color, size):
    size = _bucketIconSize(size)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidth(max(1, int(round(size * 0.1))))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    inset = max(2, int(round(size * 0.18)))
    painter.drawRoundedRect(inset, inset, size - (inset * 2), size - (inset * 2), 3, 3)
    painter.drawLine(inset + 2, inset + 2, size - inset - 2, size - inset - 2)
    painter.drawLine(size - inset - 2, inset + 2, inset + 2, size - inset - 2)
    painter.end()
    return QIcon(pixmap)


def _renderAppIcon(name, color, size):
    icon_name = str(name).strip()
    tint = _normalizeIconColor(color)
    bucket = _bucketIconSize(size)
    cache_key = (icon_name, tint, bucket)
    cached = _APP_ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached

    path = _getAppIconPath(icon_name)
    if not path:
        _warnMissingIcon(icon_name, "unmapped icon name")
        icon = _buildFallbackIcon(tint, bucket)
        _APP_ICON_CACHE[cache_key] = icon
        return icon
    if not os.path.exists(path):
        _warnMissingIcon(icon_name, f"missing asset: {path}")
        icon = _buildFallbackIcon(tint, bucket)
        _APP_ICON_CACHE[cache_key] = icon
        return icon

    try:
        with open(path, "r", encoding="utf-8") as handle:
            svg_markup = handle.read().replace(ICON_TEMPLATE_COLOR_TOKEN, tint)
        renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
        if not renderer.isValid():
            raise ValueError("invalid SVG renderer state")
        pixmap = QPixmap(bucket, bucket)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter)
        painter.end()
        icon = QIcon(pixmap)
    except Exception as exc:
        _warnMissingIcon(icon_name, str(exc))
        icon = _buildFallbackIcon(tint, bucket)

    _APP_ICON_CACHE[cache_key] = icon
    return icon


def getAppIcon(name: str, color: str | None = None) -> QIcon:
    return _renderAppIcon(name, color, 24)


def getApplicationIconPath(prefer_ico: bool = False) -> str:
    candidates = (
        (APPLICATION_ICON_ICO, APPLICATION_ICON_PNG)
        if prefer_ico
        else (APPLICATION_ICON_PNG, APPLICATION_ICON_ICO)
    )
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return ""


def getApplicationIcon() -> QIcon:
    path = getApplicationIconPath()
    if path:
        icon = QIcon(path)
        if not icon.isNull():
            return icon
    return getAppIcon("menu", color=getTitleBarPalette()["dot"])


def _hexToColorRef(color):
    qcolor = QColor(color or "#000000")
    if not qcolor.isValid():
        qcolor = QColor("#000000")
    return (qcolor.blue() << 16) | (qcolor.green() << 8) | qcolor.red()


def _setDwmWindowAttribute(hwnd, attribute, value, value_type):
    try:
        dwmapi = ctypes.windll.dwmapi
    except Exception:
        return False
    typed_value = value_type(value)
    try:
        result = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(attribute),
            ctypes.byref(typed_value),
            ctypes.sizeof(typed_value),
        )
    except Exception:
        return False
    return result == 0


def applyNativeWindowTheme(widget):
    if os.name != "nt" or widget is None:
        return False
    try:
        hwnd = int(widget.winId())
    except Exception:
        return False
    palette = getTitleBarPalette()
    caption_color = palette["background"]
    text_color = palette["brand_text"]
    border_color = palette["border"]
    dark_caption = 1 if isDarkColor(caption_color) else 0
    updated = False
    updated = _setDwmWindowAttribute(hwnd, 20, dark_caption, ctypes.c_int) or updated
    updated = _setDwmWindowAttribute(hwnd, 34, _hexToColorRef(border_color), ctypes.c_uint) or updated
    updated = _setDwmWindowAttribute(hwnd, 35, _hexToColorRef(caption_color), ctypes.c_uint) or updated
    updated = _setDwmWindowAttribute(hwnd, 36, _hexToColorRef(text_color), ctypes.c_uint) or updated
    return updated


def applyIcon(button, name: str, size: int, color: str | None = None) -> None:
    bucket = _bucketIconSize(size)
    tint = _normalizeIconColor(color)
    button.setProperty("appIconName", str(name).strip())
    button.setProperty("appIconColor", tint)
    button.setProperty("appIconSize", bucket)
    button.setIcon(_renderAppIcon(name, tint, bucket))
    button.setIconSize(QSize(bucket, bucket))


_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_LIST_ITEM_RE = re.compile(r"^(?P<indent>[ \t]{4,})(?P<marker>([-*+])|(\d+\.))(?P<space>\s+)(?P<body>.*)$")
_HTML_IMG_SRC_RE = re.compile(r'(?P<prefix><img\b[^>]*\bsrc=)(?P<quote>["\'])(?P<src>[^"\']+)(?P=quote)', re.IGNORECASE)
_MARKDOWN_HINT_RE = re.compile(
    r"(^|\n)\s{0,3}(?:#{1,6}\s|>\s|[-*+]\s|\d+\.\s|```|~~~)|!\[[^\]]*\]\(|\[[^\]]+\]\([^)]+\)|[`*_~]|<[^>\n]+>",
    re.MULTILINE,
)


def _leadingIndentWidth(value):
    width = 0
    for char in str(value or ""):
        if char == " ":
            width += 1
        elif char == "\t":
            width += 4
        else:
            break
    return width


def _normalizeMarkdownListIndentation(markdown_text):
    """
    Prevent accidental code blocks when list items are indented with 4+ spaces.
    Keeps fenced code blocks untouched.
    """
    lines = str(markdown_text or "").splitlines()
    normalized = []
    in_fence = False
    for line in lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            normalized.append(line)
            continue
        if in_fence:
            normalized.append(line)
            continue
        match = _LIST_ITEM_RE.match(line)
        if match:
            normalized.append(f"{match.group('marker')}{match.group('space')}{match.group('body')}")
            continue
        stripped = line.lstrip(" \t")
        if stripped:
            ordered_or_bullet = re.match(r"^(?:[-*+]|\d+\.)\s+", stripped)
            if ordered_or_bullet and _leadingIndentWidth(line) >= 4:
                normalized.append(stripped)
                continue
        normalized.append(line)
    return "\n".join(normalized)


def _resolveMarkdownImageSources(html, base_path=None):
    if not base_path:
        return html
    base_dir = os.path.abspath(str(base_path))

    def _replace(match):
        src = str(match.group("src") or "").strip()
        if not src or re.match(r"^(?:https?|data|file):", src, re.IGNORECASE):
            return match.group(0)
        resolved = os.path.abspath(os.path.join(base_dir, src.replace("/", os.sep)))
        file_url = QUrl.fromLocalFile(resolved).toString()
        return f"{match.group('prefix')}{match.group('quote')}{file_url}{match.group('quote')}"

    return _HTML_IMG_SRC_RE.sub(_replace, html)


def textNeedsMarkdownRender(text):
    value = str(text or "")
    if not value:
        return False
    return bool(_MARKDOWN_HINT_RE.search(value))


def renderMarkdownHtml(markdown_text, base_path=None):
    source = _normalizeMarkdownListIndentation(markdown_text)
    html = markdown.markdown(source, extensions=["sane_lists"])
    return _resolveMarkdownImageSources(html, base_path=base_path)


def renderMarkdownDocumentFromHtml(html, css, card_font_scale=DEFAULT_CARD_FONT_SCALE, base_path=None):
    doc = QTextDocument()
    card_scale = clampCardFontScale(card_font_scale)
    theme_css = f"""
html, body {{
    background: transparent !important;
    color: {UI_COLORS['card_text']} !important;
}}
p, li, div, span, ul, ol {{
    background: transparent !important;
    color: {UI_COLORS['card_text']} !important;
}}
ul, ol {{
    margin-top: 4px !important;
    margin-bottom: 4px !important;
    margin-left: 0 !important;
    padding-left: 18px !important;
}}
li {{
    margin: 2px 0 !important;
}}
a {{
    color: {UI_COLORS['accent']} !important;
}}
h1, h2, h3, h4, h5, h6, strong, b {{
    background: transparent !important;
    color: {UI_COLORS['text_primary'] if UI_COLORS['card_bg'] == UI_COLORS['app_bg'] else UI_COLORS['card_text']} !important;
    font-weight: 700 !important;
}}
blockquote {{
    color: {UI_COLORS['text_secondary']} !important;
    border-left: 3px solid {UI_COLORS['border_strong']} !important;
    margin-left: 0;
    padding-left: 10px;
    background: transparent !important;
}}
code, pre {{
    color: {UI_COLORS['text_primary']} !important;
    background: {UI_COLORS['chip_bg']} !important;
}}
img {{
    max-width: 100%;
    height: auto;
    display: block;
    margin-top: 6px;
    margin-bottom: 6px;
}}
"""
    if abs(card_scale - DEFAULT_CARD_FONT_SCALE) > 0.001:
        typography = getCardTypography(card_scale)
        theme_css += f"""
html, body, p, li, div, span, ul, ol {{
    font-size: {typography['body_font']}px !important;
    line-height: {typography['body_line']}px !important;
}}
h1 {{ font-size: {max(typography['body_font'] + 5, 18)}px !important; }}
h2 {{ font-size: {max(typography['body_font'] + 3, 16)}px !important; }}
h3 {{ font-size: {max(typography['body_font'] + 2, 15)}px !important; }}
h4, h5, h6 {{ font-size: {max(typography['body_font'] + 1, 14)}px !important; }}
code, pre {{
    font-size: {max(typography['body_font'] - 1, 11)}px !important;
}}
"""
    doc.setDefaultStyleSheet(f"{css}\n{theme_css}")
    if base_path:
        doc.setBaseUrl(QUrl.fromLocalFile(os.path.abspath(base_path) + os.sep))
    doc.setHtml(str(html or ""))
    return doc


def renderMarkdown(markdown_text, css, card_font_scale=DEFAULT_CARD_FONT_SCALE, base_path=None):
    html = renderMarkdownHtml(markdown_text, base_path=base_path)
    return renderMarkdownDocumentFromHtml(
        html,
        css,
        card_font_scale=card_font_scale,
        base_path=base_path,
    )


def applyMessageBoxTheme(dialog, scale=DEFAULT_MENU_SCALE):
    resolved_scale = scale
    if dialog is not None and scale == DEFAULT_MENU_SCALE:
        current = dialog.parentWidget() or QApplication.activeWindow()
        while current is not None:
            app = getattr(current, "app", None)
            if app is not None and hasattr(app, "getMenuScale"):
                resolved_scale = app.getMenuScale()
                break
            current = current.parentWidget()
    dialog.setStyleSheet(getMessageBoxStyle(resolved_scale))
    return dialog


def confirmBox(title, text, parent=None):
    dialog = QMessageBox(parent or QApplication.activeWindow())
    dialog.setIcon(QMessageBox.Critical)
    dialog.setWindowTitle(title)
    dialog.setText(text)
    dialog.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
    dialog.setDefaultButton(QMessageBox.Cancel)
    applyMessageBoxTheme(dialog)
    ret = dialog.exec_()
    if ret == QMessageBox.Ok:
        return True
    return False


def errorBox(title, text, parent=None):
    dialog = QMessageBox(parent or QApplication.activeWindow())
    dialog.setIcon(QMessageBox.Warning)
    dialog.setWindowTitle(title)
    dialog.setText(text)
    dialog.setStandardButtons(QMessageBox.Ok)
    applyMessageBoxTheme(dialog)
    dialog.exec_()


def clearLayout(layout):
    if layout is not None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                sip.delete(widget)
            else:
                clearLayout(item.layout())
        sip.delete(layout)


def setNextWidgetInQStackedWidget(stacked_widget):
    parent = stacked_widget
    next_index = (parent.currentIndex() + 1) % parent.count()
    parent.setCurrentIndex(next_index)


def getWidgetFromLayout(layout):
    return [layout.itemAt(i).widget() for i in range(layout.count())]


def vBoxTop(no_margin=False, spacing=None, l=0, r=0, t=0, b=0):
    layout = QVBoxLayout()
    layout.setAlignment(Qt.AlignTop)
    if no_margin:
        layout.setContentsMargins(l, t, r, b)
    if spacing:
        layout.setSpacing(spacing)
    return layout


def hBoxLeft(no_margin=True, spacing=None, l=0, r=0, t=0, b=0):
    layout = QHBoxLayout()
    layout.setAlignment(Qt.AlignLeft)
    if no_margin:
        layout.setContentsMargins(l, t, r, b)
    if spacing:
        layout.setSpacing(spacing)
    return layout


def mimeDataFromDraggableTask(obj):
    mime_data = QMimeData()
    payload = {
        "column_title": obj.parent().title,
        "task": normalizeTaskData(obj.getData()),
    }
    mime_data.setText(json.dumps(payload, ensure_ascii=False))
    return mime_data


def getTitleNTextFromMimeDataFromDraggableTask(event):
    raw_text = event.mimeData().text()
    try:
        payload = json.loads(raw_text)
        return payload.get("column_title", ""), normalizeTaskData(payload.get("task", ""))
    except Exception:
        title = raw_text.split("|")[0]
        text = "".join(raw_text.split("|")[1:])
        return title, normalizeTaskData(text)


def getScreenWidth():
    return QApplication.primaryScreen().size().width()


def getRandomNumberAsString():
    getRandomNumberAsString.counter += 1
    return getRandomNumberAsString.counter


getRandomNumberAsString.counter = 0
