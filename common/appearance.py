"""Shared, Qt-independent appearance settings."""

DEFAULT_THEME = "terracotta"
THEME_OPTIONS = (DEFAULT_THEME, "cool gray", "black", "blueprint")

_RETIRED_THEMES = {
    "paper": "terracotta",
    "linen": "terracotta",
    "classic gtk": "cool gray",
    "matte": "black",
    "ash": "black",
    "harbor": "blueprint",
    "spruce": "blueprint",
}


def normalizeTheme(value):
    """Resolve saved theme names, including those from older profiles."""
    theme = value.strip().lower() if isinstance(value, str) else ""
    return theme if theme in THEME_OPTIONS else _RETIRED_THEMES.get(theme, DEFAULT_THEME)


DEFAULT_STYLE_PRESET = "classic gtk"

STYLE_PRESET_LABELS = {
    DEFAULT_STYLE_PRESET: "Classic GTK",
    "bento": "Bento",
}


def normalizeStylePreset(value):
    """Return a supported preset ID, using Classic GTK for older profiles."""
    preset = value.strip().lower() if isinstance(value, str) else ""
    return preset if preset in STYLE_PRESET_LABELS else DEFAULT_STYLE_PRESET
