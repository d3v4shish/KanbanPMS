import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QCoreApplication, QDate, QEvent, QMimeData, QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtGui import QDesktopServices, QFont, QImage, QMouseEvent
from PyQt5.QtWidgets import QApplication, QWidget

from ui.KanbanTask import DraggableTask, TaskPreviewWidget
from ui.KanbanColumn import DroppableColumn
from ui.const import getActiveStylePreset, getStylePresetOptions, setActiveStylePreset


class _App:
    def getMenuScale(self):
        return 1.0

    def getCardFontScale(self):
        return 1.0

    def getTheme(self):
        return "matte"

    def getStylePreset(self):
        return "classic gtk"

    def getUiFontScale(self):
        return 1.0

    def getUiTextColor(self):
        return ""

    def getMarkdownCss(self):
        return ""

    def getDataDirectory(self):
        return ""

    def getLogger(self):
        return self

    def error(self, *_args, **_kwargs):
        pass

    def registerThemeListener(self, *_args):
        pass

    def registerStylePresetListener(self, *_args):
        pass

    def registerUiFontScaleListener(self, *_args):
        pass

    def registerUiTextColorListener(self, *_args):
        pass

    def unregisterThemeListener(self, *_args):
        pass

    def unregisterStylePresetListener(self, *_args):
        pass

    def unregisterUiFontScaleListener(self, *_args):
        pass

    def unregisterUiTextColorListener(self, *_args):
        pass


class _Board:
    def parentWidget(self):
        return None

    def __init__(self):
        self.cards = []

    def requestCompactCardExpansion(self, card, expanded):
        if expanded:
            for sibling in self.cards:
                if sibling is not card and sibling.isCompactExpanded():
                    sibling._applyCompactExpanded(False)
        card._applyCompactExpanded(expanded)
        return True


class _Column:
    def __init__(self, board):
        self.board = board

    def getBoard(self):
        return self.board


class CompactCardTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])

    def test_compact_row_is_stable_across_presets_and_hydration(self):
        preset_before = getActiveStylePreset()
        self.addCleanup(setActiveStylePreset, preset_before)
        data = {"text": "# A long title for the card summary\n\nWrapped Markdown notes.",
                "priority": "high", "due": "2030-01-02"}
        for preset in getStylePresetOptions():
            with self.subTest(preset=preset):
                setActiveStylePreset(preset)
                card = DraggableTask(data, None, app=_App())
                loading = TaskPreviewWidget(data, None, app=_App())
                try:
                    for item in (card, loading):
                        item.setCardDensity("compact")
                        item.applyCompactWidth(1.0, 290)
                        item.show()
                    self.app.processEvents()
                    row = card.compact_disclosure
                    before = (card.height(), row.title.geometry())
                    self.assertEqual(loading.height(), card.height())
                    self.assertEqual(loading.compact_disclosure.title.geometry(), row.title.geometry())
                    self.assertTrue(row.actions.isVisible())
                    self.assertTrue(row.due.text().startswith("· "))
                    row.actions.setFocus()
                    card.updateActionVisibility()
                    self.app.processEvents()
                    self.assertEqual((card.height(), row.title.geometry()), before)
                    row.action_menu.actions()[0].trigger()
                    self.app.processEvents()
                    self.assertTrue(card.isCompactEditing())
                    self.assertGreaterEqual(card.layout().indexOf(card.actions_container), 0)
                    card.source_action.trigger()
                    card.preview_action.trigger()
                    fmt = card.getViewer().document().firstBlock().begin().fragment().charFormat()
                    self.assertEqual(fmt.font().pixelSize(), 16)
                    card.wgtEditTaskButton().click()
                    self.assertFalse(card.isCompactEditing())
                finally:
                    for item in (card, loading):
                        item.close()
                        item.deleteLater()
                    self.app.processEvents()

    def test_inline_markdown_formatting_preview_and_rich_paste(self):
        for density in ("detailed", "compact"):
            with self.subTest(density=density):
                card = DraggableTask({"text": "Release notes"}, None, app=_App())
                try:
                    card.setCardDensity(density)
                    card.show()
                    if density == "compact":
                        card.setCompactExpanded(True)
                    QTest.mouseDClick(card.getViewer().viewport(), Qt.LeftButton)
                    stack = card.wgtMarkdownStackedWidget()
                    self.assertTrue(stack.isEditor())
                    card.source_action.trigger()
                    editor = card.getEditor()
                    editor.selectAll()
                    card.format_button.menu().actions()[0].trigger()
                    self.assertEqual(stack.getText(), "**Release notes**")
                    self.assertFalse(editor.createMimeDataFromSelection().hasHtml())

                    card.preview_action.trigger()
                    self.assertTrue(stack.isEditor())
                    self.assertIs(stack.currentWidget(), card.getViewer())
                    self.assertEqual(card.getViewer().toPlainText(), "Release notes")
                    self.assertEqual(card.task_data["text"], "**Release notes**")
                    card.return_to_source_button.click()
                    self.assertIs(stack.currentWidget(), editor)
                    editor.undo()
                    self.assertEqual(editor.toPlainText(), "Release notes")

                    mime = QMimeData()
                    mime.setHtml('<p><strong>Ready</strong> <em>now</em> <a href="https://example.test">Link</a></p>')
                    editor.selectAll()
                    self.assertTrue(editor.canInsertFromMimeData(mime))
                    editor.insertFromMimeData(mime)
                    self.assertIn("**Ready**", stack.getText())
                    self.assertIn("*now*", stack.getText())
                    self.assertIn("[Link](https://example.test)", stack.getText())
                    card.preview_action.trigger()
                    card.leaveEditorMode()
                    self.assertFalse(stack.isEditor())
                    self.assertTrue(card.actions_container.isHidden())
                    self.assertIn("Ready now Link", card.getViewer().toPlainText())
                finally:
                    card.close()
                    card.deleteLater()
                    self.app.processEvents()

    def test_rendered_links_open_once_after_plain_click_in_both_densities(self):
        for density in ("detailed", "compact"):
            with self.subTest(density=density):
                card = DraggableTask(
                    {"text": "[Open](https://example.test/path)"}, None, app=_App()
                )
                try:
                    card.setCardDensity(density)
                    card.show()
                    if density == "compact":
                        card.setCompactExpanded(True)
                    viewer = card.getViewer()
                    self.app.processEvents()
                    link_cursor = viewer.document().find("Open")
                    link_cursor.setPosition(link_cursor.selectionStart())
                    pos = viewer.cursorRect(link_cursor).center()
                    pos.setX(pos.x() + 5)
                    self.assertEqual(card._rendered_link_gesture._anchorAt(pos).toString(), "https://example.test/path")
                    with patch.object(QDesktopServices, "openUrl", return_value=True) as open_url:
                        hover = QMouseEvent(
                            QEvent.MouseMove, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier
                        )
                        QApplication.sendEvent(viewer.viewport(), hover)
                        self.assertEqual(viewer.viewport().cursor().shape(), Qt.PointingHandCursor)
                        QTest.mouseClick(viewer.viewport(), Qt.LeftButton, pos=pos)
                        self.assertEqual(viewer.viewport().cursor().shape(), Qt.PointingHandCursor)
                        self.assertEqual(open_url.call_count, 1)
                        self.assertEqual(open_url.call_args.args[0].toString(), "https://example.test/path")
                        QTest.mouseClick(viewer.viewport(), Qt.LeftButton, pos=pos)
                        self.assertEqual(open_url.call_count, 2)
                        open_url.reset_mock()
                        QTest.mouseDClick(viewer.viewport(), Qt.LeftButton, pos=pos)
                        self.assertEqual(open_url.call_count, 0)
                        self.assertFalse(card.wgtMarkdownStackedWidget().isEditor())
                finally:
                    card.close()
                    card.deleteLater()
                    self.app.processEvents()

    def test_lazy_preview_opens_rendered_mailto_link(self):

        preview = TaskPreviewWidget(
            {"text": "[Email](mailto:person@example.test)"}, None, app=_App()
        )
        try:
            preview.show()
            self.app.processEvents()
            cursor = preview.viewer.document().find("Email")
            cursor.setPosition(cursor.selectionStart())
            pos = preview.viewer.cursorRect(cursor).center()
            pos.setX(pos.x() + 5)
            hover = QMouseEvent(
                QEvent.MouseMove, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier
            )
            QApplication.sendEvent(preview.viewer.viewport(), hover)
            self.assertEqual(preview.viewer.viewport().cursor().shape(), Qt.PointingHandCursor)
            with patch.object(QDesktopServices, "openUrl", return_value=True) as open_url:
                QTest.mouseClick(preview.viewer.viewport(), Qt.LeftButton, pos=pos)
                self.assertEqual(open_url.call_count, 1)
                self.assertEqual(open_url.call_args.args[0].toString(), "mailto:person@example.test")
        finally:
            preview.close()
            preview.deleteLater()
            self.app.processEvents()

    def test_rendered_link_drag_and_modified_click_do_not_open(self):

        card = DraggableTask({"text": "[Open](https://example.test)"}, None, app=_App())
        try:
            card.show()
            self.app.processEvents()
            viewer = card.getViewer()
            cursor = viewer.document().find("Open")
            cursor.setPosition(cursor.selectionStart())
            pos = viewer.cursorRect(cursor).center()
            pos.setX(pos.x() + 5)
            far = QPoint(pos.x() + QApplication.startDragDistance() + 8, pos.y())
            with patch.object(QDesktopServices, "openUrl", return_value=True) as open_url:
                QTest.mousePress(viewer.viewport(), Qt.LeftButton, pos=pos)
                QTest.mouseMove(viewer.viewport(), far)
                QTest.mouseRelease(viewer.viewport(), Qt.LeftButton, pos=far)
                QTest.mouseClick(viewer.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos=pos)
                self.assertEqual(open_url.call_count, 0)
        finally:
            card.close()
            card.deleteLater()
            self.app.processEvents()

    def test_read_only_card_opens_web_links_and_ignores_local_file_links(self):
        text = "[Web](http://example.test) and [Local](file:///example.txt)"
        card = DraggableTask({"text": text}, None, app=_App())
        try:
            card.show()
            card.applyReadOnlyState(True)
            self.app.processEvents()
            viewer = card.getViewer()
            with patch.object(QDesktopServices, "openUrl", return_value=True) as open_url:
                for label in ("Web", "Local"):
                    cursor = viewer.document().find(label)
                    cursor.setPosition(cursor.selectionStart() + 1)
                    pos = viewer.cursorRect(cursor).center()
                    self.assertTrue(viewer.anchorAt(pos))
                    QTest.mouseClick(viewer.viewport(), Qt.LeftButton, pos=pos)
                self.assertEqual(open_url.call_count, 1)
                self.assertEqual(open_url.call_args.args[0].scheme(), "http")
                self.assertFalse(card.wgtMarkdownStackedWidget().isEditor())
        finally:
            card.close()
            card.deleteLater()

    def test_deleting_populated_column_with_link_viewer_is_safe(self):

        parent = QWidget()
        column = DroppableColumn(
            "Todo", parent, _App(),
            tasks=[{"text": "[Open](https://example.test)"}],
        )
        column.show()
        self.app.processEvents()
        column.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()
        parent.close()
        parent.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()

    def test_formatted_editor_is_editable_and_saves_markdown_in_both_styles(self):
        self.addCleanup(setActiveStylePreset, getActiveStylePreset())
        for style in ("classic gtk", "bento"):
            for density in ("detailed", "compact"):
                with self.subTest(style=style, density=density):
                    setActiveStylePreset(style)
                    markdown = "# Release\n\n**Ready** for *review*.\n\n- Verify installer"
                    card = DraggableTask({"text": markdown}, None, app=_App())
                    self.addCleanup(card.deleteLater)
                    card.setCardDensity(density)
                    card.show()
                    card.enterEditorMode()
                    self.app.processEvents()
                    stack = card.wgtMarkdownStackedWidget()
                    editor = card.getEditor()
                    self.assertTrue(editor.acceptRichText())
                    self.assertEqual(editor.toPlainText(), "Release\nReady for review.\nVerify installer")
                    self.assertEqual(editor.document().firstBlock().blockFormat().headingLevel(), 1)
                    self.assertGreaterEqual(
                        editor.document().firstBlock().next().begin().fragment().charFormat().fontWeight(),
                        QFont.Bold,
                    )
                    self.assertEqual(card.getData()["text"], markdown)
                    self.assertTrue(card.editor_menu_button.isVisible())
                    card.source_action.trigger()
                    self.assertEqual(card.getEditor().toPlainText(), markdown)
                    self.assertTrue(card.preview_action.isVisible())
                    self.assertTrue(card.source_action.isChecked())
                    card.rich_text_action.trigger()
                    self.assertIs(card.getEditor(), editor)

                    editor.selectAll()
                    QTest.keyClicks(editor, "Ship it")
                    editor.selectAll()
                    QTest.keyClick(editor, Qt.Key_B, Qt.ControlModifier)
                    self.assertEqual(editor.toPlainText(), "Ship it")
                    self.assertGreaterEqual(editor.currentCharFormat().fontWeight(), QFont.Bold)
                    self.assertIn("**Ship it**", stack.getText())

                    mime = QMimeData()
                    mime.setHtml('<p><strong>Ready</strong> <em>now</em> <a href="https://example.test">Link</a></p>')
                    editor.selectAll()
                    editor.insertFromMimeData(mime)
                    self.assertEqual(editor.toPlainText(), "Ready now Link")
                    self.assertEqual(stack.getText(), "**Ready** *now* [Link](https://example.test)")
                    editor.undo()
                    self.assertIn("**Ship it**", stack.getText())
                    editor.redo()
                    card.wgtEditTaskButton().click()
                    self.assertFalse(stack.isEditor())
                    saved = card.getData()["text"]
                    self.assertEqual(saved, "**Ready** *now* [Link](https://example.test)")
                    restored = DraggableTask({"text": saved}, None, app=_App())
                    self.addCleanup(restored.deleteLater)
                    restored.enterEditorMode()
                    self.assertEqual(restored.getEditor().toPlainText(), "Ready now Link")
                    self.assertEqual(restored.getData()["text"], saved)
                    card.close()
                    restored.close()

    def test_markdown_typing_applies_rich_formatting_and_preserves_saved_source(self):
        card = DraggableTask({"text": ""}, None, app=_App())
        try:
            card.show()
            for typed, rendered, saved in (
                ("# Heading", "Heading", "# Heading"),
                ("## Second", "Second", "## Second"),
                ("#### Fourth", "Fourth", "#### Fourth"),
                ("- Bulleted", "Bulleted", "- Bulleted"),
                ("1. Numbered", "Numbered", "1.  Numbered"),
                ("> Quoted", "Quoted", "> Quoted"),
                ("[ ] Pending", "Pending", "- [ ] Pending"),
                ("- [x] Complete", "Complete", "- [x] Complete"),
                ("**bold** and *italic* and `code`", "bold and italic and code",
                 "**bold** and *italic* and `code`"),
                ("a * b", "a * b", "a * b"),
            ):
                with self.subTest(typed=typed):
                    card.setText({"text": ""})
                    card.enterEditorMode()
                    editor = card.getEditor()
                    QTest.keyClicks(editor, typed)
                    self.assertEqual(editor.toPlainText(), rendered)
                    self.assertEqual(card.getData()["text"], saved)
                    if typed.startswith("#"):
                        block = editor.document().firstBlock()
                        self.assertEqual(block.blockFormat().headingLevel(), typed.index(" "))
                        self.assertGreater(block.begin().fragment().charFormat().fontWeight(), QFont.Normal)
                        QTest.keyClick(editor, Qt.Key_Return)
                        QTest.keyClicks(editor, "Body")
                        self.assertEqual(editor.document().lastBlock().blockFormat().headingLevel(), 0)
                        self.assertEqual(card.getData()["text"], saved + "\n\nBody")
                    card.leaveEditorMode()
                    card.enterEditorMode()
                    self.assertTrue(card.wgtMarkdownStackedWidget().isRichEditing())
                    card.leaveEditorMode()

            card.setText({"text": ""})
            card.enterEditorMode()
            QTest.keyClicks(card.getEditor(), "## ")
            card.getEditor().undo()
            self.assertEqual(card.getEditor().toPlainText(), "##")
            card.source_action.trigger()
            card.getEditor().clear()
            QTest.keyClicks(card.getEditor(), "# Typed in source")
            self.assertEqual(card.getEditor().toPlainText(), "# Typed in source")
        finally:
            card.deleteLater()
            self.app.processEvents()

    def test_markdown_spacing_and_checklist_type_match_editor_and_viewer(self):
        from PyQt5.QtGui import QFontInfo, QTextCursor

        markdown = ("# Testing\n\n- Ordinary list\n\n## Super testing\n\n"
                    "### Ultra testing\n\n- [ ] Run through the full release checklist and verify the logs.")
        card = DraggableTask({"text": markdown}, None, app=_App())
        try:
            card.applyCompactWidth(1.0, 278)
            card.show()
            QTest.qWait(35)
            reader = card.getViewer().document()
            item = reader.lastBlock()
            self.assertGreater(item.layout().lineCount(), 1)
            self.assertEqual(item.begin().fragment().charFormat().font().pixelSize(), 15)
            self.assertIn(item.position(), reader.checklist_offsets)
            label = QTextCursor(item)
            label.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, 3)
            self.assertEqual(label.charFormat().font().pixelSize(), 14)
            self.assertTrue(label.charFormat().fontFixedPitch())
            self.assertTrue(QFontInfo(label.charFormat().font()).fixedPitch())
            self.assertFalse(reader.firstBlock().next().begin().fragment().charFormat().fontFixedPitch())

            card.enterEditorMode()
            self.assertTrue(card.wgtMarkdownStackedWidget().isRichEditing())
            QTest.qWait(50)
            editor = card.getEditor()
            doc = editor.document()
            self.assertEqual(doc.documentMargin(), 16)
            for rendered, editable in ((reader.firstBlock(), doc.firstBlock()),
                                       (reader.firstBlock().next().next(), doc.firstBlock().next().next())):
                self.assertEqual(rendered.blockFormat().topMargin(), editable.blockFormat().topMargin())
                self.assertEqual(rendered.blockFormat().bottomMargin(), editable.blockFormat().bottomMargin())
            self.assertTrue(any(span.format.fontFixedPitch() and span.format.font().pixelSize() == 14
                                for span in doc.lastBlock().layout().formats()))
            self.assertFalse(doc.isUndoAvailable())
            card.source_action.trigger()
            QTest.qWait(40)
            self.assertTrue(any(span.start > 0 and span.format.fontFixedPitch()
                                for span in card.getEditor().document().lastBlock().layout().formats()))
            card.leaveEditorMode()
            self.assertEqual(card.getData()["text"], markdown)
        finally:
            card.deleteLater()
            self.app.processEvents()

    def test_viewer_checklist_indents_follow_the_owning_heading(self):
        markdown = ("- [ ] Before headings\n\n# Main feature\n\n- [ ] Main task\n\n"
                    "## Subheading\n\n- [ ] Subtask\n\n###### Deep heading\n\n"
                    "- [ ] Final task\n\n# Next feature\n\n- [ ] Next task")
        card = DraggableTask({"text": markdown}, None, app=_App())
        try:
            card.show()
            QTest.qWait(35)
            viewer = card.getViewer()
            checklist = viewer.checklist_controls
            positions = {label: checklist.buttons[key].x()
                         for key, (label, _) in checklist.controls.items()}
            self.assertGreaterEqual(positions["Main feature"], viewer.document().documentMargin())
            for heading, task in (("Main feature", "Main task"), ("Subheading", "Subtask"),
                                  ("Deep heading", "Final task")):
                self.assertGreaterEqual(positions[task] - positions[heading], 8)
            self.assertLess(positions["Before headings"], positions["Main task"])
            self.assertLess(positions["Main task"], positions["Subtask"])
            self.assertLess(positions["Subtask"], positions["Final task"])
            self.assertEqual(positions["Main task"], positions["Next task"])
        finally:
            card.deleteLater()
            self.app.processEvents()

    def test_editor_and_viewer_show_markdown_structure_without_modifying_source(self):
        from PyQt5.QtGui import QTextFormat

        markdown = (
            "# Release checks\n\n## Before publishing\n\n> [!NOTE]\n> Keep the last build.\n\n"
            "### Verify\n\n```python\nprint('Ready')\n```\n\n"
            "#### Sign-off\n\n| Check | Status |\n| --- | --- |\n| Installer | Passed |"
        )
        for preset in getStylePresetOptions():
            with self.subTest(preset=preset):
                setActiveStylePreset(preset)
                card = DraggableTask({"text": markdown}, None, app=_App())
                try:
                    card.show()
                    QTest.qWait(30)
                    viewer = card.getViewer()
                    self.assertIn("Note\nKeep the last build.", viewer.toPlainText())
                    self.assertIn("python\nprint('Ready')", viewer.toPlainText())
                    self.assertEqual(len(viewer.document().card_callout_colors), 1)
                    self.assertEqual(len({
                        selection.format.background().color().name()
                        for selection in viewer.extraSelections()
                        if selection.cursor.blockFormat().headingLevel()
                    }), 4)
                    self.assertTrue(card.enterEditorMode())
                    QTest.qWait(35)
                    self.assertTrue(card.wgtMarkdownStackedWidget().isRichEditing())
                    editor = card.getEditor()
                    self.assertTrue(any(selection.cursor.blockFormat().hasProperty(QTextFormat.BlockCodeFence)
                                        for selection in editor.extraSelections()))
                    self.assertTrue(any(selection.cursor.currentTable() is not None
                                        for selection in editor.extraSelections()))
                    self.assertFalse(editor.document().isUndoAvailable())
                    self.assertEqual(card.getData()["text"], markdown)
                    card.source_action.trigger()
                    QTest.qWait(25)
                    self.assertGreater(len(card.getEditor().extraSelections()), 4)
                    card.preview_action.trigger()
                    self.assertIn("Note\nKeep the last build.", viewer.toPlainText())
                    card.leaveEditorMode()
                    self.assertEqual(card.getData()["text"], markdown)
                finally:
                    card.deleteLater()
                    self.app.processEvents()

    def test_heading_checkboxes_toggle_only_direct_tasks_and_rich_undo_restores_state(self):
        markdown = (
            "# Release\n\n- [x] Signed\n- [ ] Notes\n\n## Installer\n\n- [ ] Install\n\n"
            "### Smoke test\n\n- [x] Launch\n\n## Migration\n\n- [ ] Import\n\n"
            "## Overview\n\n### Follow-up\n\n- [ ] Summarize\n\n"
            "# Later\n\n- [ ] Follow up\n\n## Empty section"
        )
        release_checked = markdown.replace("- [ ] Notes", "- [x] Notes")
        installer_checked = markdown.replace("- [ ] Install", "- [x] Install")
        card = DraggableTask({"text": markdown}, None, app=_App())
        try:
            card.show()
            viewer = card.getViewer()
            sections = viewer.checklist_controls
            parent = next(key for key, (label, _) in sections.controls.items() if label == "Release")
            installer = next(key for key, (label, _) in sections.controls.items() if label == "Installer")
            self.assertEqual(sections.buttons[parent].checkState(), Qt.PartiallyChecked)
            self.assertEqual(sections.buttons[installer].checkState(), Qt.Unchecked)
            QTest.keyClick(sections.buttons[parent], Qt.Key_Space)
            self.assertEqual(card.getData()["text"], release_checked)
            self.assertFalse(any(label in {"Empty section", "Overview"}
                                 for label, _ in sections.controls.values()))
            self.assertEqual(sections.buttons[parent].checkState(), Qt.Checked)
            sections.buttons[parent].click()
            self.assertEqual(card.getData()["text"], markdown.replace("- [x] Signed", "- [ ] Signed"))
            item = next(key for key, (label, _) in sections.controls.items() if label == "Signed")
            sections.buttons[item].click()
            self.assertEqual(card.getData()["text"], markdown)
            QTest.mouseClick(sections.buttons[installer], Qt.LeftButton)
            self.assertEqual(card.getData()["text"], installer_checked)
            self.assertEqual(sections.buttons[parent].checkState(), Qt.PartiallyChecked)
            QTest.mouseClick(sections.buttons[installer], Qt.LeftButton)
            self.assertEqual(card.getData()["text"], markdown)
            card.applyReadOnlyState(True)
            self.assertFalse(sections.buttons[parent].isEnabled())
            sections.buttons[parent].click()
            self.assertEqual(card.getData()["text"], markdown)
            card.applyReadOnlyState(False)

            self.assertTrue(card.enterEditorMode())
            self.assertTrue(card.wgtMarkdownStackedWidget().isRichEditing())
            editor = card.getEditor()
            rich = editor.checklist_controls
            parent_rich = next(key for key, (label, _) in rich.controls.items() if label == "Release")
            installer_rich = next(key for key, (label, _) in rich.controls.items() if label == "Installer")
            for key, expected in ((parent_rich, release_checked), (installer_rich, installer_checked)):
                QTest.mouseClick(rich.buttons[key], Qt.LeftButton)
                self.assertEqual(card.getData()["text"], expected)
                QTest.keyClick(rich.buttons[key], Qt.Key_Z, Qt.ControlModifier)
                self.assertEqual(card.getData()["text"], markdown)
            card.source_action.trigger()
            card.preview_action.trigger()
            self.assertFalse(sections.buttons[parent].isEnabled())
            card.leaveEditorMode()
            self.assertTrue(sections.buttons[parent].isEnabled())
        finally:
            card.deleteLater()
            self.app.processEvents()

    def test_source_style_viewer_preserves_markers_and_accepts_bare_tasks(self):
        markdown = ("# test\n\n- super testing\n- ultra testing\n-\n\n## tinga tinga\n\n"
                    "#### tinga tinga tinga\n\n[ ] uber testing")
        card = DraggableTask({"text": markdown}, None, app=_App())
        try:
            card.show()
            viewer = card.getViewer()
            doc = viewer.document()
            self.assertEqual(len(doc.card_heading_prefix_widths), 3)
            self.assertEqual(len(doc.card_dash_positions), 3)
            self.assertNotIn("KANBANPMSCHECKBOX", doc.toPlainText())
            self.assertIn("☐ uber testing", doc.toPlainText())
            controls = viewer.checklist_controls
            key = next(key for key, (label, _) in controls.controls.items() if label == "tinga tinga tinga")
            controls.buttons[key].click()
            self.assertEqual(card.getText(), markdown.replace("[ ] uber testing", "[x] uber testing"))
            controls.buttons[key].click()
            self.assertEqual(card.getText(), markdown)
            card.enterEditorMode()
            self.assertFalse(card.wgtMarkdownStackedWidget().isRichEditing())
            self.assertEqual(card.getEditor().toPlainText(), markdown)
            card.preview_action.trigger()
            self.assertFalse(viewer.checklist_controls.buttons[key].isEnabled())
            card.leaveEditorMode()

            safe = markdown.replace("- ultra testing\n-\n", "- ultra testing\n")
            card.setText({"text": safe})
            card.enterEditorMode()
            self.assertTrue(card.wgtMarkdownStackedWidget().isRichEditing())
            self.assertEqual(card.getData()["text"], safe)
            card.leaveEditorMode()
            self.assertEqual(card.getData()["text"], safe)
        finally:
            card.deleteLater()
            self.app.processEvents()

    def test_bare_tasks_after_paragraph_preserve_setext_headings_and_literal_examples(self):
        from ui.markdown_outline import outlineControls, updatedChecklistSource
        from ui.utils import renderMarkdown

        text = ("First section\n-\n\nCheck the release.\n[ ] Actual\n\n"
                "```text\n[ ] Example\n```\n\n> [ ] Quoted")
        doc = renderMarkdown(text, css="")
        self.assertEqual(doc.firstBlock().blockFormat().headingLevel(), 2)
        controls = outlineControls(doc)
        section = next(items for label, items in controls.values() if label == "First section")
        self.assertEqual(updatedChecklistSource(text, section), text.replace("[ ] Actual", "[x] Actual"))
        self.assertIn("[ ] Example", doc.toPlainText())
        self.assertIn("[ ] Quoted", doc.toPlainText())

    def test_checklist_offsets_ignore_fences_and_quoted_examples(self):
        from ui.markdown_outline import outlineControls, updatedChecklistSource
        from ui.utils import renderMarkdown

        text = ("# Before\n\n- [ ] Actual\n\n```text\n- [ ] Example\n```\n\n"
                "> - [ ] Quoted\n\n# Later\n\n- [x] Other")
        rendered = renderMarkdown(text, css="")
        controls = outlineControls(rendered)
        section = next(items for label, items in controls.values() if label == "Before")
        self.assertEqual(len(section), 1)
        self.assertEqual(updatedChecklistSource(text, section), text.replace("[ ] Actual", "[x] Actual"))
        self.assertTrue(all("KANBANPMSCHECKBOX" not in label for label, _ in controls.values()))

    def test_unsupported_markup_stays_in_source_without_data_loss(self):
        self.addCleanup(setActiveStylePreset, getActiveStylePreset())
        setActiveStylePreset("classic gtk")
        markdown = 'Line one<br>Line two\n\n<div>Existing HTML</div>'
        card = DraggableTask({"text": markdown}, None, app=_App())
        self.addCleanup(card.deleteLater)
        card.enterEditorMode()
        self.assertFalse(card.getEditor().acceptRichText())
        self.assertEqual(card.getEditor().toPlainText(), markdown)
        card.leaveEditorMode()
        self.assertEqual(card.getData()["text"], markdown)

    def test_compact_card_keeps_full_markdown_and_search_data(self):
        task = DraggableTask(
            {"text": "# A very long *card* title\nfull body searchable needle", "priority": "high", "due": "2030-01-02"},
            None,
            app=_App(),
        )
        try:
            self.assertEqual(task._card_density, "detailed")
            self.assertFalse(hasattr(task, "compact_disclosure"))
            task.setCardDensity("compact")
            self.assertFalse(task.compact_disclosure.isHidden())
            self.assertTrue(task.wgtMarkdownStackedWidget().isHidden())
            self.assertTrue(task.metadata_viewer.isHidden())
            self.assertEqual(task.main_layout.contentsMargins().top(), 4)
            self.assertTrue(task.matchesSearch("searchable needle"))
            self.assertEqual(task.getData()["text"], "# A very long *card* title\nfull body searchable needle")
            self.assertNotIn("density", task.getData())
            self.assertNotIn("compact_expanded", task.getData())
            self.assertEqual(task.compact_disclosure.priority.text(), "High")
            self.assertEqual(task.compact_disclosure.due.text(), "· " + QDate(2030, 1, 2).toString(
                "d MMM" if QDate.currentDate().year() == 2030 else "d MMM yyyy"
            ))
        finally:
            task.deleteLater()
            self.app.processEvents()

    def test_editor_remains_open_when_density_changes(self):
        task = DraggableTask({"text": "Editable **Markdown**"}, None, app=_App())
        try:
            task.setCardDensity("compact")
            self.assertTrue(task.enterEditorMode())
            self.assertTrue(task.isCompactEditing())
            task.setCardDensity("detailed")
            self.assertTrue(task.isCompactEditing())
            self.assertEqual(task.wgtMarkdownStackedWidget().getText(), "Editable **Markdown**")
            task.setCardDensity("compact")
            self.assertTrue(task.isCompactEditing())
            self.assertTrue(task.isCompactExpanded())
        finally:
            task.deleteLater()
            self.app.processEvents()

    def test_board_request_keeps_only_one_compact_card_expanded(self):
        board = _Board()
        column = _Column(board)
        cards = [
            DraggableTask({"text": f"Card {index}"}, None, app=_App())
            for index in range(2)
        ]
        board.cards = cards
        try:
            for card in cards:
                card.parent_column = column
                card.setCardDensity("compact")
            self.assertTrue(cards[0].setCompactExpanded(True))
            self.assertTrue(cards[0].isCompactExpanded())
            self.assertTrue(cards[1].setCompactExpanded(True))
            self.assertFalse(cards[0].isCompactExpanded())
            self.assertTrue(cards[1].isCompactExpanded())
        finally:
            for card in cards:
                card.deleteLater()
            self.app.processEvents()

    def test_compact_disclosure_is_keyboard_accessible_and_expansion_restores_markdown(self):
        task = DraggableTask({"text": "Full **Markdown** body"}, None, app=_App())
        try:
            task.setCardDensity("compact")
            self.assertTrue(task.compact_disclosure.toggle.isCheckable())
            self.assertEqual(task.compact_disclosure.toggle.focusPolicy(), Qt.StrongFocus)
            self.assertTrue(task.setCompactExpanded(True))
            self.assertFalse(task.wgtMarkdownStackedWidget().isHidden())
            self.assertEqual(task.wgtMarkdownStackedWidget().getText(), "Full **Markdown** body")
            task.setCardDensity("detailed")
            self.assertFalse(task.wgtMarkdownStackedWidget().isHidden())
            self.assertTrue(task.compact_disclosure.isHidden())
        finally:
            task.deleteLater()
            self.app.processEvents()

    def test_classic_compact_actions_and_keyboard_disclosure_keep_summary_clear(self):
        preset = getActiveStylePreset()
        setActiveStylePreset("classic gtk")
        task = DraggableTask(
            {"text": "# A very long title for testing compact actions and full content",
             "priority": "high", "due": "2030-01-02"},
            None, app=_App(),
        )
        try:
            task.setCardDensity("compact")
            task.applyCompactWidth(1.0, 285)
            task.show()
            self.app.processEvents()
            summary = task.compact_disclosure
            self.assertTrue(summary.actions.isVisible())
            self.assertLess(summary.title.geometry().right(), summary.priority.geometry().left())
            self.assertLess(summary.due.geometry().right(), summary.actions.geometry().left())
            original = (task.height(), summary.title.geometry())
            padding = task.layout().contentsMargins()
            self.assertEqual((padding.left(), padding.top(), padding.bottom()), (12, 4, 4))
            self.assertEqual(task.height(), 32)
            task.updateActionVisibility()
            self.app.processEvents()
            self.assertEqual((task.height(), summary.title.geometry()), original)
            self.assertFalse(task._action_visible)
            QTest.keyClick(summary.toggle, Qt.Key_Space)
            self.app.processEvents()
            self.assertTrue(task.isCompactExpanded())
            padding = task.layout().contentsMargins()
            self.assertEqual((padding.left(), padding.top(), padding.bottom()), (12, 8, 8))
            self.assertEqual(task.layout().spacing(), 6)
            summary.action_menu.actions()[0].trigger()
            self.app.processEvents()
            self.assertTrue(task.isCompactEditing())
            self.assertTrue(summary.isHidden())
            self.assertLess(task.actions_container.geometry().bottom(),
                            task.wgtMarkdownStackedWidget().geometry().top())
            self.assertTrue(task.metadata_editor.isHidden())
            self.assertEqual(task.getEditor().document().documentMargin(), 16)
            self.assertGreaterEqual(task.getEditor().height(),
                                    4 * task.getEditor().fontMetrics().lineSpacing())
            for width in (320, 205, 320):
                task.applyCompactWidth(1.0, width)
                self.app.processEvents()
                toolbar = task.actions_container
                for control in (task.format_button, task.editor_menu_button, task.wgtEditTaskButton()):
                    self.assertTrue(toolbar.rect().contains(control.geometry()))
            QTest.keyClick(task.details_toggle, Qt.Key_Space)
            self.app.processEvents()
            self.assertTrue(task.metadata_editor.isVisible())
            task.priority_input.setCurrentIndex(task.priority_input.findData("medium"))
            task.source_action.trigger()
            task.preview_action.trigger()
            self.assertTrue(task.return_to_source_button.isVisible())
            self.assertEqual(task.getViewer().document().documentMargin(), 16)
            task.return_to_source_button.click()
            self.assertTrue(task.metadata_editor.isVisible())
            QTest.mouseClick(task.wgtEditTaskButton(), Qt.LeftButton)
            self.app.processEvents()
            self.assertTrue(summary.isVisible())
            self.assertEqual(task.getData()["priority"], "medium")
            task.enterEditorMode()
            self.assertTrue(task.metadata_editor.isHidden())
        finally:
            task.deleteLater()
            self.app.processEvents()
            setActiveStylePreset(preset)

    def test_classic_detailed_menu_keeps_card_geometry_stable(self):
        preset = getActiveStylePreset()
        setActiveStylePreset("classic gtk")
        task = DraggableTask(
            {"text": "One line of Markdown", "priority": "high"}, None, app=_App()
        )
        try:
            task.applyCompactWidth(1.0, 285)
            task.show()
            self.app.processEvents()
            menu = task.detailed_actions
            self.assertTrue(menu.isVisible())
            self.assertEqual(menu.focusPolicy(), Qt.StrongFocus)
            content = task.wgtMarkdownStackedWidget()
            self.assertLess(content.geometry().right(), menu.geometry().left())
            padding = task.layout().contentsMargins()
            self.assertEqual((padding.left(), padding.top(), padding.bottom()), (16, 12, 12))
            self.assertEqual(task.layout().spacing(), 6)
            # The Detailed card adds four pixels of padding on each vertical edge.
            self.assertLessEqual(task.height(), 78)
            before = (task.size(), content.geometry())
            menu.setFocus()
            task.updateActionVisibility()
            self.app.processEvents()
            self.assertEqual((task.size(), content.geometry()), before)
            menu.menu().actions()[0].trigger()
            self.app.processEvents()
            self.assertTrue(task.isCompactEditing())
            self.assertTrue(menu.isHidden())
            self.assertLess(task.actions_container.geometry().bottom(), content.geometry().top())
            task.setCardDensity("compact")
            self.app.processEvents()
            self.assertTrue(menu.isHidden())
            self.assertTrue(task.isCompactEditing())
        finally:
            task.deleteLater()
            self.app.processEvents()
            setActiveStylePreset(preset)

    def test_classic_detailed_markdown_keeps_full_document_and_image_visible(self):
        preset = getActiveStylePreset()
        setActiveStylePreset("classic gtk")
        try:
            with TemporaryDirectory() as directory:
                path = Path(directory) / "wide.png"
                image = QImage(800, 400, QImage.Format_RGB32)
                image.fill(Qt.blue)
                self.assertTrue(image.save(str(path)))
                text = "# Heading\n\n" + "A readable wrapped line. " * 18
                text += f"\n\n![Wide image]({path})\n\nLast paragraph"
                task = DraggableTask({"text": text}, None, app=_App())
                try:
                    task.applyCompactWidth(1.0, 285)
                    task.show()
                    self.app.processEvents()
                    viewer = task.getViewer()
                    self.assertIn("Last paragraph", viewer.toPlainText())
                    block = viewer.document().begin()
                    images = []
                    while block.isValid():
                        fragment = block.begin().fragment()
                        if fragment.isValid() and fragment.charFormat().isImageFormat():
                            images.append(fragment.charFormat().toImageFormat())
                        block = block.next()
                    self.assertEqual(len(images), 1)
                    self.assertLessEqual(images[0].width(), viewer.viewport().width())
                    self.assertAlmostEqual(images[0].width() / images[0].height(), 2)
                    self.assertGreaterEqual(viewer.viewport().height(), viewer.document().size().height())
                    task.enterEditorMode()
                    self.app.processEvents()
                    editor = task.getEditor()
                    self.assertTrue(editor.acceptRichText())
                    self.assertEqual(editor.horizontalScrollBar().maximum(), 0)
                    task.applyCompactWidth(1.0, 235)
                    self.app.processEvents()
                    self.assertEqual(editor.horizontalScrollBar().maximum(), 0)
                    self.assertFalse(editor.document().isUndoAvailable())
                    self.assertEqual(task.getData()["text"], text)
                finally:
                    task.deleteLater()
                    self.app.processEvents()
        finally:
            setActiveStylePreset(preset)

    def test_bento_detailed_cards_use_gtk_type_and_insets(self):
        self.addCleanup(setActiveStylePreset, getActiveStylePreset())
        setActiveStylePreset("bento")
        card = DraggableTask({"text": "# Card title\n\nBody text", "priority": "high"}, None, app=_App())
        try:
            card.applyCompactWidth(1.0, 320)
            card.show()
            self.app.processEvents()
            margins = card.layout().contentsMargins()
            self.assertEqual((margins.left(), margins.top(), margins.bottom()), (16, 12, 12))
            preview = TaskPreviewWidget({"text": "Loading card"}, None, app=_App())
            try:
                preview.applyCompactWidth(1.0, 320)
                self.assertEqual(preview.layout().contentsMargins(), margins)
            finally:
                preview.deleteLater()
            self.assertEqual(card.layout().spacing(), 6)
            title = card.getViewer().document().firstBlock()
            self.assertEqual(title.begin().fragment().charFormat().font().pixelSize(), 16)
            self.assertEqual(title.next().begin().fragment().charFormat().font().pixelSize(), 15)
            self.assertIn("border-radius: 14px", card.styleSheet())
            self.assertIn("border: 1px solid transparent;", card.styleSheet())
            self.assertTrue(card.detailed_actions.isVisible())
            card.clearFocus()
            image = card.grab().toImage()
            x = image.width() // 2
            edge = image.pixelColor(x, image.height() - 3)
            tail = image.pixelColor(x, image.height() - 1)
            self.assertLess(edge.lightness(), tail.lightness())
        finally:
            card.close()
            card.deleteLater()
            self.app.processEvents()

    def test_task_shutdown_stops_deferred_editor_focus_work(self):
        task = DraggableTask({"text": "Editor shutdown"}, None, app=_App())
        try:
            task.show()
            self.assertTrue(task.enterEditorMode())
            self.app.processEvents()
            task.scheduleActionVisibilityUpdate()
            task.prepareForShutdown()
            self.app.sendEvent(task.priority_input, QEvent(QEvent.FocusOut))
            self.app.processEvents()
            self.assertFalse(task._action_state_timer.isActive())
            self.assertTrue(task.isCompactEditing())
        finally:
            task.deleteLater()
            self.app.processEvents()

    def test_blank_deadline_opens_current_month_and_can_be_set_and_cleared(self):
        from PyQt5.QtCore import QPoint
        from PyQt5.QtTest import QTest

        task = DraggableTask({"text": "Review"}, None, app=_App())
        try:
            task.show()
            task.enterEditorMode()
            task.details_toggle.click()
            QTest.qWait(50)
            due = task.due_input
            QTest.mouseClick(due, Qt.LeftButton, pos=QPoint(due.width() - 7, due.height() // 2))
            calendar = due.calendarWidget()
            today = QDate.currentDate()
            self.assertTrue(calendar.isVisible())
            self.assertEqual((calendar.yearShown(), calendar.monthShown()), (today.year(), today.month()))
            QTest.keyClick(calendar, Qt.Key_Escape)
            task.due_today_button.click()
            self.assertEqual(task.getData()["due"], today.toString(Qt.ISODate))
            task.clear_due_button.click()
            self.assertEqual(task.getData()["due"], "")
            task.leaveEditorMode()
            self.assertFalse(task.lbl_due.text())
        finally:
            task.deleteLater()
            self.app.processEvents()

    @patch.object(QDate, "currentDate", return_value=QDate(2030, 12, 1))
    def test_classic_due_date_agrees_in_detailed_and_compact(self, _current_date):
        preset = getActiveStylePreset()
        setActiveStylePreset("classic gtk")
        year = QDate.currentDate().year()
        try:
            for due, expected in (
                (f"{year}-12-04", "4 Dec"),
                (f"{year + 1}-12-04", f"4 Dec {year + 1}"),
                ("After review", "After review"),
            ):
                with self.subTest(due=due):
                    task = DraggableTask(
                        {"text": "Review", "priority": "high", "due": due}, None, app=_App()
                    )
                    try:
                        self.assertEqual(task.lbl_due.text(), f"· {expected}")
                        task.setCardDensity("compact")
                        self.assertEqual(task.compact_disclosure.due.text(), f"· {expected}")
                        self.assertEqual(task.getData()["due"], due)
                    finally:
                        task.deleteLater()
                        self.app.processEvents()
        finally:
            setActiveStylePreset(preset)


if __name__ == "__main__":
    unittest.main()
