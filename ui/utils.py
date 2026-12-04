from functools import lru_cache
import ctypes
import json
import logging
import os
import re

import markdown
from PyQt5 import sip
from PyQt5.QtCore import QByteArray, QMimeData, QRectF, QSize, Qt, QUrl
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QTextCharFormat, QTextCursor, QTextListFormat, QTextDocument, QTextFormat,
)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QMessageBox, QTextEdit, QVBoxLayout

from common.common import normalizeTaskData
from .markdown_outline import prepareMarkdownSource, tagChecklistSource
from .const import (
    CLASSIC_UI_FONTS,
    DEFAULT_CARD_FONT_SCALE,
    DEFAULT_MENU_SCALE,
    UI_COLORS,
    _mix_hex_colors,
    clampCardFontScale,
    getActiveStylePreset,
    getActiveTheme,
    getCardTypography,
    getTitleBarPalette,
    getMessageBoxStyle,
    isDarkColor,
    isClassicGtk,
)


def surfaceShadowColor(backdrop):
    """Return an opaque shadow color blended against the actual backdrop."""
    base = QColor(backdrop)
    strength = 0.48 if isDarkColor(backdrop) else 0.26
    return QColor(
        round(base.red() * (1 - strength)),
        round(base.green() * (1 - strength)),
        round(base.blue() * (1 - strength)),
    )


def paintBottomShadow(widget, backdrop, depth=3, *, bento_radius=None):
    """Paint the shadow in the bottom gutter, using the card radius in Bento."""
    bento = bento_radius is not None and getActiveStylePreset() == "bento"
    if not (isClassicGtk() or bento) or widget.height() <= depth:
        return
    top = widget.height() - depth
    gradient = QLinearGradient(0, top, 0, widget.height())
    shadow = surfaceShadowColor(backdrop)
    if bento:
        shadow = QColor(backdrop).darker(132 if isDarkColor(backdrop) else 119)
    gradient.setColorAt(0, shadow)
    gradient.setColorAt(1, QColor(backdrop))
    painter = QPainter(widget)
    if bento and bento_radius:
        outline = QPainterPath()
        outline.addRoundedRect(QRectF(widget.rect()), bento_radius, bento_radius)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(0, top, widget.width(), depth)
        painter.fillPath(outline, gradient)
    else:
        painter.fillRect(0, top, widget.width(), depth, gradient)
    painter.end()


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
_HTML_IMG_SRC_RE = re.compile(r'(?P<prefix><img\b[^>]*\bsrc=)(?P<quote>["\'])(?P<src>[^"\']+)(?P=quote)', re.IGNORECASE)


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
    parent_list_indent = None
    for line in lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            parent_list_indent = None
            normalized.append(line)
            continue
        if in_fence:
            normalized.append(line)
            continue
        stripped = line.lstrip(" \t")
        indent = _leadingIndentWidth(line[:len(line) - len(stripped)])
        marker = re.match(r"^(?:[-*+]|\d+\.)\s+", stripped)
        if marker:
            if indent < 4:
                parent_list_indent = indent
            elif parent_list_indent is None or indent - parent_list_indent < 4:
                # Retain the legacy treatment of orphaned indented list items.
                line = stripped
                parent_list_indent = 0
        elif stripped and (parent_list_indent is None or indent <= parent_list_indent):
            parent_list_indent = None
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


def renderMarkdownHtml(markdown_text, base_path=None):
    source = _normalizeMarkdownListIndentation(prepareMarkdownSource(markdown_text or "", display=True))
    html = markdown.markdown(source, extensions=["sane_lists", "fenced_code", "tables"])
    html = re.sub(
        r"(<li>(?:\s*<p>)?)\[([ xX])\][ \t]+",
        lambda match: match[1] + ("☐ " if match[2] == " " else "☑ "),
        html,
    )
    return _resolveMarkdownImageSources(html, base_path=base_path)


_LEADING_CARD_BLOCK = re.compile(r"^\s*<(h[1-6]|p)>(.*?)</\1>", re.DOTALL)


def _styleLeadingCardBlock(html):
    """Return the HTML and whether its leading paragraph or heading is a title."""
    match = _LEADING_CARD_BLOCK.match(html)
    if not match:
        return html, False
    tag, content = match.groups()
    if not re.sub(r"<[^>]*>", "", content).strip() or re.search(r"<(?:img|br)\b", content):
        return html, False
    if tag == "p" and "\n" in content:
        return html, False
    remainder = html[match.end():]
    classes = "card-title card-title-with-notes" if remainder.strip() else "card-title"
    return f'<{tag} class="{classes}">{content}</{tag}>' + remainder, True


@lru_cache(maxsize=256)
def _contrastRatio(first, second):
    def luminance(value):
        rgb = QColor(value).getRgbF()[:3]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _cardMarkdownColors():
    """Resolve legible accents on the regular, archived, and preview surfaces."""
    card = UI_COLORS["card_bg"]
    dark = isDarkColor(card)
    warm = getActiveTheme() == "terracotta"
    surfaces = (card, UI_COLORS["surface_alt_bg"], _mix_hex_colors(card, UI_COLORS["accent_soft"], 0.18))
    neutral = "#f2f2f2" if dark else "#30251e"

    def readable(color, backgrounds=surfaces):
        return color if all(_contrastRatio(color, background) >= 4.5 for background in backgrounds) else neutral

    lead = "#efbdab" if getActiveTheme() == "black" else "#b8ccea" if dark else "#82513d" if warm else "#3c5477"
    ink = readable(UI_COLORS["card_text"])
    return {
        "title": ink,
        "body": readable(_mix_hex_colors(ink, card, 0.08)),
        "heading": readable(lead),
        "quote": readable(_mix_hex_colors(lead, ink, 0.35)),
        "link": readable("#afd0f7" if dark else "#285e83"),
        "complete": readable(UI_COLORS["success"]),
        "code_bg": UI_COLORS["chip_bg"],
        "code": readable(_mix_hex_colors(lead, ink, 0.35), (UI_COLORS["chip_bg"],)),
    }


MARKDOWN_CALLOUT = re.compile(r"^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\](?:[ \t]+|$)", re.IGNORECASE)


def markdownAccent(kind):
    """Return readable ink and a soft tint for a Markdown structural role."""
    card = UI_COLORS["card_bg"]
    dark = isDarkColor(card)
    light_ink = ("#285e83", "#80501b", "#386243", "#27625c", "#675082", "#624380")
    dark_ink = ("#a9c8ff", "#edbc72", "#b0d584", "#80d7c8", "#d5b6ec", "#c5aef8")
    role = int(kind) - 1 if isinstance(kind, int) else {
        "NOTE": 0, "WARNING": 1, "TIP": 2, "IMPORTANT": 4, "CAUTION": 1, "code": 0, "table": 0,
    }[kind]
    ink = (dark_ink if dark else light_ink)[min(role, 5)]
    tint = _mix_hex_colors(card, ink, 0.12 if dark else 0.09)
    return QColor(ink), QColor(tint)


def _markdownBlockSelection(block, kind, *, full_width=True):
    """Create paint-only formatting so editor styling cannot modify saved Markdown."""
    ink, tint = markdownAccent(kind)
    selection = QTextEdit.ExtraSelection()
    selection.cursor = QTextCursor(block)
    if not full_width:
        selection.cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
    selection.format.setProperty(QTextFormat.FullWidthSelection, full_width)
    selection.format.setBackground(tint)
    if kind != "code":
        selection.format.setForeground(ink)
    return selection


def markdownHeadingMargins(font_size, *, first=False):
    """Use the same section rhythm in the editable and rendered documents."""
    scale = font_size / 16
    return (0 if first else round(8 * scale), round(5 * scale))


def markdownChecklistTextFormat(size):
    """Style checklist text independently of markers, links, and emphasis."""
    fmt = QTextCharFormat()
    fmt.setFontFamilies(["DejaVu Sans Mono", "Consolas", "monospace"])
    fmt.setFontFixedPitch(True)
    fmt.setProperty(QTextFormat.FontPixelSize, size)
    return fmt


def markdownHeadingIndent(level, font_size):
    """Reserve space for the checkbox and arrow before each heading."""
    scale = font_size / 15
    return round(max(34, 32 * scale) + min(30, (level - 1) * 6) * scale) if level else 0


def paintMarkdownSectionBodies(widget, region):
    """Fill wrapped lines and paragraph spacing behind the Qt document text."""
    blocks = getattr(widget, "outline_bodies", {})
    if not blocks:
        return
    doc = widget.document()
    painter = QPainter(widget.viewport())
    left = doc.documentMargin() - widget.horizontalScrollBar().value()
    width = widget.viewport().width() - 2 * doc.documentMargin()
    for position, tint in blocks.items():
        block = doc.findBlock(position)
        if not block.isValid() or not block.layout().lineCount():
            continue
        caret = widget.cursorRect(QTextCursor(block))
        top = caret.top() - block.layout().lineAt(0).y()
        height = block.layout().boundingRect().height()
        next_block = block.next()
        if next_block.isValid():
            end = widget.cursorRect(QTextCursor(next_block)).top()
            height = max(height, end - top)
        rect = QRectF(left, top, width, height)
        if rect.intersects(QRectF(region)):
            painter.fillRect(rect, QColor(tint))
    painter.end()


def paintMarkdownHeadingArrows(widget, region):
    arrows = getattr(widget, "outline_arrows", {})
    doc = widget.document()
    dashes = getattr(doc, "card_dash_positions", ())
    if not arrows and not dashes:
        return
    prefixes = getattr(doc, "card_heading_prefix_widths", {})
    marker_font = getattr(doc, "card_marker_font", widget.font())
    painter = QPainter(widget.viewport())
    for position, ink in arrows.items():
        block = doc.findBlock(position)
        if not block.isValid():
            continue
        caret = widget.cursorRect(QTextCursor(block))
        is_source = getattr(widget, "outline_source", False)
        prefix_width = prefixes.get(position, 0)
        marker_edge = caret.left() - prefix_width
        x = max(0, marker_edge - (11 if is_source else 13))
        if not is_source:
            # Qt starts full-width selections at the block indent. Fill its
            # empty gutter so the band begins at the same edge for every level.
            left = doc.documentMargin() - widget.horizontalScrollBar().value()
            tint = widget.outline_tints.get(position)
            if tint and caret.left() > left:
                layout = block.layout()
                height = layout.boundingRect().height()
                painter.fillRect(QRectF(left, caret.top(), caret.left() - left, height), QColor(tint))
        rect = QRectF(x, caret.top(), 10, caret.height())
        if rect.intersects(QRectF(region)):
            painter.setPen(ink)
            painter.drawText(rect, Qt.AlignCenter, "›")
        if prefix_width:
            painter.setFont(marker_font)
            painter.setPen(ink)
            painter.drawText(QRectF(marker_edge, caret.top(), prefix_width, caret.height()),
                             Qt.AlignLeft | Qt.AlignVCenter, "#" * block.blockFormat().headingLevel())
    painter.setFont(marker_font)
    painter.setPen(QColor(_cardMarkdownColors()["body"]))
    for position in dashes:
        block = doc.findBlock(position)
        if not block.isValid():
            continue
        caret = widget.cursorRect(QTextCursor(block))
        rect = QRectF(caret.left() - 13, caret.top(), 10, caret.height())
        if rect.intersects(QRectF(region)):
            painter.drawText(rect, Qt.AlignCenter, "-")
    painter.end()


def applyMarkdownBands(widget, *, editor=False, source=False, heading_size=15):
    """Apply paint-only bands and cache editor quote rails while the text changes."""
    selections = []
    rails = {}
    fence = None
    section = None
    arrows = {}
    tints = {}
    bodies = {}
    widget.outline_source = source
    block = widget.document().firstBlock()
    while block.isValid():
        fmt = block.blockFormat()
        text = block.text()
        heading = fmt.headingLevel()
        kind = None
        full_width = True
        cursor = QTextCursor(block)
        table = cursor.currentTable()
        if source:
            delimiter = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", text)
            marker = re.match(r"^ {0,3}(#{1,6})(?:\s|$)", text)
            if delimiter:
                if fence is None:
                    fence = delimiter[1]
                elif delimiter[1].startswith(fence) and not delimiter[2].strip():
                    fence = None
                kind = "code"
            elif fence:
                kind = "code"
            elif marker:
                heading = kind = len(marker[1])
            elif text.strip() and not text.startswith((" ", ">", "-", "+", "*")):
                underline = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", block.next().text())
                if underline:
                    heading = kind = 1 if underline[1][0] == "=" else 2
            if kind is None and "|" in text and re.fullmatch(r"[ :|\t-]+", block.next().text()) and "---" in block.next().text():
                kind = "table"
            elif kind is None and text.startswith(">"):
                callout = MARKDOWN_CALLOUT.match(text[1:].lstrip())
                if callout:
                    kind = callout[1].upper()
        else:
            if editor and table is not None and table.cellAt(block.position()).row() == 0 and text:
                kind, full_width = "table", False
            elif heading:
                kind = heading
            elif fmt.hasProperty(QTextFormat.BlockCodeFence) or fmt.nonBreakableLines():
                kind = "code"
            elif editor and fmt.intProperty(QTextFormat.BlockQuoteLevel):
                callout = MARKDOWN_CALLOUT.match(text)
                kind = callout[1].upper() if callout else None
                rails[block.position()] = markdownAccent(kind or "NOTE")[0]
                if kind:
                    selection = _markdownBlockSelection(block, kind, full_width=False)
                    selection.cursor.setPosition(block.position() + len(callout[0].rstrip()), QTextCursor.KeepAnchor)
                    selection.format.setFontWeight(QFont.DemiBold)
                    selections.append(selection)
                    kind = None
        if heading and not fmt.intProperty(QTextFormat.BlockQuoteLevel):
            section = heading
            ink, tint = markdownAccent(heading)
            arrows[block.position()] = ink
            tints[block.position()] = tint.name()
        if kind is None and section and table is None:
            ink, _ = markdownAccent(section)
            body_tint = _mix_hex_colors(UI_COLORS["card_bg"], ink.name(), 0.045)
            tints[block.position()] = body_tint
            bodies[block.position()] = body_tint
        if kind is not None:
            selections.append(_markdownBlockSelection(block, kind, full_width=full_width))
            if full_width and kind != "code" and (editor or source):
                ink, _ = markdownAccent(kind)
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(block)
                selection.cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                selection.format.setForeground(ink)
                if heading:
                    selection.format.setProperty(QTextFormat.FontPixelSize, heading_size)
                    selection.format.setProperty(QTextFormat.FontSizeAdjustment, 0)
                    selection.format.setFontWeight(QFont.DemiBold)
                selections.append(selection)
        block = block.next()
    widget.outline_arrows = arrows
    widget.outline_tints = tints
    widget.outline_bodies = bodies
    widget.markdown_editor_rails = rails
    widget.setExtraSelections(selections)


def paintMarkdownQuoteRails(widget, region, rails, fallback):
    """Paint quote rules beside wrapped QTextDocument blocks in viewport coordinates."""
    if not rails:
        return
    doc = widget.document()
    painter = QPainter(widget.viewport())
    for position, color in rails.items():
        block = doc.findBlock(position)
        layout = block.layout()
        if layout.lineCount() == 0:
            continue
        caret = widget.cursorRect(QTextCursor(block))
        top = caret.top() - layout.lineAt(0).y()
        height = layout.boundingRect().height()
        rule = QRectF(caret.left() - 8, top + 2, 2, max(1, height - 4))
        if rule.intersects(QRectF(region)):
            painter.fillRect(rule, color or fallback)
    painter.end()


def _formatCardMarkdownBlocks(doc, has_title, typography, colors, checklist_token=None):
    """Refine imported Qt blocks and record quote positions for the viewer."""
    cursor = QTextCursor(doc)
    block = doc.firstBlock()
    quote_positions = []
    quote_colors = {}
    doc.checklist_offsets = {}
    doc.card_heading_prefix_widths = {}
    doc.card_dash_positions = []
    marker_font = QFont(CLASSIC_UI_FONTS.split(",")[0].strip('"'))
    heading_size = typography["markdown_heading_font"]
    marker_font.setPixelSize(heading_size)
    marker_font.setWeight(QFont.DemiBold)
    doc.card_marker_font = marker_font
    marker_metrics = QFontMetrics(marker_font)
    task_indent = 0
    changed = False
    while block.isValid():
        block_format = block.blockFormat()
        level = block_format.headingLevel()
        title = has_title and block.blockNumber() == 0
        quote_level = block_format.intProperty(QTextFormat.BlockQuoteLevel)
        token = checklist_token.match(block.text()) if checklist_token and block.text().startswith(("☐ ", "☑ ")) else None
        if token:
            cursor.setPosition(block.position() + 2)
            cursor.setPosition(block.position() + token.end(), QTextCursor.KeepAnchor)
            cursor.removeSelectedText()
            if not quote_level:
                doc.checklist_offsets[block.position()] = int(token[1])
            changed = True
        if level:
            cursor.setPosition(block.position())
            prefix_width = marker_metrics.horizontalAdvance("#" * level) + 4
            doc.card_heading_prefix_widths[block.position()] = prefix_width
            indent = markdownHeadingIndent(level, heading_size)
            if not quote_level:
                # Place direct tasks one step inside their heading's checkbox.
                task_indent = indent - markdownHeadingIndent(1, heading_size) + heading_size
            top, bottom = markdownHeadingMargins(heading_size, first=block.blockNumber() == 0)
            block_format.setTopMargin(top)
            block_format.setBottomMargin(bottom)
            block_format.setLeftMargin(block_format.leftMargin() + indent + prefix_width)
            cursor.setBlockFormat(block_format)
        if quote_level:
            quote_positions.append(block.position())
            quote_colors[block.position()] = None
            cursor.setPosition(block.position())
            callout = MARKDOWN_CALLOUT.match(block.text())
            if callout:
                kind = callout[1].upper()
                color, _ = markdownAccent(kind)
                cursor.setPosition(block.position() + len(callout[0]), QTextCursor.KeepAnchor)
                label = cursor.charFormat()
                label.setFontWeight(QFont.DemiBold)
                label.setForeground(color)
                cursor.insertText(kind.title(), label)
                if cursor.position() < block.position() + block.length() - 1:
                    cursor.insertText("\u2028")
                quote_colors[block.position()] = color
            block_format.setLeftMargin(block_format.leftMargin() + 11 * quote_level)
            cursor.setBlockFormat(block_format)
            changed = True
        if title or level:
            size = heading_size if level else typography["title_font"]
            ranges = []
            for fragment_iter in _blockFragments(block):
                style = fragment_iter.charFormat()
                if not style.isImageFormat():
                    style.clearProperty(QTextFormat.FontSizeAdjustment)
                    style.setProperty(QTextFormat.FontPixelSize, size)
                    style.setFontWeight(QFont.DemiBold)
                    if not (style.isAnchor() or style.fontFixedPitch()):
                        style.setForeground(markdownAccent(level)[0] if level else QColor(colors["title"]))
                    ranges.append((fragment_iter.position(), fragment_iter.length(), style))
            for position, length, style in ranges:
                cursor.setPosition(position)
                cursor.setPosition(position + length, QTextCursor.KeepAnchor)
                cursor.setCharFormat(style)
                changed = True
        items = block.textList()
        checklist = block.text().startswith(("☑ ", "☐ "))
        if items is not None:
            style = items.format()
            if style.style() in (QTextListFormat.ListDisc, QTextListFormat.ListCircle, QTextListFormat.ListSquare):
                cursor.setPosition(block.position())
                items.remove(block)
                layout = cursor.blockFormat()
                layout.setIndent(max(1, style.indent()))
                if checklist:
                    body_font = QFont(marker_font)
                    body_font.setWeight(QFont.Normal)
                    body_font.setPixelSize(typography["viewer_body_font"])
                    prefix_width = QFontMetrics(body_font).horizontalAdvance(block.text()[:2])
                    layout.setTextIndent(-prefix_width)
                else:
                    doc.card_dash_positions.append(block.position())
                cursor.setBlockFormat(layout)
                changed = True
        if items is not None and checklist:
            if token and not quote_level and task_indent:
                cursor.setPosition(block.position())
                layout = cursor.blockFormat()
                layout.setLeftMargin(layout.leftMargin() + task_indent)
                cursor.setBlockFormat(layout)
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + 1, QTextCursor.KeepAnchor)
            marker_style = cursor.charFormat()
            marker_style.setForeground(QColor(colors["complete" if block.text().startswith("☑") else "quote"]))
            cursor.setCharFormat(marker_style)
            if not quote_level and block.length() > 3:
                cursor.setPosition(block.position() + 2)
                cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                cursor.mergeCharFormat(markdownChecklistTextFormat(typography["checklist_font"]))
            changed = True
        block = block.next()
    doc.card_quote_positions = tuple(quote_positions)
    doc.card_quote_color = QColor(colors["heading"])
    doc.card_callout_colors = quote_colors
    if changed:
        doc.clearUndoRedoStacks()


def _blockFragments(block):
    fragments = block.begin()
    while not fragments.atEnd():
        fragment = fragments.fragment()
        if fragment.isValid():
            yield fragment
        fragments += 1


def renderMarkdownDocumentFromHtml(html, css, card_font_scale=DEFAULT_CARD_FONT_SCALE, base_path=None, markdown_source=None):
    doc = QTextDocument()
    typography = getCardTypography(clampCardFontScale(card_font_scale))
    colors = _cardMarkdownColors()
    table_ink, table_tint = (color.name() for color in markdownAccent("table"))
    theme_css = f"""
html, body, p, li, div, span, ul, ol, a, em, i, strong, b, s, blockquote,
h1, h2, h3, h4, h5, h6, th, td {{
    font-family: {CLASSIC_UI_FONTS};
    font-size: {typography['viewer_body_font']}px;
    line-height: {typography['body_line']}px;
    color: {colors['body']};
    background: transparent;
}}
p {{ margin: 0 0 6px; }}
strong, b {{ font-weight: 700; }}
th {{ color: {table_ink}; background-color: {table_tint}; text-align: left; }}
table {{ border-color: {UI_COLORS['border']}; }}
.card-code-language {{ color: {table_ink}; font-weight: 700; }}
ul, ol {{ margin: 2px 0 3px; padding-left: 18px; }}
li {{ margin: 0; }}
.card-title {{ margin: 0 0 2px; }}
.card-title-with-notes {{ margin-bottom: 5px; }}
a {{ color: {colors['link']}; text-decoration: underline; }}
blockquote, blockquote p {{ color: {colors['quote']}; margin: 3px 0; }}
code, pre {{
    color: {colors['code']};
    background-color: {colors['code_bg']};
    font-family: "DejaVu Sans Mono", Consolas, monospace;
    font-size: {max(11, typography['viewer_body_font'] - 1)}px;
}}
img {{
    max-width: 100%;
    height: auto;
    display: block;
    margin-top: 6px;
    margin-bottom: 6px;
}}
"""
    doc.setDocumentMargin(1)
    doc.setIndentWidth(typography["viewer_body_font"] + 5)
    checklist_token = None
    if markdown_source and re.search(r"\[[ xX]\]", markdown_source):
        tagged, prefix = tagChecklistSource(markdown_source)
        if tagged != markdown_source:
            html = renderMarkdownHtml(tagged, base_path)
            marker = rf"{prefix}(\d+)END"
            # Preserve the temporary offsets only on parsed Markdown checklist items.
            html = re.sub(rf"(<li>(?:\s*<p>)?[☐☑] )({marker})", r"\1KANBANACTIVE\2", html)
            html = re.sub(rf"(?<!KANBANACTIVE) {marker}", "", html)
            checklist_token = re.compile(rf"^[☐☑] KANBANACTIVE{marker}[ ]?")
    html, has_title = _styleLeadingCardBlock(str(html or ""))
    doc.setDefaultStyleSheet(f"{css}\n{theme_css}")
    if base_path:
        doc.setBaseUrl(QUrl.fromLocalFile(os.path.abspath(base_path) + os.sep))
    html = re.sub(
        r'<pre><code class="language-([a-zA-Z0-9_.+-]+)">',
        r'<p class="card-code-language">\1</p><pre><code class="language-\1">',
        html,
    )
    html = html.replace("\n</code></pre>", "</code></pre>")
    html = re.sub(r"<table>", '<table border="1" cellspacing="0" cellpadding="4">', html)
    doc.setHtml(html)
    _formatCardMarkdownBlocks(doc, has_title, typography, colors, checklist_token)
    return doc


def renderMarkdown(markdown_text, css, card_font_scale=DEFAULT_CARD_FONT_SCALE, base_path=None):
    html = renderMarkdownHtml(markdown_text, base_path=base_path)
    return renderMarkdownDocumentFromHtml(
        html,
        css,
        card_font_scale=card_font_scale,
        base_path=base_path,
        markdown_source=markdown_text,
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
