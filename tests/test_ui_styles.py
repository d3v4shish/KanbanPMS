import os
import tempfile
import unittest

from ui.const import (
    DEFAULT_BOARD_HEADING_FONT_FAMILY,
    DEFAULT_CARD_FONT_SCALE,
    DEFAULT_STYLE_PRESET,
    DEFAULT_THEME,
    DEFAULT_UI_FONT_SCALE,
    DEFAULT_UI_TEXT_COLOR,
    UI_COLORS,
    THEMES,
    getAccentColorOptions,
    getBoardButtonStyle,
    getBoardDensitySelectorStyle,
    getBoardTitleStyle,
    getColorDialogStyle,
    getColumnTitleStyle,
    getColumnFrameStyle,
    getColumnMenuBarStyle,
    getMenuMetrics,
    getMenuBarStyle,
    getMessageBoxStyle,
    getPopupMenuStyle,
    getSelectableButtonStyle,
    getSidebarSectionLabelStyle,
    getStylePresetOptions,
    getTaskActionButtonStyle,
    getTaskContentSurfaceStyle,
    getThemeOptions,
    getTitleBarPalette,
    getUiRadii,
    setActiveBoardHeadingFontFamily,
    setActiveStylePreset,
    setActiveTheme,
    setActiveUiFontScale,
    setActiveUiTextColor,
)
from ui.VimiumHints import getHintLabelStyle, getHintPalette
from ui.utils import _resolveMarkdownImageSources, renderMarkdown


class UiStyleTests(unittest.TestCase):
    def tearDown(self):
        setActiveStylePreset(DEFAULT_STYLE_PRESET)
        setActiveUiFontScale(DEFAULT_UI_FONT_SCALE)
        setActiveUiTextColor(DEFAULT_UI_TEXT_COLOR)
        setActiveBoardHeadingFontFamily(DEFAULT_BOARD_HEADING_FONT_FAMILY)
        setActiveTheme(DEFAULT_THEME)

    def test_accent_palette_has_many_colors_plus_none(self):
        options = getAccentColorOptions()
        colors = [color for _label, color in options if color]
        self.assertEqual(options[0][1], "")
        self.assertGreaterEqual(len(colors), 40)

    def test_two_presets_share_layout_metrics_with_distinct_surfaces(self):
        self.assertEqual(getStylePresetOptions(), ["classic gtk", "bento"])
        setActiveStylePreset("classic gtk")
        gtk_metrics = getMenuMetrics(1.0)
        self.assertEqual(getUiRadii(1.0)["large"], 0)
        setActiveStylePreset("bento")
        bento_metrics = getMenuMetrics(1.0)
        self.assertGreater(getUiRadii(1.0)["large"], 0)
        self.assertGreater(bento_metrics["card_min_width"], gtk_metrics["card_min_width"])
        for key in ("category_font", "toolbar_height", "board_title_font", "column_padding_x"):
            self.assertEqual(bento_metrics[key], gtk_metrics[key])

    def test_four_palettes_supply_the_same_colors_to_both_layouts(self):
        self.assertEqual(getThemeOptions(), ["terracotta", "cool gray", "black", "blueprint"])
        self.assertEqual(list(THEMES), getThemeOptions())
        self.assertEqual(DEFAULT_THEME, "terracotta")

        def luminance(color):
            channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                      for c in channels]
            return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

        card_colors = ("#fffcf8", "#fcfcfb", "#161616", "#1d2b3e")
        pairs = (("card_text", "card_bg"), ("icon_accent", "card_bg"),
                 ("text_primary", "surface_bg"), ("text_secondary", "column_header_bg"),
                 ("text_muted", "sidebar_bg"), ("text_primary", "accent_soft"))
        for theme, card_color in zip(getThemeOptions(), card_colors):
            with self.subTest(theme=theme):
                setActiveTheme(theme)
                for layout in getStylePresetOptions():
                    setActiveStylePreset(layout)
                    self.assertEqual(UI_COLORS, THEMES[theme])
                    self.assertEqual(UI_COLORS["card_bg"], card_color)
                    self.assertIn(UI_COLORS["column_header_bg"], getColumnMenuBarStyle(1.0))
                for foreground, background in pairs:
                    low, high = sorted(luminance(UI_COLORS[key]) for key in (foreground, background))
                    self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5,
                                            f"{theme}: {foreground} on {background}")
        setActiveTheme("black")
        for role in ("app_bg", "sidebar_bg", "surface_bg"):
            self.assertEqual(UI_COLORS[role], "#000000")

    def test_classic_gtk_theme_and_layout_are_flat_and_preserve_existing_defaults(self):
        self.assertEqual(DEFAULT_STYLE_PRESET, "classic gtk")
        self.assertEqual(DEFAULT_UI_FONT_SCALE, 1.0)
        setActiveTheme("cool gray")
        setActiveStylePreset("classic gtk")
        self.assertEqual(UI_COLORS["app_bg"], "#eff2f5")
        self.assertEqual(UI_COLORS["accent"], "#4e6f9e")
        self.assertEqual(getUiRadii(1.0)["large"], 0)
        density_style = getBoardDensitySelectorStyle(1.0)
        self.assertIn("QComboBox#board-density-selector:focus", density_style)
        self.assertIn(UI_COLORS["input_focus"], density_style)

    def test_classic_gtk_renders_a_fading_shadow_on_toolbar_surfaces(self):
        from PyQt5.QtWidgets import QApplication
        from ui.KanbanApp import ToolbarSurface

        self.app = QApplication.instance() or QApplication([])
        setActiveStylePreset("classic gtk")
        for theme in ("cool gray", "blueprint"):
            with self.subTest(theme=theme):
                setActiveTheme(theme)
                toolbar = ToolbarSurface()
                toolbar.resize(80, 24)
                image = toolbar.grab().toImage()
                width, height = image.width(), image.height()
                edge = image.pixelColor(width // 2, height - 2)
                tail = image.pixelColor(width // 2, height - 1)
                self.assertLess(edge.lightness(), tail.lightness())
                self.assertEqual(toolbar.size().height(), 24)

    def test_classic_gtk_keeps_drag_boundaries_visible(self):
        for preset in ("classic gtk", "bento"):
            with self.subTest(preset=preset):
                setActiveStylePreset(preset)
                normal = getColumnFrameStyle("Review", 1.0)
                target = getColumnFrameStyle("Review", 1.0, drop_hovered=True)
                self.assertIn("border-bottom: 1px solid transparent;", normal)
                self.assertIn(f"border-bottom: 1px solid {UI_COLORS['drag_hovered']};", target)
                if preset == "bento":
                    self.assertIn('QFrame[kanbanColumn="true"]', normal)

    def test_classic_card_leading_title_retains_links_and_body(self):
        from common.globals import DEF_MD_SHEET
        from PyQt5.QtGui import QFont
        from PyQt5.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication([])
        setActiveStylePreset("classic gtk")
        for prefix, level in (("", 0), ("# ", 1)):
            with self.subTest(prefix=prefix):
                doc = renderMarkdown(
                    f"{prefix}[Release](https://example.test)\n\nReady for *review*.\n\n## Checklist\n\n- Keep notes",
                    css=DEF_MD_SHEET,
                )
                title = doc.firstBlock()
                title_format = title.begin().fragment().charFormat()
                self.assertEqual(title.text(), "Release")
                self.assertEqual(title.blockFormat().headingLevel(), level)
                self.assertEqual(title_format.anchorHref(), "https://example.test")
                self.assertEqual(title_format.fontFamily(), "Noto Sans")
                self.assertEqual(title_format.font().pixelSize(), 16 if prefix else 15)
                self.assertEqual(title_format.fontWeight(), QFont.DemiBold)
                body = title.next()
                self.assertEqual(body.begin().fragment().charFormat().font().pixelSize(), 15)
                section = body.next()
                self.assertEqual(section.begin().fragment().charFormat().font().pixelSize(), 16)
                self.assertIn(section.next().position(), doc.card_dash_positions)
                self.assertIn("Keep notes", doc.toPlainText())
        continued = renderMarkdown("First line\ncontinues on the next line.", css="")
        self.assertLess(continued.firstBlock().begin().fragment().charFormat().fontWeight(), QFont.Bold)

    def test_rendered_markdown_accents_and_checklists_in_all_palettes(self):
        from PyQt5.QtGui import QTextFormat
        from PyQt5.QtWidgets import QApplication

        from ui.const import _mix_hex_colors
        from ui.utils import _contrastRatio

        self.app = QApplication.instance() or QApplication([])
        markdown = (
            "# Release\n\nConfirm the **signature**.\n\n## Publishing\n\n"
            "- Review\n    - Nested detail\n    - [x] Nested check\n- [ ] Pending\n\n"
            "> Keep the previous build available until the rollout is complete.\n\n"
            "[Notes](https://example.test) · `make verify`"
        )
        for theme in getThemeOptions():
            setActiveTheme(theme)
            for preset in getStylePresetOptions():
                with self.subTest(theme=theme, preset=preset):
                    setActiveStylePreset(preset)
                    doc = renderMarkdown(markdown, css="")
                    doc.setTextWidth(190)
                    doc.size()
                    blocks = {}
                    block = doc.firstBlock()
                    while block.isValid():
                        blocks[block.text()] = block
                        block = block.next()
                    title = blocks["Release"].begin().fragment().charFormat()
                    section = blocks["Publishing"].begin().fragment().charFormat()
                    self.assertNotEqual(title.foreground().color(), section.foreground().color())
                    self.assertGreater(blocks["Nested detail"].blockFormat().indent(),
                                       blocks["Review"].blockFormat().indent())
                    complete = blocks["☑ Nested check"]
                    self.assertIsNone(complete.textList())
                    self.assertIsNone(blocks["☐ Pending"].textList())
                    self.assertEqual(complete.begin().fragment().charFormat().foreground().color().name(),
                                     UI_COLORS["success"])
                    quote = blocks["Keep the previous build available until the rollout is complete."]
                    self.assertEqual(doc.card_quote_positions, (quote.position(),))
                    self.assertGreater(quote.blockFormat().leftMargin(), 0)
                    self.assertGreater(quote.layout().lineCount(), 1)
                    final = blocks["Notes · make verify"]
                    contrast_surfaces = [
                        UI_COLORS["card_bg"], UI_COLORS["surface_alt_bg"],
                        _mix_hex_colors(UI_COLORS["card_bg"], UI_COLORS["accent_soft"], 0.18),
                    ]
                    fragments = final.begin()
                    link = fragments.fragment().charFormat()
                    self.assertEqual(link.anchorHref(), "https://example.test")
                    self.assertTrue(link.fontUnderline())
                    self.assertTrue(link.foreground().color().blue() > link.foreground().color().red())
                    while not fragments.atEnd():
                        fmt = fragments.fragment().charFormat()
                        if fmt.fontFixedPitch():
                            self.assertTrue(fmt.hasProperty(QTextFormat.BackgroundBrush))
                            self.assertEqual(fmt.background().color().name(), UI_COLORS["chip_bg"])
                        fragments += 1
                    for block in blocks.values():
                        fragments = block.begin()
                        while not fragments.atEnd():
                            fragment = fragments.fragment()
                            fmt = fragment.charFormat()
                            surfaces = ([fmt.background().color().name()]
                                        if fmt.hasProperty(QTextFormat.BackgroundBrush)
                                        and fmt.background().color().alpha() else contrast_surfaces)
                            for background in surfaces:
                                self.assertGreaterEqual(
                                    _contrastRatio(fmt.foreground().color().name(), background), 4.5,
                                    f"{theme} {fragment.text()} on {background}",
                                )
                            fragments += 1

    def test_editor_surface_uses_shared_ui_font(self):
        style = getTaskContentSurfaceStyle(1.0, editing=True, card_font_scale=DEFAULT_CARD_FONT_SCALE)
        self.assertIn('font-family: "Noto Sans"', style)
        self.assertNotIn("Yusei Magic", style)
        self.assertIn("font-size: 15px", style)

    def test_column_title_style_uses_shared_ui_font(self):
        style = getColumnTitleStyle(1.0)
        self.assertIn('font-family: "Noto Sans"', style)
        self.assertNotIn("monospace", style)

    def test_ui_font_scale_updates_menu_metrics(self):
        setActiveUiFontScale(1.0)
        base = getMenuMetrics(1.0)
        setActiveUiFontScale(1.25)
        larger = getMenuMetrics(1.0)
        self.assertGreater(larger["toolbar_font"], base["toolbar_font"])
        self.assertGreater(larger["board_title_font"], base["board_title_font"])

    def test_ui_text_color_override_and_board_heading_font_are_reflected(self):
        setActiveTheme("matte")
        setActiveUiTextColor("#123456")
        self.assertEqual(UI_COLORS["text_primary"], "#123456")
        self.assertNotEqual(UI_COLORS["text_secondary"], "#123456")
        setActiveBoardHeadingFontFamily("Arial")
        style = getBoardTitleStyle(1.0)
        self.assertIn('"Arial"', style)

    def test_board_and_column_titles_show_edit_affordance(self):
        board_style = getBoardTitleStyle(1.0)
        column_style = getColumnTitleStyle(1.0)
        self.assertIn("border-bottom: 1px dashed", board_style)
        self.assertIn("QLineEdit#title-edit-board:focus", board_style)
        self.assertIn(UI_COLORS["accent"], board_style)
        self.assertIn("border-bottom: 1px dashed", column_style)
        self.assertIn("QLineEdit#title-edit-column:focus", column_style)
        self.assertIn(UI_COLORS["accent"], column_style)

    def test_menu_sidebar_and_board_title_typography_is_readable_and_compact(self):
        metrics = getMenuMetrics(1.0)
        self.assertGreaterEqual(metrics["category_height"], 28)
        self.assertGreaterEqual(metrics["board_title_min_height"], 32)
        self.assertLessEqual(metrics["board_title_min_height"], 36)
        self.assertGreaterEqual(metrics["board_title_font"], 16)
        self.assertLessEqual(metrics["board_title_font"], 16)

        menu_bar_style = getMenuBarStyle(1.0)
        popup_style = getPopupMenuStyle(1.0)
        sidebar_style = getSelectableButtonStyle(1.0)
        section_style = getSidebarSectionLabelStyle(1.0)
        board_style = getBoardTitleStyle(1.0)

        self.assertIn("Noto Sans", menu_bar_style)
        self.assertIn("font-size: 13px", menu_bar_style)
        self.assertIn("font-weight: 650", popup_style)
        self.assertIn("font-weight: 500", sidebar_style)
        self.assertIn("font-weight: 500", section_style)
        self.assertIn("font-weight: 600", board_style)
        self.assertIn("padding: 2px 7px", board_style)

    def test_destructive_buttons_keep_red_boundaries(self):
        board_style = getBoardButtonStyle(1.0, role="danger")
        task_style = getTaskActionButtonStyle(1.0, role="danger")
        self.assertIn(UI_COLORS["danger"], board_style)
        self.assertIn(UI_COLORS["danger_soft"], board_style)
        self.assertIn(UI_COLORS["danger"], task_style)
        self.assertIn(UI_COLORS["danger_soft"], task_style)

    def test_native_title_bar_palette_tracks_theme_and_style_preset(self):
        setActiveTheme("paper")
        setActiveStylePreset(DEFAULT_STYLE_PRESET)
        default_palette = getTitleBarPalette()
        self.assertNotEqual(default_palette["background"], UI_COLORS["sidebar_bg"])
        self.assertEqual(default_palette["brand_text"], UI_COLORS["text_primary"])
        self.assertEqual(default_palette["border"], UI_COLORS["border_strong"])
        self.assertEqual(default_palette["context_text"], UI_COLORS["text_secondary"])
        self.assertEqual(default_palette["dot"], UI_COLORS["accent"])

        setActiveStylePreset("bento")
        bento_palette = getTitleBarPalette()
        self.assertEqual(bento_palette["background"], default_palette["background"])
        self.assertEqual(bento_palette["brand_text"], UI_COLORS["text_primary"])

    def test_popup_styles_follow_active_theme_colors(self):
        setActiveTheme("paper")
        message_style = getMessageBoxStyle(1.0)
        color_dialog_style = getColorDialogStyle(1.0)
        self.assertIn(UI_COLORS["panel_bg"], message_style)
        self.assertIn(UI_COLORS["text_primary"], message_style)
        self.assertIn(UI_COLORS["text_secondary"], message_style)
        self.assertIn(UI_COLORS["panel_bg"], color_dialog_style)
        self.assertIn(UI_COLORS["input_bg"], color_dialog_style)
        self.assertIn(UI_COLORS["text_primary"], color_dialog_style)

    def test_vim_hint_style_uses_contrasting_theme_palette(self):
        setActiveTheme("matte")
        dark_palette = getHintPalette()
        dark_style = getHintLabelStyle(1.0)
        self.assertEqual(dark_palette["background"], "#ffd84d")
        self.assertEqual(dark_palette["foreground"], "#111111")
        self.assertIn("font-weight: 900", dark_style)
        self.assertIn('font-family: "Iosevka"', dark_style)

        setActiveTheme("paper")
        light_palette = getHintPalette()
        light_style = getHintLabelStyle(1.0)
        self.assertEqual(light_palette["background"], "#101820")
        self.assertEqual(light_palette["foreground"], "#fff8dc")
        self.assertIn("border: 2px solid", light_style)

    def test_relative_image_sources_are_resolved_to_file_urls(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            base_path = os.path.join(temp_dir, "Later")
            os.makedirs(os.path.join(temp_dir, "_assets"), exist_ok=True)
            os.makedirs(base_path, exist_ok=True)
            html = '<p><img alt="Alt" src="../_assets/example.png"></p>'
            resolved = _resolveMarkdownImageSources(html, base_path=base_path)
            self.assertIn("file:///", resolved)
            self.assertIn("example.png", resolved)

    def test_viewer_markdown_uses_document_css_and_base_path(self):
        css = 'body { font-family: "Yusei Magic"; } h1 { font-family: "Input"; }'
        with tempfile.TemporaryDirectory() as temp_dir:
            base_path = os.path.join(temp_dir, "Later")
            os.makedirs(base_path, exist_ok=True)
            doc = renderMarkdown("# Title\n\nBody", css=css, base_path=base_path)
            self.assertIn('"Yusei Magic"', doc.defaultStyleSheet())
            self.assertIn('"Input"', doc.defaultStyleSheet())
            self.assertIn("font-weight: 700", doc.defaultStyleSheet())
            self.assertEqual(
                os.path.normpath(os.path.abspath(base_path)),
                os.path.normpath(doc.baseUrl().toLocalFile().rstrip("/\\")),
            )

        viewer_style = getTaskContentSurfaceStyle(1.0, editing=False, card_font_scale=DEFAULT_CARD_FONT_SCALE)
        self.assertNotIn('font-family: "Yusei Magic"', viewer_style)


if __name__ == "__main__":
    unittest.main()


from ui.const import getAdaptiveColumnWidth

class ColumnFitTests(unittest.TestCase):
    def tearDown(self):
        setActiveStylePreset(DEFAULT_STYLE_PRESET)

    def test_five_columns_fit_1080p_and_four_fit_scaled_desktop(self):
        for preset in getStylePresetOptions():
            setActiveStylePreset(preset)
            for viewport, count in ((1680, 5), (1280, 4)):
                width = getAdaptiveColumnWidth(viewport, count, 1.0, 8)
                self.assertGreaterEqual(width, 280)
                self.assertLessEqual(count * width + (count - 1) * 8, viewport)

    def test_extra_columns_scroll_at_readable_width(self):
        width = getAdaptiveColumnWidth(1280, 12, 1.0, 8)
        self.assertGreaterEqual(width, 280)
        self.assertGreater(width * 12 + 11 * 8, 1280)

    def test_invalid_or_tiny_viewport_keeps_readable_minimum(self):
        for viewport in (0, -20, 120):
            self.assertGreaterEqual(getAdaptiveColumnWidth(viewport, 4, 1.0, 8), 280)

class RenderedContentTests(unittest.TestCase):
    def test_inline_image_fits_and_restores_aspect_ratio(self):
        from PyQt5.QtGui import QImage, QTextDocument
        from PyQt5.QtCore import QUrl
        from ui.KanbanTask import MarkdownViewer
        viewer = MarkdownViewer()
        try:
            doc = QTextDocument(viewer)
            image = QImage(800, 400, QImage.Format_RGB32)
            doc.addResource(QTextDocument.ImageResource, QUrl('example.png'), image)
            doc.setHtml('<img src="example.png" width="800" height="400">')
            viewer.setDocument(doc)
            viewer._fitInlineImages(doc, 208)
            fmt = doc.begin().begin().fragment().charFormat().toImageFormat()
            self.assertLessEqual(fmt.width(), 200)
            self.assertAlmostEqual(fmt.width() / fmt.height(), 2)
            viewer._fitInlineImages(doc, 1000)
            fmt = doc.begin().begin().fragment().charFormat().toImageFormat()
            self.assertEqual(fmt.width(), 800)
        finally:
            viewer.deleteLater()

    def test_long_dialog_scrolls_without_hiding_its_action_row(self):
        from PyQt5.QtWidgets import QVBoxLayout, QLabel, QPushButton, QScrollArea, QApplication
        from ui.dialogs import ScreenSafeDialog
        dialog = ScreenSafeDialog()
        layout = QVBoxLayout(dialog)
        for index in range(40):
            layout.addWidget(QLabel(f'Field {index}', dialog))
        done = QPushButton('Done', dialog)
        layout.addWidget(done)
        try:
            dialog.show()
            QApplication.processEvents()
            self.assertTrue(dialog.findChildren(QScrollArea))
            self.assertIs(done.parent(), dialog)
            self.assertLessEqual(done.geometry().bottom(), dialog.height())
        finally:
            dialog.close()
            dialog.deleteLater()
