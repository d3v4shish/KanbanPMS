from functools import lru_cache
from PyQt5.QtGui import QFont, QFontDatabase, QFontInfo

from common.appearance import (
    DEFAULT_STYLE_PRESET, DEFAULT_THEME, STYLE_PRESET_LABELS, THEME_OPTIONS,
    normalizeStylePreset, normalizeTheme,
)

#
#
MINIMUM_SPLITTER_THRESHOLD = 200
SIDEBAR_OPEN_WIDTH = 160
SIDEBAR_CLOSED_WIDTH = 0
TARGET_COLUMN_COUNT_1080P = 5
MAX_EXPANSION_COLUMN_COUNT = 3
MIN_COLUMN_WIDTH = 280
MIN_CARD_WIDTH = 260
COMPACT_LAYOUT_MAX_WIDTH = 1180
DEFAULT_MENU_SCALE = 1.0
MIN_MENU_SCALE = 0.8
MAX_MENU_SCALE = 1.8
MENU_SCALE_STEP = 0.1
DEFAULT_CARD_FONT_SCALE = 1.0
MIN_CARD_FONT_SCALE = 0.9
MAX_CARD_FONT_SCALE = 1.4
CARD_FONT_SCALE_STEP = 0.1
DEFAULT_UI_FONT_SCALE = 1.0
MIN_UI_FONT_SCALE = 0.85
MAX_UI_FONT_SCALE = 1.4
UI_FONT_SCALE_STEP = 0.05
DEFAULT_UI_TEXT_COLOR = ""
DEFAULT_BOARD_HEADING_FONT_FAMILY = ""


STYLE_PRESETS = {
    "bento": {
        "font_scale": 1.02,
        "spacing_scale": 1.08,
        "height_scale": 1.06,
        "card_width_scale": 1.08,
        "column_width_scale": 1.08,
        "radius_small": 10,
        "radius_medium": 12,
        "radius_large": 14,
        "radius_pill": 14,
        "toolbar_row_fill": "surface_bg",
        "toolbar_row_border": 1,
        "board_panel_fill": "surface_bg",
        "board_panel_border": 1,
        "board_header_fill": "surface_alt_bg",
        "board_header_border": 1,
        "card_border": 1,
    },
    "classic gtk": {
        "font_scale": 1.0,
        "spacing_scale": 0.9,
        "height_scale": 0.92,
        "card_width_scale": 1.0,
        "column_width_scale": 1.0,
        "radius_small": 0,
        "radius_medium": 0,
        "radius_large": 0,
        "radius_pill": 0,
        "toolbar_row_fill": "surface_bg",
        "toolbar_row_border": 1,
        "board_panel_fill": "panel_bg",
        "board_panel_border": 1,
        "board_header_fill": "surface_alt_bg",
        "board_header_border": 1,
        "card_border": 1,
    },
}

COLUMN_ACCENT_SWATCHES = (
    ("None", ""),
    ("Red", "#cd5c5c"),
    ("Orange", "#d7864e"),
    ("Yellow", "#d4b04f"),
    ("Green", "#63a06d"),
    ("Blue", "#5b8fd6"),
    ("Indigo", "#7276d6"),
    ("Violet", "#946dd2"),
    ("Pink", "#d26ea6"),
    ("Coral", "#d57d68"),
    ("Peach", "#e1a881"),
    ("Apricot", "#d8b37e"),
    ("Amber", "#c89d47"),
    ("Lime", "#98b65d"),
    ("Mint", "#80c3a0"),
    ("Seafoam", "#8ecbb8"),
    ("Teal", "#4fa0a3"),
    ("Cyan", "#63b7c8"),
    ("Sky", "#79addb"),
    ("Azure", "#6f95d0"),
    ("Periwinkle", "#a6afe7"),
    ("Lavender", "#ad95dd"),
    ("Lilac", "#c090d6"),
    ("Rose", "#c8849b"),
    ("Crimson", "#a95b70"),
    ("Brick", "#9c6559"),
    ("Copper", "#b07b62"),
    ("Brown", "#8c6b56"),
    ("Ochre", "#8d7b57"),
    ("Olive", "#7e8454"),
    ("Sage", "#8ea17d"),
    ("Moss", "#6f845d"),
    ("Forest", "#5f7d64"),
    ("Pine", "#4d6b5a"),
    ("Slate", "#6b7580"),
    ("Steel", "#89939d"),
    ("Graphite", "#565d65"),
    ("Plum", "#856f96"),
    ("Merlot", "#865b69"),
    ("Butter", "#e5d889"),
    ("Blush", "#ebb0c2"),
    ("Powder Blue", "#a8c4e2"),
    ("Dusty Blue", "#7d94af"),
    ("Clay", "#a17367"),
    ("Sand", "#b5a386"),
    ("Charcoal", "#4e5660"),
    ("Smoke", "#7b848d"),
    ("Ice", "#c7dbe8"),
    ("Denim", "#58779a"),
    ("Midnight", "#384b6a"),
    ("Turquoise", "#56b7ae"),
    ("Aqua", "#6dcbd0"),
    ("Fern", "#6ea870"),
    ("Clover", "#5f9b5c"),
    ("Canary", "#d9c85b"),
    ("Gold", "#c9a24a"),
    ("Rust", "#b36b4f"),
    ("Wine", "#91515f"),
    ("Berry", "#a05f8f"),
    ("Orchid", "#b28ad8"),
    ("Pearl", "#d8d3cf"),
    ("Stone", "#9a938b"),
    ("Ink", "#47505b"),
)

THEMES = {
    "terracotta": {
        "app_bg": "#f6f3ee",
        "sidebar_bg": "#eee8e0",
        "panel_bg": "#eee7df",
        "surface_bg": "#f3eee8",
        "surface_alt_bg": "#ece2d9",
        "column_header_bg": "#ede0d5",
        "card_bg": "#fffcf8",
        "card_text": "#30251e",
        "border": "#cfc1b5",
        "border_strong": "#b2a094",
        "text_primary": "#30251e",
        "text_secondary": "#624d41",
        "text_muted": "#6d584d",
        "accent": "#935a44",
        "accent_soft": "#efe1d6",
        "danger": "#9e3938",
        "danger_soft": "#f6e3e0",
        "success": "#3c694c",
        "chip_bg": "#f3eae2",
        "chip_bg_muted": "#eee0d4",
        "chip_border": "#c6b4a5",
        "input_bg": "#fffcf8",
        "input_focus": "#935a44",
        "drag_candidate": "#9e634b",
        "drag_hovered": "#894c37",
        "drag_candidate_bg": "#f2e7de",
        "drag_hovered_bg": "#ecdbcf",
        "icon_primary": "#30251e",
        "icon_muted": "#624d41",
        "icon_accent": "#935a44",
        "icon_danger": "#9e3938",
        "icon_success": "#3c694c",
    },
    "cool gray": {
        "app_bg": "#eff2f5",
        "sidebar_bg": "#e5e9ee",
        "panel_bg": "#e8edf2",
        "surface_bg": "#edf0f3",
        "surface_alt_bg": "#e1e7ee",
        "column_header_bg": "#d8e3ed",
        "card_bg": "#fcfcfb",
        "card_text": "#1d2b38",
        "border": "#bac7d3",
        "border_strong": "#7f8b99",
        "text_primary": "#1d2b38",
        "text_secondary": "#435468",
        "text_muted": "#5d6873",
        "accent": "#4e6f9e",
        "accent_soft": "#c9dcef",
        "danger": "#a34343",
        "danger_soft": "#f0dada",
        "success": "#3d7150",
        "chip_bg": "#e4e7eb",
        "chip_bg_muted": "#d8dce1",
        "chip_border": "#bac7d3",
        "input_bg": "#fcfcfb",
        "input_focus": "#3d6597",
        "drag_candidate": "#5d7fae",
        "drag_hovered": "#416b9f",
        "drag_candidate_bg": "#d9e2ef",
        "drag_hovered_bg": "#c7d7ea",
        "icon_primary": "#1d2b38",
        "icon_muted": "#505b67",
        "icon_accent": "#3f6697",
        "icon_danger": "#a34343",
        "icon_success": "#3d7150",
    },
    "black": {
        "app_bg": "#000000",
        "sidebar_bg": "#000000",
        "panel_bg": "#0b0b0b",
        "surface_bg": "#000000",
        "surface_alt_bg": "#202020",
        "column_header_bg": "#121212",
        "card_bg": "#161616",
        "card_text": "#f2f2f2",
        "border": "#303030",
        "border_strong": "#555555",
        "text_primary": "#f2f2f2",
        "text_secondary": "#c5c5c5",
        "text_muted": "#a0a0a0",
        "accent": "#bebebe",
        "accent_soft": "#282828",
        "danger": "#f29c98",
        "danger_soft": "#351e1e",
        "success": "#9cccaa",
        "chip_bg": "#202020",
        "chip_bg_muted": "#171717",
        "chip_border": "#454545",
        "input_bg": "#151515",
        "input_focus": "#d4d4d4",
        "drag_candidate": "#8f8f8f",
        "drag_hovered": "#d4d4d4",
        "drag_candidate_bg": "#1c1c1c",
        "drag_hovered_bg": "#2b2b2b",
        "icon_primary": "#f2f2f2",
        "icon_muted": "#b4b4b4",
        "icon_accent": "#bebebe",
        "icon_danger": "#f29c98",
        "icon_success": "#9cccaa",
    },
    "blueprint": {
        "app_bg": "#0c1320",
        "sidebar_bg": "#091018",
        "panel_bg": "#131d2b",
        "surface_bg": "#172335",
        "surface_alt_bg": "#233148",
        "column_header_bg": "#1e2d43",
        "card_bg": "#1d2b3e",
        "card_text": "#eaf0f8",
        "border": "#32465f",
        "border_strong": "#536d8b",
        "text_primary": "#eaf0f8",
        "text_secondary": "#c0cede",
        "text_muted": "#a1b2c7",
        "accent": "#9bbce4",
        "accent_soft": "#2b405c",
        "danger": "#f2a1a4",
        "danger_soft": "#3a2432",
        "success": "#9ccdb2",
        "chip_bg": "#263951",
        "chip_bg_muted": "#1a293d",
        "chip_border": "#3a506a",
        "input_bg": "#172639",
        "input_focus": "#a3c7f0",
        "drag_candidate": "#82abd6",
        "drag_hovered": "#b3d5f6",
        "drag_candidate_bg": "#1b2d43",
        "drag_hovered_bg": "#294362",
        "icon_primary": "#eaf0f8",
        "icon_muted": "#c0cede",
        "icon_accent": "#9bbce4",
        "icon_danger": "#f2a1a4",
        "icon_success": "#9ccdb2",
    },
}

ACTIVE_THEME = DEFAULT_THEME
ACTIVE_STYLE_PRESET = DEFAULT_STYLE_PRESET
ACTIVE_UI_FONT_SCALE = DEFAULT_UI_FONT_SCALE
ACTIVE_UI_TEXT_COLOR = DEFAULT_UI_TEXT_COLOR
ACTIVE_BOARD_HEADING_FONT_FAMILY = DEFAULT_BOARD_HEADING_FONT_FAMILY
UI_COLORS = dict(THEMES[DEFAULT_THEME])


def _hex_to_rgb(hex_color):
    value = str(hex_color or "").strip().lstrip("#")
    if len(value) != 6:
        return (0, 0, 0)
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _rgb_to_hex(rgb_color):
    red, green, blue = rgb_color
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, int(round(red)))),
        max(0, min(255, int(round(green)))),
        max(0, min(255, int(round(blue)))),
    )


def _mix_hex_colors(base_color, overlay_color, overlay_ratio):
    ratio = max(0.0, min(1.0, float(overlay_ratio)))
    base_rgb = _hex_to_rgb(base_color)
    overlay_rgb = _hex_to_rgb(overlay_color)
    return _rgb_to_hex(
        (
            (base_rgb[0] * (1.0 - ratio)) + (overlay_rgb[0] * ratio),
            (base_rgb[1] * (1.0 - ratio)) + (overlay_rgb[1] * ratio),
            (base_rgb[2] * (1.0 - ratio)) + (overlay_rgb[2] * ratio),
        )
    )


def _normalize_hex_color_override(color):
    value = str(color or "").strip()
    if not value:
        return ""
    if len(value) == 7 and value.startswith("#"):
        return value.lower()
    return ""


def _sanitize_font_family(font_family):
    return str(font_family or "").strip()


def _quoted_font_family(font_family):
    value = str(font_family or "").replace("\\", "\\\\").replace('"', '\\"')
    return f'"{value}"'


CLASSIC_FONT_FAMILIES = ("Noto Sans", "Segoe UI", "Arial")
CLASSIC_UI_FONTS = ", ".join([*map(_quoted_font_family, CLASSIC_FONT_FAMILIES), "sans-serif"])


def getResolvedBoardHeadingFontFamily(custom_family=""):
    """Resolve the board heading's stylesheet family list on this machine."""
    installed = {name.casefold(): name for name in QFontDatabase().families()}
    for candidate in (_sanitize_font_family(custom_family), *CLASSIC_FONT_FAMILIES):
        if candidate.casefold() in installed:
            return QFontInfo(QFont(installed[candidate.casefold()])).family()
    return QFontInfo(QFont("sans-serif")).family()


def classicUiFontRule():
    """Return the shared Classic GTK family declaration for Qt stylesheets."""
    return f"font-family: {CLASSIC_UI_FONTS};"


def _board_heading_font_stack():
    families = []
    custom_family = _sanitize_font_family(ACTIVE_BOARD_HEADING_FONT_FAMILY)
    if custom_family:
        families.append(custom_family)
    return ", ".join([*map(_quoted_font_family, families), CLASSIC_UI_FONTS])


def _rebuildUiColors():
    UI_COLORS.clear()
    UI_COLORS.update(THEMES[ACTIVE_THEME])
    text_override = _normalize_hex_color_override(ACTIVE_UI_TEXT_COLOR)
    if not text_override:
        return
    UI_COLORS["text_primary"] = text_override
    UI_COLORS["text_secondary"] = _mix_hex_colors(text_override, UI_COLORS["app_bg"], 0.35)
    UI_COLORS["text_muted"] = _mix_hex_colors(text_override, UI_COLORS["app_bg"], 0.55)
    UI_COLORS["card_text"] = _mix_hex_colors(text_override, UI_COLORS["card_bg"], 0.12)
    UI_COLORS["icon_primary"] = UI_COLORS["text_primary"]
    UI_COLORS["icon_muted"] = UI_COLORS["text_secondary"]


def isDarkColor(hex_color):
    red, green, blue = _hex_to_rgb(hex_color)
    luminance = (0.2126 * red) + (0.7152 * green) + (0.0722 * blue)
    return luminance < 148


def getThemeOptions():
    return list(THEME_OPTIONS)


def getActiveTheme():
    return ACTIVE_THEME


def getStylePresetOptions():
    return list(STYLE_PRESET_LABELS)


def isClassicGtk():
    return ACTIVE_STYLE_PRESET == "classic gtk"


def getActiveStylePreset():
    return ACTIVE_STYLE_PRESET


def getActiveUiFontScale():
    return ACTIVE_UI_FONT_SCALE


def getStylePresetProfile():
    return STYLE_PRESETS.get(ACTIVE_STYLE_PRESET, STYLE_PRESETS[DEFAULT_STYLE_PRESET])


def _styleColor(token_name):
    if not token_name or token_name == "transparent":
        return "transparent"
    return UI_COLORS.get(token_name, token_name)


def clearStyleCaches():
    _getMenuMetrics.cache_clear()
    _getUiRadii.cache_clear()
    for fn in (
        getSelectableButtonStyle,
        getTopToolbarButtonStyle,
        getIconToolbarButtonStyle,
        getSidebarSectionLabelStyle,
        getTitleBarPalette,
        getToolbarInputStyle,
        getPanelContainerStyle,
        getSidebarContainerStyle,
        getBoardButtonStyle,
        getBoardMenuButtonStyle,
        getBoardHeaderStyle,
        getBoardContainerStyle,
        getColumnFrameStyle,
        getBoardTitleStyle,
        getBoardDensitySelectorStyle,
        getPopupMenuStyle,
        getColumnMenuBarStyle,
        getColumnTitleStyle,
        getTaskEditorInputStyle,
        getTaskActionButtonStyle,
        getTaskCardStyle,
        getTaskContentSurfaceStyle,
        getTaskMetadataChipStyle,
        getMessageBoxStyle,
        getSettingsDialogStyle,
        getColorDialogStyle,
        getMenuStripContainerStyle,
        getMenuBarStyle,
    ):
        fn.cache_clear()


def setActiveTheme(theme_name):
    global ACTIVE_THEME
    ACTIVE_THEME = normalizeTheme(theme_name)
    _rebuildUiColors()
    clearStyleCaches()
    return ACTIVE_THEME


def setActiveStylePreset(style_preset):
    global ACTIVE_STYLE_PRESET
    ACTIVE_STYLE_PRESET = normalizeStylePreset(style_preset)
    _rebuildUiColors()
    clearStyleCaches()
    return ACTIVE_STYLE_PRESET


def setActiveUiTextColor(color):
    global ACTIVE_UI_TEXT_COLOR
    ACTIVE_UI_TEXT_COLOR = _normalize_hex_color_override(color)
    _rebuildUiColors()
    clearStyleCaches()
    return ACTIVE_UI_TEXT_COLOR


def setActiveBoardHeadingFontFamily(font_family):
    global ACTIVE_BOARD_HEADING_FONT_FAMILY
    ACTIVE_BOARD_HEADING_FONT_FAMILY = _sanitize_font_family(font_family)
    clearStyleCaches()
    return ACTIVE_BOARD_HEADING_FONT_FAMILY


## From QSS:
def clampMenuScale(scale):
    return max(MIN_MENU_SCALE, min(MAX_MENU_SCALE, round(float(scale), 2)))


def clampCardFontScale(scale):
    return max(MIN_CARD_FONT_SCALE, min(MAX_CARD_FONT_SCALE, round(float(scale), 2)))


def clampUiFontScale(scale):
    stepped = round(float(scale) / UI_FONT_SCALE_STEP) * UI_FONT_SCALE_STEP
    return max(MIN_UI_FONT_SCALE, min(MAX_UI_FONT_SCALE, round(stepped, 2)))


def setActiveUiFontScale(scale):
    global ACTIVE_UI_FONT_SCALE
    ACTIVE_UI_FONT_SCALE = clampUiFontScale(scale)
    clearStyleCaches()
    return ACTIVE_UI_FONT_SCALE


def getMenuMetrics(scale):
    return _getMenuMetrics(clampMenuScale(scale))


@lru_cache(maxsize=32)
def _getMenuMetrics(scale):
    profile = getStylePresetProfile()
    layout = STYLE_PRESETS[DEFAULT_STYLE_PRESET]
    font_scale = layout["font_scale"] * getActiveUiFontScale()
    spacing_scale = layout["spacing_scale"]
    height_scale = layout["height_scale"]
    card_width_scale = profile["card_width_scale"]
    column_width_scale = profile["column_width_scale"]

    def _scaled(value, multiplier=1.0):
        return max(1, int(round(value * multiplier)))

    return {
        "category_font": max(12, _scaled(12.5 * scale, font_scale)),
        "category_height": max(28, _scaled(32 * scale, height_scale)),
        "category_padding_y": max(3, _scaled(6 * scale, spacing_scale)),
        "category_padding_x": max(10, _scaled(14 * scale, spacing_scale)),
        "toolbar_font": max(11, _scaled(12 * scale, font_scale)),
        "toolbar_height": max(26, _scaled(30 * scale, height_scale)),
        "toolbar_padding_y": max(2, _scaled(4 * scale, spacing_scale)),
        "toolbar_padding_x": max(9, _scaled(12 * scale, spacing_scale)),
        "board_button_size": max(20, _scaled(26 * scale, height_scale)),
        "board_button_font": max(10, _scaled(11 * scale, font_scale)),
        "board_menu_font": max(13, _scaled(15 * scale, font_scale)),
        "board_title_font": max(15, _scaled(16 * scale, font_scale)),
        "board_title_min_height": max(32, _scaled(34 * min(scale, 1.05), height_scale)),
        "board_header_padding_x": max(8, _scaled(12 * scale, spacing_scale)),
        "board_header_spacing": max(5, _scaled(7 * scale, spacing_scale)),
        "column_button_font": max(12, _scaled(12 * scale, font_scale)),
        "column_button_height": max(22, _scaled(29 * scale, height_scale)),
        "column_title_font": max(13, _scaled(14.5 * scale, font_scale)),
        "column_padding_x": max(8, _scaled(12 * scale, spacing_scale)),
        "sidebar_width": max(108, _scaled(SIDEBAR_OPEN_WIDTH * scale, column_width_scale)),
        "column_min_width": max(MIN_COLUMN_WIDTH, _scaled(MIN_COLUMN_WIDTH * scale)),
        "card_min_width": max(170, _scaled((MIN_CARD_WIDTH - 12) * scale, card_width_scale)),
    }


def getUiRadii(scale):
    return _getUiRadii(clampMenuScale(scale))


@lru_cache(maxsize=32)
def _getUiRadii(scale):
    profile = getStylePresetProfile()
    return {
        "small": max(0, int(round(profile["radius_small"] * scale))),
        "medium": max(0, int(round(profile["radius_medium"] * scale))),
        "large": max(0, int(round(profile["radius_large"] * scale))),
        "pill": max(0, int(round(profile["radius_pill"] * scale))),
    }


def getAdaptiveColumnWidth(viewport_width, column_count, scale, spacing):
    metrics = getMenuMetrics(scale)
    min_width = metrics["column_min_width"]
    if column_count <= 0:
        return min_width

    # Decide the number of visible columns before subtracting their gaps.
    # Logical coordinates already account for desktop scaling; never multiply
    # the viewport by devicePixelRatio a second time.
    viewport = max(0, int(viewport_width))
    gap = max(0, int(spacing))
    fits = max(1, (viewport + gap) // (min_width + gap))
    visible = min(int(column_count), TARGET_COLUMN_COUNT_1080P, fits)
    width = max(min_width, (viewport - (visible - 1) * gap) // visible)
    # A one-column board should not become a screen-wide paragraph.
    return min(width, max(min_width, viewport // MAX_EXPANSION_COLUMN_COUNT)) if column_count < 3 else width



@lru_cache(maxsize=32)
def getCardTypography(scale):
    card_scale = clampCardFontScale(scale) * getActiveUiFontScale()
    return {
        "title_font": max(13, round(15 * card_scale)),
        "body_font": max(12, int(round(15 * card_scale))),
        "markdown_heading_font": max(13, round(16 * card_scale)),
        "checklist_font": max(11, round(14 * card_scale)),
        "viewer_body_font": max(12, int(round(15 * card_scale))),
        "body_line": max(18, int(round(20 * card_scale))),
        "compact_title_font": max(12, round(13 * card_scale)),
        "card_meta_font": max(12, round(12 * card_scale)),
    }


def getIconTint(role="default", active=False, emphasized=False):
    if role == "danger":
        return UI_COLORS["icon_danger"]
    if role == "accent":
        return UI_COLORS["icon_accent"]
    if role == "success":
        return UI_COLORS["icon_success"]
    if role == "primary" or active or emphasized:
        return UI_COLORS["icon_primary"]
    return UI_COLORS["icon_muted"]


def getAccentColorOptions():
    return COLUMN_ACCENT_SWATCHES


def getClassicCategoryRowStyle(scale, *, selected=False, action=False):
    """Style the Classic GTK category list and its trailing creation action."""
    metrics = getMenuMetrics(scale)
    fill = UI_COLORS["accent_soft"] if selected else "transparent"
    hover_fill = fill if selected else UI_COLORS["surface_alt_bg"]
    color = UI_COLORS["text_primary"] if selected else UI_COLORS["text_secondary"]
    if action:
        color = UI_COLORS["accent"]
    return f"""
QPushButton {{
    background-color: {fill};
    color: {color};
    border: 1px solid transparent;
    border-radius: {getUiRadii(scale)["small"]}px;
    padding: 0 9px;
    font-size: {metrics['category_font']}px;
    {classicUiFontRule()}
    font-weight: {600 if selected else 500};
    min-height: {max(round(34 * scale) - 2, metrics['category_font'] + 12)}px;
    text-align: left;
}}
QPushButton:hover {{ background-color: {hover_fill}; }}
QPushButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
"""


@lru_cache(maxsize=32)
def getSelectableButtonStyle(scale, selected=False):
    return getClassicCategoryRowStyle(scale, selected=selected)


@lru_cache(maxsize=32)
def getTopToolbarButtonStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    bento = getActiveStylePreset() == "bento"
    return f"""
QPushButton {{
    background-color: {UI_COLORS['surface_alt_bg' if bento else 'surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {'transparent' if bento else UI_COLORS['border']};
    border-radius: {radius['pill']}px;
    padding: 1px {max(12, metrics['toolbar_padding_x'])}px;
    font-size: {metrics['toolbar_font']}px;
    font-weight: 700;
    min-height: {metrics['toolbar_height']}px;
    font-family: {CLASSIC_UI_FONTS};
}}
QPushButton:hover {{
    background-color: {UI_COLORS['accent_soft' if bento else 'surface_alt_bg']};
    border-color: {'transparent' if bento else UI_COLORS['border_strong']};
}}
QPushButton:checked {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border-color: {'transparent' if bento else UI_COLORS['text_primary']};
}}
QPushButton:pressed {{
    background-color: {UI_COLORS['panel_bg']};
}}
QPushButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
"""


@lru_cache(maxsize=32)
def getIconToolbarButtonStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    color = UI_COLORS["text_secondary"]
    button_size = max(22, int(round(metrics["toolbar_height"] - (6 * clampMenuScale(scale)))))
    return f"""
QPushButton {{
    background-color: transparent;
    color: {color};
    border: 1px solid transparent;
    border-radius: {radius['pill']}px;
    min-width: {button_size}px;
    max-width: {button_size}px;
    min-height: {button_size}px;
    max-height: {button_size}px;
    padding: 0px;
    font-size: {metrics['toolbar_font']}px;
    font-weight: 700;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_bg']};
    border: 1px solid {UI_COLORS['border']};
    color: {UI_COLORS['text_primary']};
}}
QPushButton:pressed {{
    background-color: {UI_COLORS['panel_bg']};
}}
"""


@lru_cache(maxsize=16)
def getSidebarSectionLabelStyle(scale):
    inset = 10
    return f"""
QLabel {{
    color: {UI_COLORS['text_muted']};
    font-size: {max(10, int(round(11.5 * clampMenuScale(scale))))}px;
    font-weight: 500;
    font-family: {CLASSIC_UI_FONTS};
    padding: {max(4, int(round(5 * clampMenuScale(scale))))}px {inset}px {max(3, int(round(4 * clampMenuScale(scale))))}px {inset}px;
}}
"""


@lru_cache(maxsize=8)
def getTitleBarPalette():
    profile = getStylePresetProfile()
    background = UI_COLORS["sidebar_bg"]
    title_fill = _styleColor(profile.get("toolbar_row_fill", "transparent"))
    if title_fill != "transparent":
        background = _mix_hex_colors(background, title_fill, 0.35)
    border = UI_COLORS["border_strong"] if int(profile.get("toolbar_row_border", 0)) > 0 else UI_COLORS["border"]
    return {
        "background": background,
        "border": border,
        "brand_text": UI_COLORS["text_primary"],
        "context_text": UI_COLORS["text_secondary"],
        "dot": UI_COLORS["accent"],
    }


@lru_cache(maxsize=16)
def getMenuStripContainerStyle(scale):
    profile = getStylePresetProfile()
    radius = getUiRadii(scale)
    fill = _styleColor(profile["toolbar_row_fill"])
    if getActiveStylePreset() == "bento":
        return f"""
QWidget#kanban-menu-row, QWidget#kanban-toolbar-row, QWidget#kanban-status-row {{
    background-color: {fill};
    border: none;
    {classicUiFontRule()}
}}
QWidget#kanban-status-row QLabel {{
    background: transparent;
    color: {UI_COLORS['text_secondary']};
}}
"""
    border_width = 0 if isClassicGtk() else max(0, int(profile["toolbar_row_border"]))
    border_rule = "none" if border_width <= 0 else f"{border_width}px solid {UI_COLORS['border']}"
    return (
        f"background-color: {fill}; "
        f"border: {border_rule}; "
        f"border-radius: {radius['medium']}px; {classicUiFontRule()}"
    )


@lru_cache(maxsize=32)
def getMenuBarStyle(scale):
    metrics = getMenuMetrics(scale)
    return f"""
QMenuBar {{
    background: transparent;
    color: {UI_COLORS['text_secondary']};
    border: none;
    font-family: {CLASSIC_UI_FONTS};
    font-size: {max(12, metrics['toolbar_font'] + 1)}px;
    font-weight: 500;
}}
QMenuBar::item {{
    background: transparent;
    padding: {max(3, round(4 * scale))}px {max(8, round(10 * scale))}px;
    border-radius: {getUiRadii(scale)['small']}px;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background: {UI_COLORS['surface_alt_bg']};
    color: {UI_COLORS['text_primary']};
}}
"""


@lru_cache(maxsize=32)
def getMessageBoxStyle(scale):
    radius = getUiRadii(scale)
    return f"""
QMessageBox, QMessageBox QWidget {{
    background-color: {UI_COLORS['panel_bg']};
    color: {UI_COLORS['text_primary']};
}}
QMessageBox QLabel {{
    color: {UI_COLORS['text_primary']};
    background: transparent;
    min-width: 320px;
    font-family: "Inter", "Helvetica Neue", "Arial";
    font-size: {max(11, int(round(12 * clampMenuScale(scale))))}px;
}}
QMessageBox QLabel#qt_msgbox_informativelabel {{
    color: {UI_COLORS['text_secondary']};
}}
QMessageBox QPushButton {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 6px 12px;
    min-width: 88px;
    font-weight: 600;
}}
QMessageBox QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
QMessageBox QTextEdit {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
}}
"""


@lru_cache(maxsize=32)
def getColorDialogStyle(scale):
    radius = getUiRadii(scale)
    font_size = max(11, int(round(12 * clampMenuScale(scale))))
    return f"""
QColorDialog, QColorDialog QWidget {{
    background-color: {UI_COLORS['panel_bg']};
    color: {UI_COLORS['text_primary']};
    font-family: "Inter", "Helvetica Neue", "Arial";
    font-size: {font_size}px;
}}
QColorDialog QLabel {{
    color: {UI_COLORS['text_primary']};
    background: transparent;
}}
QColorDialog QPushButton {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 6px 12px;
    min-width: 88px;
    font-weight: 600;
}}
QColorDialog QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
QColorDialog QLineEdit, QColorDialog QSpinBox, QColorDialog QComboBox {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 4px 7px;
}}
QColorDialog QAbstractItemView {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border_strong']};
    selection-background-color: {UI_COLORS['surface_alt_bg']};
    selection-color: {UI_COLORS['text_primary']};
}}
"""


@lru_cache(maxsize=32)
def getSettingsDialogStyle(scale):
    """Shared dialog shell so settings retains the active application theme."""
    radius = getUiRadii(scale)
    font_size = getMenuMetrics(scale)["toolbar_font"] if isClassicGtk() else max(11, round(12 * clampMenuScale(scale)))
    return f"""
QDialog {{
    background-color: {UI_COLORS['app_bg']};
    color: {UI_COLORS['text_primary']};
    font-family: {CLASSIC_UI_FONTS if isClassicGtk() else '"Inter", "Helvetica Neue", "Arial"'};
    font-size: {font_size}px;
}}
QScrollArea, QWidget#dialog-content {{ background-color: {UI_COLORS['app_bg']}; border: none; }}
QStackedWidget#qt_tabwidget_stackedwidget, QStackedWidget#qt_tabwidget_stackedwidget > QWidget {{
    background-color: {UI_COLORS['panel_bg']};
}}
QLabel {{ color: {UI_COLORS['text_secondary']}; background: transparent; }}
QGroupBox > QWidget, QGroupBox QCheckBox {{
    background-color: {UI_COLORS['panel_bg']}; color: {UI_COLORS['text_primary']};
}}
QGroupBox QCheckBox:disabled {{ color: {UI_COLORS['text_muted']}; }}
QGroupBox QCheckBox {{ border: 1px solid transparent; }}
QGroupBox QCheckBox:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QGroupBox {{
    color: {UI_COLORS['text_primary']};
    background-color: {UI_COLORS['panel_bg']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['medium']}px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 700;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0px 4px; }}
QTabWidget::pane {{ border: 1px solid {UI_COLORS['border']}; background-color: {UI_COLORS['panel_bg']}; }}
QTabBar::tab {{
    color: {UI_COLORS['text_secondary']}; background-color: {UI_COLORS['surface_bg']};
    border: 1px solid {UI_COLORS['border']}; padding: 7px 14px; margin-right: 2px;
}}
QTabBar::tab:selected {{ color: {UI_COLORS['text_primary']}; background-color: {UI_COLORS['panel_bg']}; border-bottom-color: {UI_COLORS['panel_bg']}; }}
QDialogButtonBox QPushButton {{
    background-color: {UI_COLORS['surface_bg']}; color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']}; border-radius: {radius['small']}px;
    padding: 6px 14px; min-width: 82px; font-weight: 700;
}}
QDialogButtonBox QPushButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QDialogButtonBox QPushButton:hover {{ background-color: {UI_COLORS['surface_alt_bg']}; border-color: {UI_COLORS['border_strong']}; }}
QTableWidget {{ background-color: {UI_COLORS['surface_bg']}; color: {UI_COLORS['text_primary']}; border: 1px solid {UI_COLORS['border']}; gridline-color: {UI_COLORS['border']}; }}
QHeaderView::section {{ background-color: {UI_COLORS['surface_alt_bg']}; color: {UI_COLORS['text_secondary']}; border: none; border-bottom: 1px solid {UI_COLORS['border']}; padding: 5px; font-weight: 700; }}
"""


def getDueCalendarStyle(scale):
    """Theme the calendar header, grid, and month menu in the card editor."""
    return getPopupMenuStyle(scale) + f"""
QCalendarWidget, QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background: {UI_COLORS['surface_bg']}; color: {UI_COLORS['text_primary']};
}}
QCalendarWidget QToolButton, QCalendarWidget QSpinBox {{
    background: {UI_COLORS['surface_alt_bg']}; color: {UI_COLORS['text_primary']};
}}
QCalendarWidget QAbstractItemView {{
    background: {UI_COLORS['input_bg']}; color: {UI_COLORS['text_primary']};
    selection-background-color: {UI_COLORS['accent_soft']};
    selection-color: {UI_COLORS['text_primary']};
}}
"""


@lru_cache(maxsize=32)
def getToolbarInputStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    fill = UI_COLORS["input_bg"]
    fill = _mix_hex_colors(fill, UI_COLORS["surface_bg"], 0.35)
    return f"""
QLineEdit {{
    background-color: {fill};
    color: {UI_COLORS['text_primary']};
    border: 1px solid transparent;
    border-radius: {radius['medium']}px;
    padding: 1px {metrics['toolbar_padding_x']}px;
    font-size: {metrics['toolbar_font']}px;
    {classicUiFontRule()}
    min-height: {metrics['toolbar_height']}px;
    selection-background-color: {UI_COLORS['accent_soft']};
    selection-color: {UI_COLORS['text_primary']};
}}
QLineEdit:focus {{
    border: 1px solid {UI_COLORS['input_focus']};
}}
"""


@lru_cache(maxsize=2)
def getPanelContainerStyle():
    return f"""
QWidget {{
    background-color: {UI_COLORS['app_bg']};
    color: {UI_COLORS['text_primary']};
    font-family: {CLASSIC_UI_FONTS};
}}
QScrollArea {{
    background-color: {UI_COLORS['app_bg']};
    border: none;
}}
"""


@lru_cache(maxsize=2)
def getSidebarContainerStyle():
    return f"background-color: {UI_COLORS['sidebar_bg']};"


@lru_cache(maxsize=16)
def getBoardButtonStyle(scale, role="default"):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    background = "transparent"
    hover_background = UI_COLORS["surface_alt_bg"]
    text = UI_COLORS["text_secondary"]
    if role == "danger":
        background = UI_COLORS["danger_soft"]
        hover_background = _mix_hex_colors(UI_COLORS["danger_soft"], UI_COLORS["surface_alt_bg"], 0.28)
        text = UI_COLORS["danger"]
    hover_border = UI_COLORS["danger"] if role == "danger" else UI_COLORS["border_strong"]
    if getActiveStylePreset() == "bento" and role != "danger":
        hover_border = "transparent"
    return f"""
QPushButton#kanban-board-button {{
    background-color: {background};
    color: {text};
    border: 1px solid transparent;
    border-radius: {radius['small']}px;
    padding: 0px;
    font-size: {metrics['board_button_font']}px;
    font-weight: 600;
}}
QPushButton#kanban-board-button:hover {{
    background-color: {hover_background};
    border-color: {hover_border};
}}
QPushButton#kanban-board-button:focus {{ border-color: {UI_COLORS['input_focus']}; }}
"""


@lru_cache(maxsize=16)
def getBoardMenuButtonStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    return f"""
QToolButton#kanban-board-menu-button {{
    background-color: transparent;
    color: {UI_COLORS['text_secondary']};
    border: 1px solid transparent;
    border-radius: {radius['small']}px;
    padding: 0px;
    font-size: {metrics['board_menu_font']}px;
    font-weight: 700;
}}
QToolButton#kanban-board-menu-button:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {'transparent' if getActiveStylePreset() == "bento" else UI_COLORS['border_strong']};
}}
QToolButton#kanban-board-menu-button:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QToolButton#kanban-board-menu-button::menu-indicator {{
    image: none;
    width: 0px;
}}
"""


@lru_cache(maxsize=8)
def getBoardHeaderStyle():
    profile = getStylePresetProfile()
    fill = _styleColor(profile["board_header_fill"])
    border_width = max(1, int(profile["board_header_border"]))
    return f"""
QWidget#board-title-bar {{
    background-color: {fill};
    border: none;
    border-bottom: {border_width}px solid transparent;
}}
QWidget#board-title-bar[collapsed="true"] {{
    background-color: {fill};
    border-color: transparent;
}}
QWidget#board-title-bar[keyboardSelected="true"] {{
    background-color: {UI_COLORS['accent_soft']};
    border-color: {UI_COLORS['input_focus']};
}}
"""


@lru_cache(maxsize=16)
def getBoardContainerStyle(scale):
    radius = getUiRadii(scale)
    profile = getStylePresetProfile()
    panel_fill = _styleColor(profile["board_panel_fill"])
    panel_border = max(1, int(profile["board_panel_border"]))
    return f"""
QWidget {{
    background-color: transparent;
}}
QWidget[boardShell="true"] {{
    background-color: transparent;
    border: none;
    border-radius: 0px;
}}
QScrollArea#board-body {{
    background-color: transparent;
    border: none;
}}
QWidget#board-body-content {{
    background-color: transparent;
}}
QWidget[boardPanel="true"] {{
    background-color: {panel_fill};
    border: {panel_border}px solid {UI_COLORS['border']};
    border-radius: {radius['large']}px;
}}
"""


@lru_cache(maxsize=1024)
def getColumnFrameStyle(title, scale, drop_candidate=False, drop_hovered=False, accent_color=""):
    radius = getUiRadii(scale)
    background = UI_COLORS["panel_bg"]
    border_color = UI_COLORS["border"]
    border_width = 1
    if not (drop_candidate or drop_hovered):
        border_color = "transparent"
    if drop_candidate:
        background = UI_COLORS["drag_candidate_bg"]
        border_color = UI_COLORS["drag_candidate"]
    if drop_hovered:
        background = UI_COLORS["drag_hovered_bg"]
        border_color = UI_COLORS["drag_hovered"]
        border_width = 1
    selector = 'QFrame[kanbanColumn="true"]' if getActiveStylePreset() == "bento" else "QFrame"
    left_rule = f"border-left: {border_width}px solid {border_color};"
    return f"""
{selector} {{
    background-color: {background};
    border-top: none;
    border-right: {border_width}px solid {border_color};
    border-bottom: {border_width}px solid {border_color};
    {left_rule}
    border-top-left-radius: 0px;
    border-top-right-radius: 0px;
    border-bottom-left-radius: {radius['small']}px;
    border-bottom-right-radius: {radius['small']}px;
}}
"""


@lru_cache(maxsize=16)
def getBoardTitleStyle(scale):
    metrics = getMenuMetrics(scale)
    hover_fill = _mix_hex_colors(UI_COLORS["accent_soft"], UI_COLORS["surface_bg"], 0.35)
    return f"""
QStackedWidget#title-board {{
    background: transparent;
}}
QLabel#title-label-board, QLineEdit#title-edit-board {{
    color: {UI_COLORS['text_primary']};
    font-size: {metrics['board_title_font']}px;
    font-weight: 600;
    padding: {max(1, int(round(2 * clampMenuScale(scale))))}px {max(6, int(round(7 * clampMenuScale(scale))))}px;
    margin: 0px;
    background: transparent;
    font-family: {_board_heading_font_stack()};
}}
QLabel#title-label-board {{
    border: none;
    border-bottom: 1px dashed transparent;
}}
QLabel#title-label-board:hover {{
    background-color: {hover_fill};
    border-bottom-color: {'transparent' if getActiveStylePreset() == "bento" else UI_COLORS['accent']};
}}
QLineEdit#title-edit-board {{
    border: none;
    border-bottom: 1px solid {UI_COLORS['input_focus']};
}}
QLineEdit#title-edit-board:focus {{
    background-color: {hover_fill};
    border-bottom: 1px solid {UI_COLORS['accent']};
}}
"""


@lru_cache(maxsize=16)
def getBoardDensitySelectorStyle(scale):
    """Return compact square styling for a board-local density selector."""
    metrics = getMenuMetrics(scale)
    return f"""
QComboBox#board-density-selector {{
    color: {UI_COLORS['text_primary']};
    {classicUiFontRule()}
    background-color: {UI_COLORS['surface_bg']};
    border: 1px solid transparent;
    border-radius: 0px;
    padding: 2px 6px;
    min-height: {max(22, metrics['board_button_size'] - 2)}px;
    font-size: {metrics['toolbar_font']}px;
}}
QComboBox#board-density-selector:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border-color: {UI_COLORS['accent']};
}}
QComboBox#board-density-selector:focus {{
    border: 2px solid {UI_COLORS['input_focus']};
    padding: 1px 5px;
}}
QComboBox#board-density-selector::drop-down {{
    width: 0px;
    border: none;
}}
QComboBox#board-density-selector QAbstractItemView {{
    color: {UI_COLORS['text_primary']};
    background-color: {UI_COLORS['surface_bg']};
    selection-color: {UI_COLORS['text_primary']};
    selection-background-color: {UI_COLORS['accent_soft']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
"""


@lru_cache(maxsize=16)
def getPopupMenuStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    menu_padding = max(5, int(round(5 * clampMenuScale(scale))))
    item_padding_y = max(7, int(round(7 * clampMenuScale(scale))))
    item_padding_x = max(18, int(round(22 * clampMenuScale(scale))))
    font_size = max(12, int(round(metrics["toolbar_font"] * 1.05)))
    return f"""
QMenu {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border_strong']};
    padding: {menu_padding}px;
    font-size: {font_size}px;
    font-family: {CLASSIC_UI_FONTS};
    font-weight: 650;
    border-radius: {radius['medium']}px;
}}
QMenu::item {{
    padding: {item_padding_y}px {item_padding_x}px;
    border-radius: 0px;
}}
QMenu::item:selected {{
    background-color: {UI_COLORS['surface_alt_bg']};
}}
"""


@lru_cache(maxsize=64)
def getColumnMenuBarStyle(scale, accent_color=""):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    bento = getActiveStylePreset() == "bento"
    accent = str(accent_color or "").strip()
    left_width = 1
    left_color = "transparent"
    if accent:
        left_width = 2
        left_color = accent
    fill = UI_COLORS["column_header_bg"]
    idle_border = "transparent"
    idle_tool_fill = "transparent"
    count_style = f"""
QLabel#column-card-count {{
    color: {UI_COLORS['text_secondary']};
    background-color: transparent;
    border: none;
    font-size: {metrics['column_button_font']}px;
    {classicUiFontRule()}
}}
"""
    return f"""
{count_style}
QWidget#col-menubar {{
    background-color: {fill};
    border-top: 1px solid {idle_border};
    border-right: 1px solid {idle_border};
    border-bottom: 1px solid {idle_border};
    border-left: {left_width}px solid {left_color};
    border-top-left-radius: {radius['small']}px;
    border-top-right-radius: {radius['small']}px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QPushButton {{
    min-height: {metrics['column_button_height']}px;
    min-width: 22px;
    padding: 0;
    font-size: {metrics['column_button_font']}px;
    color: {UI_COLORS['text_secondary']};
    background-color: transparent;
    border: 1px solid {idle_border};
    border-radius: {radius['small']}px;
    font-weight: 700;
    font-family: {CLASSIC_UI_FONTS};
}}
QToolButton {{
    color: {UI_COLORS['text_primary']};
    background-color: {idle_tool_fill};
    border: 1px solid {idle_border};
    padding: 2px;
}}
QToolButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border-color: {'transparent' if bento else UI_COLORS['input_focus']};
}}
QToolButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QToolButton::menu-indicator {{ image: none; }}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border-color: {'transparent' if bento else UI_COLORS['border_strong']};
}}
QPushButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QPushButton[actionRole="primary"] {{
    color: {UI_COLORS['text_primary']};
    background-color: {UI_COLORS['accent_soft']};
    border-color: transparent;
}}
QPushButton[actionRole="primary"]:hover {{
    background-color: {UI_COLORS['surface_alt_bg' if bento else 'accent_soft']};
    border-color: {'transparent' if bento else UI_COLORS['input_focus']};
}}
QPushButton[actionRole="primary"]:focus {{
    border-color: {UI_COLORS['input_focus']};
}}

"""


@lru_cache(maxsize=16)
def getColumnTitleStyle(scale):
    metrics = getMenuMetrics(scale)
    hover_fill = _mix_hex_colors(UI_COLORS["accent_soft"], UI_COLORS["surface_bg"], 0.35)
    return f"""
QStackedWidget#title-column {{
    background: transparent;
}}
QLabel#title-label-column, QLineEdit#title-edit-column {{
    color: {UI_COLORS['text_primary']};
    font-size: {metrics['column_title_font']}px;
    font-weight: 500;
    background: transparent;
    padding: 0px 0px 1px 0px;
    letter-spacing: 0px;
    font-family: {CLASSIC_UI_FONTS};
}}
QLabel#title-label-column {{
    border: none;
    border-bottom: 1px dashed transparent;
}}
QLabel#title-label-column:hover {{
    background-color: {hover_fill};
    border-bottom-color: {'transparent' if getActiveStylePreset() == "bento" else UI_COLORS['accent']};
}}
QLineEdit#title-edit-column {{
    border: none;
    border-bottom: 1px solid {UI_COLORS['input_focus']};
}}
QLineEdit#title-edit-column:focus {{
    background-color: {hover_fill};
    border-bottom: 1px solid {UI_COLORS['accent']};
}}
"""


@lru_cache(maxsize=16)
def getTaskEditorInputStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    font_size = metrics["toolbar_font"]
    return f"""
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QFontComboBox {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 2px 7px;
    font-size: {font_size}px;
    {classicUiFontRule()}
    min-height: {max(22, int(round(24 * clampMenuScale(scale))))}px;
}}
QComboBox {{
    selection-background-color: {UI_COLORS['surface_alt_bg']};
    selection-color: {UI_COLORS['text_primary']};
    padding-right: 20px;
}}
QComboBox::drop-down {{
    border: none;
    width: 18px;
    background-color: {UI_COLORS['surface_bg']};
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border_strong']};
    outline: 0;
    selection-background-color: {UI_COLORS['surface_alt_bg']};
    selection-color: {UI_COLORS['text_primary']};
}}
QCalendarWidget QWidget {{
    alternate-background-color: {UI_COLORS['surface_bg']};
}}
QCalendarWidget QToolButton {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
}}
QCalendarWidget QMenu {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
}}
QCalendarWidget QSpinBox {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
}}
QCalendarWidget QAbstractItemView:enabled {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    selection-background-color: {UI_COLORS['accent_soft']};
    selection-color: {UI_COLORS['text_primary']};
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus, QFontComboBox:focus {{
    border: 1px solid {UI_COLORS['input_focus']};
}}
QCheckBox {{
    color: {UI_COLORS['text_secondary']};
    font-size: {font_size}px;
    spacing: 6px;
}}
QCheckBox::indicator:unchecked {{
    background-color: {UI_COLORS['input_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
    width: 12px;
    height: 12px;
}}
QCheckBox:focus::indicator:unchecked, QCheckBox::indicator:unchecked:hover {{
    border-color: {UI_COLORS['input_focus']};
}}
"""


@lru_cache(maxsize=16)
def getTaskActionButtonStyle(scale, role="default"):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    background = UI_COLORS["surface_bg"]
    hover_background = UI_COLORS["surface_alt_bg"]
    text = UI_COLORS["text_secondary"]
    border = UI_COLORS["border"]
    if role == "danger":
        background = UI_COLORS["danger_soft"]
        hover_background = _mix_hex_colors(UI_COLORS["danger_soft"], UI_COLORS["surface_alt_bg"], 0.28)
        text = UI_COLORS["danger"]
        border = UI_COLORS["danger"]
    return f"""
QPushButton {{
    background-color: {background};
    color: {text};
    border: 1px solid {border};
    border-radius: {radius['small']}px;
    font-size: {metrics['toolbar_font']}px;
    font-weight: 600;
    min-height: {max(24, metrics['column_button_height'] + 2)}px;
    padding: 0px 6px;
    font-family: {CLASSIC_UI_FONTS};
}}
QPushButton:hover {{
    background-color: {hover_background};
    border: 1px solid {UI_COLORS['danger'] if role == 'danger' else UI_COLORS['border_strong']};
}}
"""


def getTaskCardRadius(scale, compact=False):
    radius = getUiRadii(scale)["large"]
    return min(radius, round(8 * scale)) if compact and getActiveStylePreset() == "bento" else radius


@lru_cache(maxsize=256)
def getTaskCardStyle(scale, active=False, editing=False, archived=False, compact=False):
    profile = getStylePresetProfile()
    base_width = max(1, int(profile["card_border"]))
    border = UI_COLORS["border_strong"] if active or editing else UI_COLORS["border"]
    background = UI_COLORS["card_bg"]
    corner = getTaskCardRadius(scale, compact)
    if archived:
        background = UI_COLORS["surface_alt_bg"]
    if editing or not active:
        border = "transparent"
    return f"""
QWidget#kanban-task-item {{
    background-color: {background};
    color: {UI_COLORS['card_text']};
    border: {base_width}px solid {border};
    border-radius: {corner}px;
}}
QWidget#kanban-task-item:focus {{ border-color: {UI_COLORS['input_focus']}; }}
"""



@lru_cache(maxsize=128)
def getTaskContentSurfaceStyle(scale, editing=False, card_font_scale=DEFAULT_CARD_FONT_SCALE, preview=False):
    radius = getUiRadii(scale)
    typography = getCardTypography(card_font_scale)
    if editing or preview:
        surface = _mix_hex_colors(UI_COLORS["card_bg"], UI_COLORS["accent_soft"], 0.18)
        return f"""
QTextEdit {{
    background: {surface};
    color: {UI_COLORS['card_text']};
    border: 1px solid transparent;
    border-radius: 3px;
    selection-background-color: {UI_COLORS['accent_soft']};
    selection-color: {UI_COLORS['text_primary']};
    {classicUiFontRule()}
    font-size: {typography['viewer_body_font' if preview else 'body_font']}px;
}}
QTextEdit:focus {{ border-color: {UI_COLORS['input_focus']}; }}
"""
    return f"""
QTextEdit {{
    background-color: transparent;
    color: {UI_COLORS['card_text']};
    border: none;
    border-radius: {radius['small']}px;
    padding: 0;
    selection-background-color: {UI_COLORS['accent_soft']};
    selection-color: {UI_COLORS['text_primary']};
}}
QTextEdit[readOnly="true"], QAbstractScrollArea, QAbstractScrollArea > QWidget {{
    background-color: transparent;
    border: none;
}}
"""


def getMarkdownActionStyle(scale, *, menu=False, primary=False, disclosure=False):
    font_size = getMenuMetrics(scale)["toolbar_font"]
    fill = UI_COLORS["accent_soft"] if primary else "transparent"
    padding_right = 17 if menu else 7
    text = UI_COLORS["text_secondary" if disclosure else "text_primary"]
    selected = "transparent" if disclosure else UI_COLORS["accent_soft"]
    return f"""
QToolButton, QPushButton {{
    background: {fill};
    color: {text};
    border: 1px solid transparent;
    border-radius: 3px;
    padding: 2px {padding_right}px 2px 7px;
    min-height: {max(19, font_size + 4)}px;
    font-size: {font_size}px;
    font-weight: 600;
    {classicUiFontRule()}
}}
QToolButton:hover, QPushButton:hover {{ background: {UI_COLORS['surface_alt_bg']}; }}
QToolButton:focus, QPushButton:focus {{ border-color: {UI_COLORS['input_focus']}; }}
QPushButton:checked {{ background: {selected}; }}
QToolButton:disabled, QPushButton:disabled {{ color: {UI_COLORS['text_muted']}; }}
QToolButton::menu-indicator {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    right: 5px;
    width: 8px;
}}
"""


@lru_cache(maxsize=256)
def getTaskMetadataChipStyle(kind="neutral", card_font_scale=DEFAULT_CARD_FONT_SCALE):
    font_size = getCardTypography(card_font_scale)["card_meta_font"]
    fg = _mix_hex_colors(UI_COLORS["card_text"], UI_COLORS["card_bg"], 0.22)
    if kind in {"priority_high", "priority_urgent", "due_overdue", "due_today", "due_soon"}:
        fg = "#f3b59a" if isDarkColor(UI_COLORS["card_bg"]) else "#8a4a30"
    return f"""
QLabel {{
    color: {fg};
    background: transparent;
    border: none;
    padding: 0;
    font-size: {font_size}px;
    font-family: {CLASSIC_UI_FONTS};
    font-weight: 500;
}}
"""


def getAccentSwatchStyle(color="", selected=False):
    swatch = str(color or "").strip() or UI_COLORS["surface_bg"]
    border = UI_COLORS["text_primary"] if selected else UI_COLORS["border"]
    return f"""
QPushButton {{
    background-color: {swatch};
    border: 1px solid {border};
    border-radius: 9px;
}}
QPushButton:hover {{
    border: 1px solid {UI_COLORS['border_strong']};
}}
"""
#
## Names:
#
NAME_MAINWINDOW      = "mainwindow"
NAME_CATEGORYBUTTONS = "category_buttons"
NAME_DELTASKBTN      = "btn-kanban-item-del"
NAME_EDITTASKBTN     = "btn-kanban-item-edit"
NAME_COLUMNMENUBAR   = "col-menubar"
PREFIX_COLUMNMENUBAR = "menubar-"
PREFIX_TITLE         = "title-"
PREFIX_COLUMN        = "column-"
NAME_BOARDTITLEBAR   = "board-title-bar"

#
# Dimensions
DEF_X = 100
DEF_Y = 100
DEF_W = 1200
DEF_H = 800

#
#
DEF_COLUMNS          = ["todo", "in-progress", "paused", "done"]
