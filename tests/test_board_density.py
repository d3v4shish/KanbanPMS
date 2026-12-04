import os
import tempfile
import unittest
from unittest import mock

from PyQt5.QtWidgets import QApplication


class BoardDensityConfigTests(unittest.TestCase):
    def test_density_preferences_are_per_board_and_default_detailed(self):
        from common.config import Config

        with tempfile.TemporaryDirectory() as temp_dir, mock.patch.dict(
            os.environ, {"KANBANPMS_APP_DIR_OVERRIDE": temp_dir}
        ):
            config = Config()
            self.assertEqual(config.getBoardDensity("stable-1", workspace="/workspace/one"), "detailed")
            config.setBoardDensity("stable-1", "compact", workspace="/workspace/one")
            config.setBoardDensity("stable-1", "detailed", workspace="/workspace/two")
            config = Config()
            self.assertEqual(config.getBoardDensity("stable-1", workspace="/workspace/one"), "compact")
            self.assertEqual(config.getBoardDensity("stable-1", workspace="/workspace/two"), "detailed")
            self.assertEqual(config.getBoardDensity("stable-2"), "detailed")


class BoardDensityHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QApplication.instance() or QApplication([])

    def test_collapsed_header_shows_counts_and_hides_zero_blocked(self):
        from ui.KanbanBoard import KanbanBoardTitleBar

        header = KanbanBoardTitleBar(None, "Board")
        header.setSummary(8, 3, 2, 0)
        header.setHydrationState("loaded")
        header.setCollapsed(True)
        self.assertFalse(header.plain_summary.isHidden())
        self.assertEqual(header.plain_summary.text(), "8 cards · 3 in progress · 2 done")

        header.setSummary(8, 3, 2, 1)
        self.assertEqual(header.plain_summary.text(), "8 cards · 3 in progress · 2 done · 1 blocked")

    def test_expanded_header_shows_total_and_unhydrated_header_hides_it(self):
        from ui.KanbanBoard import KanbanBoardTitleBar

        header = KanbanBoardTitleBar(None, "Board")
        header.setSummary(1, 0, 0, 0)
        header.setHydrationState("loaded")
        header.setCollapsed(False)
        self.assertFalse(header.plain_summary.isHidden())
        self.assertEqual(header.plain_summary.text(), "1 card")
        header.setCollapsed(True)
        header.setHydrationState("loading")
        self.assertTrue(header.plain_summary.isHidden())


class PendingPreviewExpansionTests(unittest.TestCase):
    def test_preview_disclosure_queues_task_id_without_mutating_preview(self):
        from ui import KanbanBoard as board_module

        class Preview:
            def __init__(self):
                self.expansion_calls = 0

            def getData(self):
                return {"task_id": "task-stable"}

        class BoardHarness:
            _pending_compact_expansion_task_id = ""

            def cardDensity(self):
                return "compact"

            def isHydrated(self):
                return False

            def isHydrationLoading(self):
                return False

            def isHydrationWarming(self):
                return False

            def requestHydration(self, **_kwargs):
                self.hydration_requested = True
                return True

        preview = Preview()
        board = BoardHarness()
        with mock.patch.object(board_module, "TaskPreviewWidget", Preview):
            accepted = board_module.CollapsibleKanbanBoard.requestCompactCardExpansion(
                board, preview, True
            )
        self.assertFalse(accepted)
        self.assertEqual(board._pending_compact_expansion_task_id, "task-stable")
        self.assertTrue(board.hydration_requested)
        self.assertEqual(preview.expansion_calls, 0)

    def test_finish_hydration_consumes_pending_id_on_matching_card(self):
        from ui.KanbanBoard import CollapsibleKanbanBoard

        class Card:
            def __init__(self, task_id):
                self.task_id = task_id

            def getData(self):
                return {"task_id": self.task_id}

        class Column:
            def __init__(self, cards):
                self.cards = cards

            def getTasksWidgets(self):
                return self.cards

        class BoardHarness:
            _consumePendingCompactExpansion = CollapsibleKanbanBoard._consumePendingCompactExpansion
            _pending_compact_expansion_task_id = "task-stable"

            def cardDensity(self):
                return "compact"

            def isHydrated(self):
                return True

            def getColumnsWidgets(self):
                return [Column([Card("other"), Card("task-stable")])]

            def requestCompactCardExpansion(self, card, expanded):
                self.expanded = (card.task_id, expanded)
                return True

        board = BoardHarness()
        self.assertTrue(board._consumePendingCompactExpansion())
        self.assertEqual(board.expanded, ("task-stable", True))
        self.assertEqual(board._pending_compact_expansion_task_id, "")
