import unittest

from common.board_transfer import planBoardMove, planBoardRestore
from common.common import ARCHIVED_CATEGORY_NAME, migrate_board_payload


class BoardTransferTests(unittest.TestCase):
    def test_archive_move_sets_archive_fields_and_unique_title(self):
        payload = migrate_board_payload(
            {
                "board_name": "Roadmap",
                "columns": [{"column_name": "todo", "tasks": ["A"]}],
            }
        )
        plan = planBoardMove(
            payload,
            source_category="Later",
            target_category=ARCHIVED_CATEGORY_NAME,
            existing_titles=["Roadmap"],
            target_index=1,
            target_writable=True,
        )

        self.assertTrue(plan.ok)
        self.assertEqual(plan.target_category, ARCHIVED_CATEGORY_NAME)
        self.assertEqual(plan.payload["board_name"], "Roadmap (2)")
        self.assertTrue(plan.payload["archived"])
        self.assertEqual(plan.payload["archived_from_category"], "Later")
        self.assertTrue(plan.payload["archived_at"])
        self.assertEqual(plan.payload["index"], 1)

    def test_restore_uses_original_category_and_clears_archive_fields(self):
        payload = migrate_board_payload(
            {
                "board_name": "Archived Board",
                "archived": True,
                "archived_at": "2026-04-10T10:00:00+00:00",
                "archived_from_category": "Later",
                "columns": [{"column_name": "todo", "tasks": ["A"]}],
            }
        )
        plan = planBoardRestore(
            payload,
            available_categories=["Later", "Never"],
            existing_titles_by_category={"Later": ["Something Else"]},
            target_writable_by_category={"Later": True},
        )

        self.assertTrue(plan.ok)
        self.assertEqual(plan.target_category, "Later")
        self.assertFalse(plan.payload["archived"])
        self.assertEqual(plan.payload["archived_at"], "")
        self.assertEqual(plan.payload["archived_from_category"], "")

    def test_restore_requires_prompt_when_original_category_is_missing(self):
        payload = migrate_board_payload(
            {
                "board_name": "Archived Board",
                "archived": True,
                "archived_at": "2026-04-10T10:00:00+00:00",
                "archived_from_category": "Urgent",
                "columns": [{"column_name": "todo", "tasks": ["A"]}],
            }
        )
        plan = planBoardRestore(
            payload,
            available_categories=["Later", "Never"],
            existing_titles_by_category={},
            target_writable_by_category={},
        )

        self.assertFalse(plan.ok)
        self.assertTrue(plan.requires_category_prompt)

    def test_move_rejects_read_only_target(self):
        payload = migrate_board_payload(
            {
                "board_name": "Board",
                "columns": [{"column_name": "todo", "tasks": ["A"]}],
            }
        )
        plan = planBoardMove(
            payload,
            source_category="Later",
            target_category="Urgent",
            existing_titles=[],
            target_index=0,
            target_writable=False,
        )

        self.assertFalse(plan.ok)
        self.assertIn("read-only", plan.error)


if __name__ == "__main__":
    unittest.main()
