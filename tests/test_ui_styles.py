import os
import tempfile
import unittest

from ui.const import (
    DEFAULT_BOARD_HEADING_FONT_FAMILY,
    DEFAULT_CARD_FONT_SCALE,
    DEFAULT_STYLE_PRESET,
    DEFAULT_UI_FONT_SCALE,
    DEFAULT_UI_TEXT_COLOR,
    UI_COLORS,
    getAccentColorOptions,
    getBoardButtonStyle,
    getBoardTitleStyle,
    getColorDialogStyle,
    getColumnTitleStyle,
    getMenuMetrics,
    getMenuStripButtonStyle,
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
        setActiveTheme("matte")

    def test_accent_palette_has_many_colors_plus_none(self):
        options = getAccentColorOptions()
        colors = [color for _label, color in options if color]
        self.assertEqual(options[0][1], "")
        self.assertGreaterEqual(len(colors), 40)

    def test_style_presets_include_default_and_change_layout_tokens(self):
        self.assertEqual(
            getStylePresetOptions(),
            [
                "default",
                "compact",
                "comfortable",
                "lined",
                "bento",
            ],
        )
        setActiveStylePreset("default")
        default_metrics = getMenuMetrics(1.0)
        default_radii = getUiRadii(1.0)
        self.assertEqual(default_metrics["toolbar_height"], 30)
        self.assertEqual(default_radii["pill"], 0)

        setActiveStylePreset("compact")
        compact_metrics = getMenuMetrics(1.0)
        compact_radii = getUiRadii(1.0)
        self.assertLess(compact_metrics["toolbar_height"], default_metrics["toolbar_height"])
        self.assertEqual(compact_radii["medium"], 0)

        setActiveStylePreset("comfortable")
        comfortable_metrics = getMenuMetrics(1.0)
        comfortable_radii = getUiRadii(1.0)
        self.assertGreater(comfortable_metrics["toolbar_height"], default_metrics["toolbar_height"])
        self.assertGreater(comfortable_radii["large"], default_radii["large"])

        setActiveStylePreset("bento")
        bento_metrics = getMenuMetrics(1.0)
        bento_radii = getUiRadii(1.0)
        self.assertGreater(bento_metrics["card_min_width"], default_metrics["card_min_width"])
        self.assertGreater(bento_radii["large"], default_radii["large"])

        setActiveStylePreset("lined")
        lined_radii = getUiRadii(1.0)
        self.assertEqual(lined_radii["large"], 0)

    def test_theme_catalog_includes_additional_variants(self):
        self.assertEqual(
            getThemeOptions(),
            [
                "matte",
                "ash",
                "paper",
                "harbor",
                "terracotta",
                "spruce",
                "linen",
                "blueprint",
            ],
        )

    def test_editor_surface_uses_shared_ui_font(self):
        style = getTaskContentSurfaceStyle(1.0, editing=True, card_font_scale=DEFAULT_CARD_FONT_SCALE)
        self.assertIn('font-family: "Segoe UI Variable Text"', style)
        self.assertNotIn("Yusei Magic", style)
        self.assertIn("font-size: 16px", style)

    def test_column_title_style_uses_shared_ui_font(self):
        style = getColumnTitleStyle(1.0)
        self.assertIn('font-family: "Segoe UI Variable Text"', style)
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
        self.assertGreaterEqual(metrics["category_height"], 32)
        self.assertGreaterEqual(metrics["board_title_min_height"], 34)
        self.assertLessEqual(metrics["board_title_min_height"], 36)
        self.assertGreaterEqual(metrics["board_title_font"], 16)
        self.assertLessEqual(metrics["board_title_font"], 16)

        menu_button_style = getMenuStripButtonStyle(1.0)
        popup_style = getPopupMenuStyle(1.0)
        sidebar_style = getSelectableButtonStyle(1.0)
        section_style = getSidebarSectionLabelStyle(1.0)
        board_style = getBoardTitleStyle(1.0)

        self.assertIn("Segoe UI Variable Text", menu_button_style)
        self.assertIn("font-size: 13px", menu_button_style)
        self.assertIn("font-weight: 650", popup_style)
        self.assertIn("font-weight: 700", sidebar_style)
        self.assertIn("font-weight: 800", section_style)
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
        setActiveStylePreset("default")
        default_palette = getTitleBarPalette()
        self.assertEqual(default_palette["background"], UI_COLORS["sidebar_bg"])
        self.assertEqual(default_palette["brand_text"], UI_COLORS["text_primary"])
        self.assertEqual(default_palette["border"], UI_COLORS["border"])
        self.assertEqual(default_palette["context_text"], UI_COLORS["text_secondary"])
        self.assertEqual(default_palette["dot"], UI_COLORS["accent"])

        setActiveStylePreset("bento")
        bento_palette = getTitleBarPalette()
        self.assertNotEqual(bento_palette["background"], default_palette["background"])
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
        setActiveStylePreset('default')

    def test_five_columns_fit_1080p_and_four_fit_scaled_desktop(self):
        for preset in ('default', 'compact', 'comfortable', 'lined', 'bento'):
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
