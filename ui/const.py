from functools import lru_cache

#
#
MINIMUM_SPLITTER_THRESHOLD = 200
SIDEBAR_OPEN_WIDTH = 160
SIDEBAR_CLOSED_WIDTH = 0
TARGET_COLUMN_COUNT_1080P = 5
MAX_EXPANSION_COLUMN_COUNT = 3
MIN_COLUMN_WIDTH = 280
MIN_CARD_WIDTH = 260
BOARD_BODY_MIN_HEIGHT = 120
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
DEFAULT_THEME = "matte"
DEFAULT_STYLE_PRESET = "default"
DEFAULT_UI_TEXT_COLOR = ""
DEFAULT_BOARD_HEADING_FONT_FAMILY = ""

STYLE_PRESETS = {
    "default": {
        "font_scale": 1.0,
        "spacing_scale": 1.0,
        "height_scale": 1.0,
        "card_width_scale": 1.0,
        "column_width_scale": 1.0,
        "radius_small": 2,
        "radius_medium": 2,
        "radius_large": 2,
        "radius_pill": 0,
        "toolbar_row_fill": "transparent",
        "toolbar_row_border": 0,
        "board_panel_fill": "panel_bg",
        "board_panel_border": 1,
        "board_header_fill": "transparent",
        "board_header_border": 1,
        "card_border": 1,
        "chip_pad_y": 2,
        "chip_pad_x": 6,
    },
    "compact": {
        "font_scale": 0.96,
        "spacing_scale": 0.82,
        "height_scale": 0.88,
        "card_width_scale": 0.94,
        "column_width_scale": 0.96,
        "radius_small": 0,
        "radius_medium": 0,
        "radius_large": 0,
        "radius_pill": 0,
        "toolbar_row_fill": "transparent",
        "toolbar_row_border": 0,
        "board_panel_fill": "panel_bg",
        "board_panel_border": 1,
        "board_header_fill": "transparent",
        "board_header_border": 1,
        "card_border": 1,
        "chip_pad_y": 1,
        "chip_pad_x": 5,
    },
    "comfortable": {
        "font_scale": 1.02,
        "spacing_scale": 1.15,
        "height_scale": 1.1,
        "card_width_scale": 1.03,
        "column_width_scale": 1.02,
        "radius_small": 6,
        "radius_medium": 8,
        "radius_large": 10,
        "radius_pill": 10,
        "toolbar_row_fill": "surface_bg",
        "toolbar_row_border": 1,
        "board_panel_fill": "panel_bg",
        "board_panel_border": 1,
        "board_header_fill": "transparent",
        "board_header_border": 1,
        "card_border": 1,
        "chip_pad_y": 3,
        "chip_pad_x": 8,
    },
    "lined": {
        "font_scale": 1.0,
        "spacing_scale": 1.0,
        "height_scale": 1.0,
        "card_width_scale": 1.0,
        "column_width_scale": 1.0,
        "radius_small": 0,
        "radius_medium": 0,
        "radius_large": 0,
        "radius_pill": 0,
        "toolbar_row_fill": "transparent",
        "toolbar_row_border": 1,
        "board_panel_fill": "panel_bg",
        "board_panel_border": 2,
        "board_header_fill": "transparent",
        "board_header_border": 2,
        "card_border": 2,
        "chip_pad_y": 2,
        "chip_pad_x": 6,
    },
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
        "chip_pad_y": 3,
        "chip_pad_x": 8,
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
    "matte": {
        "app_bg": "#1a1a1a",
        "sidebar_bg": "#171717",
        "panel_bg": "#1c1c1c",
        "surface_bg": "#1f1f1f",
        "surface_alt_bg": "#232323",
        "card_bg": "#222222",
        "card_text": "#e7e4df",
        "border": "#2c2c2c",
        "border_strong": "#373737",
        "text_primary": "#ece8e1",
        "text_secondary": "#b0b5b8",
        "text_muted": "#8b9195",
        "accent": "#8ea3a5",
        "accent_soft": "#252a2b",
        "danger": "#cb8478",
        "danger_soft": "#2a2221",
        "success": "#82a887",
        "chip_bg": "#222222",
        "chip_bg_muted": "#1e1e1e",
        "chip_border": "#313131",
        "input_bg": "#1d1d1d",
        "input_focus": "#a4b0b2",
        "drag_candidate": "#6d7377",
        "drag_hovered": "#848b8f",
        "drag_candidate_bg": "#202224",
        "drag_hovered_bg": "#242628",
        "icon_primary": "#ece8e1",
        "icon_muted": "#aab0b4",
        "icon_accent": "#b5c3c3",
        "icon_danger": "#d18b80",
        "icon_success": "#8db693",
    },
    "ash": {
        "app_bg": "#161616",
        "sidebar_bg": "#1a1a1a",
        "panel_bg": "#202020",
        "surface_bg": "#272727",
        "surface_alt_bg": "#2f2f2f",
        "card_bg": "#ece7df",
        "card_text": "#171717",
        "border": "#3b3b3b",
        "border_strong": "#5a5a5a",
        "text_primary": "#ededed",
        "text_secondary": "#c7c7c7",
        "text_muted": "#959595",
        "accent": "#b39b7b",
        "accent_soft": "#322b24",
        "danger": "#d09a9a",
        "danger_soft": "#402a2a",
        "success": "#97b093",
        "chip_bg": "#242424",
        "chip_bg_muted": "#1e1e1e",
        "chip_border": "#404040",
        "input_bg": "#242424",
        "input_focus": "#9a8468",
        "drag_candidate": "#ad9378",
        "drag_hovered": "#c2a58a",
        "drag_candidate_bg": "#27211c",
        "drag_hovered_bg": "#322923",
        "icon_primary": "#ededed",
        "icon_muted": "#c7c7c7",
        "icon_accent": "#b39b7b",
        "icon_danger": "#d09a9a",
        "icon_success": "#97b093",
    },
    "paper": {
        "app_bg": "#efede8",
        "sidebar_bg": "#e6e2db",
        "panel_bg": "#ddd8cf",
        "surface_bg": "#d4cec3",
        "surface_alt_bg": "#cbc3b6",
        "card_bg": "#fbf8f2",
        "card_text": "#1f1f1f",
        "border": "#8f887c",
        "border_strong": "#666055",
        "text_primary": "#23211d",
        "text_secondary": "#4e4a43",
        "text_muted": "#746f66",
        "accent": "#4e6a7f",
        "accent_soft": "#d3dce2",
        "danger": "#9b5454",
        "danger_soft": "#dec0c0",
        "success": "#51705e",
        "chip_bg": "#e5dfd3",
        "chip_bg_muted": "#ddd6ca",
        "chip_border": "#9f988b",
        "input_bg": "#f7f3ec",
        "input_focus": "#627d90",
        "drag_candidate": "#6d8ca3",
        "drag_hovered": "#7da0b7",
        "drag_candidate_bg": "#dbe5ea",
        "drag_hovered_bg": "#d1dde4",
        "icon_primary": "#23211d",
        "icon_muted": "#4e4a43",
        "icon_accent": "#4e6a7f",
        "icon_danger": "#9b5454",
        "icon_success": "#51705e",
    },
    "harbor": {
        "app_bg": "#11161b",
        "sidebar_bg": "#0d1216",
        "panel_bg": "#182029",
        "surface_bg": "#1f2a34",
        "surface_alt_bg": "#273645",
        "card_bg": "#f2efe9",
        "card_text": "#182029",
        "border": "#31414e",
        "border_strong": "#4b6274",
        "text_primary": "#eef3f6",
        "text_secondary": "#c1ccd4",
        "text_muted": "#7f909d",
        "accent": "#6e98b2",
        "accent_soft": "#20313d",
        "danger": "#c68575",
        "danger_soft": "#3c2522",
        "success": "#7da48f",
        "chip_bg": "#1b242d",
        "chip_bg_muted": "#151d24",
        "chip_border": "#38505f",
        "input_bg": "#17212a",
        "input_focus": "#85abc1",
        "drag_candidate": "#739bb3",
        "drag_hovered": "#89adc2",
        "drag_candidate_bg": "#1d2b36",
        "drag_hovered_bg": "#243543",
        "icon_primary": "#eef3f6",
        "icon_muted": "#c1ccd4",
        "icon_accent": "#6e98b2",
        "icon_danger": "#c68575",
        "icon_success": "#7da48f",
    },
    "terracotta": {
        "app_bg": "#f1e3d9",
        "sidebar_bg": "#e5d3c5",
        "panel_bg": "#dcc7b8",
        "surface_bg": "#ead8cc",
        "surface_alt_bg": "#f3e7dd",
        "card_bg": "#fbf4ee",
        "card_text": "#2d231d",
        "border": "#a78c7c",
        "border_strong": "#8e6f5e",
        "text_primary": "#2f241e",
        "text_secondary": "#6c5548",
        "text_muted": "#8f7668",
        "accent": "#9d674f",
        "accent_soft": "#ead3c8",
        "danger": "#b24f48",
        "danger_soft": "#f1d2d0",
        "success": "#627d67",
        "chip_bg": "#f3e4d9",
        "chip_bg_muted": "#ead8cb",
        "chip_border": "#b29483",
        "input_bg": "#fbf2eb",
        "input_focus": "#8f5d46",
        "drag_candidate": "#b07259",
        "drag_hovered": "#c48368",
        "drag_candidate_bg": "#eedbd0",
        "drag_hovered_bg": "#ebd1c3",
        "icon_primary": "#2f241e",
        "icon_muted": "#6c5548",
        "icon_accent": "#9d674f",
        "icon_danger": "#b24f48",
        "icon_success": "#627d67",
    },
    "spruce": {
        "app_bg": "#101613",
        "sidebar_bg": "#0d1210",
        "panel_bg": "#171f1b",
        "surface_bg": "#1e2823",
        "surface_alt_bg": "#27332d",
        "card_bg": "#eef1ea",
        "card_text": "#19221d",
        "border": "#304038",
        "border_strong": "#475a50",
        "text_primary": "#e9f0eb",
        "text_secondary": "#c0cbc4",
        "text_muted": "#7e8d84",
        "accent": "#739287",
        "accent_soft": "#1a2a26",
        "danger": "#b97a70",
        "danger_soft": "#37231f",
        "success": "#89a382",
        "chip_bg": "#1b241f",
        "chip_bg_muted": "#141c18",
        "chip_border": "#395047",
        "input_bg": "#16201b",
        "input_focus": "#89a99c",
        "drag_candidate": "#7ba195",
        "drag_hovered": "#91b7aa",
        "drag_candidate_bg": "#1b2924",
        "drag_hovered_bg": "#22322c",
        "icon_primary": "#e9f0eb",
        "icon_muted": "#c0cbc4",
        "icon_accent": "#739287",
        "icon_danger": "#b97a70",
        "icon_success": "#89a382",
    },
    "linen": {
        "app_bg": "#f5f1e8",
        "sidebar_bg": "#ece5d9",
        "panel_bg": "#e6ddd0",
        "surface_bg": "#f0e8dc",
        "surface_alt_bg": "#f8f2e8",
        "card_bg": "#fff9f0",
        "card_text": "#29231c",
        "border": "#b1a392",
        "border_strong": "#968574",
        "text_primary": "#2b241d",
        "text_secondary": "#66584b",
        "text_muted": "#8a7d72",
        "accent": "#5f7d8b",
        "accent_soft": "#dfe8ec",
        "danger": "#a8615b",
        "danger_soft": "#edd4d2",
        "success": "#607a68",
        "chip_bg": "#f3ebdf",
        "chip_bg_muted": "#e8dfd1",
        "chip_border": "#b9aa98",
        "input_bg": "#fff8ee",
        "input_focus": "#6d8794",
        "drag_candidate": "#72909f",
        "drag_hovered": "#89a7b5",
        "drag_candidate_bg": "#dde8ec",
        "drag_hovered_bg": "#d5e2e7",
        "icon_primary": "#2b241d",
        "icon_muted": "#66584b",
        "icon_accent": "#5f7d8b",
        "icon_danger": "#a8615b",
        "icon_success": "#607a68",
    },
    "blueprint": {
        "app_bg": "#0c1320",
        "sidebar_bg": "#091018",
        "panel_bg": "#121b2a",
        "surface_bg": "#172335",
        "surface_alt_bg": "#1f2f46",
        "card_bg": "#eef4ff",
        "card_text": "#152131",
        "border": "#27394f",
        "border_strong": "#3d5673",
        "text_primary": "#eef4ff",
        "text_secondary": "#c0cede",
        "text_muted": "#8193a9",
        "accent": "#6f9aca",
        "accent_soft": "#16283b",
        "danger": "#bd7d83",
        "danger_soft": "#332129",
        "success": "#739c87",
        "chip_bg": "#162131",
        "chip_bg_muted": "#101a28",
        "chip_border": "#314661",
        "input_bg": "#132032",
        "input_focus": "#86a5c4",
        "drag_candidate": "#7aa5d1",
        "drag_hovered": "#90b8de",
        "drag_candidate_bg": "#18283b",
        "drag_hovered_bg": "#1e3148",
        "icon_primary": "#eef4ff",
        "icon_muted": "#c0cede",
        "icon_accent": "#6f9aca",
        "icon_danger": "#bd7d83",
        "icon_success": "#739c87",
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


def _board_heading_font_stack():
    families = []
    custom_family = _sanitize_font_family(ACTIVE_BOARD_HEADING_FONT_FAMILY)
    if custom_family:
        families.append(custom_family)
    families.extend(["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"])
    ordered = []
    seen = set()
    for family in families:
        key = family.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(_quoted_font_family(family))
    return ", ".join(ordered)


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
    return list(THEMES.keys())


def getActiveTheme():
    return ACTIVE_THEME


def getStylePresetOptions():
    return list(STYLE_PRESETS.keys())


def getActiveStylePreset():
    return ACTIVE_STYLE_PRESET


def getActiveUiFontScale():
    return ACTIVE_UI_FONT_SCALE


def getActiveUiTextColor():
    return ACTIVE_UI_TEXT_COLOR


def getActiveBoardHeadingFontFamily():
    return ACTIVE_BOARD_HEADING_FONT_FAMILY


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
        getScaleIndicatorStyle,
        getSidebarActionButtonStyle,
        getSidebarSectionLabelStyle,
        getTitleBarPalette,
        getThemeChipStyle,
        getToolbarInputStyle,
        getPanelContainerStyle,
        getSidebarContainerStyle,
        getBoardButtonStyle,
        getBoardMenuButtonStyle,
        getBoardHeaderStyle,
        getBoardContainerStyle,
        getColumnFrameStyle,
        getBoardTitleStyle,
        getChipStyle,
        getSummaryChipStyle,
        getPopupMenuStyle,
        getColumnMenuBarStyle,
        getColumnTitleStyle,
        getTaskEditorInputStyle,
        getTaskActionButtonStyle,
        getTaskCardStyle,
        getTaskContentSurfaceStyle,
        getTaskMetadataChipStyle,
        getMessageBoxStyle,
        getColorDialogStyle,
        getMenuStripContainerStyle,
        getMenuStripButtonStyle,
    ):
        fn.cache_clear()


def setActiveTheme(theme_name):
    global ACTIVE_THEME
    selected = str(theme_name).strip().lower()
    if selected not in THEMES:
        selected = DEFAULT_THEME
    ACTIVE_THEME = selected
    _rebuildUiColors()
    clearStyleCaches()
    return ACTIVE_THEME


def setActiveStylePreset(style_preset):
    global ACTIVE_STYLE_PRESET
    selected = str(style_preset).strip().lower()
    if selected not in STYLE_PRESETS:
        selected = DEFAULT_STYLE_PRESET
    ACTIVE_STYLE_PRESET = selected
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
    font_scale = profile["font_scale"] * getActiveUiFontScale()
    spacing_scale = profile["spacing_scale"]
    height_scale = profile["height_scale"]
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
        "board_header_padding_y": max(4, _scaled(5 * min(scale, 1.05), spacing_scale)),
        "board_header_spacing": max(5, _scaled(7 * scale, spacing_scale)),
        "column_button_font": max(10, _scaled(10.5 * scale, font_scale)),
        "column_button_height": max(22, _scaled(29 * scale, height_scale)),
        "column_title_font": max(13, _scaled(14.5 * scale, font_scale)),
        "column_padding_x": max(8, _scaled(12 * scale, spacing_scale)),
        "column_padding_y": max(5, _scaled(7 * scale, spacing_scale)),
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
        "body_font": max(12, int(round(15 * card_scale))),
        "body_line": max(18, int(round(20 * card_scale))),
        "meta_font": max(10, int(round(10 * card_scale))),
        "editor_font": max(11, int(round(14 * card_scale))),
        "editor_line": max(18, int(round(20 * card_scale))),
    }


def getColumnAccentColor(title):
    normalized = (title or "").strip().lower()
    if "todo" in normalized:
        return "#6f7579"
    if "reject" in normalized:
        return "#9a6257"
    if "progress" in normalized:
        return "#7f7566"
    if "complete" in normalized or "done" in normalized:
        return "#5d7260"
    if "review" in normalized:
        return "#767d83"
    if "block" in normalized:
        return "#7f7566"
    return UI_COLORS["border_strong"]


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


@lru_cache(maxsize=32)
def getSelectableButtonStyle(scale, selected=False):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    if selected:
        background = UI_COLORS["surface_alt_bg"]
        color = UI_COLORS["text_primary"]
        border = f"1px solid {UI_COLORS['border_strong']}"
        font_size = metrics["category_font"] + 1
    else:
        background = "transparent"
        color = UI_COLORS["text_secondary"]
        border = "1px solid transparent"
        font_size = metrics["category_font"]
    return f"""
QPushButton {{
    background-color: {background};
    color: {color};
    border: {border};
    border-radius: {radius['medium']}px;
    padding: {metrics['category_padding_y']}px {metrics['category_padding_x']}px;
    font-size: {font_size}px;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
    min-height: {metrics['category_height']}px;
    font-weight: 700;
    text-align: left;
}}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border']};
}}
"""


@lru_cache(maxsize=32)
def getTopToolbarButtonStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    return f"""
QPushButton {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['pill']}px;
    padding: {metrics['toolbar_padding_y']}px {max(12, metrics['toolbar_padding_x'])}px;
    font-size: {metrics['toolbar_font']}px;
    font-weight: 700;
    min-height: {metrics['toolbar_height']}px;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
QPushButton:checked {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['text_primary']};
}}
QPushButton:pressed {{
    background-color: {UI_COLORS['panel_bg']};
}}
"""


@lru_cache(maxsize=32)
def getIconToolbarButtonStyle(scale, active=False, emphasized=False):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    background = "transparent" if not active else UI_COLORS["surface_alt_bg"]
    border = "transparent" if not active else UI_COLORS["text_primary"]
    color = UI_COLORS["text_secondary"] if not active else UI_COLORS["text_primary"]
    if emphasized:
        background = UI_COLORS["surface_alt_bg"]
        border = UI_COLORS["border"]
        color = UI_COLORS["text_primary"]
    button_size = max(22, int(round(metrics["toolbar_height"] - (6 * clampMenuScale(scale)))))
    return f"""
QPushButton {{
    background-color: {background};
    color: {color};
    border: 1px solid {border};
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


@lru_cache(maxsize=32)
def getScaleIndicatorStyle(scale):
    metrics = getMenuMetrics(scale)
    return f"""
QLabel {{
    color: {UI_COLORS['text_muted']};
    font-size: {max(10, metrics['toolbar_font'] - 1)}px;
    font-weight: 600;
    padding: 0px 8px;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
"""


@lru_cache(maxsize=16)
def getSidebarActionButtonStyle(scale, role="default"):
    radius = getUiRadii(scale)
    bg = UI_COLORS["surface_bg"]
    border = UI_COLORS["border"]
    color = UI_COLORS["text_primary"]
    if role == "primary":
        bg = UI_COLORS["accent_soft"]
        border = UI_COLORS["accent"]
    elif role == "danger":
        bg = UI_COLORS["danger_soft"]
        border = UI_COLORS["danger"]
        color = UI_COLORS["danger"]
    return f"""
QPushButton {{
    background-color: {bg};
    color: {color};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    min-width: {max(34, int(round(38 * clampMenuScale(scale))))}px;
    max-width: {max(34, int(round(38 * clampMenuScale(scale))))}px;
    min-height: {max(34, int(round(38 * clampMenuScale(scale))))}px;
    max-height: {max(34, int(round(38 * clampMenuScale(scale))))}px;
    padding: 0px;
    font-size: {max(15, int(round(16 * clampMenuScale(scale))))}px;
    font-weight: 700;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    border: 1px solid {UI_COLORS['border_strong']};
    background-color: {UI_COLORS['surface_alt_bg']};
}}
"""


@lru_cache(maxsize=16)
def getSidebarSectionLabelStyle(scale):
    return f"""
QLabel {{
    color: {UI_COLORS['text_muted']};
    font-size: {max(10, int(round(11.5 * clampMenuScale(scale))))}px;
    font-weight: 800;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
    padding: {max(4, int(round(5 * clampMenuScale(scale))))}px 2px {max(3, int(round(4 * clampMenuScale(scale))))}px 2px;
}}
"""


@lru_cache(maxsize=16)
def getSidebarBrandStyle(scale):
    return f"""
QLabel {{
    color: {UI_COLORS['text_primary']};
    font-size: {max(11, int(round(12 * clampMenuScale(scale))))}px;
    font-weight: 800;
    letter-spacing: 1.1px;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
    padding: 1px 2px 7px 2px;
    border-bottom: 1px solid {UI_COLORS['border']};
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
def getThemeChipStyle(scale, checked=False):
    radius = getUiRadii(scale)
    bg = UI_COLORS["surface_bg"] if not checked else UI_COLORS["surface_alt_bg"]
    border = UI_COLORS["border"] if not checked else UI_COLORS["text_primary"]
    color = UI_COLORS["text_secondary"] if not checked else UI_COLORS["text_primary"]
    return f"""
QPushButton {{
    background-color: {bg};
    color: {color};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    padding: {max(5, int(round(6 * clampMenuScale(scale))))}px {max(12, int(round(14 * clampMenuScale(scale))))}px;
    font-size: {max(10, int(round(11 * clampMenuScale(scale))))}px;
    font-weight: 700;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
"""


@lru_cache(maxsize=16)
def getMenuStripContainerStyle(scale):
    profile = getStylePresetProfile()
    radius = getUiRadii(scale)
    fill = _styleColor(profile["toolbar_row_fill"])
    border_width = max(0, int(profile["toolbar_row_border"]))
    border_rule = "none" if border_width <= 0 else f"{border_width}px solid {UI_COLORS['border']}"
    return (
        f"background-color: {fill}; "
        f"border: {border_rule}; "
        f"border-radius: {radius['medium']}px;"
    )


@lru_cache(maxsize=32)
def getMenuStripButtonStyle(scale, active=False):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    background = UI_COLORS["surface_bg"] if active else "transparent"
    border = UI_COLORS["border_strong"] if active else "transparent"
    color = UI_COLORS["text_primary"] if active else UI_COLORS["text_secondary"]
    return f"""
QToolButton {{
    background-color: {background};
    color: {color};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    padding: {max(4, metrics['toolbar_padding_y'] - 1)}px {max(12, metrics['toolbar_padding_x'])}px;
    font-size: {max(12, metrics['toolbar_font'] + 1)}px;
    font-weight: 750;
    min-height: {metrics['toolbar_height']}px;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
}}
QToolButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
QToolButton::menu-indicator {{
    image: none;
    width: 0px;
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
    font_size = max(11, int(round(12 * clampMenuScale(scale))))
    return f"""
QDialog {{
    background-color: {UI_COLORS['app_bg']};
    color: {UI_COLORS['text_primary']};
    font-family: "Inter", "Helvetica Neue", "Arial";
    font-size: {font_size}px;
}}
QLabel {{ color: {UI_COLORS['text_secondary']}; background: transparent; }}
QGroupBox {{
    color: {UI_COLORS['text_primary']};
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
QDialogButtonBox QPushButton:hover {{ background-color: {UI_COLORS['surface_alt_bg']}; border-color: {UI_COLORS['border_strong']}; }}
QTableWidget {{ background-color: {UI_COLORS['surface_bg']}; color: {UI_COLORS['text_primary']}; border: 1px solid {UI_COLORS['border']}; gridline-color: {UI_COLORS['border']}; }}
QHeaderView::section {{ background-color: {UI_COLORS['surface_alt_bg']}; color: {UI_COLORS['text_secondary']}; border: none; border-bottom: 1px solid {UI_COLORS['border']}; padding: 5px; font-weight: 700; }}
"""


@lru_cache(maxsize=32)
def getToolbarInputStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    return f"""
QLineEdit {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['medium']}px;
    padding: {metrics['toolbar_padding_y']}px {metrics['toolbar_padding_x']}px;
    font-size: {metrics['toolbar_font']}px;
    min-height: {metrics['toolbar_height']}px;
    selection-background-color: {UI_COLORS['border_strong']};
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
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QScrollArea {{
    background-color: {UI_COLORS['app_bg']};
    border: none;
}}
"""


@lru_cache(maxsize=2)
def getSidebarContainerStyle():
    return f"background-color: {UI_COLORS['sidebar_bg']}; border-right: 1px solid {UI_COLORS['border']};"


@lru_cache(maxsize=16)
def getBoardButtonStyle(scale, role="default"):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    background = "transparent"
    hover_background = UI_COLORS["surface_alt_bg"]
    border = UI_COLORS["border"]
    text = UI_COLORS["text_secondary"]
    if role == "accent":
        border = UI_COLORS["border_strong"]
        text = UI_COLORS["text_secondary"]
    elif role == "danger":
        background = UI_COLORS["danger_soft"]
        hover_background = _mix_hex_colors(UI_COLORS["danger_soft"], UI_COLORS["surface_alt_bg"], 0.28)
        border = UI_COLORS["danger"]
        text = UI_COLORS["danger"]
    return f"""
QPushButton#kanban-board-button {{
    background-color: {background};
    color: {text};
    border: 1px solid {border};
    border-radius: {radius['small']}px;
    padding: 0px;
    font-size: {metrics['board_button_font']}px;
    font-weight: 600;
}}
QPushButton#kanban-board-button:hover {{
    background-color: {hover_background};
    border: 1px solid {UI_COLORS['danger'] if role == 'danger' else UI_COLORS['border_strong']};
}}
"""


@lru_cache(maxsize=16)
def getBoardMenuButtonStyle(scale):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    return f"""
QToolButton#kanban-board-menu-button {{
    background-color: transparent;
    color: {UI_COLORS['text_secondary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 0px;
    font-size: {metrics['board_menu_font']}px;
    font-weight: 700;
}}
QToolButton#kanban-board-menu-button:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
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
    border-bottom: {border_width}px solid {UI_COLORS['border']};
}}
QWidget#board-title-bar[collapsed="true"] {{
    background-color: {fill};
    border-color: {UI_COLORS['border']};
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
    if drop_candidate:
        background = UI_COLORS["drag_candidate_bg"]
        border_color = UI_COLORS["drag_candidate"]
    if drop_hovered:
        background = UI_COLORS["drag_hovered_bg"]
        border_color = UI_COLORS["drag_hovered"]
        border_width = 1
    left_rule = f"border-left: {border_width}px solid {border_color};"
    return f"""
QFrame {{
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
    hint_border = _mix_hex_colors(UI_COLORS["text_secondary"], UI_COLORS["app_bg"], 0.35)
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
    border-bottom: 1px dashed {hint_border};
}}
QLabel#title-label-board:hover {{
    background-color: {hover_fill};
    border-bottom: 1px dashed {UI_COLORS['accent']};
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


@lru_cache(maxsize=32)
def getChipStyle(scale, muted=False, accent=False):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    profile = getStylePresetProfile()
    color = UI_COLORS["text_secondary"] if muted else UI_COLORS["text_primary"]
    border = UI_COLORS["chip_border"]
    if accent:
        color = UI_COLORS["accent"]
        border = UI_COLORS["accent"]
    bg = UI_COLORS["chip_bg_muted"] if muted else UI_COLORS["chip_bg"]
    return f"""
QLabel {{
    color: {color};
    background-color: {bg};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    padding: {profile['chip_pad_y']}px {profile['chip_pad_x']}px;
    font-size: {max(9, int(round(metrics['board_button_font'] * 0.9)))}px;
    font-weight: 700;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
"""


@lru_cache(maxsize=32)
def getSummaryChipStyle(scale, kind="total"):
    metrics = getMenuMetrics(scale)
    radius = getUiRadii(scale)
    profile = getStylePresetProfile()
    base_color = UI_COLORS["accent"]
    background = UI_COLORS["accent_soft"]
    if kind == "done":
        base_color = UI_COLORS["success"]
        background = _mix_hex_colors(UI_COLORS["panel_bg"], base_color, 0.18)
    elif kind == "blocked":
        base_color = UI_COLORS["danger"]
        background = UI_COLORS["danger_soft"]
    elif kind == "total":
        background = UI_COLORS["accent_soft"]
    else:
        base_color = UI_COLORS["text_secondary"]
        background = UI_COLORS["chip_bg_muted"]
    text = _mix_hex_colors(base_color, UI_COLORS["text_primary"], 0.55)
    border = _mix_hex_colors(base_color, UI_COLORS["border"], 0.35)
    return f"""
QLabel {{
    color: {text};
    background-color: {background};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    padding: {profile['chip_pad_y']}px {max(profile['chip_pad_x'], 8)}px;
    font-size: {max(9, int(round(metrics['board_button_font'] * 0.92)))}px;
    font-weight: 700;
    letter-spacing: 0.3px;
    font-family: "Inter", "Helvetica Neue", "Arial";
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
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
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
    accent = str(accent_color or "").strip()
    left_width = 1
    left_color = UI_COLORS["border"]
    if accent:
        left_width = max(3, int(round(4 * clampMenuScale(scale))))
        left_color = accent
    return f"""
QWidget#col-menubar {{
    background-color: {UI_COLORS['panel_bg']};
    border-top: 1px solid {UI_COLORS['border']};
    border-right: 1px solid {UI_COLORS['border']};
    border-bottom: 1px solid {UI_COLORS['border']};
    border-left: {left_width}px solid {left_color};
    border-top-left-radius: {radius['small']}px;
    border-top-right-radius: {radius['small']}px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QPushButton {{
    min-height: {metrics['column_button_height']}px;
    min-width: {max(42, int(round(46 * clampMenuScale(scale))))}px;
    padding: 0px {max(8, metrics['column_padding_x'])}px;
    font-size: {metrics['column_button_font']}px;
    color: {UI_COLORS['text_secondary']};
    background-color: transparent;
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    font-weight: 700;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    background-color: {UI_COLORS['surface_alt_bg']};
    border: 1px solid {UI_COLORS['border_strong']};
}}
QPushButton[actionRole="primary"] {{
    color: {UI_COLORS['text_primary']};
    background-color: {UI_COLORS['accent_soft']};
    border-color: {UI_COLORS['accent']};
}}
QPushButton[actionRole="danger"] {{
    color: {UI_COLORS['danger']};
    background-color: {UI_COLORS['danger_soft']};
    border-color: {UI_COLORS['danger']};
}}
QPushButton[actionRole="danger"]:hover {{
    background-color: {_mix_hex_colors(UI_COLORS['danger_soft'], UI_COLORS['surface_alt_bg'], 0.28)};
    border-color: {UI_COLORS['danger']};
}}
"""


@lru_cache(maxsize=16)
def getColumnTitleStyle(scale):
    metrics = getMenuMetrics(scale)
    hint_border = _mix_hex_colors(UI_COLORS["text_secondary"], UI_COLORS["app_bg"], 0.35)
    hover_fill = _mix_hex_colors(UI_COLORS["accent_soft"], UI_COLORS["surface_bg"], 0.35)
    return f"""
QStackedWidget#title-column {{
    background: transparent;
}}
QLabel#title-label-column, QLineEdit#title-edit-column {{
    color: {UI_COLORS['text_primary']};
    font-size: {metrics['column_title_font']}px;
    font-weight: 700;
    background: transparent;
    padding: 0px 0px 1px 0px;
    letter-spacing: 0px;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
}}
QLabel#title-label-column {{
    border: none;
    border-bottom: 1px dashed {hint_border};
}}
QLabel#title-label-column:hover {{
    background-color: {hover_fill};
    border-bottom: 1px dashed {UI_COLORS['accent']};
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
    font_size = max(10, int(round(10 * clampMenuScale(scale))))
    return f"""
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QFontComboBox {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border']};
    border-radius: {radius['small']}px;
    padding: 4px 7px;
    font-size: {font_size}px;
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
    selection-background-color: {UI_COLORS['border_strong']};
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
    font-size: {max(10, metrics['column_button_font'])}px;
    font-weight: 600;
    min-height: {max(24, metrics['column_button_height'] + 2)}px;
    padding: 0px 6px;
    font-family: "Inter", "Helvetica Neue", "Arial";
}}
QPushButton:hover {{
    background-color: {hover_background};
    border: 1px solid {UI_COLORS['danger'] if role == 'danger' else UI_COLORS['border_strong']};
}}
"""


@lru_cache(maxsize=256)
def getTaskCardStyle(scale, active=False, editing=False, archived=False, accent_color=""):
    radius = getUiRadii(scale)
    profile = getStylePresetProfile()
    base_width = max(1, int(profile["card_border"]))
    border = UI_COLORS["border_strong"] if active or editing else UI_COLORS["border"]
    background = UI_COLORS["card_bg"] if not archived else "#1f1f1f"
    text = UI_COLORS["card_text"] if not archived else UI_COLORS["text_muted"]
    return f"""
background-color: {background};
color: {text};
border: {base_width}px solid {border};
border-left: {base_width}px solid {border};
border-radius: {radius['large']}px;
"""


@lru_cache(maxsize=128)
def getTaskContentSurfaceStyle(scale, editing=False, card_font_scale=DEFAULT_CARD_FONT_SCALE):
    radius = getUiRadii(scale)
    profile = getStylePresetProfile()
    padding_y = max(1, int(round(2 * clampMenuScale(scale) * profile["spacing_scale"])))
    padding_x = max(1, int(round(1 * clampMenuScale(scale) * profile["spacing_scale"])))
    card_scale = clampCardFontScale(card_font_scale)
    typography = getCardTypography(card_scale)
    if editing:
        font_rules = """
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
"""
        if abs(card_scale - DEFAULT_CARD_FONT_SCALE) > 0.001 or abs(getActiveUiFontScale() - DEFAULT_UI_FONT_SCALE) > 0.001:
            font_rules += f"""
    font-size: {typography['editor_font']}px;
    line-height: {typography['editor_line']}px;
"""
        else:
            font_rules += """
    font-size: 16px;
    line-height: 18px;
"""
        return f"""
QTextEdit {{
    background-color: {UI_COLORS['input_bg']};
    color: {UI_COLORS['card_text']};
    border: 1px solid {UI_COLORS['input_focus']};
    border-radius: {radius['small']}px;
    padding: {padding_y}px {padding_x}px;
    selection-background-color: {UI_COLORS['border_strong']};
    selection-color: {UI_COLORS['text_primary']};
{font_rules}
}}
QTextEdit[readOnly="true"] {{
    background-color: transparent;
    border: none;
}}
QAbstractScrollArea {{
    background-color: transparent;
    border: none;
}}
QAbstractScrollArea > QWidget {{
    background-color: transparent;
}}
"""
    return f"""
QTextEdit {{
    background-color: transparent;
    color: {UI_COLORS['card_text']};
    border: none;
    border-radius: {radius['small']}px;
    padding: {padding_y}px {padding_x}px;
    selection-background-color: {UI_COLORS['border_strong']};
    selection-color: {UI_COLORS['text_primary']};
}}
QTextEdit[readOnly="true"] {{
    background-color: transparent;
    border: none;
}}
QAbstractScrollArea {{
    background-color: transparent;
    border: none;
}}
QAbstractScrollArea > QWidget {{
    background-color: transparent;
}}
"""


@lru_cache(maxsize=256)
def getTaskMetadataChipStyle(scale, kind="neutral", archived=False, card_font_scale=DEFAULT_CARD_FONT_SCALE):
    radius = getUiRadii(scale)
    card_scale = clampCardFontScale(card_font_scale)
    if abs(card_scale - DEFAULT_CARD_FONT_SCALE) > 0.001 or abs(getActiveUiFontScale() - DEFAULT_UI_FONT_SCALE) > 0.001:
        font_size = max(10, getCardTypography(card_scale)["meta_font"])
    else:
        font_size = max(10, int(round(getMenuMetrics(scale)["board_button_font"] * 0.95)))
    if archived:
        fg = "#7f7f87"
        bg = "#16161a"
        border = "#313139"
    elif kind == "priority_urgent":
        fg = "#ffd7d7"
        bg = "#3a181c"
        border = "#7a3038"
    elif kind == "priority_high":
        fg = "#ffe8d0"
        bg = "#3f2818"
        border = "#7c4f2e"
    elif kind == "priority_medium":
        fg = "#e1e7ff"
        bg = "#242a43"
        border = "#4b5b95"
    elif kind == "priority_low":
        fg = "#d8f3de"
        bg = "#1e3024"
        border = "#41684d"
    elif kind == "due":
        fg = "#d7ecff"
        bg = "#1d2f42"
        border = "#436a90"
    elif kind == "due_upcoming":
        fg = "#dcecff"
        bg = "#233245"
        border = "#507092"
    elif kind == "due_soon":
        fg = "#ffeccc"
        bg = "#42311f"
        border = "#836240"
    elif kind == "due_today":
        fg = "#ffd9c2"
        bg = "#442717"
        border = "#8b4f2b"
    elif kind == "due_overdue":
        fg = "#ffd5d8"
        bg = "#421a20"
        border = "#82313c"
    elif kind == "tag":
        fg = UI_COLORS["text_primary"]
        bg = UI_COLORS["chip_bg"]
        border = UI_COLORS["chip_border"]
    elif kind == "archived":
        fg = UI_COLORS["text_muted"]
        bg = UI_COLORS["chip_bg_muted"]
        border = UI_COLORS["border"]
    else:
        fg = UI_COLORS["text_primary"]
        bg = UI_COLORS["chip_bg"]
        border = UI_COLORS["chip_border"]
    return f"""
QLabel {{
    color: {fg};
    background-color: {bg};
    border: 1px solid {border};
    border-radius: {radius['pill']}px;
    padding: 2px 6px;
    font-size: {font_size}px;
    font-weight: 600;
    font-family: "Segoe UI Variable Text", "Inter", "Helvetica Neue", "Arial";
}}
"""


def getAccentPickerButtonStyle(color="", active=False):
    swatch = str(color or "").strip() or UI_COLORS["surface_bg"]
    border = swatch if color else UI_COLORS["border"]
    background = swatch if color else UI_COLORS["surface_bg"]
    hover_border = swatch if color else UI_COLORS["border_strong"]
    return f"""
QPushButton {{
    background-color: {background};
    border: 1px solid {border};
    border-radius: 8px;
}}
QPushButton:hover {{
    border: 1px solid {hover_border};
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
